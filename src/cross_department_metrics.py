"""PQ-13 private SQL deployment, source invariants and authorized-only summaries."""
from decimal import Decimal
from pathlib import Path
from .reporting_remediation import rows
from .metric_governance import deny

SQL=Path(__file__).resolve().parents[1]/'sql/dashboard/cross_department.sql'
ADDITIVE=('employer_cost','gross_pay','overtime_cost','overtime_hours','leave_days','hires','exits')


def deploy(con):
    con.execute(SQL.read_text(encoding='utf-8'))


def validate(con):
    """Reject ambiguous input instead of repairing snapshots or multiplying joins."""
    checks={}
    def check(name,sql):
        n=con.execute(sql).fetchone()[0];checks[name]=n
        if n:deny('PQ13_'+name.upper())
    for table,key in [('dim_employee','employee_key'),('dim_department','department_id'),('dim_date','date_key'),
                      ('fact_headcount_monthly','department_id,month_start_date'),('fact_payroll','employee_id,run_id'),
                      ('fact_attendance_monthly','employee_id,period_end_date'),('fact_leave','leave_request_id')]:
        check(table+'_duplicate',f'SELECT count(*) FROM (SELECT {key} FROM reporting.{table} GROUP BY ALL HAVING count(*)<>1)')
    for table,day in [('fact_payroll','period_end_date'),('fact_attendance_monthly','period_end_date')]:
        check(table+'_history',f'''SELECT count(*) FROM reporting.{table} f LEFT JOIN reporting.dim_employee e USING(employee_key)
          WHERE e.employee_key IS NULL OR f.employee_id<>e.employee_id OR f.department_id<>e.department_id
          OR least(f.{day},coalesce(e.exit_date,f.{day})) NOT BETWEEN e.valid_from AND e.valid_to''')
        check(table+'_calendar',f'''SELECT count(*) FROM reporting.{table} f LEFT JOIN reporting.dim_date d USING(date_key)
          WHERE d.date IS NULL OR d.date<>f.{day} OR f.{day}<>last_day(f.{day})''')
    check('leave_history',"""SELECT count(*) FROM reporting.fact_leave l LEFT JOIN reporting.dim_employee e USING(employee_key)
      WHERE e.employee_key IS NULL OR l.employee_id<>e.employee_id OR l.start_date NOT BETWEEN e.valid_from AND e.valid_to
      OR l.start_date IS NULL OR l.end_date IS NULL OR l.end_date<l.start_date OR l.days IS NULL OR l.days<0""")
    check('headcount_calendar',"""SELECT count(*) FROM reporting.fact_headcount_monthly h LEFT JOIN reporting.dim_date d USING(date_key)
      WHERE d.date IS NULL OR d.date<>last_day(h.month_start_date) OR day(h.month_start_date)<>1""")
    check('headcount_balance',"""SELECT count(*) FROM reporting.fact_headcount_monthly WHERE headcount_end IS NULL
      OR headcount_start IS NULL OR hires IS NULL OR exits IS NULL OR headcount_end<0 OR headcount_start<0
      OR headcount_end<>headcount_start+hires-exits+transfers_in-transfers_out""")
    for view in ('headcount','payroll','attendance','leave','spine','department_month'):
        check(view+'_grain',f'SELECT count(*) FROM (SELECT department_id,month FROM pq13_{view} GROUP BY ALL HAVING count(*)<>1)')
    check('orphan_department','SELECT count(*) FROM pq13_department_month WHERE department_name IS NULL OR month IS NULL')
    for metric,field in [('M01','headcount_end'),('M02','hires'),('M03','exits'),('M04','attrition_pct')]:
        check(metric+'_alignment',f'''SELECT count(*) FROM pq13_department_month p JOIN reporting_metrics.{metric} m
          ON p.department_id=m.department_id AND p.month=m.month_start_date
          WHERE (p.{field} IS NULL)<>(m.value IS NULL) OR abs(p.{field}-m.value)>1e-9''')
    totals={}
    for view,fields in [('payroll',['employer_cost','gross_pay','overtime_cost']),('attendance',['overtime_hours']),('leave',['leave_days']),('headcount',['hires','exits'])]:
        for f in fields:
            a=con.execute(f'SELECT sum({f}) FROM pq13_{view}').fetchone()[0]
            b=con.execute(f'SELECT sum({f}) FROM pq13_department_month').fetchone()[0]
            if a!=b:deny('PQ13_JOIN_INFLATION')
            totals[f]=b
    coverage=rows(con,'''SELECT has_headcount,has_payroll,has_attendance,has_leave_requests,count(*) AS rows
      FROM pq13_department_month GROUP BY ALL ORDER BY ALL''')
    joins=[]
    for view in ('headcount','payroll','attendance','leave'):
        joins.append(dict(source=view,**rows(con,f'''SELECT count(*) AS spine_rows,count(v.department_id) AS matched,
          count(*)-count(v.department_id) AS unmatched FROM pq13_spine s LEFT JOIN pq13_{view} v USING(department_id,month)''')[0]))
    return dict(checks=checks,totals=totals,coverage=coverage,joins=joins,
                output_rows=con.execute('SELECT count(*) FROM pq13_department_month').fetchone()[0])


def complete_sum(records,field):
    values=[r[field] for r in records]
    return None if not values or any(v is None for v in values) else sum(values,Decimal(0))


def ratio(numerator,denominator,scale=1):
    return None if numerator is None or denominator is None or denominator==0 else Decimal(scale)*numerator/denominator


def summarize(records):
    """Period ratios weight monthly components; no summing or averaging rates."""
    out={f:complete_sum(records,f) for f in ADDITIVE}
    for f in ('headcount_start','headcount_end','paid_employees'):
        out[f+'_months']=complete_sum(records,f)
    out['leave_days_per_head']=ratio(out['leave_days'],out['headcount_end_months'])
    out['overtime_cost_per_paid_employee']=ratio(out['overtime_cost'],out['paid_employees_months'])
    out['attrition_pct']=(ratio(out['exits'],out['headcount_start_months'],100)
                          if all(r.get('attrition_pct') is not None for r in records) else None)
    return out


def findings(comparison):
    """Describe only released values; a lone observation cannot establish a rank."""
    result=[]
    def leaders(records,field):
        top=max(r[field] for r in records)
        return [r for r in records if r[field]==top]
    def context(records):
        withheld=len(comparison)-len(records)
        if not withheld:return ''
        return f" {withheld} selected {'comparison is' if withheld==1 else 'comparisons are'} protected or unavailable."
    cost=[r for r in comparison if r['employer_cost'] is not None]
    if cost:
        top=leaders(cost,'employer_cost');total=sum(r['employer_cost'] for r in cost)
        if len(cost)==1:
            result.append(f"{top[0]['label']} recorded selected employer cost of INR {top[0]['employer_cost']:,.2f}."+context(cost))
        elif len(top)==len(cost):
            result.append(f"All {len(cost)} released department cost comparisons are equal at INR {top[0]['employer_cost']:,.2f}; there is no cost ranking."+context(cost))
        elif len(top)>1:
            result.append(f"{', '.join(r['label'] for r in top)} share the highest released employer cost of INR {top[0]['employer_cost']:,.2f} each."+context(cost))
        else:
            result.append(f"Among {len(cost)} released comparisons, {top[0]['label']} has the highest selected employer cost: INR {top[0]['employer_cost']:,.2f}, {ratio(top[0]['employer_cost'],total,100):.2f}% of the displayed cost population."+context(cost))
    overtime=[r for r in comparison if r['overtime_cost_per_paid_employee'] is not None]
    if overtime:
        top=leaders(overtime,'overtime_cost_per_paid_employee');r=top[0]
        if len(overtime)==1:
            text=f"{r['label']} recorded overtime cost of INR {r['overtime_cost']:,.2f}, or INR {r['overtime_cost_per_paid_employee']:,.2f} per paid employee-month."
        elif len(top)==len(overtime):
            text=f"All {len(overtime)} released overtime intensity comparisons are equal at INR {r['overtime_cost_per_paid_employee']:,.2f} per paid employee-month; there is no intensity ranking."
        else:
            names=', '.join(r['label'] for r in top)
            text=f"Among {len(overtime)} released comparisons, {names} {'share' if len(top)>1 else 'has'} the highest overtime cost intensity: INR {r['overtime_cost_per_paid_employee']:,.2f} per paid employee-month."
        if r['overtime_cost_per_paid_employee']==0:text+=' Recorded zero overtime cost is genuine zero activity, not a protected value or evidence of exceptional performance.'
        result.append(text+context(overtime))
    elif comparison:
        result.append('Overtime cost intensity is protected or unavailable for every selected department; no zero value or ranking is inferred.')
    leave=[r for r in comparison if r['leave_days_per_head'] is not None]
    if leave:
        top=leaders(leave,'leave_days_per_head');r=top[0]
        if len(leave)==1:
            text=f"{r['label']} recorded {r['leave_days']:,.1f} approved request-start leave days, or {r['leave_days_per_head']:.3f} days per ending-headcount month."
        elif len(top)==len(leave):
            text=f"All {len(leave)} released leave intensity comparisons are equal at {r['leave_days_per_head']:.3f} days per ending-headcount month; there is no leave ranking."
        else:
            text=f"Among {len(leave)} released comparisons, {', '.join(r['label'] for r in top)} {'share' if len(top)>1 else 'has'} the highest approved request-start leave intensity: {r['leave_days_per_head']:.3f} days per ending-headcount month."
        result.append(text+context(leave))
    else:
        days=[r for r in comparison if r.get('leave_days') is not None]
        if len(days)==1:
            r=days[0]
            result.append(f"{r['label']} recorded {r['leave_days']:,.1f} approved request-start leave days. Its per-head intensity is protected or unavailable because a complete authorized ending-headcount denominator is not available; no substitute denominator is used.")
    rates=[r for r in comparison if r['attrition_pct'] is not None]
    if rates:
        if len(rates)==1:
            result.append(f"{rates[0]['label']} recorded attrition of {rates[0]['attrition_pct']:.2f}% exits per opening employee-month ({rates[0]['exits']:.0f} exits)."+context(rates))
        elif len({r['attrition_pct'] for r in rates})==1:
            result.append(f"All {len(rates)} fully authorized attrition comparisons are {rates[0]['attrition_pct']:.2f}% exits per opening employee-month. {len(comparison)-len(rates)} other comparisons are protected or missing; no difference among the released rates is observed.")
        else:
            top=leaders(rates,'attrition_pct')
            result.append(f"Among {len(rates)} released attrition comparisons, {', '.join(r['label'] for r in top)} {'share' if len(top)>1 else 'has'} the highest rate at {top[0]['attrition_pct']:.2f}% exits per opening employee-month."+context(rates))
    return result
