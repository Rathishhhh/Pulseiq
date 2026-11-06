"""Read-only original-source, warehouse and denominator-coverage investigation."""
import csv
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import sys

import duckdb
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.verify_pq11 import snapshot

OUT = ROOT / 'docs/evidence/pq15/final_audit'
LOG = ROOT / 'data/logs/pq15_final_audit'
KIT = Path(r'E:\Fobes skill\official working kit')


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        if data.strip():
            self.parts.append(data.strip())


def csv_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        return reader.fieldnames, list(reader)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    LOG.mkdir(parents=True, exist_ok=True)
    if not (LOG/'before.json').exists():
        (LOG/'before.json').write_text(json.dumps(snapshot(), default=str))
    checks = []

    def require(label, condition):
        checks.append(dict(check=label, status='PASS' if condition else 'FAIL'))
        assert condition, label

    original = KIT/'03_Data/csv/kpi_targets.csv'
    local = ROOT/'03_Data/csv/kpi_targets.csv'
    fields, source = csv_rows(original)
    require('Original CSV equals repository CSV byte-for-byte', original.read_bytes() == local.read_bytes())
    require('Exactly 180 unique department-month records', len(source) == len({(r['month'], r['department_id']) for r in source}) == 180)
    require('Only D01-D10 have target records', {r['department_id'] for r in source} == {f'D{i:02}' for i in range(1,11)})
    workbook_evidence = []
    for path in (KIT/'03_Data/PulseIQ_Dataset.xlsx', ROOT/'03_Data/PulseIQ_Dataset.xlsx'):
        book = load_workbook(path, read_only=True, data_only=True)
        sheet = list(book['kpi_targets'].values)
        require(str(path)+': exact target headers', list(sheet[0]) == fields)
        canonical = lambda value: None if value in (None,'') else Decimal(str(value))
        for record, row in zip(source, sheet[1:]):
            require(f'{path.parent.name}/{record["month"]}/{record["department_id"]}: workbook row agrees',
                    str(row[0].date()) == record['month'] and row[1] == record['department_id'] and
                    all(canonical(row[i]) == canonical(record[field]) for i,field in enumerate(fields[2:],2)))
        require(str(path)+': exact workbook row count', len(sheet)-1 == len(source))
        # Inspect every sheet's headers for a separate goal/threshold/approval table.
        headers = {name: [str(v) for v in next(book[name].values)] for name in book.sheetnames}
        config_matches = {}
        for name in ('README','data_dictionary','metric_dictionary','data_contracts','dq_checks_catalog','kpi_targets'):
            config_matches[name] = [list(row) for row in book[name].values
                if any(any(word in str(v).lower() for word in ('target','amber','threshold','tolerance','traffic')) for v in row)]
        workbook_evidence.append(dict(path=str(path), sha256=digest(path), sheets=book.sheetnames,
                                      target_rows=len(sheet)-1, all_sheet_headers=headers,
                                      configuration_text_matches=config_matches))
        book.close()
    generation = json.loads((ROOT/'data/remediation/latest.json').read_text())['generation']
    db = ROOT/'data/remediation'/generation/'company.duckdb'
    with duckdb.connect(str(db), read_only=True) as con, duckdb.connect(str(ROOT/'data/pq10.duckdb'), read_only=True) as wh:
        warehouse = {}
        for name, connection in (('raw.kpi_targets',con),('dw.kpi_targets',wh),('metrics.kpi_targets',wh)):
            rows = connection.execute('SELECT '+','.join(fields)+' FROM '+name+' ORDER BY month,department_id').fetchall()
            actual = [tuple('' if v is None else str(v) for v in row) for row in rows]
            expected = [tuple(r[k] for k in fields) for r in source]
            def normalized(row):
                return row[:2]+tuple(None if not v else Decimal(v) for v in row[2:])
            require(name+': all keys, values and NULLs equal original CSV', list(map(normalized,actual)) == list(map(normalized,expected)))
            warehouse[name] = dict(rows=len(rows), schema=connection.execute('DESCRIBE '+name).fetchall())
        definitions = con.execute("SELECT metric_id,metric_name,grain,unit,good_direction,business_definition,formula FROM reporting_metrics.metric_catalog WHERE metric_id IN ('M01','M04','M05','M09','M11','M13','M17','M18','M21','M22') ORDER BY metric_id").fetchall()
        departments = con.execute('SELECT department_id,department_name FROM reporting.dim_department ORDER BY 1').fetchall()
        attendance = con.execute("SELECT month_start_date,count(*) departments,count(*) FILTER(WHERE department_id='D00' AND denominator>0) uncovered_positive_denominators FROM reporting_metrics.m13 GROUP BY 1 ORDER BY 1").fetchall()
        task_cells = con.execute("SELECT date_trunc('month',m.sprint_end)::DATE,t.department_id,m.denominator FROM reporting_metrics.m22 m LEFT JOIN reporting.dim_team t USING(team_id) ORDER BY 1,2").fetchall()
        task_coverage = []
        for month in sorted({r[0] for r in task_cells}):
            cells = [(d, Decimal(str(n))) for m,d,n in task_cells if m == month]
            targets = {r['department_id']: Decimal(r['task_completion_target_pct']) for r in source if r['month']==str(month) and r['task_completion_target_pct']}
            missing = sorted({d for d,n in cells if n>0 and d not in targets})
            total = sum(n for d,n in cells)
            benchmark = sum(n*targets[d] for d,n in cells if d in targets)/total if total and not missing else None
            task_coverage.append(dict(month=month, native_cells=len(cells), departments=sorted({d for d,n in cells if n>0}),
                                      uncovered_departments=missing, derived_sample_benchmark_pct=benchmark))
        require('M22 every positive native task denominator has a source department target for all 18 months',len(task_coverage)==18 and all(not r['uncovered_departments'] and r['derived_sample_benchmark_pct']==80 for r in task_coverage))
        require('M13 D00 contributes scheduled days but has no target in every month',len(attendance)==18 and all(r[2] == 1 for r in attendance))
        payroll = wh.execute('SELECT min(month),max(month),count(*),count(DISTINCT department_id) FROM metrics.budget_payroll_dept_month').fetchone()
    excerpts = []
    for path in sorted(KIT.rglob('*')):
        if path.suffix.lower() not in ('.html','.md','.sql','.py','.txt'):
            continue
        content = path.read_text(encoding='utf-8-sig')
        if path.suffix == '.html':
            parser=Text();parser.feed(content);parts=parser.parts
        else:
            parts=content.splitlines()
        matches = [part for part in parts if any(word in part.lower() for word in ('amber','threshold','tolerance','target','traffic'))]
        if matches:
            excerpts.append(dict(path=str(path),sha256=digest(path),matches=matches))
    policy_fields = {f:dict(values=sorted({r[f] for r in source if r[f]}),
                          configured=sum(bool(r[f]) for r in source),
                          null_records=[dict(month=r['month'],department_id=r['department_id']) for r in source if not r[f]])
                     for f in fields[2:]}
    require('No amber, company, weight, approval or threshold column in source target schema',not any(any(word in f for word in ('amber','company','weight','approval','threshold')) for f in fields))
    result = dict(status='PASS',generated_at=datetime.now(timezone.utc).isoformat(),generation=generation,
                  original_csv=dict(path=str(original),sha256=digest(original),headers=fields,rows=len(source),
                                    first_month=min(r['month'] for r in source),last_month=max(r['month'] for r in source),
                                    company_rows=0,department_ids=sorted({r['department_id'] for r in source}),fields=policy_fields),
                  workbook_inspections=workbook_evidence,warehouse=warehouse,definitions=definitions,
                  company_departments=departments,attendance_coverage=attendance,task_coverage=task_coverage,
                  payroll_budget=dict(first_month=payroll[0],last_month=payroll[1],rows=payroll[2],departments=payroll[3]),
                  official_text_inspections=excerpts,checks=checks,comparison_count=len(checks),failures=0,
                  interpretation='No explicit official company goal exists. M22 has complete source-target coverage of its supplied sample feed, so denominator-weighted aggregation yields a derived 80% feed benchmark. This is not an approved whole-company goal or an official amber policy.')
    (OUT/'target_source_audit.json').write_text(json.dumps(result,indent=2,default=str))
    print(json.dumps(dict(status='PASS',checks=len(checks),months=len(task_coverage),derived_sample_benchmark='80%',official_company_targets=0)))


if __name__=='__main__':
    main()
