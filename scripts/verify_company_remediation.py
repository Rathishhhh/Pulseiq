"""Post-hoc planted-issue comparison and five worked company calculations.

Validation CSV is an explicit verification-only argument. It is never used by
ETL, remediation, metric deployment, authorization or the dashboard.
"""

import argparse
import csv
from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import duckdb

from src.reporting_remediation import DATA, rows
from src.verify_reporting import ReportingInputs
from src.verify_metrics import _independent_answers, _independent_b3_answers


def verify_issues(con,path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        known=list(csv.DictReader(f))
    observed={
        'ATTENDANCE_AFTER_EXIT':{r[0] for r in con.execute("SELECT record_id FROM remediation.excluded_records WHERE reason='ATTENDANCE_AFTER_EXIT_MONTH'").fetchall()},
        'DUPLICATE_PAYROLL_ROW':{r[0] for r in con.execute("SELECT record_id FROM remediation.excluded_records WHERE reason='EXACT_BUSINESS_DUPLICATE'").fetchall()},
        'ORPHAN_FOREIGN_KEY':{r[0] for r in con.execute("SELECT record_id FROM remediation.excluded_records WHERE reason='MISSING_EMPLOYEE_RETAINED_AS_UNATTRIBUTED_FINANCIAL_EXCEPTION'").fetchall()},
        'OVERPAID_INVOICE':{r[0] for r in con.execute('SELECT invoice_id FROM raw.fact_invoice WHERE try_cast(amount_paid AS DECIMAL(20,2))>try_cast(total_amount AS DECIMAL(20,2))+.01 OR try_cast(balance_due AS DECIMAL(20,2))<-.01').fetchall()},
        'COMPLETED_BEFORE_STARTED':{r[0] for r in con.execute("SELECT task_id FROM raw.fact_task WHERE completed_date<>'' AND completed_date<started_date").fetchall()},
        'DONE_WITHOUT_DATE':{r[0] for r in con.execute("SELECT task_id FROM raw.fact_task WHERE status='Done' AND completed_date=''").fetchall()},
        'END_BEFORE_START':{r[0] for r in con.execute('SELECT leave_request_id FROM raw.fact_leave WHERE end_date<start_date').fetchall()},
        'STALE_PREDICTION':{r[0] for r in con.execute("SELECT prediction_id FROM raw.fact_attrition_risk WHERE cast(as_of_date AS DATE)<(SELECT max(cast(as_of_date AS DATE))-7 FROM raw.fact_attrition_risk)").fetchall()},
        'TOTAL_MISMATCH':{r[0] for r in con.execute('SELECT expense_id FROM raw.fact_expense WHERE abs(cast(total_amount AS DECIMAL(20,2))-cast(amount_excl_gst AS DECIMAL(20,2))-cast(gst_amount AS DECIMAL(20,2)))>.01').fetchall()},
        'SCD_INTERVAL_OVERLAP':{r[0] for r in con.execute("SELECT DISTINCT record_id FROM remediation.events WHERE rule='DQ-C12_NEXT_SOURCE_VERSION'").fetchall()},
    }
    results=[]
    for issue in known:
        kind=issue['issue_type']
        if kind=='PAYROLL_LEDGER_MISMATCH':
            entry,lines=issue['affected_record_ids'].split(':')
            expected={x.strip() for x in lines.split(',')}
            actual=rows(con,'''SELECT line_id,posting_period FROM raw.fact_ledger WHERE entry_id=?
                AND CAST(posting_period||'-01' AS DATE) IN(SELECT month_start_date FROM remediation.metric_limitations)''',[entry])
            matching={r['line_id'] for r in actual}&expected
            detected=matching==expected
            status='DETECTED_AT_MONTH_AND_POSTING_GRAIN' if detected else 'MISMATCH'
            detail='C01 localizes the unreconciled month/posting; reference line IDs are contextual, not proof of corrected line amounts.'
        else:
            expected={x.strip() for x in issue['affected_record_ids'].split(',')}
            matching=observed[kind]
            detected=matching==expected
            status='EXACT_IDENTITY_MATCH' if detected else 'MISMATCH'
            detail='Exact identities; context rows are distinguished from inserted/affected records.'
        results.append(dict(issue_id=issue['issue_id'],issue_type=kind,detected=detected,status=status,
                            expected_count=len(expected),observed_count=len(matching),detail=detail))
    return dict(reference_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                detected=sum(r['detected'] for r in results),total=len(results),issues=results)


def manual_checks(con):
    source=ReportingInputs(con)
    expected=_independent_answers(source)
    checks=[]
    for mid in ('M01','M02','M03'):
        period=date(2026,9,1) if mid=='M01' else None
        values=[value for (dept,month),(value,status) in expected[mid].items()
                if status=='AVAILABLE' and (month==period if period else date(2026,1,1)<=month<=date(2026,9,1))]
        sql='SELECT sum(value) FROM reporting_metrics.'+mid.lower()+(' WHERE month_start_date=?' if period else " WHERE month_start_date BETWEEN DATE '2026-01-01' AND DATE '2026-09-01'")
        observed=con.execute(sql,[period] if period else []).fetchone()[0]
        answer=sum(values)
        checks.append(dict(metric=mid,scope='Company; Sep 2026' if period else 'Company; Jan-Sep 2026',
                           numerator=answer,denominator=None,independent_value=answer,sql_value=observed,match=answer==observed))
    opening={(r[0],r[1]):r[2] for r in con.execute('SELECT department_id,month_start_date,headcount_start FROM reporting.fact_headcount_monthly').fetchall()}
    candidates=[(key,value,status) for key,(value,status) in expected['M04'].items()
                if key[1].year==2026 and status=='AVAILABLE' and opening[key]>=10]
    key,answer,_=max(candidates,key=lambda x:x[1])
    row=rows(con,'SELECT * FROM reporting_metrics.m04 WHERE department_id=? AND month_start_date=?',key)[0]
    checks.append(dict(metric='M04',scope=str(key),numerator=row['numerator'],denominator=row['denominator'],
                       independent_value=answer,sql_value=row['value'],match=abs(float(answer)-row['value'])<1e-12,
                       formula='exits / opening headcount * 100; private engineering check, not a released manager slice'))
    finance=_independent_b3_answers(source,date(2026,9,30))['M20']
    answer=next(iter(finance.values()))['value']
    row=rows(con,'SELECT * FROM reporting_metrics.m20')[0]
    checks.append(dict(metric='M20',scope='Company; 2026-09-30 snapshot',numerator=row['recorded_balance_sum'],
                       denominator=row['candidate_credit_sales_including_gst'],independent_value=answer,sql_value=row['value'],
                       match=answer is not None and abs(float(answer)-row['value'])<1e-12,
                       formula='closing AR / evidenced 90-day credit sales including GST * 90; not production certification'))
    return checks


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--known-issues',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    generation=json.loads((DATA/'latest.json').read_text())['generation']
    with duckdb.connect(str(DATA/generation/'company.duckdb'),read_only=True) as con:
        result=verify_issues(con,args.known_issues)
        manual=manual_checks(con)
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'planted_verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    (args.output/'manual_company_checks.json').write_text(json.dumps(dict(
        checks=manual,review='Independent calculation by Codex; no human approval asserted; prior synthetic workbook unchanged'),indent=2,default=str),encoding='utf-8')
    assert result['total']==result['detected']==11
    assert len(manual)==5 and all(r['match'] for r in manual)
    print(json.dumps({'planted_issues_detected':result['detected'],'manual_calculations_matched':len(manual)},indent=2))


if __name__=='__main__':
    main()
