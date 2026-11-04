"""Read-only investigation and pre-edit preservation snapshot; no vault access."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import duckdb
from scripts.verify_pq11 import snapshot

out=Path('data/logs/pq13');out.mkdir(parents=True,exist_ok=True)
if not (out/'before.json').exists():
    (out/'before.json').write_text(json.dumps(snapshot(),indent=2))
parent=Path('data/remediation');g=json.loads((parent/'latest.json').read_text())['generation']
report=json.loads((parent/g/'report.json').read_text())
print('generation',g,'evaluated',report['evaluated_at'])
with duckdb.connect(str(parent/g/'company.duckdb'),read_only=True) as c:
    tables=['fact_headcount_monthly','fact_payroll','fact_attendance_monthly','fact_leave','dim_employee','dim_date']
    audit={t:dict(schema=c.execute('describe reporting.'+t).fetchall(),rows=c.execute('select count(*) from reporting.'+t).fetchone()[0]) for t in tables}
    audit['queries']={
      'leave_cross_month':c.execute("select count(*) from reporting.fact_leave where date_trunc('month',start_date)<>date_trunc('month',end_date) and status='Approved'").fetchall(),
      'headcount_range':c.execute('select min(month_start_date),max(month_start_date),count(*) from reporting.fact_headcount_monthly').fetchall(),
      'leave_status':c.execute('select status,count(*),sum(days) from reporting.fact_leave group by 1').fetchall(),
      'exclusions':c.execute('select table_name,count(*) from remediation.excluded_records group by 1').fetchall(),
      'departments':c.execute('select * from reporting.dim_department').fetchall(),
    }
(out/'initial_source_schema.json').write_text(json.dumps(audit,default=str,indent=2))
print(json.dumps(audit,default=str,indent=2))
