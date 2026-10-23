"""Independent B4 fixtures, safe unavailable results and governed deployment."""

from datetime import date
from decimal import Decimal
import csv
import json
from shutil import copyfile, copytree

import duckdb
from openpyxl import load_workbook
import pytest
import pandas as pd

from test_metrics import history_db, fetch, metrics_snapshot, dictionary_project, edit_csv
from test_metrics_b2 import payroll_db
from test_metrics_b3 import finance_db
from src.dq import data_fingerprint
from src.contracts import read_contracts
from src.etl import ROOT
from src.validation import read_csv, validate
from src.dq_privacy import SURFACES, private_metric
from src.metric_catalog import B4_IDS, HEADER, MetricDefinitionError, load_metric_dictionary
from src.metric_inputs import MetricInputError
from src.metrics import MAIN_DATABASE, SQL_DIR, MetricDeploymentError, MetricReleaseBlocked, deploy_metrics, query_metric
from src.verify_metrics import verify_metrics, _quality_snapshot


@pytest.fixture
def productivity_db(finance_db):
    with duckdb.connect(str(finance_db)) as c:
        c.execute("CREATE TABLE dw.dim_team AS SELECT * FROM (VALUES ('T1'),('T2')) t(team_id)")
        c.execute("CREATE TABLE dw.dim_department AS SELECT * FROM (VALUES ('A'),('B'),('C'),('D')) t(department_id)")
        c.execute("CREATE TABLE dw.dim_sprint(sprint_id VARCHAR,start_date DATE,end_date DATE)")
        c.execute("INSERT INTO dw.dim_sprint VALUES ('S1','2024-01-01','2024-01-31'),('S2','2024-02-01','2024-02-29')")
        c.execute('''CREATE TABLE dw.fact_task(task_id VARCHAR,team_id VARCHAR,sprint_id VARCHAR,
            assignee_employee_id VARCHAR,status VARCHAR,story_points BIGINT,created_date DATE,
            started_date DATE,completed_date DATE,due_date DATE,completed_on_time VARCHAR)''')
        rows=[('D1','T1','S1','Done',1,'2024-01-10','2024-01-10','Y'),
              ('D2','T1','S1','Done',2,'2024-01-29','2024-01-30','Y'),
              ('D3','T1','S1','Done',3,'2024-01-28','2024-01-31','Y'),
              ('D4','T1','S1','Done',5,'2024-01-27','2024-02-01','N'),
              ('D5','T1','S1','Done',8,'2024-01-28','2024-01-30','Y'),
              ('IP','T1','S1','In Progress',13,'2024-01-10',None,None),
              ('BL','T1','S1','Blocked',13,'2024-01-10',None,None),
              ('TD','T1','S1','To Do',13,None,None,None),
              ('CA','T1','S1','Cancelled',13,'2024-01-10',None,None),
              ('B1','T2','S1','Done',2,'2024-01-10','2024-01-12','Y'),
              ('B2','T2','S1','Done',3,'2024-01-10','2024-01-14','Y'),
              ('B3','T2','S1','In Progress',13,'2024-01-10',None,None),
              ('C2','T1','S2','Cancelled',13,'2024-02-10',None,None)]
        for identity,team,sprint,status,points,start,end,flag in rows:
            c.execute('INSERT INTO dw.fact_task VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                [identity,team,sprint,'E1',status,points,'2024-01-01',start,end,'2024-01-31' if sprint=='S1' else '2024-02-29',flag])
        # Risk cohorts represent separately accepted prediction snapshots, not
        # a mixed-date incoming batch or a replay of quarantined real records.
        for i in range(18):
            dept='C' if i<10 else 'D'
            c.execute("INSERT INTO dw.dim_employee VALUES (?,?,?,'2025-01-01',NULL,'2025-01-01','9999-12-31','Permanent','R')",[1000+i,f'R{i}',dept])
        c.execute('''CREATE TABLE dw.fact_anomaly(result_id VARCHAR,source_dataset VARCHAR,record_id VARCHAR,
            period DATE,flagged VARCHAR,model_version VARCHAR,scored_at TIMESTAMPTZ)''')
        c.execute("""INSERT INTO dw.fact_anomaly VALUES
            ('A1','attendance','X1','2024-01-01','Y','v1','2024-03-01 00:00:00+00'),
            ('A2','attendance','X2','2024-01-01','N','v1','2024-03-01 00:00:00+00'),
            ('A3','attendance','X1','2024-01-01','Y','v2','2024-03-01 00:00:00+00'),
            ('A4','payroll','X3','2024-01-01','Y','v1','2024-03-01 00:00:00+00'),
            ('A5','attendance','X4','2024-02-01','N','v1','2024-03-01 00:00:00+00')""")
        c.execute('''CREATE TABLE dw.fact_attrition_risk(prediction_id VARCHAR,employee_id VARCHAR,
            employee_key BIGINT,department_id VARCHAR,as_of_date DATE,risk_band VARCHAR,model_version VARCHAR,
            risk_score_12m DECIMAL(38,3),as_of_date_key BIGINT,top_reason_1 VARCHAR,top_reason_2 VARCHAR,
            top_reason_3 VARCHAR,model_note VARCHAR)''')
        for i in range(18):
            band='High' if i in (0,1,10) else 'Medium' if i in (2,3,4) else 'Low'
            c.execute("INSERT INTO dw.fact_attrition_risk VALUES (?,?,?,?,'2026-09-30',?,'risk-v1',?,20260930,'r1','r2','r3','Synthetic accepted support signal')",
                [f'AR-{1000+i:04}',f'R{i}',1000+i,'C' if i<10 else 'D',band,Decimal('.9' if band=='High' else '.5' if band=='Medium' else '.1')])
        c.execute('''CREATE TABLE dw.fact_forecast(forecast_id VARCHAR,metric VARCHAR,department_id VARCHAR,
            forecast_month DATE,forecast_value DECIMAL(38,4),trained_through VARCHAR,model_version VARCHAR)''')
        c.execute("""INSERT INTO dw.fact_forecast VALUES
            ('F1','headcount_end','A','2024-01-01',2,'2023-12','v1'),
            ('F2','headcount_end','A','2024-02-01',2,'2023-12','v1'),
            ('F3','headcount_end','A','2024-03-01',0.5,'2023-12','v1'),
            ('F4','headcount_end','B','2024-02-01',3,'2023-12','v1'),
            ('F5','headcount_end','B','2024-03-01',1,'2023-12','v1'),
            ('F6','headcount_end','A','2024-01-01',1,'2023-12','v2'),
            ('F7','headcount_end','A','2024-01-01',3,'2023-11','v1'),
            ('ALL','headcount_end','ALL','2024-01-01',500,'2023-12','v1'),
            ('OTHER','attrition_rate_monthly_pct','ALL','2024-01-01',50,'2023-12','v1')""")
    return finance_db


def test_task_formulas_units_and_exact_components(productivity_db):
    deploy_metrics(productivity_db,stage='B4')
    for mid,n,d,value in [('M22',5,8,62.5),('M23',4,5,80),('M24',19,5,19),('M25',11,5,2.2)]:
        row=fetch(productivity_db,f"SELECT numerator,denominator,value,calculation_status,source_rows FROM metrics.{mid.lower()} WHERE team_id='T1' AND sprint_id='S1'")[0]
        assert row==(n,d,pytest.approx(value),'AVAILABLE_PROVISIONAL',9)
    assert fetch(productivity_db,"SELECT value FROM metrics.m25 WHERE team_id='T2'")==[(3.0,)]
    assert fetch(productivity_db,"SELECT value FROM metrics.m24 WHERE team_id='T2'")==[(5,)]


def test_all_cancelled_population_zero_denominators_and_zero_velocity(productivity_db):
    deploy_metrics(productivity_db,stage='B4')
    for mid in ('M22','M23','M25'):
        assert fetch(productivity_db,f"SELECT value,calculation_status,denominator FROM metrics.{mid.lower()} WHERE sprint_id='S2'")==[(None,'ZERO_DENOMINATOR',0)]
    assert fetch(productivity_db,"SELECT value FROM metrics.m24 WHERE sprint_id='S2'")==[(0,)]


@pytest.mark.parametrize('mid',['M22','M23','M25'])
def test_task_privacy_counts_eligible_tasks_at_five_and_below(productivity_db,mid):
    with duckdb.connect(str(productivity_db)) as c:
        c.execute("UPDATE dw.fact_task SET status='Cancelled' WHERE task_id IN ('IP','BL','TD')")
    deploy_metrics(productivity_db,stage='B4')
    assert fetch(productivity_db,f"SELECT contributor_count,privacy_status FROM metrics.{mid.lower()} WHERE team_id='T1' AND sprint_id='S1'")==[(5,'MINIMUM_MET_PENDING_B5')]
    with duckdb.connect(str(productivity_db)) as c: c.execute("UPDATE dw.fact_task SET status='Cancelled' WHERE task_id='D1'")
    deploy_metrics(productivity_db,stage='B4')
    assert fetch(productivity_db,f"SELECT contributor_count,privacy_status FROM metrics.{mid.lower()} WHERE team_id='T1' AND sprint_id='S1'")==[(4,'BELOW_MINIMUM')]


@pytest.mark.parametrize('change,mids,status',[
    ("status=NULL",('M22','M23','M24','M25'),'MISSING_INPUT'),
    ("status='Invalid'",('M22','M23','M24','M25'),'INVALID_SOURCE'),
    ("completed_date=NULL",('M23','M25'),'MISSING_INPUT'),
    ("started_date=NULL",('M23','M25'),'MISSING_INPUT'),
    ("created_date=NULL",('M23','M25'),'MISSING_INPUT'),
    ("completed_date='2024-01-09'",('M23','M25'),'INVALID_SOURCE'),
    ("started_date='2023-12-31'",('M23','M25'),'INVALID_SOURCE'),
    ("completed_on_time='N'",('M23',),'INVALID_SOURCE'),
    ("completed_on_time=NULL",('M23',),'MISSING_INPUT'),
    ("completed_on_time='invalid'",('M23',),'INVALID_SOURCE'),
    ("due_date='2024-02-01'",('M23',),'INVALID_SOURCE'),
    ("due_date=NULL",('M23',),'MISSING_INPUT'),
    ("story_points=NULL",('M24',),'MISSING_INPUT'),
    ("story_points=-1",('M24',),'INVALID_SOURCE'),
])
def test_task_unsafe_inputs_block_whole_cell_without_dropping_tasks(productivity_db,change,mids,status):
    with duckdb.connect(str(productivity_db)) as c: c.execute(f"UPDATE dw.fact_task SET {change} WHERE task_id='D1'")
    r=verify_metrics(productivity_db,stage='B4')
    assert r['engineering_verification_passed'],r
    for mid in mids:
        assert fetch(productivity_db,f"SELECT value,calculation_status,source_rows FROM metrics.{mid.lower()} WHERE team_id='T1' AND sprint_id='S1'")==[(None,status,9)]


def test_zero_points_and_huge_integer_precision_are_preserved(productivity_db):
    with duckdb.connect(str(productivity_db)) as c:
        c.execute("UPDATE dw.fact_task SET story_points=0 WHERE task_id='D1'")
        c.execute("UPDATE dw.fact_task SET story_points=9007199254740993 WHERE task_id='D2'")
    deploy_metrics(productivity_db,stage='B4')
    assert fetch(productivity_db,"SELECT value FROM metrics.m24 WHERE team_id='T1' AND sprint_id='S1'")==[(9007199254741009,)]


def test_anomaly_supplied_population_models_and_percentage(productivity_db):
    deploy_metrics(productivity_db,stage='B4')
    assert fetch(productivity_db,"SELECT numerator,denominator,value,model_versions,scoring_runs FROM metrics.m26 WHERE source_dataset='attendance' AND month_start_date='2024-01-01'")==[(2,3,pytest.approx(200/3),'v1,v2',2)]
    assert fetch(productivity_db,"SELECT value FROM metrics.m26 WHERE month_start_date='2024-02-01'")==[(0.0,)]
    assert fetch(productivity_db,"SELECT population_basis,calculation_status FROM metrics.m26 LIMIT 1")==[('SUPPLIED_SCORED_RESULTS_ONLY_COVERAGE_UNVERIFIED','AVAILABLE_PROVISIONAL')]


@pytest.mark.parametrize('duplicate',[False,True])
def test_anomaly_contract_month_start_and_end_share_one_month(productivity_db,duplicate):
    with duckdb.connect(str(productivity_db)) as c:
        c.execute("UPDATE dw.fact_anomaly SET period='2024-01-31' WHERE result_id='A2'")
        if duplicate:
            c.execute("INSERT INTO dw.fact_anomaly SELECT 'AN-9000',source_dataset,record_id,DATE '2024-01-31',flagged,model_version,scored_at FROM dw.fact_anomaly WHERE result_id='A1'")
    r=verify_metrics(productivity_db,stage='B4');assert r['engineering_verification_passed'],r
    expected=(None,'INVALID_SOURCE',4) if duplicate else (pytest.approx(200/3),'AVAILABLE_PROVISIONAL',3)
    assert fetch(productivity_db,"SELECT value,calculation_status,denominator FROM metrics.m26 WHERE source_dataset='attendance' AND month_start_date='2024-01-01'")==[expected]


@pytest.mark.parametrize('change,status',[("flagged=NULL",'MISSING_INPUT'),("flagged='invalid'",'INVALID_SOURCE'),
    ("model_version=NULL",'MISSING_INPUT'),("scored_at=NULL",'MISSING_INPUT')])
def test_invalid_anomaly_flags_or_metadata_not_silently_removed(productivity_db,change,status):
    with duckdb.connect(str(productivity_db)) as c: c.execute(f"UPDATE dw.fact_anomaly SET {change} WHERE result_id='A1'")
    r=verify_metrics(productivity_db,stage='B4');assert r['engineering_verification_passed'],r
    assert fetch(productivity_db,"SELECT value,calculation_status,denominator FROM metrics.m26 WHERE source_dataset='attendance' AND month_start_date='2024-01-01'")==[(None,status,3)]


def test_duplicate_scoring_event_with_new_result_id_blocks_cell(productivity_db):
    with duckdb.connect(str(productivity_db)) as c:
        c.execute("INSERT INTO dw.fact_anomaly SELECT 'DUP',source_dataset,record_id,period,flagged,model_version,scored_at FROM dw.fact_anomaly WHERE result_id='A1'")
    r=verify_metrics(productivity_db,stage='B4');assert r['engineering_verification_passed'],r
    assert fetch(productivity_db,"SELECT value,calculation_status,invalid_source_rows FROM metrics.m26 WHERE source_dataset='attendance' AND month_start_date='2024-01-01'")==[(None,'INVALID_SOURCE',2)]


def test_risk_accepted_cohort_thresholds_and_no_employee_projection(productivity_db):
    deploy_metrics(productivity_db,stage='B4')
    assert fetch(productivity_db,'SELECT department_id,numerator,denominator,value,privacy_status FROM metrics.m27 ORDER BY 1')==[
        ('C',2,10,20.0,'MINIMUM_MET_PENDING_B5'),('D',1,8,12.5,'BELOW_MINIMUM')]
    assert not {'employee_id','employee_key','employee_name','risk_score_12m'} & {r[0] for r in fetch(productivity_db,'DESCRIBE metrics.m27')}


def test_synthetic_risk_fixture_passes_unchanged_pq01_contract(productivity_db,tmp_path):
    contracts=read_contracts(ROOT/'03_Data/PulseIQ_Dataset.xlsx',read_csv(ROOT/'03_Data/csv/data_contracts.csv').values)['fact_attrition_risk']
    fields=[c.name for c in contracts]
    with duckdb.connect(str(productivity_db),read_only=True) as c:
        rows=c.execute('SELECT '+','.join(fields)+' FROM dw.fact_attrition_risk').fetchall()
        employees=c.execute('SELECT employee_id,hire_date,exit_date FROM dw.dim_employee').fetchall()
        departments=c.execute('SELECT department_id FROM dw.dim_department').fetchall()
    path=tmp_path/'accepted-risk.csv'
    with path.open('w',encoding='utf-8',newline='') as f:
        writer=csv.writer(f);writer.writerow(fields);writer.writerows(rows)
    context=dict(dim_employee=pd.DataFrame([[str(v) if v is not None else '' for v in r] for r in employees],columns=['employee_id','hire_date','exit_date']),
                 dim_department=pd.DataFrame(departments,columns=['department_id']))
    result=validate(read_csv(path),contracts,context)
    assert result.accepted==list(range(18)) and not result.rejected, result.reasons


def test_prediction_exit_date_is_inclusive_like_existing_contract(productivity_db):
    with duckdb.connect(str(productivity_db)) as c:
        c.execute("UPDATE dw.dim_employee SET exit_date='2026-09-30',valid_to='2026-09-30' WHERE employee_id='R0'")
    r=verify_metrics(productivity_db,stage='B4');assert r['engineering_verification_passed'],r
    assert fetch(productivity_db,"SELECT value FROM metrics.m27 WHERE department_id='C'")==[(20.0,)]
    with duckdb.connect(str(productivity_db)) as c:
        c.execute("UPDATE dw.fact_attrition_risk SET as_of_date='2026-10-01' WHERE prediction_id='AR-1000'")
    with pytest.raises(MetricInputError): deploy_metrics(productivity_db,stage='B4')


def test_risk_multiple_snapshots_and_models_do_not_combine_people(productivity_db):
    with duckdb.connect(str(productivity_db)) as c:
        c.execute("INSERT INTO dw.fact_attrition_risk SELECT 'AR-'||cast(cast(substr(prediction_id,4) AS INTEGER)+100 AS VARCHAR),employee_id,employee_key,department_id,as_of_date,'Low','risk-v2',0.1,as_of_date_key,top_reason_1,top_reason_2,top_reason_3,model_note FROM dw.fact_attrition_risk WHERE department_id='C'")
        c.execute("INSERT INTO dw.fact_attrition_risk SELECT 'AR-'||cast(cast(substr(prediction_id,4) AS INTEGER)+200 AS VARCHAR),employee_id,employee_key,department_id,DATE '2026-10-31','Low',model_version,0.1,20261031,top_reason_1,top_reason_2,top_reason_3,model_note FROM dw.fact_attrition_risk WHERE department_id='C' AND model_version='risk-v1'")
    r=verify_metrics(productivity_db,stage='B4');assert r['engineering_verification_passed'],r
    assert fetch(productivity_db,"SELECT denominator,value FROM metrics.m27 WHERE department_id='C' ORDER BY as_of_date,model_version")==[(10,20.0),(10,0.0),(10,0.0)]


@pytest.mark.parametrize('change,status',[("risk_band=NULL",'MISSING_INPUT'),("risk_band='Unknown'",'INVALID_SOURCE'),('duplicate','INVALID_SOURCE')])
def test_risk_ambiguous_predictions_are_not_latest_deduplicated(productivity_db,change,status):
    with duckdb.connect(str(productivity_db)) as c:
        if change=='duplicate':
            c.execute("INSERT INTO dw.fact_attrition_risk SELECT 'AR-9000',employee_id,employee_key,department_id,as_of_date,'Low',model_version,0.1,as_of_date_key,top_reason_1,top_reason_2,top_reason_3,model_note FROM dw.fact_attrition_risk WHERE prediction_id='AR-1000'")
        else: c.execute(f"UPDATE dw.fact_attrition_risk SET {change} WHERE prediction_id='AR-1000'")
    r=verify_metrics(productivity_db,stage='B4');assert r['engineering_verification_passed'],r
    assert fetch(productivity_db,"SELECT value,calculation_status,denominator FROM metrics.m27 WHERE department_id='C'")==[(None,status,10)]


def test_mape_exact_over_under_and_separate_vintages(productivity_db):
    r=verify_metrics(productivity_db,stage='B4');assert r['engineering_verification_passed'],r
    assert fetch(productivity_db,"SELECT month_start_date,point_absolute_percentage_error,value,denominator FROM metrics.m28 WHERE department_id='A' AND model_version='v1' AND trained_through='2023-12' ORDER BY 1")==[
        (date(2024,1,1),0.0,0.0,1),(date(2024,2,1),100.0,50.0,2),(date(2024,3,1),50.0,50.0,3)]
    assert fetch(productivity_db,"SELECT value FROM metrics.m28 WHERE department_id='B' ORDER BY month_start_date")==[(50.0,),(50.0,)]
    assert fetch(productivity_db,"SELECT value,denominator FROM metrics.m28 WHERE model_version='v2' OR trained_through='2023-11'")==[(50.0,1),(50.0,1)]
    assert fetch(productivity_db,"SELECT count(*) FROM metrics.m28 WHERE department_id='ALL'")==[(0,)]


def test_mape_rolling_calendar_window_excludes_old_forecast(productivity_db):
    with duckdb.connect(str(productivity_db)) as c:
        c.execute("INSERT INTO dw.fact_forecast VALUES ('NEXT','headcount_end','A','2025-01-01',2,'2023-12','v1')")
        c.execute("INSERT INTO dw.dim_date VALUES (20250131,'2025-01-31')")
        c.execute("INSERT INTO dw.fact_headcount_monthly VALUES (20250131,'2025-01-01','A',1,0,0,0,1)")
    r=verify_metrics(productivity_db,stage='B4');assert r['engineering_verification_passed'],r
    assert fetch(productivity_db,"SELECT denominator,value,window_start FROM metrics.m28 WHERE month_start_date='2025-01-01'")==[(3,pytest.approx(250/3),date(2024,2,1))]


@pytest.mark.parametrize('change,status',[("forecast_value=NULL",'MISSING_INPUT'),("forecast_value=-1",'INVALID_SOURCE'),
    ("trained_through='2024-01'",'INVALID_SOURCE'),("trained_through='bad'",'INVALID_SOURCE'),('duplicate','INVALID_SOURCE'),
    ('zero_actual','ZERO_DENOMINATOR'),('null_actual','MISSING_ACTUAL'),('missing_actual','MISSING_ACTUAL')])
def test_mape_unsafe_pair_blocks_whole_window(productivity_db,change,status):
    with duckdb.connect(str(productivity_db)) as c:
        if change=='duplicate': c.execute("INSERT INTO dw.fact_forecast SELECT 'DUP',metric,department_id,forecast_month,forecast_value,trained_through,model_version FROM dw.fact_forecast WHERE forecast_id='F1'")
        elif change=='zero_actual': c.execute("INSERT INTO dw.fact_forecast VALUES ('ZERO','headcount_end','B','2024-01-01',1,'2023-12','v1')")
        elif change=='null_actual': c.execute("UPDATE dw.fact_headcount_monthly SET headcount_end=NULL WHERE department_id='A' AND month_start_date='2024-01-01'")
        elif change=='missing_actual':
            c.execute("DELETE FROM dw.fact_headcount_monthly WHERE department_id='A' AND month_start_date='2024-01-01'")
        else: c.execute(f"UPDATE dw.fact_forecast SET {change} WHERE forecast_id='F1'")
    r=verify_metrics(productivity_db,stage='B4');assert r['engineering_verification_passed'],r
    dept='B' if change=='zero_actual' else 'A'
    assert fetch(productivity_db,f"SELECT value,calculation_status FROM metrics.m28 WHERE department_id='{dept}' AND month_start_date='2024-01-01' AND model_version='v1' AND trained_through IN ('2023-12','2024-01','bad')")==[(None,status)]
    if change not in ('trained_through=\'2024-01\'','trained_through=\'bad\''):
        assert all(row==(None,status) for row in fetch(productivity_db,f"SELECT value,calculation_status FROM metrics.m28 WHERE department_id='{dept}' AND model_version='v1' AND trained_through='2023-12'"))


def test_empty_accepted_feeds_never_fabricate_zero_risk_or_forecast_accuracy(productivity_db):
    with duckdb.connect(str(productivity_db)) as c:
        for t in ('fact_task','fact_anomaly','fact_attrition_risk','fact_forecast'): c.execute('DELETE FROM dw.'+t)
    r=verify_metrics(productivity_db,stage='B4');assert r['engineering_verification_passed'],r
    assert all(r['deployment']['availability'][m]=='NO_DATA' for m in B4_IDS)
    assert r['deployment']['productivity_ai_sources']['risk_availability_reason']=='NO_ACCEPTED_PREDICTIONS'
    assert all(fetch(productivity_db,f'SELECT count(*) FROM metrics.{m.lower()}')==[(0,)] for m in B4_IDS)


@pytest.mark.parametrize('change',[
    "INSERT INTO dw.fact_task SELECT * FROM dw.fact_task WHERE task_id='D1'",
    "INSERT INTO dw.dim_sprint SELECT * FROM dw.dim_sprint WHERE sprint_id='S1'",
    "INSERT INTO dw.fact_anomaly SELECT * FROM dw.fact_anomaly WHERE result_id='A1'",
    "INSERT INTO dw.fact_attrition_risk SELECT * FROM dw.fact_attrition_risk WHERE prediction_id='AR-1000'",
    "INSERT INTO dw.fact_forecast SELECT * FROM dw.fact_forecast WHERE forecast_id='F1'",
    "UPDATE dw.fact_task SET sprint_id='missing' WHERE task_id='D1'",
    "UPDATE dw.fact_task SET assignee_employee_id='missing' WHERE task_id='D1'",
    "UPDATE dw.fact_attrition_risk SET department_id='D' WHERE prediction_id='AR-1000'",
    "UPDATE dw.fact_anomaly SET period=NULL WHERE result_id='A1'",
    "DROP TABLE dw.fact_attrition_risk",
])
def test_bad_physical_identity_or_mapping_rejects_atomic_deployment(productivity_db,change):
    deploy_metrics(productivity_db,stage='B3');before=metrics_snapshot(productivity_db)
    with duckdb.connect(str(productivity_db)) as c: c.execute(change)
    with pytest.raises(MetricInputError): deploy_metrics(productivity_db,stage='B4')
    assert metrics_snapshot(productivity_db)==before


@pytest.mark.parametrize('stage',[None,'B1','B2','B3','B4'])
def test_late_failure_rolls_back_new_and_replaced_views_catalog_context(productivity_db,tmp_path,stage):
    if stage: deploy_metrics(productivity_db,stage=stage)
    before=metrics_snapshot(productivity_db)
    sql_dir=tmp_path/'bad';copytree(SQL_DIR,sql_dir)
    revenue=sql_dir/'M16.sql';revenue.write_text(revenue.read_text().replace('-sum(','-2*sum('),encoding='utf-8')
    (sql_dir/'M28.sql').write_text('SELECT * FROM dw.missing_b4',encoding='utf-8')
    with pytest.raises(duckdb.Error): deploy_metrics(productivity_db,stage='B4',sql_dir=sql_dir,report_date='2026-10-01')
    assert metrics_snapshot(productivity_db)==before


def test_upgrade_preserves_prior_21_values_quality_and_repeatability(productivity_db):
    deploy_metrics(productivity_db,stage='B3')
    prior={i:fetch(productivity_db,f'SELECT * FROM metrics.m{i:02} ORDER BY ALL') for i in range(1,22)}
    with duckdb.connect(str(productivity_db)) as c: upstream=data_fingerprint(c);quality=_quality_snapshot(c)
    first=deploy_metrics(productivity_db,stage='B4');before=metrics_snapshot(productivity_db)
    assert first==deploy_metrics(productivity_db,stage='B4') and before==metrics_snapshot(productivity_db)
    assert prior=={i:fetch(productivity_db,f'SELECT * FROM metrics.m{i:02} ORDER BY ALL') for i in prior}
    with duckdb.connect(str(productivity_db)) as c: assert upstream==data_fingerprint(c) and quality==_quality_snapshot(c)
    with pytest.raises(MetricDeploymentError): deploy_metrics(productivity_db,stage='B3')
    assert before==metrics_snapshot(productivity_db)


def test_catalog_all_28_metadata_and_blocked_reporting(productivity_db):
    r=deploy_metrics(productivity_db,stage='B4')
    assert len(r['deployed_metric_views'])==28 and len(r['implemented'])==28 and r['partial_implementation']==[]
    rows=fetch(productivity_db,'SELECT metric_id,implementation_status,release_status,minimum_subjects,count_unit,implementation_stage FROM metrics.metric_catalog ORDER BY 1')
    assert len(rows)==28 and sum(r[1]=='IMPLEMENTED' for r in rows)==28 and rows[19][1]=='IMPLEMENTED'
    assert all(r[2]=='BLOCKED_B4' for r in rows)
    assert [r[3:5] for r in rows[21:]]==[(5,'tasks'),(5,'tasks'),(None,'not_applicable'),(5,'tasks'),(None,'not_applicable'),(10,'employees'),(None,'not_applicable')]
    assert all(r[-1]=='B4' for r in rows[21:])
    with duckdb.connect(str(productivity_db)) as c: c.execute("UPDATE metrics.metric_metadata SET release_status='ALLOW'")
    for mid in B4_IDS:
        with pytest.raises(MetricReleaseBlocked): query_metric(productivity_db,mid,group_by=('employee_id',))
    assert set(SURFACES)=={'M09','M22'}


def test_existing_m22_privacy_adapter_convention_and_threshold_unchanged(productivity_db):
    with duckdb.connect(str(productivity_db)) as c:
        c.execute('CREATE SCHEMA raw')
        c.execute("CREATE TABLE raw.metric_dictionary AS SELECT * FROM (VALUES ('M22','5 tasks')) t(metric_id,minimum_group_size)")
        assert private_metric(c,'M22',('team_id','sprint_id'))==[dict(team_id='T1',sprint_id='S1',value=62.5)]
    deploy_metrics(productivity_db,stage='B4')
    assert fetch(productivity_db,"SELECT value FROM metrics.m22 WHERE team_id='T1' AND sprint_id='S1'")==[(62.5,)]


@pytest.mark.parametrize('mid',B4_IDS)
def test_dictionary_formula_drift_requires_review(dictionary_project,mid):
    source,workbook=dictionary_project
    edit_csv(source,lambda rows: rows[int(mid[1:])-1].__setitem__('formula','Unapproved formula'))
    book=load_workbook(workbook);book['metric_dictionary'].cell(int(mid[1:])+1,HEADER.index('formula')+1,'Unapproved formula')
    book.save(workbook);book.close()
    with pytest.raises(MetricDefinitionError,match='Unreviewed B4'): load_metric_dictionary(source,workbook)


@pytest.fixture(scope='session')
def official_b4_copy(tmp_path_factory):
    database=tmp_path_factory.mktemp('pq04-b4-official')/'copy.duckdb';copyfile(MAIN_DATABASE,database)
    return database,verify_metrics(database,stage='B4')


def test_official_population_limits_and_quality_preserved(official_b4_copy):
    database,r=official_b4_copy
    assert r['engineering_verification_passed'],r
    s=r['deployment']['productivity_ai_sources']
    assert s['task_rows']==28848 and s['task_due_sprint_end_conflicts']==0
    assert s['supplied_anomaly_rows']==s['flagged_anomaly_rows']==405 and s['accepted_risk_rows']==0
    assert s['department_headcount_forecasts']==60 and s['matched_actual_periods']==0
    assert r['deployment']['governance']['full_quality_gate']=='BLOCK'
    assert fetch(database,'SELECT sum(numerator),sum(denominator) FROM metrics.m22')==[(24119,27950)]
    assert fetch(database,'SELECT count(*) FROM metrics.m26 WHERE value<>100')==[(0,)]
    assert fetch(database,'SELECT count(*) FROM metrics.m27')==[(0,)]
    assert fetch(database,"SELECT count(*) FROM metrics.m28 WHERE value IS NOT NULL OR calculation_status<>'MISSING_ACTUAL'")==[(0,)]
    assert r['deployment']['availability']['M20']=='UNAVAILABLE' and r['deployment']['availability']['M21']=='PARTIAL_INTERNAL'
