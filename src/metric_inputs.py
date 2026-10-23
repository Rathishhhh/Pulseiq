"""B2 source validation and privileged aggregate reconciliation; no source repair."""

from decimal import Decimal, localcontext

from .database import quote
from .dq import exists


PAYROLL_FIELDS = ('gross_pay', 'net_pay', 'employer_cost', 'overtime_pay', 'variable_pay', 'lop_days')
EMPLOYEE_METRICS = frozenset(('M07', 'M08', 'M09', 'M15'))
B2_COLUMNS = {}
for _mid in EMPLOYEE_METRICS:
    B2_COLUMNS[_mid] = ('employee_id', 'month_start_date', 'month_end', 'value', 'calculation_status',
                        'attributed_value', 'unattributed_value', 'contributor_count', 'source_rows',
                        'business_duplicate_rows', 'source_warning_rows', 'unattributed_rows', 'population_basis')
for _mid in ('M10', 'M11', 'M12'):
    B2_COLUMNS[_mid] = ('department_id', 'month_start_date', 'month_end', 'value', 'calculation_status',
                        'numerator', 'denominator', 'contributor_count', 'source_rows', 'business_duplicate_rows',
                        'source_warning_rows', 'missing_input_rows', 'zero_gross_pay_contributors', 'cohort_policy')
for _mid in ('M13', 'M14'):
    B2_COLUMNS[_mid] = ('department_id', 'month_start_date', 'month_end', 'value', 'calculation_status',
                        'numerator', 'denominator', 'contributor_count', 'source_rows', 'source_warning_rows',
                        'missing_input_rows')


class MetricInputError(ValueError):
    pass


def validate_b2_sources(con):
    payroll = dict(payroll_item_id='VARCHAR', run_id='VARCHAR', employee_id='VARCHAR',
                   employee_key='BIGINT', department_id='VARCHAR', role_id='VARCHAR',
                   date_key='BIGINT', period_end_date='DATE', _wh_reference_status='VARCHAR',
                   **{f: 'DECIMAL' for f in PAYROLL_FIELDS})
    projected = payroll | dict(_wh_employee_attribution_status='VARCHAR', _wh_attributed_employee_key='BIGINT',
                               _wh_attributed_employee_id='VARCHAR', _wh_attributed_department_id='VARCHAR')
    required = {'dw.fact_payroll': payroll, 'dw.dim_employee': {'role_id': 'VARCHAR'},
                **{f'dw.{view}': projected for view in
                   ('payroll_all_recorded', 'payroll_employee_attributed', 'payroll_unattributed')},
                'dw.fact_attendance_monthly': dict(attendance_fact_id='VARCHAR', employee_id='VARCHAR',
                    employee_key='BIGINT', department_id='VARCHAR', date_key='BIGINT', period_end_date='DATE',
                    _wh_reference_status='VARCHAR', **{f: 'DECIMAL' for f in
                    ('present_days', 'half_days_unpaid', 'scheduled_days', 'late_arrivals')})}
    for table, fields in required.items():
        if not exists(con, table):
            raise MetricInputError(f'Missing B2 source: {table}')
        actual = {r[0]: r[1] for r in con.execute(f'DESCRIBE {table}').fetchall()}
        for name, kind in fields.items():
            if name not in actual or (not actual[name].startswith('DECIMAL(') if kind == 'DECIMAL'
                                      else actual[name] != kind):
                raise MetricInputError(f'Missing or incompatible B2 field: {table}.{name}')
    for table, key in [('fact_payroll', 'payroll_item_id'), ('fact_attendance_monthly', 'attendance_fact_id')]:
        if con.execute(f'''SELECT count(*) FROM (SELECT {key} FROM dw.{table}
            GROUP BY 1 HAVING count(*)>1 OR {key} IS NULL OR {key}='')''').fetchone()[0]:
            raise MetricInputError(f'Invalid B2 physical source identity: {table}')
        if con.execute(f'''SELECT count(*) FROM dw.{table} f LEFT JOIN dw.dim_date d USING(date_key)
            WHERE f.employee_id IS NULL OR f.employee_id='' OR f.department_id IS NULL
               OR f.period_end_date IS NULL OR f.period_end_date<>last_day(f.period_end_date)
               OR d.date IS DISTINCT FROM f.period_end_date''').fetchone()[0]:
            raise MetricInputError(f'Invalid B2 identity/month inputs: {table}')
    # One projected record per source item, with exact original fields; an
    # employee_id-only history join would fail this cardinality check.
    different = ' OR '.join(f'p.{quote(f)} IS DISTINCT FROM a.{quote(f)}' for f in payroll)
    if (con.execute('SELECT count(*) FROM dw.fact_payroll').fetchone()[0]
            != con.execute('SELECT count(*) FROM dw.payroll_all_recorded').fetchone()[0]
            or con.execute('''SELECT count(*) FROM (SELECT payroll_item_id FROM dw.payroll_all_recorded
                GROUP BY 1 HAVING count(*)<>1)''').fetchone()[0]
            or con.execute(f'''SELECT count(*) FROM dw.fact_payroll p
                LEFT JOIN dw.payroll_all_recorded a USING(payroll_item_id)
                WHERE a.payroll_item_id IS NULL OR {different}''').fetchone()[0]):
        raise MetricInputError('Payroll projection lost, changed or multiplied recorded items')
    verified = '''e.employee_key IS NOT NULL AND a.employee_id=e.employee_id
                  AND a.department_id=e.department_id AND a.role_id=e.role_id'''
    if con.execute(f'''SELECT count(*) FROM dw.payroll_all_recorded a LEFT JOIN dw.dim_employee e
        ON a.employee_key=e.employee_key WHERE
        a._wh_employee_attribution_status IS DISTINCT FROM CASE WHEN {verified}
             THEN 'VERIFIED_EMPLOYEE_REFERENCE' ELSE 'UNATTRIBUTED_REQUIRES_INVESTIGATION' END
        OR a._wh_attributed_employee_id IS DISTINCT FROM CASE WHEN {verified} THEN e.employee_id END
        OR a._wh_attributed_department_id IS DISTINCT FROM CASE WHEN {verified} THEN e.department_id END
        OR a._wh_attributed_employee_key IS DISTINCT FROM CASE WHEN {verified} THEN e.employee_key END''').fetchone()[0]:
        raise MetricInputError('Unsafe payroll historical attribution')
    for view, predicate in [('payroll_employee_attributed', "='VERIFIED_EMPLOYEE_REFERENCE'"),
                             ('payroll_unattributed', "='UNATTRIBUTED_REQUIRES_INVESTIGATION'")]:
        columns = ','.join(quote(f) for f in projected)
        expected = f'SELECT {columns} FROM dw.payroll_all_recorded WHERE _wh_employee_attribution_status{predicate}'
        actual = f'SELECT {columns} FROM dw.{view}'
        if con.execute(f'''SELECT count(*) FROM (({expected} EXCEPT ALL {actual})
                            UNION ALL ({actual} EXCEPT ALL {expected}))''').fetchone()[0]:
            raise MetricInputError('Payroll attribution subsets are not an exact partition')
    if con.execute('''SELECT count(*) FROM dw.fact_attendance_monthly a LEFT JOIN dw.dim_employee e
        ON a.employee_key=e.employee_key WHERE e.employee_key IS NULL
        OR a.employee_id IS DISTINCT FROM e.employee_id OR a.department_id IS DISTINCT FROM e.department_id''').fetchone()[0]:
        raise MetricInputError('Unsafe attendance employee-version attribution')


def payroll_reconciliation(con):
    """Overall technical audit totals; never a public metric-release function."""
    cohorts = {}
    for name in ('payroll_all_recorded', 'payroll_employee_attributed', 'payroll_unattributed'):
        cursor = con.execute('SELECT count(*),'+','.join(f'sum({f}),count(*)-count({f})' for f in PAYROLL_FIELDS)
                             + f' FROM dw.{name}')
        row = cursor.fetchone()
        cohorts[name] = {'rows': row[0], 'totals': {}, 'missing_values': {}}
        for i, field in enumerate(PAYROLL_FIELDS):
            value, missing = row[1 + 2*i:3 + 2*i]
            cohorts[name]['totals'][field] = None if missing else str(value if value is not None else Decimal(0))
            cohorts[name]['missing_values'][field] = missing
    complete = all(v['totals'][field] is not None for v in cohorts.values() for field in PAYROLL_FIELDS)
    with localcontext() as ctx:
        ctx.prec = 80
        exact = complete and all(
            Decimal(cohorts['payroll_all_recorded']['totals'][field]) ==
            Decimal(cohorts['payroll_employee_attributed']['totals'][field]) +
            Decimal(cohorts['payroll_unattributed']['totals'][field]) for field in PAYROLL_FIELDS)
    exact = exact and cohorts['payroll_all_recorded']['rows'] == (
        cohorts['payroll_employee_attributed']['rows'] + cohorts['payroll_unattributed']['rows'])
    duplicates = con.execute('''SELECT count(*),coalesce(sum(n),0) FROM (
        SELECT count(*) n FROM dw.fact_payroll GROUP BY employee_id,run_id HAVING count(*)>1)''').fetchone()
    zero = con.execute('''SELECT count(*) FILTER(WHERE gross_pay=0),count(*) FILTER(WHERE employer_cost=0)
        FROM dw.fact_payroll''').fetchone()
    ledger = None
    if exists(con, 'dw.fact_ledger'):
        rows = con.execute('''WITH p AS (SELECT strftime(period_end_date,'%Y-%m') AS period_month,
            sum(employer_cost) AS cost FROM dw.fact_payroll GROUP BY 1),
            l AS (SELECT posting_period AS period_month,sum(signed_amount_debit_positive) AS cost
            FROM dw.fact_ledger WHERE account_code IN ('5001','5002','5003','5004','5005') GROUP BY 1)
            SELECT period_month,p.cost,l.cost,p.cost-l.cost FROM p FULL OUTER JOIN l USING(period_month)
            WHERE p.cost IS NULL OR l.cost IS NULL OR abs(p.cost-l.cost)>0.01 ORDER BY period_month''').fetchall()
        ledger = [dict(month=r[0], recorded_cost=None if r[1] is None else str(r[1]),
                       ledger_cost=None if r[2] is None else str(r[2]),
                       difference=None if r[3] is None else str(r[3])) for r in rows]
    return dict(cohorts=cohorts, partition_status='EXACT' if exact else 'MISSING_INPUT' if not complete else 'MISMATCH',
                business_duplicate_groups=duplicates[0], business_duplicate_rows=duplicates[1],
                zero_gross_rows=zero[0], zero_employer_cost_rows=zero[1], ledger_mismatches=ledger,
                certification='NOT_CERTIFIED', paid_employee_definition='PENDING_OWNER_APPROVAL')
