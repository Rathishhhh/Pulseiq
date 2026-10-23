"""Independent B1-B4 calculation and preservation checks on a disposable DB."""

import argparse
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
import json
import math
from pathlib import Path
from uuid import uuid4

import duckdb

from .dq import data_fingerprint
from .dq_catalog import fingerprint
from .metric_catalog import IMPLEMENTED_IDS, STAGE_METRICS
from .metric_inputs import EMPLOYEE_METRICS, PAYROLL_FIELDS
from .metric_finance import B3_GRAINS, RECEIVABLES_SNAPSHOT
from .metric_productivity import B4_GRAINS
from .verify_metric_productivity import independent_b4_answers
from .metrics import MAIN_DATABASE, MetricDeploymentError, MetricReleaseBlocked, deploy_metrics, query_metric


def _metric_snapshot(con):
    names = con.execute('''SELECT table_name FROM information_schema.tables
        WHERE table_schema='metrics' ORDER BY 1''').fetchall()
    return fingerprint({name: con.execute(f'SELECT * FROM metrics.{name} ORDER BY ALL').fetchall()
                        for (name,) in names})


def _quality_snapshot(con):
    """Include existing PQ-03 history, which the upstream hash excludes."""
    names = con.execute('''SELECT table_name FROM information_schema.tables
        WHERE table_schema='dq' ORDER BY 1''').fetchall()
    return fingerprint({name: dict(
        columns=con.execute(f'DESCRIBE dq."{name}"').fetchall(),
        rows=con.execute(f'SELECT * FROM dq."{name}" ORDER BY ALL').fetchall())
        for (name,) in names})


def _independent_answers(con):
    """Read source fields only; metric views never supply expected answers."""
    cursor = con.execute('''SELECT department_id,month_start_date,headcount_start,
        hires,exits,voluntary_exits,headcount_end FROM dw.fact_headcount_monthly''')
    names = [x[0] for x in cursor.description]
    monthly = {(r[0], r[1]): dict(zip(names, r)) for r in cursor.fetchall()}
    people = con.execute('''SELECT employee_id,department_id,hire_date,exit_date,
        valid_from,valid_to FROM dw.dim_employee''').fetchall()
    expected = {mid: {} for mid in IMPLEMENTED_IDS}
    for key, row in monthly.items():
        department, month = key
        # Python calendar arithmetic, independent of SQL date RANGE/windows.
        end = month.replace(day=monthrange(month.year, month.month)[1])
        populations = [set(), set(), set()]
        for identity, dept, hire, exit_date, valid_from, valid_to in people:
            if dept != department:
                continue
            if valid_from <= end <= valid_to and hire <= end and (exit_date is None or exit_date > end):
                populations[0].add(identity)
            if month <= hire <= end and valid_from <= hire <= valid_to:
                populations[1].add(identity)
            if exit_date is not None and month <= exit_date <= end and valid_from <= exit_date <= valid_to:
                populations[2].add(identity)
        for mid, population in zip(IMPLEMENTED_IDS[:3], populations):
            expected[mid][key] = (len(population), 'AVAILABLE')
        numerator, denominator = row['exits'], row['headcount_start']
        status = ('MISSING_INPUT' if numerator is None or denominator is None else
                  'ZERO_DENOMINATOR' if denominator == 0 else 'AVAILABLE')
        with localcontext() as ctx:
            ctx.prec = 38
            expected['M04'][key] = ((Decimal(numerator) / Decimal(denominator) * 100)
                                    if status == 'AVAILABLE' else None, status)
            month_index = month.year * 12 + month.month - 1
            keys = [(department, month.replace(year=i // 12, month=i % 12 + 1))
                    for i in range(month_index - 11, month_index + 1)]
            for mid, field in [('M05', 'exits'), ('M06', 'voluntary_exits')]:
                window = [monthly[k] for k in keys if k in monthly]
                status = ('INCOMPLETE_WINDOW' if len(window) != 12 else
                          'MISSING_INPUT' if any(x[field] is None or x['headcount_end'] is None for x in window)
                          else 'ZERO_DENOMINATOR' if sum(x['headcount_end'] for x in window) == 0
                          else 'AVAILABLE')
                value = None
                if status == 'AVAILABLE':
                    mean = sum(Decimal(x['headcount_end']) for x in window) / 12
                    value = sum(Decimal(x[field]) for x in window) / mean * 100
                expected[mid][key] = (value, status)
    return expected


def _independent_b2_answers(con):
    """Independent Python grouping from facts and source surrogate-key matches.

    No metric view or warehouse attribution projection supplies expectations.
    Exact Decimal totals/components are compared exactly, not through floats.
    """
    fields = ('payroll_item_id', 'run_id', 'employee_id', 'employee_key', 'department_id',
              'role_id', 'period_end_date', *PAYROLL_FIELDS, '_wh_reference_status')
    records = [dict(zip(fields, r)) for r in con.execute('SELECT '+','.join(fields)+' FROM dw.fact_payroll').fetchall()]
    versions = {r[0]: r[1:] for r in con.execute('SELECT employee_key,employee_id,department_id,role_id FROM dw.dim_employee').fetchall()}
    business = Counter((r['employee_id'], r['run_id']) for r in records)
    employee_months, departments = defaultdict(list), defaultdict(list)
    cohorts = {name: [] for name in ('payroll_all_recorded', 'payroll_employee_attributed', 'payroll_unattributed')}
    for row in records:
        row['verified'] = versions.get(row['employee_key']) == (row['employee_id'], row['department_id'], row['role_id'])
        month = row['period_end_date'].replace(day=1)
        employee_months[row['employee_id'], month].append(row)
        if row['verified']:
            departments[row['department_id'], month].append(row)
        cohorts['payroll_all_recorded'].append(row)
        cohorts['payroll_employee_attributed' if row['verified'] else 'payroll_unattributed'].append(row)

    def total(rows, field):
        return None if any(r[field] is None for r in rows) else sum((Decimal(r[field]) for r in rows), Decimal(0))

    def rate(numerator, denominator, missing, multiplier=1):
        status = 'MISSING_INPUT' if missing else 'ZERO_DENOMINATOR' if denominator == 0 else 'AVAILABLE'
        return ((numerator / Decimal(denominator) * multiplier) if status == 'AVAILABLE' else None, status)

    answer = {mid: {} for mid in STAGE_METRICS['B2'][6:]}
    components = {mid: {} for mid in answer}
    with localcontext() as ctx:
        ctx.prec = 80
        for key, rows in employee_months.items():
            for mid, field in [('M07', 'gross_pay'), ('M08', 'net_pay'), ('M09', 'employer_cost'), ('M15', 'lop_days')]:
                amount = total(rows, field)
                answer[mid][key] = amount, 'MISSING_INPUT' if amount is None else 'AVAILABLE'
                components[mid][key] = dict(
                    attributed_value=total([r for r in rows if r['verified']], field),
                    unattributed_value=total([r for r in rows if not r['verified']], field),
                    contributor_count=len({r['employee_id'] for r in rows if r['verified']}),
                    source_rows=len(rows), business_duplicate_rows=sum(business[r['employee_id'], r['run_id']] > 1 for r in rows),
                    source_warning_rows=sum(r['_wh_reference_status'] != 'RESOLVED' for r in rows),
                    unattributed_rows=sum(not r['verified'] for r in rows))
        for key, rows in departments.items():
            identities = len({r['employee_id'] for r in rows})
            for mid, num, den, multiplier in [('M10', 'employer_cost', None, 1),
                                               ('M11', 'overtime_pay', 'employer_cost', 100),
                                               ('M12', 'variable_pay', 'gross_pay', 100)]:
                numerator, denominator = total(rows, num), total(rows, den) if den else identities
                missing = sum(r[num] is None or (den is not None and r[den] is None) for r in rows)
                answer[mid][key] = rate(numerator, denominator, missing, multiplier)
                # SQL's SUM retains known components even when the final value
                # is unavailable; expected component totals mirror that evidence.
                components[mid][key] = dict(
                    numerator=sum((Decimal(r[num]) for r in rows if r[num] is not None), Decimal(0))
                              if any(r[num] is not None for r in rows) else None,
                    denominator=(sum((Decimal(r[den]) for r in rows if r[den] is not None), Decimal(0))
                                 if any(r[den] is not None for r in rows) else None) if den else identities,
                    contributor_count=identities, source_rows=len(rows), missing_input_rows=missing,
                    business_duplicate_rows=sum(business[r['employee_id'], r['run_id']] > 1 for r in rows),
                    source_warning_rows=sum(r['_wh_reference_status'] != 'RESOLVED' for r in rows),
                    zero_gross_pay_contributors=len({r['employee_id'] for r in rows if r['gross_pay'] == 0}))
        fields_a = ('employee_id', 'department_id', 'period_end_date', 'present_days', 'half_days_unpaid',
                    'scheduled_days', 'late_arrivals', '_wh_reference_status')
        attendance = defaultdict(list)
        for values in con.execute('SELECT '+','.join(fields_a)+' FROM dw.fact_attendance_monthly').fetchall():
            row = dict(zip(fields_a, values))
            attendance[row['department_id'], row['period_end_date'].replace(day=1)].append(row)
        for key, rows in attendance.items():
            for mid, needed, denominator_field in [('M13', ('present_days', 'half_days_unpaid', 'scheduled_days'), 'scheduled_days'),
                                                    ('M14', ('late_arrivals', 'present_days'), 'present_days')]:
                missing = sum(any(r[f] is None for f in needed) for r in rows)
                sums = {f: sum((Decimal(r[f]) for r in rows if r[f] is not None), Decimal(0))
                        if any(r[f] is not None for r in rows) else None for f in needed}
                numerator = ((sums['present_days'] + Decimal('0.5') * sums['half_days_unpaid'])
                             if sums.get('present_days') is not None and sums.get('half_days_unpaid') is not None
                             else None) if mid == 'M13' else sums['late_arrivals']
                denominator = sums[denominator_field]
                answer[mid][key] = rate(numerator, denominator, missing)
                components[mid][key] = dict(numerator=numerator, denominator=denominator,
                    contributor_count=len({r['employee_id'] for r in rows}), source_rows=len(rows),
                    source_warning_rows=sum(r['_wh_reference_status'] != 'RESOLVED' for r in rows), missing_input_rows=missing)
        cohort_totals = {name: dict(rows=len(rows), totals={f: total(rows, f) for f in PAYROLL_FIELDS})
                         for name, rows in cohorts.items()}
    return answer, components, cohort_totals



def _independent_b3_answers(con, report_date):
    """Python/Decimal oracle from source facts only; no metric outputs as inputs."""
    def read(table, fields):
        return [dict(zip(fields, row)) for row in con.execute('SELECT '+','.join(fields)+' FROM dw.'+table).fetchall()]
    def sqlsum(values):
        values = [v for v in values if v is not None]
        return sum(values, Decimal(0)) if values else None
    def complete_sum(rows, field):
        return None if any(r[field] is None for r in rows) else sqlsum(r[field] for r in rows)
    def month(period): return date.fromisoformat(period+'-01')
    def end(period): return period.replace(day=monthrange(period.year,period.month)[1])
    def ratio(n,d,status, multiplier=100):
        return None if status not in ('AVAILABLE','AVAILABLE_PROVISIONAL','AVAILABLE_INTERNAL_CANDIDATE') else n/Decimal(d)*multiplier
    result={m:{} for m in ('M16','M17','M18','M19','M20','M21')}
    ledger=read('fact_ledger',('account_code','posting_period','signed_amount_debit_positive',
                              'entry_id','entry_date','source_type','source_id','debit','credit'))
    revenue_accounts,profit_months,ledger_payroll=defaultdict(list),defaultdict(list),defaultdict(list)
    for row in ledger:
        account,period=row['account_code'],month(row['posting_period'])
        if account in ('4001','4002','4003','4004'): revenue_accounts[account,period].append(row)
        if len(account)==4 and account.isdigit() and account[0] in '45': profit_months[period].append(row)
        if account in ('5001','5002','5003','5004','5005'): ledger_payroll[period].append(row)
    with localcontext() as ctx:
        ctx.prec=80
        revenue=defaultdict(list)
        for key,rows in revenue_accounts.items():
            amount=complete_sum(rows,'signed_amount_debit_positive')
            value=None if amount is None else -amount
            result['M16'][key]=dict(value=value,calculation_status='MISSING_INPUT' if value is None else 'AVAILABLE',source_rows=len(rows))
            revenue[key[1]].append(value)
        revenue={period:None if any(v is None for v in values) else sum(values,Decimal(0)) for period,values in revenue.items()}
        profit={}
        for period,rows in profit_months.items():
            amount=complete_sum(rows,'signed_amount_debit_positive');profit[period]=None if amount is None else -amount
            result['M17'][period,]=dict(value=profit[period],calculation_status='MISSING_INPUT' if amount is None else 'AVAILABLE',source_rows=len(rows))
        for period in revenue.keys()|profit.keys():
            n,d=profit.get(period),revenue.get(period)
            status=('MISSING_PERIOD' if period not in revenue or period not in profit else
                    'MISSING_INPUT' if n is None or d is None else 'ZERO_DENOMINATOR' if d==0 else 'AVAILABLE')
            result['M18'][period,]=dict(value=ratio(n,d,status),calculation_status=status,numerator=n,denominator=d)
        payroll=read('fact_payroll',('employee_id','run_id','employee_key','department_id','role_id','period_end_date','employer_cost'))
        employees={r['employee_key']:(r['employee_id'],r['department_id'],r['role_id']) for r in
                   read('dim_employee',('employee_key','employee_id','department_id','role_id'))}
        recorded=defaultdict(list);business=Counter((r['employee_id'],r['run_id']) for r in payroll)
        for row in payroll: recorded[row['period_end_date'].replace(day=1)].append(row)
        for period in revenue.keys()|ledger_payroll.keys()|recorded.keys():
            l,p=ledger_payroll.get(period),recorded.get(period)
            n=complete_sum(l,'signed_amount_debit_positive') if l else None
            d=revenue.get(period);recorded_total=complete_sum(p,'employer_cost') if p else None
            status=('MISSING_PERIOD' if l is None or period not in revenue else
                    'MISSING_INPUT' if n is None or d is None else 'ZERO_DENOMINATOR' if d==0 else 'AVAILABLE')
            candidate=('MISSING_PERIOD' if p is None or period not in revenue else 'MISSING_INPUT' if recorded_total is None or d is None
                       else 'ZERO_DENOMINATOR' if d==0 else 'AVAILABLE_INTERNAL_CANDIDATE')
            result['M19'][period,]=dict(value=ratio(n,d,status),calculation_status=status,numerator=n,denominator=d,
                recorded_payroll_numerator=recorded_total,
                recorded_payroll_candidate=ratio(recorded_total,d,candidate),candidate_status=candidate,
                payroll_minus_ledger=recorded_total-n if recorded_total is not None and n is not None else None,
                business_duplicate_rows=sum(business[r['employee_id'],r['run_id']]>1 for r in p) if p else None,
                unattributed_rows=sum(employees.get(r['employee_key'])!=(r['employee_id'],r['department_id'],r['role_id']) for r in p) if p else None,
                numerator_basis='LEDGER_5001_5005_PER_DICTIONARY_CAVEAT')
        for mid in ('M16','M17','M18','M19'):
            for key, row in result[mid].items():
                row['month_end'] = end(key[-1])
        fields=('invoice_id','client_id','invoice_date','due_date','status','balance_due','total_amount',
                'subtotal','gst_amount','amount_paid','carried_in_from_prior_period','ledger_entry_id','service_line_account')
        invoices=read('fact_invoice',fields)
        scoped=[];supported=report_date==RECEIVABLES_SNAPSHOT
        for r in invoices:
            if r['status'] in ('DRAFT','CANCELLED') or (supported and r['invoice_date'] is not None and r['invoice_date']>report_date): continue
            r['missing']=any(r[f] is None for f in ('status','invoice_date','due_date','balance_due','total_amount','subtotal','gst_amount','amount_paid'))
            r['invalid']=(r['status'] is not None and r['status'] not in ('PAID','PARTIALLY_PAID','SENT','OVERDUE')
                or any(r[f] is not None and r[f]<0 for f in ('balance_due','total_amount','subtotal','gst_amount','amount_paid'))
                or all(r[f] is not None for f in ('balance_due','total_amount','amount_paid')) and r['balance_due']!=r['total_amount']-r['amount_paid']
                or all(r[f] is not None for f in ('total_amount','subtotal','gst_amount')) and r['total_amount']!=r['subtotal']+r['gst_amount']
                or r['status']=='PAID' and r['balance_due'] is not None and r['balance_due']!=0)
            scoped.append(r)
        window=[r for r in scoped if r['invoice_date'] is not None and report_date-timedelta(days=90)<r['invoice_date']<=report_date]
        n=sqlsum(r['balance_due'] for r in scoped);d=sqlsum(r['total_amount'] for r in window)
        journal_missing,journal_invalid=set(),set()
        by_entry=defaultdict(list)
        for line in ledger:
            by_entry[line['entry_id']].append(line)
        for invoice in window:
            lines=by_entry.get(invoice['ledger_entry_id'],[])
            if not lines or any(l[f] is None for l in lines for f in ('source_type','source_id','entry_date','debit','credit')):
                journal_missing.add(invoice['invoice_id'])
            ar=sqlsum(l['debit'] for l in lines if l['account_code']=='1100')
            rev=sqlsum(l['credit'] for l in lines if l['account_code']==invoice['service_line_account'])
            gst=sqlsum(l['credit'] for l in lines if l['account_code']=='2200') or Decimal(0)
            invalid_line=any(
                l['source_type'] is not None and l['source_type']!='INVOICE'
                or l['source_id'] is not None and l['source_id']!=invoice['invoice_id']
                or l['entry_date'] is not None and l['entry_date']!=invoice['invoice_date']
                or l['account_code'] not in ('1100','2200',invoice['service_line_account'])
                or any(l[f] is not None and l[f]<0 for f in ('debit','credit'))
                or l['account_code']=='1100' and l['credit'] is not None and l['credit']!=0
                or l['account_code']!='1100' and l['debit'] is not None and l['debit']!=0
                for l in lines)
            if (invalid_line or ar is None or rev is None
                or ar is not None and invoice['total_amount'] is not None and ar!=invoice['total_amount']
                or rev is not None and invoice['subtotal'] is not None and rev!=invoice['subtotal']
                or invoice['gst_amount'] is not None and gst!=invoice['gst_amount']):
                journal_invalid.add(invoice['invoice_id'])
        missing=sum(r['missing'] or r['invoice_id'] in journal_missing for r in scoped)
        invalid=sum(r['invalid'] or r['invoice_id'] in journal_invalid for r in scoped)
        candidate=('UNSUPPORTED_REPORT_DATE' if not supported else 'NO_DATA' if not scoped else 'MISSING_INPUT' if missing
                   else 'INVALID_SOURCE' if invalid else 'MISSING_CREDIT_SALES' if not window else 'ZERO_DENOMINATOR' if d==0 else 'AVAILABLE')
        result['M20'][report_date,]=dict(value=ratio(n,d,candidate,90),calculation_status=candidate,
            snapshot_date=RECEIVABLES_SNAPSHOT,window_start_exclusive=report_date-timedelta(days=90),window_end_inclusive=report_date,
            candidate_value=ratio(n,d,candidate,90),candidate_status=candidate,recorded_balance_sum=n if supported else None,
            candidate_credit_sales_including_gst=d if supported else None,source_rows=len(scoped),sales_rows=len(window),missing_input_rows=missing,
            invalid_source_rows=invalid,carried_in_rows=sum(r['carried_in_from_prior_period']=='Y' for r in scoped),credit_sales_policy='DOCUMENTED_AR_INVOICE_JOURNAL_GST_INCLUSIVE')
        clients=defaultdict(list)
        for row in scoped: clients[row['client_id']].append(row)
        for client,rows in clients.items():
            overdue=[r for r in rows if r['due_date'] is not None and r['due_date']<report_date]
            amount=sqlsum(r['balance_due'] for r in overdue) if overdue else Decimal(0)
            missing=sum(r['missing'] for r in rows);invalid=sum(r['invalid'] for r in rows)
            status='UNSUPPORTED_REPORT_DATE' if not supported else 'MISSING_INPUT' if missing else 'INVALID_SOURCE' if invalid else 'AVAILABLE'
            result['M21'][client,report_date]=dict(snapshot_date=RECEIVABLES_SNAPSHOT,value=amount if status=='AVAILABLE' else None,calculation_status=status,
                recorded_overdue_balance=amount if supported else None,overdue_invoice_rows=sum(r['balance_due'] is not None and r['balance_due']>0 for r in overdue),
                source_rows=len(rows),missing_input_rows=missing,invalid_source_rows=invalid,carried_in_rows=sum(r['carried_in_from_prior_period']=='Y' for r in rows))
    return result


def verify_metrics(database, evidence_dir=None, *, stage='B1', report_date=None):
    database = Path(database).resolve()
    if database == MAIN_DATABASE.resolve():
        raise MetricDeploymentError('Verification requires a disposable database; main database is protected')
    with duckdb.connect(str(database), read_only=True) as con:
        before = data_fingerprint(con)
        quality_before = _quality_snapshot(con)
    first = deploy_metrics(database, stage=stage, report_date=report_date)
    implemented = STAGE_METRICS[stage]
    with duckdb.connect(str(database), read_only=True) as con:
        con.execute("SET TimeZone='UTC'")
        first_snapshot = _metric_snapshot(con)
        expected = _independent_answers(con)
        components, cohort_totals = {}, None
        if stage in ('B2', 'B3', 'B4'):
            b2_expected, components, cohort_totals = _independent_b2_answers(con)
            expected.update(b2_expected)
        finance = (_independent_b3_answers(con, date.fromisoformat(first['report_date']))
                   if stage in ('B3','B4') else {})
        if stage=='B4':
            finance.update(independent_b4_answers(con))
        comparisons = {}
        b4_evidence = []
        for mid in implemented:
            if mid in finance:
                cursor = con.execute(f'SELECT * FROM metrics.{mid.lower()}')
                columns = [r[0] for r in cursor.description]
                rows = [dict(zip(columns, r)) for r in cursor.fetchall()]
                grain=(B3_GRAINS | B4_GRAINS)[mid]
                actual = {tuple(r[f] for f in grain): r for r in rows}
                wrong = 0
                # Exact money, dates, counts, labels and NULLs; tolerance only
                # for calculated DOUBLE rates, independently using Decimal.
                for key in actual.keys() | finance[mid].keys():
                    observed, answer = actual.get(key), finance[mid].get(key)
                    equal = observed is not None and answer is not None
                    if equal:
                        for field, value in answer.items():
                            got = observed[field]
                            equal &= (math.isclose(got, float(value), rel_tol=1e-12, abs_tol=1e-12)
                                      if isinstance(got, float) and value is not None else got == value)
                    wrong += not equal
                    if mid in B4_GRAINS:
                        wanted=(answer or {}).get('value');got=(observed or {}).get('value')
                        b4_evidence.append(dict(metric_id=mid,group=dict(zip(grain,key)),
                            source_population=(answer or {}).get('population_basis',(answer or {}).get('evaluation_policy')),
                            numerator=(answer or {}).get('numerator'),denominator=(answer or {}).get('denominator'),
                            expected_value=wanted,sql_value=got,
                            difference=None if wanted is None or got is None else float(got)-float(wanted),
                            data_availability=(observed or {}).get('calculation_status'),
                            certification='NOT_CERTIFIED_PRIVILEGED_DEVELOPMENT_ONLY',matches=equal))
                comparisons[mid] = dict(rows=len(rows), unique_grain=len(actual) == len(rows),
                                        mismatches=wrong, matches=wrong == 0)
                continue
            subject = 'employee_id' if mid in EMPLOYEE_METRICS else 'department_id'
            rows = con.execute(f'''SELECT {subject},month_start_date,value,calculation_status
                FROM metrics.{mid.lower()}''').fetchall()
            actual = {(r[0], r[1]): (r[2], r[3]) for r in rows}
            mismatches = []
            for key in set(actual) | set(expected[mid]):
                observed, answer = actual.get(key), expected[mid].get(key)
                equal = observed is not None and answer is not None and observed[1] == answer[1]
                if equal:
                    equal = (observed[0] is None if answer[0] is None else observed[0] == answer[0]
                             if mid in EMPLOYEE_METRICS else observed[0] is not None and
                             math.isclose(float(observed[0]), float(answer[0]), rel_tol=1e-12, abs_tol=1e-12))
                if not equal:
                    # General evidence contains no group keys or candidate values.
                    mismatches.append(True)
            comparisons[mid] = dict(rows=len(rows), unique_grain=len(actual) == len(rows),
                                    mismatches=len(mismatches), matches=not mismatches)
            if mid in components:
                cursor = con.execute(f'SELECT * FROM metrics.{mid.lower()}')
                columns = [r[0] for r in cursor.description]
                wrong = 0
                for values in cursor.fetchall():
                    row = dict(zip(columns, values)); key = row[subject], row['month_start_date']
                    wrong += key not in components[mid] or any(
                        row[field] != value for field, value in components[mid].get(key, {}).items())
                comparisons[mid]['component_mismatches'] = wrong
                comparisons[mid]['matches'] &= wrong == 0
        catalog = con.execute('''SELECT metric_id,implementation_status,release_status
            FROM metrics.metric_catalog ORDER BY metric_id''').fetchall()
    second = deploy_metrics(database, stage=stage, report_date=report_date)
    with duckdb.connect(str(database), read_only=True) as con:
        con.execute("SET TimeZone='UTC'")
        repeated = first_snapshot == _metric_snapshot(con) and first == second
        after = data_fingerprint(con)
        quality_after = _quality_snapshot(con)
    blocked = []
    for mid in implemented:
        try:
            query_metric(database, mid)
        except MetricReleaseBlocked:
            blocked.append(mid)
    official_ids = list(implemented)
    count_label = {'B1': 'six', 'B2': 'fifteen', 'B3': 'twenty_one', 'B4': 'twenty_eight'}[stage]
    remaining_label = {'B1': 22, 'B2': 13, 'B3': 7, 'B4': 0}[stage]
    checks = dict(
        exactly_28_catalog_entries=len(catalog) == 28,
        **{f'exactly_{count_label}_implemented':
           [r[0] for r in catalog if r[1] == 'IMPLEMENTED'] == official_ids,
           f'remaining_{remaining_label}_not_implemented':
           all(r[1:] == ('NOT_IMPLEMENTED', 'NOT_IMPLEMENTED') for r in catalog[len(implemented):])},
        independent_calculations_match=all(r['matches'] and r['unique_grain'] for r in comparisons.values()),
        upstream_content_preserved=before == after,
        quality_history_preserved=quality_before == quality_after,
        repeated_deployment_identical=repeated,
        reporting_remains_blocked=blocked == list(implemented),
        implemented_catalog_release_blocked=all(r[2] == f'BLOCKED_{stage}' for r in catalog[:len(implemented)]),
    )
    if stage in ('B3','B4'):
        checks['m20_implemented_release_still_blocked'] = catalog[19][1:] == ('IMPLEMENTED', f'BLOCKED_{stage}')
    if cohort_totals is not None:
        checks['independent_payroll_cohorts_match'] = all(
            second['payroll_reconciliation']['cohorts'][name]['rows'] == expected_cohort['rows'] and all(
                (None if observed is None else Decimal(observed)) == expected_cohort['totals'][field]
                for field, observed in second['payroll_reconciliation']['cohorts'][name]['totals'].items())
            for name, expected_cohort in cohort_totals.items())
    report = dict(engineering_verification_passed=all(checks.values()), checks=checks,
                  independent_comparisons=comparisons, deployment=second,
                  protected_before=before, protected_after=after,
                  quality_before=quality_before, quality_after=quality_after,
                  certification=f'NOT_CERTIFIED_INTERNAL_{stage}_ONLY')
    if stage=='B4':
        report['b4_calculation_evidence']=json.loads(json.dumps(b4_evidence,default=str))
    if evidence_dir is not None:
        evidence_dir = Path(evidence_dir)
        evidence_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        path = evidence_dir / f'verification_{stamp}_{uuid4().hex[:8]}.json'
        path.write_text(json.dumps(report, indent=2), encoding='utf-8')
        report['evidence_path'] = str(path)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--evidence-dir', type=Path)
    parser.add_argument('--stage', choices=tuple(STAGE_METRICS), default='B4')
    parser.add_argument('--report-date', help='B3/B4 date; only 2026-09-30 is a supported receivables snapshot')
    result = verify_metrics(**vars(parser.parse_args()))
    print(json.dumps(result, indent=2))
    return int(not result['engineering_verification_passed'])


if __name__ == '__main__':
    raise SystemExit(main())
