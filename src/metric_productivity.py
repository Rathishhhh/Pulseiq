"""B4 accepted-source contracts and privileged productivity/AI result shapes."""

from .dq import exists
from .metric_inputs import MetricInputError


B4_GRAINS = {**{m: ('team_id', 'sprint_id') for m in ('M22','M23','M24','M25')},
    'M26': ('source_dataset','month_start_date'),
    'M27': ('department_id','as_of_date','model_version'),
    'M28': ('department_id','month_start_date','model_version','trained_through')}
TASK_COMMON = ('team_id','sprint_id','sprint_end','value','calculation_status',
               'numerator','denominator','contributor_count','source_rows',
               'missing_input_rows','invalid_source_rows','privacy_status','population_basis')
B4_COLUMNS = {m: TASK_COMMON for m in ('M22','M23','M24','M25')}
B4_COLUMNS.update({
    'M26': ('source_dataset','month_start_date','value','calculation_status','numerator','denominator',
        'source_rows','missing_input_rows','invalid_source_rows','model_versions','scoring_runs','population_basis'),
    'M27': ('department_id','as_of_date','model_version','value','calculation_status','numerator','denominator',
        'contributor_count','source_rows','missing_input_rows','invalid_source_rows','privacy_status','population_basis'),
    'M28': ('department_id','month_start_date','model_version','trained_through','value','calculation_status',
        'numerator','denominator','actual','forecast','point_absolute_percentage_error','window_start',
        'window_end','forecast_months','source_rows','missing_input_rows','invalid_source_rows',
        'missing_actual_months','zero_actual_months','evaluation_policy'),
})


def validate_b4_sources(con):
    required = {
        'fact_task': dict(task_id='VARCHAR',team_id='VARCHAR',sprint_id='VARCHAR',assignee_employee_id='VARCHAR',
            status='VARCHAR',story_points='BIGINT',created_date='DATE',started_date='DATE',completed_date='DATE',
            due_date='DATE',completed_on_time='VARCHAR'),
        'dim_team': dict(team_id='VARCHAR'),
        'dim_sprint': dict(sprint_id='VARCHAR',start_date='DATE',end_date='DATE'),
        'dim_department': dict(department_id='VARCHAR'),
        'employee_identity': dict(employee_id='VARCHAR'),
        'fact_anomaly': dict(result_id='VARCHAR',source_dataset='VARCHAR',record_id='VARCHAR',period='DATE',
            flagged='VARCHAR',model_version='VARCHAR',scored_at='TIMESTAMP WITH TIME ZONE'),
        'fact_attrition_risk': dict(prediction_id='VARCHAR',employee_id='VARCHAR',employee_key='BIGINT',
            department_id='VARCHAR',as_of_date='DATE',risk_band='VARCHAR',model_version='VARCHAR'),
        'fact_forecast': dict(forecast_id='VARCHAR',metric='VARCHAR',department_id='VARCHAR',forecast_month='DATE',
            forecast_value='DECIMAL',trained_through='VARCHAR',model_version='VARCHAR'),
    }
    for table, fields in required.items():
        if not exists(con,'dw.'+table):
            raise MetricInputError(f'Missing B4 accepted source: dw.{table}')
        actual = {r[0]:r[1] for r in con.execute(f'DESCRIBE dw.{table}').fetchall()}
        if any(f not in actual or (not actual[f].startswith('DECIMAL(') if kind=='DECIMAL'
                                  else actual[f]!=kind) for f,kind in fields.items()):
            raise MetricInputError(f'Incompatible B4 source contract: dw.{table}')
    for table,key in [('fact_task','task_id'),('dim_team','team_id'),('dim_sprint','sprint_id'),
        ('dim_department','department_id'),('employee_identity','employee_id'),('fact_anomaly','result_id'),
        ('fact_attrition_risk','prediction_id'),('fact_forecast','forecast_id')]:
        if con.execute(f'''SELECT count(*) FROM (SELECT {key} FROM dw.{table} GROUP BY 1
            HAVING count(*)>1 OR {key} IS NULL OR {key}='')''').fetchone()[0]:
            raise MetricInputError(f'Invalid B4 physical identity: dw.{table}')
    checks = [
        ('''SELECT count(*) FROM dw.fact_task t LEFT JOIN dw.dim_team g USING(team_id)
            LEFT JOIN dw.dim_sprint s USING(sprint_id)
            LEFT JOIN dw.employee_identity e ON e.employee_id=t.assignee_employee_id
            WHERE g.team_id IS NULL OR s.sprint_id IS NULL OR e.employee_id IS NULL''',
         'Unsafe task team/sprint/assignee identity relationship'),
        ('''SELECT count(*) FROM dw.dim_sprint WHERE start_date IS NULL OR end_date IS NULL OR start_date>end_date''',
         'Invalid sprint calendar'),
        ('''SELECT count(*) FROM dw.fact_anomaly WHERE source_dataset IS NULL OR source_dataset=''
            OR record_id IS NULL OR record_id='' OR period IS NULL
            OR period NOT IN (date_trunc('month',period),last_day(period))''',
         'Undefined anomaly source/month identity'),
        ('''SELECT count(*) FROM dw.fact_attrition_risk r LEFT JOIN dw.dim_employee e USING(employee_key)
            LEFT JOIN dw.dim_department d ON d.department_id=r.department_id WHERE e.employee_key IS NULL
            OR r.employee_id IS DISTINCT FROM e.employee_id OR r.department_id IS DISTINCT FROM e.department_id
            OR d.department_id IS NULL OR r.as_of_date IS NULL
            OR r.as_of_date<e.hire_date OR (e.exit_date IS NOT NULL AND r.as_of_date>e.exit_date)
            OR r.as_of_date NOT BETWEEN e.valid_from AND e.valid_to
            OR r.model_version IS NULL OR r.model_version='' ''',
         'Unsafe accepted prediction snapshot/employee-version attribution'),
        ('''SELECT count(*) FROM dw.fact_forecast f LEFT JOIN dw.dim_department d USING(department_id)
            WHERE (d.department_id IS NULL AND f.department_id IS DISTINCT FROM 'ALL')
            OR f.forecast_month IS NULL OR f.forecast_month<>date_trunc('month',f.forecast_month)
            OR f.metric IS NULL OR f.metric NOT IN ('headcount_end','attrition_rate_monthly_pct')
            OR f.model_version IS NULL OR f.model_version='' OR f.trained_through IS NULL''',
         'Undefined forecast scope/month/model identity'),
    ]
    for sql,message in checks:
        if con.execute(sql).fetchone()[0]:
            raise MetricInputError(message)


def b4_source_summary(con):
    """Counts/reasons only; no employee prediction details leave this audit."""
    tasks=con.execute('SELECT count(*),count(*) FILTER(WHERE due_date IS DISTINCT FROM s.end_date) FROM dw.fact_task t JOIN dw.dim_sprint s USING(sprint_id)').fetchone()
    risk=con.execute('SELECT count(*) FROM dw.fact_attrition_risk').fetchone()[0]
    anomaly=con.execute("SELECT count(*),count(*) FILTER(WHERE flagged='Y') FROM dw.fact_anomaly").fetchone()
    pairs=con.execute('''SELECT count(*),count(*) FILTER(WHERE h.month_start_date IS NOT NULL)
        FROM dw.fact_forecast f LEFT JOIN dw.fact_headcount_monthly h
          ON h.department_id=f.department_id AND h.month_start_date=f.forecast_month
        WHERE f.metric='headcount_end' AND f.department_id<>'ALL' ''').fetchone()
    return dict(task_rows=tasks[0],task_due_sprint_end_conflicts=tasks[1],task_population='SAMPLE_FEED',
        supplied_anomaly_rows=anomaly[0],flagged_anomaly_rows=anomaly[1],
        anomaly_coverage='SUPPLIED_SCORED_RESULTS_ONLY_COVERAGE_UNVERIFIED',
        accepted_risk_rows=risk,risk_availability_reason='NO_ACCEPTED_PREDICTIONS' if not risk else 'ACCEPTED_SNAPSHOT_COHORTS',
        department_headcount_forecasts=pairs[0],matched_actual_periods=pairs[1],
        forecast_availability_reason='NO_MATCHING_ACTUALS' if pairs[0] and not pairs[1] else 'NO_DATA' if not pairs[0] else 'CHECK_WINDOW_COVERAGE')
