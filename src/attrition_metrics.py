"""PQ-07 inputs and exact M03/M04 components; no public employee-level payload."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal

from .metric_governance import deny
from .reporting_remediation import rows


def anniversary(day, years):
    try:
        return day.replace(year=day.year+years)
    except ValueError:  # Calendar-year anniversary of a leap-day hire.
        return day.replace(year=day.year+years,day=28)


TENURE=('Under 1 year','1–under 3 years','3–under 5 years','5 years or more')


def tenure_band(hire, exit_date):
    if hire is None or exit_date is None or exit_date<hire:
        deny('PQ07_INVALID_TENURE_HISTORY')
    for years,label in zip((1,3,5),TENURE):
        if exit_date<anniversary(hire,years):return label
    return TENURE[-1]


def year_block(month):
    """Fixed October–September reporting blocks, independent of UI filters."""
    year=month.year if month.month>=10 else month.year-1
    return date(year,10,1),date(year+1,9,1)


def inputs(con):
    events=rows(con,'''SELECT employee_id,department_id,hire_date,exit_date,
        date_trunc('month',exit_date)::DATE AS "month" FROM reporting.dim_employee
        WHERE exit_date IS NOT NULL AND exit_date BETWEEN valid_from AND valid_to''')
    if len({r['employee_id'] for r in events})!=len(events):deny('PQ07_AMBIGUOUS_EXIT_HISTORY')
    for r in events:
        r['tenure']=tenure_band(r['hire_date'],r['exit_date'])
        r['tenure_days']=(r['exit_date']-r['hire_date']).days
    opening=rows(con,'''SELECT h.department_id,h.month_start_date AS "month",e.employee_id
        FROM reporting.fact_headcount_monthly h JOIN reporting.dim_employee e
        ON e.department_id=h.department_id AND e.hire_date<h.month_start_date
        AND (e.exit_date IS NULL OR e.exit_date>=h.month_start_date)
        AND h.month_start_date-INTERVAL '1 day' BETWEEN e.valid_from AND e.valid_to''')
    if len({(r['department_id'],r['month'],r['employee_id']) for r in opening})!=len(opening):
        deny('PQ07_AMBIGUOUS_OPENING_HISTORY')
    native=rows(con,'''SELECT a.department_id,a.month_start_date AS "month",a.value exits,
        a.calculation_status exit_status,b.value rate,b.numerator,b.denominator,
        b.calculation_status rate_status,h.voluntary_exits voluntary
        FROM reporting_metrics.m03 a FULL JOIN reporting_metrics.m04 b
        USING(department_id,month_start_date)
        LEFT JOIN reporting.fact_headcount_monthly h USING(department_id,month_start_date)
        ORDER BY "month",department_id''')
    if not native:deny('PQ07_MISSING_METRICS')
    event_counts=Counter((r['department_id'],r['month']) for r in events)
    opening_counts=Counter((r['department_id'],r['month']) for r in opening)
    if len({(r['department_id'],r['month']) for r in native})!=len(native):deny('PQ07_DUPLICATE_METRIC_GRAIN')
    for r in native:
        key=r['department_id'],r['month']
        if (r['exit_status']!='AVAILABLE' or r['exits']!=r['numerator'] or
            r['exits']!=event_counts[key] or r['denominator']!=opening_counts[key]):
            deny('PQ07_GOVERNED_RECONCILIATION_FAILED')
        if r['voluntary'] is None or not 0<=r['voluntary']<=r['exits']:
            deny('PQ07_INVALID_EXIT_CATEGORIES')
        if r['denominator']:
            expected=Decimal(100)*r['numerator']/r['denominator']
            if r['rate_status']!='AVAILABLE' or abs(Decimal(str(r['rate']))-expected)>Decimal('1e-10'):
                deny('PQ07_GOVERNED_RECONCILIATION_FAILED')
        elif r['rate_status']!='ZERO_DENOMINATOR' or r['rate'] is not None:
            deny('PQ07_GOVERNED_RECONCILIATION_FAILED')
    keys={(r['department_id'],r['month']) for r in native}
    if any((r['department_id'],r['month']) not in keys for r in events):deny('PQ07_EXIT_OUTSIDE_METRIC_SCAFFOLD')
    return dict(events=events,opening=opening,native=native,
        identities={r[0] for r in con.execute('SELECT DISTINCT employee_id FROM reporting.dim_employee').fetchall()},
        department_names=dict(con.execute('SELECT department_id,department_name FROM reporting.dim_department').fetchall()),
        months=sorted({r['month'] for r in native}))


def select(data,start,end,department_ids):
    periods=data['months']
    if type(start) is not date or type(end) is not date or start not in periods or end not in periods or start>end:
        deny('INVALID_PERIOD')
    ids=set(department_ids)
    return {kind:[r for r in data[kind] if r['department_id'] in ids and start<=r['month']<=end]
            for kind in ('events','opening','native')}


def components(selected):
    return dict(exits=sum(r['exits'] for r in selected['native']),
        denominator=sum(r['denominator'] for r in selected['native']),
        voluntary=sum(r['voluntary'] for r in selected['native']))


def category_blocks(native,departments,minimum=5):
    """Disjoint, reproducible category blocks with a protected complement.

    The source gives aggregate voluntary counts, not individual exit reasons.
    Never assign those counts to invented employee identities. Both categories
    must retain >=k possible contributors; every filter must keep whole blocks.
    """
    counts={d:[0,0] for d in departments}
    for r in native:
        counts[r['department_id']][0]+=r['voluntary']
        counts[r['department_id']][1]+=r['exits']-r['voluntary']
    def safe(group):
        amounts=[sum(counts[d][i] for d in group) for i in (0,1)]
        return amounts==[0,0] or min(amounts)>=minimum
    nonempty={d for d,v in counts.items() if sum(v)}
    approved={d for d in nonempty if safe({d})}
    for d in sorted(approved,key=lambda d:(sum(counts[d]),d)):
        if safe(nonempty-approved):break
        approved.remove(d)
    if not safe(nonempty-approved):approved=set()
    blocks=[{d} for d in (set(departments)-nonempty)|approved]
    if nonempty-approved:blocks.append(nonempty-approved)
    return blocks,safe(set(departments))


def fraction(numerator,denominator):
    return None if not denominator else Decimal(100)*numerator/denominator
