"""Explicitly SYNTHETIC valid source files; run unchanged ETL/warehouse/quality."""
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
from shutil import copyfile

from src.contracts import SOURCE_TABLES, FACT_TABLES
from src.etl import ROOT, run_pipeline
from src.warehouse import build_warehouse
from src.metrics import deploy_metrics


def build_valid_project(root):
    root = Path(root)
    source = root/'03_Data/csv'
    source.mkdir(parents=True)
    official = ROOT/'03_Data/csv'
    headers, templates = {},{}
    for table in SOURCE_TABLES:
        with (official/f'{table}.csv').open(encoding='utf-8-sig',newline='') as f:
            reader = csv.DictReader(f)
            headers[table] = reader.fieldnames
            templates[table] = next(reader,None)
        copyfile(official/f'{table}.csv',source/f'{table}.csv')
    copyfile(official.parent/'PulseIQ_Dataset.xlsx',source.parent/'PulseIQ_Dataset.xlsx')

    def row(table, **values):
        return dict(templates[table] or {}) | {k:str(v) if v is not None else '' for k,v in values.items()}

    def write(table, rows):
        with (source/f'{table}.csv').open('w',encoding='utf-8',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=headers[table]);writer.writeheader();writer.writerows(rows)

    for table in FACT_TABLES:
        write(table,[])
    employees=[]
    for dept,count in [('D01',4),('D02',5),('D03',9),('D04',10),('D05',1)]:
        for _ in range(count):
            i=len(employees)+1
            employees.append(row('dim_employee',employee_key=200000+i,employee_id=f'EMP-{1000+i:04}',
                full_name=f'Synthetic Person {i}',hire_date='2020-01-01',exit_date='',employment_status='Active',
                department_id=dept,employment_type='Permanent',valid_from='2020-01-01',valid_to='9999-12-31',
                is_current='Y',manager_id=''))
    write('dim_employee',employees)
    write('fact_headcount_monthly',[row('fact_headcount_monthly',date_key=20260930,month_start_date='2026-09-01',
        department_id=d,headcount_start=n,headcount_end=n,hires=0,exits=0,voluntary_exits=0,transfers_in=0,
        transfers_out=0,attrition_rate_monthly_pct=0) for d,n in [('D01',4),('D02',5),('D03',9),('D04',10),('D05',1)]])
    cohort=[e for e in employees if e['department_id']=='D04']
    payroll=[];attendance=[];risk=[]
    now=datetime.now(timezone.utc)
    for i,e in enumerate(cohort,1):
        common=dict(employee_id=e['employee_id'],employee_key=e['employee_key'],department_id='D04')
        payroll.append(row('fact_payroll',**common,payroll_item_id=f'PI-{i:06}',run_id='PR-2026-09',date_key=20260930,
            period_end_date='2026-09-30',role_id=e['role_id'],lop_days=0,employer_cost=100,gross_pay=90,net_pay=80,
            payable_days=30,monthly_fixed_gross=90,basic=40,hra=20,conveyance=10,medical=5,special_allowance=15,
            earned_fixed_pay=90,overtime_hours_paid=0,overtime_pay=0,variable_pay=0,
            pf_employee=5,esi_employee=0,professional_tax=0,tds=5,other_deductions=0,total_deductions=10,
            pf_employer=10,esi_employer=0,headcount_flag=1))
        attendance.append(row('fact_attendance_monthly',**common,attendance_fact_id=f'FA-{i:05}',date_key=20260930,
            period_end_date='2026-09-30',scheduled_days=20,present_days=18,half_days_unpaid=0,unpaid_absence_days=0,
            paid_leave_days=2,late_arrivals=1,attendance_rate='.9'))
        risk.append(row('fact_attrition_risk',**common,prediction_id=f'AR-{i:04}',as_of_date=now.date(),
            as_of_date_key=now.strftime('%Y%m%d'),risk_score_12m='.9' if i<=2 else '.1',
            risk_band='High' if i<=2 else 'Low',model_version='synthetic-risk-v1',model_note='SYNTHETIC CONTROLLED'))
    write('fact_payroll',payroll);write('fact_attendance_monthly',attendance);write('fact_attrition_risk',risk)
    write('fact_anomaly',[row('fact_anomaly',result_id='AN-0001',source_dataset='attendance_monthly_features',
        record_id='AF-00001',employee_id=cohort[0]['employee_id'],period='2026-09-30',period_key=20260930,
        anomaly_score='.1',flagged='N',reason_code='STATISTICAL_OUTLIER',model_version='iforest-attendance-0.1',
        scored_at=(now-timedelta(seconds=2)).strftime('%Y-%m-%d %H:%M:%S'),money_at_risk='')])
    ledger=[]
    for i,(account,debit,credit) in enumerate([('5001',1000,0),('1100',0,1000),('4001',0,1900),('1001',1900,0)],1):
        ledger.append(row('fact_ledger',line_id=f'JL-{i:06}',entry_id='JE-000001' if i<=2 else 'JE-000002',
            date_key=20260930,entry_date='2026-09-30',posting_period='2026-09',account_code=account,
            debit=debit,credit=credit,signed_amount_debit_positive=debit-credit,cost_center_department_id=''))
    for i,(account,debit,credit) in enumerate([('1100',118,0),('4001',0,100),('2200',0,18)],5):
        ledger.append(row('fact_ledger',line_id=f'JL-{i:06}',entry_id='JE-000003',date_key=20260901,
            entry_date='2026-09-01',posting_period='2026-09',account_code=account,debit=debit,credit=credit,
            signed_amount_debit_positive=debit-credit,cost_center_department_id='',source_type='INVOICE',source_id='INV-00001'))
    write('fact_ledger',ledger)
    write('dim_sprint',[row('dim_sprint',sprint_id='SP-01',start_date='2026-09-01',end_date='2026-09-30')])
    tasks=[]
    for team in ('T01','T02'):
        for i in range(1,9):
            done=i<=5
            tasks.append(row('fact_task',task_id=f'TASK-{len(tasks)+1:05}',team_id=team,sprint_id='SP-01',
                assignee_employee_id=cohort[(i-1)%10]['employee_id'],story_points=(1,2,3,5,8,13,1,2)[i-1],created_date='2026-09-01',
                started_date='2026-09-02',due_date='2026-09-30',completed_date='2026-09-03' if done else '',
                status='Done' if done else 'In Progress',completed_on_time='Y' if done else '',cycle_time_days=1 if done else ''))
    write('fact_task',tasks)
    e=cohort[0]
    write('fact_leave',[row('fact_leave',employee_id=e['employee_id'],employee_key=e['employee_key'],
        leave_request_id='LR-000001',start_date_key=20260901,end_date_key=20260902,start_date='2026-09-01',
        end_date='2026-09-02',days=2,applied_on='2026-08-29',decided_on='2026-09-01',approver_id=cohort[1]['employee_id'])])
    write('fact_invoice',[row('fact_invoice',invoice_id='INV-00001',client_id='CL-001',invoice_date_key=20260901,
        invoice_date='2026-09-01',due_date='2026-09-15',service_line_account='4001',subtotal=100,gst_amount=18,
        total_amount=118,amount_paid=18,balance_due=100,status='PARTIALLY_PAID',carried_in_from_prior_period='N',
        last_payment_date='2026-09-10',days_to_pay=9,days_past_due_at_cutoff=15,ageing_bucket_at_cutoff='1-30',ledger_entry_id='JE-000003')])
    write('fact_invoice_payment',[row('fact_invoice_payment',payment_id=f'PAY-{i:05}',invoice_id='INV-00001',
        payment_date_key=20260910,payment_date='2026-09-10',amount=9) for i in (1,2)])
    write('fact_expense',[row('fact_expense',expense_id='EXP-00001',expense_date_key=20260901,
        expense_date='2026-09-01',department_id='D04',amount_excl_gst=100,gst_amount=18,total_amount=118,
        due_date='2026-09-16',paid_date='2026-09-10',submitted_by=e['employee_id'],approved_by=cohort[1]['employee_id'])])
    write('fact_forecast',[row('fact_forecast',forecast_id='FC-0001',metric='headcount_end',department_id='D04',
        forecast_month='2026-11-01',forecast_month_key=20261130,forecast_value=10,lower_80=0,upper_80=20,trained_through='2026-09')])
    db=root/'synthetic.duckdb'
    etl=run_pipeline(source_dir=source,workbook=source.parent/'PulseIQ_Dataset.xlsx',database=db,log_dir=root/'etl')
    assert etl['status'] in ('SUCCESS','SUCCESS_WITH_WARNINGS')
    warehouse=build_warehouse(db,root/'warehouse')
    assert warehouse['published']
    deploy_metrics(db,stage='B4')
    return db
