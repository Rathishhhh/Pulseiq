"""Actual company remediation, independent calculations and inference regressions."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from shutil import copyfile
from shutil import copytree

import duckdb
import pytest

from src.company_reporting import CompanyService, DisclosureLedger
from src.dictionary_validation import supplement
from src.metric_governance import Denied
from src.reporting_integrity import check_ledger
from src.reporting_remediation import build, remediate
from src.validation import Validation, read_csv
from src.verify_reporting import verify


class PrivateFixture(tuple):
    def __repr__(self):
        return '<company test artifact; credentials redacted>'


@pytest.fixture(scope='session')
def company_artifact(tmp_path_factory):
    parent=tmp_path_factory.mktemp('company-remediation')
    report=build(parent)
    token=(parent/'owner_token.txt').read_text()
    service=CompanyService(parent,report['generation'],owner_token=token)
    return PrivateFixture((parent,report,service,token))


def connect(artifact):
    return duckdb.connect(artifact[1]['database'],read_only=True)


def test_dictionary_type_coverage_does_not_invent_nullable_rules(tmp_path):
    path=tmp_path/'source.csv'
    path.write_text('n,notes\nwrong,a\n,b\n',encoding='utf-8')
    source=read_csv(path)
    validation=Validation([[],[]],{},[],[])
    result=supplement('sample',source,validation,[],[dict(sheet='sample',column='n',data_type='integer')])
    assert validation.reasons[0]==['DICTIONARY_TYPE: n: expected integer']
    assert not validation.reasons[1]  # No invented non-null requirement.
    assert result['basis']=='OFFICIAL_DICTIONARY_TYPES_ONLY'


def test_ingestion_and_all_reporting_rows_reconcile(company_artifact):
    _,report,_,_=company_artifact
    assert len(report['etl']['tables'])==29
    assert sum(r['rows_in'] for r in report['etl']['tables'])==62770
    assert all(r['rows_in']==r['rows_passed']+r['rows_quarantined'] for r in report['etl']['tables'])
    assert all(r['warehouse_rows']==r['reporting_rows']+r['excluded'] for r in report['reconciliation'])
    assert all('dictionary_validation' in r for r in report['etl']['tables'])
    task=next(r for r in report['etl']['tables'] if r['table']=='fact_task')
    assert {'completed_on_time','cycle_time_days','is_overdue_at_cutoff'}<=set(task['dictionary_validation']['columns'])


def test_exact_duplicates_and_orphans_are_preserved_as_exceptions(company_artifact):
    with connect(company_artifact) as con:
        assert con.execute('SELECT count(*) FROM(SELECT employee_id,run_id FROM reporting.fact_payroll GROUP BY ALL HAVING count(*)>1)').fetchone()[0]==0
        assert con.execute("SELECT count(*) FROM remediation.excluded_records WHERE reason='EXACT_BUSINESS_DUPLICATE'").fetchone()[0]==2
        assert con.execute('SELECT count(*) FROM remediation.unattributed_payroll').fetchone()[0]==2
        assert con.execute('SELECT count(*) FROM raw.fact_payroll').fetchone()[0]==7344
        assert con.execute('SELECT count(*) FROM reporting.fact_payroll').fetchone()[0]==7340
        assert con.execute('''SELECT count(*) FROM reporting.fact_payroll p WHERE NOT EXISTS(
            SELECT 1 FROM reporting.dim_employee e WHERE e.employee_id=p.employee_id)''').fetchone()[0]==0


def test_post_exit_attendance_removed_without_removing_exit_month_rows(company_artifact):
    with connect(company_artifact) as con:
        assert con.execute("SELECT count(*) FROM remediation.excluded_records WHERE reason='ATTENDANCE_AFTER_EXIT_MONTH'").fetchone()[0]==4
        assert con.execute('SELECT count(*) FROM reporting.fact_attendance_monthly').fetchone()[0]==7339
        assert con.execute('''SELECT count(*) FROM reporting.fact_attendance_monthly a JOIN reporting.dim_employee e
            USING(employee_id) WHERE e.is_current='Y' AND e.exit_date IS NOT NULL
            AND a.period_end_date>last_day(e.exit_date)''').fetchone()[0]==0


def test_invoice_payment_evidence_repairs_only_derived_paid_and_balance(company_artifact):
    with connect(company_artifact) as con:
        assert con.execute('SELECT count(*) FROM raw.fact_invoice WHERE try_cast(balance_due AS DECIMAL(20,2))<0').fetchone()[0]==1
        assert con.execute('SELECT count(*) FROM reporting.fact_invoice WHERE balance_due<0 OR amount_paid>total_amount').fetchone()[0]==0
        assert con.execute("SELECT count(DISTINCT record_id) FROM remediation.events WHERE rule='PAYMENT_TRANSACTION_RECONCILIATION'").fetchone()[0]==1
        assert con.execute("SELECT calculation_status FROM reporting_metrics.m20").fetchone()[0]=='AVAILABLE'
        assert con.execute('SELECT count(*) FROM reporting.fact_invoice_payment').fetchone()[0]==709


def test_expense_components_preserved_and_total_recomputed(company_artifact):
    with connect(company_artifact) as con:
        assert con.execute('SELECT count(*) FROM reporting.fact_expense WHERE total_amount<>amount_excl_gst+gst_amount').fetchone()[0]==0
        assert con.execute("SELECT count(*) FROM remediation.events WHERE rule='DEFINED_TOTAL_FROM_SOURCE_COMPONENTS'").fetchone()[0]==1
        assert con.execute('''SELECT count(*) FROM reporting.fact_expense r JOIN dw.fact_expense d USING(expense_id)
            WHERE r.amount_excl_gst<>d.amount_excl_gst OR r.gst_amount<>d.gst_amount''').fetchone()[0]==0


def test_twenty_bad_tasks_stay_quarantined_without_invented_dates(company_artifact):
    with connect(company_artifact) as con:
        assert con.execute('SELECT count(*) FROM quarantine.fact_task').fetchone()[0]==20
        assert con.execute("SELECT count(*) FROM raw.fact_task WHERE completed_date<started_date AND completed_date<>''").fetchone()[0]==12
        assert con.execute("SELECT count(*) FROM raw.fact_task WHERE status='Done' AND completed_date=''").fetchone()[0]==8
        assert con.execute('SELECT count(*) FROM reporting.fact_task').fetchone()[0]==28848


def test_reversed_leave_repaired_from_agreeing_calendar_endpoints(company_artifact):
    with connect(company_artifact) as con:
        assert con.execute('SELECT count(*) FROM raw.fact_leave WHERE end_date<start_date').fetchone()[0]==2
        assert con.execute('SELECT count(*) FROM reporting.fact_leave WHERE end_date<start_date').fetchone()[0]==0
        assert con.execute("SELECT count(DISTINCT record_id) FROM remediation.events WHERE rule='CORROBORATED_ENDPOINT_PAIR_ORDER'").fetchone()[0]==2
        assert con.execute('''SELECT count(*) FROM reporting.fact_leave f JOIN reporting.dim_date s ON s.date_key=f.start_date_key
            JOIN reporting.dim_date e ON e.date_key=f.end_date_key WHERE s.date<>f.start_date OR e.date<>f.end_date''').fetchone()[0]==0


def test_stale_ai_is_excluded_without_forged_freshness(company_artifact):
    with connect(company_artifact) as con:
        assert con.execute('SELECT count(*) FROM quarantine.fact_attrition_risk').fetchone()[0]==430
        assert con.execute('SELECT count(*) FROM reporting.fact_anomaly').fetchone()[0]==0
        assert con.execute('SELECT count(*) FROM reporting_history.fact_anomaly').fetchone()[0]==405
        historical=con.execute('SELECT calculation_status,value,count(*) FROM reporting_metrics.m26 GROUP BY 1,2').fetchall()
        assert historical==[('AVAILABLE_PROVISIONAL',100.0,36)]
        assert con.execute('''SELECT count(*) FROM reporting_history.fact_anomaly h JOIN dw.fact_anomaly d USING(result_id)
            WHERE h.scored_at IS DISTINCT FROM d.scored_at OR h.flagged IS DISTINCT FROM d.flagged''').fetchone()[0]==0
        assert con.execute('SELECT count(*) FROM raw.fact_anomaly').fetchone()[0]==405
        assert con.execute('SELECT count(*) FROM reporting_metrics.m27').fetchone()[0]==0
        assert con.execute("SELECT count(*) FROM reporting_metrics.m28 WHERE value IS NOT NULL").fetchone()[0]==0


def test_history_overlap_closed_from_next_effective_date(company_artifact):
    with connect(company_artifact) as con:
        assert con.execute("SELECT count(*) FROM remediation.events WHERE rule='DQ-C12_NEXT_SOURCE_VERSION'").fetchone()[0]==1
        assert con.execute('''SELECT count(*) FROM reporting.dim_employee a JOIN reporting.dim_employee b
            ON a.employee_id=b.employee_id AND a.employee_key<b.employee_key
            AND a.valid_from<=b.valid_to AND b.valid_from<=a.valid_to''').fetchone()[0]==0
        assert con.execute('SELECT count(*) FROM reporting.dim_employee').fetchone()[0]==1606


def test_remaining_ledger_discrepancy_not_balanced_artificially(company_artifact):
    with connect(company_artifact) as con:
        difference=con.execute('SELECT difference FROM remediation.metric_limitations').fetchall()
        assert len(difference)==1 and abs(difference[0][0])==18450
        assert con.execute('SELECT count(*) FROM reporting.fact_ledger').fetchone()[0]==6784
        assert con.execute("SELECT count(*) FROM reporting_metrics.m17 WHERE calculation_status='UNRESOLVED_PAYROLL_LEDGER' AND value IS NULL").fetchone()[0]==1
        assert con.execute("SELECT status FROM remediation.quality_results WHERE check_id='DQ-C06'").fetchone()[0]=='PASS'


def test_fourteen_checks_and_all_twenty_eight_metrics_independently_verify(company_artifact):
    report=company_artifact[1]
    assert report['original_quality']['counts']==dict(PASS=2,FAIL=12,ERROR=0,NOT_EVALUATED=0)
    assert report['reporting_quality']['counts']==dict(PASS=12,FAIL=1,ERROR=0,NOT_EVALUATED=1)
    assert len(report['reporting_quality']['checks'])==14
    assert not any(r['unexplained_orphans'] for r in report['reporting_quality']['relationships'])
    with connect(company_artifact) as con:
        assert con.execute('SELECT count(*) FROM reporting_metrics.metric_catalog').fetchone()[0]==28
        assert verify(con)['passed']


def test_transaction_rolls_back_an_unprovable_history(company_artifact,tmp_path):
    db=tmp_path/'rollback.duckdb'
    copyfile(company_artifact[1]['database'],db)
    with duckdb.connect(str(db)) as con:
        for schema in ('reporting_metrics','reporting','remediation'):
            con.execute(f'DROP SCHEMA {schema} CASCADE')
        con.execute("UPDATE dw.dim_employee SET is_current='Y' WHERE employee_key=100000")
        with pytest.raises(ValueError,match='Ambiguous employee history'):
            remediate(con,evaluated_at=datetime.now(timezone.utc))
        assert con.execute("SELECT count(*) FROM information_schema.schemata WHERE schema_name='reporting'").fetchone()[0]==0


@pytest.mark.parametrize('size',[1,2,3,4])
def test_small_group_never_released(size):
    with duckdb.connect() as con:
        guard=DisclosureLedger(con,set(map(str,range(20))))
        assert guard.release('small',{str(i):1 for i in range(size)},'test') is None
        assert con.execute('SELECT count(*) FROM disclosures').fetchone()[0]==0


def test_complementary_intersection_and_repeated_query_restrictions(tmp_path):
    db=tmp_path/'ledger.duckdb'
    with duckdb.connect(str(db)) as con:
        guard=DisclosureLedger(con,set(map(str,range(20))))
        first={str(i):1 for i in range(10)}
        assert guard.release('first',first,'one')==10
        assert guard.release('first',first,'one')==10
        # Two large marginal totals do not reveal their intersection.
        assert guard.release('overlap-safe',{str(i):1 for i in range(1,11)},'one')==10
        # Publishing the intersection WOULD expose the one-person differences.
        assert guard.release('intersection',{str(i):1 for i in range(1,10)},'one') is None
    with duckdb.connect(str(db)) as con:
        guard=DisclosureLedger(con,set(map(str,range(20))))
        assert guard.release('rebuilt-query',{str(i):1 for i in range(1,11)},'two')==10
        assert guard.release('complement',{str(i):1 for i in range(15)},'two')==15
        assert guard.release('large-but-unsafe',{str(i):1 for i in range(14)},'two') is None
        with pytest.raises(Denied):
            guard.release('invented',{f'unknown{i}':1 for i in range(5)},'two')


def test_owner_authentication_filter_scope_and_read_only_repeatability(company_artifact):
    _,report,service,token=company_artifact
    with pytest.raises(Denied,match='UNAUTHENTICATED'):
        service.authenticate('invented-owner')
    with pytest.raises(Denied,match='UNAUTHENTICATED'):
        service.query(object())
    caller=service.authenticate(token)
    before=hashlib.sha256(Path(report['database']).read_bytes()).hexdigest()
    result=service.query(caller)
    assert result['headcount']==441 and result['hires']==80 and result['exits']==37
    assert result['opening']==398 and result['change']==43
    assert service.query(caller)==result
    assert hashlib.sha256(Path(report['database']).read_bytes()).hexdigest()==before
    assert not result['synthetic'] and 'NOT_CERTIFIED' in result['status']
    assert all(sum(r['value'] for r in values)==441 for values in result['distributions'].values())
    with pytest.raises(Denied,match='UNAUTHORIZED_SCOPE'):
        service.query(caller,departments=['D00'])
    assert service.query(caller,departments=[])['headcount']==0


def test_privacy_history_cannot_be_reset_by_deleting_ledger_rows(company_artifact,tmp_path):
    parent,_,service,token=company_artifact
    service.query(service.authenticate(token))
    copyfile(parent/'privacy_receipt.json',tmp_path/'privacy_receipt.json')
    copyfile(parent/'host_key.bin',tmp_path/'host_key.bin')
    with duckdb.connect() as con:
        DisclosureLedger(con,set(map(str,range(20))))
        with pytest.raises(Denied,match='DISCLOSURE_HISTORY_INTEGRITY'):
            check_ledger(tmp_path,con)


def test_actual_company_app_requires_token_and_uses_real_values(company_artifact,monkeypatch):
    from streamlit.testing.v1 import AppTest
    from src import workforce_runtime,company_dashboard
    _,_,service,token=company_artifact
    monkeypatch.setattr(workforce_runtime,'company_resource',lambda:service)
    monkeypatch.setattr(company_dashboard,'company_resource',lambda:service)
    app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py'),default_timeout=120).run()
    assert not app.metric and not app.exception
    app.text_input(key='owner_access_token').set_value('incorrect').run()
    assert not app.metric and app.error
    app.text_input(key='owner_access_token').set_value(token).run()
    assert not app.exception
    assert [m.value for m in app.metric]==['441','+43','+10.8%','80','37','2.16']
    first=app.multiselect(key='company_departments').value[0]
    app.multiselect(key='company_departments').set_value([first]).run()
    assert not app.exception and app.metric[0].value=='167'
    app.multiselect(key='company_departments').set_value([]).run()
    assert not app.metric


@pytest.mark.parametrize('mutation',['sql','custom_sql','source','report'])
def test_immutable_artifact_and_evidence_tampering_blocks_release(company_artifact,tmp_path,mutation):
    parent,report,_,token=company_artifact
    generation=report['generation']
    copytree(parent/generation,tmp_path/generation)
    copyfile(parent/'host_key.bin',tmp_path/'host_key.bin')
    copyfile(parent/'owner_token.txt',tmp_path/'owner_token.txt')
    service=CompanyService(tmp_path,generation,owner_token=token)
    caller=service.authenticate(token)
    if mutation=='report':
        (tmp_path/generation/'report.json').write_text('{}')
    else:
        with duckdb.connect(str(tmp_path/generation/'company.duckdb')) as con:
            if mutation=='sql':
                con.execute('CREATE OR REPLACE VIEW reporting_metrics.m01 AS SELECT 999 AS value')
            elif mutation=='custom_sql':
                con.execute('CREATE OR REPLACE VIEW reporting_custom.hiring_to_exit_ratio AS SELECT 999 AS value')
            else:
                con.execute('DELETE FROM reporting.dim_employee WHERE employee_key=100000')
    with pytest.raises(Denied,match='REPORTING_ARTIFACT_CHANGED'):
        service.query(caller)


def test_expired_verification_cannot_release_company_results(company_artifact,monkeypatch):
    from datetime import timedelta
    from src import company_reporting
    _,_,service,token=company_artifact
    class Future(datetime):
        @classmethod
        def now(cls,tz=None):
            return datetime.now(tz)+timedelta(hours=25)
    monkeypatch.setattr(company_reporting,'datetime',Future)
    with pytest.raises(Denied,match='STALE_REPORTING_VERIFICATION'):
        service.query(service.authenticate(token))


def test_concurrent_sessions_preserve_one_disclosure_history(company_artifact):
    from concurrent.futures import ThreadPoolExecutor
    _,_,service,token=company_artifact
    callers=[service.authenticate(token) for _ in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(service.query,callers))
    assert results[0]==results[1]


def test_company_frontend_reads_only_authorized_aggregate_interface():
    import ast
    path=Path(__file__).resolve().parents[1]/'src/company_dashboard.py'
    tree=ast.parse(path.read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):
            assert not any(n.name.startswith(('duckdb','pandas')) for n in node.names)
    assert 'raw.' not in path.read_text(encoding='utf-8') and 'dw.' not in path.read_text(encoding='utf-8')


def test_empty_accepted_ai_does_not_disable_orphan_check(company_artifact):
    checks={r['check_id']:r for r in company_artifact[1]['reporting_quality']['checks']}
    assert checks['DQ-C04']['status']=='PASS'
    assert checks['DQ-C04']['empty_accepted_inputs']
    assert checks['DQ-C11']['status']=='NOT_EVALUATED'
    privacy=checks['DQ-C14']
    assert privacy['status']=='PASS'
    assert privacy['violation_count']==0 and privacy['evidence']==[]
    assert privacy['candidate_count']==len(privacy['candidate_evidence'])>0
    assert privacy['suppression_audit']
    assert {r['metric_id'] for r in privacy['suppression_audit']}=={'M01','M02','M03'}
    assert all(r['disposition']=='SUPPRESSED' for r in privacy['suppression_audit'])
    with connect(company_artifact) as con:
        assert con.execute('SELECT count(*) FROM remediation.privacy_candidates').fetchone()[0]==privacy['candidate_count']
        assert con.execute('SELECT count(*) FROM remediation.privacy_suppression_audit').fetchone()[0]==len(privacy['suppression_audit'])
    assert checks['DQ-C01']['status']=='FAIL'


def test_custom_ratio_matches_verified_company_counts_and_filters(company_artifact):
    from datetime import date
    from decimal import Decimal
    import math
    from src.custom_metrics import select_ratio
    _,_,service,token=company_artifact
    caller=service.authenticate(token)
    catalog=service.query(caller,catalog_only=True)
    engineering=next(key for key,name in catalog['departments'] if name=='Engineering')
    for start,end,departments in [
        (date(2026,1,1),date(2026,9,1),None),
        (date(2026,1,1),date(2026,8,1),None),
        (date(2026,1,1),date(2026,9,1),[engineering]),
    ]:
        product=service.query(caller,start=start,end=end,departments=departments)
        ratio=product['hiring_exit_ratio']
        if product['hires'] is None or product['exits'] is None:
            assert ratio==dict(value=None,calculation_status='PRIVACY_SUPPRESSED')
        else:
            expected=Decimal(product['hires'])/Decimal(product['exits'])
            assert ratio['calculation_status']=='AVAILABLE'
            assert math.isclose(ratio['value'],float(expected),abs_tol=1e-12)
    with connect(company_artifact) as con:
        ids=[r[0] for r in con.execute('SELECT DISTINCT department_id FROM reporting_metrics.m02').fetchall()]
        ratio=select_ratio(con,date(2026,1,1),date(2026,9,1),ids)
        assert ratio['total_hires']==80 and ratio['total_exits']==37
        assert math.isclose(ratio['value'],float(Decimal(80)/Decimal(37)),abs_tol=1e-12)
        assert con.execute('SELECT count(*) FROM reporting_metrics.metric_catalog').fetchone()[0]==28


def test_custom_ratio_cannot_reveal_suppressed_exits(company_artifact):
    from datetime import date
    _,_,service,token=company_artifact
    product=service.query(service.authenticate(token),start=date(2026,9,1),end=date(2026,9,1))
    with connect(company_artifact) as con:
        exits=con.execute("SELECT sum(value) FROM reporting_metrics.m03 WHERE month_start_date=DATE '2026-09-01'").fetchone()[0]
    assert 0<exits<5
    assert product['exits'] is None
    assert product['hiring_exit_ratio']==dict(value=None,calculation_status='PRIVACY_SUPPRESSED')


def test_c14_actual_small_group_exposure_is_a_failure(company_artifact,tmp_path,monkeypatch):
    from src.reporting_quality import evaluate_reporting
    database=tmp_path/'privacy-leak.duckdb'
    copyfile(company_artifact[1]['database'],database)
    # An implementation defect returning the unsafe value must remain a FAIL.
    monkeypatch.setattr(DisclosureLedger,'release',lambda self,key,weights,artifact:sum(weights.values()))
    with duckdb.connect(str(database)) as con:
        for table in ('quality_results','privacy_candidates','privacy_suppression_audit'):
            con.execute(f'DROP TABLE remediation.{table}')
        quality=evaluate_reporting(con,datetime.now(timezone.utc))
    check=next(r for r in quality['checks'] if r['check_id']=='DQ-C14')
    assert check['status']=='FAIL' and check['violation_count']>0
    assert all(0<r['group_size']<r['minimum_group_size'] and r['disposition']=='EXPOSED' for r in check['evidence'])
    assert check['candidate_count']>0


@pytest.mark.parametrize('mutation',[
    "UPDATE reporting_metrics.metric_metadata SET minimum_group_size='1' WHERE metric_id='M01'",
    "UPDATE raw.metric_dictionary SET minimum_group_size='1' WHERE metric_id='M01'",
    'DELETE FROM reporting.fact_headcount_monthly',
])
def test_c14_missing_inputs_or_lowered_threshold_never_pass(company_artifact,tmp_path,mutation):
    from src.reporting_quality import evaluate_privacy
    database=tmp_path/'invalid-privacy.duckdb'
    copyfile(company_artifact[1]['database'],database)
    with duckdb.connect(str(database)) as con:
        for table in ('privacy_candidates','privacy_suppression_audit'):
            con.execute(f'DROP TABLE remediation.{table}')
        con.execute(mutation)
        with pytest.raises(ValueError):
            evaluate_privacy(con)


@pytest.mark.parametrize('address,headers,enabled,allowed',[
    ('127.0.0.1',{'Host':'127.0.0.1:8501','Origin':'http://127.0.0.1:8501'},True,True),
    ('127.0.0.1',{'Host':'localhost:8501','Origin':'http://localhost:8501'},True,True),
    ('0.0.0.0',{'Host':'localhost','Origin':'http://localhost'},True,False),
    ('127.0.0.1',{'Host':'localhost','Origin':'http://localhost'},False,False),
    ('127.0.0.1',{'Host':'evil.example','Origin':'http://evil.example'},True,False),
    ('127.0.0.1',{'Host':'localhost','Origin':'https://evil.example'},True,False),
    ('127.0.0.1',{'Host':'localhost','Origin':'http://localhost','X-Forwarded-For':'127.0.0.1'},True,False),
    ('127.0.0.1',{'Host':'localhost','Origin':'http://localhost','Forwarded':'for=127.0.0.1'},True,False),
    ('127.0.0.1',{},True,False),
])
def test_local_auto_access_requires_host_opt_in_loopback_and_no_proxy(address,headers,enabled,allowed):
    from src.workforce_runtime import local_owner_allowed
    assert local_owner_allowed(address,headers,enabled)==allowed


def test_solver_failure_and_inexact_witnesses_fail_closed(monkeypatch):
    from types import SimpleNamespace
    from src import workforce_privacy
    universe=tuple(str(i) for i in range(20))
    queries=[{str(i):1 for i in range(10)},{str(i):1 for i in range(1,11)}]
    workforce_privacy._count_witnesses.cache_clear()
    monkeypatch.setattr(workforce_privacy,'milp',lambda *a,**kw:SimpleNamespace(x=None))
    assert not workforce_privacy.count_witnesses(universe,queries,5)
    workforce_privacy._count_witnesses.cache_clear()


def test_total_cannot_reveal_small_complement():
    with duckdb.connect() as con:
        guard=DisclosureLedger(con,set(map(str,range(20))))
        assert guard.release('all',{str(i):1 for i in range(20)},'test')==20
        assert guard.release('almost-all',{str(i):1 for i in range(19)},'test') is None


def test_local_owner_workflow_and_five_questions(company_artifact,monkeypatch):
    from streamlit.testing.v1 import AppTest
    from src import workforce_runtime,company_dashboard
    _,_,service,token=company_artifact
    monkeypatch.setattr(workforce_runtime,'company_resource',lambda:service)
    monkeypatch.setattr(company_dashboard,'company_resource',lambda:service)
    monkeypatch.setattr(company_dashboard,'local_owner_session',lambda s:s.authenticate(token))
    app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py'),default_timeout=180).run()
    assert not app.exception and not app.text_input
    assert [m.value for m in app.metric]==['441','+43','+10.8%','80','37','2.16']
    assert all(q in [h.value for h in app.subheader] for q in company_dashboard.QUESTIONS)
    assert not app.warning
    assert len(app.get('plotly_chart'))==6


def test_rotated_owner_credential_invalidates_cached_session(company_artifact,tmp_path):
    parent,report,_,token=company_artifact
    copytree(parent/report['generation'],tmp_path/report['generation'])
    copyfile(parent/'host_key.bin',tmp_path/'host_key.bin')
    copyfile(parent/'owner_token.txt',tmp_path/'owner_token.txt')
    service=CompanyService(tmp_path,report['generation'],owner_token=token)
    caller=service.authenticate(token)
    (tmp_path/'owner_token.txt').write_text('rotated-private-owner-token-that-is-long-enough')
    with pytest.raises(Denied,match='OWNER_CREDENTIAL_ROTATED'):
        service.query(caller)
