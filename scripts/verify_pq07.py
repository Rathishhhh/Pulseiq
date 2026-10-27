"""Independently reconcile only authenticated PQ-07 releases to governed SQL."""
import argparse
import csv
from collections import Counter
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import duckdb
from src.company_reporting import CompanyService
from src.attrition_reporting import CompanyAttritionService
from src.attrition_charts import charts,findings
from src.reporting_integrity import check_ledger


def snapshot_source():
    """Independent workbook/CSV reconciliation, separate from reporting code."""
    from openpyxl import load_workbook
    with (ROOT/'03_Data/csv/fact_attrition_risk.csv').open(encoding='utf-8-sig',newline='') as f:
        exported=list(csv.DictReader(f))
    book=load_workbook(ROOT/'03_Data/PulseIQ_Dataset.xlsx',read_only=True,data_only=True)
    try:
        source=list(book['fact_attrition_risk'].iter_rows(values_only=True))
    finally:book.close()
    headers=source[0]
    def canonical(row):
        result=[]
        for key in headers:
            value=row[key]
            if key=='as_of_date':value=str(value)[:10]
            elif key=='risk_score_12m':value=str(Decimal(str(value)).normalize())
            else:value='' if value is None else str(value)
            result.append(value)
        return tuple(result)
    assert Counter(canonical(r) for r in exported)==Counter(canonical(dict(zip(headers,r))) for r in source[1:])
    september=[r for r in exported if r['as_of_date']=='2026-09-30']
    assert len({r['employee_id'] for r in september})==len({r['prediction_id'] for r in september})==len(september)
    return september,dict(workbook_csv_identical=True,september_rows=len(september),
        excluded_other_dates=len(exported)-len(september),bands=dict(Counter(r['risk_band'] for r in september)))


def verify(parent):
    parent=Path(parent);generation=json.loads((parent/'latest.json').read_text())['generation']
    token=(parent/'owner_token.txt').read_text().strip()
    authority=CompanyService(parent,generation,owner_token=token);caller=authority.authenticate(token)
    service=CompanyAttritionService(authority);meta=service.query(caller,catalog_only=True)
    engineering=next(k for k,label in meta['departments'] if label=='Engineering')
    marketing=next(k for k,label in meta['departments'] if label=='Marketing')
    cases={'default':{},'january_september_2026':dict(start=date(2026,1,1),end=date(2026,9,1)),
        'engineering_2026':dict(start=date(2026,1,1),end=date(2026,9,1),departments=[engineering]),
        'april_2026':dict(start=date(2026,4,1),end=date(2026,4,1)),
        'marketing_zero_exits':dict(start=date(2026,1,1),end=date(2026,9,1),departments=[marketing]),
        'last_complete_block':dict(start=date(2025,10,1),end=date(2026,9,1))}
    comparisons=0;results={};prediction_rows,prediction_validation=snapshot_source()
    with duckdb.connect(str(authority.database),read_only=True) as c:
        names=dict(c.execute('SELECT department_id,department_name FROM reporting.dim_department').fetchall())
        groups={k:{d for d,name in names.items() if name in g['keys']} for k,g in authority._catalog.items()}
        def expected(ids,start,end):
            return c.execute('''SELECT sum(numerator),sum(denominator) FROM reporting_metrics.m04
                WHERE department_id IN (SELECT unnest(?)) AND month_start_date BETWEEN ? AND ?''',[sorted(ids),start,end]).fetchone()
        def compare(row,ids,start,end):
            nonlocal comparisons
            n,d=expected(ids,start,end)
            if row['exits'] is not None:assert row['exits']==n;comparisons+=1
            if row['rate'] is not None:
                assert abs(row['rate']-Decimal(100)*n/d)<Decimal('1e-20');comparisons+=1
        for case,selection in cases.items():
            print('Verifying '+case,flush=True)
            product=service.query(caller,**selection)
            ids=set().union(*(groups[k] for k in product['selected_departments']))
            start,end=product['start'],product['end']
            compare(product['totals'],ids,start,end)
            for r in product['monthly']:compare(r,ids,r['month'],r['month'])
            published={r['label'] for r in product['departmental']}
            for r in product['departmental']:
                keys=[k for k,label in product['departments'] if k in product['selected_departments'] and
                    (label==r['label'] if r['label']!='Other selected departments' else label not in published)]
                compare(r,set().union(*(groups[k] for k in keys)),start,end)
            bins=dict(c.execute('''SELECT CASE WHEN exit_date<hire_date+INTERVAL '1 year' THEN 'Under 1 year'
                WHEN exit_date<hire_date+INTERVAL '3 years' THEN '1–under 3 years'
                WHEN exit_date<hire_date+INTERVAL '5 years' THEN '3–under 5 years' ELSE '5 years or more' END band,
                count(DISTINCT employee_id) FROM reporting.dim_employee WHERE department_id IN(SELECT unnest(?))
                AND exit_date BETWEEN ? AND last_day(?) AND exit_date BETWEEN valid_from AND valid_to GROUP BY 1''',[sorted(ids),start,end]).fetchall())
            visible={r['label'] for r in product['tenure']}
            for r in product['tenure']:
                if r['value'] is None:continue
                wanted=sum(bins.get(b,0) for b in r['bands'])
                assert r['value']==wanted;comparisons+=1
            for window in product['categories']['windows']:
                v,o=c.execute('''SELECT sum(voluntary_exits),sum(exits-voluntary_exits) FROM reporting.fact_headcount_monthly
                    WHERE department_id IN(SELECT unnest(?)) AND month_start_date BETWEEN ? AND ?''',[sorted(ids),window['start'],window['end']]).fetchone()
                assert (window['voluntary'],window['other'])==(v,o);comparisons+=2
            if product['totals']['voluntary'] is not None:
                wanted=c.execute('''SELECT sum(voluntary_exits) FROM reporting.fact_headcount_monthly WHERE
                    department_id IN(SELECT unnest(?)) AND month_start_date BETWEEN ? AND ?''',[sorted(ids),start,end]).fetchone()[0]
                assert product['totals']['voluntary']==wanted;comparisons+=1
            displayed=product['risk']['observations']
            named={r['label'] for r in displayed if r['label']!='Other authorized departments (combined)'}
            for observation in displayed:
                keys=[k for k,label in product['departments'] if label==observation['label'] or
                    (observation['label']=='Other authorized departments (combined)' and label not in named)]
                department_ids=set().union(*(groups[k] for k in keys))
                source=[r for r in prediction_rows if r['department_id'] in department_ids]
                wanted=Decimal(100)*sum(r['risk_band']=='High' for r in source)/len(source)
                assert abs(observation['value']-wanted)<Decimal('1e-20');comparisons+=1
            results[case]=dict(product=product,findings=findings(product),
                charts=[dict(name=title,available=fig is not None) for title,_,fig in charts(product)])
    assert len(results['default']['findings'])==3
    assert all(r['available'] for r in results['default']['charts'])
    assert results['default']['product']['risk']['status']=='AVAILABLE'
    with duckdb.connect(str(parent/'privacy_ledger.duckdb'),read_only=True) as c:
        c.execute("SET TimeZone='UTC'");check_ledger(parent,c)
    return dict(status='PASS',comparisons=comparisons,mismatches=0,generation=generation,
        prediction_validation=prediction_validation,selections=results)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent',type=Path,default=ROOT/'data/remediation')
    parser.add_argument('--output',type=Path,default=ROOT/'data/logs/pq07/independent.json')
    args=parser.parse_args();report=verify(args.parent)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,default=str,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='selections'}))
