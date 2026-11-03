"""Read-only workbook-to-reporting audit of the existing June payroll correction.

Reads only the permitted account, ledger, payroll, expense and vendor worksheets.
Does not call the correction implementation or modify a reporting generation.
"""
import argparse
from collections import Counter,defaultdict
import csv
from datetime import date,datetime
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

import duckdb
from openpyxl import load_workbook

ROOT=Path(__file__).resolve().parents[1]
ZERO=D(0)
COMPONENTS={'5001':('earned_fixed_pay',),'5002':('overtime_pay',),'5003':('variable_pay',),
            '5004':('pf_employer',),'5005':('esi_employer',),'2100':('net_pay',),
            '2110':('pf_employee','pf_employer'),'2120':('esi_employee','esi_employer'),
            '2130':('tds',),'2140':('professional_tax',),'1300':('other_deductions',)}


def money(value):
    return D(str(value)) if value is not None else ZERO


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def records(con,sql,args=()):
    cur=con.execute(sql,args);keys=[x[0] for x in cur.description]
    return [dict(zip(keys,r)) for r in cur.fetchall()]


def totals(ledger,accounts):
    result=defaultdict(lambda:dict(revenue=ZERO,other_income=ZERO,expenses=ZERO,profit=ZERO))
    for r in ledger:
        a=accounts[str(r['account_code'])]
        if a['is_group']!='N':continue
        n=money(r['debit'])-money(r['credit']);t=result[r['posting_period']];code=str(r['account_code'])
        if code in ('4001','4002','4003','4004'):t['revenue']-=n
        if code=='4900':t['other_income']-=n
        if a['account_type']=='EXPENSE':t['expenses']+=n
        if a['account_type'] in ('INCOME','EXPENSE'):t['profit']-=n
    for t in result.values():t['margin_pct']=100*t['profit']/t['revenue'] if t['revenue'] else None
    return dict(result)


def all_period(monthly):
    t={k:sum((r[k] for r in monthly.values()),ZERO) for k in ('revenue','other_income','expenses','profit')}
    return t|dict(margin_pct=100*t['profit']/t['revenue'] if t['revenue'] else None)


def audit(output):
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    parent=ROOT/'data/remediation';generation=json.loads((parent/'latest.json').read_text())['generation']
    previous=json.loads((ROOT/'data/logs/pq11/before/pq10.json').read_text())['payload']['source_generation']
    current=parent/generation;prior=parent/previous
    paths=[ROOT/'03_Data/PulseIQ_Dataset.xlsx',*sorted((ROOT/'03_Data/csv').glob('*.csv')),
        ROOT/'data/pulseiq.duckdb',ROOT/'app.py',ROOT/'README.md',
        *sorted((ROOT/'src').glob('*.py')),*sorted((ROOT/'sql').rglob('*.sql')),
        *sorted((ROOT/'pages').glob('*.py')),*sorted((ROOT/'tests').glob('*.py')),
        *(folder/name for folder in (current,prior) for name in ('company.duckdb','report.json','manifest.json')),
        *(parent/name for name in ('owner_token.txt','host_key.bin','latest.json','privacy_ledger.duckdb','privacy_receipt.json'))]
    before={str(p.relative_to(ROOT)):sha(p) for p in paths}
    book=load_workbook(ROOT/'03_Data/PulseIQ_Dataset.xlsx',read_only=True,data_only=True)
    try:
        sheets={}
        for table in ('dim_account','fact_ledger','fact_payroll','fact_expense','dim_vendor'):
            values=iter(book[table].values);headers=next(values)
            sheets[table]=[dict(zip(headers,r)) for r in values]
    finally:book.close()
    accounts={str(r['account_code']):r for r in sheets['dim_account']}
    original=sheets['fact_ledger'];raw=totals(original,accounts)
    assert len(original)==len({r['line_id'] for r in original})
    comparisons=[];component_checks=[];vendor_checks=[]
    report=json.loads((current/'report.json').read_text())
    with duckdb.connect(str(current/'company.duckdb'),read_only=True) as con:
        con.execute("SET TimeZone='UTC'")
        warehouse=records(con,'SELECT * FROM dw.fact_ledger ORDER BY line_id')
        cleaned=records(con,'SELECT * FROM reporting.fact_ledger ORDER BY line_id')
        assert len(original)==len(warehouse)==len(cleaned)==6784
        original_by_id={r['line_id']:r for r in original};clean_by_id={r['line_id']:r for r in cleaned}
        changes=[]
        for r in warehouse:
            src=original_by_id[r['line_id']];valid=clean_by_id[r['line_id']]
            for field in ('debit','credit','signed_amount_debit_positive'):
                assert money(src[field])==r[field],(r['line_id'],field,'Workbook versus DW')
                if r[field]!=valid[field]:changes.append(dict(line_id=r['line_id'],field=field,original=r[field],validated=valid[field]))
            for field in ('account_code','posting_period','entry_id','source_type','source_id'):
                assert str(src[field])==r[field]==valid[field],(r['line_id'],field)
        expected_changes={('JL-005614','debit'),('JL-005614','signed_amount_debit_positive'),
                          ('JL-005643','credit'),('JL-005643','signed_amount_debit_positive')}
        assert {(r['line_id'],r['field']) for r in changes}==expected_changes
        for schema in ('dw','reporting'):
            dimension=records(con,f'SELECT * FROM {schema}.dim_account')
            assert len(dimension)==len(accounts)==47
            for a in dimension:
                for key in ('account_name','account_type','normal_balance','is_group','statement'):
                    assert a[key]==accounts[a['account_code']][key]
        validated=totals(cleaned,accounts);dw_totals=totals(warehouse,accounts)
        assert raw==dw_totals
        for m in sorted(raw):
            r=raw[m];v=validated[m]
            for namespace,expected in [('metrics',r),('reporting_metrics',v)]:
                start=date.fromisoformat(m+'-01')
                rev=con.execute(f'SELECT sum(value) FROM {namespace}.m16 WHERE month_start_date=?',[start]).fetchone()[0]
                profit=con.execute(f'SELECT value FROM {namespace}.m17 WHERE month_start_date=?',[start]).fetchone()[0]
                margin=con.execute(f'SELECT value FROM {namespace}.m18 WHERE month_start_date=?',[start]).fetchone()[0]
                assert rev==expected['revenue'] and profit==expected['profit']
                assert abs(D(str(margin))-expected['margin_pct'])<D('1e-12')
            delta={k:v[k]-r[k] for k in ('revenue','other_income','expenses','profit')}
            if m=='2026-06':assert delta==dict(revenue=ZERO,other_income=ZERO,expenses=D('-18450'),profit=D('18450'))
            else:assert all(x==0 for x in delta.values())
            comparisons.append(dict(period=m,original=r,validated=v,difference=delta,status='PASS'))
        payroll=[r for r in sheets['fact_payroll'] if r['run_id']=='PR-2026-06']
        assert len(payroll)==len({r['employee_id'] for r in payroll})==421
        for r in payroll:
            for lhs,parts,sign in [('gross_pay',('earned_fixed_pay','overtime_pay','variable_pay'),1),
                                   ('net_pay',('gross_pay','total_deductions'),-1),
                                   ('employer_cost',('gross_pay','pf_employer','esi_employer'),1)]:
                rhs=money(r[parts[0]])+sign*sum((money(r[x]) for x in parts[1:]),ZERO)
                assert abs(money(r[lhs])-rhs)<=D('.01')
        journal=[r for r in original if r['entry_id']=='JE-002094']
        assert {r['source_type'] for r in journal}=={'PAYROLL_RUN'}
        assert {r['source_id'] for r in journal}=={'PR-2026-06'}
        for code,fields in COMPONENTS.items():
            depts={r['cost_center_department_id'] for r in journal if str(r['account_code'])==code} if code.startswith('5') else {None}
            for dept in sorted(depts,key=str):
                lines=[r for r in journal if str(r['account_code'])==code and (not code.startswith('5') or r['cost_center_department_id']==dept)]
                people=[r for r in payroll if not code.startswith('5') or r['department_id']==dept]
                expected=sum((sum((money(r[f]) for f in fields),ZERO) for r in people),ZERO)
                observed=sum(((money(r['debit'])-money(r['credit']))*(1 if code.startswith('5') else -1) for r in lines),ZERO)
                actual=sum(((clean_by_id[r['line_id']]['debit']-clean_by_id[r['line_id']]['credit'])*(1 if code.startswith('5') else -1) for r in lines),ZERO)
                assert actual==expected
                component_checks.append(dict(account_code=code,department=dept,component='+'.join(fields),
                    source_payroll_rows=len(people),ledger_lines=[r['line_id'] for r in lines],
                    workbook_posting=observed,payroll_expected=expected,validated_posting=actual,original_difference=observed-expected))
        exceptions=[r for r in component_checks if r['original_difference']!=0]
        assert len(exceptions)==2 and {r['account_code'] for r in exceptions}=={'5001','2100'}
        assert all(r['original_difference']==D(18450) for r in exceptions)
        ledger_exclusions=con.execute("SELECT count(*) FROM remediation.excluded_records WHERE table_name='fact_ledger'").fetchone()[0]
        june_exclusions=con.execute("SELECT count(*) FROM remediation.excluded_records WHERE table_name='fact_payroll' AND record_id IN (SELECT payroll_item_id FROM dw.fact_payroll WHERE run_id='PR-2026-06')").fetchone()[0]
        assert ledger_exclusions==june_exclusions==0
        events=records(con,"SELECT * FROM remediation.events WHERE table_name='fact_ledger' ORDER BY record_id")
        assert len(events)==2 and all(r['rule']=='PAYROLL_RUN_COMPONENT_CORROBORATION' and r['action']=='CORRECTED' for r in events)
        balances={}
        for schema in ('dw','reporting'):
            entries=con.execute(f'SELECT entry_id,sum(debit),sum(credit),sum(debit-credit) FROM {schema}.fact_ledger GROUP BY 1').fetchall()
            assert all(abs(r[3])<=D('.005') for r in entries)
            balances[schema]=dict(journal_entries=len(entries),unbalanced_entries=0,
                affected_journal=next(dict(entry_id=r[0],debits=r[1],credits=r[2],difference=r[3]) for r in entries if r[0]=='JE-002094'))
        payroll_controls=records(con,"""SELECT p.month,p.cost,l.amount AS ledger_payroll,p.cost-l.amount AS difference FROM
            (SELECT strftime(period_end_date,'%Y-%m') AS month,sum(employer_cost) AS cost FROM reporting.fact_payroll GROUP BY 1) p
            JOIN (SELECT posting_period AS month,sum(debit-credit) AS amount FROM reporting.fact_ledger
                  WHERE account_code IN ('5001','5002','5003','5004','5005') GROUP BY 1) l USING(month) ORDER BY 1""")
        assert len(payroll_controls)==18 and all(r['difference']==0 for r in payroll_controls)
        indexed=defaultdict(list)
        for r in cleaned:indexed[r['entry_id'],r['account_code'],r['source_id'],r['source_type']].append(r)
        bills=sheets['fact_expense'];assert len(bills)==len({r['expense_id'] for r in bills})==501
        for r in bills:
            matches=indexed[r['ledger_entry_id'],str(r['category_account']),r['expense_id'],'EXPENSE']
            assert len(matches)==1
            line=matches[0];amount=money(r['amount_excl_gst']);bill_date=r['expense_date']
            if isinstance(bill_date,datetime):bill_date=bill_date.date()
            assert line['debit']-line['credit']==amount and line['entry_date']==bill_date
            vendor_checks.append(dict(expense_id=r['expense_id'],ledger_line=line['line_id'],amount=amount,difference=ZERO))
        assert sum(r['amount'] for r in vendor_checks)==D('168245930')
        vendors=sheets['dim_vendor'];assert len(vendors)==len({r['vendor_id'] for r in vendors})==30
        assert all(r['vendor_id'] in {v['vendor_id'] for v in vendors} for r in bills)
        prior_report=json.loads((prior/'report.json').read_text())
        assert prior_report['corrections']['postings']==report['corrections']['postings']
        with duckdb.connect(str(prior/'company.duckdb'),read_only=True) as old:
            old_events=records(old,"SELECT * FROM remediation.events WHERE table_name='fact_ledger' ORDER BY record_id")
            assert old_events==events
            assert totals(records(old,'SELECT * FROM reporting.fact_ledger'),accounts)==validated
            financial_columns='line_id,entry_id,entry_date,posting_period,account_code,debit,credit,signed_amount_debit_positive,cost_center_department_id,source_type,source_id'
            assert old.execute('SELECT '+financial_columns+' FROM reporting.fact_ledger ORDER BY line_id').fetchall()==con.execute('SELECT '+financial_columns+' FROM reporting.fact_ledger ORDER BY line_id').fetchall()
        raw_june=raw['2026-06'];clean_june=validated['2026-06']
        june_payroll_cost=sum((money(r['employer_cost']) for r in payroll),ZERO)
        raw_payroll_cost=sum((money(r['debit'])-money(r['credit']) for r in original if r['posting_period']=='2026-06' and str(r['account_code']) in ('5001','5002','5003','5004','5005')),ZERO)
    after={str(p.relative_to(ROOT)):sha(p) for p in paths}
    assert before==after,'Audit modified protected inputs or implementation'
    result=dict(passed=True,generation=generation,prior_generation=previous,prior_evaluated_at=prior_report['evaluated_at'],
        correction_version=report['corrections']['version'],root_cause='EXISTING_SOURCE_CORROBORATED_PAIRED_PAYROLL_POSTING_CORRECTION',
        workbook_june=raw_june,validated_june=clean_june,workbook_all=all_period(raw),validated_all=all_period(validated),
        changed_financial_fields=changes,correction_events=events,independent_journal_component_checks=component_checks,
        original_component_exceptions=exceptions,monthly_comparison=comparisons,
        unchanged_financial_months=17,affected_financial_months=['2026-06'],ledger_rows=6784,ledger_rows_rejected=ledger_exclusions,
        prior_reporting_financial_records_equal=True,
        june_workbook_payroll_rows=421,june_payroll_rows_excluded=june_exclusions,
        june_payroll_employer_cost=june_payroll_cost,original_june_ledger_payroll_cost=raw_payroll_cost,
        journal_balance_controls=balances,validated_payroll_controls=payroll_controls,
        quality_statuses={scope:{r['check_id']:r['status'] for r in report[scope]['checks'] if r['check_id'] in ('DQ-C01','DQ-C02','DQ-C08')} for scope in ('original_quality','reporting_quality')},
        vendor_bills=dict(rows=501,matched=501,exceptions=0,pre_gst_total=D('168245930'),vendor_mappings=30),
        preservation=dict(passed=True,files_checked=len(before),hashes=before,source_or_runtime_changes=0),
        application_code_changes_necessary=False,locked_validation_materials_accessed=False)
    (output/'financial_source_audit.json').write_text(json.dumps(result,default=str,indent=2),encoding='utf-8')
    with (output/'financial_source_comparison.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['period','metric','original_workbook','validated_reporting','validated_minus_original','status']);w.writeheader()
        for r in comparisons+[dict(period='ALL',original=all_period(raw),validated=all_period(validated))]:
            for k in ('revenue','other_income','expenses','profit','margin_pct'):
                w.writerow(dict(period=r['period'],metric=k,original_workbook=r['original'][k],validated_reporting=r['validated'][k],
                    validated_minus_original=r['validated'][k]-r['original'][k],status='EXPLAINED_CORRECTION' if r['period'] in ('2026-06','ALL') and k in ('expenses','profit','margin_pct') else 'UNCHANGED'))
    print(json.dumps({k:result[k] for k in ('passed','workbook_june','validated_june','workbook_all','validated_all',
        'unchanged_financial_months','vendor_bills','application_code_changes_necessary')},default=str,indent=2))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'data/logs/pq11_financial_audit')
    audit(parser.parse_args().output)
