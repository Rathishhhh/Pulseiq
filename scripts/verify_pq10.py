"""Independent PQ-10 source arithmetic, governed-formula SQL and filter verification."""
import argparse,csv,json,sys
from collections import Counter
from datetime import date
from decimal import Decimal as D
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import duckdb
from src.company_reporting import CompanyService
from src.budget_reporting import CompanyBudgetService
from src.budget_metrics import KPIS
from src.reporting_integrity import sha,check_ledger


def read(name):
    with (ROOT/'03_Data/csv'/f'{name}.csv').open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def verify(output):
    output.mkdir(parents=True,exist_ok=True)
    parent=ROOT/'data/remediation';token=(parent/'owner_token.txt').read_text().strip()
    a=CompanyService(parent,json.loads((parent/'latest.json').read_text())['generation'],owner_token=token)
    caller=a.authenticate(token);service=CompanyBudgetService(a);meta=service.query(caller,catalog_only=True)
    budgets=read('budget_payroll_dept_month');targets={(r['department_id'],r['month']):r for r in read('kpi_targets')}
    original=read('fact_payroll');employees={r['employee_key']:r for r in read('dim_employee')};seen=set();pay=[];excluded=[]
    for r in original:
        key=r['employee_id'],r['run_id'];e=employees.get(r['employee_key'])
        if key in seen or not e or any(r[f]!=e[f] for f in ('employee_id','department_id','role_id')):excluded.append(r['payroll_item_id']);continue
        seen.add(key);pay.append(r)
    assert len(excluded)==4
    count=Counter();cases={};manual=[]
    def equal(actual,expected,kind,tolerance=D(0)):
        assert actual==expected or (actual is not None and expected is not None and abs(D(actual)-D(expected))<=tolerance),(kind,actual,expected)
        count[kind]+=1
    names=dict(meta['departments']);support=next(k for k,v in names.items() if v=='Customer Support')
    scenarios={'default':{},'all_18_months':dict(start=meta['months'][0],end=meta['months'][-1]),
        'single_month':dict(start=date(2026,9,1),end=date(2026,9,1)),
        'support_april2025':dict(start=date(2025,4,1),end=date(2025,4,1),departments=[support]),
        'two_departments':dict(start=date(2026,2,1),end=date(2026,3,1),departments=list(names)[:2]),
        'strict_targets':dict(start=date(2026,9,1),end=date(2026,9,1),amber_scale=D(0))}
    with duckdb.connect(str(a.database),read_only=True) as con:
        dep_names=dict(con.execute('select department_id,department_name from reporting.dim_department').fetchall())
        groups={k:{d for d,n in dep_names.items() if n in a._catalog[k]['keys']} for k in names}
        equal(set(excluded),{r[0] for r in con.execute("select record_id from remediation.excluded_records where table_name='fact_payroll'").fetchall()},'excluded_population')
        for case,selection in scenarios.items():
            p=service.query(caller,**selection)
            for r in p['monthly']:
                ids=groups[r['key']];m=str(r['month'])[:7]
                actual=sum((D(x['employer_cost']) for x in pay if x['department_id'] in ids and x['period_end_date'].startswith(m)),D(0))
                budget=sum((D(x['budget_payroll_cost']) for x in budgets if x['department_id'] in ids and x['month']==str(r['month'])),D(0))
                diff=actual-budget;pct=D(100)*diff/budget if budget else None
                for k,v in [('actual',actual),('budget',budget),('variance',diff),('variance_pct',pct)]:equal(r[k],v,'source_monthly_'+k)
                if case=='default':manual.append(dict(department=r['label'],month=str(r['month']),source_budget=budget,source_actual=actual,hand_variance=diff,hand_variance_pct=pct,dashboard_variance=r['variance'],difference=r['variance']-diff,status='PASS'))
            for r in p['comparison']:
                cells=[x for x in p['monthly'] if x['key']==r['key']]
                for k in ('actual','budget','variance'):equal(r[k],sum(x[k] for x in cells),'period_rollup_'+k)
                equal(r['variance_pct'],D(100)*r['variance']/r['budget'],'period_ratio')
            equal(p['totals']['actual'],sum(r['actual'] for r in p['comparison']),'company_rollup')
            for r in p['scorecard']:
                ids={r['source_department']} if r.get('source_department') else groups[r['key']];month=r['month'];k=r['kpi']
                configured=[targets.get((d,str(month)),{}).get(KPIS[k]['field']) for d in ids]
                target=D(configured[0]) if all(x and x==configured[0] for x in configured) else None
                if target is not None and k=='attendance':target*=100
                equal(r['target'],target,'source_target_units')
                actual=None
                if k=='attendance':
                    n,d=con.execute("select sum(present_days)+sum(half_days_unpaid)/2,sum(scheduled_days) from reporting.fact_attendance_monthly where department_id in(select unnest(?)) and date_trunc('month',period_end_date)=?",[sorted(ids),month]).fetchone()
                    actual=D(str(n))*100/D(d) if d else None
                elif k=='overtime':
                    n,d=con.execute("select sum(overtime_pay),sum(employer_cost) from reporting.fact_payroll where department_id in(select unnest(?)) and date_trunc('month',period_end_date)=?",[sorted(ids),month]).fetchone()
                    actual=100*n/d if d else None
                elif k=='attrition':
                    n,d=con.execute('select sum(exits),sum(headcount_start) from reporting.fact_headcount_monthly where department_id in(select unnest(?)) and month_start_date=?',[sorted(ids),month]).fetchone()
                    actual=D(100)*n/d if d else None
                else:
                    n,d=con.execute("select count(*) filter(where t.status='Done'),count(*) filter(where t.status<>'Cancelled') from reporting.fact_task t join reporting.dim_team g using(team_id) join reporting.dim_sprint s using(sprint_id) where g.department_id in(select unnest(?)) and date_trunc('month',s.end_date)=?",[sorted(ids),month]).fetchone()
                    actual=D(100)*n/d if d else None
                if r['actual'] is not None:equal(r['actual'],actual,'independent_'+k+'_formula',D('1e-12'))
                if target is None:expected='NO_TARGET'
                elif r['actual'] is None:expected='NOT_EVALUATED'
                else:
                    miss=(target-r['actual']) if k in ('attendance','tasks') else (r['actual']-target)
                    expected='GREEN' if miss<=0 else 'AMBER' if miss<=r['amber_pp'] else 'RED'
                equal(r['status'],expected,'independent_direction_boundary')
            # Pooled actuals remain visible without a fabricated pooled target.
            for r in p['pooled_actuals']:
                equal(r['target'],None,'no_invented_pooled_target')
                equal(r['status'],'NO_TARGET','pooled_actual_only_status')
                if r['actual'] is None:continue
                ids=sorted(groups[r['key']]);m=r['month']
                if r['kpi']=='attendance':
                    n,d=con.execute("select sum(present_days)+sum(half_days_unpaid)/2,sum(scheduled_days) from reporting.fact_attendance_monthly where department_id in(select unnest(?)) and date_trunc('month',period_end_date)=?",[ids,m]).fetchone()
                elif r['kpi']=='overtime':
                    n,d=con.execute("select sum(overtime_pay),sum(employer_cost) from reporting.fact_payroll where department_id in(select unnest(?)) and date_trunc('month',period_end_date)=?",[ids,m]).fetchone()
                else:
                    n,d=con.execute('select sum(exits),sum(headcount_start) from reporting.fact_headcount_monthly where department_id in(select unnest(?)) and month_start_date=?',[ids,m]).fetchone()
                equal(r['actual'],D(100)*D(str(n))/D(d),'retained_pooled_formula',D('1e-12'))
            cases[case]=p
        default=cases['default'];ids=set().union(*(groups[k] for k in default['selected']))
        records=[r for r in pay if r['department_id'] in ids and '2026-01'<=r['period_end_date'][:7]<='2026-09']
        totals={k:sum((D(r[f]) for r in records),D(0)) for k,f in [('gross','gross_pay'),('net','net_pay'),('employer','employer_cost')]}
        for k,v in [('gross','448695299.91'),('net','395522854.46'),('employer','454911413.80')]:equal(totals[k],D(v),'preserved_pq09_'+k)
        cpe=totals['employer']/len({r['employee_id'] for r in records});equal(cpe.quantize(D('.01')),D('951697.52'),'preserved_company_cpe')
        equal(default['totals']['actual'],totals['employer'],'pq09_exact_actual')
        equal(default['reconciliation']['pq09'],'MATCH','official_reference')
    positive=next(r for r in manual if r['hand_variance']>0)
    negative=next(r for r in manual if r['hand_variance']<0)
    third=next(r for r in manual if r['department']!=positive['department'] and r['department']!=negative['department'])
    chosen=[positive,negative,third]
    restricted=[dict(department=r['label'],month=str(r['month']),metric=r['metric'],actual_reason=r['reason'],target_reason=r['target_reason']) for r in default['scorecard'] if r['status'] in ('NO_TARGET','NOT_EVALUATED')]
    result=dict(passed=True,comparisons=sum(count.values()),mismatches=0,categories=dict(count),hand_calculations=chosen,
        source_audit=default['audit'],reconciliation=totals|dict(cost_per_employee=cpe),restrictions=restricted,
        recommendations=default['recommendations'],selections=cases)
    (output/'independent.json').write_text(json.dumps(result,default=str,indent=2))
    print(json.dumps(dict(passed=True,comparisons=sum(count.values()),mismatches=0,hand_calculations=chosen),default=str,indent=2))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,default=ROOT/'data/logs/pq10/numerical');args=parser.parse_args();verify(args.output)
