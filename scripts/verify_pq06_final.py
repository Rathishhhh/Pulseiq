"""Privileged read-only SQL reconciliation of authenticated PQ-06 releases."""
import argparse
from datetime import date
from decimal import Decimal, localcontext
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import duckdb
from src.company_reporting import CompanyService
from src.attendance_reporting import CompanyAttendanceService
from src.attendance_charts import charts,fallback_observations,number,insights
from src.reporting_integrity import check_ledger


def verify(parent):
    parent=Path(parent)
    generation=json.loads((parent/'latest.json').read_text())['generation']
    token=(parent/'owner_token.txt').read_text().strip()
    authority=CompanyService(parent,generation,owner_token=token)
    service=CompanyAttendanceService(authority);caller=authority.authenticate(token)
    meta=service.query(caller,catalog_only=True)
    rawids={r[0] for r in duckdb.connect(str(authority.database),read_only=True).execute('SELECT department_id FROM reporting.dim_department').fetchall()}
    native={d for d,_ in meta['departments'] if not d.startswith('_PQ06_')}
    mapping={d:{d} if d in native else rawids-native for d,_ in meta['departments']}
    selections={
        'company_2026':{},
        'support_april_2025':dict(departments=['D06'],start=date(2025,4,1),end=date(2025,4,1)),
        'all_18_months':dict(start=meta['months'][0],end=meta['months'][-1]),
        'safe_overtime_groups':dict(departments=['D06','D07','D08','D09']),
        'february_march_2026':dict(start=date(2026,2,1),end=date(2026,3,1)),
        'engineering_latest':dict(departments=['D01'],start=date(2026,9,1),end=date(2026,9,1)),
        'engineering_january_august_2026':dict(departments=['D01'],start=date(2026,1,1),end=date(2026,8,1)),
    }
    comparisons=0;results={}
    with duckdb.connect(str(authority.database),read_only=True) as c,localcontext() as ctx:
        ctx.prec=80
        def expected(depts,first,last):
            raw=sorted(set().union(*(mapping[d] for d in depts)))
            p,h,s,l,ot=c.execute('''SELECT sum(present_days),sum(half_days_unpaid),sum(scheduled_days),
                sum(late_arrivals),sum(overtime_hours) FROM reporting.fact_attendance_monthly
                WHERE department_id IN (SELECT unnest(?)) AND date_trunc('month',period_end_date) BETWEEN ? AND ?''',[raw,first,last]).fetchone()
            leave=c.execute('''SELECT coalesce(sum(f.days),0) FROM reporting.fact_leave f
                JOIN reporting.dim_employee e USING(employee_key) WHERE f.status='Approved'
                AND e.department_id IN (SELECT unnest(?)) AND date_trunc('month',f.start_date) BETWEEN ? AND ?''',[raw,first,last]).fetchone()[0]
            return dict(attendance_rate=(p+h/2)/s,late_arrivals=l,late_rate=l/p,overtime_hours=ot,leave_days=leave)
        def compare(row,depts,first,last):
            nonlocal comparisons
            wanted=expected(depts,first,last)
            for field,value in wanted.items():
                if row[field] is not None:
                    assert abs(Decimal(row[field])-value)<Decimal('1e-25'),(field,row[field],value)
                    comparisons+=1
            for item in row['leave_by_type']:
                if item['days'] is None:continue
                types=([item['code']] if item['code']!='_OTHER_LEAVE_' else
                    [r[0] for r in c.execute("SELECT leave_type_code FROM reporting.dim_leave_type WHERE leave_type_code NOT IN ('CL','SL')").fetchall()])
                raw=sorted(set().union(*(mapping[d] for d in depts)))
                amount=c.execute('''SELECT coalesce(sum(f.days),0) FROM reporting.fact_leave f
                    JOIN reporting.dim_employee e USING(employee_key) WHERE f.status='Approved'
                    AND e.department_id IN (SELECT unnest(?)) AND f.leave_type_code IN (SELECT unnest(?))
                    AND date_trunc('month',f.start_date) BETWEEN ? AND ?''',[raw,types,first,last]).fetchone()[0]
                assert item['days']==amount
                comparisons+=1
        for name,selection in selections.items():
            product=service.query(caller,**selection)
            compare(product['totals'],product['selected_departments'],product['start'],product['end'])
            for row in product['monthly']:compare(row,product['selected_departments'],row['month'],row['month'])
            for row in product['departmental']:compare(row,[row['department_id']],product['start'],product['end'])
            for row in product['department_monthly']:compare(row,[row['department_id']],row['month'],row['month'])
            for row in product['calendar']['monthly']:
                actual=c.execute("SELECT count(*) FILTER(WHERE is_working_day='Y'),count(*) FILTER(WHERE is_holiday='Y') FROM reporting.dim_date WHERE date_trunc('month',date)=?",[row['month']]).fetchone()
                assert actual==(row['working_days'],row['holiday_count']);comparisons+=2
            figures=charts(product)
            assert len(figures)==8 and all(any(getattr(t,'text',None) is not None for t in fig.data) for _,_,fig in figures)
            assert figures[4][2].data[0].orientation=='h'
            rate_figure=figures[3][2]
            restricted_months=[r for r in product['monthly'] if r['late_rate'] is None
                and r['calculation_status']['late_rate'].startswith(('PRIVACY','QUANTITATIVE_PRIVACY'))]
            missing_months=[r for r in product['monthly'] if r['late_rate'] is None
                and r not in restricted_months]
            if restricted_months or missing_months:
                traces={trace.name:trace for trace in rate_figure.data}
                assert rate_figure.data[0].connectgaps is False
                assert 'Privacy restricted' in traces and 'Source / calculation unavailable' in traces
                assert list(traces['Privacy restricted'].x)==[r['month'] for r in restricted_months]
                assert list(traces['Source / calculation unavailable'].x)==[r['month'] for r in missing_months]
                assert rate_figure.layout.yaxis.tickformat=='.2%'
            fallback=fallback_observations(product)
            for key,row in fallback.items():
                if row is not None:
                    assert row['calculation_status'][key]=='AVAILABLE'
            results[name]=dict(totals=product['totals'],display=[number(product['totals'][f],k) for f,k in
                [('attendance_rate','ratio'),('late_arrivals','count'),('late_rate','ratio'),('overtime_hours','hours'),('leave_days','count')]],
                monthly=product['monthly'],departmental=product['departmental'],
                available_department_months={f:sum(r[f] is not None for r in product['department_monthly'])
                    for f in ['attendance_rate','late_arrivals','late_rate','overtime_hours','leave_days']},
                kpi_fallbacks={key:None if row is None else dict(
                    value=row[key],month=row['month'],department_id=row.get('department_id'),
                    department_label=row.get('label'),
                    formatted=number(row[key],'ratio' if key=='late_rate' else 'hours'),
                    selected_period_total_restricted=product['totals'][key] is None)
                    for key,row in fallback.items()},
                insights=insights(product),charts=[dict(title=t,explanation=n,traces=len(fig.data)) for t,n,fig in figures])
    assert results['support_april_2025']['display'][:4]==['95.2012%','51','5.5375%','239.0']
    assert results['company_2026']['display']==['93.9104%','4,918','Unavailable','Unavailable','3,855']
    assert results['company_2026']['kpi_fallbacks']['late_rate'] is not None
    assert results['company_2026']['kpi_fallbacks']['overtime_hours'] is not None
    assert results['company_2026']['kpi_fallbacks']['late_rate']['selected_period_total_restricted']
    assert results['company_2026']['kpi_fallbacks']['overtime_hours']['selected_period_total_restricted']
    assert results['company_2026']['kpi_fallbacks']['late_rate']['month']==date(2026,9,1)
    assert results['company_2026']['kpi_fallbacks']['late_rate']['value']==results['company_2026']['monthly'][-1]['late_rate']
    assert results['company_2026']['kpi_fallbacks']['late_rate']['formatted']=='7.1404%'
    assert results['company_2026']['kpi_fallbacks']['overtime_hours']['department_id'] is not None
    assert results['company_2026']['kpi_fallbacks']['overtime_hours']['selected_period_total_restricted']
    assert len(results['company_2026']['insights'])==3
    assert results['engineering_january_august_2026']['totals']['leave_days']==Decimal(1131)
    with duckdb.connect(str(parent/'privacy_ledger.duckdb'),read_only=True) as c:
        c.execute("SET TimeZone='UTC'")
        check_ledger(parent,c)
    return dict(status='PASS',generation=generation,comparisons=comparisons,mismatches=0,
                scope='Authenticated releases reconciled to independent SQL over original reporting facts; no restricted totals released',selections=results)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent',type=Path,default=ROOT/'data/remediation')
    parser.add_argument('--output',type=Path,default=ROOT/'data/logs/pq06_final/independent.json')
    args=parser.parse_args();report=verify(args.parent)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,default=str,indent=2),encoding='utf-8')
    summary={k:v for k,v in report.items() if k!='selections'}
    summary['company_2026_kpi_fallbacks']=report['selections']['company_2026']['kpi_fallbacks']
    summary['company_2026_insights']=report['selections']['company_2026']['insights']
    print(json.dumps(summary,default=str))
