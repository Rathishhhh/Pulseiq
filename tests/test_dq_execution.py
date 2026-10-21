"""Quality integration changes only dq; all upstream data and interfaces survive."""

from datetime import timedelta
import json
from pathlib import Path
from shutil import copyfile, copytree

import duckdb
import pytest

from src import pipeline
from src.dq import CHECK_IDS, data_fingerprint, gate, run_quality, utc
from src.dq_catalog import SQL_DIR, load_catalog
from src.dq_privacy import query_private, PrivacyError
from src.etl import ROOT, run_pipeline, source_hashes
from src.verify_dq import verify_quality
from src.warehouse import build_warehouse


@pytest.fixture(scope='session')
def dq_seed(tmp_path_factory):
    root = tmp_path_factory.mktemp('pq03-seed')
    db = root/'seed.duckdb'
    assert run_pipeline(database=db,log_dir=root/'etl')['status']=='SUCCESS_WITH_WARNINGS'
    assert build_warehouse(db,root/'warehouse')['published']
    return db


@pytest.fixture
def dq_db(tmp_path,dq_seed):
    database = tmp_path/'test.duckdb'
    copyfile(dq_seed,database)
    return database


def run(database,**kwargs):
    with duckdb.connect(str(database),read_only=True) as con:
        instant = con.execute('SELECT max(finished_at) FROM audit.pipeline_runs').fetchone()[0]+timedelta(seconds=1)
    options = dict(batch_date='2026-09-30',evaluation_at=instant)
    return run_quality(database,**(options|kwargs))


def by_id(report,check_id):
    return next(r for r in report['checks'] if r['check_id']==check_id)


def test_complete_persistent_run_preserves_all_upstream_data(dq_db):
    sources = source_hashes(ROOT/'03_Data/csv')
    with duckdb.connect(str(dq_db),read_only=True) as c:
        before = data_fingerprint(c)
    result = run(dq_db)
    assert tuple(r['check_id'] for r in result['checks'])==CHECK_IDS
    assert result['engineering']['status']=='PASS'
    assert result['counts']['ERROR']==0 and result['counts']['NOT_EVALUATED']==0
    assert by_id(result,'DQ-C09')['violation_count']==20
    assert by_id(result,'DQ-C09')['quarantine_count']==20
    assert by_id(result,'DQ-C11')['quarantine_count']==430
    assert result['gate_decision']=='BLOCK'
    with duckdb.connect(str(dq_db),read_only=True) as c:
        assert data_fingerprint(c)==before
        assert c.execute('SELECT count(*) FROM dq.dq_runs').fetchone()[0]==1
        assert c.execute('SELECT count(*) FROM dq.dq_results').fetchone()[0]==14
        assert c.execute('SELECT count(*) FROM dq.dq_check_versions').fetchone()[0]==14
        for row in result['checks']:
            assert c.execute('SELECT count(*) FROM dq.dq_violations WHERE check_id=?',
                             [row['check_id']]).fetchone()[0]==row['violation_count']
    assert sources==source_hashes(ROOT/'03_Data/csv')


def test_deterministic_history_and_retry_idempotency(dq_db):
    a = run(dq_db,request_id='request-1')
    b = run(dq_db)
    again = run(dq_db,request_id='request-1')
    assert a==again and a['dq_run_id']!=b['dq_run_id']
    assert [(r['status'],r['violation_count']) for r in a['checks']]==[
        (r['status'],r['violation_count']) for r in b['checks']]
    with duckdb.connect(str(dq_db),read_only=True) as c:
        assert c.execute('SELECT count(*) FROM dq.dq_runs').fetchone()[0]==2
    with pytest.raises(ValueError,match='different input'):
        run(dq_db,request_id='request-1',batch_date='2026-09-29')


def test_sql_failure_persists_error_without_sensitive_exception_in_report(dq_db,tmp_path):
    sql_dir = tmp_path/'sql'
    copytree(SQL_DIR,sql_dir)
    (sql_dir/'DQ-C08.sql').write_text("SELECT nonexistent_sensitive_column FROM i_fact_expense",encoding='utf-8')
    result = run(dq_db,sql_dir=sql_dir)
    assert by_id(result,'DQ-C08')['status']=='ERROR'
    assert 'nonexistent_sensitive_column' not in json.dumps(result)
    with duckdb.connect(str(dq_db),read_only=True) as c:
        assert c.execute("SELECT result_status FROM dq.dq_results WHERE check_id='DQ-C08'").fetchone()[0]=='ERROR'
        assert 'nonexistent_sensitive_column' in c.execute("SELECT evidence_json FROM dq.dq_violations WHERE check_id='DQ-C08'").fetchone()[0]


def test_mutating_sql_is_rejected_and_upstream_survives(dq_db,tmp_path):
    sql_dir = tmp_path/'sql'
    copytree(SQL_DIR,sql_dir)
    (sql_dir/'DQ-C08.sql').write_text('DELETE FROM raw.fact_expense',encoding='utf-8')
    result = run(dq_db,sql_dir=sql_dir)
    assert by_id(result,'DQ-C08')['status']=='ERROR'
    with duckdb.connect(str(dq_db),read_only=True) as c:
        assert c.execute('SELECT count(*) FROM raw.fact_expense').fetchone()[0]==501


def test_missing_sql_definition_is_recorded_not_omitted(dq_db,tmp_path):
    sql_dir = tmp_path/'sql'
    copytree(SQL_DIR,sql_dir)
    (sql_dir/'DQ-C08.sql').unlink()
    result = run(dq_db,sql_dir=sql_dir)
    assert len(result['checks'])==14 and by_id(result,'DQ-C08')['status']=='ERROR'


def test_missing_data_does_not_pass_and_critical_gate_blocks(dq_db):
    with duckdb.connect(str(dq_db)) as c:
        c.execute('DROP TABLE raw.fact_payroll')
    result = run(dq_db)
    assert by_id(result,'DQ-C01')['status']=='ERROR'
    assert result['gate_decision']=='BLOCK'


def test_upstream_quarantine_cannot_make_raw_quality_pass(dq_db):
    result = run(dq_db)
    assert by_id(result,'DQ-C09')['status']=='FAIL'
    assert by_id(result,'DQ-C11')['status']=='FAIL'
    with duckdb.connect(str(dq_db),read_only=True) as c:
        assert c.execute('SELECT count(*) FROM dw.fact_attrition_risk').fetchone()[0]==0


def test_stale_warehouse_never_evaluates_reporting_surface(dq_db):
    with duckdb.connect(str(dq_db)) as c:
        c.execute("UPDATE audit.warehouse_runs SET pq01_run_id='older-run'")
    result = run(dq_db)
    assert result['engineering']['status']=='ERROR'
    assert by_id(result,'DQ-C14')['status']=='NOT_EVALUATED'
    assert result['gate_decision']=='BLOCK'


def test_modified_warehouse_fingerprint_blocks_guard_audit(dq_db):
    with duckdb.connect(str(dq_db)) as c:
        c.execute('UPDATE dw.fact_payroll SET employer_cost=employer_cost+1')
    result = run(dq_db)
    assert result['engineering']['status']=='ERROR'
    assert by_id(result,'DQ-C14')['status']=='NOT_EVALUATED'


def test_mixed_source_snapshot_is_not_certified(dq_db):
    with duckdb.connect(str(dq_db)) as c:
        c.execute("UPDATE raw.fact_payroll SET _pq_run_id='old'")
    result = run(dq_db)
    assert by_id(result,'DQ-C01')['status']=='ERROR'
    assert result['gate_decision']=='BLOCK'


def test_no_successful_etl_is_not_pass(dq_db):
    with duckdb.connect(str(dq_db)) as c:
        c.execute("UPDATE audit.pipeline_runs SET status='FAILED'")
    result = run(dq_db)
    assert by_id(result,'DQ-C13')['status']=='FAIL'
    assert result['gate_decision']=='BLOCK'


@pytest.mark.parametrize('mode,selected',[('hourly',{'DQ-C13'}),('query',{'DQ-C14'}),('daily',set(CHECK_IDS))])
def test_execution_modes_explicitly_mark_unscheduled_checks(dq_db,mode,selected):
    result = run(dq_db,mode=mode)
    assert result['selected_count']==len(selected)
    for row in result['checks']:
        if row['check_id'] not in selected:
            assert row['status']=='NOT_EVALUATED' and row['error_description']


@pytest.mark.parametrize('status',['FAIL','ERROR','NOT_EVALUATED'])
def test_severity_and_unavailable_critical_gate(status):
    assert gate([dict(severity='Warning',status=status)])=='ALLOW'
    assert gate([dict(severity='Critical',status=status)])=='BLOCK'
    assert gate([dict(severity='Warning',status=status)],'all')=='BLOCK'
    assert gate([dict(severity='Critical',status='PASS')])=='ALLOW'


def test_report_contains_counts_not_sensitive_rows(dq_db):
    result = run(dq_db)
    log = dq_db.parent/'logs/pq03'
    text = (log/f"run_{result['dq_run_id']}.json").read_text()
    markdown = (log/f"run_{result['dq_run_id']}.md").read_text()
    assert 'EMP-' not in text+markdown and 'PI-X' not in text+markdown
    assert all(c in text for c in CHECK_IDS)


def test_verification_workflow(dq_db):
    result = verify_quality(dq_db,batch_date='2026-09-30')
    assert result['engineering_verification_passed']
    assert result['quality_gate']=='BLOCK'


def test_upstream_build_exception_preserves_diagnostic_run(dq_db,monkeypatch):
    def fail(*args,**kwargs):
        raise ValueError('Deliberate warehouse failure')
    monkeypatch.setattr(pipeline,'build_warehouse',fail)
    result = pipeline.run_all(dq_db,batch_date='2026-09-30')
    assert result['upstream_error']=='WAREHOUSE_ValueError'
    assert result['gate_decision']=='BLOCK'
    assert result['quality']['engineering']['status']=='ERROR'
    assert by_id(result['quality'],'DQ-C09')['status']=='FAIL'
    with duckdb.connect(str(dq_db),read_only=True) as c:
        assert c.execute('SELECT count(*) FROM dq.dq_runs').fetchone()[0]==1


def test_coordinated_pipeline_uses_existing_interfaces(dq_db):
    result = pipeline.run_all(dq_db,batch_date='2026-09-30')
    assert result['etl']['status']=='SUCCESS_WITH_WARNINGS'
    assert result['warehouse']['completion_criteria_met']
    assert result['quality']['engineering']['status']=='PASS'
    assert result['quality']['counts']['ERROR']==0
    assert result['gate_decision']=='BLOCK'


@pytest.mark.parametrize('token',['../escape','space name','', 'a'*101])
def test_unsafe_request_id_is_rejected(dq_db,token):
    if token=='':
        # No token means a generated UUID, not an unsafe filename.
        assert run(dq_db,request_id=token)['dq_run_id']
    else:
        with pytest.raises(ValueError):
            run(dq_db,request_id=token)


def test_naive_clock_is_rejected():
    with pytest.raises(ValueError):
        utc('2026-10-01T00:00:00')


def test_implicit_clock_retry_is_idempotent(dq_db):
    a = run_quality(dq_db,batch_date='2026-09-30',request_id='implicit-retry')
    b = run_quality(dq_db,batch_date='2026-09-30',request_id='implicit-retry')
    assert a==b


def test_audited_query_releases_only_guarded_totals(dq_db):
    rows = query_private(dq_db,'M09')
    assert len(rows)==1 and set(rows[0])=={'value'}
    with duckdb.connect(str(dq_db),read_only=True) as c:
        assert c.execute("SELECT count(*) FROM dq.dq_runs WHERE mode='query'").fetchone()[0]==1


def test_audited_query_suppresses_small_filtered_group(dq_db):
    with duckdb.connect(str(dq_db),read_only=True) as c:
        department = c.execute('''SELECT _wh_attributed_department_id
            FROM dw.payroll_employee_attributed GROUP BY 1
            HAVING count(DISTINCT _wh_attributed_employee_id)<5 LIMIT 1''').fetchone()[0]
    rows = query_private(dq_db,'M09',filters={'_wh_attributed_department_id':department})
    assert rows==[]


def test_audited_query_invalid_metric_returns_no_values(dq_db):
    assert query_private(dq_db,'M01')==[]


def test_missing_batch_is_recorded_not_guessed(dq_db):
    result = run(dq_db,batch_date=None)
    assert by_id(result,'DQ-C11')['status']=='NOT_EVALUATED'


def test_content_fingerprint_detects_paired_duplicate_changes(dq_db):
    with duckdb.connect(str(dq_db)) as c:
        c.execute('CREATE TABLE raw.duplicate_probe AS SELECT 1 AS value UNION ALL SELECT 1')
        before = data_fingerprint(c)
        c.execute('UPDATE raw.duplicate_probe SET value=2')
        assert data_fingerprint(c)!=before


def test_raw_clean_divergence_reuses_pq02_validation(dq_db):
    with duckdb.connect(str(dq_db)) as c:
        c.execute("UPDATE clean.fact_task SET status='In Progress'")
    result = run(dq_db)
    assert result['engineering']['status']=='ERROR'
    assert by_id(result,'DQ-C09')['status']=='ERROR'


def test_missing_count_audit_is_persisted_as_dependency_error(dq_db):
    with duckdb.connect(str(dq_db)) as c:
        c.execute('DROP TABLE audit.table_counts')
    result = run(dq_db)
    assert result['gate_decision']=='BLOCK'
    assert by_id(result,'DQ-C01')['status']=='ERROR'


def test_modified_uncontracted_source_invalidates_warehouse_lineage(dq_db):
    with duckdb.connect(str(dq_db)) as c:
        c.execute("UPDATE raw.fact_payroll SET employer_cost='1'")
    result = run(dq_db)
    assert result['engineering']['status']=='ERROR'
    assert by_id(result,'DQ-C01')['status']=='FAIL'
    assert by_id(result,'DQ-C14')['status']=='NOT_EVALUATED'


def test_forged_threshold_cannot_authorize_small_query(dq_db):
    with duckdb.connect(str(dq_db)) as c:
        c.execute("UPDATE raw.metric_dictionary SET minimum_group_size='1' WHERE metric_id='M09'")
    assert query_private(dq_db,'M09')==[]
