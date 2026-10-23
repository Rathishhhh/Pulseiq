"""B5 real full-quality authorization, privacy and adversarial request sequences."""
from datetime import datetime, timedelta, timezone
import json
import secrets
from shutil import copyfile, copytree

import duckdb
import pytest

from governance_fixtures import build_valid_project
from src.dq import run_quality, data_fingerprint
from src.dq_privacy import query_private, PrivacyError
from src.metric_catalog import load_metric_dictionary, METRIC_IDS
from src.metric_governance import (ReportingService, Product, Principal, POLICIES, Denied,
    _valid_population, validate_definitions, validate_quality_evidence)
from src.metrics import query_metric, deploy_metrics, MetricReleaseBlocked, SQL_DIR
from src.verify_metrics import _quality_snapshot

KEY = secrets.token_bytes(32)  # Ephemeral synthetic host key; never a real credential.


def service(db,mid='M01',period='2026-09-01',principal=None,clock=None,partition=None):
    p=principal or Principal('synthetic-analyst',frozenset({mid}),frozenset({POLICIES[mid].confidentiality}))
    options=dict(signing_key=KEY,session_validator=lambda token:p if token=='synthetic-session' else None)
    if clock is not None:
        options['clock']=clock
    return ReportingService(db,Product(mid,period,partition),**options)


def ask(s,db,mid='M01',filters=None,group_by=None,caller=None):
    if group_by is None:
        group_by=(POLICIES[mid].partition,) if POLICIES[mid].partition else ()
    return query_metric(db,mid,group_by,filters,service=s,
                        caller=caller if caller is not None else s.authenticate('synthetic-session'))


def rejected(call,codes=None):
    sentinel=object();response=sentinel
    with pytest.raises((Denied,MetricReleaseBlocked)) as caught:
        response=call()
    assert response is sentinel
    message=str(caught.value)
    assert len(message)<110 and 'SELECT' not in message and 'EMP-' not in message
    assert 'gross_pay' not in message and 'risk_score' not in message
    if codes:
        assert message in codes
    return message


@pytest.fixture(scope='session')
def valid_seed(tmp_path_factory):
    return build_valid_project(tmp_path_factory.mktemp('b5-real-quality'))


@pytest.fixture(scope='session')
def approved_seed(valid_seed,tmp_path_factory):
    db=tmp_path_factory.mktemp('b5-approved')/'approved.duckdb';copyfile(valid_seed,db)
    s=service(db);receipt=s.prepare_release()
    with duckdb.connect(str(db),read_only=True) as c:
        report=json.loads(c.execute('SELECT report_json FROM dq.dq_runs WHERE dq_run_id=?',[receipt['quality_run']]).fetchone()[0])
        assert report['counts']=={'PASS':14,'FAIL':0,'ERROR':0,'NOT_EVALUATED':0}
        assert report['engineering']['status']=='PASS' and report['policy']=='all'
        assert c.execute("SELECT sum(rows_quarantined) FROM audit.table_counts").fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM dw.fact_attrition_risk').fetchone()[0]==10
    return db


@pytest.fixture
def approved(approved_seed,tmp_path):
    db=tmp_path/'approved.duckdb';copyfile(approved_seed,db)
    return db,service(db)


def test_real_quality_approval_and_primary_suppression(approved):
    db,s=approved
    response=ask(s,db)
    assert response['status']=='CERTIFIED'
    assert {r['department_id']:r['value'] for r in response['rows']}=={'D02':5,'D03':9,'D04':10}
    assert all(set(r)=={'department_id','value','status'} for r in response['rows'])
    assert 'contributor' not in json.dumps(response) and 'employee_id' not in json.dumps(response)


@pytest.mark.parametrize('department,expected',[('D01',None),('D02',5),('D03',9),('D04',10),('D05',None),('NO_SUCH',None)])
def test_filters_before_counts_and_no_hidden_keys(approved,department,expected):
    db,s=approved;answer=ask(s,db,filters={'department_id':department})
    if expected is None:
        assert answer['rows']==[] and answer['status']=='WITHHELD'
        assert department not in json.dumps(answer)
    else:
        assert answer['rows'][0]['value']==expected


@pytest.mark.parametrize('minimum,size,expected',[(5,4,False),(5,5,True),(10,9,False),(10,10,True),(5,0,False)])
@pytest.mark.parametrize('unit',['employees','tasks'])
def test_actual_distinct_threshold_boundaries(minimum,size,expected,unit):
    assert _valid_population([f'{unit}-{i}' for i in range(size)],minimum)==expected


@pytest.mark.parametrize('identities',[['A']*10,['A','B',None,'C','D'],['A','B','','C','D'],['A','B',' ','C','D'],[]])
def test_null_empty_and_duplicate_identities_never_authorize(identities):
    assert not _valid_population(identities,5)


def test_all28_policies_exactly_match_official_registry():
    definitions=load_metric_dictionary()
    assert tuple(POLICIES)==METRIC_IDS and len(definitions)==28
    for row in definitions:
        p=POLICIES[row['metric_id']]
        assert (p.minimum,p.unit)==(row['minimum_subjects'],row['count_unit'])
    assert sum(p.minimum is None for p in POLICIES.values())==9


@pytest.mark.parametrize('mutation',[
    "UPDATE metrics.metric_metadata SET minimum_subjects=1 WHERE metric_id='M01'",
    "UPDATE metrics.metric_metadata SET minimum_group_size='1' WHERE metric_id='M01'",
    "UPDATE metrics.metric_metadata SET minimum_subjects=NULL WHERE metric_id='M01'",
    "UPDATE metrics.metric_metadata SET implementation_status='PARTIAL_IMPLEMENTATION' WHERE metric_id='M20'",
    "UPDATE metrics.metric_metadata SET availability_status='AVAILABLE_INTERNAL' WHERE metric_id='M28'",
    "UPDATE metrics.metric_metadata SET owner_team='Forged' WHERE metric_id='M01'",
    "UPDATE metrics.metric_metadata SET formula='Forged' WHERE metric_id='M01'",
    "UPDATE metrics.metric_metadata SET release_status='ALLOW'",
    "DELETE FROM metrics.metric_metadata WHERE metric_id='M01'",
    "CREATE OR REPLACE VIEW metrics.metric_catalog AS SELECT * FROM metrics.metric_metadata WHERE metric_id<>'M28'",
    "UPDATE metrics.metric_builds SET bundle_fingerprint='Forged'",
    "CREATE OR REPLACE VIEW metrics.m01 AS SELECT department_id,month_start_date,month_end,999999 AS value,calculation_status FROM metrics.m02",
])
def test_metadata_view_and_bundle_tampering_rejected(approved,mutation):
    db,s=approved
    with duckdb.connect(str(db)) as c:c.execute(mutation)
    rejected(lambda:ask(s,db))


@pytest.mark.parametrize('mutation',[
    "UPDATE dq.dq_runs SET gate_decision='BLOCK'",
    "UPDATE dq.dq_runs SET mode='query'",
    "UPDATE dq.dq_runs SET report_json=replace(report_json,'ALLOW','BLOCK')",
    "DELETE FROM dq.dq_results WHERE check_id='DQ-C13'",
    "UPDATE dq.dq_results SET check_version='forged' WHERE check_id='DQ-C01'",
    "UPDATE dq.dq_results SET severity='Warning' WHERE check_id='DQ-C01'",
    "UPDATE dq.dq_check_versions SET sql_text='SELECT 1' WHERE check_id='DQ-C01'",
    "UPDATE dq.dq_results SET result_status='NOT_EVALUATED' WHERE check_id<>'DQ-C14'",
    "DELETE FROM dq.dq_runs",
    "UPDATE metrics.release_approvals SET signature=repeat('0',64)",
    "UPDATE metrics.release_approvals SET signature='ALLOW',payload_json='{\"gate_decision\":\"ALLOW\"}'",
    "UPDATE metrics.release_approvals SET payload_json=replace(payload_json,'2026-09-01','2026-08-01')",
    "UPDATE metrics.reporting_product SET manifest_json=replace(manifest_json,'M01','M09')",
])
def test_forged_partial_missing_and_tampered_evidence_rejected(approved,mutation):
    db,s=approved
    with duckdb.connect(str(db)) as c:c.execute(mutation)
    rejected(lambda:ask(s,db))


@pytest.mark.parametrize('mutation',[
    "UPDATE raw.fact_payroll SET employer_cost='999'",
    "UPDATE dw.fact_payroll SET employer_cost=999",
    "UPDATE audit.warehouse_runs SET pq01_run_id='different-snapshot'",
    "UPDATE audit.pipeline_runs SET status='FAILED'",
    "UPDATE raw.fact_task SET task_id=NULL",
])
def test_source_warehouse_and_identity_changes_invalidate(approved,mutation):
    db,s=approved
    with duckdb.connect(str(db)) as c:c.execute(mutation)
    rejected(lambda:ask(s,db))


def test_stale_approval_and_future_clock_fail_closed(approved):
    db,s=approved
    with duckdb.connect(str(db),read_only=True) as c:
        report=json.loads(c.execute('SELECT report_json FROM dq.dq_runs').fetchone()[0])
    t=datetime.fromisoformat(report['evaluation_at'])
    for instant in (t+timedelta(hours=25),t-timedelta(seconds=10)):
        expired=service(db,clock=lambda:instant)
        rejected(lambda:ask(expired,db),{'STALE_QUALITY_OR_LOAD'})


def test_changed_quality_code_invalidates(approved,monkeypatch):
    db,s=approved
    monkeypatch.setattr(ReportingService,'_quality_code',staticmethod(lambda:'changed-version'))
    rejected(lambda:ask(s,db),{'APPROVAL_VERSION_MISMATCH'})


def test_changed_metric_sql_invalidates_without_editing_official_files(approved,tmp_path,monkeypatch):
    db,s=approved;folder=tmp_path/'sql';copytree(SQL_DIR,folder)
    (folder/'M01.sql').write_text((folder/'M01.sql').read_text()+'\n-- new version\n')
    monkeypatch.setattr('src.metrics.SQL_DIR',folder)
    rejected(lambda:ask(s,db),{'DEFINITION_INTEGRITY'})


def test_c14_only_allow_cannot_replace_full_evidence(approved):
    db,s=approved
    report=run_quality(db,mode='query',policy='all')
    assert report['gate_decision']=='ALLOW' and report['selected_count']==1
    rejected(lambda:ask(s,db),{'QUALITY_EVIDENCE_CHANGED'})


def test_missing_full_approval(valid_seed,tmp_path):
    db=tmp_path/'unapproved.duckdb';copyfile(valid_seed,db);s=service(db)
    rejected(lambda:ask(s,db))


def test_critical_and_warning_failures_cannot_be_sealed(valid_seed,tmp_path):
    # Actual invalid synthetic source payloads, rebuilt through genuine ETL/warehouse.
    from src.etl import run_pipeline
    from src.warehouse import build_warehouse
    import csv
    def edit_file(path, column, value):
        with path.open(encoding='utf-8',newline='') as f:
            reader=csv.DictReader(f);header=reader.fieldnames;rows=list(reader)
        rows[0][column]=value
        with path.open('w',encoding='utf-8',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=header);writer.writeheader();writer.writerows(rows)
    for column,value in [('employer_cost','999'),('lop_days','3')]:
        root=tmp_path/column;source=root/'03_Data/csv'
        copytree(valid_seed.parent/'03_Data',root/'03_Data')
        edit_file(source/'fact_payroll.csv',column,value)
        if column=='lop_days':
            edit_file(source/'fact_attendance_monthly.csv','unpaid_absence_days','1')
        db=root/'invalid.duckdb'
        run_pipeline(source_dir=source,workbook=source.parent/'PulseIQ_Dataset.xlsx',database=db,log_dir=root/'etl')
        build_warehouse(db,root/'wh');deploy_metrics(db,stage='B4');s=service(db)
        rejected(lambda:s.prepare_release(),{'FULL_QUALITY_BLOCKED'})
        with duckdb.connect(str(db),read_only=True) as c:
            r=json.loads(c.execute('SELECT report_json FROM dq.dq_runs').fetchone()[0])
            assert r['gate_decision']=='BLOCK'
            assert c.execute('SELECT count(*) FROM metrics.release_approvals').fetchone()[0]==0


@pytest.mark.parametrize('caller',[None,{},'admin',{'role':'admin'},object()])
def test_client_roles_and_manipulated_callers_are_not_authentication(approved,caller):
    db,s=approved
    rejected(lambda:query_metric(db,'M01',('department_id',),service=s,caller=caller),{'UNAUTHENTICATED'})


def test_unknown_session_metric_scope_and_confidentiality(approved):
    db,s=approved
    rejected(lambda:s.authenticate('bad-session'),{'UNAUTHENTICATED'})
    caller=s.authenticate('synthetic-session')
    for mid in ('M09','M16','M27','M01; SELECT * FROM dw.fact_payroll','M99'):
        rejected(lambda:query_metric(db,mid,service=s,caller=caller),{'UNAUTHORIZED_SCOPE'})
    p=Principal('limited',frozenset({'M01'}),frozenset())
    rejected(lambda:ask(service(db,principal=p),db),{'UNAUTHORIZED_SCOPE'})


@pytest.mark.parametrize('mid',['M16','M17','M18','M19','M20','M21','M26','M27','M28'])
def test_financial_and_prediction_confidentiality_required(valid_seed,mid):
    p=Principal('workforce-only',frozenset({mid}),frozenset({'workforce'}))
    period='2026-09-30' if mid in ('M20','M21') else '2026-09-01'
    s=service(valid_seed,mid,period,principal=p)
    rejected(lambda:ask(s,valid_seed,mid),{'UNAUTHORIZED_SCOPE'})


@pytest.mark.parametrize('mid',['M17','M18','M19','M20'])
def test_partition_limited_principal_cannot_request_native_company_finance(valid_seed,mid,monkeypatch):
    p=Principal('department-finance',frozenset({mid}),frozenset({'financial'}),frozenset({'D04'}))
    period='2026-09-30' if mid=='M20' else '2026-09-01'
    s=service(valid_seed,mid,period,principal=p);caller=s.authenticate('synthetic-session')
    def no_connection(*args,**kwargs):raise AssertionError('invalid scope reached database')
    monkeypatch.setattr(duckdb,'connect',no_connection)
    rejected(lambda:query_metric(valid_seed,mid,service=s,caller=caller),{'UNAUTHORIZED_SCOPE'})


@pytest.mark.parametrize('group,filters',[
    ((),{}),(('department_id','gender'),{}),(('employee_id',),{}),(('department_id','department_id'),{}),
    (('department_id',),{'employee_id':'EMP-1019'}),(('department_id',),{'gender':'Male'}),
    (('department_id',),{'month_start_date':'2026-08-01'}),(('department_id',),{'date_range':['a','b']}),
    (('department_id',),{'department_id':['D01','D02']}),(('department_id',),{'department_id':None}),
    (('department_id',),{'department_id':"D01' OR 1=1 --"}),
    (('department_id',),{'department_id':{'$ne':'D01'}}),
    (('department_id',),{'sql':'SELECT * FROM dw.fact_payroll'}),
])
def test_repeated_differencing_sequence_rejects_all_unsafe_patterns(approved,group,filters):
    db,s=approved
    visible=ask(s,db)
    assert len(visible['rows'])==3
    rejected(lambda:ask(s,db,group_by=group,filters=filters))
    assert ask(s,db)==visible
    assert ask(s,db,filters={'department_id':'D01'})['rows']==[]
    assert ask(s,db,filters={'department_id':'D05'})['rows']==[]


def test_partition_authorization_and_empty_scope(approved):
    db,_=approved
    p=Principal('manager',frozenset({'M01'}),frozenset({'workforce'}),frozenset({'D02'}))
    s=service(db,principal=p)
    assert [r['department_id'] for r in ask(s,db)['rows']]==['D02']
    rejected(lambda:ask(s,db,filters={'department_id':'D04'}),{'UNAUTHORIZED_SCOPE'})
    p=Principal('nobody',p.metrics,p.confidentiality,frozenset())
    assert ask(service(db,principal=p),db)['rows']==[]


def test_product_cannot_change_across_instances_periods_metrics_or_keys(approved):
    db,_=approved
    for mid,period in [('M01','2026-08-01'),('M09','2026-09-01')]:
        s=service(db,mid,period)
        rejected(lambda:s.prepare_release(),{'PRODUCT_INTEGRITY'})
    s=ReportingService(db,Product('M01','2026-09-01'),signing_key=secrets.token_bytes(32),session_validator=lambda t:None)
    rejected(lambda:s.prepare_release(),{'PRODUCT_INTEGRITY'})


@pytest.mark.parametrize('mid,period,partition,expected',[
    ('M13','2026-09-01',None,.9),('M14','2026-09-01',None,1/18),
    ('M16','2026-09-01',None,2000),('M17','2026-09-01',None,1000),
    ('M18','2026-09-01',None,50),('M19','2026-09-01',None,50),
    ('M20','2026-09-30',None,100/118*90),
    ('M21','2026-09-30',None,100),('M22','SP-01',None,62.5),
    ('M23','SP-01',None,100),('M24','SP-01','T01',19),('M25','SP-01',None,1),
    ('M26','2026-09-01',None,0),
])
def test_supported_native_aggregates_and_provisional_labels(valid_seed,tmp_path,mid,period,partition,expected):
    db=tmp_path/'positive.duckdb';copyfile(valid_seed,db)
    s=service(db,mid,period,partition=partition);s.prepare_release()
    answer=ask(s,db,mid)
    assert answer['rows'] and all(r['value']==pytest.approx(expected) for r in answer['rows'])
    label='PROVISIONAL_NOT_CERTIFIED' if mid in ('M22','M23','M24','M25','M26') else 'CERTIFIED'
    assert answer['status']==label and all(r['status']==label for r in answer['rows'])
    assert not any(k in json.dumps(answer,default=str) for k in ('candidate_value','employee_id','risk_score','numerator','denominator'))
    if mid=='M24':
        assert len(answer['rows'])==1
        rejected(lambda:ask(s,db,mid,filters={'team_id':'T02'}),{'UNAUTHORIZED_SCOPE'})


@pytest.mark.parametrize('mid',['M02','M03','M04','M05','M06','M07','M08','M09','M10','M11','M12','M15','M27','M28'])
def test_unapproved_business_and_contributor_scopes_remain_blocked(valid_seed,tmp_path,mid):
    db=tmp_path/'pending.duckdb';copyfile(valid_seed,db)
    period=datetime.now(timezone.utc).date().isoformat() if mid=='M27' else '2026-09-01'
    s=service(db,mid,period);s.prepare_release()
    rejected(lambda:ask(s,db,mid),{POLICIES[mid].eligibility})


@pytest.mark.parametrize('period',['2026-10-22','2026-09-29','2026-09-31','2026-9-30',"2026-09-30'; DROP TABLE x"])
@pytest.mark.parametrize('mid',['M20','M21'])
def test_unsupported_receivables_dates_rejected(valid_seed,period,mid):
    rejected(lambda:service(valid_seed,mid,period))


def test_legacy_alternate_entry_and_untrusted_default_are_closed(approved):
    db,_=approved
    with pytest.raises(PrivacyError,match='trusted B5'):
        query_private(db,'M09')
    rejected(lambda:query_metric(db,'M01'))


def test_idempotent_deploy_and_failed_upgrade_preserve_approvals(approved,tmp_path):
    db,s=approved
    with duckdb.connect(str(db),read_only=True) as c:
        upstream=data_fingerprint(c);quality=_quality_snapshot(c)
        approvals=c.execute('SELECT * FROM metrics.release_approvals').fetchall()
    folder=tmp_path/'bad_sql';copytree(SQL_DIR,folder)
    (folder/'M28.sql').write_text('SELECT missing_sensitive_name FROM dw.fact_payroll')
    with pytest.raises(duckdb.Error):deploy_metrics(db,stage='B4',sql_dir=folder)
    assert ask(s,db)['status']=='CERTIFIED'  # Rollback retained the exact authorized bundle.
    first=deploy_metrics(db,stage='B4');second=deploy_metrics(db,stage='B4')
    assert first==second
    rejected(lambda:ask(s,db))  # Redeploy after a new full run changes the bound deployment.
    with duckdb.connect(str(db),read_only=True) as c:
        assert upstream==data_fingerprint(c) and quality==_quality_snapshot(c)
        assert approvals==c.execute('SELECT * FROM metrics.release_approvals').fetchall()


def test_authentication_precedes_any_database_disclosure(approved,monkeypatch):
    db,s=approved
    def no_connection(*a,**k):raise AssertionError('unauthenticated request reached database')
    monkeypatch.setattr(duckdb,'connect',no_connection)
    rejected(lambda:query_metric(db,'M01',service=s,caller={'role':'admin'}),{'UNAUTHENTICATED'})


def test_independent_governance_oracle(approved):
    from src.verify_metric_governance import verify_governance
    db,s=approved
    result=verify_governance(db,s,s.authenticate('synthetic-session'),verification_key=KEY)
    assert result['verification_passed'] and result['attacks_rejected']==6


@pytest.mark.parametrize('mid',['M23','M25'])
def test_four_done_tasks_withheld_five_released_after_genuine_full_pass(valid_seed,tmp_path,mid):
    """C14 sees eight eligible M22 tasks; B5 uses each metric's Done contributors."""
    import csv
    from src.etl import run_pipeline
    from src.warehouse import build_warehouse
    root=tmp_path/'four-done';copytree(valid_seed.parent/'03_Data',root/'03_Data')
    source=root/'03_Data/csv';path=source/'fact_task.csv'
    with path.open(encoding='utf-8',newline='') as f:
        reader=csv.DictReader(f);header=reader.fieldnames;tasks=list(reader)
    tasks[0].update(status='In Progress',completed_date='',completed_on_time='',cycle_time_days='')
    with path.open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=header);writer.writeheader();writer.writerows(tasks)
    db=root/'four.duckdb'
    run_pipeline(source_dir=source,workbook=source.parent/'PulseIQ_Dataset.xlsx',database=db,log_dir=root/'etl')
    assert build_warehouse(db,root/'wh')['published']
    deploy_metrics(db,stage='B4');s=service(db,mid,'SP-01');s.prepare_release()
    result=ask(s,db,mid)
    assert [r['team_id'] for r in result['rows']]==['T02']
    assert ask(s,db,mid,filters={'team_id':'T01'})['rows']==[]
    with duckdb.connect(str(db),read_only=True) as c:
        report=json.loads(c.execute('SELECT report_json FROM dq.dq_runs').fetchone()[0])
        assert report['counts']=={'PASS':14,'FAIL':0,'ERROR':0,'NOT_EVALUATED':0}


@pytest.mark.parametrize('mid',['M13','M14'])
def test_retained_temporal_warning_is_withheld_even_after_full_quality_pass(valid_seed,tmp_path,mid):
    """Engineering lineage and C01-C14 do not approve unresolved source history."""
    import csv
    from src.etl import run_pipeline
    from src.warehouse import build_warehouse
    root=tmp_path/'history-warning';copytree(valid_seed.parent/'03_Data',root/'03_Data')
    source=root/'03_Data/csv'
    for table in ('dim_employee','fact_headcount_monthly','fact_attrition_risk'):
        path=source/f'{table}.csv'
        with path.open(encoding='utf-8',newline='') as f:
            reader=csv.DictReader(f);header=reader.fieldnames;rows=list(reader)
        if table=='dim_employee':
            next(r for r in rows if r['employee_id']=='EMP-1019').update(
                exit_date='2026-09-20',valid_to='2026-09-20',employment_status='Resigned')
        elif table=='fact_headcount_monthly':
            next(r for r in rows if r['department_id']=='D04').update(
                headcount_end='9',headcount_start='10',exits='1',attrition_rate_monthly_pct='10')
        else:
            rows=[r for r in rows if r['employee_id']!='EMP-1019']
        with path.open('w',encoding='utf-8',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=header);writer.writeheader();writer.writerows(rows)
    db=root/'warning.duckdb'
    run_pipeline(source_dir=source,workbook=source.parent/'PulseIQ_Dataset.xlsx',database=db,log_dir=root/'etl')
    assert build_warehouse(db,root/'wh')['published']
    deploy_metrics(db,stage='B4');s=service(db,mid);s.prepare_release()
    assert ask(s,db,mid)['rows']==[]
    with duckdb.connect(str(db),read_only=True) as c:
        assert c.execute(f'SELECT source_warning_rows FROM metrics.{mid.lower()}').fetchone()[0]==1
        report=json.loads(c.execute('SELECT report_json FROM dq.dq_runs').fetchone()[0])
        assert report['counts']=={'PASS':14,'FAIL':0,'ERROR':0,'NOT_EVALUATED':0}
        assert c.execute('SELECT sum(rows_quarantined) FROM audit.table_counts').fetchone()[0]==0
