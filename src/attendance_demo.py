"""Explicitly generated PQ-06 demonstration, using unchanged PQ-01..04 builders."""
import csv
from datetime import date
from pathlib import Path
import secrets
import uuid

from .attendance_calendar import month_end
from .attendance_reporting import SyntheticAttendanceService
from .etl import ROOT, run_pipeline
from .warehouse import build_warehouse
from .metrics import deploy_metrics
from .metric_governance import Principal, Product, ReportingService
from .workforce_demo import build_synthetic_database


def provision_attendance_demo(parent=None):
    root=Path(parent or ROOT/'data/pq05_demo')/('pq06_'+uuid.uuid4().hex)
    build_synthetic_database(root)
    source=root/'03_Data/csv'
    def read(name):
        with (source/f'{name}.csv').open(encoding='utf-8-sig',newline='') as f:
            reader=csv.DictReader(f)
            return reader.fieldnames,list(reader)
    def write(name,header,records):
        with (source/f'{name}.csv').open('w',encoding='utf-8',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=header);writer.writeheader();writer.writerows(records)
    _,employees=read('dim_employee')
    _,calendar=read('dim_date')
    workdays={}
    for r in calendar:
        month=r['date'][:7]
        workdays[month]=workdays.get(month,0)+(r['is_working_day']=='Y')
    attendance_header,old=read('fact_attendance_monthly')
    leave_header,leaves=read('fact_leave')
    attendance=[];requests=[]
    for dept,offset in [('D01',0),('D04',1)]:
        cohort=[e for e in employees if e['department_id']==dept and not e['exit_date'] and e['hire_date']<'2025-01-01'][:10]
        for month in range(1,10):
            first=date(2026,month,1);last=month_end(first)
            scheduled=workdays[f'2026-{month:02}']
            absence=1+(month+offset)%3
            for employee in cohort:
                row=dict(old[0]);present=scheduled-absence
                row.update(attendance_fact_id=f'FA-{len(attendance)+1:05}',employee_id=employee['employee_id'],
                    employee_key=employee['employee_key'],department_id=dept,date_key=last.strftime('%Y%m%d'),
                    period_end_date=last.isoformat(),scheduled_days=scheduled,present_days=present,
                    wfh_days=0,half_days_unpaid=0,paid_leave_days=absence,unpaid_absence_days=0,
                    late_arrivals=(month+offset)%3,avg_hours_worked='8.00',overtime_hours=f'{(month+offset)%4}.5',
                    attendance_rate=str(present/scheduled))
                attendance.append(row)
                day=next(r['date'] for r in calendar if r['date'].startswith(f'2026-{month:02}-') and r['is_working_day']=='Y')
                leave=dict(leaves[0]);leave.update(leave_request_id=f'LR-{len(requests)+1:06}',
                    employee_id=employee['employee_id'],employee_key=employee['employee_key'],
                    leave_type_code='CL' if month%2 else 'SL',start_date=day,end_date=day,
                    start_date_key=day.replace('-',''),end_date_key=day.replace('-',''),days='1',status='Approved',
                    applied_on=day,decided_on=day,reason='SYNTHETIC DEMONSTRATION')
                requests.append(leave)
    write('fact_attendance_monthly',attendance_header,attendance)
    write('fact_leave',leave_header,requests)
    db=root/'attendance.duckdb'
    result=run_pipeline(source,source.parent/'PulseIQ_Dataset.xlsx',db,root/'attendance_etl',dictionary_types=True)
    if result['status']=='FAILED':
        raise ValueError('Synthetic attendance ingestion failed')
    if not build_warehouse(db,root/'attendance_warehouse')['published']:
        raise ValueError('Synthetic attendance warehouse failed')
    deploy_metrics(db,stage='B4')
    token=secrets.token_urlsafe(32)
    principal=Principal('pq06-synthetic-viewer',frozenset({'M13','M14'}),frozenset({'workforce'}))
    gate=ReportingService(db,Product('M13','2026-09-01'),signing_key=secrets.token_bytes(32),
        session_validator=lambda candidate:principal if candidate==token else None)
    gate.prepare_release(evidence_dir=root/'attendance_quality')
    service=SyntheticAttendanceService(gate)
    return service,service.authenticate(token)
