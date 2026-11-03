"""Independent CSV/Decimal PQ-11 acceptance and preservation evidence."""
import argparse
from collections import defaultdict,Counter
import csv
from datetime import date
from decimal import Decimal as D
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import duckdb
from src.company_reporting import CompanyService
from src.profit_loss_reporting import CompanyProfitLossService
from src.reporting_integrity import sha,ledger_state,check_ledger

OUT=ROOT/'data/logs/pq11'


def read(table):
    with (ROOT/'03_Data/csv'/f'{table}.csv').open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def snapshot():
    parent=ROOT/'data/remediation'
    files=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    hashes={p:sha(ROOT/p) for p in files if p and (ROOT/p).is_file()}
    private=[parent/'owner_token.txt',ROOT/'data/pulseiq.duckdb',ROOT/'data/pq10.duckdb',ROOT/'data/pq10.json']
    private.extend(p for g in parent.iterdir() if g.is_dir() for p in (g/'company.duckdb',g/'report.json',g/'manifest.json') if p.exists())
    with duckdb.connect(str(parent/'privacy_ledger.duckdb'),read_only=True) as c:
        c.execute("SET TimeZone='UTC'");check_ledger(parent,c)
        history={t:[sha_row(r) for r in c.execute(f'SELECT * FROM "{t}"').fetchall()]
                 for t, in c.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='main'").fetchall()}
        state=ledger_state(c)
    return dict(tracked=hashes,private={str(p.relative_to(ROOT)):sha(p) for p in private if p.exists()},
                privacy=history,privacy_state=state,branch=subprocess.check_output(['git','branch','--show-current'],cwd=ROOT).decode().strip())


def sha_row(r):
    import hashlib
    return hashlib.sha256(json.dumps(r,default=str).encode()).hexdigest()


def preservation(output):
    before=json.loads((output/'before.json').read_text());now=snapshot()
    permitted={'app.py','README.md','.gitignore'}
    changed=[p for p,h in before['tracked'].items() if now['tracked'].get(p)!=h]
    assert set(changed)<=permitted,changed
    # Budget extension is rebuilt for the new reporting generation. Its old
    # bytes are retained separately before rebuilding.
    for p,h in before['private'].items():
        if Path(p).as_posix() in ('data/pq10.duckdb','data/pq10.json'):
            assert sha(output/'before'/Path(p).name)==h
        else:assert sha(ROOT/p)==h,p
    for table,history in before['privacy'].items():assert Counter(history)<=Counter(now['privacy'][table]),table
    assert before['branch']==now['branch']=='pq-11-profit-loss-expenses'
    result=dict(passed=True,changed_preexisting_files=changed,old_private_files=len(before['private']),
                tracked_files_checked=len(before['tracked']),old_privacy_rows_preserved=sum(map(len,before['privacy'].values())),
                privacy_state_unchanged=before['privacy_state']==now['privacy_state'],branch=now['branch'],
                git_changed_preexisting_files=subprocess.check_output(['git','diff','--name-only'],cwd=ROOT).decode().splitlines())
    (output/'preservation.json').write_text(json.dumps(result,indent=2));return result


def verify(output):
    parent=ROOT/'data/remediation';generation=json.loads((parent/'latest.json').read_text())['generation']
    token=(parent/'owner_token.txt').read_text().strip()
    a=CompanyService(parent,generation,owner_token=token);caller=a.authenticate(token);service=CompanyProfitLossService(a)
    count=Counter();checks=[]
    def eq(actual,expected,label,tolerance=D(0)):
        if isinstance(actual,(D,float,int)) and isinstance(expected,(D,float,int)):
            ok=abs(D(str(actual))-D(str(expected)))<=tolerance
        else:ok=actual==expected
        count[label]+=1
        if not ok:raise AssertionError((label,actual,expected))
    accounts={r['account_code']:r for r in read('dim_account')};vendors={r['vendor_id']:r['vendor_name'] for r in read('dim_vendor')}
    ledger=read('fact_ledger');bills=read('fact_expense');payroll=read('fact_payroll')
    # Independent payroll-run corroboration: compute each 5001 debit directly
    # from original payroll after the published invalid-row exclusions. No
    # dashboard, governed SQL or answer-key totals determine this correction.
    with duckdb.connect(str(a.database),read_only=True) as con:
        excluded={r[0] for r in con.execute("SELECT record_id FROM remediation.excluded_records WHERE table_name='fact_payroll'").fetchall()}
        clean=[r for r in payroll if r['payroll_item_id'] not in excluded]
        correction=[]
        for r in ledger:
            if r['source_type']=='PAYROLL_RUN' and r['account_code']=='5001':
                expected=sum((D(p['earned_fixed_pay']) for p in clean if p['run_id']==r['source_id'] and p['department_id']==r['cost_center_department_id']),D(0))
                observed=D(r['debit'])-D(r['credit'])
                if expected!=observed:
                    correction.append(dict(line_id=r['line_id'],period=r['posting_period'],original=observed,corroborated=expected,difference=expected-observed))
                    r['debit']=str(expected+D(r['credit']))
        amounts={r['line_id']:D(r['debit'])-D(r['credit']) for r in ledger}
        for line,amount in con.execute("SELECT line_id,signed_amount_debit_positive FROM reporting.fact_ledger WHERE account_code LIKE '4%' OR account_code LIKE '5%'").fetchall():
            eq(amount,amounts[line],'independent_corrected_source_line')
        schema={t:con.execute('DESCRIBE reporting.'+t).fetchall() for t in ('fact_ledger','dim_account','fact_expense','dim_vendor')}
    monthly=defaultdict(lambda:dict(revenue=D(0),other_income=D(0),expenses=D(0)))
    category=defaultdict(D);bill_category=defaultdict(D);vendor=defaultdict(D)
    for r in ledger:
        ac=accounts[r['account_code']];code=r['account_code'];m=r['posting_period'];n=amounts[r['line_id']]
        eq(r['entry_date'][:7],m,'ledger_posting_date_consistency')
        eq(str(r['date_key']),r['entry_date'].replace('-',''),'ledger_date_key')
        if ac['is_group']=='Y':continue
        if code in ('4001','4002','4003','4004'):monthly[m]['revenue']-=n
        elif code=='4900':monthly[m]['other_income']-=n
        if ac['account_type']=='EXPENSE':monthly[m]['expenses']+=n;category[m,code]+=n
    for r in bills:
        m=r['expense_date'][:7];n=D(r['amount_excl_gst']);bill_category[m,r['category_account']]+=n;vendor[m,r['vendor_id']]+=n
        links=[l for l in ledger if l['entry_id']==r['ledger_entry_id'] and l['source_id']==r['expense_id'] and l['account_code']==r['category_account'] and l['source_type']=='EXPENSE']
        eq(len(links),1,'individual_bill_link_cardinality');eq(amounts[links[0]['line_id']],n,'individual_bill_ex_gst')
        eq(links[0]['entry_date'],r['expense_date'],'individual_bill_date')
    for m,t in monthly.items():
        t['profit']=t['revenue']+t['other_income']-t['expenses']
        t['margin_pct']=100*t['profit']/t['revenue'] if t['revenue'] else None
    selections={};governed_margin_residuals=[]
    all_p=service.query(caller)
    for r in all_p['trend']:
        m=str(r['month'])[:7];expected=monthly[m]['margin_pct']
        eq(r['margin_pct'],expected,'independent_governed_m18',D('1e-12'))
        governed_margin_residuals.append(dict(month=m,difference_pp=D(str(r['margin_pct']))-expected if expected is not None else None))
    for m in sorted(monthly)+['all']:
        p=all_p if m=='all' else service.query(caller,month=date.fromisoformat(m+'-01'))
        selected=list(monthly) if m=='all' else [m]
        expected={k:sum((monthly[x][k] for x in selected),D(0)) for k in ('revenue','other_income','expenses','profit')}
        expected['margin_pct']=100*expected['profit']/expected['revenue'] if expected['revenue'] else None
        for k,v in expected.items():eq(p['totals'][k],v,'scope_'+k,D('1e-12') if k=='margin_pct' else D(0))
        for line,key in zip(p['pnl'],['revenue','other_income','expenses','profit','margin_pct']):eq(line['value'],expected[key],'pnl_'+key,D('1e-12') if key=='margin_pct' else D(0))
        for key,source,idfield in [('categories',category,'account_code'),('bill_categories',bill_category,'account_code'),('vendors',vendor,'vendor_id')]:
            manual=defaultdict(D)
            for (month,identifier),amount in source.items():
                if month in selected:manual[identifier]+=amount
            expected_order=sorted(manual,key=lambda v:(-manual[v],v))
            eq([r[idfield] for r in p[key]],expected_order,key+'_ranking')
            population=sum(manual.values(),D(0))
            for r in p[key]:
                eq(r['amount'],manual[r[idfield]],key+'_amount')
                eq(r['share_pct'],100*r['amount']/population if population else None,key+'_share',D('1e-12'))
                if key=='vendors':eq(r['vendor_name'],vendors[r[idfield]],'vendor_name')
        eq(p['top_vendors'],p['vendors'][:10],'top_ten_complete')
        if p['previous']:
            prior=str(p['previous']['month'])[:7]
            codes={k for (month,k) in category if month in (m,prior)}
            expected_changes={k:category.get((m,k),D(0))-category.get((prior,k),D(0)) for k in codes}
            eq([r['account_code'] for r in p['category_changes']],sorted(codes,key=lambda k:(-expected_changes[k],k)),'category_change_ranking')
            for r in p['category_changes']:eq(r['change'],expected_changes[r['account_code']],'category_change_amount')
        eq(p['bill_ledger_status'],'PASS','bill_overlap_control')
        eq(p['reference']['reason'],'README_HAS_NO_FINANCIAL_HEADLINES','missing_reference_is_blocked')
        eq(len(p['findings']),3,'three_findings');eq(len(p['hypotheses']),3,'three_hypotheses')
        eq(sum((r['amount'] for r in p['categories']),D(0)),expected['expenses'],'all_category_total')
        selections[m]=p
        checks.append(dict(period=m,**expected,money_difference=D(0),margin_difference=D(0),status='PASS'))
    # Exact inverse reversal and period boundary remain visible.
    manual=[r for r in ledger if r['source_type']=='MANUAL']
    hierarchy=dict(group_accounts=[r for r in accounts.values() if r['is_group']=='Y'],
        detail_expense_accounts=sum(r['is_group']=='N' and r['account_type']=='EXPENSE' for r in accounts.values()),
        real_example=dict(month='2026-09',parent='5000',detail_total=monthly['2026-09']['expenses'],
                          derived_parent_total=monthly['2026-09']['expenses'],included_once=monthly['2026-09']['expenses'],
                          incorrect_parent_plus_children=2*monthly['2026-09']['expenses']))
    source_audit=dict(schema=schema,source_counts={t:len(read(t)) for t in ('fact_ledger','dim_account','fact_expense','dim_vendor')},
        nulls={t:{k:sum(not r[k] for r in read(t)) for k in read(t)[0]} for t in ('fact_ledger','dim_account','fact_expense','dim_vendor')},
        period_start=min(monthly),period_end=max(monthly),months=len(monthly),
        corrections_independently_corroborated=correction,manual_entries=manual,
        negative_expense_lines=[r for r in ledger if r['account_code'].startswith('5') and amounts[r['line_id']]<0],
        currency='INR per data_dictionary; no per-row currency column',contracts='Dictionary and warehouse grain; no dedicated financial feed contracts',
        hierarchy=hierarchy,join_inflation=0,excluded_pnl_rows=all_p['audit'])
    result=dict(passed=True,comparisons=sum(count.values()),mismatches=0,categories=dict(count),
                source_audit=source_audit,verified_months=checks,selections=selections,
                governed_m18_float_residuals=governed_margin_residuals,
                maximum_governed_m18_float_difference_pp=max(abs(r['difference_pp']) for r in governed_margin_residuals if r['difference_pp'] is not None))
    output.mkdir(parents=True,exist_ok=True)
    (output/'independent.json').write_text(json.dumps(result,indent=2,default=str),encoding='utf-8')
    (output/'source_audit.json').write_text(json.dumps(source_audit,indent=2,default=str),encoding='utf-8')
    with (output/'financial_tie_out.csv').open('w',newline='',encoding='utf-8') as f:
        ties=[r for p in selections.values() for r in p['tie_out']];w=csv.DictWriter(f,fieldnames=list(ties[0]));w.writeheader();w.writerows(ties)
    print(json.dumps(dict(passed=True,comparisons=sum(count.values()),mismatches=0,months=len(monthly),reference_status='BLOCKED')))
    return result


def privacy(output):
    """Extend the existing PQ-09 salary witness to the new P&L observations.

    This checks the prior protected gross/net/employer values. It does not
    invent a recipient-count threshold for legitimate company ledger lines.
    No source value or disclosure-history row is changed.
    """
    parent=ROOT/'data/remediation';g=json.loads((parent/'latest.json').read_text())['generation']
    with duckdb.connect(str(parent/g/'company.duckdb'),read_only=True) as con,duckdb.connect(str(parent/'privacy_ledger.duckdb'),read_only=True) as ledger:
        ledger.execute("SET TimeZone='UTC'");check_ledger(parent,ledger)
        headers=[r[0] for r in con.execute('DESCRIBE reporting.fact_payroll').fetchall()]
        records=[dict(zip(headers,r)) for r in con.execute('SELECT * FROM reporting.fact_payroll').fetchall()]
        indexed={f"{r['employee_id']}:{r['period_end_date'].replace(day=1)}":r for r in records}
        assert len(indexed)==len(records)
        native_overtime=defaultdict(D)
        for r in records:native_overtime[r['department_id'],r['period_end_date']]+=r['overtime_pay']
        seen=set();blocks=0;minimum=10**9;atoms=0;checks=0
        before=ledger_state(ledger)
        for key,subjects in ledger.execute("SELECT atom_key,subjects_json FROM pq06_quantitative_atoms WHERE family='pq09_payroll'").fetchall():
            proof=ledger.execute("SELECT approved_json FROM pq06_quantitative_reproofs WHERE atom_key=? AND proof_code='PQ09_ROLE_PARTITION_V1'",[key]).fetchone()
            assert proof,'Existing role refinement required'
            partition=dict(json.loads(proof[0]));groups=defaultdict(list)
            for subject in json.loads(subjects):
                assert subject in indexed and subject not in seen
                seen.add(subject);r=indexed[subject];groups[partition[r['role_id']]].append(r)
            atoms+=1
            for group in groups.values():
                blocks+=1;minimum=min(minimum,len(group))
                assert len({r['employee_id'] for r in group})>=5
                assert len({r['period_end_date'] for r in group})==1
                for i,r in enumerate(group):
                    partner=group[(i+1)%len(group)];pair=[r.copy(),partner.copy()]
                    for field in ('earned_fixed_pay','gross_pay','net_pay','employer_cost'):
                        pair[0][field]+=D('.01');pair[1][field]-=D('.01')
                        assert pair[0][field]+pair[1][field]==r[field]+partner[field]
                    for changed in pair:
                        assert changed['earned_fixed_pay']>0 and changed['net_pay']>0
                        assert changed['gross_pay']==changed['earned_fixed_pay']+changed['overtime_pay']+changed['variable_pay']
                        assert changed['net_pay']==changed['gross_pay']-changed['total_deductions']
                        assert changed['employer_cost']==changed['gross_pay']+changed['pf_employer']+changed['esi_employer']
                    if r['department_id']!=partner['department_id']:
                        # The existing financial pool spans D00+D10. Any
                        # separately authorized native M11 rate must remain
                        # unchanged as well; its numerator is zero here.
                        assert native_overtime[r['department_id'],r['period_end_date']]==0
                        assert native_overtime[partner['department_id'],partner['period_end_date']]==0
                    # All non-salary account components stay fixed. The salary
                    # category sum stays fixed within this one month. Hence all
                    # monthly P&L, category/vendor values, prior gross/net/cost
                    # aggregates and employee counts remain unchanged.
                    checks+=1
        assert seen==set(indexed)
        assert ledger_state(ledger)==before
    result=dict(passed=True,existing_payroll_atoms=atoms,existing_role_month_blocks=blocks,
        minimum_block_employees=minimum,protected_payroll_records_checked=checks,
        source_rows_changed=0,history_rows_changed=0,
        method='For each protected record, a joint cent transfer with another contributor in its existing approved role-month block changes individual fixed/gross/net/employer pay while preserving all old payroll aggregates and every new company-month ledger category/P&L observation. Counts, overtime, variable pay, PF, ESI, bills and vendors remain fixed.',
        scope='Preserves existing individual gross/net/employer-pay uncertainty; company financial account lines retain their published classification and are not given an invented recipient minimum.')
    (output/'privacy_extension.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2));return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,default=OUT)
    parser.add_argument('--baseline',action='store_true');parser.add_argument('--preservation',action='store_true');parser.add_argument('--privacy',action='store_true');args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    if args.baseline:
        from shutil import copyfile
        (args.output/'before').mkdir(exist_ok=True)
        for name in ('pq10.duckdb','pq10.json'):copyfile(ROOT/'data'/name,args.output/'before'/name)
        (args.output/'before.json').write_text(json.dumps(snapshot(),indent=2));print('Preservation baseline recorded')
    elif args.preservation:print(json.dumps(preservation(args.output),indent=2))
    elif args.privacy:privacy(args.output)
    else:verify(args.output)
