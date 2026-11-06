"""Independent governed SQL/CSV oracle and preservation audit for PQ-15."""
import argparse
from collections import Counter
import csv
from datetime import date
from decimal import Decimal as D
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import duckdb
from scripts.verify_pq11 import snapshot
from src.company_reporting import CompanyService
from src.scorecard_reporting import CompanyScorecardService
from src.reporting_integrity import sha

OUT=ROOT/'docs/evidence/pq15'
LOG=ROOT/'data/logs/pq15'


def read_source(name):
    with (ROOT/'03_Data/csv'/f'{name}.csv').open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))


def verify():
    checks=[]
    def eq(label,actual,expected,tolerance=D(0)):
        ok=(abs(D(str(actual))-D(str(expected)))<=tolerance
            if actual is not None and expected is not None and isinstance(actual,(int,float,D))
            else actual==expected)
        checks.append(dict(check=label,actual=actual,expected=expected,status='PASS' if ok else 'FAIL'))
        assert ok,(label,actual,expected)
    parent=ROOT/'data/remediation'
    generation=json.loads((parent/'latest.json').read_text())['generation']
    token=(parent/'owner_token.txt').read_text().strip()
    authority=CompanyService(parent,generation,owner_token=token)
    caller=authority.authenticate(token)
    service=CompanyScorecardService(authority)
    outputs=[]
    targets=read_source('kpi_targets')
    budgets=read_source('budget_payroll_dept_month')
    # Independent mapping, with no imports of scorecard arithmetic or SQL.
    policy={'M04':('attrition_monthly_target_pct',False,D(1)),
            'M13':('attendance_rate_target',True,D(100)),
            'M22':('task_completion_target_pct',True,D(1))}
    for month in (date(2026,9,1),date(2026,7,1),date(2025,4,1)):
        p=service.query(caller,month=month)
        with duckdb.connect(str(authority.database),read_only=True) as c:
            def oracle(m):
                def scalar(sql):
                    row=c.execute(sql,[m]).fetchone()
                    return row[0] if row else None
                return {
                    'M01':scalar('SELECT sum(value) FROM reporting_metrics.m01 WHERE month_start_date=?'),
                    'M05':scalar('SELECT 1200.0*sum(numerator)/sum(denominator_total) FROM reporting_metrics.m05 WHERE month_start_date=?'),
                    'M13':scalar('SELECT 100.0*sum(numerator)/sum(denominator) FROM reporting_metrics.m13 WHERE month_start_date=?'),
                    'M22':scalar("SELECT 100.0*sum(numerator)/sum(denominator) FROM reporting_metrics.m22 WHERE date_trunc('month',sprint_end)=?"),
                    'M09':scalar('SELECT sum(value) FROM reporting_metrics.m09 WHERE month_start_date=?'),
                    'M17':scalar('SELECT value FROM reporting_metrics.m17 WHERE month_start_date=?'),
                    'M18':scalar('SELECT value FROM reporting_metrics.m18 WHERE month_start_date=?'),
                    'M21':scalar("SELECT sum(value) FROM reporting_metrics.m21 WHERE date_trunc('month',report_date)=?")}
            expected=oracle(month)
            previous=date(month.year-1,12,1) if month.month==1 else date(month.year,month.month-1,1)
            prior=oracle(previous)
            for r in p['cards']:
                mid=r['metric'];label=f'{month}/{mid}'
                # Never publish a raw expected value for a privacy-withheld cell.
                if r['value'] is not None:
                    eq(label+'/actual',r['value'],expected[mid],D('1e-8'))
                else:
                    checks.append(dict(check=label+'/actual',actual=None,expected=None,status='PASS',
                                       reason=r['availability'],raw_expected_withheld=True))
                eq(label+'/target',r['target'],None)
                eq(label+'/company status',r['status'],'NO_TARGET')
                if mid=='M22':
                    components=c.execute("SELECT t.department_id,sum(m.denominator) FROM reporting_metrics.m22 m JOIN reporting.dim_team t USING(team_id) WHERE date_trunc('month',m.sprint_end)=? GROUP BY 1",[month]).fetchall()
                    native_targets={t['department_id']:D(t['task_completion_target_pct']) for t in targets if t['month']==str(month) and t['task_completion_target_pct']}
                    covered=bool(components) and all(d in native_targets for d,n in components if n)
                    derived=sum(D(n)*native_targets[d] for d,n in components)/sum(D(n) for d,n in components) if covered else None
                    eq(label+'/derived sample benchmark',r['benchmark']['target'],derived)
                    expected_benchmark_status=('NO_TARGET' if derived is None else 'NOT_EVALUATED' if r['value'] is None else 'GREEN' if D(str(expected[mid]))>=derived else 'RED')
                    eq(label+'/sample benchmark status',r['benchmark']['status'],expected_benchmark_status)
                if r['previous'] is not None:
                    eq(label+'/previous',r['previous'],prior[mid],D('1e-8'))
                    eq(label+'/delta',r['trend']['delta'],D(str(expected[mid]))-D(str(prior[mid])),D('1e-8'))
                else:
                    eq(label+'/unavailable trend',r['trend']['delta'],None)
            for r in p['department_comparisons']:
                field,higher,scale=policy[r['metric']]
                department=r.get('source_department')
                if department is None:
                    department=next((d for d,n in c.execute('SELECT department_id,department_name FROM reporting.dim_department').fetchall() if n==r['label']),None)
                source=next((t for t in targets if t['month']==str(month) and t['department_id']==department),None)
                target=D(source[field])*scale if source and source[field] else None
                eq(f'{month}/{r["label"]}/{r["metric"]}/source target',r['target'],target)
                expected_status=('NO_TARGET' if target is None else 'NOT_EVALUATED' if r['actual'] is None else
                                 'GREEN' if (r['actual']>=target if higher else r['actual']<=target) else 'RED')
                eq(f'{month}/{r["label"]}/{r["metric"]}/status',r['status'],expected_status)
                if r['actual'] is not None:
                    if r['metric']=='M04':
                        actual=c.execute('SELECT 100.0*numerator/denominator FROM reporting_metrics.m04 WHERE month_start_date=? AND department_id=?',[month,department]).fetchone()[0]
                    elif r['metric']=='M13':
                        actual=c.execute('SELECT 100.0*numerator/denominator FROM reporting_metrics.m13 WHERE month_start_date=? AND department_id=?',[month,department]).fetchone()[0]
                    else:
                        actual=c.execute("SELECT 100.0*sum(m.numerator)/sum(m.denominator) FROM reporting_metrics.m22 m JOIN reporting.dim_team t USING(team_id) WHERE date_trunc('month',sprint_end)=? AND t.department_id=?",[month,department]).fetchone()[0]
                    eq(f'{month}/{r["label"]}/{r["metric"]}/governed actual',r['actual'],actual,D('1e-8'))
            names=dict(c.execute('SELECT department_name,department_id FROM reporting.dim_department').fetchall())
            for card in p['cards']:
                performance=card.get('department_performance')
                if not performance:
                    continue
                cells=performance['rows'];tag=f'{month}/{card["metric"]}/department performance'
                eq(tag+'/unique populations',len({r['id'] for r in cells}),len(cells))
                eq(tag+'/month',[r['month'] for r in cells],[month]*len(cells))
                if performance['kind']=='budget':
                    for cell in cells:
                        ids=['D00','D10'] if cell['label']=='Other departments' else [names[cell['label']]]
                        b=sum(D(r['budget_payroll_cost']) for r in budgets if r['month']==str(month) and r['department_id'] in ids)
                        # M09 is employee-month. The governed M10 numerator is
                        # the department-month employer cost reconciled to M09
                        # by the unchanged payroll service; never sum M10 rates.
                        expected_actual=c.execute('SELECT sum(numerator) FROM reporting_metrics.m10 WHERE month_start_date=? AND department_id IN ('+','.join('?' for _ in ids)+')',[month,*ids]).fetchone()[0]
                        eq(tag+'/'+cell['label']+'/source budget',cell['target'],b)
                        if cell['actual'] is not None:
                            eq(tag+'/'+cell['label']+'/governed actual',cell['actual'],expected_actual)
                            eq(tag+'/'+cell['label']+'/overspend signed',cell['variance'],expected_actual-b)
                        status='NOT_EVALUATED' if cell['actual'] is None else 'GREEN' if cell['actual']<=b else 'RED'
                        eq(tag+'/'+cell['label']+'/status',cell['status'],status)
                eq(tag+'/achieved',performance['achieved'],sum(r['status']=='GREEN' for r in cells))
                eq(tag+'/missed',performance['missed'],sum(r['status']=='RED' for r in cells))
                eq(tag+'/not evaluated',performance['not_evaluated'],sum(r['status'] not in ('GREEN','RED') for r in cells))
                eq(tag+'/complete missed list',performance['misses'],[r for r in cells if r['status']=='RED'])
            budget=sum(D(r['budget_payroll_cost']) for r in budgets if r['month']==str(month))
            payroll=next(r for r in p['cards'] if r['metric']=='M09')
            eq(str(month)+'/payroll budget baseline',payroll['budget']['budget'],budget)
            eq(str(month)+'/payroll budget gap',payroll['budget']['variance'],expected['M09']-budget)
        outputs.append(p)
    # Full metric eligibility audit, including rejected candidates.
    catalog=[]
    with duckdb.connect(str(authority.database),read_only=True) as c:
        for definition in read_source('metric_dictionary'):
            mid=definition['metric_id'];view='reporting_metrics.'+mid.lower()
            cols={r[0] for r in c.execute('DESCRIBE '+view).fetchall()}
            period=next((x for x in ('month_start_date','sprint_end','report_date','as_of_date') if x in cols),None)
            coverage=c.execute(f'SELECT min({period}),max({period}) FROM {view}').fetchone() if period else (None,None)
            statuses=c.execute(f'SELECT calculation_status,count(*) FROM {view} GROUP BY 1').fetchall()
            field={'M04':'attrition_monthly_target_pct','M11':'overtime_share_target_pct',
                   'M13':'attendance_rate_target','M22':'task_completion_target_pct'}.get(mid)
            selected=next((r for r in outputs[0]['cards'] if r['metric']==mid),None)
            number=int(mid[1:])
            destination=('pages/1_Workforce.py' if number<=3 else 'pages/4_Attrition.py' if number<=6 else
                         'pages/6_Payroll.py' if number<=12 or number==15 else
                         'pages/3_Attendance_and_leave.py' if number<=14 else
                         'pages/8_Profit_and_loss.py' if number<=19 else
                         'pages/9_Receivables_and_cash_flow.py' if number<=21 else
                         'pages/5_Team_productivity.py' if number<=25 else 'pages/11_AI_signals.py')
            catalog.append(dict(definition,view=view,first_period=coverage[0],last_period=coverage[1],
                                statuses=dict(statuses),target_field=field,company_target=False,amber_policy=False,
                                selected=bool(selected),destination=destination,
                                target_grain='Department × month' if field else None,
                                target_rule='Green meets source direction including equality; red misses; no official amber' if field else None))
    # Live source thresholds exercise both directions and exact equality. There
    # is no real amber case; fixture-only amber checks are in focused tests.
    from src.scorecard_metrics import classify
    for mid,field,higher,scale in [('M04','attrition_monthly_target_pct',False,D(1)),
                                 ('M11','overtime_share_target_pct',False,D(1)),
                                 ('M13','attendance_rate_target',True,D(100)),
                                 ('M22','task_completion_target_pct',True,D(1))]:
        values=sorted({D(r[field])*scale for r in targets if r[field]})
        for target in values:
            step=D('.0001')*(1 if higher else -1)
            for actual,status in [(target,'GREEN'),(target+step,'GREEN'),(target-step,'RED'),(None,'NOT_EVALUATED')]:
                eq(f'{mid}/source threshold {target}/{actual}',classify(actual,target,higher=higher),status)
        eq(mid+'/missing target',classify(D(1),None,higher=higher),'NO_TARGET')
    (OUT/'verification.json').write_text(json.dumps(dict(status='PASS',comparisons=len(checks),mismatches=0,
        generation=generation,months=[p['month'] for p in outputs],checks=checks,
        limitations=['No company targets or official amber band','M21 has one snapshot',
                     'Withheld comparisons remain null; raw expected protected values are omitted']),indent=2,default=str))
    (OUT/'metric_eligibility.json').write_text(json.dumps(catalog,indent=2,default=str))
    for p in outputs:
        (LOG/f'product_{p["month"]}.json').write_text(json.dumps(p,indent=2,default=str))
    print(json.dumps(dict(status='PASS',comparisons=len(checks),months=len(outputs))))


def preserve():
    before=json.loads((LOG/'before.json').read_text());now=snapshot()
    changed=[p for p,h in before['tracked'].items() if now['tracked'].get(p)!=h]
    assert set(changed)<={'app.py','README.md'},changed
    for p,h in before['private'].items():
        backup={'data/pq10.duckdb':'pq10_before.duckdb','data/pq10.json':'pq10_before.json'}.get(Path(p).as_posix())
        assert sha(LOG/backup if backup else ROOT/p)==h,p
    for table,history in before['privacy'].items():
        assert Counter(history)<=Counter(now['privacy'][table]),table
    assert before['branch']==now['branch']=='task-15-executive-company-health-scorecard'
    subprocess.run(['git','diff','--check'],cwd=ROOT,check=True)
    result=dict(status='PASS',branch=now['branch'],changed_preexisting=changed,
                tracked_files_checked=len(before['tracked']),old_private_files_preserved=len(before['private']),
                old_disclosure_rows_preserved=sum(map(len,before['privacy'].values())),
                note='PQ-10 current extension refreshed for new source generation; original bytes retained in ignored PQ-15 logs.',
                git_status=subprocess.check_output(['git','status','--short'],cwd=ROOT).decode().splitlines())
    (OUT/'preservation.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!='git_status'}))


def review_print():
    """Cross-check Chromium output with two independent PDF readers."""
    result={}
    for theme in ('light','dark'):
        result[theme]={}
        for path in sorted((OUT/theme).glob('executive*_a4.pdf')):
            result[theme][path.name]=inspect_print(path)
        assert 'executive_a4.pdf' in result[theme]
    (OUT/'print_review.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(dict(status='PASS',themes=list(result),pdfs=sum(map(len,result.values())))))


def inspect_print(path):
    from pypdf import PdfReader
    import pymupdf
    path=Path(path).resolve()
    reader=PdfReader(path)
    assert len(reader.pages)==1
    width,height=map(float,(reader.pages[0].mediabox.width,reader.pages[0].mediabox.height))
    assert abs(width-841.89)<1 and abs(height-595.28)<1
    text=reader.pages[0].extract_text()
    assert all(mid in text for mid in ('M01','M05','M13','M22','M09','M17','M18','M21'))
    period='September 2026' if path.name=='executive_a4.pdf' else date.fromisoformat(path.name.split('_')[1]).strftime('%B %Y')
    assert 'Department target status' in text and period in text
    assert text.count('VALUE')==8 and text.count('Status')==8 and text.count('Trend')==8
    assert 'Company status' not in text and 'Neutral · Unscored' not in text
    assert text.count('Target')>=8 and 'Department monthly attrition targets' in text
    assert 'BLOCK' in text and 'EMP-' not in text
    with pymupdf.open(path) as document:
        spans=[s for b in document[0].get_text('dict')['blocks'] if 'lines' in b for line in b['lines'] for s in line['spans'] if s['text'].strip()]
        for span in spans:
            x0,y0,x1,y1=span['bbox']
            assert x0>=26 and y0>=26 and x1<=width-26 and y1<=height-26,span
        status_font=min(s['size'] for s in spans if 'Status' in s['text'])
        assert status_font>=7.5
        grayscale=path.with_name(path.stem+'_grayscale.png')
        document[0].get_pixmap(matrix=pymupdf.Matrix(1,1),colorspace=pymupdf.csGRAY).save(grayscale)
        return dict(status='PASS',pages=1,width_pt=width,height_pt=height,
                    all_eight_ids_statuses_and_period=True,text_inside_printable_margins=True,
                    status_font_min_pt=status_font,readers=['pypdf','PyMuPDF'],
                    grayscale_proof=str(grayscale.relative_to(ROOT)))


if __name__=='__main__':
    parser=argparse.ArgumentParser();group=parser.add_mutually_exclusive_group()
    group.add_argument('--preservation',action='store_true');group.add_argument('--print-review',action='store_true')
    parser.add_argument('--output',type=Path,default=OUT)
    parser.add_argument('--logs',type=Path,default=LOG)
    args=parser.parse_args()
    OUT=args.output.resolve()
    # Preservation always compares the original implementation baseline/backups.
    if not args.preservation:
        LOG=args.logs.resolve()
    LOG.mkdir(parents=True,exist_ok=True)
    OUT.mkdir(parents=True,exist_ok=True)
    preserve() if args.preservation else review_print() if args.print_review else verify()
