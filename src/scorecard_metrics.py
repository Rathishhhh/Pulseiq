"""PQ-15 presentation arithmetic and explicit, source-bound target policies."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .budget_metrics import KPIS, summarize


KPI_SPECS = (
    ('M01', 'Headcount', 'count', None, 'pages/1_Workforce.py', 'Workforce & headcount',
     'Size the workforce against delivery needs and the funded hiring plan.'),
    ('M05', 'Rolling annual attrition', 'percent', False, 'pages/4_Attrition.py', 'Attrition Analytics',
     'Judge sustained retention pressure without overreacting to a noisy monthly exit rate.'),
    ('M13', 'Attendance', 'percent', True, 'pages/3_Attendance_and_leave.py', 'Attendance & leave trends',
     'Check whether available working capacity is keeping pace with scheduled days.'),
    ('M22', 'Task completion', 'percent', True, 'pages/5_Team_productivity.py', 'Team Productivity',
     'Identify delivery shortfalls in the supplied sample task board before adding capacity.'),
    ('M09', 'Employer payroll cost', 'INR', None, 'pages/6_Payroll.py', 'Payroll Cost & Reconciliation',
     'Track the full employment cost and compare it with the unchanged payroll budget baseline.'),
    ('M17', 'Net profit', 'INR', True, 'pages/8_Profit_and_loss.py', 'Profit & Loss and Expenses',
     'See whether booked income covers all recorded expenses, including interest income.'),
    ('M18', 'Operating margin', 'percent', True, 'pages/8_Profit_and_loss.py', 'Profit & Loss and Expenses',
     'Assess profitability relative to sales as company scale changes.'),
    ('M21', 'Overdue receivables', 'INR', False, 'pages/9_Receivables_and_cash_flow.py', 'Receivables & Cash Flow',
     'Prioritize collection exposure that can constrain cash availability.'),
)
SPECS = {r[0]: dict(zip(('metric', 'label', 'unit', 'higher', 'page', 'destination', 'purpose'), r))
         for r in KPI_SPECS}
TARGETS = {v['metric']: dict(field=v['field'], higher=v['higher']) for v in KPIS.values()}


def shift_month(month: date, offset: int) -> date:
    year, index = divmod(month.year * 12 + month.month - 1 + offset, 12)
    return date(year, index + 1, 1)


def decimal(value):
    if value is None:
        return None
    result = Decimal(str(value))
    return result if result.is_finite() else None


def classify(actual, target, *, higher, amber=None):
    """No implicit amber band: source only provides a target and direction.

    Explicit bands are accepted for a future documented policy and tested, but
    production callers pass None. Missing/invalid policy cannot imply success.
    """
    actual, target, amber = map(decimal, (actual, target, amber))
    if target is None:
        return 'NO_TARGET'
    if actual is None:
        return 'NOT_EVALUATED'
    if type(higher) is not bool or (amber is not None and amber < 0):
        return 'INVALID_POLICY'
    miss = target - actual if higher else actual - target
    return 'GREEN' if miss <= 0 else 'AMBER' if amber is not None and miss <= amber else 'RED'


def covered_rate_benchmark(components, targets):
    """Denominator-weighted target for exactly the represented rate population.

    Components are (department, denominator) at disjoint native cells. Return
    None unless every positive denominator has a finite source percent target.
    This derived benchmark never implies an approved company goal. Zero-weight
    populations need no imputed target; percentages are never averaged equally.
    """
    total, required = Decimal(0), Decimal(0)
    for department, weight in components:
        weight = decimal(weight)
        if weight is None or weight < 0:
            return None
        if not weight:
            continue
        target = decimal(targets.get(department))
        if target is None or not 0 <= target <= 100:
            return None
        total += weight
        required += weight * target
    return required / total if total else None


def performance_summary(items, *, title, metric, kind, scope):
    """Summarize already-authorized PQ-10 statuses, without new metric math."""
    items = list(items)
    if len({r['id'] for r in items}) != len(items):
        raise ValueError('Duplicate department reporting population')
    if any(r['status'] not in ('GREEN','RED','NO_TARGET','NOT_EVALUATED') or
           (r['status'] in ('GREEN','RED') and (r['actual'] is None or r['target'] is None)) for r in items):
        raise ValueError('Invalid authorized department status')
    counts = summarize(items)
    return dict(title=title, metric=metric, kind=kind, scope=scope, rows=items,
                achieved=counts['met'], missed=counts['red'],
                not_evaluated=len(items)-counts['met']-counts['red'],
                misses=[r for r in items if r['status']=='RED'])


def format_value(value, unit, *, signed=False):
    value = decimal(value)
    if value is None:
        return 'Unavailable'
    sign = '+' if signed and value > 0 else ''
    if unit == 'INR':
        return f"{sign}INR {value.quantize(Decimal('.01'), rounding=ROUND_HALF_UP):,}"
    if unit == 'count':
        return f'{sign}{value:,.0f}'
    return f'{sign}{value:.2f}' + ('%' if unit == 'percent' else ' days')


def trend(current, previous, unit, higher):
    current, previous = map(decimal, (current, previous))
    if current is None or previous is None:
        return dict(delta=None, relative_pct=None, interpretation='Not comparable',
                    text='MoM unavailable: no comparable authorized prior value')
    delta = current - previous
    relative = 100 * delta / abs(previous) if previous else None
    interpretation = ('Unchanged' if delta == 0 else 'Context dependent' if higher is None else
                      'Improved' if (delta > 0) == higher else 'Worsened')
    change = f'{delta:+.2f} pp' if unit == 'percent' else format_value(delta, unit, signed=True)
    return dict(delta=delta, relative_pct=relative, interpretation=interpretation,
                text=f'{change} MoM · {interpretation.lower()}')


def movements(cards):
    """Compare standardized rate movements separately from money and counts."""
    result = []
    for unit in ('percent', 'INR', 'count'):
        eligible = [c for c in cards if c['unit'] == unit and c['trend']['delta'] not in (None, 0)]
        if eligible:
            c = max(eligible, key=lambda c: abs(c['trend']['delta']))
            result.append(f"{c['label']}: {c['trend']['text']}.")
    return result or ['No comparable nonzero movements in the authorized KPIs.']
