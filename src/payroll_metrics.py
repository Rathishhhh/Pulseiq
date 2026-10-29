"""PQ-09 governed components, exact money and closed payroll populations."""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from .reporting_remediation import rows
from .metric_governance import deny

FIELDS=('gross','net','employer')
CENT=Decimal('.01')


def money(value):
    return 'Unavailable' if value is None else f'INR {value.quantize(CENT,rounding=ROUND_HALF_UP):,.2f}'


def components(records):
    if not records:return {k:None for k in FIELDS}|dict(people=set(),cost_per_employee=None)
    people={r['employee_id'] for r in records}
    values={k:None if any(r[k] is None for r in records) else sum((r[k] for r in records),Decimal(0)) for k in FIELDS}
    return values|dict(people=people,cost_per_employee=values['employer']/len(people) if people and values['employer'] is not None else None)


def permissions(records,minimum=5):
    """A cent transfer between any two contributors preserves all three sums.

    Move the same cent in gross, net and employer cost; deductions and employer
    contributions stay fixed. Positive net amounts leave two feasible salary
    allocations for EVERY person. Employment and all historical count releases
    stay fixed. Monthly money is not assumed constant across different months.
    """
    if len({r['employee_id'] for r in records})<minimum:return False
    return all(all(isinstance(r[k],Decimal) and r[k].is_finite() and r[k]%CENT==0 for k in FIELDS)
        and r['employer']>=r['gross']>=r['net']>CENT for r in records)


def aggregate(cells,masks):
    selected=[r for cell in cells for r in cell]
    c=components(selected)
    state='AVAILABLE' if selected else 'NO_SOURCE_DATA'
    if selected and not all(masks):state='PRIVACY_RESTRICTED'
    if state!='AVAILABLE':
        c.update({k:None for k in (*FIELDS,'cost_per_employee')})
    return c|dict(status=state)


def load(con):
    records=rows(con,'''SELECT payroll_item_id,employee_id,employee_key,department_id,
        date_trunc('month',period_end_date)::DATE AS month,gross_pay AS gross,net_pay AS net,
        employer_cost AS employer FROM reporting.payroll_employee_attributed ORDER BY payroll_item_id''')
    if not records:deny('PQ09_NO_SOURCE_DATA')
    if (len({r['payroll_item_id'] for r in records})!=len(records) or
        con.execute('SELECT count(*) FROM reporting.payroll_unattributed').fetchone()[0] or
        len(records)!=con.execute('SELECT count(*) FROM reporting.fact_payroll').fetchone()[0]):
        deny('PQ09_INVALID_POPULATION')
    if con.execute('''SELECT count(*) FROM reporting.fact_payroll p LEFT JOIN reporting.dim_employee e USING(employee_key)
        WHERE e.employee_key IS NULL OR p.employee_id<>e.employee_id OR p.department_id<>e.department_id
        OR p.role_id<>e.role_id''').fetchone()[0]:deny('PQ09_INVALID_HISTORY')
    if con.execute('''SELECT count(*) FROM (SELECT employee_id,run_id FROM reporting.fact_payroll
        GROUP BY ALL HAVING count(*)<>1)''').fetchone()[0]:deny('PQ09_INVALID_POPULATION')
    if con.execute('''SELECT count(*) FROM reporting.fact_payroll WHERE
        gross_pay IS NULL OR net_pay IS NULL OR employer_cost IS NULL OR
        gross_pay<>earned_fixed_pay+overtime_pay+variable_pay OR
        net_pay<>gross_pay-total_deductions OR employer_cost<>gross_pay+pf_employer+esi_employer''').fetchone()[0]:
        deny('PQ09_INVALID_FINANCIAL_INPUT')
    indexed=defaultdict(list)
    for r in records:indexed[r['employee_id'],r['month']].append(r)
    for mid,field in zip(('M07','M08','M09'),FIELDS):
        governed=rows(con,f'SELECT * FROM reporting_metrics.{mid}')
        if {(r['employee_id'],r['month_start_date']) for r in governed}!=set(indexed):deny('PQ09_GOVERNED_MISMATCH')
        for r in governed:
            expected=components(indexed[r['employee_id'],r['month_start_date']])[field]
            if r['calculation_status']!='AVAILABLE' or r['value']!=expected or r['unattributed_rows'] or r['business_duplicate_rows']:
                deny('PQ09_GOVERNED_MISMATCH')
            for item in indexed[r['employee_id'],r['month_start_date']]:
                # Native feed currently has one valid run/person/month; do not
                # duplicate a governed employee-month sum on multiple items.
                if len(indexed[r['employee_id'],r['month_start_date']])!=1:deny('PQ09_UNSUPPORTED_MULTI_RUN_MONTH')
                item[field]=r['value']
    native=defaultdict(list)
    for r in records:native[r['department_id'],r['month']].append(r)
    governed=rows(con,'SELECT * FROM reporting_metrics.M10')
    if {(r['department_id'],r['month_start_date']) for r in governed}!=set(native):deny('PQ09_GOVERNED_MISMATCH')
    for r in governed:
        c=components(native[r['department_id'],r['month_start_date']])
        if (r['calculation_status']!='AVAILABLE' or r['numerator']!=c['employer'] or
            r['denominator']!=len(c['people']) or r['missing_input_rows'] or r['business_duplicate_rows']):deny('PQ09_GOVERNED_MISMATCH')
    return records


def load_roles(con, records):
    """Use the supplied historical surrogate key, never employee-ID history joins.

    Keep the original money-atom payload unchanged: it is already signed in
    retained history. Role metadata belongs to the separately proved refinement.
    """
    attributed=rows(con,'''SELECT p.payroll_item_id,e.role_id,r.role_title,
        e.employee_id,e.department_id,e.employee_key,
        least(p.period_end_date,coalesce(e.exit_date,p.period_end_date))
            BETWEEN e.valid_from AND e.valid_to AS effective
        FROM reporting.fact_payroll p
        JOIN reporting.dim_employee e ON p.employee_key=e.employee_key
        JOIN reporting.dim_role r ON e.role_id=r.role_id
        WHERE p.employee_id=e.employee_id AND p.department_id=e.department_id
          AND p.role_id=e.role_id AND r.department_id=e.department_id''')
    indexed={r['payroll_item_id']:r for r in attributed}
    if (len(attributed)!=len(indexed) or set(indexed)!={r['payroll_item_id'] for r in records}
        or any(not r['effective'] or not r['role_title'] for r in attributed)):
        deny('PQ09_INVALID_ROLE_HISTORY')
    return [r|dict(role_id=indexed[r['payroll_item_id']]['role_id'],
                   role_title=indexed[r['payroll_item_id']]['role_title']) for r in records]


ROLE_POOL='__POOLED_ROLES__'


def role_partition(records):
    """One stable role partition over ALL source months of a department group.

    Roles with an unsafe month enter a fixed pool. Absorb a safe role when
    necessary to protect the complementary pool in every nonempty month.
    Filters may select only unions of these same blocks, never replan a pool.
    """
    by_role=defaultdict(lambda:defaultdict(list))
    for r in records:by_role[r['role_id']][r['month']].append(r)
    pooled={role for role,months in by_role.items() if any(not permissions(v) for v in months.values())}
    def pool_safe():
        months=defaultdict(list)
        for role in pooled:
            for month,items in by_role[role].items():months[month]+=items
        return all(permissions(items) for items in months.values())
    for role in sorted(set(by_role)-pooled,key=lambda k:(sum(len(v) for v in by_role[k].values()),k)):
        if pool_safe():break
        pooled.add(role)
    return {role:ROLE_POOL if role in pooled else role for role in by_role}


def role_cells(records, partition):
    cells=defaultdict(list)
    for r in records:cells[partition[r['role_id']],r['month']].append(r)
    return cells
