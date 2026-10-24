"""Read-only, reproducible source-to-metric availability and contract evidence.

No answer keys are read. Numeric calculation availability is separate from
manager disclosure, freshness, production certification and sample coverage.
"""
import argparse
from collections import Counter
import csv
from datetime import datetime,timezone
import json
from pathlib import Path

import duckdb

from .contracts import SOURCE_TABLES,read_contracts
from .etl import ROOT
from .metric_catalog import load_metric_dictionary
from .verify_reporting import verify


def audit(con):
    con.execute("SET TimeZone='UTC'")
    definitions=load_metric_dictionary()
    metrics=[]
    for definition in definitions:
        mid=definition['metric_id']; view='reporting_metrics.'+mid.lower()
        cursor=con.execute('SELECT * FROM '+view)
        columns=[r[0] for r in cursor.description]
        data=[dict(zip(columns,r)) for r in cursor.fetchall()]
        statuses=dict(Counter(r['calculation_status'] for r in data))
        numeric=sum(r['value'] is not None and r['calculation_status'] in ('AVAILABLE','AVAILABLE_PROVISIONAL') for r in data)
        availability=('UNAVAILABLE' if not numeric else 'PARTIAL' if numeric<len(data)
                      else 'PROVISIONAL' if 'AVAILABLE_PROVISIONAL' in statuses else 'AVAILABLE')
        metrics.append(dict(metric_id=mid,name=definition['metric_name'],formula=definition['formula'],
            grain=definition['grain'],sources=definition['source_table'],minimum_group=definition['minimum_group_size'],
            owner=definition['owner_team'],view=view,executes=True,columns=columns,
            rows=len(data),numeric_rows=numeric,unavailable_rows=len(data)-numeric,statuses=statuses,
            availability=availability,release='Not certified; applicable privacy/authorization still required'))
    queries={
        'risk_dates':'''SELECT as_of_date,as_of_date_key,count(*) AS rows FROM raw.fact_attrition_risk GROUP BY 1,2 ORDER BY 1''',
        'risk_quarantine':'''SELECT _pq_errors_json,count(*) AS rows FROM quarantine.fact_attrition_risk GROUP BY 1''',
        'risk_employee_join':'''SELECT count(*) AS rows,count(*) FILTER(WHERE e.employee_key IS NULL
            OR r.employee_id<>e.employee_id OR r.department_id<>e.department_id) AS broken_references
            FROM raw.fact_attrition_risk r LEFT JOIN dw.dim_employee e ON try_cast(r.employee_key AS BIGINT)=e.employee_key''',
        'anomaly_historical':'''SELECT source_dataset,date_trunc('month',period)::DATE AS month,
            count(*) AS scored,count(*) FILTER(WHERE flagged='Y') AS flagged,
            min(scored_at) AS first_scored,max(scored_at) AS last_scored
            FROM reporting_history.fact_anomaly GROUP BY 1,2 ORDER BY 1,2''',
        'anomaly_timestamps_preserved':'''SELECT count(*) AS matched,
            count(*) FILTER(WHERE h.scored_at IS DISTINCT FROM d.scored_at OR h.flagged IS DISTINCT FROM d.flagged) AS altered
            FROM reporting_history.fact_anomaly h JOIN dw.fact_anomaly d USING(result_id)''',
        'forecast_scope':'''SELECT metric,department_id,min(forecast_month) AS first_month,max(forecast_month) AS last_month,
            trained_through,count(*) AS rows FROM reporting.fact_forecast GROUP BY ALL ORDER BY ALL''',
        'forecast_actual_pairs':'''SELECT count(*) AS eligible_forecasts,
            count(h.month_start_date) AS matching_actuals,count(*) FILTER(WHERE h.month_start_date IS NULL) AS missing_actuals
            FROM reporting.fact_forecast f LEFT JOIN reporting.fact_headcount_monthly h
              ON h.department_id=f.department_id AND h.month_start_date=f.forecast_month
            WHERE f.metric='headcount_end' AND f.department_id<>'ALL' ''',
        'headcount_coverage':'''SELECT min(month_start_date) AS first_month,max(month_start_date) AS last_month,
            count(DISTINCT month_start_date) AS months,count(*) AS department_months FROM reporting.fact_headcount_monthly''',
        'rolling_coverage':'''SELECT calculation_status,min(month_start_date) AS first_month,max(month_start_date) AS last_month,
            count(*) AS rows FROM reporting_metrics.m05 GROUP BY 1 ORDER BY 1''',
        'financial_discrepancy':'''SELECT * FROM remediation.metric_limitations ORDER BY month_start_date''',
        'payroll_journal':'''SELECT account_code,sum(debit) AS debit,sum(credit) AS credit FROM reporting.fact_ledger
            WHERE entry_id='JE-002094' GROUP BY 1 ORDER BY 1''',
        'm20_result':'''SELECT * FROM reporting_metrics.m20''',
        'm21_total':'''SELECT report_date,snapshot_date,sum(value) AS overdue_balance,count(*) AS clients,
            sum(invalid_source_rows) AS invalid_rows FROM reporting_metrics.m21 GROUP BY 1,2''',
        'retained_payroll_exceptions':'''SELECT reason,count(*) AS rows FROM remediation.excluded_records
            WHERE table_name='fact_payroll' GROUP BY 1''',
        'quality_results':'''SELECT check_id,status FROM remediation.quality_results ORDER BY 1''',
        'fiscal_boundaries':'''SELECT date_key,fiscal_quarter_label FROM reporting.dim_date_fiscal
            WHERE date_key IN(20250331,20250401,20250630,20250701,20251231,20260101) ORDER BY 1''',
    }
    evidence={}
    for name,sql in queries.items():
        cursor=con.execute(sql); names=[c[0] for c in cursor.description]
        evidence[name]=dict(sql=sql,rows=[dict(zip(names,r)) for r in cursor.fetchall()])
    stages={}
    for table in ('fact_attrition_risk','fact_anomaly','fact_forecast','fact_headcount_monthly'):
        stages[table]={}
        for schema in ('raw','clean','quarantine','dw','reporting','reporting_history'):
            exists=con.execute('SELECT count(*) FROM information_schema.tables WHERE table_schema=? AND table_name=?',[schema,table]).fetchone()[0]
            stages[table][schema]=con.execute(f'SELECT count(*) FROM {schema}.{table}').fetchone()[0] if exists else None
    independent=verify(con)
    assert independent['passed'] and len(metrics)==28
    return dict(evaluated_at=datetime.now(timezone.utc).isoformat(),metrics=metrics,source_stages=stages,
        evidence=evidence,independent=independent,
        numeric_metrics=sum(r['numeric_rows']>0 for r in metrics),unavailable_metrics=[r['metric_id'] for r in metrics if not r['numeric_rows']],
        note='Status rows are not numeric company results. Provisional sample/historical calculations are not certified releases.')


def coverage(output):
    source=ROOT/'03_Data/csv'
    with (source/'data_contracts.csv').open(encoding='utf-8-sig',newline='') as f:
        contracts=read_contracts(source.parent/'PulseIQ_Dataset.xlsx',list(csv.reader(f))[1:])
    with (source/'data_dictionary.csv').open(encoding='utf-8-sig',newline='') as f:
        dictionary={(r['sheet'],r['column']):r['data_type'] for r in csv.DictReader(f)}
    records=[]
    for table in SOURCE_TABLES:
        with (source/f'{table}.csv').open(encoding='utf-8-sig',newline='') as f: fields=next(csv.reader(f))
        rules={c.name:c for c in contracts.get(table,[])}
        for field in fields:
            c=rules.get(field)
            records.append(dict(feed=table,column=field,type=c.data_type if c else dictionary.get((table,field),'NOT_SPECIFIED'),
                type_validation='CONTRACT' if c else 'DICTIONARY_SCALAR' if (table,field) in dictionary else 'NOT_SPECIFIED',
                nullability='nullable' if c and c.nullable else 'required' if c else 'NOT_SPECIFIED',
                allowed_value_validation=c.rule if c and c.rule else 'NOT_SPECIFIED',
                raw_preserved=True,contracted=c is not None))
    with (output/'contract_coverage.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(records[0])); writer.writeheader(); writer.writerows(records)
    return dict(feeds=len(SOURCE_TABLES),source_columns=len(records),contract_columns=sum(r['contracted'] for r in records),
        uncontracted_feeds=[t for t in SOURCE_TABLES if t not in contracts],
        no_inferred_nullability_or_allowed_values=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args(); args.output.mkdir(parents=True,exist_ok=True)
    parent=ROOT/'data/remediation'
    database=args.database or parent/json.loads((parent/'latest.json').read_text())['generation']/'company.duckdb'
    with duckdb.connect(str(database),read_only=True) as con: result=audit(con)
    result['database']=str(database); result['contract_coverage']=coverage(args.output)
    (args.output/'metric_availability.json').write_text(json.dumps(result,indent=2,default=str),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('numeric_metrics','unavailable_metrics','contract_coverage')},indent=2))


if __name__=='__main__': main()
