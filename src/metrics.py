"""PQ-04 transactional internal calculations and the B5 reporting entry point."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import duckdb

from .database import quote
from .dq import data_fingerprint, exists, lineage
from .dq_catalog import fingerprint
from .etl import ROOT
from .metric_catalog import HEADER, IMPLEMENTED_IDS, STAGE_METRICS, B2_POLICY, B3_POLICY, B4_POLICY, load_metric_dictionary
from .metric_inputs import B2_COLUMNS, EMPLOYEE_METRICS, validate_b2_sources, payroll_reconciliation
from .metric_finance import (B3_COLUMNS, B3_GRAINS, RECEIVABLES_SNAPSHOT,
    set_receivables_context, validate_finance_sources, validate_snapshot_dictionary)
from .metric_productivity import B4_COLUMNS, B4_GRAINS, validate_b4_sources, b4_source_summary


SQL_DIR = ROOT / 'sql/metrics'
MAIN_DATABASE = ROOT / 'data/pulseiq.duckdb'
PUBLICATION_REQUIREMENTS = (
    'verified_source_and_warehouse_lineage', 'matching_full_business_quality_approval',
    'validated_calculation_definitions', 'approved_metric_scope',
    'current_freshness', 'request_specific_privacy_and_complementary_suppression',
)
VIEW_COLUMNS = {
    metric_id: ('department_id', 'month_start_date', 'month_end', 'value', 'calculation_status')
    + (() if metric_id in ('M01', 'M02', 'M03') else
       ('numerator', 'denominator') if metric_id == 'M04' else
       ('numerator', 'denominator_total', 'denominator_periods', 'window_months'))
    for metric_id in IMPLEMENTED_IDS
}
VIEW_COLUMNS.update(B2_COLUMNS)
VIEW_COLUMNS.update(B3_COLUMNS)
VIEW_COLUMNS.update(B4_COLUMNS)


class MetricDeploymentError(ValueError):
    """No partial metric deployment may survive this failure."""


class MetricReleaseBlocked(PermissionError):
    """Public reporting is deliberately unavailable during B1-B4."""


def query_metric(database, metric_id, group_by=(), filters=None, *, service=None, caller=None):
    """Fail before accessing data, even if metadata or old quality results say ALLOW.

    No override, caller-provided approval or internal-query escape hatch exists.
    Privileged developers can inspect the documented SQL views in disposable DBs.
    """
    from .metric_governance import ReportingService
    if type(service) is ReportingService:
        return service.query(database, caller, metric_id, group_by, filters)
    raise MetricReleaseBlocked('B1-B4 reporting unavailable without a trusted B5 reporting service')


def _validate_sources(con):
    required = {
        'dw.fact_headcount_monthly': ('date_key', 'month_start_date', 'department_id',
                                    'headcount_start', 'hires', 'exits', 'voluntary_exits', 'headcount_end'),
        'dw.dim_employee': ('employee_key', 'employee_id', 'department_id', 'hire_date',
                            'exit_date', 'valid_from', 'valid_to', 'employment_type'),
        'dw.dim_date': ('date_key', 'date'),
    }
    for table, columns in required.items():
        if not exists(con, table):
            raise MetricDeploymentError(f'Missing metric source: {table}')
        actual = {r[0]: r[1] for r in con.execute(f'DESCRIBE {table}').fetchall()}
        if not set(columns) <= set(actual):
            raise MetricDeploymentError(f'Missing metric columns: {table}')
        for column in columns:
            expected = ('DATE' if column in ('date', 'month_start_date', 'hire_date', 'exit_date',
                                             'valid_from', 'valid_to') else 'VARCHAR'
                        if column in ('department_id', 'employee_id', 'employment_type') else 'BIGINT')
            if actual[column] != expected:
                raise MetricDeploymentError(f'Unreviewed metric source type: {table}.{column}')
    checks = {
        'Missing or duplicated department-month': '''SELECT count(*) FROM (
            SELECT department_id,month_start_date FROM dw.fact_headcount_monthly
            GROUP BY 1,2 HAVING count(*)<>1 OR department_id IS NULL OR month_start_date IS NULL)''',
        'Incorrect month/date-key relationship': '''SELECT count(*) FROM dw.fact_headcount_monthly h
            LEFT JOIN dw.dim_date d ON d.date_key=h.date_key
            WHERE h.month_start_date<>date_trunc('month',h.month_start_date)
               OR d.date IS DISTINCT FROM last_day(h.month_start_date)
               OR h.date_key IS DISTINCT FROM cast(strftime(last_day(h.month_start_date),'%Y%m%d') AS BIGINT)''',
        'Duplicated calendar key': '''SELECT count(*) FROM (
            SELECT date_key FROM dw.dim_date GROUP BY 1 HAVING count(*)>1)''',
        'Missing employee history input': '''SELECT count(*) FROM dw.dim_employee
            WHERE employee_key IS NULL OR employee_id IS NULL OR employee_id=''
               OR department_id IS NULL OR department_id='' OR hire_date IS NULL
               OR valid_from IS NULL OR valid_to IS NULL OR valid_from>valid_to
               OR employment_type IS NULL
               OR employment_type NOT IN ('Permanent','Fixed-Term Contract')''',
        'Duplicated employee surrogate key': '''SELECT count(*) FROM (
            SELECT employee_key FROM dw.dim_employee GROUP BY 1 HAVING count(*)>1)''',
        'Ambiguous employee department at reporting/event date': '''WITH points AS (
            SELECT DISTINCT e.employee_id,last_day(h.month_start_date) AS reference_date
            FROM dw.fact_headcount_monthly h JOIN dw.dim_employee e
              ON e.department_id=h.department_id
             AND last_day(h.month_start_date) BETWEEN e.valid_from AND e.valid_to
             AND e.hire_date<=last_day(h.month_start_date)
             AND (e.exit_date IS NULL OR e.exit_date>last_day(h.month_start_date))
            UNION
            SELECT DISTINCT e.employee_id,e.hire_date FROM dw.dim_employee e
            JOIN dw.fact_headcount_monthly h
              ON e.hire_date BETWEEN h.month_start_date AND last_day(h.month_start_date)
            UNION
            SELECT DISTINCT e.employee_id,e.exit_date FROM dw.dim_employee e
            JOIN dw.fact_headcount_monthly h
              ON e.exit_date BETWEEN h.month_start_date AND last_day(h.month_start_date)
        ) SELECT count(*) FROM (SELECT p.employee_id,p.reference_date FROM points p
            JOIN dw.dim_employee e ON e.employee_id=p.employee_id
             AND p.reference_date BETWEEN e.valid_from AND e.valid_to
            GROUP BY 1,2 HAVING count(DISTINCT e.department_id)>1)''',
    }
    for message, sql in checks.items():
        if con.execute(sql).fetchone()[0]:
            raise MetricDeploymentError(message)


def _governance_context(con, stage='B1'):
    context = {'lineage_status': 'NOT_VERIFIED', 'full_quality_gate': 'NOT_VERIFIED',
               'quality_run_id': None, 'release_status': f'BLOCKED_{stage}',
               'publication_requirements': PUBLICATION_REQUIREMENTS}
    if exists(con, 'audit.pipeline_runs'):
        _, _, _, engineering = lineage(con)
        context['lineage_status'] = engineering['status']
    if exists(con, 'dq.dq_runs'):
        row = con.execute('''SELECT dq_run_id,gate_decision FROM dq.dq_runs
            WHERE mode IN ('load','daily') ORDER BY started_at DESC LIMIT 1''').fetchone()
        if row:
            context['quality_run_id'], context['full_quality_gate'] = row
    return context


def _register_catalog(con, definitions, availability, upstream_fingerprint, deployment_key, stage='B1'):
    # All 12 original fields retain exact workbook text. CSV threshold text is
    # separate; derived units and implementation dependencies are clearly named.
    columns = [f'{quote(field)} VARCHAR NOT NULL' for field in HEADER]
    columns += [
        'minimum_group_size_csv VARCHAR NOT NULL', 'minimum_subjects BIGINT',
        'count_unit VARCHAR NOT NULL', 'implementation_dependencies VARCHAR',
        'implementation_status VARCHAR NOT NULL', 'view_name VARCHAR',
        'availability_status VARCHAR NOT NULL', 'release_status VARCHAR NOT NULL',
        'upstream_fingerprint VARCHAR NOT NULL', 'deployment_key VARCHAR NOT NULL',
        'policy_json VARCHAR', 'implementation_stage VARCHAR',
    ]
    con.execute('CREATE TABLE IF NOT EXISTS metrics.metric_metadata ('
                + ','.join(columns) + ',PRIMARY KEY(metric_id))')
    present = {r[0] for r in con.execute('DESCRIBE metrics.metric_metadata').fetchall()}
    for name in ('policy_json', 'implementation_stage'):
        if name not in present:
            con.execute(f'ALTER TABLE metrics.metric_metadata ADD COLUMN {name} VARCHAR')
    con.execute('DELETE FROM metrics.metric_metadata')
    rows = []
    for row in definitions:
        metric_id = row['metric_id']
        implemented = metric_id in STAGE_METRICS[stage]
        rows.append([row[k] for k in HEADER] + [
            row['minimum_group_size_csv'], row['minimum_subjects'], row['count_unit'],
            json.dumps(row['implementation_dependencies']) if implemented else None,
            'IMPLEMENTED' if implemented else 'NOT_IMPLEMENTED',
            f'metrics.{metric_id.lower()}' if implemented else None,
            availability[metric_id] if implemented else 'NOT_IMPLEMENTED',
            f'BLOCKED_{stage}' if implemented else 'NOT_IMPLEMENTED', upstream_fingerprint, deployment_key,
            json.dumps((B2_POLICY | B3_POLICY | B4_POLICY)[metric_id] | (
                {'availability_reason': 'NO_ACCEPTED_PREDICTIONS'} if metric_id=='M27' and availability[metric_id]=='NO_DATA' else {}), sort_keys=True)
                if implemented and metric_id in (B2_POLICY | B3_POLICY | B4_POLICY) else None,
            next((s for s,ids in STAGE_METRICS.items() if metric_id in ids),None) if implemented else None,
        ])
    placeholders = ','.join('?' for _ in rows[0])
    con.executemany(f'INSERT INTO metrics.metric_metadata VALUES ({placeholders})', rows)
    con.execute('CREATE OR REPLACE VIEW metrics.metric_catalog AS SELECT * FROM metrics.metric_metadata')


def deploy_metrics(database, *, source_dir=None, workbook=None, sql_dir=SQL_DIR, stage='B1', report_date=None):
    """Install the selected stage atomically in an existing disposable database.

    Internal deployment is allowed with BLOCK/unverified quality. Reporting is
    always blocked. The main persisted database is rejected before connecting.
    """
    if stage not in STAGE_METRICS:
        raise MetricDeploymentError('Unsupported metric stage')
    implemented_ids = STAGE_METRICS[stage]
    if stage not in ('B3','B4') and report_date is not None:
        raise MetricDeploymentError('Report date is supported only by B3/B4')
    database = Path(database).resolve()
    if database == MAIN_DATABASE.resolve():
        raise MetricDeploymentError('Metric deployment requires a disposable database; main database is protected')
    if not database.is_file():
        raise FileNotFoundError('Create or copy a disposable warehouse database before metric deployment')
    source_dir = Path(source_dir or ROOT / '03_Data/csv')
    workbook = Path(workbook or source_dir.parent / 'PulseIQ_Dataset.xlsx')
    source_hashes = {str(p.name): hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in (workbook, source_dir / 'metric_dictionary.csv')}
    if stage in ('B3','B4'):
        validate_snapshot_dictionary(source_dir/'data_dictionary.csv')
        source_hashes['data_dictionary.csv']=hashlib.sha256((source_dir/'data_dictionary.csv').read_bytes()).hexdigest()
    definitions = load_metric_dictionary(source_dir, workbook)
    sqls = {mid: (Path(sql_dir) / f'{mid}.sql').read_text(encoding='utf-8') for mid in implemented_ids}
    code_hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in (Path(__file__), Path(__file__).with_name('metric_catalog.py'))}
    if stage in ('B2','B3','B4'):
        code_hashes['metric_inputs.py'] = hashlib.sha256(Path(__file__).with_name('metric_inputs.py').read_bytes()).hexdigest()
    if stage in ('B3','B4'):
        code_hashes['metric_finance.py']=hashlib.sha256(Path(__file__).with_name('metric_finance.py').read_bytes()).hexdigest()
    if stage=='B4':
        code_hashes['metric_productivity.py']=hashlib.sha256(Path(__file__).with_name('metric_productivity.py').read_bytes()).hexdigest()
    requested_date = str(report_date or RECEIVABLES_SNAPSHOT) if stage in ('B3','B4') else None
    bundle = fingerprint([definitions, sqls, source_hashes, code_hashes, stage, requested_date])
    with duckdb.connect(str(database)) as con:
        con.execute("SET TimeZone='UTC'")
        for mid, sql in sqls.items():
            statements = con.extract_statements(sql)
            if len(statements) != 1 or statements[0].type.name != 'SELECT':
                raise MetricDeploymentError(f'{mid} must be one SELECT, not mutating SQL')
        con.execute('BEGIN TRANSACTION')
        try:
            _validate_sources(con)
            if stage in ('B2','B3','B4'):
                validate_b2_sources(con)
            if stage in ('B3','B4'):
                validate_finance_sources(con)
            if stage=='B4':
                validate_b4_sources(con)
            upstream = data_fingerprint(con)
            governance = _governance_context(con, stage)
            deployment_key = fingerprint([bundle, upstream, governance])
            con.execute('CREATE SCHEMA IF NOT EXISTS metrics')
            if stage in ('B3','B4'):
                set_receivables_context(con,report_date)
            availability = {}
            for mid, sql in sqls.items():
                view = f'metrics.{mid.lower()}'
                con.execute(f'CREATE OR REPLACE VIEW {view} AS {sql}')
                if tuple(r[0] for r in con.execute(f'DESCRIBE {view}').fetchall()) != VIEW_COLUMNS[mid]:
                    raise MetricDeploymentError(f'{mid} output columns violate its registered contract')
                grain = (B3_GRAINS | B4_GRAINS).get(mid,('employee_id' if mid in EMPLOYEE_METRICS else 'department_id','month_start_date'))
                columns=','.join(grain)
                if con.execute(f'''SELECT count(*) FROM (SELECT {columns}
                    FROM {view} GROUP BY {columns} HAVING count(*)<>1)''').fetchone()[0]:
                    raise MetricDeploymentError(f'{mid} output grain is not unique')
                total, available, provisional = con.execute(f'''SELECT count(*),count(*) FILTER(
                    WHERE calculation_status IN ('AVAILABLE','AVAILABLE_PROVISIONAL')),
                    count(*) FILTER(WHERE calculation_status='AVAILABLE_PROVISIONAL') FROM {view}''').fetchone()
                availability[mid] = ('NO_DATA' if not total else 'UNAVAILABLE' if not available
                                     else 'PARTIAL_INTERNAL' if available<total else 'PROVISIONAL_INTERNAL'
                                     if provisional else 'AVAILABLE_INTERNAL')
            for mid, field in [('M01', 'headcount_end'), ('M02', 'hires'), ('M03', 'exits')]:
                if con.execute(f'''SELECT count(*) FROM metrics.{mid.lower()} m
                    JOIN dw.fact_headcount_monthly h USING(department_id,month_start_date)
                    WHERE h.{field} IS NOT NULL AND m.value IS DISTINCT FROM h.{field}''').fetchone()[0]:
                    raise MetricDeploymentError(f'{mid} employee-history mapping does not reconcile with {field}')
            existing_views = {r[0] for r in con.execute('''SELECT view_name FROM duckdb_views()
                WHERE schema_name='metrics' ''').fetchall()}
            allowed = {mid.lower() for mid in implemented_ids} | {'metric_catalog'}
            if existing_views - allowed:
                raise MetricDeploymentError('Unexpected metric views: an earlier stage cannot replace later stages')
            _register_catalog(con, definitions, availability, upstream, deployment_key, stage)
            con.execute('''CREATE TABLE IF NOT EXISTS metrics.metric_builds (
                deployment_key VARCHAR PRIMARY KEY,bundle_fingerprint VARCHAR NOT NULL,
                upstream_fingerprint VARCHAR NOT NULL,stage VARCHAR NOT NULL,
                created_at TIMESTAMPTZ NOT NULL,governance_json VARCHAR NOT NULL)''')
            con.execute('''INSERT INTO metrics.metric_builds VALUES (?,?,?,?,?,?)
                ON CONFLICT DO NOTHING''', [deployment_key, bundle, upstream, stage,
                datetime.now(timezone.utc), json.dumps(governance, sort_keys=True)])
            if data_fingerprint(con) != upstream:
                raise MetricDeploymentError('Metric deployment changed protected upstream content')
            for p in (workbook, source_dir / 'metric_dictionary.csv', *((source_dir/'data_dictionary.csv',) if stage in ('B3','B4') else ())):
                if hashlib.sha256(p.read_bytes()).hexdigest() != source_hashes[p.name]:
                    raise MetricDeploymentError('Official dictionary changed during deployment')
            reconciliation = payroll_reconciliation(con) if stage in ('B2','B3','B4') else None
            productivity = b4_source_summary(con) if stage=='B4' else None
            if reconciliation and reconciliation['partition_status'] == 'MISMATCH':
                raise MetricDeploymentError('Payroll aggregate partition does not reconcile')
            con.execute('COMMIT')
        except Exception:
            con.execute('ROLLBACK')
            raise
    result = dict(stage=stage, deployment_key=deployment_key, implemented=list(implemented_ids),
                catalog_entries=28, availability=availability, governance=governance,
                upstream_fingerprint=upstream, release_status=f'BLOCKED_{stage}')
    if reconciliation is not None:
        result['payroll_reconciliation'] = reconciliation
    if stage in ('B3','B4'):
        result.update(report_date=requested_date,snapshot_date=str(RECEIVABLES_SNAPSHOT),
                      implemented=list(implemented_ids),
                      deployed_metric_views=list(implemented_ids),
                      officially_implemented=len(implemented_ids),partial_implementation=[])
    if productivity is not None:
        result['productivity_ai_sources']=productivity
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True,
                        help='Existing disposable database; the main database is refused')
    parser.add_argument('--stage', choices=tuple(STAGE_METRICS), default='B4')
    parser.add_argument('--report-date', help='B3/B4 receivables date; defaults to documented 2026-09-30 snapshot')
    result = deploy_metrics(**vars(parser.parse_args()))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
