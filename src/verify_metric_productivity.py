"""Independent Python/Decimal B4 oracle from accepted facts, never metric views."""

from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, localcontext
import re


STATUSES={'Done','In Progress','Blocked','To Do','Cancelled'}


def independent_b4_answers(con):
    def read(table,fields):
        return [dict(zip(fields,r)) for r in con.execute('SELECT '+','.join(fields)+' FROM dw.'+table).fetchall()]
    def knownsum(values):
        values=[v for v in values if v is not None]
        return sum(values,Decimal(0)) if values else None
    def before(a,b):
        return a is not None and b is not None and a<b
    def ratio(n,d,status,multiplier=100):
        return Decimal(n)/Decimal(d)*multiplier if status in ('AVAILABLE','AVAILABLE_PROVISIONAL') else None
    result={f'M{i}':{} for i in range(22,29)}
    sprints={r['sprint_id']:r['end_date'] for r in read('dim_sprint',('sprint_id','end_date'))}
    tasks=defaultdict(list)
    for r in read('fact_task',('task_id','team_id','sprint_id','status','story_points','created_date','started_date','completed_date','due_date','completed_on_time')):
        tasks[r['team_id'],r['sprint_id']].append(r)
    with localcontext() as ctx:
        ctx.prec=80
        for key,rows in tasks.items():
            end=sprints[key[1]]
            done=[r for r in rows if r['status']=='Done']
            eligible=[r for r in rows if r['status'] is not None and r['status']!='Cancelled']
            for mid in ('M22','M23','M24','M25'):
                missing=sum(r['status'] is None for r in rows)
                invalid=sum(r['status'] is not None and r['status'] not in STATUSES for r in rows)
                if mid=='M22':
                    n,d=len(done),len(eligible)
                elif mid=='M23':
                    n=sum(r['completed_date'] is not None and r['completed_date']<=end for r in done);d=len(done)
                    missing=sum(r['status'] is None or r['due_date'] is None or r['status']=='Done' and any(
                        r[f] is None for f in ('completed_date','started_date','created_date','completed_on_time')) for r in rows)
                    invalid=sum((r['status'] is not None and r['status'] not in STATUSES)
                        or r['due_date'] is not None and r['due_date']!=end
                        or r['status']=='Done' and (
                            r['completed_on_time'] is not None and r['completed_on_time'] not in ('Y','N')
                            or r['completed_on_time'] is not None and r['completed_date'] is not None
                               and r['completed_on_time']!=('Y' if r['completed_date']<=end else 'N')
                            or before(r['completed_date'],r['started_date'])
                            or before(r['started_date'],r['created_date'])
                            or before(r['completed_date'],r['created_date'])) for r in rows)
                elif mid=='M24':
                    n=knownsum(r['story_points'] for r in done) or Decimal(0);d=len(done)
                    missing=sum(r['status'] is None or r['status']=='Done' and r['story_points'] is None for r in rows)
                    invalid=sum(r['status'] is not None and r['status'] not in STATUSES
                        or r['status']=='Done' and r['story_points'] is not None and r['story_points']<0 for r in rows)
                else:
                    n=knownsum((r['completed_date']-r['started_date']).days if r['completed_date'] is not None and r['started_date'] is not None else None for r in done);d=len(done)
                    missing=sum(r['status'] is None or r['status']=='Done' and any(
                        r[f] is None for f in ('started_date','completed_date','created_date')) for r in rows)
                    invalid=sum(r['status'] is not None and r['status'] not in STATUSES
                        or r['status']=='Done' and (before(r['completed_date'],r['started_date']) or before(r['started_date'],r['created_date'])) for r in rows)
                status='MISSING_INPUT' if missing else 'INVALID_SOURCE' if invalid else 'ZERO_DENOMINATOR' if not d and mid!='M24' else 'AVAILABLE_PROVISIONAL'
                result[mid][key]=dict(sprint_end=end,value=(n if mid=='M24' and status=='AVAILABLE_PROVISIONAL' else ratio(n,d,status,1 if mid=='M25' else 100)),
                    calculation_status=status,numerator=n,denominator=d,contributor_count=d,source_rows=len(rows),
                    missing_input_rows=missing,invalid_source_rows=invalid,
                    privacy_status='NOT_APPLICABLE_RESTRICTED_INTERNAL' if mid=='M24' else 'BELOW_MINIMUM' if d<5 else 'MINIMUM_MET_PENDING_B5',
                    population_basis='SAMPLE_TASK_FEED')
        records=read('fact_anomaly',('source_dataset','record_id','period','model_version','scored_at','flagged'))
        for row in records:
            row['period']=row['period'].replace(day=1)
        identities=Counter(tuple(r[f] for f in ('source_dataset','record_id','period','model_version','scored_at')) for r in records)
        groups=defaultdict(list)
        for r in records: groups[r['source_dataset'],r['period']].append(r)
        for key,rows in groups.items():
            n=sum(r['flagged']=='Y' for r in rows);d=len(rows)
            missing=sum(r['flagged'] is None or not r['model_version'] or r['scored_at'] is None for r in rows)
            invalid=sum(r['flagged'] is not None and r['flagged'] not in ('Y','N') or
                identities[tuple(r[f] for f in ('source_dataset','record_id','period','model_version','scored_at'))]>1 for r in rows)
            status='MISSING_INPUT' if missing else 'INVALID_SOURCE' if invalid else 'AVAILABLE_PROVISIONAL'
            result['M26'][key]=dict(value=ratio(n,d,status),calculation_status=status,numerator=n,denominator=d,source_rows=d,
                missing_input_rows=missing,invalid_source_rows=invalid,
                model_versions=','.join(sorted({r['model_version'] for r in rows if r['model_version'] is not None})) if any(r['model_version'] is not None for r in rows) else None,
                scoring_runs=len({(r['model_version'],r['scored_at']) for r in rows}),
                population_basis='SUPPLIED_SCORED_RESULTS_ONLY_COVERAGE_UNVERIFIED')
        records=read('fact_attrition_risk',('employee_id','department_id','as_of_date','model_version','risk_band'))
        identities=Counter((r['employee_id'],r['as_of_date'],r['model_version']) for r in records)
        groups=defaultdict(list)
        for r in records: groups[r['department_id'],r['as_of_date'],r['model_version']].append(r)
        for key,rows in groups.items():
            n=len({r['employee_id'] for r in rows if r['risk_band']=='High'});d=len({r['employee_id'] for r in rows})
            missing=sum(r['risk_band'] is None for r in rows)
            invalid=sum(r['risk_band'] is not None and r['risk_band'] not in ('High','Medium','Low') or identities[r['employee_id'],r['as_of_date'],r['model_version']]>1 for r in rows)
            status='MISSING_INPUT' if missing else 'INVALID_SOURCE' if invalid else 'ZERO_DENOMINATOR' if d==0 else 'AVAILABLE'
            result['M27'][key]=dict(value=ratio(n,d,status),calculation_status=status,numerator=n,denominator=d,contributor_count=d,
                source_rows=len(rows),missing_input_rows=missing,invalid_source_rows=invalid,
                privacy_status='BELOW_MINIMUM' if d<10 else 'MINIMUM_MET_PENDING_B5',population_basis='ACCEPTED_PREDICTIONS_ONLY')
        actuals={(r['department_id'],r['month_start_date']):r['headcount_end'] for r in
                 read('fact_headcount_monthly',('department_id','month_start_date','headcount_end'))}
        groups=defaultdict(list)
        for r in read('fact_forecast',('metric','department_id','forecast_month','forecast_value','trained_through','model_version')):
            if r['metric']=='headcount_end' and r['department_id']!='ALL':
                groups[r['department_id'],r['forecast_month'],r['model_version'],r['trained_through']].append(r)
        points={}
        for key,rows in groups.items():
            forecast=min((r['forecast_value'] for r in rows if r['forecast_value'] is not None),default=None)
            actual=actuals.get(key[:2]);missing=sum(r['forecast_value'] is None for r in rows)
            negative=any(r['forecast_value'] is not None and r['forecast_value']<0 for r in rows)
            try: cutoff=date.fromisoformat(key[3]+'-01') if re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])',key[3]) else None
            except ValueError: cutoff=None
            invalid=len(rows)>1 or negative or actual is not None and actual<0 or cutoff is None or cutoff>=key[1]
            error=abs(Decimal(actual)-forecast)/Decimal(actual) if len(rows)==1 and not missing and not negative and actual is not None and actual>0 else None
            points[key]=dict(actual=actual,forecast=forecast,source_rows=len(rows),missing_input_rows=missing,
                invalid_source_rows=int(invalid),missing_actual_months=int(actual is None),zero_actual_months=int(actual==0),error=error)
        for key,p in points.items():
            idx=key[1].year*12+key[1].month-1-11
            start=date(idx//12,idx%12+1,1)
            window=[v for k,v in points.items() if (k[0],k[2],k[3])==(key[0],key[2],key[3]) and start<=k[1]<=key[1]]
            n=knownsum(v['error'] for v in window);d=len(window)
            counts={f:sum(v[f] for v in window) for f in ('missing_input_rows','invalid_source_rows','missing_actual_months','zero_actual_months')}
            status=('INVALID_SOURCE' if counts['invalid_source_rows'] else 'MISSING_INPUT' if counts['missing_input_rows'] else
                    'MISSING_ACTUAL' if counts['missing_actual_months'] else 'ZERO_DENOMINATOR' if counts['zero_actual_months'] else 'AVAILABLE_PROVISIONAL')
            result['M28'][key]=dict(value=ratio(n,d,status),calculation_status=status,numerator=n,denominator=d,
                actual=p['actual'],forecast=p['forecast'],point_absolute_percentage_error=None if p['error'] is None else p['error']*100,
                window_start=start,window_end=key[1],forecast_months=d,source_rows=p['source_rows'],**counts,
                evaluation_policy='OBSERVED_FORECAST_MONTHS_TRAILING_12M_SAME_MODEL_AND_TRAINING_VINTAGE_PENDING_APPROVAL')
    return result
