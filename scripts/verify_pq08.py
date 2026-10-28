"""Independently reconcile authenticated PQ-08 outputs to preserved source CSVs."""
import argparse
import csv
from collections import Counter,defaultdict
from datetime import date
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import duckdb
from src.company_reporting import CompanyService
from src.productivity_reporting import CompanyProductivityService
from src.productivity_charts import findings,charts


def manual(records):
    """Separate source arithmetic: do not call the dashboard component function."""
    done=[r for r in records if r['status']=='Done']
    eligible=[r for r in records if r['status']!='Cancelled']
    days=sum((date.fromisoformat(r['completed_date'])-date.fromisoformat(r['started_date'])).days for r in done)
    on=sum(r['completed_date']<=r['due_date'] for r in done)
    return dict(velocity=sum(int(r['story_points']) for r in done),done=len(done),
        cycle_days=days,cycle=days/len(done) if done else None,
        on_time_done=on,on_time=100*on/len(done) if done else None,eligible=len(eligible),
        blocked=sum(r['status']=='Blocked' for r in eligible),reopened=sum(int(r['reopened_count'])>0 for r in eligible),
        overdue=sum(r['status'] not in ('Done','Cancelled') and r['due_date']<'2026-09-30' for r in records),
        cancelled=len(records)-len(eligible),assigned=len(records))


def verify(parent):
    parent=Path(parent);generation=json.loads((parent/'latest.json').read_text())['generation']
    token=(parent/'owner_token.txt').read_text().strip()
    authority=CompanyService(parent,generation,owner_token=token);caller=authority.authenticate(token)
    service=CompanyProductivityService(authority);meta=service.query(caller,catalog_only=True)
    with (ROOT/'03_Data/csv/fact_task.csv').open(encoding='utf-8-sig',newline='') as f:original=list(csv.DictReader(f))
    with duckdb.connect(str(authority.database),read_only=True) as con:
        accepted={r[0] for r in con.execute('SELECT task_id FROM reporting.fact_task').fetchall()}
        quarantined={r[0] for r in con.execute('SELECT task_id FROM quarantine.fact_task').fetchall()}
        assert accepted.isdisjoint(quarantined) and accepted|quarantined=={r['task_id'] for r in original}
        # Independent source rule, not merely trusting the warehouse membership.
        invalid={r['task_id'] for r in original if r['status']=='Done' and not r['completed_date'] or
            r['completed_date'] and r['started_date'] and r['completed_date']<r['started_date']}
        assert invalid==quarantined
    source=[r for r in original if r['task_id'] in accepted];comparisons=0;cases={}
    def compare(actual,records):
        nonlocal comparisons
        expected=manual(records)
        for k,value in expected.items():
            assert actual[k] is not None, (k,'unexpected restriction')
            assert abs(actual[k]-value)<1e-9,(k,actual[k],value)
            comparisons+=1
        return expected
    for t in meta['teams']:
        print('Checking '+t['team_name'],flush=True)
        p=service.query(caller,team=t['team_id'],sprints=[s['sprint_id'] for s in meta['sprints']])
        for row in p['trend']:
            compare(row,[r for r in source if r['team_id']==t['team_id'] and r['sprint_id']==row['sprint_id']])
        compare(p['totals'],[r for r in source if r['team_id']==t['team_id']])
    for name,kw in [('default',{}),('platform_sprint38',dict(team='T01',sprints=['SP-38'])),
                    ('payments_sprint38',dict(team='T02',sprints=['SP-38'])),
                    ('disjoint_sprints',dict(team='T02',sprints=['SP-38','SP-01']))]:
        p=service.query(caller,**kw);selected=set(p['selected_sprints'])
        expected=compare(p['totals'],[r for r in source if r['team_id']==p['selected_team'] and r['sprint_id'] in selected])
        for row in p['comparison']:
            want=manual([r for r in source if r['team_id']==row['team_id'] and r['sprint_id'] in selected])
            for k,value in want.items():
                if k=='velocity':continue
                assert row[k] is not None and abs(row[k]-value)<1e-9;comparisons+=1
        assert len(charts(p))==6 and len(findings(p))==3
        cases[name]=dict(selection=kw,manual=expected,totals=p['totals'],findings=findings(p),product=p)
    return dict(source_rows=len(original),accepted=len(source),quarantined=len(quarantined),teams=len(meta['teams']),
        sprints=len(meta['sprints']),native_cells=len({(r['team_id'],r['sprint_id']) for r in source}),
        comparisons=comparisons,selections=cases)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--parent',type=Path,default=ROOT/'data/remediation')
    parser.add_argument('--output',type=Path,default=ROOT/'data/logs/pq08/independent.json');args=parser.parse_args()
    evidence=verify(args.parent);args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(evidence,default=str,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in evidence.items() if k!='selections'}))
