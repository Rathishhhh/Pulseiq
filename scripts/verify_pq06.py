"""Read-only independent source audit. Writes only the requested new evidence file."""
import argparse
from collections import defaultdict
import csv
from datetime import date, timedelta
from decimal import Decimal, localcontext
from itertools import groupby
import json
import math
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import duckdb
from openpyxl import load_workbook
from src.attendance_calendar import calendar_context
from src.attendance_metrics import read_inputs, product_vectors, prove_product, calculate_product
from src.contracts import SOURCE_TABLES
from src.metric_governance import Denied

ROOT=Path(__file__).resolve().parents[1]


def audit(parent=ROOT/'data/remediation'):
    source=ROOT/'03_Data/csv'
    with (source/'dim_date.csv').open(encoding='utf-8-sig',newline='') as f:
        calendar=[dict(r,date=date.fromisoformat(r['date'])) for r in csv.DictReader(f)]
    selected=[r for r in calendar if date(2025,4,1)<=r['date']<=date(2026,9,30)]
    result=calendar_context(calendar,date(2025,4,1),date(2026,9,1))
    independent=[]
    for row in result['monthly']:
        dates=[r for r in selected if r['date'].replace(day=1)==row['month']]
        expected=dict(month=row['month'],working_days=sum(r['is_working_day']=='Y' for r in dates),
            holiday_count=sum(r['is_holiday']=='Y' for r in dates),weekend_days=sum(r['date'].weekday()>=5 for r in dates))
        assert all(row[k]==v for k,v in expected.items())
        assert all((r['is_weekend']=='Y')==(r['date'].weekday()>=5) for r in dates)
        assert all((r['is_working_day']=='Y')==(r['is_weekend']=='N' and r['is_holiday']=='N') for r in dates)
        independent.append(expected)
    # Independent run identification by consecutive ordinal groups, rather than
    # the production state machine. Requires working boundaries on both sides.
    indexed={r['date']:r for r in calendar}
    nonworking=sorted(r['date'] for r in calendar if r['is_working_day']=='N')
    expected_runs=[]
    for _,items in groupby(enumerate(nonworking),lambda pair:pair[1].toordinal()-pair[0]):
        run=[day for _,day in items]
        if (len(run)>=3 and any(indexed[d]['is_holiday']=='Y' for d in run)
            and indexed.get(run[0]-timedelta(days=1),{}).get('is_working_day')=='Y'
            and indexed.get(run[-1]+timedelta(days=1),{}).get('is_working_day')=='Y'
            and run[0]<=date(2026,9,30) and run[-1]>=date(2025,4,1)):
            expected_runs.append(dict(start=run[0],end=run[-1],days=len(run),holiday_dates=[d for d in run if indexed[d]['is_holiday']=='Y']))
    assert result['long_weekends']==expected_runs
    # Inspect only explicitly allowlisted source sheets, never validation keys.
    headers={}
    for name in SOURCE_TABLES:
        with (source/f'{name}.csv').open(encoding='utf-8-sig',newline='') as f:
            headers[name]=next(csv.reader(f))
    workbook=load_workbook(ROOT/'03_Data/PulseIQ_Dataset.xlsx',read_only=True,data_only=True)
    try:
        workbook_headers={name:list(next(workbook[name].values)) for name in SOURCE_TABLES}
    finally:workbook.close()
    holiday_sources={name:columns for name,columns in headers.items() if any('holiday' in str(c).lower() for c in columns)}
    holiday_workbook_sources={name:columns for name,columns in workbook_headers.items() if any('holiday' in str(c).lower() for c in columns)}
    assert set(holiday_sources)=={'dim_date'} and set(holiday_workbook_sources)=={'dim_date'}
    assert 'work_location' in headers['dim_employee'] and 'state' in headers['dim_location']
    parent=Path(parent)
    generation=json.loads((parent/'latest.json').read_text())['generation']
    database=parent/generation/'company.duckdb'
    with duckdb.connect(str(database),read_only=True) as con:
        con.execute("SET TimeZone='UTC'")
        data=read_inputs(con,'reporting','reporting_metrics')
        grouped=defaultdict(list)
        for r in data['attendance']:
            grouped[r['department_id'],r['period_end_date'].replace(day=1)].append(r)
        metric_checks={}
        with localcontext() as ctx:
            ctx.prec=80
            for metric in ['m13','m14']:
                compared=0
                for r in data[metric]:
                    records=grouped[r['department_id'],r['month_start_date']]
                    numerator=(sum(t['present_days'] for t in records)+sum(t['half_days_unpaid'] for t in records)/2
                               if metric=='m13' else sum(t['late_arrivals'] for t in records))
                    denominator=sum(t['scheduled_days' if metric=='m13' else 'present_days'] for t in records)
                    assert numerator==r['numerator'] and denominator==r['denominator']
                    assert math.isclose(float(numerator/denominator),r['value'],rel_tol=1e-12,abs_tol=1e-12)
                    compared+=1
                metric_checks[metric.upper()]=dict(compared=compared,mismatches=0)
        working={r['month']:r['working_days'] for r in independent}
        comparison=dict(employee_months=len(data['attendance']),equal=0,below=0,above=0)
        for r in data['attendance']:
            c=working[r['period_end_date'].replace(day=1)]
            comparison['equal' if r['scheduled_days']==c else 'below' if r['scheduled_days']<c else 'above']+=1
        sql=con.execute("""WITH m AS(SELECT month_end_date,count(*) FILTER(WHERE is_working_day='Y') n
            FROM reporting.dim_date GROUP BY 1) SELECT count(*),count(*) FILTER(WHERE a.scheduled_days=m.n),
            count(*) FILTER(WHERE a.scheduled_days<m.n),count(*) FILTER(WHERE a.scheduled_days>m.n)
            FROM reporting.fact_attendance_monthly a JOIN m ON a.period_end_date=m.month_end_date""").fetchone()
        assert tuple(comparison.values())==sql
        # Independently grouped SQL checks the new privileged calculator's
        # outputs, including zero leave types and warning-cell unavailability.
        overtime={(d,m):v for d,m,v in con.execute("SELECT department_id,date_trunc('month',period_end_date)::DATE,sum(overtime_hours) FROM reporting.fact_attendance_monthly GROUP BY 1,2").fetchall()}
        late={(d,m):v for d,m,v in con.execute("SELECT department_id,date_trunc('month',period_end_date)::DATE,sum(late_arrivals) FROM reporting.fact_attendance_monthly GROUP BY 1,2").fetchall()}
        leave_types={(d,m,t):v for d,m,t,v in con.execute("""SELECT e.department_id,date_trunc('month',f.start_date)::DATE,f.leave_type_code,sum(f.days)
            FROM reporting.fact_leave f JOIN reporting.dim_employee e USING(employee_key)
            WHERE f.status='Approved' GROUP BY 1,2,3""").fetchall()}
        new_checks=dict(overtime_cells=0,late_count_cells=0,leave_type_cells=0,withheld_overtime_cells=0,withheld_leave_department_months=0,mismatches=0)
        for month in independent:
            m=month['month'];product=calculate_product(data,start=m,end=m)
            for row in product['departmental']:
                d=row['department_id']
                if row['overtime_hours'] is None:
                    new_checks['withheld_overtime_cells']+=1
                else:
                    assert row['overtime_hours']==overtime[d,m]
                    new_checks['overtime_cells']+=1
                if row['late_arrivals'] is not None:
                    assert row['late_arrivals']==late[d,m]
                    new_checks['late_count_cells']+=1
                if row['leave_days'] is None:
                    new_checks['withheld_leave_department_months']+=1
                else:
                    for item in row['leave_by_type']:
                        assert item['days']==leave_types.get((d,m,item['code']),Decimal(0))
                        new_checks['leave_type_cells']+=1
        try:
            prove_product(product_vectors(data));privacy='PASS'
        except Denied as exc:privacy=str(exc)
        leave=con.execute("""WITH x AS(SELECT f.leave_request_id,f.days,count(d.date) FILTER(WHERE d.is_working_day='Y') workdays
            FROM reporting.fact_leave f LEFT JOIN reporting.dim_date d ON d.date BETWEEN f.start_date AND f.end_date
            WHERE f.status='Approved' GROUP BY ALL) SELECT count(*),sum(days-workdays) FROM x WHERE days<>workdays""").fetchone()
        warning_cells=con.execute('SELECT count(*) FROM reporting_metrics.m13 WHERE source_warning_rows>0').fetchone()[0]
        unknown=con.execute("SELECT count(*),count(*) FILTER(WHERE is_working_day IS NULL) FROM reporting.dim_date WHERE is_holiday IS NULL").fetchone()
    report=json.loads((database.parent/'report.json').read_text())
    return dict(status='PASS',scope='Privileged read-only numerical verification; no company disclosure approval',
        calendar_months=independent,source_flagged_holidays=sum(r['is_holiday']=='Y' for r in selected),
        long_weekends=expected_runs,calendar_schedule_comparison=comparison,
        comparison_explanation='Calendar is full-month company context; schedules are recorded employee exposure. Differences do not prove a specific cause and never change M13.',
        metric_checks=metric_checks,warning_affected_attendance_cells=warning_cells,
        new_measure_checks=new_checks,
        approved_leave_duration_discrepancies=dict(requests=leave[0],excess_recorded_days=leave[1]),
        unknown_future_calendar=dict(holiday_days=unknown[0],working_day_flags=unknown[1]),
        regional_applicability='UNAVAILABLE',regional_sources_inspected=sorted(headers),
        holiday_indicator_sources=sorted(holiday_sources),workbook_holiday_indicator_sources=sorted(holiday_workbook_sources),
        location_state_mapping_exists=True,regional_holiday_mapping_exists=False,
        legacy_whole_profile_probe=privacy,company_quality=report['reporting_quality']['counts'],
        attendance_quality_scope=report['reporting_quality'].get('attendance_scope'),
        company_gate=report['reporting_quality']['gate'],company_evaluated_at=report['evaluated_at'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'data/logs/pq06/independent.json')
    parser.add_argument('--parent',type=Path,default=ROOT/'data/remediation')
    args=parser.parse_args()
    result=audit(args.parent)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2,default=str),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ['calendar_months','long_weekends','regional_sources_inspected']},default=str))
