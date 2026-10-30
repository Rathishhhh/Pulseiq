"""Exact PQ-10 variance and directional monthly target comparisons."""
from collections import Counter
from decimal import Decimal

KPIS={
 'attendance':dict(label='Attendance',metric='M13',field='attendance_rate_target',higher=True,amber=Decimal('1')),
 'overtime':dict(label='Overtime share',metric='M11',field='overtime_share_target_pct',higher=False,amber=Decimal('.1')),
 'attrition':dict(label='Monthly attrition',metric='M04',field='attrition_monthly_target_pct',higher=False,amber=Decimal('.1')),
 'tasks':dict(label='Task completion',metric='M22',field='task_completion_target_pct',higher=True,amber=Decimal('5')),
}


def variance(actual,budget):
    difference=actual-budget if actual is not None and budget is not None else None
    return dict(actual=actual,budget=budget,variance=difference,
        variance_pct=Decimal(100)*difference/budget if difference is not None and budget else None,
        budget_status='MISSING_BUDGET' if budget is None else 'ZERO_BUDGET' if budget==0 else 'AVAILABLE',
        classification='MISSING_INPUT' if difference is None else 'OVERSPEND' if difference>0 else 'UNDERSPEND' if difference<0 else 'ON_BUDGET')


def sum_complete(values):
    values=list(values)
    return sum(values,Decimal(0)) if values and all(v is not None for v in values) else None


def overtime_rate(cells,people,positive,expected_cells):
    allowed=(len(people)>=5 and (not positive or len(positive)>=5) and len(cells)==expected_cells
        and all(r['calculation_status']=='AVAILABLE' and r['numerator'] is not None and r['denominator'] is not None for r in cells))
    if not allowed:return None
    denominator=sum((r['denominator'] for r in cells),Decimal(0))
    return Decimal(100)*sum((r['numerator'] for r in cells),Decimal(0))/denominator if allowed and denominator else None


def light(actual,target,*,higher,amber):
    if amber<0:raise ValueError('Amber tolerance must be nonnegative')
    if target is None:return 'NO_TARGET'
    if actual is None:return 'NOT_EVALUATED'
    shortfall=target-actual if higher else actual-target
    return 'GREEN' if shortfall<=0 else 'AMBER' if shortfall<=amber else 'RED'


def rollup(rows):
    rows=list(rows)
    return variance(sum_complete(r['actual'] for r in rows),sum_complete(r['budget'] for r in rows))


def summarize(rows):
    counts=Counter(r['status'] for r in rows)
    evaluated=sum(counts[k] for k in ('GREEN','AMBER','RED'))
    return dict(met=counts['GREEN'],evaluated=evaluated,amber=counts['AMBER'],red=counts['RED'],
        no_target=counts['NO_TARGET'],not_evaluated=counts['NOT_EVALUATED'])


def recommendations(ranking,monthly=(),scorecard=()):
    result=[]
    for r in ranking:
        if r['variance'] is None or r['variance']<=0:continue
        pct='undefined against a zero budget' if r['variance_pct'] is None else f"{r['variance_pct']:.2f}%"
        cells=[x for x in monthly if x['key']==r.get('key') and x['variance'] is not None]
        worst=max(cells,key=lambda x:x['variance'],default=None)
        evidence=(f" {sum(x['variance']>0 for x in cells)} of {len(cells)} selected months are over budget; "
            f"the largest monthly gap is INR {worst['variance']:,.2f} in {worst['month']:%b %Y}." if worst else '')
        misses=[x for x in scorecard if x['key']==r.get('key') and x['status']=='RED']
        if misses:evidence+=f" {len(misses)} monthly KPI comparisons are red; protect delivery while investigating costs."
        result.append(dict(department=r['label'],overspend=r['variance'],variance_pct=r['variance_pct'],
            text=f"{r['label']}: investigate INR {r['variance']:,.2f} overspend ({pct}); employer cost INR {r['actual']:,.2f} against INR {r['budget']:,.2f}. "
            +evidence+' Finance and HR should reconcile the monthly payroll-to-plan bridge, starting with the largest monthly gap and separating staffing, pay mix and baseline timing. '
            'These are hypotheses, not established causes. Confirm approved vacancies and any freeze with the budget owner before changing the baseline. '
            'Agree an action owner and a monthly cost forecast; measure progress by the next two monthly INR variances against the unchanged source budget and any separately approved revision.'))
        if len(result)==2:break
    return result
