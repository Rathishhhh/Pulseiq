"""Source-corroborated corrections and immutable generation publication."""
from datetime import datetime,timedelta,timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from shutil import copyfile

import duckdb
import pytest

from src.reporting_remediation import build
from src.reporting_corrections import correct_postings
from src.company_reporting import CompanyService
from src.attendance_reporting import CompanyAttendanceService
from src.metric_governance import Denied
from src.verify_reporting import verify

ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def corrected(tmp_path_factory):
    parent=tmp_path_factory.mktemp('corrected-company')
    report=build(parent,corrections=True)
    return parent,report


def connection(corrected):
    return duckdb.connect(corrected[1]['database'],read_only=True)


def test_paired_posting_matches_independent_payroll_accounts_all_months(corrected):
    with connection(corrected) as c:
        rows=c.execute("SELECT line_id,debit,credit FROM reporting.fact_ledger WHERE line_id IN ('JL-005614','JL-005643') ORDER BY 1").fetchall()
        assert rows==[('JL-005614',Decimal('19873074.18'),Decimal(0)),('JL-005643',Decimal(0),Decimal('47043478.45'))]
        assert c.execute("SELECT sum(employer_cost) FROM reporting.fact_payroll WHERE period_end_date='2026-06-30'").fetchone()[0]==Decimal('54664233.35')
        assert c.execute("SELECT sum(debit-credit) FROM reporting.fact_ledger WHERE posting_period='2026-06' AND account_code IN ('5001','5002','5003','5004','5005')").fetchone()[0]==Decimal('54664233.35')
        assert c.execute('SELECT count(*) FROM remediation.metric_limitations').fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM reporting.fact_ledger').fetchone()[0]==c.execute('SELECT count(*) FROM dw.fact_ledger').fetchone()[0]
        assert c.execute('SELECT count(*) FROM(SELECT entry_id FROM reporting.fact_ledger GROUP BY 1 HAVING abs(sum(debit-credit))>.005)').fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM reporting_metrics.m17 WHERE value IS NULL').fetchone()[0]==0
        assert verify(c)['passed']


def test_noncorroborated_variance_is_not_repaired(corrected,tmp_path):
    db=tmp_path/'uncorroborated.duckdb';copyfile(corrected[1]['database'],db)
    with duckdb.connect(str(db)) as c:
        c.execute("UPDATE reporting.fact_ledger SET debit=debit+100 WHERE line_id='JL-005614'")
        before=c.execute("SELECT debit FROM reporting.fact_ledger WHERE line_id='JL-005614'").fetchone()[0]
        assert correct_postings(c)==[]
        assert c.execute("SELECT debit FROM reporting.fact_ledger WHERE line_id='JL-005614'").fetchone()[0]==before


def test_reporting_c01_passes_without_changing_original_quality(corrected):
    report=corrected[1]
    assert report['reporting_quality']['counts']==dict(PASS=13,FAIL=0,ERROR=0,NOT_EVALUATED=1)
    assert report['reporting_quality']['gate']=='BLOCK'
    assert next(r for r in report['reporting_quality']['checks'] if r['check_id']=='DQ-C01')['status']=='PASS'
    assert next(r for r in report['original_quality']['checks'] if r['check_id']=='DQ-C01')['status']=='FAIL'
    assert report['reporting_quality']['attendance_scope']['status']=='SOURCE_CHECKS_PASS_PRIVACY_REQUIRED'


def test_all_exit_month_warning_resolutions_are_independently_bounded(corrected):
    with connection(corrected) as c:
        assert len(corrected[1]['corrections']['attendance_resolved'])==81
        assert c.execute("SELECT count(*) FROM remediation.excluded_records WHERE reason='ATTENDANCE_AFTER_EXIT_MONTH'").fetchone()[0]==4
        assert c.execute("SELECT count(*) FROM reporting.fact_attendance_monthly WHERE _wh_reference_status<>'RESOLVED'").fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM reporting_metrics.m13 WHERE source_warning_rows>0').fetchone()[0]==0
        assert c.execute('''SELECT count(*) FROM reporting.fact_attendance_monthly r JOIN dw.fact_attendance_monthly d USING(attendance_fact_id)
            WHERE r.present_days<>d.present_days OR r.scheduled_days<>d.scheduled_days OR r.half_days_unpaid<>d.half_days_unpaid''').fetchone()[0]==0
        assert c.execute('''SELECT count(*) FROM reporting_metrics.m13 r JOIN metrics.m13 d USING(department_id,month_start_date)
            WHERE r.value IS DISTINCT FROM d.value AND r.source_rows=d.source_rows''').fetchone()[0]==0


def test_seven_maternity_durations_keep_source_values_and_record_all_comparators(corrected):
    cases=corrected[1]['corrections']['leave_durations']
    assert len(cases)==7 and sum(r['difference'] for r in cases)==34
    assert all(r['calendar_days']==182 and r['weekday_days']==130 and r['recorded_days']==130 for r in cases)
    assert {r['working_days'] for r in cases}=={121,122,124,125,126,129}
    assert all(r['leave_type_code']=='ML' and r['decision']=='RETAIN_RECORDED_DURATION' for r in cases)
    with connection(corrected) as c:
        assert c.execute('''SELECT count(*) FROM reporting.fact_leave r JOIN dw.fact_leave d USING(leave_request_id) WHERE r.days IS DISTINCT FROM d.days''').fetchone()[0]==0
        assert c.execute("SELECT count(*) FROM reporting.fact_leave WHERE _wh_reference_status<>'RESOLVED'").fetchone()[0]==0


def test_nine_version_crossings_have_same_department_and_no_double_count(corrected):
    cases=corrected[1]['corrections']['leave_history']
    assert len(cases)==9 and all(r['status']=='CONTIGUOUS_SAME_DEPARTMENT' for r in cases)
    for r in cases:
        assert r['before_days']==r['after_days']
        assert {s['department_id'] for s in r['segments']}=={r['department_id']}
        assert sum((s['segment_end']-s['segment_start']).days+1 for s in r['segments'])==(r['end_date']-r['start_date']).days+1
    with connection(corrected) as c:
        count,total=c.execute('SELECT count(*),sum(recorded_days) FROM reporting_history.leave_department_allocation').fetchone()
        assert (count,total)==c.execute("SELECT count(*),sum(days) FROM reporting.fact_leave WHERE status='Approved'").fetchone()
        assert c.execute('SELECT count(*) FROM(SELECT leave_request_id FROM reporting_history.leave_department_allocation GROUP BY 1 HAVING count(*)>1)').fetchone()[0]==0


def test_historical_risk_recovery_preserves_original_quarantine_and_dates(corrected):
    risk=corrected[1]['corrections']['risk']
    assert (risk['raw'],risk['accepted_historical'],risk['quarantined'],risk['current'])==(430,425,5,0)
    with connection(corrected) as c:
        assert c.execute('SELECT count(*) FROM quarantine.fact_attrition_risk').fetchone()[0]==430
        assert c.execute('SELECT count(*) FROM reporting_history.fact_attrition_risk WHERE as_of_date<>DATE \'2026-09-30\'').fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM reporting.fact_attrition_risk').fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM reporting_history.fact_anomaly').fetchone()[0]==405
        assert c.execute('SELECT count(*) FROM reporting.fact_anomaly').fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM remediation.risk_cohort_review').fetchone()[0]==430
        assert c.execute("SELECT count(*) FROM remediation.risk_cohort_review WHERE decision LIKE 'QUARANTINED%'").fetchone()[0]==5
        assert c.execute('''SELECT count(*) FROM reporting_history.fact_attrition_risk h JOIN raw.fact_attrition_risk r USING(prediction_id)
            WHERE h.as_of_date::VARCHAR<>r.as_of_date OR h.risk_score_12m<>cast(r.risk_score_12m AS DECIMAL(38,6))''').fetchone()[0]==0
    check=next(r for r in corrected[1]['reporting_quality']['checks'] if r['check_id']=='DQ-C11')
    assert check['status']=='NOT_EVALUATED' and check['violation_count']==0


@pytest.mark.parametrize('offset,expected',[(timedelta(),None),(timedelta(days=-2),'STALE_REPORTING_VERIFICATION'),(timedelta(days=2),'STALE_REPORTING_VERIFICATION')])
def test_genuine_freshness_and_future_rejection_without_rewriting_evidence(corrected,offset,expected):
    parent,report=corrected
    service=CompanyService(parent,report['generation'],owner_token=(parent/'owner_token.txt').read_text())
    caller=service.authenticate((parent/'owner_token.txt').read_text())
    stamp=service.report['evaluated_at']
    service.report['evaluated_at']=(datetime.now(timezone.utc)+offset).isoformat()
    if expected:
        with pytest.raises(Denied,match=expected):service._check(caller)
    else:service._check(caller)
    assert json.loads((service.generation/'report.json').read_text())['evaluated_at']==stamp


def test_failed_candidate_never_replaces_active_pointer(corrected,tmp_path,monkeypatch):
    parent=tmp_path/'publication';parent.mkdir()
    (parent/'latest.json').write_text('{"generation":"preserved"}')
    before=(parent/'latest.json').read_bytes()
    monkeypatch.setattr('src.verify_reporting.verify',lambda con:dict(passed=False))
    with pytest.raises(ValueError,match='verification failed'):build(parent,corrections=True)
    assert (parent/'latest.json').read_bytes()==before
    assert len(list(parent.glob('*/metric_verification_failure.json')))==1


def test_do_not_activate_build_preserves_existing_pointer(tmp_path):
    (tmp_path/'latest.json').write_text('{"generation":"preserved"}')
    before=(tmp_path/'latest.json').read_bytes()
    report=build(tmp_path,corrections=True,activate=False)
    assert (tmp_path/'latest.json').read_bytes()==before
    assert (tmp_path/report['generation']/'manifest.json').exists()


def test_actual_company_adapter_authorizes_only_safe_values_and_filters(corrected):
    from datetime import date
    from src.attendance_charts import insights
    from src.reporting_integrity import check_ledger
    parent,report=corrected
    token=(parent/'owner_token.txt').read_text()
    authority=CompanyService(parent,report['generation'],owner_token=token)
    service=CompanyAttendanceService(authority)
    with pytest.raises(Denied):authority.authenticate('wrong')
    caller=authority.authenticate(token)
    meta=service.query(caller,catalog_only=True)
    assert len(meta['departments'])==10
    assert any(label=='Other departments' for _,label in meta['departments'])
    full=service.query(caller)
    assert full['synthetic'] is False and full['global_gate']=='BLOCK'
    assert full['totals']['attendance_rate'] is not None
    assert all(r['m13_denominator'] is None and r['calendar_comparison'] is None for r in full['monthly'])
    assert len(insights(full))==3
    with connection(corrected) as c:
        expected=dict(c.execute('''SELECT date_trunc('month',period_end_date)::DATE,
            (sum(present_days)+.5*sum(half_days_unpaid))/sum(scheduled_days)
            FROM reporting.fact_attendance_monthly WHERE period_end_date>='2026-01-01' GROUP BY 1''').fetchall())
        for row in full['monthly']:
            assert float(row['attendance_rate'])==pytest.approx(expected[row['month']])
        leave=dict(c.execute("SELECT date_trunc('month',start_date)::DATE,sum(days) FROM reporting.fact_leave WHERE status='Approved' GROUP BY 1").fetchall())
        for row in full['monthly']:
            if row['leave_days'] is not None:assert row['leave_days']==leave[row['month']]
    department=meta['departments'][0][0]
    selected=service.query(caller,departments=[department],start=date(2026,1,1),end=date(2026,8,1))
    assert len(selected['monthly'])==8 and selected['selected_departments']==[department]
    # PQ-06 permits demonstrably safe department observations. The former
    # blanket-None expectation predated fixed leave blocks and their protected
    # complement. Reconcile the authorized result independently, rather than
    # treating any returned number as evidence of correct disclosure handling.
    with connection(corrected) as c:
        expected=c.execute('''SELECT sum(f.days) FROM reporting.fact_leave f
            JOIN reporting.dim_employee e USING(employee_key)
            WHERE f.status='Approved' AND e.department_id=?
            AND f.start_date>=DATE '2026-01-01' AND f.start_date<DATE '2026-09-01' ''',[department]).fetchone()[0]
        contributors=c.execute('''SELECT date_trunc('month',f.start_date),
            CASE WHEN f.leave_type_code IN ('CL','SL') THEN f.leave_type_code ELSE '_OTHER_LEAVE_' END,
            count(DISTINCT f.employee_id),sum(f.days) FROM reporting.fact_leave f
            JOIN reporting.dim_employee e USING(employee_key)
            WHERE f.status='Approved' AND f.days>0 AND e.department_id=?
            AND f.start_date>=DATE '2026-01-01' AND f.start_date<DATE '2026-09-01'
            GROUP BY 1,2''',[department]).fetchall()
    assert department=='D01' and expected==Decimal(1131)
    assert len(contributors)==24 and all(n>=5 and days>n for _,_,n,days in contributors)
    assert selected['totals']['leave_days']==expected
    assert selected['totals']['calculation_status']['leave_days']=='AVAILABLE'
    assert sum(r['days'] for r in selected['totals']['leave_by_type'])==expected
    assert insights(selected)!=insights(full)
    with pytest.raises(Denied,match='UNAUTHORIZED_SCOPE'):service.query(caller,departments=['D00'])
    with pytest.raises(Denied,match='INVALID_PERIOD'):service.query(caller,start=date(2030,1,1))
    with duckdb.connect(str(parent/'privacy_ledger.duckdb'),read_only=True) as c:
        c.execute("SET TimeZone='UTC'")
        check_ledger(parent,c)
        rows=c.execute('SELECT family,count(*) FROM pq06_quantitative_atoms GROUP BY 1').fetchall()
        assert dict(rows)['attendance']==180
    # Repeated and overlapping requests neither refine atoms nor append rows.
    service.query(caller,start=date(2026,2,1),end=date(2026,9,1))
    with duckdb.connect(str(parent/'privacy_ledger.duckdb'),read_only=True) as c:
        assert dict(c.execute('SELECT family,count(*) FROM pq06_quantitative_atoms GROUP BY 1').fetchall())==dict(rows)


def test_new_numeric_history_is_covered_by_signed_integrity(corrected,tmp_path):
    from src.reporting_integrity import check_ledger
    parent,report=corrected
    token=(parent/'owner_token.txt').read_text()
    authority=CompanyService(parent,report['generation'],owner_token=token)
    CompanyAttendanceService(authority).query(authority.authenticate(token),catalog_only=True)
    target=tmp_path/'tampered';target.mkdir()
    for name in ['privacy_ledger.duckdb','privacy_receipt.json','host_key.bin']:
        copyfile(parent/name,target/name)
    with duckdb.connect(str(target/'privacy_ledger.duckdb')) as c:
        c.execute("UPDATE pq06_quantitative_atoms SET approved_json='[]'")
        with pytest.raises(Denied,match='DISCLOSURE_HISTORY_INTEGRITY'):check_ledger(target,c)


def test_company_leave_small_groups_and_filter_complements_remain_restricted(corrected):
    """A safe Engineering total must not authorize a protected native remainder."""
    from datetime import date
    from src.reporting_integrity import check_ledger,ledger_state
    parent,report=corrected;token=(parent/'owner_token.txt').read_text()
    authority=CompanyService(parent,report['generation'],owner_token=token)
    service=CompanyAttendanceService(authority);caller=authority.authenticate(token)
    full=service.query(caller)
    native={d for d,_ in full['departments'] if not d.startswith('_PQ06_')}
    with connection(corrected) as c:
        candidates=c.execute('''SELECT e.department_id,date_trunc('month',f.start_date)::DATE,
            f.leave_type_code,count(DISTINCT f.employee_id) n,sum(f.days)
            FROM reporting.fact_leave f JOIN reporting.dim_employee e USING(employee_key)
            WHERE f.status='Approved' AND f.days>0 AND f.leave_type_code IN ('CL','SL')
            AND f.start_date>=DATE '2026-01-01' AND f.start_date<DATE '2026-09-01'
            GROUP BY 1,2,3 HAVING n BETWEEN 1 AND 4 ORDER BY 1,2,3''').fetchall()
    d,month,code,n,days=next(row for row in candidates if row[0] in native)
    assert 1<=n<5 and days>0
    engineering=service.query(caller,departments=['D01'],start=date(2026,1,1),end=date(2026,8,1))
    assert engineering['totals']['leave_days']==Decimal(1131)
    with duckdb.connect(str(parent/'privacy_ledger.duckdb'),read_only=True) as c:
        c.execute("SET TimeZone='UTC'");check_ledger(parent,c);before=ledger_state(c)
    protected=service.query(caller,departments=[d],start=month,end=month)
    complement=service.query(caller,departments=[k for k,_ in full['departments'] if k!=d],start=month,end=month)
    company=service.query(caller,start=month,end=month)
    for product in [protected,complement]:
        assert next(t['days'] for t in product['totals']['leave_by_type'] if t['code']==code) is None
        assert product['totals']['leave_days'] is None
        assert product['totals']['calculation_status']['leave_days']=='QUANTITATIVE_PRIVACY_WITHHELD'
        assert product['totals']['attendance_rate'] is not None
    assert next(t['days'] for t in company['totals']['leave_by_type'] if t['code']==code) is not None
    assert company['totals']['leave_days'] is not None
    service.query(caller,departments=[d],start=month,end=month)
    with duckdb.connect(str(parent/'privacy_ledger.duckdb'),read_only=True) as c:
        c.execute("SET TimeZone='UTC'");check_ledger(parent,c)
        assert ledger_state(c)==before


def test_attendance_scope_cannot_omit_or_fail_a_required_check(corrected):
    parent,report=corrected
    token=(parent/'owner_token.txt').read_text()
    authority=CompanyService(parent,report['generation'],owner_token=token)
    service=CompanyAttendanceService(authority);caller=authority.authenticate(token)
    scope=authority.report['reporting_quality']['attendance_scope']
    for check in list(scope['checks']):
        before=scope['checks'][check]
        scope['checks'][check]='FAIL'
        with pytest.raises(Denied,match='SCOPED_QUALITY_BLOCKED'):service.query(caller)
        scope['checks'][check]=before
