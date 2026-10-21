"""PQ-03 SQL execution, restricted evidence and an explicit downstream gate."""

import argparse
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import duckdb

from .contracts import SOURCE_TABLES
from .database import quote
from .dq_catalog import CHECK_IDS, DECISION_VERSION, SQL_DIR, fingerprint, load_catalog
from .dq_privacy import audit_groups
from . import dq_storage
from .etl import ROOT
from .validation import parse_value
from .warehouse import read_inputs, warehouse_snapshot
from .verify_warehouse import check_source_payloads


class Unavailable(ValueError):
    """Required data/evaluation surface is absent, not proof of quality."""


# Only these rule inputs are adapted. Parsing reuses PQ-01's lossless parser.
FIELDS = {
    'fact_payroll': dict(payroll_item_id='text',employee_id='text',run_id='text',
                        period_end_date='date',employer_cost='decimal',lop_days='decimal'),
    'fact_ledger': dict(line_id='text',entry_id='text',posting_period='text',account_code='text',
                       debit='decimal',credit='decimal'),
    'dim_employee': dict(employee_key='integer',employee_id='text',is_current='text',
                         exit_date='date',valid_from='date',valid_to='date'),
    'fact_attendance_monthly': dict(attendance_fact_id='text',employee_id='text',
                                   period_end_date='date',unpaid_absence_days='decimal',half_days_unpaid='decimal'),
    'fact_invoice': dict(invoice_id='text',amount_paid='decimal',total_amount='decimal',balance_due='decimal'),
    'fact_expense': dict(expense_id='text',amount_excl_gst='decimal',gst_amount='decimal',total_amount='decimal'),
    'fact_task': dict(task_id='text',assignee_employee_id='text',status='text',started_date='date',completed_date='date'),
    'fact_leave': dict(leave_request_id='text',employee_id='text',start_date='date',end_date='date'),
    'fact_attrition_risk': dict(prediction_id='text',employee_id='text',as_of_date='date'),
    'fact_anomaly': dict(result_id='text',employee_id='text',scored_at='timestamp'),
}
EMPLOYEE_FACTS = {
    'fact_payroll': ('payroll_item_id','employee_id'),
    'fact_attendance_monthly': ('attendance_fact_id','employee_id'),
    'fact_leave': ('leave_request_id','employee_id'),
    'fact_anomaly': ('result_id','employee_id'),
    'fact_attrition_risk': ('prediction_id','employee_id'),
    'fact_task': ('task_id','assignee_employee_id'),
}
DEPENDENCIES = {
    'DQ-C01': {'fact_payroll': ('period_end_date','employer_cost'),
               'fact_ledger': ('posting_period','account_code','debit','credit')},
    'DQ-C02': {'fact_ledger': ('entry_id','debit','credit')},
    'DQ-C03': {'fact_payroll': ('employee_id','run_id')},
    'DQ-C04': {'dim_employee': ('employee_id',)} | {t: cols for t,cols in EMPLOYEE_FACTS.items()},
    'DQ-C05': {'fact_attendance_monthly': ('attendance_fact_id','employee_id','period_end_date'),
               'dim_employee': ('employee_id','is_current','exit_date')},
    'DQ-C06': {'fact_attendance_monthly': ('employee_id','period_end_date','unpaid_absence_days','half_days_unpaid'),
               'fact_payroll': ('employee_id','period_end_date','lop_days')},
    'DQ-C07': {'fact_invoice': tuple(FIELDS['fact_invoice'])},
    'DQ-C08': {'fact_expense': tuple(FIELDS['fact_expense'])},
    'DQ-C09': {'fact_task': ('task_id','status','started_date','completed_date')},
    'DQ-C10': {'fact_leave': ('leave_request_id','start_date','end_date')},
    'DQ-C11': {'fact_attrition_risk': ('prediction_id','as_of_date'),
               'fact_anomaly': ('result_id','scored_at')},
    'DQ-C12': {'dim_employee': ('employee_id','employee_key','valid_from','valid_to')},
    'DQ-C13': {}, 'DQ-C14': {},
}
NULLABLE = {('dim_employee','exit_date'),('fact_task','started_date'),('fact_task','completed_date')}


def utc(value=None):
    value = value or datetime.now(timezone.utc)
    if isinstance(value,str):
        value = datetime.fromisoformat(value.replace('Z','+00:00'))
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('Evaluation/load timestamps must include an explicit UTC offset')
    return value.astimezone(timezone.utc)


def exists(con, table):
    schema,name = table.split('.')
    return bool(con.execute('SELECT count(*) FROM information_schema.tables WHERE table_schema=? AND table_name=?',
                            [schema,name]).fetchone()[0])


def data_fingerprint(con):
    """Hash every protected table/view, including schema and audit provenance."""
    con.execute("SET TimeZone='UTC'")
    tables = con.execute("""SELECT table_schema,table_name FROM information_schema.tables
        WHERE table_schema IN ('raw','clean','quarantine','dw','audit') ORDER BY 1,2""").fetchall()
    result = {}
    for schema,table in tables:
        name = f'{quote(schema)}.{quote(table)}'
        columns = con.execute(f'DESCRIBE {name}').fetchall()
        cursor = con.execute(f'SELECT * FROM {name} ORDER BY ALL')
        digest, count = hashlib.sha256(), 0
        while rows := cursor.fetchmany(2048):
            count += len(rows)
            digest.update(json.dumps(rows,default=str,ensure_ascii=False,separators=(',',':')).encode('utf-8'))
        result[f'{schema}.{table}'] = dict(columns=columns,rows=count,sha256=digest.hexdigest())
    return fingerprint(result)


def lineage(con):
    etl = None
    engineering = dict(status='ERROR',reason='No consistent warehouse snapshot')
    if exists(con,'audit.pipeline_runs'):
        etl = con.execute("""SELECT run_id,started_at,finished_at FROM audit.pipeline_runs
            WHERE status IN ('SUCCESS','SUCCESS_WITH_WARNINGS') ORDER BY started_at DESC LIMIT 1""").fetchone()
    source_error = None
    if etl is None:
        return None,None,'No successful ETL snapshot',engineering
    try:
        for table in SOURCE_TABLES:
            if not exists(con,f'raw.{table}') or not exists(con,f'quarantine.{table}'):
                raise ValueError('Missing source snapshot table')
            audit = con.execute('''SELECT rows_in,rows_passed,rows_quarantined,discrepancy
                FROM audit.table_counts WHERE run_id=? AND table_name=?''',[etl[0],table]).fetchone()
            if not audit or audit[3] or audit[0]!=audit[1]+audit[2]:
                raise ValueError('Missing or unreconciled source audit')
            count,mixed = con.execute(f'''SELECT count(*),count(*) FILTER(WHERE _pq_run_id IS DISTINCT FROM ?)
                FROM raw.{quote(table)}''',[etl[0]]).fetchone()
            rejected = con.execute(f'SELECT count(*) FROM quarantine.{quote(table)}').fetchone()[0]
            if count!=audit[0] or mixed or rejected!=audit[2]:
                raise ValueError('Mixed, stale or unreconciled source snapshot')
        # Reuse PQ-02's accepted-identity/raw-clean consistency checks without
        # rebuilding or publishing anything.
        read_inputs(con)
    except (ValueError,duckdb.Error) as error:
        source_error = str(error) if isinstance(error,ValueError) else 'Source lineage dependency failure'
    warehouse = None
    if exists(con,'audit.warehouse_runs'):
        warehouse = con.execute("""SELECT run_id,pq01_run_id,report_json FROM audit.warehouse_runs
            WHERE status IN ('BUILT','BUILT_WITH_SOURCE_ISSUES') ORDER BY processed_at DESC LIMIT 1""").fetchone()
    if not source_error and warehouse and warehouse[1]==etl[0]:
        try:
            saved = json.loads(warehouse[2])
            # Saved JSON contains lists where the in-process snapshot has tuples.
            if saved.get('published') and fingerprint(saved.get('snapshot'))==fingerprint(warehouse_snapshot(con)):
                payloads = check_source_payloads(None,connection=con)
                if all(r['all_eligible_identities_preserved'] and r['changed_source_rows']==0 for r in payloads):
                    engineering = dict(status='PASS',reason='Published warehouse matches its ETL parent, source fields and saved fingerprint')
        except (ValueError,duckdb.Error):
            pass
    return etl,warehouse,source_error,engineering


def audit_source_hashes(con, etl):
    if etl:
        try:
            return dict(con.execute('''SELECT table_name,source_sha256
                FROM audit.table_counts WHERE run_id=?''',[etl[0]]).fetchall())
        except duckdb.Error:
            pass  # The source dependency failure is already represented in results.
    return {}


def adapt(con, table, columns):
    if not exists(con,f'raw.{table}'):
        raise ValueError(f'Missing dependency raw.{table}')
    names = {r[0] for r in con.execute(f'DESCRIBE raw.{quote(table)}').fetchall()}
    if not set(columns)<=names:
        raise ValueError(f'Missing columns in raw.{table}')
    count = con.execute(f'SELECT count(*) FROM raw.{quote(table)}').fetchone()[0]
    projections = []
    for column in columns:
        kind = FIELDS[table][column]
        values = con.execute(f'SELECT DISTINCT {quote(column)} FROM raw.{quote(table)}').fetchall()
        parsed = []
        for (value,) in values:
            try:
                number = parse_value(None if value is None else str(value),kind)
            except (ValueError,ArithmeticError,TypeError):
                raise ValueError(f'Unparseable input raw.{table}.{column}') from None
            if number is None and (table,column) not in NULLABLE:
                raise ValueError(f'Null required input raw.{table}.{column}')
            parsed.append(number)
        if kind=='decimal':
            from .contracts import ColumnContract
            from .database import sql_type
            sql_kind = sql_type(ColumnContract(column,kind,False),parsed)
        else:
            sql_kind = {'text':'VARCHAR','integer':'BIGINT','date':'DATE','timestamp':'TIMESTAMPTZ'}[kind]
        value_sql = f'cast({quote(column)} AS VARCHAR)'
        if kind!='text':
            value_sql = f'trim({value_sql})'
        projections.append(f'CAST(NULLIF({value_sql},\'\') AS {sql_kind}) AS {quote(column)}')
    con.execute(f'CREATE OR REPLACE TEMP VIEW i_{table} AS SELECT {",".join(projections)} FROM raw.{quote(table)}')
    return count


def evaluate_check(con, check_id, *, batch_date=None, evaluation_at=None, load_at=None,
                   privacy_requests=None, sql_dir=SQL_DIR):
    """Independently testable SQL evaluation. Returns privileged violation rows."""
    evaluation_at = utc(evaluation_at)
    load_at = utc(load_at) if load_at else evaluation_at
    con.execute('CREATE OR REPLACE TEMP TABLE i_context(batch_date DATE,evaluation_at TIMESTAMPTZ,load_at TIMESTAMPTZ)')
    con.execute('INSERT INTO i_context VALUES (?,?,?)',[batch_date,evaluation_at,load_at])
    counts = {t:adapt(con,t,cols) for t,cols in DEPENDENCIES[check_id].items()}
    if counts and any(n==0 for n in counts.values()):
        raise Unavailable('Required source feed is empty; no quality certification')
    if check_id=='DQ-C04':
        parts = [f"SELECT '{t}' AS table_name,cast({quote(key)} AS VARCHAR) AS record_id,"
                 f'{quote(employee)} AS employee_id FROM i_{t}' for t,(key,employee) in EMPLOYEE_FACTS.items()]
        con.execute('CREATE OR REPLACE TEMP VIEW i_employee_facts AS '+' UNION ALL '.join(parts))
    if check_id=='DQ-C05':
        if con.execute("""SELECT count(*) FROM (SELECT employee_id FROM i_dim_employee
            GROUP BY 1 HAVING count(*) FILTER(WHERE is_current='Y')<>1)""").fetchone()[0]:
            raise ValueError('Employee latest-version selection is ambiguous')
        if con.execute('''SELECT count(*) FROM i_fact_attendance_monthly a WHERE NOT EXISTS
            (SELECT 1 FROM i_dim_employee e WHERE e.employee_id=a.employee_id)''').fetchone()[0]:
            raise ValueError('Attendance employee exit history is unavailable')
    if check_id=='DQ-C11' and batch_date is None:
        raise Unavailable('Explicit batch date is required for prediction freshness')
    if check_id=='DQ-C12' and con.execute('SELECT count(*) FROM i_dim_employee WHERE valid_from>valid_to').fetchone()[0]:
        raise ValueError('Invalid employee validity interval')
    if check_id=='DQ-C14':
        records = audit_groups(con,privacy_requests)
        if not records:
            raise Unavailable('No candidate reporting groups are available')
        con.execute('''CREATE OR REPLACE TEMP TABLE i_privacy_groups (
            metric_id VARCHAR,group_key VARCHAR,group_size BIGINT,minimum_group_size BIGINT,count_unit VARCHAR)''')
        con.executemany('INSERT INTO i_privacy_groups VALUES (?,?,?,?,?)',records)
        counts['registered_groups'] = len(records)
    sql = (Path(sql_dir)/f'{check_id}.sql').read_text(encoding='utf-8')
    statements = con.extract_statements(sql)
    if len(statements)!=1 or statements[0].type.name!='SELECT':
        raise ValueError('Quality SQL must be a single SELECT statement')
    cursor = con.execute(sql)
    columns = [r[0] for r in cursor.description]
    violations = [dict(zip(columns,row)) for row in cursor.fetchall()]
    return violations,sum(counts.values()) if counts else 1


def gate(checks, policy='critical'):
    if policy not in {'critical','all'}:
        raise ValueError('Unknown gate policy')
    return 'BLOCK' if any(r['status']!='PASS' and (policy=='all' or r['severity']=='Critical') for r in checks) else 'ALLOW'


def write_reports(report, evidence_dir):
    evidence_dir = Path(evidence_dir)
    evidence_dir.mkdir(parents=True,exist_ok=True)
    # No identifiers, values or SQL exception payloads enter these general reports.
    path = evidence_dir/f"run_{report['dq_run_id']}.json"
    path.write_text(json.dumps(report,indent=2,default=str),encoding='utf-8')
    lines = [f"# PQ-03 {report['dq_run_id']}",'',f"Gate: {report['gate_decision']}; policy: {report['policy']}",
             f"Warehouse engineering: {report['engineering']['status']}",
             f"Counts: {report['counts']}",'',
             '| Check | Description | Severity | Status | Violations | Affected records* | ms | Remediation |',
             '|---|---|---|---|---:|---:|---:|---|']
    for r in report['checks']:
        lines.append(f"| {r['check_id']} | {r['description']} | {r['severity']} | {r['status']} | {r['violation_count']} | "
                     f"{r['affected_row_count']} | {r['execution_ms']:.2f} | {r['fix_guidance']} |")
    lines += ['', '*Affected counts use source memberships, reporting cells, or the freshness singleton; interval pairs can share versions.',
              'Detailed evidence is restricted to dq.dq_violations. Privacy failures identify candidates withheld by the guard.',
              'This report certifies only its declared scopes; future dashboards and direct database access are outside the guard.']
    path.with_suffix('.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return str(path)


def run_quality(database=None, evidence_dir=None, *, batch_date=None, evaluation_at=None,
                load_at=None, mode='load', policy='critical', request_id=None,
                source_dir=None, workbook=None, privacy_requests=None, upstream_error=None,
                sql_dir=SQL_DIR):
    database = Path(database or ROOT/'data/pulseiq.duckdb')
    if not database.is_file():
        raise FileNotFoundError('PQ-01 database must exist before quality evaluation')
    if mode not in {'load','daily','hourly','query'} or policy not in {'critical','all'}:
        raise ValueError('Invalid execution mode or policy')
    if request_id and (not request_id.isascii() or not all(c.isalnum() or c in '-_' for c in request_id) or len(request_id)>100):
        raise ValueError('Request ID must be a safe filename token of at most 100 characters')
    evaluation_was_implicit = evaluation_at is None
    evaluation_at = utc(evaluation_at)
    batch_date = date.fromisoformat(batch_date) if isinstance(batch_date,str) else batch_date
    catalog = load_catalog(source_dir,workbook)
    code_hashes = {name:hashlib.sha256((ROOT/'src'/name).read_bytes()).hexdigest()
                   for name in ('dq.py','dq_catalog.py','dq_privacy.py','dq_storage.py','pipeline.py',
                                'contracts.py','validation.py','database.py','warehouse.py','verify_warehouse.py')}
    versions = []
    for metadata in catalog:
        sql_path = Path(sql_dir)/f"{metadata['check_id']}.sql"
        sql = sql_path.read_text(encoding='utf-8') if sql_path.is_file() else ''
        sql_hash = hashlib.sha256(sql.encode()).hexdigest()
        version = fingerprint([metadata,sql_hash,DECISION_VERSION,code_hashes])
        versions.append((version,metadata['check_id'],json.dumps(metadata,sort_keys=True),sql_hash,sql,DECISION_VERSION))
    selected = {'hourly':{'DQ-C13'},'query':{'DQ-C14'}}.get(mode,set(CHECK_IDS))
    run_id = request_id or uuid4().hex
    started = utc()
    with duckdb.connect(str(database)) as con:
        con.execute("SET TimeZone='UTC'")
        dq_storage.initialize(con)
        con.execute('BEGIN TRANSACTION')
        try:
            if request_id and evaluation_was_implicit:
                cached = con.execute('SELECT evaluation_at FROM dq.dq_runs WHERE dq_run_id=?',[request_id]).fetchone()
                if cached:
                    evaluation_at = cached[0]
            etl,warehouse,source_error,engineering = lineage(con)
            if upstream_error:
                engineering = dict(status='ERROR',reason='Coordinated upstream stage failed; see upstream evidence')
            load_timestamp = utc(load_at) if load_at else (etl[1] if etl else evaluation_at)
            source_token = data_fingerprint(con)
            request_hash = fingerprint([source_token,catalog,versions,batch_date,evaluation_at,load_timestamp,
                                        mode,policy,privacy_requests,upstream_error])
            old = dq_storage.previous(con,run_id,request_hash)
            if old:
                con.execute('COMMIT')
                write_reports(old,evidence_dir or database.parent/'logs/pq03')
                return old
            checks,evidence = [],{}
            for metadata,version in zip(catalog,versions):
                check_id = metadata['check_id']
                start,clock = utc(),perf_counter()
                status,error,rows,evaluated = 'NOT_EVALUATED',None,[],0
                if check_id in selected:
                    try:
                        if check_id not in {'DQ-C13','DQ-C14'} and (source_error or (upstream_error or '').startswith('ETL_')):
                            raise ValueError('Source snapshot cannot be certified')
                        if check_id=='DQ-C14' and engineering['status']!='PASS':
                            raise Unavailable('Consistent warehouse reporting surface is unavailable')
                        rows,evaluated = evaluate_check(con,check_id,batch_date=batch_date,evaluation_at=evaluation_at,
                            load_at=load_timestamp,privacy_requests=privacy_requests,sql_dir=sql_dir)
                        status = 'FAIL' if rows else 'PASS'
                    except Unavailable as exc:
                        error = str(exc)
                    except Exception as exc:
                        status = 'ERROR'
                        error = f'{type(exc).__name__}: check execution/dependency failed; inspect restricted evidence'
                        evidence[check_id] = [dict(execution_error=str(exc))]
                else:
                    error = f'Outside {mode} execution scope'
                quarantine = 0
                for table in DEPENDENCIES[check_id]:
                    if exists(con,f'quarantine.{table}'):
                        quarantine += con.execute(f'SELECT count(*) FROM quarantine.{quote(table)}').fetchone()[0]
                result = dict(metadata,check_version=version[0],evaluation_scope=(
                    'operational' if check_id=='DQ-C13' else 'registered_queries' if check_id=='DQ-C14' else 'source'),
                    status=status,violation_count=len(rows),affected_row_count=sum(r['affected_rows'] for r in rows),
                    evaluated_count=evaluated,quarantine_count=quarantine,started_at=start.isoformat(),
                    finished_at=utc().isoformat(),execution_ms=(perf_counter()-clock)*1000,error_description=error)
                checks.append(result)
                if rows:
                    evidence[check_id] = rows
            active = [r for r in checks if r['check_id'] in selected]
            decision = gate(active,policy)
            if mode in {'load','daily','query'} and engineering['status']!='PASS':
                decision = 'BLOCK'
            report = dict(dq_run_id=run_id,request_hash=request_hash,
                etl_run_id=etl[0] if etl else None,warehouse_run_id=warehouse[0] if warehouse else None,
                mode=mode,policy=policy,batch_date=str(batch_date) if batch_date else None,
                evaluation_at=evaluation_at.isoformat(),load_at=load_timestamp.isoformat(),
                clock_interpretation='explicit_replay' if load_at else 'operational_load_start',
                started_at=started.isoformat(),finished_at=utc().isoformat(),
                execution_status='COMPLETED_WITH_ERRORS' if any(r['status']=='ERROR' for r in active) else 'COMPLETED',
                quality_outcome='PASS' if all(r['status']=='PASS' for r in active) else 'FAIL',
                gate_decision=decision,engineering=engineering,source_fingerprint=source_token,
                input_source_hashes=audit_source_hashes(con,etl),
                counts={s:sum(r['status']==s for r in checks) for s in ('PASS','FAIL','ERROR','NOT_EVALUATED')},
                selected_count=len(selected),code_fingerprints=code_hashes,
                runtime=dict(duckdb=duckdb.__version__),checks=checks)
            dq_storage.persist(con,report,versions,evidence)
            con.execute('COMMIT')
        except Exception:
            con.execute('ROLLBACK')
            raise
    write_reports(report,evidence_dir or database.parent/'logs/pq03')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',type=Path,default=ROOT/'data/pulseiq.duckdb')
    parser.add_argument('--evidence-dir',type=Path)
    parser.add_argument('--batch-date',type=date.fromisoformat)
    parser.add_argument('--evaluation-at',type=utc)
    parser.add_argument('--load-at',type=utc,help='Explicit historical replay load instant; recorded in audit')
    parser.add_argument('--mode',choices=['load','daily','hourly','query'],default='load')
    parser.add_argument('--policy',choices=['critical','all'],default='critical')
    parser.add_argument('--request-id')
    args = vars(parser.parse_args())
    result = run_quality(**args)
    print(f"PQ-03 gate={result['gate_decision']} {result['counts']}; run={result['dq_run_id']}")
    return 1 if result['gate_decision']=='BLOCK' else 0


if __name__=='__main__':
    raise SystemExit(main())
