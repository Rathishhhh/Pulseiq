"""PQ-02 integration tests use isolated databases and safe pytest tmp paths."""

from collections import Counter
from shutil import copyfile

import duckdb
import pytest

from src.contracts import CONTRACTED_TABLES, DIM_TABLES, FACT_TABLES
from src.database import quote
from src.etl import run_pipeline
from src.verify import snapshot
from src.warehouse import build_warehouse, warehouse_snapshot
from src.warehouse_schema import RELATIONSHIPS, TABLES


@pytest.fixture(scope='session')
def warehouse_seed(tmp_path_factory):
    root = tmp_path_factory.mktemp('pq02-seed')
    database = root/'seed.duckdb'
    result = run_pipeline(database=database, log_dir=root/'pq01-logs')
    assert result['status'] == 'SUCCESS_WITH_WARNINGS'
    return database


@pytest.fixture
def warehouse_db(tmp_path, warehouse_seed):
    database = tmp_path/'warehouse.duckdb'
    copyfile(warehouse_seed, database)
    return database


def build(database, **kwargs):
    return build_warehouse(database, database.parent/'pq02-evidence', **kwargs)


def sync_counts(con, table):
    rows = con.execute(f'SELECT count(*) FROM raw.{quote(table)}').fetchone()[0]
    rejected = con.execute(f'SELECT count(*) FROM quarantine.{quote(table)}').fetchone()[0]
    con.execute('''UPDATE audit.table_counts SET rows_in=?,rows_passed=?,rows_quarantined=?,discrepancy=0
        WHERE table_name=?''', [rows, rows-rejected, rejected, table])


def insert_copy(con, table, changes):
    columns = [r[0] for r in con.execute(f'DESCRIBE raw.{quote(table)}').fetchall()]
    fields, values = [], []
    for column in columns:
        if column in changes:
            fields.append('?')
            values.append(changes[column])
        elif column == '_pq_record_number':
            fields.append(f'(SELECT max(_pq_record_number)+1 FROM raw.{quote(table)})')
        else:
            fields.append(quote(column))
    con.execute(f'INSERT INTO raw.{quote(table)} SELECT {", ".join(fields)} FROM raw.{quote(table)} LIMIT 1', values)
    sync_counts(con, table)


def test_all_tables_primary_keys_types_and_join_cardinality(warehouse_db):
    result = build(warehouse_db)
    assert result['status'] == 'BUILT_WITH_SOURCE_ISSUES' and result['published']
    assert result['completion_criteria_met']  # PQ-02 requires explained exceptions, not PQ-03 source cleanup.
    assert {row['table'] for row in result['tables']} == set(DIM_TABLES+FACT_TABLES)
    assert len(result['relationships']) == len(RELATIONSHIPS)
    assert all(row['rows'] == row['joined_rows'] for row in result['relationships'])
    with duckdb.connect(str(warehouse_db),read_only=True) as con:
        observed=con.execute('''SELECT date_key,fiscal_quarter_label FROM dw.dim_date_fiscal
            WHERE date_key IN (20250331,20250401,20250630,20250701,20251231,20260101) ORDER BY 1''').fetchall()
        assert observed==[(20250331,'FY2024-25 Q4'),(20250401,'FY2025-26 Q1'),
            (20250630,'FY2025-26 Q1'),(20250701,'FY2025-26 Q2'),
            (20251231,'FY2025-26 Q3'),(20260101,'FY2025-26 Q4')]
    with duckdb.connect(str(warehouse_db)) as con:
        constraints = con.execute("SELECT table_name,constraint_column_names FROM duckdb_constraints() WHERE schema_name='dw' AND constraint_type='PRIMARY KEY'").fetchall()
        assert {name: tuple(columns) for name, columns in constraints} == {name: spec.primary_key for name, spec in TABLES.items()}
        for table, spec in TABLES.items():
            keys = ','.join(quote(k) for k in spec.primary_key)
            assert con.execute(f'SELECT count(*) FROM (SELECT {keys} FROM dw.{quote(table)} GROUP BY {keys} HAVING count(*)>1)').fetchone()[0] == 0
        assert con.execute('DESCRIBE dw.dim_employee').fetchone()[1] == 'BIGINT'
        types = dict((r[0],r[1]) for r in con.execute('DESCRIBE dw.fact_payroll').fetchall())
        assert types['gross_pay'].startswith('DECIMAL') and types['period_end_date'] == 'DATE'


def test_new_fiscal_view_cannot_be_removed_from_a_verified_snapshot(warehouse_db):
    from src.dq import lineage
    assert build(warehouse_db)['published']
    with duckdb.connect(str(warehouse_db)) as con:
        con.execute("SET TimeZone='UTC'")
        assert lineage(con)[3]['status'] == 'PASS'
        con.execute('DROP VIEW dw.dim_date_fiscal')
        assert lineage(con)[3]['status'] == 'ERROR'


def test_contract_reconciliation_and_quarantine_exclusion(warehouse_db):
    result = build(warehouse_db)
    counts = {row['table']: row for row in result['tables']}
    for table, expected in [('fact_task', (28868,28848,20)), ('fact_attrition_risk',(430,0,430)),
                            ('fact_anomaly',(405,405,0)),('fact_forecast',(72,72,0))]:
        row = counts[table]
        assert (row['source_rows'],row['warehouse_rows'],row['pq01_quarantined_rows']) == expected
        assert row['difference'] == 0 and row['validation_scope'].startswith('CONTRACT_ACCEPTED')
    assert counts['fact_payroll']['validation_scope'].startswith('RAW_INGESTION_ONLY')
    with duckdb.connect(str(warehouse_db)) as con:
        assert con.execute('SELECT count(*) FROM dw.fact_task JOIN quarantine.fact_task USING(task_id)').fetchone()[0] == 0
        assert con.execute('SELECT count(*) FROM dw.fact_attrition_risk').fetchone()[0] == 0


def test_orphan_summary_retains_every_affected_record(warehouse_db):
    result = build(warehouse_db)
    groups = Counter((r['table'],r['key']) for r in result['orphans'])
    assert groups == {('fact_payroll','employee_key'):2}
    payroll = [r for r in result['orphans'] if r['table']=='fact_payroll']
    assert {r['record_id']['payroll_item_id'] for r in payroll} == {'PI-X0003','PI-X0004'}
    assert all(r['value']==-1 for r in payroll)
    assert next(r for r in result['relationships'] if r['table']=='fact_forecast' and r['column']=='forecast_month_key')['missing_rows'] == 0
    with duckdb.connect(str(warehouse_db)) as con:
        assert con.execute('SELECT count(*) FROM dw.fact_payroll WHERE employee_key=-1').fetchone()[0] == 2
        assert con.execute('SELECT count(*) FROM dw.fact_task WHERE employee_key IS NULL').fetchone()[0] == 28848
        assert con.execute("SELECT count(*) FROM dw.fact_task WHERE _wh_reference_status='RESOLVED'").fetchone()[0] == 28848


def test_scope_and_optional_keys_do_not_create_dummy_dimensions(warehouse_db):
    result = build(warehouse_db)
    checks = {(r['table'],r['column']):r for r in result['relationships']}
    assert checks['fact_forecast','department_id']['permitted_null_or_scope_rows'] == 12
    assert checks['fact_forecast','department_id']['missing_rows'] == 0
    assert checks['fact_ledger','cost_center_department_id']['permitted_null_or_scope_rows'] == 5688
    assert checks['fact_ledger','cost_center_department_id']['missing_rows'] == 0
    with duckdb.connect(str(warehouse_db)) as con:
        assert con.execute("SELECT count(*) FROM dw.dim_department WHERE department_id='ALL'").fetchone()[0] == 0
        assert con.execute('SELECT count(*) FROM dw.dim_employee WHERE employee_key=-1').fetchone()[0] == 0


def test_verified_derived_references_preserve_source_identifiers(warehouse_db):
    assert build(warehouse_db)['published']
    with duckdb.connect(str(warehouse_db)) as con:
        assert con.execute('''SELECT count(*) FROM dw.fact_anomaly a JOIN raw.fact_anomaly r USING(result_id)
            WHERE a.record_id<>r.record_id''').fetchone()[0] == 0
        assert con.execute('''SELECT count(*) FROM dw.fact_invoice_payment p JOIN dw.fact_invoice i USING(invoice_id)
            WHERE p.client_id<>i.client_id OR p.service_line_account<>i.service_line_account''').fetchone()[0] == 0
        assert con.execute("SELECT count(*) FROM dw.dim_account WHERE parent_code LIKE '%.0' AND parent_account_code=split_part(parent_code,'.',1)").fetchone()[0] == 42


def test_supplied_employee_history_and_actual_department_transfer(warehouse_db):
    result = build(warehouse_db)
    with duckdb.connect(str(warehouse_db)) as con:
        assert con.execute('SELECT count(*),count(distinct employee_id) FROM dw.dim_employee').fetchone() == (1606,745)
        rows = con.execute('''SELECT p.period_end_date,p.employee_key,e.department_id FROM dw.fact_payroll p
            JOIN dw.dim_employee e USING(employee_key) WHERE p.employee_id='EMP-0194'
            AND p.period_end_date IN (DATE '2026-01-31',DATE '2026-03-31') ORDER BY 1''').fetchall()
        assert [(r[1],r[2]) for r in rows] == [(100651,'D03'),(100652,'D02')]
        safe = con.execute('SELECT count(*) FROM dw.fact_payroll p LEFT JOIN dw.dim_employee e USING(employee_key)').fetchone()[0]
        unsafe = con.execute('SELECT count(*) FROM dw.fact_payroll p LEFT JOIN dw.dim_employee e USING(employee_id)').fetchone()[0]
        assert safe == 7344 and unsafe > safe
    checks = {r['check']:r for r in result['employee_history']}
    assert checks['overlapping_employee_intervals']['rows'] == 1
    assert checks['fact_payroll_effective_date']['termination_month_rows'] == 82
    assert checks['fact_attendance_monthly_effective_date']['other_outside_interval_rows'] == 4


def test_repeatable_builds_preserve_pq01_current_tables_and_audit(warehouse_db):
    before = snapshot(warehouse_db)
    with duckdb.connect(str(warehouse_db)) as con:
        pq01_audit = con.execute('SELECT * FROM audit.table_counts ORDER BY ALL').fetchall()
    first, second = build(warehouse_db), build(warehouse_db)
    assert first['published'] and second['published']
    assert first['run_id'] != second['run_id']
    for field in ('tables','relationships','orphans','employee_history','snapshot'):
        assert first[field] == second[field]
    assert snapshot(warehouse_db) == before
    with duckdb.connect(str(warehouse_db)) as con:
        assert con.execute('SELECT * FROM audit.table_counts ORDER BY ALL').fetchall() == pq01_audit
        assert con.execute('SELECT count(*) FROM audit.warehouse_runs').fetchone()[0] == 2


@pytest.mark.parametrize('mode', ['duplicate','null'])
def test_dimension_primary_key_errors_roll_back(warehouse_db, mode):
    first = build(warehouse_db)
    with duckdb.connect(str(warehouse_db)) as con:
        if mode == 'duplicate':
            insert_copy(con,'dim_department',{})
        else:
            con.execute("UPDATE raw.dim_department SET department_id='' WHERE department_id='D01'")
    failed = build(warehouse_db)
    assert failed['status'] == 'FAILED' and not failed['published']
    assert ('Duplicate primary key' if mode=='duplicate' else 'Null primary key') in failed['error']
    with duckdb.connect(str(warehouse_db)) as con:
        assert warehouse_snapshot(con) == first['snapshot']


def test_duplicate_fact_identifier_is_never_deduplicated(warehouse_db):
    with duckdb.connect(str(warehouse_db)) as con:
        insert_copy(con,'fact_payroll',{})
    result = build(warehouse_db)
    assert result['status'] == 'FAILED' and 'Duplicate primary key' in result['error']


def test_missing_reference_table_fails_without_partial_publication(warehouse_db):
    first = build(warehouse_db)
    with duckdb.connect(str(warehouse_db)) as con:
        con.execute('DROP TABLE raw.dim_location')
    result = build(warehouse_db)
    assert result['status'] == 'FAILED' and 'dim_location' in result['error']
    with duckdb.connect(str(warehouse_db)) as con:
        assert warehouse_snapshot(con) == first['snapshot']


def test_overlapping_history_does_not_invent_a_task_assignment_version(warehouse_db):
    with duckdb.connect(str(warehouse_db)) as con:
        employee = con.execute('''SELECT e.employee_id FROM clean.fact_task t JOIN raw.dim_employee e
            ON t.assignee_employee_id=e.employee_id AND t.created_date BETWEEN cast(e.valid_from as date)
            AND cast(e.valid_to as date) LIMIT 1''').fetchone()[0]
        # Copy a matching version and give it a different valid surrogate key.
        columns = [r[0] for r in con.execute('DESCRIBE raw.dim_employee').fetchall()]
        projection = ','.join("'999999'" if c=='employee_key' else '999999' if c=='_pq_record_number' else quote(c) for c in columns)
        con.execute(f'INSERT INTO raw.dim_employee SELECT {projection} FROM raw.dim_employee WHERE employee_id=? ORDER BY valid_from DESC LIMIT 1',[employee])
        sync_counts(con,'dim_employee')
    result = build(warehouse_db)
    assert result['published'] and result['unsafe_dimension_attribution_rows']==0
    with duckdb.connect(str(warehouse_db)) as con:
        assert con.execute('SELECT count(*) FROM dw.fact_task WHERE employee_key IS NOT NULL').fetchone()[0]==0
        assert con.execute('SELECT count(*) FROM dw.employee_identity WHERE employee_id=?',[employee]).fetchone()[0]==1
        assert con.execute('''SELECT count(*) FROM dw.fact_task t LEFT JOIN dw.employee_identity e
            ON t.assignee_employee_id=e.employee_id''').fetchone()[0]==28848


@pytest.mark.parametrize('column,value,error', [
    ('gross_pay','bad-money','Invalid warehouse type'),
    ('employee_id','WRONG-EMPLOYEE','Employee-key identity mismatch'),
    ('department_id','D10','historical department_id mismatch'),
])
def test_invalid_type_and_employee_consistency_fail_safely(warehouse_db, column, value, error):
    with duckdb.connect(str(warehouse_db)) as con:
        con.execute(f'UPDATE raw.fact_payroll SET {quote(column)}=? WHERE payroll_item_id=?',[value,'PI-000001'])
    result = build(warehouse_db)
    assert result['status'] == 'FAILED' and error in result['error']


def test_uninvestigated_orphan_blocks_publication_and_preserves_prior_output(warehouse_db):
    first = build(warehouse_db)
    with duckdb.connect(str(warehouse_db)) as con:
        con.execute("UPDATE raw.fact_ledger SET account_code='MISSING' WHERE line_id=(SELECT min(line_id) FROM raw.fact_ledger)")
    result = build(warehouse_db)
    assert not result['published'] and result['status'] == 'FAILED'
    assert result['unexplained_orphan_rows'] == 1
    assert any(r['table']=='fact_ledger' and r['value']=='MISSING' for r in result['orphans'])
    assert next(r for r in result['tables'] if r['table']=='fact_ledger')['warehouse_rows'] == 6784
    with duckdb.connect(str(warehouse_db)) as con:
        assert warehouse_snapshot(con) == first['snapshot']


def test_strict_mode_preserves_prior_warehouse_and_reports_failure(warehouse_db):
    first = build(warehouse_db)
    failed = build(warehouse_db,strict=True)
    assert failed['status'] == 'FAILED' and not failed['published']
    assert 'Strict publication blocked' in failed['error']
    assert len(failed['orphans']) == 2
    with duckdb.connect(str(warehouse_db)) as con:
        assert warehouse_snapshot(con) == first['snapshot']


def test_transaction_rolls_back_after_partial_ddl(warehouse_db, monkeypatch):
    first = build(warehouse_db)
    import src.warehouse as module
    original = module.publish_table
    def fail_late(con, table, *args):
        original(con, table, *args)
        if table == 'fact_payroll':
            raise RuntimeError('Injected warehouse publication failure')
    with duckdb.connect(str(warehouse_db)) as con:
        con.execute("UPDATE raw.dim_department SET description='changed candidate payload' WHERE department_id='D01'")
    monkeypatch.setattr(module,'publish_table',fail_late)
    failed = build(warehouse_db)
    assert failed['status'] == 'FAILED' and 'Injected' in failed['error']
    with duckdb.connect(str(warehouse_db)) as con:
        assert warehouse_snapshot(con) == first['snapshot']


def clear_tables(con, tables):
    for table in tables:
        for schema in ('raw','quarantine')+ (('clean',) if table in CONTRACTED_TABLES else ()):
            con.execute(f'DELETE FROM {schema}.{quote(table)}')
        sync_counts(con,table)


def test_empty_tables_are_created_and_reconcile(warehouse_db):
    with duckdb.connect(str(warehouse_db)) as con:
        clear_tables(con,TABLES)
    result = build(warehouse_db,strict=True)
    assert result['status'] == 'BUILT' and result['completion_criteria_met']
    assert len(result['tables']) == 23 and not result['orphans']
    assert all(r['warehouse_rows']==r['difference']==0 for r in result['tables'])


def test_june_sales_and_july_support_preserve_history(warehouse_db):
    """Synthetic July transfer in an isolated database; source keys stay fixed."""
    with duckdb.connect(str(warehouse_db)) as con:
        # Retain a full source-shaped template, then construct two history
        # versions and two payroll months. No official file is changed.
        employee_columns = [r[0] for r in con.execute('DESCRIBE raw.dim_employee').fetchall()]
        employee_template = dict(zip(employee_columns,con.execute('SELECT * FROM raw.dim_employee LIMIT 1').fetchone()))
        payroll_columns = [r[0] for r in con.execute('DESCRIBE raw.fact_payroll').fetchall()]
        payroll_template = dict(zip(payroll_columns,con.execute('SELECT * FROM raw.fact_payroll LIMIT 1').fetchone()))
        clear_tables(con,FACT_TABLES)
        con.execute('DELETE FROM raw.dim_employee')
        for key,dept,start,end,current in [('800001','D03','2025-01-01','2025-06-30','N'),('800002','D02','2025-07-01','9999-12-31','Y')]:
            role = con.execute('SELECT role_id FROM raw.dim_role WHERE department_id=? LIMIT 1',[dept]).fetchone()[0]
            row = employee_template | dict(employee_key=key,employee_id='HISTORY-1',department_id=dept,role_id=role,
                                           valid_from=start,valid_to=end,hire_date='2025-01-01',exit_date='',is_current=current)
            con.execute('INSERT INTO raw.dim_employee VALUES ('+','.join('?' for _ in employee_columns)+')',[row[c] for c in employee_columns])
            month = '2025-06-30' if current=='N' else '2025-07-31'
            payroll = payroll_template | dict(payroll_item_id='PI-H'+key,employee_id='HISTORY-1',employee_key=key,
                department_id=dept,role_id=role,period_end_date=month,date_key=month.replace('-',''),_pq_record_number=int(key))
            con.execute('INSERT INTO raw.fact_payroll VALUES ('+','.join('?' for _ in payroll_columns)+')',[payroll[c] for c in payroll_columns])
        sync_counts(con,'dim_employee')
        sync_counts(con,'fact_payroll')
        con.execute("UPDATE raw.dim_department SET department_name='Sales' WHERE department_id='D03'")
        con.execute("UPDATE raw.dim_department SET department_name='Support' WHERE department_id='D02'")
    result = build(warehouse_db,strict=True)
    assert result['status'] == 'BUILT',result['error']
    with duckdb.connect(str(warehouse_db)) as con:
        assert con.execute('''SELECT e.employee_key,d.department_name FROM dw.fact_payroll p
            JOIN dw.dim_employee e USING(employee_key) JOIN dw.dim_department d ON e.department_id=d.department_id
            ORDER BY p.period_end_date''').fetchall() == [(800001,'Sales'),(800002,'Support')]


@pytest.mark.parametrize('change', ['raw-count','clean-count','raw-clean-value','mixed-run'])
def test_inconsistent_pq01_snapshot_is_rejected(warehouse_db, change):
    with duckdb.connect(str(warehouse_db)) as con:
        if change == 'raw-count':
            con.execute('DELETE FROM raw.fact_payroll WHERE payroll_item_id=\'PI-000001\'')
        elif change == 'clean-count':
            con.execute("DELETE FROM clean.fact_anomaly WHERE result_id='AN-0001'")
        elif change == 'raw-clean-value':
            con.execute("UPDATE raw.fact_anomaly SET anomaly_score='0.123' WHERE result_id='AN-0001'")
        else:
            con.execute("UPDATE raw.fact_payroll SET _pq_run_id='stale' WHERE payroll_item_id='PI-000001'")
    result = build(warehouse_db)
    assert result['status'] == 'FAILED' and not result['published']


def test_missing_database_is_not_created(tmp_path):
    from src.warehouse import WarehouseError
    target = tmp_path/'missing.duckdb'
    with pytest.raises(WarehouseError,match='does not exist'):
        build(target)
    assert not target.exists()


def test_explained_diagnostics_and_sql_markers_are_complete(warehouse_db):
    import json
    result = build(warehouse_db)
    assert result['published'] and result['unexplained_orphan_rows'] == result['unsafe_diagnostic_count'] == 0
    assert result['unresolved_source_reference_rows'] == 2
    assert result['unresolved_history_attribution_rows'] == 28848
    assert {(r['table'],r['affected_rows'],r['origin']) for r in result['orphan_summary']} == {
        ('fact_payroll',2,'SOURCE_MISSING_REFERENCE'),
    }
    for row in result['orphans']:
        assert row['explained'] and row['safe_to_publish']
        for field in ('cause','expected_reference','origin','downstream_impact','correction','source_evidence'):
            assert row[field]
    assert result['source_join_map_checks'][0]['missing_identity_rows'] == 0
    assert result['source_join_map_checks'][0]['rows'] == 28848
    assert len(result['date_key_checks']) == 12
    assert len(result['date_key_conflicts']) == 4
    assert {r['record_id']['leave_request_id'] for r in result['date_key_conflicts']} == {'LR-000025','LR-002286'}
    with duckdb.connect(str(warehouse_db)) as con:
        unresolved, warnings = 0,0
        for table in FACT_TABLES:
            unresolved += con.execute(f"SELECT count(*) FROM dw.{table} WHERE _wh_reference_status='UNRESOLVED_EXPLAINED'").fetchone()[0]
            warnings += con.execute(f"SELECT count(*) FROM dw.{table} WHERE _wh_reference_status='RESOLVED_WITH_SOURCE_WARNING'").fetchone()[0]
        assert (unresolved,warnings) == (2,169)
        assert con.execute("SELECT count(*) FROM dw.fact_task WHERE _wh_assignee_identity_status='VERIFIED' AND _wh_history_attribution_status='UNRESOLVED_ASSIGNMENT_DATE'").fetchone()[0]==28848
        leave_payload=con.execute("SELECT _wh_reference_issues FROM dw.fact_leave WHERE leave_request_id='LR-000025'").fetchone()[0]
        assert {r['key'] for r in json.loads(leave_payload)} == {'start_date_key','end_date_key'}


def test_independent_workbook_investigation_distinguishes_missing_and_policy_gaps(warehouse_db):
    from src.verify_warehouse import inspect_reference_sources
    result=inspect_reference_sources(warehouse_db)
    assert result['workbook_csv_agreement']
    assert len(result['workbook_csv_comparison']) == 6
    assert Counter(r['table'] for r in result['unresolved_cases']) == {'fact_payroll':2}
    assert len(result['task_creation_date_diagnostics'])==313
    assert result['task_historical_attribution_rows']==28848
    assert len(result['source_calendar_gaps']) == 36
    assert all(r['supplied_key']==r['expected_month_end_key'] for r in result['source_calendar_gaps'])
    assert len(result['source_leave_date_conflicts']) == 4
    assert {(r['table'],r['employee_id'],r['record_id']) for r in result['missing_employee_search']} == {
        ('fact_payroll','EMP-9001','PI-X0003'),('fact_payroll','EMP-9002','PI-X0004')}
    assert result['accepted_task_identity_orphans'] == 0
    assert result['task_creation_gap_version_counts'] == {1:225,2:79,3:9}
    assert result['task_gap_alternative_date_match_counts'] == {'started_date':150,'due_date':313,'completed_date':197}
    assert 'assignee_employee_id' in result['official_join_map']['fact_task']['keys']
    assert all(row['identity_version_count']==0 for row in result['unresolved_cases'])
    assert all(row['identity_version_count']>0 and row['creation_precedes_first_version'] for row in result['task_creation_date_diagnostics'])


def test_incorrect_forecast_key_interpretation_is_never_called_calendar_coverage(warehouse_db):
    first=build(warehouse_db)
    with duckdb.connect(str(warehouse_db)) as con:
        con.execute("UPDATE raw.fact_forecast SET forecast_month_key='20270131' WHERE forecast_id='FC-0001'")
    failed=build(warehouse_db)
    assert not failed['published'] and failed['unsafe_diagnostic_count'] > 0
    conflict=next(r for r in failed['date_key_conflicts'] if r['table']=='fact_forecast' and r['record_id']['forecast_id']=='FC-0001')
    assert not conflict['explained'] and not conflict['safe_to_publish']
    with duckdb.connect(str(warehouse_db)) as con:
        assert warehouse_snapshot(con)==first['snapshot']


def test_wrong_payroll_version_key_with_existing_person_is_not_missing_employee(warehouse_db):
    first=build(warehouse_db)
    with duckdb.connect(str(warehouse_db)) as con:
        con.execute("UPDATE raw.fact_payroll SET employee_key='-1' WHERE payroll_item_id='PI-000001'")
    failed=build(warehouse_db)
    assert not failed['published'] and failed['unexplained_orphan_rows']==1
    row=next(r for r in failed['orphans'] if r['table']=='fact_payroll' and r['record_id']['payroll_item_id']=='PI-000001')
    assert row['source_evidence']['raw_identity_versions'] > 0
    assert row['issue_code'] == 'UNINVESTIGATED_REFERENCE'
    with duckdb.connect(str(warehouse_db)) as con:
        assert warehouse_snapshot(con)==first['snapshot']


def test_implementation_reference_loss_rolls_back_before_source_issue_classification(warehouse_db,monkeypatch):
    first=build(warehouse_db)
    import src.warehouse as module
    original=module.publish_table
    def lose_employee(con,table,frame,definitions):
        if table=='dim_employee':
            frame=frame.loc[frame.employee_key!='100009']
        original(con,table,frame,definitions)
    monkeypatch.setattr(module,'publish_table',lose_employee)
    failed=build(warehouse_db)
    assert not failed['published'] and 'count reconciliation failed' in failed['error']
    with duckdb.connect(str(warehouse_db)) as con:
        assert warehouse_snapshot(con)==first['snapshot']


def test_forecast_extension_preserves_every_source_field_and_covers_all_forecasts(warehouse_db,monkeypatch):
    from src.verify_warehouse import check_source_payloads
    result = build(warehouse_db)
    assert result['published']
    extension = result['calendar_extension']
    assert (extension['source_rows'],extension['derived_rows'],extension['source_end'],extension['warehouse_end']) == (
        2557,90,'2026-12-31','2027-03-31')
    assert (extension['unknown_holiday_rows'],extension['unknown_working_day_rows']) == (90,64)
    row = next(r for r in result['tables'] if r['table']=='dim_date')
    assert (row['pq01_eligible_rows'],row['derived_rows'],row['warehouse_expected_rows'],row['warehouse_rows'],row['difference']) == (2557,90,2647,2647,0)
    original_connect = duckdb.connect
    def local_zone_connect(*args,**kwargs):
        con = original_connect(*args,**kwargs)
        con.execute("SET TimeZone='Asia/Calcutta'")
        return con
    with monkeypatch.context() as patch:
        patch.setattr(duckdb,'connect',local_zone_connect)
        checks = check_source_payloads(warehouse_db)
    assert len(checks)==23 and all(r['changed_source_rows']==0 for r in checks)
    with duckdb.connect(str(warehouse_db)) as con:
        assert con.execute('''SELECT count(*),count(distinct d.date_key) FROM dw.fact_forecast f
            JOIN dw.dim_date d ON f.forecast_month_key=d.date_key''').fetchone() == (72,6)
        assert con.execute("SELECT count(*) FROM dw.dim_date WHERE _wh_date_origin='SOURCE'").fetchone()[0] == 2557
        assert con.execute('''SELECT count(*),count(distinct date),count(distinct date_key),
            count(is_holiday),count(is_working_day) FROM dw.dim_date
            WHERE _wh_date_origin='DERIVED_FORECAST_CALENDAR' ''').fetchone() == (90,90,90,0,26)
        assert con.execute('''SELECT count(*) FROM dw.dim_date WHERE _wh_date_origin='DERIVED_FORECAST_CALENDAR'
            AND ((is_weekend='Y' AND is_working_day IS DISTINCT FROM 'N')
            OR (is_weekend='N' AND is_working_day IS NOT NULL) OR _wh_date_derivation IS NULL)''').fetchone()[0] == 0
        assert con.execute("SELECT count(*) FROM dw.fact_forecast WHERE _wh_reference_status='RESOLVED'").fetchone()[0] == 72


@pytest.mark.parametrize('day,week,fy,quarter,fiscal_month,month_end',[
    ('2027-01-01','53','FY2026-27','Q4','10','2027-01-31'),
    ('2028-02-29','9','FY2027-28','Q4','11','2028-02-29'),
    ('2027-04-01','13','FY2027-28','Q1','1','2027-04-30'),
    ('2026-12-31','53','FY2026-27','Q3','9','2026-12-31'),
])
def test_calendar_arithmetic_iso_weeks_leap_year_and_indian_fiscal_year(day,week,fy,quarter,fiscal_month,month_end):
    from datetime import date
    from src.warehouse import calendar_attributes
    row=calendar_attributes(date.fromisoformat(day))
    assert (row['week_of_year'],row['financial_year'],row['fiscal_quarter'],row['fiscal_month_number'],row['month_end_date']) == (
        week,fy,quarter,fiscal_month,month_end)
    assert row['date_key']==day.replace('-','')
    assert row['is_month_end']==('Y' if day==month_end else 'N')
    assert 'is_holiday' not in row and 'is_working_day' not in row


@pytest.mark.parametrize('months',[[],['2026-12-01']])
def test_calendar_does_not_extend_without_a_later_forecast_horizon(months):
    from datetime import date
    import pandas as pd
    from src.warehouse import calendar_attributes,extend_forecast_calendar
    original=calendar_attributes(date(2026,12,31)) | dict(is_holiday='N',is_working_day='Y')
    frames=dict(dim_date=pd.DataFrame([original]),fact_forecast=pd.DataFrame({'forecast_month':months}))
    result=extend_forecast_calendar(frames,{'dim_date':{}})
    assert result['derived_rows']==0 and len(frames['dim_date'])==1
    assert {c:frames['dim_date'].iloc[0][c] for c in original}==original


def test_calendar_extension_cannot_hide_inconsistent_source_arithmetic(warehouse_db):
    first=build(warehouse_db)
    with duckdb.connect(str(warehouse_db)) as con:
        con.execute("UPDATE raw.dim_date SET fiscal_quarter='Q1' WHERE date_key='20260101'")
    failed=build(warehouse_db)
    assert not failed['published'] and 'Source calendar disagrees' in failed['error']
    with duckdb.connect(str(warehouse_db)) as con:
        assert warehouse_snapshot(con)==first['snapshot']


def test_calendar_extension_requires_a_supplied_calendar(warehouse_db):
    with duckdb.connect(str(warehouse_db)) as con:
        con.execute('DELETE FROM raw.dim_date')
        sync_counts(con,'dim_date')
    failed=build(warehouse_db)
    assert not failed['published'] and 'absent source calendar' in failed['error']


def test_task_identity_is_independent_of_creation_date_and_unknown_assignment_history(warehouse_db):
    with duckdb.connect(str(warehouse_db)) as con:
        task=con.execute('SELECT min(task_id) FROM clean.fact_task').fetchone()[0]
        for schema in ('raw','clean'):
            con.execute(f"UPDATE {schema}.fact_task SET created_date='2020-01-01' WHERE task_id=?",[task])
    result=build(warehouse_db)
    assert result['published'] and result['completion_criteria_met']
    assert result['task_attribution']['verified_assignee_rows']==28848
    with duckdb.connect(str(warehouse_db)) as con:
        row=con.execute('''SELECT created_date,employee_key,_wh_reference_status,
            _wh_assignee_identity_status,_wh_history_attribution_status FROM dw.fact_task WHERE task_id=?''',[task]).fetchone()
        assert str(row[0])=='2020-01-01'
        assert row[1:]==(None,'RESOLVED','VERIFIED','UNRESOLVED_ASSIGNMENT_DATE')
        assert con.execute('SELECT count(*) FROM dw.fact_task WHERE employee_key IS NOT NULL').fetchone()[0]==0


def test_missing_task_assignee_blocks_publication_without_losing_prior_rows(warehouse_db):
    first=build(warehouse_db)
    with duckdb.connect(str(warehouse_db)) as con:
        task=con.execute('SELECT min(task_id) FROM clean.fact_task').fetchone()[0]
        for schema in ('raw','clean'):
            con.execute(f"UPDATE {schema}.fact_task SET assignee_employee_id='EMP-MISSING' WHERE task_id=?",[task])
    failed=build(warehouse_db)
    assert not failed['published'] and failed['unexplained_orphan_rows']==1
    missing=next(r for r in failed['orphans'] if r['table']=='fact_task')
    assert missing['key']=='assignee_employee_id' and not missing['safe_to_publish']
    with duckdb.connect(str(warehouse_db)) as con:
        assert warehouse_snapshot(con)==first['snapshot']


def test_payroll_reporting_preserves_totals_and_excludes_unattributed_employee_and_department(warehouse_db):
    result=build(warehouse_db)
    assert result['published'] and result['payroll_partition_reconciled']
    assert result['unsafe_dimension_attribution_rows']==0
    summaries={r['treatment']:r for r in result['payroll_attribution']}
    assert {k:v['rows'] for k,v in summaries.items()}=={
        'ALL_RECORDED':7344,'VERIFIED_EMPLOYEE_ATTRIBUTED':7342,'UNATTRIBUTED_REQUIRES_INVESTIGATION':2}
    with duckdb.connect(str(warehouse_db)) as con:
        assert set(con.execute('SELECT payroll_item_id,employee_id FROM dw.payroll_unattributed').fetchall())=={
            ('PI-X0003','EMP-9001'),('PI-X0004','EMP-9002')}
        assert con.execute('''SELECT count(*) FROM dw.payroll_employee_attributed
            WHERE employee_id IN ('EMP-9001','EMP-9002')''').fetchone()[0]==0
        assert con.execute('''SELECT count(*) FROM dw.payroll_unattributed
            WHERE _wh_attributed_employee_id IS NOT NULL OR _wh_attributed_department_id IS NOT NULL''').fetchone()[0]==0
        assert con.execute('''SELECT count(*) FROM dw.payroll_employee_attributed p
            JOIN dw.dim_employee e ON p._wh_attributed_employee_key=e.employee_key
            JOIN dw.dim_department d ON p._wh_attributed_department_id=d.department_id''').fetchone()[0]==7342
        for column in ('gross_pay','net_pay','total_deductions','employer_cost'):
            source=con.execute(f'SELECT sum(cast({column} AS DECIMAL(38,2))) FROM raw.fact_payroll').fetchone()[0]
            all_recorded=con.execute(f'SELECT sum({column}) FROM dw.payroll_all_recorded').fetchone()[0]
            attributed=con.execute(f'SELECT sum({column}) FROM dw.payroll_employee_attributed').fetchone()[0]
            unattributed=con.execute(f'SELECT sum({column}) FROM dw.payroll_unattributed').fetchone()[0]
            assert source==all_recorded==attributed+unattributed
        # Verified reference does not remove or hide the existing monthly grain warning.
        assert con.execute("SELECT count(*) FROM dw.payroll_employee_attributed WHERE _wh_reference_status='RESOLVED_WITH_SOURCE_WARNING'").fetchone()[0]==82


def test_unsafe_payroll_reporting_view_rolls_back(warehouse_db,monkeypatch):
    first=build(warehouse_db)
    import src.warehouse as module
    original=module.publish_reporting_views
    def include_unattributed(con):
        original(con)
        con.execute('CREATE OR REPLACE VIEW dw.payroll_employee_attributed AS SELECT * FROM dw.payroll_all_recorded')
    monkeypatch.setattr(module,'publish_reporting_views',include_unattributed)
    failed=build(warehouse_db)
    assert not failed['published'] and 'Unsafe reporting attribution' in failed['error']
    with duckdb.connect(str(warehouse_db)) as con:
        assert warehouse_snapshot(con)==first['snapshot']
