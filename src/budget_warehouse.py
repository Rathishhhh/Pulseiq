"""PQ-10 additive, signed warehouse extension; preserves sealed PQ-01..09 artifacts.

Run: python -m src.budget_warehouse. No historical generation is rewritten.
"""
import argparse
from datetime import date,datetime,timezone
from decimal import Decimal
import json
from pathlib import Path
import duckdb
from openpyxl import load_workbook
from .etl import ROOT
from .validation import read_csv, parse_value
from .database import reconcile
from .reporting_integrity import sha, signature, verify
from . import dq_storage

TABLES = {
    'budget_payroll_dept_month': {'department_id':'string','month':'date','budget_payroll_cost':'decimal(18,2)'},
    'kpi_targets': {'month':'date','department_id':'string','attendance_rate_target':'decimal(8,4)',
        'overtime_share_target_pct':'decimal(8,4)','attrition_monthly_target_pct':'decimal(8,4)',
        'task_completion_target_pct':'decimal(8,4)'},
}


def validated_rows(source, table, departments, dates):
    spec=TABLES[table]; data=read_csv(source)
    if list(data.frame.columns)!=list(spec) or data.row_errors:
        raise ValueError(f'{table}: invalid source schema or row width')
    result=[];seen=set()
    for number, row in enumerate(data.values,2):
        try:
            item={k:parse_value(v,spec[k]) for k,v in zip(spec,row)}
            key=item['department_id'],item['month']
            if key in seen:raise ValueError('duplicate department-month')
            seen.add(key)
            if item['department_id'] not in departments:raise ValueError('orphan department')
            month=item['month']
            if not isinstance(month,date) or month.day!=1 or month not in dates:raise ValueError('invalid month/date reference')
            for field, value in item.items():
                if field in ('month','department_id'):continue
                if value is None:
                    if field!='task_completion_target_pct':raise ValueError(f'missing {field}')
                elif not value.is_finite() or value<0 or (field.endswith('target') and value>1) or (field.endswith('_pct') and value>100):
                    raise ValueError(f'invalid {field}')
            result.append(item)
        except ValueError as exc:raise ValueError(f'{table} CSV row {number}: {exc}') from exc
    reconcile(len(data.values),len(result),0)
    return result


def build(parent=ROOT/'data/remediation', output=ROOT/'data/pq10.duckdb'):
    parent=Path(parent);output=Path(output)
    generation=parent/json.loads((parent/'latest.json').read_text())['generation']
    receipt=verify(parent,generation)
    sources={t:ROOT/'03_Data/csv'/f'{t}.csv' for t in TABLES}
    book=load_workbook(ROOT/'03_Data/PulseIQ_Dataset.xlsx',read_only=True,data_only=True)
    audit={}
    try:
        with duckdb.connect(str(generation/'company.duckdb'),read_only=True) as source:
            deps={x[0] for x in source.execute('select department_id from reporting.dim_department').fetchall()}
            dates={x[0] for x in source.execute('select date from reporting.dim_date').fetchall()}
            inputs={t:validated_rows(path,t,deps,dates) for t,path in sources.items()}
            for t,items in inputs.items():
                sheet=list(book[t].values);headers=list(sheet[0])
                expected=[{k:parse_value('' if v is None else (v.date().isoformat() if hasattr(v,'hour') else str(v)),TABLES[t][k]) for k,v in zip(headers,row)} for row in sheet[1:]]
                if expected!=items:raise ValueError(f'{t}: workbook/CSV disagreement')
                raw=source.execute('select '+','.join('"'+k+'"' for k in TABLES[t])+' from raw.'+t).fetchall()
                canonical=lambda r:tuple('' if v is None else str(v) for v in r)
                csv_rows=read_csv(sources[t]).values
                if sorted(map(canonical,raw))!=sorted(map(canonical,csv_rows)):raise ValueError(f'{t}: raw ingestion differs from source')
                audit[t]=dict(rows=len(items),departments=sorted({r['department_id'] for r in items}),
                    first_month=str(min(r['month'] for r in items)),last_month=str(max(r['month'] for r in items)),
                    nulls={k:sum(r[k] is None for r in items) for k in TABLES[t]},duplicates=0,orphans=0)
            with duckdb.connect(str(output)) as con:
                con.execute('BEGIN');con.execute('CREATE SCHEMA IF NOT EXISTS dw');con.execute('CREATE SCHEMA IF NOT EXISTS metrics');con.execute('CREATE SCHEMA IF NOT EXISTS audit')
                for t,items in inputs.items():
                    fields=','.join(f'{k} '+('VARCHAR' if typ=='string' else 'DATE' if typ=='date' else typ.upper()) for k,typ in TABLES[t].items())
                    con.execute(f'CREATE OR REPLACE TABLE dw.{t} ({fields}, PRIMARY KEY(department_id,month))')
                    con.executemany(f'INSERT INTO dw.{t} VALUES ('+','.join('?' for _ in TABLES[t])+')',[list(r.values()) for r in items])
                    con.execute(f'CREATE OR REPLACE VIEW metrics.{t} AS SELECT * FROM dw.{t}')
                con.execute('CREATE OR REPLACE TABLE audit.pq10_load AS SELECT ?::VARCHAR source_generation, ?::VARCHAR source_database_sha256, ?::JSON checks', [generation.name,receipt['database'],json.dumps(audit)])
                # Use the established append-only DQ store. These checks extend
                # source validation; they do not impersonate the official C01-C14
                # gate or turn the unrelated current AI BLOCK into an ALLOW.
                dq_storage.initialize(con)
                fingerprint=sha(Path(__file__))+receipt['database']+''.join(sha(p) for p in sources.values())
                import hashlib
                request=hashlib.sha256(fingerprint.encode()).hexdigest();run='pq10-'+request[:24]
                if dq_storage.previous(con,run,request) is None:
                    stamp=datetime.now(timezone.utc);checks=[];versions=[]
                    for t,detail in audit.items():
                        cid='PQ10-SOURCE-'+t;version=request+':'+t
                        checks.append(dict(check_id=cid,evaluation_scope='source',check_version=version,severity='CRITICAL',
                            status='PASS',violation_count=0,affected_row_count=0,evaluated_count=detail['rows'],quarantine_count=0,
                            tolerance='0',tolerance_unit='rows',started_at=stamp,finished_at=stamp,execution_ms=0))
                        versions.append((version,cid,json.dumps(detail),sha(Path(__file__)),
                            'Validated CSV/workbook/raw agreement, schema, exact decimals, unique department-month, dimension/date references and ranges','PQ10_SOURCE_V1'))
                    report=dict(dq_run_id=run,request_hash=request,etl_run_id=generation.name,warehouse_run_id=run,
                        mode='pq10_extension',batch_date=stamp.date(),evaluation_at=stamp,started_at=stamp,finished_at=stamp,
                        execution_status='COMPLETED',quality_outcome='PASS',gate_decision='SCOPED_SOURCE_PASS',
                        policy='PQ10_SOURCE_V1',source_fingerprint=request,checks=checks)
                    dq_storage.persist(con,report,versions,{})
                con.execute('COMMIT')
    finally:book.close()
    payload=dict(database=sha(output),source_generation=generation.name,source_database=receipt['database'],
        sources={t:sha(path) for t,path in sources.items()},loader=sha(Path(__file__)),audit=audit)
    record=dict(payload=payload,signature=signature((parent/'host_key.bin').read_bytes(),payload))
    output.with_suffix('.json').write_text(json.dumps(record,indent=2))
    return payload


def check(authority, path=ROOT/'data/pq10.duckdb'):
    import hmac
    from .metric_governance import deny
    try:
        record=path.with_suffix('.json');r=json.loads(record.read_text());p=r['payload']
        if (not hmac.compare_digest(r['signature'],signature((authority.parent/'host_key.bin').read_bytes(),p))
            or p['database']!=sha(path) or p['source_generation']!=authority.generation.name
            or p['source_database']!=authority.receipt['database'] or p['loader']!=sha(Path(__file__))
            or any(sha(ROOT/'03_Data/csv'/f'{t}.csv')!=h for t,h in p['sources'].items())):
            deny('PQ10_WAREHOUSE_CHANGED')
        return p
    except (OSError,ValueError,KeyError):deny('PQ10_WAREHOUSE_NOT_VALIDATED')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.parse_args()
    print(json.dumps(build(),indent=2))
