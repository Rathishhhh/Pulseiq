"""Independent source CSV/Decimal financial oracle and preservation for PQ-12."""
import argparse
from collections import defaultdict,Counter
import csv
from datetime import date
from decimal import Decimal as D
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import duckdb
from scripts.verify_pq11 import snapshot,read
from src.company_reporting import CompanyService
from src.receivables_reporting import CompanyReceivablesService
from src.reporting_integrity import sha,verify

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'data/logs/pq12';CUTOFF=date(2026,9,30)


def preservation():
    before=json.loads((OUT/'before.json').read_text());now=snapshot()
    changed=[p for p,h in before['tracked'].items() if now['tracked'].get(p)!=h]
    assert set(changed)<={'README.md','app.py'},changed
    for p,h in before['private'].items():
        target=OUT/'before'/Path(p).name if Path(p).as_posix() in ('data/pq10.duckdb','data/pq10.json') else ROOT/p
        assert sha(target)==h,p
    for t,history in before['privacy'].items():assert Counter(history)<=Counter(now['privacy'][t]),t
    assert before['branch']==now['branch']=='main'
    result=dict(passed=True,branch=now['branch'],tracked_files=len(before['tracked']),
        historical_private_files=len(before['private']),changed_preexisting_files=changed,
        retained_disclosure_rows=sum(map(len,before['privacy'].values())),
        current_disclosure_rows=sum(map(len,now['privacy'].values())),
        added_disclosure_rows=sum(map(len,now['privacy'].values()))-sum(map(len,before['privacy'].values())),
        disclosure_state_unchanged=now['privacy_state']==before['privacy_state'])
    (OUT/'preservation.json').write_text(json.dumps(result,indent=2));return result


def run():
    parent=ROOT/'data/remediation';g=json.loads((parent/'latest.json').read_text())['generation'];token=(parent/'owner_token.txt').read_text().strip()
    a=CompanyService(parent,g,owner_token=token);caller=a.authenticate(token);s=CompanyReceivablesService(a)
    invoices=read('fact_invoice');payments=read('fact_invoice_payment');clients=read('dim_client');ledger=read('fact_ledger');expenses=read('fact_expense')
    by=defaultdict(list)
    for p in payments:by[p['invoice_id']].append(p)
    checks=[]
    def eq(label,expected,actual,tolerance=D(0)):
        numeric=isinstance(expected,(D,int,float)) and isinstance(actual,(D,int,float))
        difference=D(str(actual))-D(str(expected)) if numeric else None
        ok=abs(difference)<=tolerance if numeric else actual==expected
        checks.append(dict(check=label,expected=expected,actual=actual,difference=difference,status='PASS' if ok else 'FAIL'))
        if not ok:raise AssertionError(checks[-1])
    expected={};corrections=[]
    for i in invoices:
        i=i.copy();inv=i['invoice_id'];pp=by[inv];paid=sum((D(p['amount']) for p in pp),D(0));total=D(i['total_amount'])
        if D(i['amount_paid'])!=paid or (i['status']!='CANCELLED' and total-D(i['amount_paid'])!=D(i['balance_due'])):
            assert i['status']=='PAID' and total==paid and i['last_payment_date']==max(p['payment_date'] for p in pp)
            corrections.append(dict(invoice_id=inv,source_amount_paid=i['amount_paid'],event_paid=paid,source_balance=i['balance_due'],corrected_balance=D(0)))
            i['amount_paid']=str(paid);i['balance_due']='0'
        i['balance']=D(i['balance_due']);i['age']=(CUTOFF-date.fromisoformat(i['due_date'])).days
        age=i['age'];i['bucket']='Not yet due / Current' if age<0 else '0–30 days' if age<=30 else '31–60 days' if age<=60 else '61–90 days' if age<=90 else '>90 days'
        i['days']=(date.fromisoformat(max(p['payment_date'] for p in pp))-date.fromisoformat(i['invoice_date'])).days if i['status']=='PAID' and paid==total and total>0 else None
        expected[inv]=i
    with duckdb.connect(str(a.database),read_only=True) as con:
        for inv,paid,bal in con.execute('SELECT invoice_id,amount_paid,balance_due FROM reporting.fact_invoice').fetchall():
            eq(inv+':paid',D(expected[inv]['amount_paid']),paid);eq(inv+':balance',expected[inv]['balance'],bal)
        payment_source={r['payment_id']:r for r in payments}
        for pid,inv,pday,amount in con.execute('SELECT payment_id,invoice_id,payment_date,amount FROM reporting.fact_invoice_payment').fetchall():
            source=payment_source[pid]
            eq(pid+':invoice',source['invoice_id'],inv);eq(pid+':date',source['payment_date'],pday.isoformat());eq(pid+':amount',D(source['amount']),amount)
        bank_source={r['line_id']:r for r in ledger if r['account_code'] in ('1001','1002')}
        for line,day,debit,credit in con.execute("SELECT line_id,entry_date,debit,credit FROM reporting.fact_ledger WHERE account_code IN ('1001','1002')").fetchall():
            source=bank_source[line]
            eq(line+':date',source['entry_date'],day.isoformat());eq(line+':debit',D(source['debit']),debit);eq(line+':credit',D(source['credit']),credit)
        schema={t:con.execute('DESCRIBE reporting.'+t).fetchall() for t in ('fact_invoice','fact_invoice_payment','dim_client','fact_ledger','dim_account','fact_expense')}
        source_counts={t:con.execute('SELECT (SELECT count(*) FROM dw.'+t+'),(SELECT count(*) FROM reporting.'+t+')').fetchone() for t in ('fact_invoice','fact_invoice_payment','dim_client')}
    cash=defaultdict(lambda:dict(cash_in=D(0),cash_out=D(0),interest=D(0),bank_movement=D(0)))
    for p in payments:cash[p['payment_date'][:7]]['cash_in']+=D(p['amount'])
    for l in ledger:
        if l['account_code'] not in ('1001','1002') or l['source_type']=='OPENING':continue
        n=D(l['debit'])-D(l['credit']);m=l['entry_date'][:7];cash[m]['bank_movement']+=n
        if n<0:cash[m]['cash_out']-=n
        if l['source_type']=='INTEREST':cash[m]['interest']+=n
    payload=s.query(caller);selections={'all':payload}
    for cid in [None]+[c['client_id'] for c in clients]:
        p=payload if cid is None else s.query(caller,client=cid)
        prefix=cid or 'all';items=[i for i in expected.values() if cid is None or i['client_id']==cid]
        opens=[i for i in items if i['status'] in ('SENT','OVERDUE','PARTIALLY_PAID')]
        eq(prefix+':open',sum((i['balance'] for i in opens),D(0)),p['totals']['open'])
        eq(prefix+':overdue',sum((i['balance'] for i in opens if i['age']>0),D(0)),p['totals']['overdue'])
        for b in p['ageing']:eq(prefix+':'+b['bucket'],sum((i['balance'] for i in opens if i['bucket']==b['bucket']),D(0)),b['amount'])
        settled=[i for i in items if i['days'] is not None]
        eq(prefix+':sample',len(settled),p['totals']['settled_count'])
        eq(prefix+':average_days',sum((D(i['days']) for i in settled),D(0))/len(settled) if settled else None,p['totals']['average_days'])
        eq(prefix+':priority_total',p['totals']['overdue'],sum((r['overdue_balance'] for r in p['priority']),D(0)))
        for b in p['behaviour']:
            subset=[i for i in settled if i['client_id']==b['client_id']]
            eq(prefix+':'+b['client_id']+':terms',sum((D((date.fromisoformat(i['due_date'])-date.fromisoformat(i['invoice_date'])).days) for i in subset),D(0))/len(subset) if subset else None,b['average_terms'])
        for r in p['cash']:
            m=str(r['month'])[:7]
            cin=sum((D(t['amount']) for t in payments if t['payment_date'].startswith(m) and (cid is None or expected[t['invoice_id']]['client_id']==cid)),D(0))
            eq(prefix+':'+m+':cash_in',cin,r['cash_in']);eq(prefix+':'+m+':cash_out',cash[m]['cash_out'],r['cash_out'])
            if cid is None:
                for k in ('interest','bank_movement'):eq(m+':'+k,cash[m][k],r[k])
                eq(m+':net',cash[m]['cash_in']-cash[m]['cash_out'],r['net'])
            else:eq(prefix+':no_client_net',None,r['net'])
        if cid in ('CL-001',payload['priority'][0]['client_id']):selections[cid]=p
    for m in payload['months']:
        p=s.query(caller,start=m,end=m);key=m.strftime('%Y-%m');selections[key]=p
        for k in ('cash_in','cash_out'):eq(key+':period_'+k,cash[key][k],p['totals'][k])
        eq(key+':fixed_snapshot',payload['totals']['open'],p['totals']['open'])
    result=dict(passed=True,comparisons=len(checks),mismatches=0,generation=g,checks=checks,selections=selections,
        source_schema=schema,source_counts=source_counts,source_invoice_corrections=corrections,
        source_date_ranges={t:[min(r[k] for r in data),max(r[k] for r in data)] for t,k,data in [('invoice','invoice_date',invoices),('payment','payment_date',payments),('ledger','entry_date',ledger)]},
        unique_counts=dict(invoices=len(expected),payment_ids=len({p['payment_id'] for p in payments}),payment_references=len({p['reference_no'] for p in payments}),clients=len(clients)),
        multi_payment_invoices=sum(len(pp)>1 for pp in by.values()),paid_expenses=sum(e['status']=='PAID' for e in expenses),
        reporting_quality=a.report['reporting_quality']['counts'],original_quality=a.report['original_quality']['counts'])
    OUT.mkdir(exist_ok=True,parents=True);(OUT/'independent.json').write_text(json.dumps(result,default=str,indent=2),encoding='utf-8')
    public=ROOT/'docs/evidence/pq12';public.mkdir(parents=True,exist_ok=True)
    (public/'verification.json').write_text(json.dumps(result,default=str,indent=2),encoding='utf-8')
    with (public/'financial_checks.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(checks[0]));writer.writeheader();writer.writerows(checks)
    print(json.dumps(dict(passed=True,comparisons=len(checks),mismatches=0,totals=payload['totals'],ageing=payload['ageing'],findings=payload['findings']),default=str,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--preservation',action='store_true');args=parser.parse_args()
    if args.preservation:print(json.dumps(preservation()))
    else:run()
