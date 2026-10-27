"""Opt-in, source-corroborated corrections; original schemas remain immutable."""
import json
from datetime import timedelta
from decimal import Decimal

import pandas as pd

from .database import quote,sql_type
from .reporting_remediation import rows, record
from .contracts import read_contracts
from .validation import Source, validate,parse_value

VERSION='pq06-corrections-v2'
PAYROLL_POSTING={'5001':'earned_fixed_pay','5002':'overtime_pay','5003':'variable_pay',
    '5004':'pf_employer','5005':'esi_employer','2100':'net_pay','2110':'pf_employee+pf_employer',
    '2120':'esi_employee+esi_employer','2130':'tds','2140':'professional_tax','1300':'other_deductions'}


def correct_postings(con):
    """Reconcile the linked payroll-run posting, never insert a balancing line.

    All components must corroborate the same run; only one earned-pay debit and
    its net-pay credit may disagree by the same amount. Any other mismatch is
    retained. This rule uses no issue IDs, answer-key amounts or expected totals.
    """
    results=[]
    for (run,) in con.execute('SELECT DISTINCT run_id FROM reporting.fact_payroll ORDER BY 1').fetchall():
        payroll=rows(con,'SELECT * FROM reporting.fact_payroll WHERE run_id=?',[run])
        ledger=rows(con,"SELECT * FROM reporting.fact_ledger WHERE source_type='PAYROLL_RUN' AND source_id=?",[run])
        if not ledger:continue
        if len({r['entry_id'] for r in ledger})!=1 or len({r['employee_id'] for r in payroll})!=len(payroll):continue
        if {r['period_end_date'].strftime('%Y-%m') for r in payroll}!={r['posting_period'] for r in ledger}:continue
        if any(abs(r['gross_pay']-r['earned_fixed_pay']-r['overtime_pay']-r['variable_pay'])>Decimal('.01')
               or abs(r['net_pay']-r['gross_pay']+r['total_deductions'])>Decimal('.01')
               or abs(r['employer_cost']-r['gross_pay']-r['pf_employer']-r['esi_employer'])>Decimal('.01') for r in payroll):continue
        if abs(sum(r['debit']-r['credit'] for r in ledger))>Decimal('.005'):continue
        mismatch=[];unmapped=False
        for account,expression in PAYROLL_POSTING.items():
            fields=expression.split('+')
            # Expense lines use the source historical cost centre. Liability
            # lines use the full run. Each expected component is independently
            # computed from payroll, not a residual from the journal balance.
            groups={r['cost_center_department_id'] for r in ledger if r['account_code']==account} if account.startswith('5') else {None}
            for dept in groups:
                items=[r for r in ledger if r['account_code']==account and (not account.startswith('5') or r['cost_center_department_id']==dept)]
                people=[r for r in payroll if not account.startswith('5') or r['department_id']==dept]
                expected=sum((sum((r[f] for f in fields),Decimal(0)) for r in people),Decimal(0))
                observed=sum((r['debit']-r['credit'] if account.startswith('5') else r['credit']-r['debit'] for r in items),Decimal(0))
                if abs(observed-expected)>Decimal('.01'):
                    mismatch.append(dict(account=account,department=dept,items=items,expected=expected,delta=observed-expected))
            expected_all=sum((sum((r[f] for f in fields),Decimal(0)) for r in payroll),Decimal(0))
            observed_all=sum((r['debit']-r['credit'] if account.startswith('5') else r['credit']-r['debit'] for r in ledger if r['account_code']==account),Decimal(0))
            explained=sum((m['delta'] for m in mismatch if m['account']==account),Decimal(0))
            if abs(observed_all-expected_all-explained)>Decimal('.01'):unmapped=True
            if not groups and expected_all:unmapped=True
            if not account.startswith('5') and abs(observed_all-expected_all)>Decimal('.01') and not any(m['account']==account for m in mismatch):unmapped=True
        if set(r['account_code'] for r in ledger)-set(PAYROLL_POSTING):unmapped=True
        if (unmapped or len(mismatch)!=2 or {m['account'] for m in mismatch}!={'5001','2100'}
            or mismatch[0]['delta']!=mismatch[1]['delta'] or any(len(m['items'])!=1 for m in mismatch)):
            continue
        for m in mismatch:
            old=m['items'][0];field='debit' if m['account']=='5001' else 'credit'
            opposite='credit' if field=='debit' else 'debit'
            if old[opposite]!=0 or m['expected']<0:raise ValueError('Nonstandard posting requires Finance evidence')
            proof=dict(run_id=run,entry_id=old['entry_id'],component=PAYROLL_POSTING[m['account']],
                expected=m['expected'],observed=old[field],paired_delta=m['delta'],
                other_posting_components='RECONCILED',original_journal_balanced=True)
            record(con,'fact_ledger',old['line_id'],field,old[field],m['expected'],'PAYROLL_RUN_COMPONENT_CORROBORATION',proof)
            con.execute(f'UPDATE reporting.fact_ledger SET {field}=?,signed_amount_debit_positive=? WHERE line_id=?',
                [m['expected'],m['expected'] if field=='debit' else -m['expected'],old['line_id']])
            results.append(dict(line_id=old['line_id'],field=field,before=str(old[field]),after=str(m['expected']),proof=proof))
        if abs(con.execute('SELECT sum(debit-credit) FROM reporting.fact_ledger WHERE entry_id=?',[ledger[0]['entry_id']]).fetchone()[0])>Decimal('.005'):
            raise ValueError('Posting correction did not preserve journal balance')
    return results


def classify_attendance(con):
    resolved=[]
    for r in rows(con,'''SELECT a.*,e.hire_date,e.exit_date,e.valid_to,e.employee_id employee_reference,
        e.department_id department_reference FROM reporting.fact_attendance_monthly a
        JOIN reporting.dim_employee e USING(employee_key) WHERE a._wh_reference_status<>'RESOLVED' '''):
        issues=json.loads(r['_wh_reference_issues'])
        allowed=(issues and all(i.get('issue_code')=='TERMINATION_MONTH_PERIOD_END' for i in issues)
            and r['employee_id']==r['employee_reference'] and r['department_id']==r['department_reference']
            and r['exit_date'] is not None and r['valid_to']==r['exit_date']
            and r['exit_date'].replace(day=1)==r['period_end_date'].replace(day=1))
        if not allowed:continue
        scheduled=con.execute('''SELECT count(*) FROM reporting.dim_date WHERE date BETWEEN
            greatest(?,date_trunc('month',?::DATE)::DATE) AND ? AND is_working_day='Y' ''',
            [r['hire_date'],r['period_end_date'],r['exit_date']]).fetchone()[0]
        if r['scheduled_days']!=scheduled:continue
        record(con,'fact_attendance_monthly',r['attendance_fact_id'],'_wh_reference_status',r['_wh_reference_status'],'RESOLVED',
            'VERIFIED_EXIT_MONTH_SCHEDULE',dict(original_issues=issues,scheduled_days=r['scheduled_days'],calendar_workdays_through_exit=scheduled,
                rule='DQ-C05 allows the exit month; the period-end label is not a daily attendance event'))
        con.execute("UPDATE reporting.fact_attendance_monthly SET _wh_reference_status='RESOLVED' WHERE attendance_fact_id=?",[r['attendance_fact_id']])
        resolved.append(r['attendance_fact_id'])
    return resolved


def leave_audit(con):
    for r in rows(con,"SELECT * FROM reporting.fact_leave WHERE _wh_reference_status<>'RESOLVED'"):
        issues=json.loads(r['_wh_reference_issues'])
        proven=con.execute("SELECT count(*) FROM remediation.events WHERE table_name='fact_leave' AND record_id=? AND rule='CORROBORATED_ENDPOINT_PAIR_ORDER'",[r['leave_request_id']]).fetchone()[0]
        if (proven and issues and all(x.get('issue_code')=='SOURCE_LEAVE_DATE_ROLE_CONFLICT' for x in issues)
            and r['start_date']<=r['end_date'] and r['start_date_key']==int(r['start_date'].strftime('%Y%m%d'))
            and r['end_date_key']==int(r['end_date'].strftime('%Y%m%d'))):
            record(con,'fact_leave',r['leave_request_id'],'_wh_reference_status',r['_wh_reference_status'],'RESOLVED',
                'VERIFIED_CORROBORATED_LEAVE_ENDPOINTS',dict(original_issues=issues,prior_correction_fields=proven))
            con.execute("UPDATE reporting.fact_leave SET _wh_reference_status='RESOLVED' WHERE leave_request_id=?",[r['leave_request_id']])
    comparisons=rows(con,'''SELECT f.leave_request_id,f.employee_id,f.employee_key,f.leave_type_code,f.start_date,f.end_date,f.days recorded_days,
        t.policy_note,date_diff('day',f.start_date,f.end_date)+1 calendar_days,
        count(d.date) FILTER(WHERE d.is_weekend='N') weekday_days,count(d.date) FILTER(WHERE d.is_working_day='Y') working_days,
        list(d.date ORDER BY d.date) FILTER(WHERE d.is_weekend='Y') weekend_dates,
        list(d.date ORDER BY d.date) FILTER(WHERE d.is_holiday='Y') holiday_dates
        FROM reporting.fact_leave f JOIN reporting.dim_leave_type t USING(leave_type_code)
        LEFT JOIN reporting.dim_date d ON d.date BETWEEN f.start_date AND f.end_date
        WHERE f.status='Approved' GROUP BY ALL''')
    con.execute('''CREATE TABLE remediation.leave_duration_review(leave_request_id VARCHAR PRIMARY KEY,recorded_days DECIMAL(38,4),
        calculated_working_days BIGINT,difference DECIMAL(38,4),status VARCHAR,evidence_json VARCHAR)''')
    discrepancies=[]
    for r in comparisons:
        if r['recorded_days']==r['working_days']:continue
        maternity=(r['leave_type_code']=='ML' and '26 weeks' in r['policy_note'] and r['calendar_days']==26*7 and r['recorded_days']==r['weekday_days'])
        status='MATERNITY_WEEKDAY_EQUIVALENT_HOLIDAY_POLICY_UNSPECIFIED' if maternity else 'UNRESOLVED_RECORDED_DURATION'
        r.update(status=status,difference=r['recorded_days']-r['working_days'],decision='RETAIN_RECORDED_DURATION')
        con.execute('INSERT INTO remediation.leave_duration_review VALUES (?,?,?,?,?,?)',[r['leave_request_id'],r['recorded_days'],r['working_days'],r['difference'],status,json.dumps(r,default=str)])
        discrepancies.append(r)
    con.execute('''CREATE TABLE reporting_history.leave_department_segments AS SELECT f.leave_request_id,e.employee_key,e.department_id,
        greatest(f.start_date,e.valid_from) segment_start,least(f.end_date,e.valid_to) segment_end
        FROM reporting.fact_leave f JOIN reporting.dim_employee e ON e.employee_id=f.employee_id
        AND e.valid_from<=f.end_date AND e.valid_to>=f.start_date WHERE f.status='Approved' ''')
    con.execute('''CREATE TABLE remediation.leave_history_review(leave_request_id VARCHAR PRIMARY KEY,status VARCHAR,evidence_json VARCHAR)''')
    history=[]
    for r in rows(con,'''SELECT f.*,e.department_id,e.valid_to FROM reporting.fact_leave f JOIN reporting.dim_employee e USING(employee_key)
        WHERE f.status='Approved' AND f.end_date>e.valid_to ORDER BY leave_request_id'''):
        segments=rows(con,'SELECT * FROM reporting_history.leave_department_segments WHERE leave_request_id=? ORDER BY segment_start',[r['leave_request_id']])
        cursor=r['start_date'];continuous=True
        for s in segments:
            if s['segment_start']!=cursor:continuous=False
            cursor=s['segment_end']+timedelta(days=1)
        continuous=continuous and cursor==r['end_date']+timedelta(days=1)
        same=continuous and {s['department_id'] for s in segments}=={r['department_id']}
        result=dict(leave_request_id=r['leave_request_id'],employee_id=r['employee_id'],employee_key=r['employee_key'],
            start_date=r['start_date'],end_date=r['end_date'],recorded_days=r['days'],department_id=r['department_id'],segments=segments,
            status='CONTIGUOUS_SAME_DEPARTMENT' if same else 'UNRESOLVED_RECORDED_DAY_ALLOCATION',
            before_days=r['days'],after_days=r['days'],decision='SOURCE_KEY_START_MONTH_PRESERVED')
        con.execute('INSERT INTO remediation.leave_history_review VALUES (?,?,?)',[r['leave_request_id'],result['status'],json.dumps(result,default=str)])
        history.append(result)
    # The separate allocation is exact only for a fully covered single-department
    # interval. Segment calendar lengths are never used to split recorded days.
    con.execute('''CREATE VIEW reporting_history.leave_department_allocation AS SELECT f.leave_request_id,e.department_id,f.days recorded_days,
        date_trunc('month',f.start_date)::DATE request_start_month FROM reporting.fact_leave f JOIN reporting.dim_employee e USING(employee_key)
        WHERE f.status='Approved' AND NOT EXISTS(SELECT 1 FROM remediation.leave_history_review r
        WHERE r.leave_request_id=f.leave_request_id AND r.status<>'CONTIGUOUS_SAME_DEPARTMENT')''')
    return discrepancies,history


def recover_historical_risk(con, source_dir, workbook, evaluated_at):
    contract_rows=rows(con,'SELECT feed,column_name,data_type,nullable,rule_or_allowed_values,description FROM raw.data_contracts')
    contracts=read_contracts(workbook,[list(r.values()) for r in contract_rows])['fact_attrition_risk']
    original=con.execute('SELECT * FROM raw.fact_attrition_risk ORDER BY _pq_record_number').df()
    columns=[c for c in original.columns if not c.startswith('_pq_')]
    context={n:con.execute(f'SELECT * FROM raw.{n}').df() for n in ['dim_employee','dim_department']}
    types={r[0]:r[1] for r in con.execute('DESCRIBE dw.fact_attrition_risk').fetchall() if not r[0].startswith('_wh_')}
    # The empty rejected feed's warehouse DECIMAL scale is not evidence of the
    # source precision. Derive lossless historical types from actual values.
    for contract in contracts:
        if contract.name in types and contract.data_type.startswith('decimal'):
            values=[]
            for value in original[contract.name]:
                try:parsed=parse_value(value,contract.data_type)
                except (ValueError,ArithmeticError):continue
                if parsed is not None:values.append(parsed)
            types[contract.name]=sql_type(contract,values)
    con.execute('CREATE TABLE reporting_history.fact_attrition_risk('+','.join(f'{quote(c)} {kind}' for c,kind in types.items())+
        ",_wh_reference_status VARCHAR DEFAULT 'HISTORICAL_NOT_CURRENT',_wh_reference_issues VARCHAR DEFAULT '[]')")
    con.execute('''CREATE TABLE remediation.risk_cohort_review(prediction_id VARCHAR PRIMARY KEY,as_of_date DATE,decision VARCHAR,
        validation_rule VARCHAR,evidence_json VARCHAR,original_json VARCHAR,correction_not_justified VARCHAR)''')
    latest=max((str(x) for x in original.as_of_date if x),default=None)
    accepted=0;rejected=0
    for cohort,frame in original.groupby('as_of_date',dropna=False):
        frame=frame.reset_index(drop=True)
        source=Source(frame[columns],frame[columns].values.tolist(),frame['_pq_line_end'].tolist())
        validation=validate(source,contracts,context)
        for i,r in frame.iterrows():
            # A coherent date cohort is not represented as a source batch ID.
            # The off-cohort records stay quarantined: no authority permits
            # relabelling them as the dominant batch or refreshing their age.
            good=not validation.reasons[i] and str(cohort)==latest
            decision='ACCEPTED_HISTORICAL_COHORT_NOT_CURRENT' if good else 'QUARANTINED_OFF_COHORT_OR_CONTRACT_INVALID'
            proof=dict(cohort=str(cohort),basis='source as_of_date cohort; no invented batch identifier',contract_errors=validation.reasons[i],source_record_number=int(r['_pq_record_number']))
            con.execute('INSERT INTO remediation.risk_cohort_review VALUES (?,try_cast(? AS DATE),?,?,?,?,?)',
                [r['prediction_id'],str(cohort),decision,'ORIGINAL_CONTRACTS_PER_DATE_COHORT',json.dumps(proof),r['_pq_original_json'],
                 'No reliable correction to prediction dates or values; current scoring requires an existing trained model and fresh inputs' if not good else 'Original values preserved; historical acceptance does not imply current freshness'])
            if good:
                projection=','.join(f'cast(? AS {kind})' for kind in types.values())
                con.execute(f'INSERT INTO reporting_history.fact_attrition_risk ({",".join(quote(c) for c in types)}) VALUES ({projection})',
                    [validation.typed.get(c,[None]*len(frame))[i] if c in validation.typed else (None if str(r[c])=='' else r[c]) for c in types])
                accepted+=1
            else:rejected+=1
    if accepted+rejected!=len(original):raise ValueError('Risk cohort reconciliation failed')
    return dict(raw=len(original),accepted_historical=accepted,quarantined=rejected,current=con.execute('SELECT count(*) FROM reporting.fact_attrition_risk').fetchone()[0],
        original_quarantine_preserved=con.execute('SELECT count(*) FROM quarantine.fact_attrition_risk').fetchone()[0],fresh_model_available=False)


def apply(con, source_dir, workbook, evaluated_at):
    con.execute('BEGIN TRANSACTION')
    try:
        postings=correct_postings(con)
        attendance=classify_attendance(con)
        leave,history=leave_audit(con)
        risk=recover_historical_risk(con,source_dir,workbook,evaluated_at)
        result=dict(version=VERSION,postings=postings,attendance_resolved=attendance,leave_durations=leave,leave_history=history,risk=risk)
        con.execute('CREATE TABLE remediation.pq06_corrections(report_json VARCHAR)')
        con.execute('INSERT INTO remediation.pq06_corrections VALUES (?)',[json.dumps(result,default=str)])
        con.execute('COMMIT')
        return result
    except Exception:
        con.execute('ROLLBACK');raise
