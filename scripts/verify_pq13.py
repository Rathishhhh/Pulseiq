"""Independent Python/Decimal oracle, source SQL checks and preservation.

The independent phase never reads a validation vault or answer key. Detailed
private output stays under ignored data/logs, outside downloadable UI artifacts.
"""
import argparse
from collections import defaultdict,Counter
from datetime import date
from decimal import Decimal as D
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import duckdb
from src.company_reporting import CompanyService
from src.reporting_integrity import sha
from src.reporting_remediation import rows
from src.cross_department_metrics import deploy,validate,SQL
from src.cross_department_reporting import CompanyCrossDepartmentService
from scripts.verify_pq11 import snapshot,read

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'data/logs/pq13';PUBLIC=ROOT/'docs/evidence/pq13'


def authority():
    p=ROOT/'data/remediation';g=json.loads((p/'latest.json').read_text())['generation'];token=(p/'owner_token.txt').read_text().strip()
    a=CompanyService(p,g,owner_token=token);return a,a.authenticate(token)


def save(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(obj,default=str,indent=2),encoding='utf-8')


def independent():
    if (OUT/'pre_reference_seal.json').exists():
        raise FileExistsError('Initial independent evidence is sealed; preserve it and use a new evidence directory for a new audit.')
    a,c=authority();checks=[]
    def eq(key,field,expected,actual,tolerance=D('1e-9')):
        diff=D(str(actual))-D(str(expected)) if expected is not None and actual is not None else None
        ok=abs(diff)<=tolerance if diff is not None else actual==expected
        checks.append(dict(department_id=key[0],month=key[1],field=field,expected=expected,actual=actual,difference=diff,status='PASS' if ok else 'FAIL'))
    with duckdb.connect(str(a.database),read_only=True) as con:
        deploy(con);audit=validate(con)
        output=rows(con,'SELECT * FROM pq13_department_month ORDER BY department_id,month')
        # These reads do not use any PQ-13 aggregation SQL or helpers.
        hc=rows(con,'SELECT * FROM reporting.fact_headcount_monthly')
        pay=rows(con,'SELECT * FROM reporting.fact_payroll')
        att=rows(con,'SELECT * FROM reporting.fact_attendance_monthly')
        leave=rows(con,'SELECT * FROM reporting.fact_leave')
        employees={r['employee_key']:r for r in rows(con,'SELECT * FROM reporting.dim_employee')}
        excluded={r[0] for r in con.execute("SELECT record_id FROM remediation.excluded_records WHERE table_name='fact_payroll'").fetchall()}
        schema={t:con.execute('DESCRIBE reporting.'+t).fetchall() for t in ('fact_headcount_monthly','fact_payroll','fact_attendance_monthly','fact_leave')}
        corrections=rows(con,"SELECT table_name,action,rule,count(DISTINCT record_id) AS records,count(*) AS fields FROM remediation.events GROUP BY ALL ORDER BY ALL")
        # Representative direct source SQL, with all aggregations separate.
        manual=rows(con,'''SELECT h.department_id,h.month_start_date AS month,h.headcount_start,h.headcount_end,h.exits,
          (SELECT sum(p.employer_cost) FROM reporting.fact_payroll p WHERE p.department_id=h.department_id AND date_trunc('month',p.period_end_date)=h.month_start_date) AS employer_cost,
          (SELECT sum(p.overtime_pay) FROM reporting.fact_payroll p WHERE p.department_id=h.department_id AND date_trunc('month',p.period_end_date)=h.month_start_date) AS overtime_cost,
          (SELECT sum(a.overtime_hours) FROM reporting.fact_attendance_monthly a WHERE a.department_id=h.department_id AND date_trunc('month',a.period_end_date)=h.month_start_date) AS overtime_hours,
          (SELECT coalesce(sum(l.days),0) FROM reporting.fact_leave l JOIN reporting.dim_employee e USING(employee_key) WHERE e.department_id=h.department_id AND l.status='Approved' AND date_trunc('month',l.start_date)=h.month_start_date) AS leave_days
          FROM reporting.fact_headcount_monthly h WHERE (h.department_id,h.month_start_date) IN
           (('D01',DATE '2026-09-01'),('D06',DATE '2026-06-01'),('D04',DATE '2026-03-01'),('D00',DATE '2026-09-01'),('D10',DATE '2025-04-01'))''')
    hmap={(r['department_id'],r['month_start_date']):r for r in hc}
    pmap=defaultdict(list);amap=defaultdict(list);lmap=defaultdict(list)
    for r in pay:pmap[r['department_id'],r['period_end_date'].replace(day=1)].append(r)
    for r in att:amap[r['department_id'],r['period_end_date'].replace(day=1)].append(r)
    for r in leave:lmap[employees[r['employee_key']]['department_id'],r['start_date'].replace(day=1)].append(r)
    source_csv=defaultdict(lambda:defaultdict(D))
    for r in read('fact_payroll'):
        if r['payroll_item_id'] in excluded:continue
        for f in ('gross_pay','employer_cost','overtime_pay'):source_csv[r['department_id'],date.fromisoformat(r['period_end_date']).replace(day=1)][f]+=D(r[f])
    for r in output:
        k=(r['department_id'],r['month']);h=hmap.get(k);p=pmap[k];t=amap[k];ls=lmap[k]
        expected={f:h[f] if h else None for f in ('headcount_start','headcount_end','hires','exits','transfers_in','transfers_out')}
        for f,target in [('gross_pay','gross_pay'),('employer_cost','employer_cost'),('overtime_pay','overtime_cost'),('overtime_hours_paid','paid_overtime_hours')]:
            expected[target]=sum((v[f] for v in p),D(0)) if p and all(v[f] is not None for v in p) else None
        expected['paid_employees']=len({v['employee_id'] for v in p}) if p else None
        expected['overtime_hours']=sum((v['overtime_hours'] for v in t),D(0)) if t and all(v['overtime_hours'] is not None for v in t) else None
        approved=[v for v in ls if v['status']=='Approved']
        expected['leave_days']=sum((v['days'] for v in approved),D(0)) if ls or t else None
        expected['average_headcount']=D(h['headcount_start']+h['headcount_end'])/2 if h else None
        for num,den,target,scale in [('exits','headcount_start','attrition_pct',100),('leave_days','headcount_end','leave_days_per_head',1),('overtime_cost','paid_employees','overtime_cost_per_paid_employee',1),('overtime_hours','headcount_end','overtime_hours_per_head',1)]:
            n=expected[num];d=expected[den];expected[target]=D(scale)*n/d if n is not None and d else None
        for f,v in expected.items():eq(k,f,v,r[f])
        for f,target in [('gross_pay','gross_pay'),('employer_cost','employer_cost'),('overtime_pay','overtime_cost')]:
            if p:eq(k,'original_csv_'+f,source_csv[k][f],r[target],D(0))
    mapped={(r['department_id'],r['month']):r for r in output}
    for r in manual:
        for f,v in r.items():
            if f not in ('month','department_id'):eq((r['department_id'],r['month']),'manual_'+f,v,mapped[r['department_id'],r['month']][f])
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/'independent_checks.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(checks[0]));w.writeheader();w.writerows(checks)
    with (OUT/'private_department_month.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(output[0]));w.writeheader();w.writerows(output)
    result=dict(phase='INDEPENDENT_BEFORE_REFERENCE',reference_accessed=False,generation=a.generation.name,
       checks=len(checks),matches=sum(r['status']=='PASS' for r in checks),mismatches=sum(r['status']=='FAIL' for r in checks),
       departments=len({r['department_id'] for r in output}),months=len({r['month'] for r in output}),
       audit=audit,source_schema=schema,correction_history_summary=corrections,manual=manual,
       definitions_sha256=sha(SQL),checks_sha256=sha(OUT/'independent_checks.csv'),output_sha256=sha(OUT/'private_department_month.csv'))
    save(OUT/'independent.json',result)
    assert not result['mismatches'],result
    print(json.dumps({k:result[k] for k in ('checks','matches','mismatches','departments','months')},default=str))


def releases():
    a,c=authority();s=CompanyCrossDepartmentService(a)
    meta=s.query(c,catalog_only=True);options=meta['departments'];cases={}
    cases['default']=s.query(c)
    cases['range']=s.query(c,start=date(2026,1,1))
    cases['department']=s.query(c,departments=[next(k for k,n in options if n=='Engineering')])
    save(OUT/'authorized.json',cases)
    default=cases['default'];export=[r|dict(status=json.dumps(r['status'])) for r in default['monthly']]
    PUBLIC.mkdir(parents=True,exist_ok=True)
    with (PUBLIC/'department_comparison.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(export[0]));w.writeheader();w.writerows(export)
    save(PUBLIC/'authorized_summary.json',{k:dict(totals=p['totals'],findings=p['findings'],monthly_rows=len(p['monthly']),protected_cells=p['protected_cells'],reconciliation=p['reconciliation']) for k,p in cases.items()})
    print(json.dumps({k:dict(rows=len(p['monthly']),findings=len(p['findings']),totals=p['totals']) for k,p in cases.items()},default=str))


def preservation():
    before=json.loads((OUT/'before.json').read_text());now=snapshot()
    changed=[p for p,h in before['tracked'].items() if now['tracked'].get(p)!=h]
    assert set(changed)<={'app.py','README.md'},changed
    for p,h in before['private'].items():
        target=OUT/'before'/Path(p).name if Path(p).as_posix() in ('data/pq10.duckdb','data/pq10.json') else ROOT/p
        assert sha(target)==h,p
    for t,old in before['privacy'].items():assert Counter(old)<=Counter(now['privacy'][t]),t
    assert before['branch']==now['branch']=='task-13-cross-department-impact-view'
    assert not subprocess.check_output(['git','diff','--cached','--name-only'],cwd=ROOT).strip()
    save(PUBLIC/'preservation.json',dict(passed=True,branch=now['branch'],changed_existing_files=changed,
       tracked_files=len(before['tracked']),preserved_private_files=len(before['private']),
       old_disclosure_rows=sum(map(len,before['privacy'].values())),current_disclosure_rows=sum(map(len,now['privacy'].values())),
       staged_files=0))
    print('Preservation passed')


def manual():
    """Additional source SQL checks, including the highest combined-period rate.

    Detailed small source-department values remain host-only. The shareable
    certificate publishes checked fields and outcomes, not restricted numbers.
    """
    a,c=authority()
    with (OUT/'private_department_month.csv').open(newline='',encoding='utf-8') as f:initial=list(csv.DictReader(f))
    covered=[r for r in initial if r['has_payroll']=='True']
    high=max(covered,key=lambda r:D(r['attrition_pct'] or '0'))
    keys=[('D01','2026-09-01'),('D06','2026-06-01'),('D04','2026-03-01'),(high['department_id'],high['month']),('D00','2026-09-01'),('D01','2020-01-01')]
    checks=[];nulls={};sources={}
    with duckdb.connect(str(a.database),read_only=True) as con:
        for table in ('fact_headcount_monthly','fact_payroll','fact_attendance_monthly','fact_leave'):
            schema=con.execute('DESCRIBE reporting.'+table).fetchall()
            nulls[table]={f:con.execute('SELECT count(*) FROM reporting.'+table+' WHERE "'+f+'" IS NULL').fetchone()[0] for f,*_ in schema if not f.startswith('_')}
            sources[table]=dict(zip(('raw','warehouse','reporting'),con.execute(f'SELECT (SELECT count(*) FROM raw.{table}),(SELECT count(*) FROM dw.{table}),(SELECT count(*) FROM reporting.{table})').fetchone()))
        for dep,month in keys:
            h=rows(con,'SELECT headcount_start,headcount_end,hires,exits FROM reporting.fact_headcount_monthly WHERE department_id=? AND month_start_date=?',[dep,month])[0]
            p=rows(con,"SELECT sum(employer_cost) employer_cost,sum(gross_pay) gross_pay,sum(overtime_pay) overtime_cost,count(DISTINCT employee_id) paid_employees FROM reporting.fact_payroll WHERE department_id=? AND date_trunc('month',period_end_date)=?::DATE",[dep,month])[0]
            if not p['paid_employees']:p['paid_employees']=None
            t=con.execute("SELECT sum(overtime_hours) FROM reporting.fact_attendance_monthly WHERE department_id=? AND date_trunc('month',period_end_date)=?::DATE",[dep,month]).fetchone()[0]
            l=con.execute("SELECT sum(days) FROM reporting.fact_leave l JOIN reporting.dim_employee e USING(employee_key) WHERE e.department_id=? AND l.status='Approved' AND date_trunc('month',l.start_date)=?::DATE",[dep,month]).fetchone()[0]
            expected=h|p|dict(overtime_hours=t,leave_days=(l or D(0)) if p['paid_employees'] else None)
            expected['attrition_pct']=D(100)*h['exits']/h['headcount_start'] if h['headcount_start'] else None
            actual=next(r for r in initial if r['department_id']==dep and r['month']==month)
            for field,v in expected.items():
                av=D(actual[field]) if actual[field] else None
                ok=abs(D(v)-av)<=D('1e-9') if v is not None and av is not None else v==av
                checks.append(dict(department_id=dep,month=month,field=field,source=v,output=av,status='PASS' if ok else 'FAIL'))
    assert all(r['status']=='PASS' for r in checks)
    save(OUT/'manual_source_checks.json',checks)
    save(OUT/'source_audit.json',dict(counts=sources,null_counts=nulls))
    save(PUBLIC/'manual_verification.json',dict(checks=len(checks),matches=len(checks),mismatches=0,
       representative_keys=keys,scope='Normal, high cost, highest raw combined-period attrition, small group and headcount-only history. Restricted values retained host-only.',
       source_counts=sources,detail='data/logs/pq13/manual_source_checks.json',null_audit='data/logs/pq13/source_audit.json'))
    print('Manual source SQL checks passed:',len(checks))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['independent','releases','manual','preservation']);args=p.parse_args()
    globals()[args.phase]()
