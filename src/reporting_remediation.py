"""Reproducible company remediation, without editing raw, dw or source files.

Run python -m src.reporting_remediation. New generations only. Original PQ-03
checks are executed against raw; the same SQL separately evaluates reporting.
No validation answer file is an input to any transformation.
"""

import argparse
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import secrets
import os
from uuid import uuid4

import duckdb

from .database import quote
from .dq import run_quality
from .dq_catalog import fingerprint
from .etl import ROOT, run_pipeline, source_hashes
from .metrics import deploy_metrics, SQL_DIR
from .metric_catalog import METRIC_IDS
from .warehouse import build_warehouse
from .warehouse_schema import TABLES

POLICY='company-remediation-owner-preview-v1'
DATA=ROOT/'data/remediation'


def rows(con,sql,args=()):
    cur=con.execute(sql,args)
    return [dict(zip([c[0] for c in cur.description],r)) for r in cur.fetchall()]


def record(con,table,key,field,old,new,rule,proof,action='CORRECTED'):
    con.execute('INSERT INTO remediation.events VALUES (?,?,?,?,?,?,?,?)',
                [table,str(key),field,action,json.dumps(old,default=str),
                 json.dumps(new,default=str),rule,json.dumps(proof,default=str)])


def remediate(con, *, evaluated_at):
    """All changes are in one transaction. The original warehouse is untouched."""
    con.execute("SET TimeZone='UTC'")
    con.execute('BEGIN TRANSACTION')
    try:
        con.execute('CREATE SCHEMA reporting')
        con.execute('CREATE SCHEMA remediation')
        con.execute('''CREATE TABLE remediation.events(table_name VARCHAR,record_id VARCHAR,
            field_name VARCHAR,action VARCHAR,original_json VARCHAR,transformed_json VARCHAR,
            rule VARCHAR,proof_json VARCHAR)''')
        con.execute('''CREATE TABLE remediation.excluded_records(table_name VARCHAR,record_id VARCHAR,
            source_record_number BIGINT,reason VARCHAR,original_json VARCHAR)''')
        for table,spec in TABLES.items():
            types=dict((r[0],r[1]) for r in con.execute(f'DESCRIBE dw.{quote(table)}').fetchall())
            join=' AND '.join(f'try_cast(r.{quote(k)} AS {types[k]})=d.{quote(k)}' for k in spec.primary_key)
            con.execute(f'''CREATE TABLE reporting.{quote(table)} AS SELECT d.*,
                r._pq_record_number AS _rem_source_record_number,r._pq_run_id AS _rem_source_run
                FROM dw.{quote(table)} d LEFT JOIN raw.{quote(table)} r ON {join}''')
            if con.execute(f'SELECT count(*) FROM reporting.{quote(table)}').fetchone()!=con.execute(f'SELECT count(*) FROM dw.{quote(table)}').fetchone():
                raise ValueError('Reporting lineage join multiplied rows: '+table)
        def exclude(table,key,reason):
            pk=TABLES[table].primary_key[0]
            found=rows(con,f'SELECT * FROM reporting.{quote(table)} WHERE {quote(pk)}=?',[key])
            for r in found:
                con.execute('INSERT INTO remediation.excluded_records VALUES (?,?,?,?,?)',
                    [table,str(key),r['_rem_source_record_number'],reason,json.dumps(r,default=str)])
                record(con,table,key,'*',r,None,reason,{'source_record_number':r['_rem_source_record_number']},'EXCLUDED')
            con.execute(f'DELETE FROM reporting.{quote(table)} WHERE {quote(pk)}=?',[key])

        # Official C12 guidance supplies precedence: close the earlier version
        # immediately before the next source valid_from. Reject nested histories.
        for r in rows(con,'''WITH h AS (SELECT *,lead(valid_from) OVER(PARTITION BY employee_id ORDER BY valid_from,employee_key) next_start,
            lead(valid_to) OVER(PARTITION BY employee_id ORDER BY valid_from,employee_key) next_end
            FROM reporting.dim_employee) SELECT * FROM h WHERE next_start<=valid_to'''):
            if not r['valid_from']<r['next_start']<=r['valid_to']<r['next_end'] or r['is_current']=='Y':
                raise ValueError('Ambiguous employee history requires owner evidence')
            end=r['next_start']-timedelta(days=1)
            record(con,'dim_employee',r['employee_key'],'valid_to',r['valid_to'],end,
                   'DQ-C12_NEXT_SOURCE_VERSION',{'next_valid_from':r['next_start'],'guidance':'Close earlier version the day before next starts'})
            con.execute('UPDATE reporting.dim_employee SET valid_to=? WHERE employee_key=?',[end,r['employee_key']])

        # Remove only exact business-payload copies, not arbitrary largest IDs.
        cols=[r[0] for r in con.execute('DESCRIBE raw.fact_payroll').fetchall() if not r[0].startswith('_pq_') and r[0]!='payroll_item_id']
        duplicates=rows(con,'''SELECT employee_id,run_id FROM reporting.fact_payroll
            GROUP BY ALL HAVING count(*)>1''')
        for group in duplicates:
            members=rows(con,'''SELECT * FROM raw.fact_payroll WHERE employee_id=? AND run_id=? ORDER BY _pq_record_number''',list(group.values()))
            exact=len({fingerprint([r[c] for c in cols]) for r in members})==1
            for r in (members[1:] if exact else members):
                exclude('fact_payroll',r['payroll_item_id'],'EXACT_BUSINESS_DUPLICATE' if exact else 'CONFLICTING_PAYROLL_BUSINESS_KEY')
        for r in rows(con,'''SELECT p.payroll_item_id FROM reporting.fact_payroll p
                WHERE NOT EXISTS(SELECT 1 FROM reporting.dim_employee e WHERE e.employee_id=p.employee_id)'''):
            exclude('fact_payroll',r['payroll_item_id'],'MISSING_EMPLOYEE_RETAINED_AS_UNATTRIBUTED_FINANCIAL_EXCEPTION')

        for r in rows(con,'''SELECT a.attendance_fact_id FROM reporting.fact_attendance_monthly a
            JOIN reporting.dim_employee e USING(employee_id) WHERE e.is_current='Y'
            AND e.exit_date IS NOT NULL AND a.period_end_date>last_day(e.exit_date)'''):
            exclude('fact_attendance_monthly',r['attendance_fact_id'],'ATTENDANCE_AFTER_EXIT_MONTH')

        # Payment transactions are independent evidence. A full, positive, settled
        # payment set matching total and last-payment date proves the corrected
        # paid/balance fields. Otherwise retain an unresolved exception.
        for r in rows(con,'''SELECT i.*,p.paid,p.last_payment,p.smallest FROM reporting.fact_invoice i
            LEFT JOIN (SELECT invoice_id,sum(amount) paid,max(payment_date) last_payment,
              min(amount) smallest FROM reporting.fact_invoice_payment GROUP BY invoice_id) p USING(invoice_id)
            WHERE i.amount_paid>i.total_amount+.01 OR i.balance_due<-.01'''):
            proof=(r['carried_in_from_prior_period']=='N' and r['paid']==r['total_amount'] and r['smallest']>0
                   and r['last_payment']==r['last_payment_date'] and r['status']=='PAID')
            if proof:
                for field,new in [('amount_paid',r['paid']),('balance_due',Decimal(0))]:
                    record(con,'fact_invoice',r['invoice_id'],field,r[field],new,'PAYMENT_TRANSACTION_RECONCILIATION',
                           {'payment_sum':r['paid'],'last_payment':r['last_payment'],'invoice_total':r['total_amount']})
                con.execute('UPDATE reporting.fact_invoice SET amount_paid=?,balance_due=0 WHERE invoice_id=?',[r['paid'],r['invoice_id']])
            else:
                exclude('fact_invoice',r['invoice_id'],'UNPROVEN_INVOICE_ARITHMETIC')
        for r in rows(con,'''SELECT * FROM reporting.fact_expense
            WHERE abs(total_amount-amount_excl_gst-gst_amount)>.01'''):
            total=r['amount_excl_gst']+r['gst_amount']
            record(con,'fact_expense',r['expense_id'],'total_amount',r['total_amount'],total,
                   'DEFINED_TOTAL_FROM_SOURCE_COMPONENTS',{'amount_excl_gst':r['amount_excl_gst'],'gst_amount':r['gst_amount']})
            con.execute('UPDATE reporting.fact_expense SET total_amount=? WHERE expense_id=?',[total,r['expense_id']])

        # Both source endpoint pairs agree; only their ordering is inconsistent.
        for r in rows(con,'''SELECT f.*,s.date key_start,t.date key_end FROM reporting.fact_leave f
            LEFT JOIN reporting.dim_date s ON s.date_key=f.start_date_key
            LEFT JOIN reporting.dim_date t ON t.date_key=f.end_date_key
            WHERE s.date IS DISTINCT FROM f.start_date OR t.date IS DISTINCT FROM f.end_date'''):
            dates=(r['start_date'],r['end_date'])
            keys=(r['key_start'],r['key_end'])
            if None in dates+keys or set(dates)!=set(keys):
                exclude('fact_leave',r['leave_request_id'],'UNRESOLVED_LEAVE_DATE_KEY_CONFLICT')
                continue
            start,end=sorted(dates)
            if r['start_date']>r['end_date'] and r['days']!=Decimal((end-start).days+1):
                exclude('fact_leave',r['leave_request_id'],'UNPROVEN_REVERSED_LEAVE_DATES')
                continue
            for field,new in [('start_date',start),('end_date',end),('start_date_key',int(start.strftime('%Y%m%d'))),('end_date_key',int(end.strftime('%Y%m%d')))]:
                if r[field]!=new:
                    record(con,'fact_leave',r['leave_request_id'],field,r[field],new,'CORROBORATED_ENDPOINT_PAIR_ORDER',
                           {'date_pair':dates,'calendar_key_pair':keys,'source_days':r['days']})
                    con.execute(f'UPDATE reporting.fact_leave SET {field}=? WHERE leave_request_id=?',[new,r['leave_request_id']])

        # A historical scored-result rate is independent of today's freshness
        # requirement. Retain accepted, already-scored events for M26 while the
        # current feed still excludes expired/future records and cannot pass C11.
        con.execute('CREATE SCHEMA reporting_history')
        con.execute('''CREATE TABLE reporting_history.fact_anomaly AS
            SELECT * FROM reporting.fact_anomaly WHERE scored_at<=?''',[evaluated_at])
        for table,key,field,minimum,maximum in [
            ('fact_attrition_risk','prediction_id','as_of_date',evaluated_at.date()-timedelta(days=7),evaluated_at.date()),
            ('fact_anomaly','result_id','scored_at',evaluated_at-timedelta(hours=24),evaluated_at)]:
            for r in rows(con,f'SELECT {key} FROM reporting.{table} WHERE {field}<? OR {field}>?',[minimum,maximum]):
                exclude(table,r[key],'EXPIRED_OR_FUTURE_PREDICTION_NOT_REFRESHED')
        for table in TABLES:
            key=TABLES[table].primary_key[0]
            for r in rows(con,f'SELECT * FROM quarantine.{quote(table)}'):
                record(con,table,r[key],'*',json.loads(r['_pq_original_json']),None,
                       'ORIGINAL_PQ01_QUARANTINE',{'errors':json.loads(r['_pq_errors_json'])},'UPSTREAM_QUARANTINED')

        # Warehouse reporting projections keep their original semantics.
        for r in rows(con,"SELECT view_name,sql FROM duckdb_views() WHERE schema_name='dw' ORDER BY view_name"):
            body=r['sql'].split(' AS ',1)[1].rstrip(';').replace('dw.','reporting.')
            con.execute(f'CREATE VIEW reporting.{quote(r["view_name"])} AS '+body)
        con.execute('''CREATE TABLE remediation.unattributed_payroll AS SELECT p.* FROM dw.payroll_unattributed p''')
        con.execute('COMMIT')
    except Exception:
        con.execute('ROLLBACK')
        raise


def deploy_reporting_metrics(con):
    """Exact official SQL formulas, with explicit remediated namespace binding."""
    con.execute('CREATE SCHEMA reporting_metrics')
    con.execute('CREATE TABLE reporting_metrics.receivables_context AS SELECT * FROM metrics.receivables_context')
    for mid in METRIC_IDS:
        sql=(SQL_DIR/f'{mid}.sql').read_text(encoding='utf-8')
        if mid=='M26':
            sql=sql.replace('dw.fact_anomaly','reporting_history.fact_anomaly')
        sql=sql.replace('dw.','reporting.').replace('metrics.','reporting_metrics.')
        con.execute(f'CREATE VIEW reporting_metrics.{mid.lower()} AS '+sql)
    con.execute('''CREATE TABLE reporting_metrics.metric_metadata AS SELECT * REPLACE(
        replace(view_name,'metrics.','reporting_metrics.') AS view_name,
        'REMEDIATED_NOT_CERTIFIED' AS release_status) FROM metrics.metric_metadata''')
    con.execute('CREATE VIEW reporting_metrics.metric_catalog AS SELECT * FROM reporting_metrics.metric_metadata')
    # Same official predicates; only the approved source namespace changes.
    sql=(ROOT/'sql/dashboard/workforce.sql').read_text().replace('dw.','reporting.').replace('metrics.','reporting_metrics.')
    con.execute(sql)
    from .custom_metrics import deploy as deploy_custom_metrics
    deploy_custom_metrics(con)
    con.execute('''CREATE TABLE remediation.metric_limitations AS
        SELECT 'PAYROLL_LEDGER_RECONCILIATION' reason, coalesce(p.month,l.month) month_start_date,
          p.cost,l.expense,p.cost-l.expense difference FROM
          (SELECT date_trunc('month',period_end_date)::DATE AS month,sum(employer_cost) AS cost FROM reporting.fact_payroll GROUP BY 1) p
          FULL JOIN (SELECT strptime(posting_period,'%Y-%m')::DATE AS month,sum(debit-credit) AS expense FROM reporting.fact_ledger
            WHERE account_code IN ('5001','5002','5003','5004','5005') GROUP BY 1) l USING(month)
        WHERE p.month IS NULL OR l.month IS NULL OR abs(p.cost-l.expense)>.01''')
    # No certified total may silently hide a missing payroll/ledger dependency.
    for mid in ('m17','m18','m19'):
        original=(SQL_DIR/f'{mid.upper()}.sql').read_text().replace('dw.','reporting.').replace('metrics.','reporting_metrics.')
        con.execute(f'''CREATE OR REPLACE VIEW reporting_metrics.{mid} AS WITH calculated AS ({original.rstrip().rstrip(';')})
          SELECT * REPLACE(CASE WHEN month_start_date IN(SELECT month_start_date FROM remediation.metric_limitations)
             THEN NULL ELSE value END AS value,
             CASE WHEN month_start_date IN(SELECT month_start_date FROM remediation.metric_limitations)
             THEN 'UNRESOLVED_PAYROLL_LEDGER' ELSE calculation_status END AS calculation_status) FROM calculated''')


def apply_metric_limitations(con,quality):
    for r in rows(con,'SELECT * FROM remediation.metric_limitations'):
        record(con,'fact_ledger',r['month_start_date'],'monthly_salary_reconciliation',r,None,
               'FINANCE_OWNER_POSTING_EVIDENCE_REQUIRED',{'no_balancing_entry_created':True},'UNRESOLVED')
    unpaid=next(r for r in quality['checks'] if r['check_id']=='DQ-C06')
    con.execute('CREATE TABLE remediation.unpaid_leave_exceptions(employee_id VARCHAR,month_start_date DATE)')
    for r in unpaid['evidence']:
        employee,month=json.loads(r['record_id'])
        con.execute('INSERT INTO remediation.unpaid_leave_exceptions VALUES (?,?::TIMESTAMP::DATE)',[employee,month])
        record(con,'fact_payroll',r['record_id'],'lop_days',r,None,'UNPROVEN_UNPAID_LEAVE_INPUT',{},'UNRESOLVED')
    sql=(SQL_DIR/'M15.sql').read_text().replace('dw.','reporting.').replace('metrics.','reporting_metrics.')
    con.execute(f'''CREATE OR REPLACE VIEW reporting_metrics.m15 AS WITH calculated AS ({sql.rstrip().rstrip(';')})
        SELECT c.* REPLACE(CASE WHEN e.employee_id IS NOT NULL THEN NULL ELSE value END AS value,
           CASE WHEN e.employee_id IS NOT NULL THEN 'UNRESOLVED_UNPAID_LEAVE' ELSE calculation_status END AS calculation_status)
        FROM calculated c LEFT JOIN remediation.unpaid_leave_exceptions e USING(employee_id,month_start_date)''')
    for mid in METRIC_IDS:
        total,available=con.execute(f'''SELECT count(*),count(*) FILTER(WHERE calculation_status IN('AVAILABLE','AVAILABLE_PROVISIONAL'))
            FROM reporting_metrics.{mid.lower()}''').fetchone()
        status='NO_DATA' if not total else 'UNAVAILABLE' if not available else 'PARTIAL_REMEDIATED' if available<total else 'AVAILABLE_REMEDIATED'
        con.execute('UPDATE reporting_metrics.metric_metadata SET availability_status=? WHERE metric_id=?',[status,mid])


def build(parent=DATA, *, source_dir=None, workbook=None, corrections=False, activate=True):
    from .reporting_quality import evaluate_reporting
    parent=Path(parent)
    pointer=parent/'latest.json'
    previous_pointer=pointer.read_bytes() if pointer.exists() else None
    generation=parent/uuid4().hex
    generation.mkdir(parents=True)
    source=Path(source_dir or ROOT/'03_Data/csv')
    db=generation/'company.duckdb'
    before=source_hashes(source)
    etl=run_pipeline(source,workbook,db,generation/'etl',dictionary_types=True)
    if etl['status']=='FAILED':
        raise RuntimeError('ETL validation failed; see generation evidence')
    warehouse=build_warehouse(db,generation/'warehouse')
    if not warehouse['published']:
        raise RuntimeError('Warehouse validation failed; see generation evidence')
    original=run_quality(db,generation/'original_quality',batch_date=date(2026,9,30),policy='all')
    deploy_metrics(db,stage='B4')
    now=datetime.now(timezone.utc)
    with duckdb.connect(str(db)) as con:
        remediate(con,evaluated_at=now)
        correction_report=None
        if corrections:
            from .reporting_corrections import apply
            correction_report=apply(con,source,Path(workbook or source.parent/'PulseIQ_Dataset.xlsx'),now)
        deploy_reporting_metrics(con)
        quality=evaluate_reporting(con,now)
        if corrections:
            required=('DQ-C04','DQ-C05','DQ-C06','DQ-C10','DQ-C12','DQ-C13')
            selected={r['check_id']:r['status'] for r in quality['checks'] if r['check_id'] in required}
            quality['attendance_scope']=dict(status='SOURCE_CHECKS_PASS_PRIVACY_REQUIRED' if
                set(selected)==set(required) and all(v=='PASS' for v in selected.values()) else 'BLOCK',
                checks=selected,privacy_boundary='PQ06_QUANTITATIVE_V2',global_gate=quality['gate'],
                basis='Dependency-scoped authenticated internal review; not a full-company approval')
        apply_metric_limitations(con,quality)
        from .verify_reporting import verify
        verification=verify(con)
        if not verification['passed']:
            (generation/'metric_verification_failure.json').write_text(json.dumps(verification,indent=2),encoding='utf-8')
            raise ValueError('Independent reporting metric verification failed')
        reconciliation=[]
        for table in TABLES:
            a=con.execute(f'SELECT count(*) FROM reporting.{quote(table)}').fetchone()[0]
            e=con.execute('SELECT count(*) FROM remediation.excluded_records WHERE table_name=?',[table]).fetchone()[0]
            d=con.execute(f'SELECT count(*) FROM dw.{quote(table)}').fetchone()[0]
            if a+e!=d:
                raise ValueError('Unreconciled reporting table: '+table)
            reconciliation.append(dict(table=table,warehouse_rows=d,reporting_rows=a,excluded=e))
        summary=rows(con,'''SELECT table_name,action,rule,count(DISTINCT record_id) records,count(*) fields
            FROM remediation.events GROUP BY ALL ORDER BY ALL''')
        metric_results=[dict(metric=mid,rows=con.execute(f'SELECT count(*) FROM reporting_metrics.{mid.lower()}').fetchone()[0],
            statuses=rows(con,f'SELECT calculation_status,count(*) AS rows FROM reporting_metrics.{mid.lower()} GROUP BY 1')) for mid in METRIC_IDS]
    if source_hashes(source)!=before:
        raise ValueError('Source changed during remediation')
    report=dict(policy=POLICY,generation=generation.name,database=str(db),source_hashes=before,
                etl=etl,warehouse=warehouse,original_quality=original,reporting_quality=quality,
                remediation=summary,reconciliation=reconciliation,metric_results=metric_results,
                independent_verification=verification,evaluated_at=now.isoformat())
    if corrections:
        report['corrections']=correction_report
    (generation/'report.json').write_text(json.dumps(report,indent=2,default=str),encoding='utf-8')
    from .reporting_integrity import seal
    seal(parent,generation)
    token_path=parent/'owner_token.txt'
    if not token_path.exists():
        token_path.write_text(secrets.token_urlsafe(32),encoding='utf-8')
    # Publish only after every verification, receipt and credential is ready.
    # Compare-and-switch prevents an older concurrent build replacing a newer
    # pointer. Failed candidates and old generations remain available for audit.
    if activate:
        lock=parent/'publication.lock'
        try:
            descriptor=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
        except FileExistsError:
            raise RuntimeError('Another reporting publication is in progress; candidate retained') from None
        try:
            os.close(descriptor)
            if (pointer.read_bytes() if pointer.exists() else None)!=previous_pointer:
                raise RuntimeError('Reporting pointer changed during build; candidate retained, not activated')
            pending=parent/f'latest.{generation.name}.pending'
            with pending.open('w',encoding='utf-8') as handle:
                json.dump({'generation':generation.name},handle)
                handle.flush();os.fsync(handle.fileno())
            os.replace(pending,pointer)
        finally:
            lock.unlink()
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=DATA)
    parser.add_argument('--pq06-corrections',action='store_true')
    parser.add_argument('--no-activate',action='store_true')
    args=parser.parse_args()
    result=build(args.output,corrections=args.pq06_corrections,activate=not args.no_activate)
    print(json.dumps({'generation':result['generation'],'original_quality':result['original_quality']['counts'],
        'reporting_quality':result['reporting_quality']['counts'],'owner_token_file':str(args.output/'owner_token.txt')},indent=2))
