"""Independent CSV/Decimal and direct SQL acceptance; no synthetic performance claims."""
import csv
import json
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal as D
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import duckdb
from src.company_reporting import CompanyService
from src.ai_signals_reporting import CompanyAISignalsService
from src.reporting_integrity import sha
from scripts.verify_pq11 import snapshot

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/evidence/pq14'


def read(name):
    with (ROOT/'03_Data/csv'/f'{name}.csv').open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def main():
    checks=[]
    def eq(label,actual,expected):
        assert actual==expected,(label,actual,expected)
        checks.append(dict(check=label,status='PASS',actual=actual,expected=expected))
    parent=ROOT/'data/remediation'
    generation=json.loads((parent/'latest.json').read_text())['generation']
    token=(parent/'owner_token.txt').read_text().strip()
    a=CompanyService(parent,generation,owner_token=token);caller=a.authenticate(token)
    service=CompanyAISignalsService(a);p=service.query(caller)
    source=read('fact_anomaly');predictions=read('fact_forecast');headcount=read('fact_headcount_monthly')
    flagged=[r for r in source if r['flagged']=='Y']
    eq('historical flagged count',p['flagged'],len(flagged))
    eq('supplied payroll exposure',p['exposure'],sum((D(r['money_at_risk']) for r in flagged if r['money_at_risk']),D(0)))
    eq('unpriced attendance flags',p['unpriced'],sum(not r['money_at_risk'] for r in flagged))
    grouped=defaultdict(list)
    for r in flagged:grouped[r['reason_code']].append(r)
    released=[]
    for r in p['anomalies']:
        if not r['key'].endswith(':OTHER'):
            original=grouped[r['key'].split(':')[1]]
            eq(r['label']+' count',r['count'],len(original))
            eq(r['label']+' exposure',r['exposure'],sum((D(t['money_at_risk']) for t in original),D(0)) if original[0]['money_at_risk'] else None)
        released.append(dict(type=r['label'],flags=r['count'],exposure=r['exposure']))
    amounts=[r['exposure'] for r in p['anomalies'] if r['exposure'] is not None]
    eq('numeric descending rank',amounts,sorted(amounts,reverse=True))
    cutoff=max(date.fromisoformat(r['month_start_date']) for r in headcount)
    eq('observed data cutoff',p['cutoff'],cutoff)
    actual_total=sum(int(r['headcount_end']) for r in headcount if r['month_start_date']==cutoff.isoformat())
    eq('latest authorized headcount',p['actuals'][-1]['value'],actual_total)
    with duckdb.connect(str(a.database),read_only=True) as con:
        schemas={t:[dict(name=r[0],type=r[1]) for r in con.execute('DESCRIBE '+t).fetchall()]
                 for t in ('reporting_history.fact_anomaly','reporting.fact_forecast','reporting.fact_headcount_monthly','reporting.fact_attrition_risk')}
        sql=con.execute('''SELECT count(*),count(*) FILTER(WHERE h.month_start_date IS NOT NULL)
            FROM reporting.fact_forecast f LEFT JOIN reporting.fact_headcount_monthly h
            ON h.department_id=f.department_id AND h.month_start_date=f.forecast_month
            WHERE f.metric='headcount_end' AND f.department_id<>'ALL' ''').fetchone()
        eq('direct SQL department forecasts',sql[0],60);eq('direct SQL matched actual months',sql[1],0)
        current=con.execute('SELECT count(*) FROM reporting.fact_anomaly').fetchone()[0]
        eq('current anomaly feed remains empty',current,0)
    meta=service.query(caller,catalog_only=True)
    all_series=[]
    for metric in meta['metrics']:
        m=service.query(caller,metric=metric,catalog_only=True)
        for scope,_ in m['scopes']:
            # Limit to forecast dates so the oracle does not add actual releases.
            q=service.query(caller,metric=metric,scope=scope,start=date(2026,10,1),end=date(2027,3,1))
            original=sorted([r for r in predictions if r['metric']==metric and r['department_id']==scope],key=lambda r:r['forecast_month'])
            eq(metric+' '+scope+' row count',len(q['errors']),len(original))
            for output,raw in zip(q['errors'],original):
                for field,column in [('forecast','forecast_value'),('lower','lower_80'),('upper','upper_80')]:
                    eq(raw['forecast_id']+' '+field,output[field],D(raw[column]))
                eq(raw['forecast_id']+' date',output['month'],date.fromisoformat(raw['forecast_month']))
                eq(raw['forecast_id']+' status',output['status'],'AWAITING_ACTUAL')
                eq(raw['forecast_id']+' errors unavailable',(output['actual'],output['signed_error'],output['absolute_error'],output['ape']),(None,None,None,None))
            all_series.append(dict(metric=metric,scope=scope,forecast_months=len(original),comparable_pairs=q['performance']['paired']))
    # Every selected ALL forecast also lacks actuals: compare exact dates against
    # source coverage, not the wall clock or fabricated historical backcasts.
    eq('all supplied forecasts after observed cutoff',sum(date.fromisoformat(r['forecast_month'])>cutoff for r in predictions),72)
    eq('current quality gate preserved',p['global_gate'],'BLOCK')
    for start,end in [(date(2026,10,1),date(2026,12,1)),(date(2027,1,1),date(2027,3,1))]:
        q=service.query(caller,start=start,end=end,categories=[])
        eq('independent date filter '+str(start),[r['month'] for r in q['errors']],sorted(date.fromisoformat(r['forecast_month']) for r in predictions if r['metric']=='headcount_end' and r['department_id']=='ALL' and start<=date.fromisoformat(r['forecast_month'])<=end))
        eq('empty category filter '+str(start),q['anomalies'],[])
    OUT.mkdir(parents=True,exist_ok=True)
    result=dict(status='PASS',comparisons=len(checks),mismatches=0,generation=generation,
                source_rows=dict(anomalies=len(source),forecasts=len(predictions),raw_risk=len(read('fact_attrition_risk'))),
                source_schemas=schemas,observed_cutoff=cutoff,anomaly_groups=released,forecast_series=all_series,
                exact_exposure=p['exposure'],paired_actual_periods=0,
                limitation='No eligible known-month forecast errors; three-period arithmetic tests use labelled test fixtures only.',checks=checks)
    (OUT/'verification.json').write_text(json.dumps(result,default=str,indent=2),encoding='utf-8')
    with (OUT/'forecast_errors.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(p['errors'][0]));w.writeheader();w.writerows(p['errors'])
    (ROOT/'data/logs/pq14/product.json').write_text(json.dumps(p,default=str,indent=2),encoding='utf-8')
    before=json.loads((ROOT/'data/logs/pq14/before.json').read_text());now=snapshot()
    changed=[path for path,h in before['tracked'].items() if now['tracked'].get(path)!=h]
    assert set(changed)<={'app.py','README.md'},changed
    assert before['branch']==now['branch']=='task-14-ai-signals-dashboard'
    for path,h in before['private'].items():
        if Path(path).as_posix() in ('data/pq10.duckdb','data/pq10.json'):
            assert sha(ROOT/'data/logs/pq14/before'/Path(path).name)==h
        else:
            assert now['private'].get(path)==h,path
    assert all(Counter(values)<=Counter(now['privacy'][table]) for table,values in before['privacy'].items())
    preservation=dict(status='PASS',changed_existing_files=changed,branch=now['branch'],
                      tracked_files_checked=len(before['tracked']),protected_private_files=len(before['private']),
                      historical_privacy_rows_preserved=sum(map(len,before['privacy'].values())),git_writes_performed=False)
    (OUT/'preservation.json').write_text(json.dumps(preservation,indent=2),encoding='utf-8')
    print(json.dumps(dict(status='PASS',comparisons=len(checks),mismatches=0,exposure=str(p['exposure']),paired_actual_periods=0)))


if __name__=='__main__':main()
