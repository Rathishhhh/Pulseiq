"""B1 correctness and governance: independent fixtures, disposable databases only."""

import calendar
import csv
from datetime import date
from decimal import Decimal
from shutil import copyfile, copytree

import duckdb
from openpyxl import Workbook, load_workbook
import pytest

from src.dq import data_fingerprint
from src.etl import ROOT
from src.metric_catalog import (
    HEADER, IMPLEMENTED_IDS, METRIC_IDS, NA_IDS, MetricDefinitionError,
    load_metric_dictionary,
)
from src.metrics import (
    MAIN_DATABASE, PUBLICATION_REQUIREMENTS, SQL_DIR, MetricDeploymentError,
    MetricReleaseBlocked, deploy_metrics, query_metric,
)


def employee(key, identity, department, hired, exited=None, start=None, end='9999-12-31'):
    return (key, identity, department, hired, exited, start or hired, end, 'Permanent')


def create_database(path, employees, monthly):
    with duckdb.connect(str(path)) as con:
        con.execute('CREATE SCHEMA dw')
        con.execute('''CREATE TABLE dw.dim_employee(employee_key BIGINT,employee_id VARCHAR,
            department_id VARCHAR,hire_date DATE,exit_date DATE,valid_from DATE,valid_to DATE,
            employment_type VARCHAR)''')
        con.execute('''CREATE TABLE dw.fact_headcount_monthly(date_key BIGINT,month_start_date DATE,
            department_id VARCHAR,headcount_start BIGINT,hires BIGINT,exits BIGINT,
            voluntary_exits BIGINT,headcount_end BIGINT)''')
        con.execute('CREATE TABLE dw.dim_date(date_key BIGINT,date DATE)')
        if employees:
            con.executemany('INSERT INTO dw.dim_employee VALUES (?,?,?,?,?,?,?,?)', employees)
        if monthly:
            rows, days = [], set()
            for month, department, starting, hires, exits, voluntary, ending in monthly:
                end = date(month.year, month.month, calendar.monthrange(month.year, month.month)[1])
                key = int(end.strftime('%Y%m%d'))
                rows.append((key, month, department, starting, hires, exits, voluntary, ending))
                days.add((key, end))
            con.executemany('INSERT INTO dw.fact_headcount_monthly VALUES (?,?,?,?,?,?,?,?)', rows)
            con.executemany('INSERT INTO dw.dim_date VALUES (?,?)', sorted(days))
    return path


@pytest.fixture
def history_db(tmp_path):
    # E1 transfers A->B on February 1. E3/E4/E6 exit on month-end;
    # E2/E5 join on month-end, including leap day. Expected counters are literal.
    employees = [
        employee(1, 'E1', 'A', '2023-01-01', end='2024-01-31'),
        employee(2, 'E1', 'B', '2023-01-01', start='2024-02-01'),
        employee(3, 'E2', 'A', '2024-01-31'),
        employee(4, 'E3', 'A', '2023-01-01', '2024-01-31', end='2024-01-31'),
        employee(5, 'E4', 'B', '2024-02-01', '2024-02-29', end='2024-02-29'),
        employee(6, 'E5', 'B', '2024-02-29'),
        employee(7, 'E6', 'A', '2024-03-01', '2024-03-31', end='2024-03-31'),
    ]
    monthly = [
        (date(2024, 1, 1), 'A', 2, 1, 1, 1, 2),
        (date(2024, 1, 1), 'B', 0, 0, 0, 0, 0),
        (date(2024, 2, 1), 'A', 2, 0, 0, 0, 1),
        (date(2024, 2, 1), 'B', 0, 2, 1, 0, 2),
        (date(2024, 3, 1), 'A', 1, 1, 1, 0, 1),
        (date(2024, 3, 1), 'B', 2, 0, 0, 0, 2),
    ]
    return create_database(tmp_path / 'history.duckdb', employees, monthly)


@pytest.fixture
def rolling_db(tmp_path):
    # A starts with 20 people. Each of 12 months has one replacement hire and
    # one exit; six exits are voluntary. B has 10 stable people. No exit reason
    # is supplied to the employee dimension: voluntary counts are authoritative.
    employees = []
    for i in range(20):
        exited = f'2024-{i + 1:02}-15' if i < 12 else None
        employees.append(employee(i + 1, f'OLD{i}', 'A', '2020-01-01', exited))
    for i in range(12):
        employees.append(employee(100 + i, f'NEW{i}', 'A', f'2024-{i + 1:02}-15'))
    employees.extend(employee(200 + i, f'B{i}', 'B', '2020-01-01') for i in range(10))
    monthly = []
    for i in range(14):
        month = date(2024 + i // 12, 1 + i % 12, 1)
        monthly.append((month, 'A', 20, int(i < 12), int(i < 12), int(i < 12 and i % 2 == 0), 20))
        monthly.append((month, 'B', 10, 0, 0, 0, 10))
    return create_database(tmp_path / 'rolling.duckdb', employees, monthly)


def fetch(database, sql, parameters=None):
    with duckdb.connect(str(database), read_only=True) as con:
        return con.execute(sql, parameters or []).fetchall()


def metrics_snapshot(database):
    with duckdb.connect(str(database), read_only=True) as con:
        con.execute("SET TimeZone='UTC'")
        names = con.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='metrics' ORDER BY 1").fetchall()
        return [(name, con.execute(f'SELECT * FROM metrics.{name} ORDER BY ALL').fetchall()) for (name,) in names]


@pytest.fixture
def dictionary_project(tmp_path):
    official = load_metric_dictionary()
    source = tmp_path / 'csv'
    source.mkdir()
    workbook = tmp_path / 'dictionary.xlsx'
    book = Workbook()
    sheet = book.active
    sheet.title = 'metric_dictionary'
    sheet.append(HEADER)
    for row in official:
        sheet.append([row[k] for k in HEADER])
    book.save(workbook)
    book.close()
    with (source / 'metric_dictionary.csv').open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows({k: row['minimum_group_size_csv'] if k == 'minimum_group_size' else row[k]
                         for k in HEADER} for row in official)
    return source, workbook


def edit_csv(source, edit):
    path = source / 'metric_dictionary.csv'
    with path.open(encoding='utf-8', newline='') as handle:
        rows = list(csv.DictReader(handle))
    edit(rows)
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(rows)


def test_official_dictionary_all_metadata_and_nine_representations():
    rows = load_metric_dictionary()
    assert [r['metric_id'] for r in rows] == list(METRIC_IDS)
    assert {r['metric_id'] for r in rows if r['minimum_group_size'] == 'n/a'} == NA_IDS
    assert sum(r['minimum_group_size'] != r['minimum_group_size_csv'] for r in rows) == 9
    assert all(r['minimum_group_size_csv'] == '' and r['minimum_subjects'] is None
               for r in rows if r['metric_id'] in NA_IDS)
    assert [r['minimum_subjects'] for r in rows[:6]] == [5, 5, 5, 10, 10, 10]
    assert rows[21]['count_unit'] == 'tasks'


@pytest.mark.parametrize('field', HEADER[1:])
def test_dictionary_rejects_every_unexpected_field_difference(dictionary_project, field):
    source, workbook = dictionary_project
    edit_csv(source, lambda rows: rows[0].__setitem__(field, 'unexpected'))
    with pytest.raises(MetricDefinitionError, match='M01.' + field):
        load_metric_dictionary(source, workbook)


@pytest.mark.parametrize('case', ['missing', 'extra', 'duplicate', 'wrong_id'])
def test_dictionary_exact_id_set(dictionary_project, case):
    source, workbook = dictionary_project
    def edit(rows):
        if case == 'missing':
            rows.pop()
        elif case == 'extra':
            rows.append(rows[0].copy())
        elif case == 'duplicate':
            rows[1]['metric_id'] = 'M01'
        else:
            rows[1]['metric_id'] = 'M99'
    edit_csv(source, edit)
    with pytest.raises(MetricDefinitionError, match='28 unique'):
        load_metric_dictionary(source, workbook)


@pytest.mark.parametrize('threshold', ['', 'n/a', '0', '5 tasks', '5.0'])
def test_missing_or_changed_threshold_never_authorizes(dictionary_project, threshold):
    source, workbook = dictionary_project
    edit_csv(source, lambda rows: rows[0].__setitem__('minimum_group_size', threshold))
    with pytest.raises(MetricDefinitionError):
        load_metric_dictionary(source, workbook)


def test_na_exception_is_specific_to_authorized_field_and_id(dictionary_project):
    source, workbook = dictionary_project
    edit_csv(source, lambda rows: rows[15].__setitem__('minimum_group_size', 'n/a'))
    # Both exact workbook n/a and exact export n/a agree: legitimate metadata,
    # but no longer one of the nine documented blank-export differences.
    assert load_metric_dictionary(source, workbook)[15]['minimum_group_size_csv'] == 'n/a'
    edit_csv(source, lambda rows: rows[15].__setitem__('owner_team', ''))
    with pytest.raises(MetricDefinitionError, match='M16.owner_team'):
        load_metric_dictionary(source, workbook)


def test_changed_implemented_formula_requires_review_even_when_both_sources_agree(dictionary_project):
    source, workbook = dictionary_project
    edit_csv(source, lambda rows: rows[3].__setitem__('formula', 'Exits / headcount_end x 100'))
    book = load_workbook(workbook)
    book['metric_dictionary'].cell(5, HEADER.index('formula') + 1, 'Exits / headcount_end x 100')
    book.save(workbook)
    book.close()
    with pytest.raises(MetricDefinitionError, match='Unreviewed B1'):
        load_metric_dictionary(source, workbook)


def test_blank_authoritative_metadata_is_not_validated_by_matching_blank_csv(dictionary_project):
    source, workbook = dictionary_project
    edit_csv(source, lambda rows: rows[0].__setitem__('business_definition', ''))
    book = load_workbook(workbook)
    book['metric_dictionary'].cell(2, HEADER.index('business_definition') + 1).value = None
    book.save(workbook)
    book.close()
    with pytest.raises(MetricDefinitionError, match='Missing official metadata'):
        load_metric_dictionary(source, workbook)


@pytest.mark.parametrize('metric_id,expected', [
    ('M01', [('A', date(2024, 1, 1), 2), ('A', date(2024, 2, 1), 1), ('A', date(2024, 3, 1), 1),
             ('B', date(2024, 1, 1), 0), ('B', date(2024, 2, 1), 2), ('B', date(2024, 3, 1), 2)]),
    ('M02', [('A', date(2024, 1, 1), 1), ('A', date(2024, 2, 1), 0), ('A', date(2024, 3, 1), 1),
             ('B', date(2024, 1, 1), 0), ('B', date(2024, 2, 1), 2), ('B', date(2024, 3, 1), 0)]),
    ('M03', [('A', date(2024, 1, 1), 1), ('A', date(2024, 2, 1), 0), ('A', date(2024, 3, 1), 1),
             ('B', date(2024, 1, 1), 0), ('B', date(2024, 2, 1), 1), ('B', date(2024, 3, 1), 0)]),
])
def test_employee_counts_transfers_boundaries_and_history(history_db, metric_id, expected):
    deploy_metrics(history_db)
    assert fetch(history_db, f'SELECT department_id,month_start_date,value FROM metrics.{metric_id.lower()} ORDER BY 1,2') == expected


def test_same_department_overlapping_versions_do_not_multiply_people_or_events(history_db):
    with duckdb.connect(str(history_db)) as con:
        con.execute("INSERT INTO dw.dim_employee VALUES (88,'E2','A','2024-01-31',NULL,'2024-01-31','2024-02-15','Permanent')")
    deploy_metrics(history_db)
    assert fetch(history_db, "SELECT value FROM metrics.m01 WHERE department_id='A' AND month_start_date='2024-01-01'") == [(2,)]
    assert fetch(history_db, "SELECT value FROM metrics.m02 WHERE department_id='A' AND month_start_date='2024-01-01'") == [(1,)]


def test_conflicting_effective_departments_fail_safely(history_db):
    with duckdb.connect(str(history_db)) as con:
        con.execute("INSERT INTO dw.dim_employee VALUES (88,'E2','B','2024-01-31',NULL,'2024-01-31','2024-02-15','Permanent')")
    with pytest.raises(MetricDeploymentError, match='Ambiguous employee department'):
        deploy_metrics(history_db)
    assert not fetch(history_db, "SELECT schema_name FROM information_schema.schemata WHERE schema_name='metrics'")


def test_m04_uses_starting_headcount_without_integer_division(history_db):
    deploy_metrics(history_db)
    assert fetch(history_db, "SELECT value,numerator,denominator FROM metrics.m04 WHERE department_id='A' AND month_start_date='2024-01-01'") == [(50.0, 1, 2)]
    # A's ending headcount is 1 in February, but the official denominator is 2.
    assert fetch(history_db, "SELECT denominator FROM metrics.m04 WHERE department_id='A' AND month_start_date='2024-02-01'") == [(2,)]
    assert fetch(history_db, "SELECT value,calculation_status FROM metrics.m04 WHERE department_id='B' AND month_start_date='2024-02-01'") == [(None, 'ZERO_DENOMINATOR')]


@pytest.mark.parametrize('field', ['headcount_start', 'exits'])
def test_m04_null_inputs_are_explicit(history_db, field):
    with duckdb.connect(str(history_db)) as con:
        con.execute(f"UPDATE dw.fact_headcount_monthly SET {field}=NULL WHERE department_id='A' AND month_start_date='2024-01-01'")
    deploy_metrics(history_db)
    assert fetch(history_db, "SELECT value,calculation_status FROM metrics.m04 WHERE department_id='A' AND month_start_date='2024-01-01'") == [(None, 'MISSING_INPUT')]


@pytest.mark.parametrize('metric_id,expected', [('M05', [60, 55, 50]), ('M06', [30, 25, 25])])
def test_rolling_metrics_independent_twelve_month_answers(rolling_db, metric_id, expected):
    deploy_metrics(rolling_db)
    rows = fetch(rolling_db, f"SELECT value,window_months,calculation_status FROM metrics.{metric_id.lower()} WHERE department_id='A' AND month_start_date>='2024-12-01' ORDER BY month_start_date")
    assert rows == [(float(x), 12, 'AVAILABLE') for x in expected]
    assert fetch(rolling_db, f"SELECT count(*) FROM metrics.{metric_id.lower()} WHERE month_start_date<'2024-12-01' AND value IS NULL AND calculation_status='INCOMPLETE_WINDOW'") == [(22,)]


@pytest.mark.parametrize('metric_id', ['M05', 'M06'])
def test_calendar_gap_is_not_filled_by_an_older_row(rolling_db, metric_id):
    with duckdb.connect(str(rolling_db)) as con:
        con.execute("DELETE FROM dw.fact_headcount_monthly WHERE department_id='A' AND month_start_date='2024-05-01'")
    deploy_metrics(rolling_db)
    assert fetch(rolling_db, f"SELECT value,window_months,calculation_status FROM metrics.{metric_id.lower()} WHERE department_id='A' AND month_start_date='2025-02-01'") == [(None, 11, 'INCOMPLETE_WINDOW')]


@pytest.mark.parametrize('metric_id,field', [('M05', 'exits'), ('M05', 'headcount_end'),
                                           ('M06', 'voluntary_exits'), ('M06', 'headcount_end')])
def test_rolling_null_does_not_silently_shrink_the_average(rolling_db, metric_id, field):
    with duckdb.connect(str(rolling_db)) as con:
        con.execute(f"UPDATE dw.fact_headcount_monthly SET {field}=NULL WHERE department_id='A' AND month_start_date='2024-05-01'")
    deploy_metrics(rolling_db)
    assert fetch(rolling_db, f"SELECT value,calculation_status FROM metrics.{metric_id.lower()} WHERE department_id='A' AND month_start_date='2024-12-01'") == [(None, 'MISSING_INPUT')]


@pytest.mark.parametrize('metric_id', ['M04', 'M05', 'M06'])
def test_zero_population_has_null_rate_not_zero_or_infinity(tmp_path, metric_id):
    months = [(date(2024, i, 1), 'A', 0, 0, 0, 0, 0) for i in range(1, 13)]
    database = create_database(tmp_path / 'zero.duckdb', [], months)
    deploy_metrics(database)
    assert fetch(database, f"SELECT value,calculation_status FROM metrics.{metric_id.lower()} WHERE month_start_date='2024-12-01'") == [(None, 'ZERO_DENOMINATOR')]


def test_rolling_uses_average_headcount_and_preserves_exact_components(rolling_db):
    with duckdb.connect(str(rolling_db)) as con:
        con.execute("INSERT INTO dw.dim_employee VALUES (999,'EXTRA','A','2024-07-01',NULL,'2024-07-01','9999-12-31','Permanent')")
        con.execute("UPDATE dw.fact_headcount_monthly SET headcount_end=21 WHERE department_id='A' AND month_start_date>='2024-07-01'")
        con.execute("UPDATE dw.fact_headcount_monthly SET hires=2 WHERE department_id='A' AND month_start_date='2024-07-01'")
        con.execute("UPDATE dw.fact_headcount_monthly SET headcount_start=21 WHERE department_id='A' AND month_start_date>'2024-07-01'")
    deploy_metrics(rolling_db)
    value, numerator, total, periods = fetch(rolling_db, "SELECT value,numerator,denominator_total,denominator_periods FROM metrics.m05 WHERE department_id='A' AND month_start_date='2024-12-01'")[0]
    # Six months at 20 and six at 21: average 20.5; 12 / 20.5 * 100.
    expected = Decimal(12) / Decimal('20.5') * 100
    assert value == pytest.approx(float(expected), rel=1e-14)
    assert (numerator, total, periods) == (12, 246, 12)


def test_company_ratio_uses_components_not_average_department_percentages(rolling_db):
    deploy_metrics(rolling_db)
    # A: 12 exits / 20. B: 0 / 10. Company: 12 / 30 = 40%, not 30%.
    result = fetch(rolling_db, "SELECT 1200.0*sum(numerator)/sum(denominator_total),avg(value) FROM metrics.m05 WHERE month_start_date='2024-12-01'")
    assert result == [(40.0, 30.0)]


def test_independent_verifier_and_repeatability(rolling_db):
    from src.verify_metrics import verify_metrics
    report = verify_metrics(rolling_db)
    assert report['engineering_verification_passed']
    assert all(report['checks'].values())
    assert all(row['mismatches'] == 0 and row['rows'] == 28
               for row in report['independent_comparisons'].values())
    assert report['certification'] == 'NOT_CERTIFIED_INTERNAL_B1_ONLY'


@pytest.mark.parametrize('metric_id', IMPLEMENTED_IDS)
def test_output_grain_unique_and_no_employee_detail(history_db, metric_id):
    deploy_metrics(history_db)
    assert fetch(history_db, f'SELECT count(*) FROM (SELECT department_id,month_start_date FROM metrics.{metric_id.lower()} GROUP BY 1,2 HAVING count(*)>1)') == [(0,)]
    columns = {r[0] for r in fetch(history_db, f'DESCRIBE metrics.{metric_id.lower()}')}
    assert not columns & {'employee_id', 'employee_key', 'full_name', 'group_size'}


def test_catalog_exactly_28_six_implemented_and_no_fake_views(history_db):
    deploy_metrics(history_db)
    rows = fetch(history_db, 'SELECT metric_id,implementation_status,view_name,release_status FROM metrics.metric_catalog ORDER BY metric_id')
    assert [r[0] for r in rows] == list(METRIC_IDS)
    assert rows[:6] == [(mid, 'IMPLEMENTED', f'metrics.{mid.lower()}', 'BLOCKED_B1') for mid in IMPLEMENTED_IDS]
    assert all(row[1:] == ('NOT_IMPLEMENTED', None, 'NOT_IMPLEMENTED') for row in rows[6:])
    assert {r[0] for r in fetch(history_db, "SELECT view_name FROM duckdb_views() WHERE schema_name='metrics'")} == {'metric_catalog', 'm01', 'm02', 'm03', 'm04', 'm05', 'm06'}
    assert fetch(history_db, "SELECT minimum_group_size,minimum_group_size_csv,minimum_subjects FROM metrics.metric_catalog WHERE metric_id='M26'") == [('n/a', '', None)]


def test_empty_source_is_explicit_not_fake_success(tmp_path):
    database = create_database(tmp_path / 'empty.duckdb', [], [])
    report = deploy_metrics(database)
    assert set(report['availability'].values()) == {'NO_DATA'}
    assert report['governance']['lineage_status'] == 'NOT_VERIFIED'
    assert fetch(database, "SELECT count(*) FROM metrics.metric_catalog WHERE implementation_status='IMPLEMENTED'") == [(6,)]
    assert fetch(database, 'SELECT count(*) FROM metrics.m01') == [(0,)]


def test_idempotent_deployment_and_upstream_preservation(history_db):
    with duckdb.connect(str(history_db), read_only=True) as con:
        before = data_fingerprint(con)
    first = deploy_metrics(history_db)
    snapshot = metrics_snapshot(history_db)
    second = deploy_metrics(history_db)
    assert first == second and metrics_snapshot(history_db) == snapshot
    assert fetch(history_db, 'SELECT count(*) FROM metrics.metric_builds') == [(1,)]
    with duckdb.connect(str(history_db), read_only=True) as con:
        assert data_fingerprint(con) == before


@pytest.mark.parametrize('already_deployed', [False, True])
def test_failure_mid_deployment_rolls_back_every_object(history_db, tmp_path, already_deployed):
    if already_deployed:
        deploy_metrics(history_db)
    before = metrics_snapshot(history_db)
    sql_dir = tmp_path / 'bad-sql'
    copytree(SQL_DIR, sql_dir)
    (sql_dir / 'M06.sql').write_text('SELECT * FROM dw.missing_table', encoding='utf-8')
    with pytest.raises(duckdb.Error):
        deploy_metrics(history_db, sql_dir=sql_dir)
    assert metrics_snapshot(history_db) == before
    if not already_deployed:
        assert not fetch(history_db, "SELECT schema_name FROM information_schema.schemata WHERE schema_name='metrics'")


@pytest.mark.parametrize('sql', ['DELETE FROM dw.dim_employee', 'SELECT 1; SELECT 2'])
def test_mutating_or_multiple_sql_statements_rejected(history_db, tmp_path, sql):
    sql_dir = tmp_path / 'invalid-sql'
    copytree(SQL_DIR, sql_dir)
    (sql_dir / 'M06.sql').write_text(sql, encoding='utf-8')
    with pytest.raises(MetricDeploymentError, match='one SELECT'):
        deploy_metrics(history_db, sql_dir=sql_dir)


@pytest.mark.parametrize('change,message', [
    ("INSERT INTO dw.fact_headcount_monthly SELECT * FROM dw.fact_headcount_monthly LIMIT 1", 'department-month'),
    ("UPDATE dw.fact_headcount_monthly SET date_key=20240130 WHERE month_start_date='2024-01-01'", 'month/date-key'),
    ("UPDATE dw.dim_employee SET hire_date=NULL WHERE employee_key=1", 'Missing employee history'),
    ("UPDATE dw.fact_headcount_monthly SET hires=99 WHERE department_id='A' AND month_start_date='2024-01-01'", 'does not reconcile'),
    ('ALTER TABLE dw.fact_headcount_monthly DROP COLUMN voluntary_exits', 'Missing metric columns'),
])
def test_bad_source_dependencies_fail_explicitly(history_db, change, message):
    with duckdb.connect(str(history_db)) as con:
        con.execute(change)
    with pytest.raises(MetricDeploymentError, match=message):
        deploy_metrics(history_db)


@pytest.mark.parametrize('metric_id', METRIC_IDS)
def test_no_public_release_even_for_large_populations_or_company_totals(metric_id):
    with pytest.raises(MetricReleaseBlocked, match='unavailable'):
        query_metric('not-opened.duckdb', metric_id)


def test_main_database_is_refused_before_connecting(monkeypatch):
    monkeypatch.setattr(duckdb, 'connect', lambda *a, **k: pytest.fail('main database must not be connected'))
    with pytest.raises(MetricDeploymentError, match='main database is protected'):
        deploy_metrics(MAIN_DATABASE)


def test_missing_database_not_created(tmp_path):
    database = tmp_path / 'absent.duckdb'
    with pytest.raises(FileNotFoundError):
        deploy_metrics(database)
    assert not database.exists()


@pytest.fixture(scope='session')
def official_b1_copy(tmp_path_factory):
    path = tmp_path_factory.mktemp('pq04-official-copy') / 'copy.duckdb'
    copyfile(MAIN_DATABASE, path)
    report = deploy_metrics(path)
    return path, report


def test_official_snapshot_mapping_quality_and_existing_structure_preserved(official_b1_copy):
    database, report = official_b1_copy
    assert report['governance']['lineage_status'] == 'PASS'
    assert report['governance']['full_quality_gate'] == 'BLOCK'
    assert report['release_status'] == 'BLOCKED_B1'
    assert len(PUBLICATION_REQUIREMENTS) == 6
    for mid in IMPLEMENTED_IDS:
        assert fetch(database, f'SELECT count(*) FROM metrics.{mid.lower()}') == [(891,)]
    assert fetch(database, "SELECT count(*) FROM information_schema.tables WHERE table_schema='dw' AND table_type='BASE TABLE'") == [(23,)]
    assert fetch(database, "SELECT count(*) FROM information_schema.tables WHERE table_schema='dw' AND table_type='VIEW'") == [(4,)]
    with duckdb.connect(str(database), read_only=True) as con:
        assert data_fingerprint(con) == report['upstream_fingerprint']
    with pytest.raises(MetricReleaseBlocked):
        query_metric(database, 'M01', filters={'department_id': 'D01'})


def test_internal_metrics_do_not_join_legacy_privacy_allowlist(official_b1_copy, tmp_path):
    from src.dq_privacy import SURFACES
    assert set(SURFACES) == {'M09', 'M22'}
    original, _ = official_b1_copy
    database = tmp_path / 'forged-metadata.duckdb'
    copyfile(original, database)
    with duckdb.connect(str(database)) as con:
        # Even forged deployment metadata cannot activate a reporting route.
        con.execute("UPDATE metrics.metric_metadata SET release_status='ALLOW' WHERE metric_id='M01'")
    with pytest.raises(MetricReleaseBlocked):
        query_metric(database, 'M01')
