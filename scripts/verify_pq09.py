"""Independent source/SQL/reference reconciliation; private output only."""
import argparse
import csv
from collections import defaultdict,Counter
from datetime import date,datetime,timezone
from decimal import Decimal
import json
import hmac
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import duckdb
from src.company_reporting import CompanyService
from src.payroll_reporting import CompanyPayrollService
from src.payroll_charts import findings
from src.payroll_metrics import load,load_roles
from src.reporting_integrity import sha,signature

MONEY=dict(gross='gross_pay',net='net_pay',employer='employer_cost')


def source_records():
    def read(name):
        with (ROOT/'03_Data/csv'/f'{name}.csv').open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
    original=read('fact_payroll');employees={r['employee_key']:r for r in read('dim_employee')}
    identities={r['employee_id'] for r in employees.values()};seen={};accepted=[];excluded=[]
    for number,r in enumerate(original,1):
        key=(r['employee_id'],r['run_id']);payload={k:v for k,v in r.items() if k!='payroll_item_id'}
        if key in seen:
            assert payload==seen[key], 'Conflicting business key needs investigation'
            excluded.append(dict(record=r['payroll_item_id'],source_record=number,rule='EXACT_BUSINESS_DUPLICATE'));continue
        seen[key]=payload
        if r['employee_id'] not in identities:
            excluded.append(dict(record=r['payroll_item_id'],source_record=number,rule='MISSING_EMPLOYEE_RETAINED_AS_UNATTRIBUTED_FINANCIAL_EXCEPTION'));continue
        e=employees.get(r['employee_key']);assert e and all(r[k]==e[k] for k in ('employee_id','department_id','role_id'))
        # Termination-month payroll uses the supplied historical employee key;
        # do not remap it to an employee's current department.
        anchor=min(r['period_end_date'],e['exit_date']) if e['exit_date'] else r['period_end_date']
        assert e['valid_from']<=anchor<=e['valid_to'], 'Historical effective interval mismatch'
        accepted.append(r)
    return original,accepted,excluded


def manual(records):
    # Separate CSV arithmetic: no dashboard component or governed SQL helper.
    people={r['employee_id'] for r in records}
    values={k:sum((Decimal(r[col]) for r in records),Decimal(0)) for k,col in MONEY.items()}
    return values|dict(people=len(people),cost_per_employee=values['employer']/len(people) if people else None)


def verify(parent,reference,output):
    parent=Path(parent);output=Path(output);output.mkdir(parents=True,exist_ok=True)
    generation=json.loads((parent/'latest.json').read_text())['generation'];token=(parent/'owner_token.txt').read_text().strip()
    authority=CompanyService(parent,generation,owner_token=token);caller=authority.authenticate(token)
    original,accepted,excluded=source_records();counts=Counter();comparisons=[]
    def equal(actual,expected,category):
        assert actual==expected, f'{category}: exact mismatch'
        counts[category]+=1
    by_person=defaultdict(list);by_department=defaultdict(list)
    for r in accepted:
        month=date.fromisoformat(r['period_end_date']).replace(day=1)
        by_person[r['employee_id'],month].append(r);by_department[r['department_id'],month].append(r)
    with duckdb.connect(str(authority.database),read_only=True) as con:
        assert {r[0] for r in con.execute('select payroll_item_id from reporting.fact_payroll').fetchall()}=={r['payroll_item_id'] for r in accepted}
        actual_excluded=con.execute("select record_id,source_record_number,reason from remediation.excluded_records where table_name='fact_payroll'").fetchall()
        assert sorted(actual_excluded)==sorted((r['record'],r['source_record'],r['rule']) for r in excluded)
        for field in MONEY:
            mid={'gross':'M07','net':'M08','employer':'M09'}[field]
            for person,month,value in con.execute(f'SELECT employee_id,month_start_date,value FROM reporting_metrics.{mid}').fetchall():
                equal(value,manual(by_person[person,month])[field],'governed_employee_month_money')
        for dep,month,numerator,denominator in con.execute('SELECT department_id,month_start_date,numerator,denominator FROM reporting_metrics.M10').fetchall():
            m=manual(by_department[dep,month]);equal(numerator,m['employer'],'governed_department_components');equal(denominator,m['people'],'governed_department_components')
        for (dep,month),items in sorted(by_department.items()):
            actual=con.execute('''select sum(gross_pay),sum(net_pay),sum(employer_cost),count(distinct employee_id)
                from reporting.fact_payroll where department_id=? and date_trunc('month',period_end_date)=?''',[dep,month]).fetchone()
            m=manual(items)
            for value,key in zip(actual,('gross','net','employer','people')):equal(value,m[key],'independent_department_month_sql')
        historical=load_roles(con,load(con))
        equal({(r['payroll_item_id'],r['employee_key'],r['role_id']) for r in historical},
              {(r['payroll_item_id'],int(r['employee_key']),r['role_id']) for r in accepted},'independent_role_history_population')
        role_source=defaultdict(list)
        for r in accepted:role_source[r['department_id'],r['role_id'],r['period_end_date'][:7]].append(r)
        for dep,role,month,gross,net,employer in con.execute('''SELECT department_id,role_id,strftime(period_end_date,'%Y-%m'),
                sum(gross_pay),sum(net_pay),sum(employer_cost) FROM reporting.fact_payroll GROUP BY ALL''').fetchall():
            expected=manual(role_source[dep,role,month])
            for field,value in zip(MONEY,(gross,net,employer)):equal(value,expected[field],'independent_role_month_sql')
        ledger_rows=con.execute("select posting_period,sum(debit-credit) from reporting.fact_ledger where account_code in ('5001','5002','5003','5004','5005') group by 1 order by 1").fetchall()
        for month,cost in ledger_rows:
            equal(cost,manual([r for r in accepted if r['period_end_date'].startswith(month)])['employer'],'payroll_ledger_month')
        corrections=con.execute("select field_name,rule,proof_json from remediation.events where rule='PAYROLL_RUN_COMPONENT_CORROBORATION'").fetchall()
    if reference:
        with Path(reference).open(encoding='utf-8-sig',newline='') as f:key=list(csv.DictReader(f))
        months=[]
        for ref in key:
            month=ref['month'];r=manual([r for r in accepted if r['period_end_date'][:7]==month[:7]])
            equal(r['people'],int(ref['employees_paid']),'official_monthly_paid_population')
            saved=dict(month=month)
            for field,column in [('gross','payroll_gross_pay'),('net','payroll_net_pay'),('employer','payroll_employer_cost')]:
                expected=Decimal(ref[column]);equal(r[field],expected,'official_monthly_money')
                saved[field]=str(expected);comparisons.append(dict(period=month,scope='Company',metric=field,
                    calculated=str(r[field]),reference=str(expected),difference=str(r[field]-expected),status='MATCH'))
            months.append(saved)
        payload=dict(version='PQ09_REFERENCE_V1',payroll_source_sha=sha(ROOT/'03_Data/csv/fact_payroll.csv'),
            reference_sha=sha(reference),validated_at=datetime.now(timezone.utc).isoformat(),company_months=months)
        (parent/'pq09_reference.json').write_text(json.dumps(dict(payload=payload,signature=signature((parent/'host_key.bin').read_bytes(),payload)),indent=2))
    else:
        # Reuse validated evidence without reopening or rewriting the answer key.
        saved=json.loads((parent/'pq09_reference.json').read_text());payload=saved['payload']
        assert hmac.compare_digest(saved['signature'],signature((parent/'host_key.bin').read_bytes(),payload))
        assert payload['payroll_source_sha']==sha(ROOT/'03_Data/csv/fact_payroll.csv')
        for ref in payload['company_months']:
            month=ref['month'];r=manual([r for r in accepted if r['period_end_date'][:7]==month[:7]])
            for field in MONEY:
                expected=Decimal(ref[field]);equal(r[field],expected,'signed_official_monthly_money')
                comparisons.append(dict(period=month,scope='Company',metric=field,calculated=str(r[field]),reference=str(expected),difference=str(r[field]-expected),status='MATCH'))
    service=CompanyPayrollService(authority);meta=service.query(caller,catalog_only=True)
    names=dict(meta['departments']);by_name={v:k for k,v in names.items()}
    selections={
        'default':{},
        'support_april2025':dict(departments=[by_name['Customer Support']],start=date(2025,4,1),end=date(2025,4,1)),
        'engineering_sales':dict(departments=[by_name['Engineering'],by_name['Sales']],start=date(2026,1,1),end=date(2026,9,1)),
        'company_september':dict(start=date(2026,9,1),end=date(2026,9,1)),
        'support_june':dict(departments=[by_name['Customer Support']],start=date(2026,6,1),end=date(2026,6,1)),
        'all_months':dict(start=date(2025,4,1),end=date(2026,9,1)),
    };products={}
    with (ROOT/'03_Data/csv/dim_department.csv').open(encoding='utf-8-sig',newline='') as f:dept_names={r['department_id']:r['department_name'] for r in csv.DictReader(f)}
    with (ROOT/'03_Data/csv/dim_role.csv').open(encoding='utf-8-sig',newline='') as f:role_names={r['role_id']:r['role_title'] for r in csv.DictReader(f)}
    def selected_rows(keys,start,end):
        allowed=set().union(*(set(authority._catalog[k]['keys']) for k in keys))
        return [r for r in accepted if dept_names[r['department_id']] in allowed and str(start)[:7]<=r['period_end_date'][:7]<=str(end)[:7]]
    for label,kw in selections.items():
        product=service.query(caller,**kw);m=manual(selected_rows(product['selected'],product['start'],product['end']))
        for field in MONEY:equal(product['totals'][field],m[field],'displayed_selection_money')
        if product['totals']['cost_per_employee'] is not None:equal(product['totals']['cost_per_employee'],m['cost_per_employee'],'displayed_cost_per_employee')
        if product['totals']['rate_status']=='AVAILABLE':equal(product['totals']['payroll_employees'],m['people'],'displayed_selected_distinct_denominator')
        for row in product['trend']:
            expected=manual(selected_rows(product['selected'],row['month'],row['month']))
            for field in MONEY:
                if row[field] is not None:equal(row[field],expected[field],'displayed_monthly_money')
            if row['rate_status']=='AVAILABLE':
                equal(row['payroll_employees'],expected['people'],'displayed_company_month_denominator')
                equal(row['cost_per_employee'],expected['cost_per_employee'],'displayed_company_month_rate')
        for row in product['comparison']:
            expected=manual(selected_rows([row['key']],product['start'],product['end']))
            for field in MONEY:
                if row[field] is not None:equal(row[field],expected[field],'displayed_department_money')
            if row['cost_per_employee'] is not None:equal(row['cost_per_employee'],expected['cost_per_employee'],'displayed_cost_per_employee')
            if row['rate_status']=='AVAILABLE':equal(row['payroll_employees'],expected['people'],'displayed_department_period_denominator')
        for row in product['monthly_comparison']:
            expected=manual(selected_rows([row['key']],row['month'],row['month']))
            if row['rate_status']=='AVAILABLE':
                equal(row['employer'],expected['employer'],'displayed_m10_month_numerator')
                equal(row['payroll_employees'],expected['people'],'displayed_m10_month_denominator')
                equal(row['cost_per_employee'],expected['cost_per_employee'],'displayed_m10_month_rate')
        if label=='default':
            assert len(product['comparison'])==10
            assert all(r['rate_status']=='AVAILABLE' and r['payroll_employees']>=5 for r in product['comparison'])
        for row in product['roles']:
            depkey=by_name[row['department']]
            candidates=selected_rows([depkey],product['start'],product['end'])
            standalone={v['role'] for v in product['roles'] if v['department']==row['department'] and not v['pooled']}
            selected=[r for r in candidates if (role_names[r['role_id']] not in standalone if row['pooled'] else role_names[r['role_id']]==row['role'])]
            expected=manual(selected)
            for field in MONEY:
                if row[field] is not None:equal(row[field],expected[field],'displayed_role_money')
        if all(r['status']=='AVAILABLE' for r in product['roles']):
            for field in MONEY:equal(sum(r[field] for r in product['roles']),m[field],'internal_role_population_reconciliation')
        products[label]=dict(filters=kw,product=product,manual=m,findings=findings(product))
        (output/'independent_progress.json').write_text(json.dumps(dict(comparisons=counts,selections=products),default=str,indent=2))
        print(label, 'money verified; cost-per-employee',product['totals']['rate_status'],flush=True)
    result=dict(generation=generation,numerical_comparisons=sum(counts.values()),comparisons=counts,mismatches=0,
        source_rows=len(original),accepted_rows=len(accepted),excluded=excluded,official_reference=reference,
        official_reference_sha=payload['reference_sha'],official_comparisons=comparisons,corrections=corrections,selections=products)
    (output/'independent.json').write_text(json.dumps(result,default=str,indent=2))
    print(json.dumps(dict(numerical_comparisons=result['numerical_comparisons'],by_category=counts,mismatches=0),indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent',type=Path,default=ROOT/'data/remediation')
    parser.add_argument('--reference',type=Path,help='Omit to reuse the existing signed reference receipt without accessing the answer key.')
    parser.add_argument('--output',type=Path,default=ROOT/'data/logs/pq09')
    args=parser.parse_args();verify(args.parent,args.reference,args.output)
