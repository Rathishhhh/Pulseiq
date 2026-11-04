"""PQ-13 integrity, edge cases, historical attribution and release regressions."""
from datetime import date
from decimal import Decimal as D
import json
from pathlib import Path
import duckdb
import pytest
from src.cross_department_metrics import deploy,validate,summarize,ratio,complete_sum
from src.cross_department_metrics import findings
from src.cross_department_reporting import CompanyCrossDepartmentService,overtime_allowed
from src.cross_department_charts import comparison_chart
from src.metric_governance import Denied
from test_attrition import clone_company


@pytest.fixture(scope='module')
def db():
    root=Path('data/remediation');g=json.loads((root/'latest.json').read_text())['generation']
    with duckdb.connect(str(root/g/'company.duckdb'),read_only=True) as c:
        deploy(c);yield c


def test_all_keys_and_governed_metrics_and_totals(db):
    a=validate(db)
    assert a['output_rows']==891 and all(n==0 for n in a['checks'].values())
    assert a['totals']['employer_cost']==D('861586392.42')
    assert a['totals']['leave_days']==7276
    assert [(r['matched'],r['unmatched']) for r in a['joins']]==[(891,0),(198,693),(198,693),(188,703)]


@pytest.mark.parametrize('view',['headcount','payroll','attendance','leave','spine','department_month'])
def test_unique_aggregates(db,view):
    assert db.execute(f'SELECT count(*) FROM (SELECT department_id,month FROM pq13_{view} GROUP BY ALL HAVING count(*)>1)').fetchone()[0]==0


def test_missing_sources_are_unknown(db):
    assert db.execute("SELECT count(*) FROM pq13_department_month WHERE month<DATE '2025-04-01' AND (employer_cost IS NOT NULL OR overtime_cost IS NOT NULL OR leave_days IS NOT NULL)").fetchone()[0]==0


def test_empty_validated_leave_is_zero(db):
    assert db.execute('SELECT count(*) FROM pq13_department_month WHERE has_attendance AND NOT has_leave_requests AND leave_days=0').fetchone()[0]==10


def test_leave_request_start_allocation_and_no_attendance_addition(db):
    # All 158 cross-month Approved requests remain in start month per PQ-06.
    assert db.execute('SELECT sum(cross_month_requests) FROM pq13_leave').fetchone()[0]==158
    assert db.execute("SELECT (SELECT sum(leave_days) FROM pq13_leave)=(SELECT sum(days) FROM reporting.fact_leave WHERE status='Approved')").fetchone()[0]
    assert db.execute("SELECT sum(leave_days) FROM pq13_leave").fetchone()[0]!=db.execute('SELECT sum(paid_leave_days) FROM reporting.fact_attendance_monthly').fetchone()[0]


def test_overtime_is_recorded_pay_not_hours_times_rate(db):
    assert db.execute('SELECT sum(overtime_cost) FROM pq13_payroll').fetchone()[0]==db.execute('SELECT sum(overtime_pay) FROM reporting.fact_payroll').fetchone()[0]
    assert db.execute('SELECT count(*) FROM pq13_department_month WHERE overtime_cost>employer_cost').fetchone()[0]==0


def test_scd_keys_do_not_multiply_leave(db):
    assert db.execute('SELECT sum(leave_requests) FROM pq13_leave').fetchone()[0]==db.execute('SELECT count(*) FROM reporting.fact_leave').fetchone()[0]
    assert db.execute('SELECT count(*) FROM reporting.dim_employee').fetchone()[0]>db.execute('SELECT count(DISTINCT employee_id) FROM reporting.dim_employee').fetchone()[0]


@pytest.fixture
def mutable(db):
    """Private in-memory mutation fixture; production tables remain read-only."""
    with duckdb.connect() as c:
        c.execute('CREATE SCHEMA reporting');c.execute('CREATE SCHEMA reporting_metrics')
        for t in ('dim_employee','dim_department','dim_date','fact_headcount_monthly','fact_payroll','fact_attendance_monthly','fact_leave'):
            c.register('source',db.execute('SELECT * FROM reporting.'+t).to_arrow_table())
            c.execute('CREATE TABLE reporting.'+t+' AS SELECT * FROM source');c.unregister('source')
        for t in ('M01','M02','M03','M04'):
            c.register('source',db.execute('SELECT * FROM reporting_metrics.'+t).to_arrow_table())
            c.execute('CREATE TABLE reporting_metrics.'+t+' AS SELECT * FROM source');c.unregister('source')
        deploy(c);yield c


@pytest.mark.parametrize('mutation,reason',[
 ('INSERT INTO reporting.fact_headcount_monthly SELECT * FROM reporting.fact_headcount_monthly LIMIT 1','FACT_HEADCOUNT_MONTHLY_DUPLICATE'),
 ('INSERT INTO reporting.fact_payroll SELECT * FROM reporting.fact_payroll LIMIT 1','FACT_PAYROLL_DUPLICATE'),
 ('UPDATE reporting.fact_payroll SET employee_key=-1 WHERE payroll_item_id=(SELECT min(payroll_item_id) FROM reporting.fact_payroll)','FACT_PAYROLL_HISTORY'),
 ("UPDATE reporting.fact_attendance_monthly SET period_end_date=period_end_date-1 WHERE attendance_fact_id=(SELECT min(attendance_fact_id) FROM reporting.fact_attendance_monthly)",'FACT_ATTENDANCE_MONTHLY_CALENDAR'),
 ('UPDATE reporting.fact_leave SET end_date=start_date-1 WHERE leave_request_id=(SELECT min(leave_request_id) FROM reporting.fact_leave)','LEAVE_HISTORY'),
 ('UPDATE reporting.fact_headcount_monthly SET headcount_end=headcount_end+1 WHERE department_id=\'D01\'','HEADCOUNT_BALANCE'),
])
def test_invalid_sources_rejected(mutable,mutation,reason):
    mutable.execute(mutation)
    with pytest.raises(Denied,match=reason):validate(mutable)


def test_partial_leave_days_preserved_without_calendar_spreading(mutable):
    mutable.execute('ALTER TABLE reporting.fact_leave ALTER COLUMN days TYPE DECIMAL(18,1)')
    before=mutable.execute('SELECT sum(leave_days) FROM pq13_leave').fetchone()[0]
    old=mutable.execute("SELECT days FROM reporting.fact_leave WHERE status='Approved' ORDER BY leave_request_id LIMIT 1").fetchone()[0]
    mutable.execute("UPDATE reporting.fact_leave SET days=0.5 WHERE leave_request_id=(SELECT min(leave_request_id) FROM reporting.fact_leave WHERE status='Approved')")
    assert mutable.execute('SELECT sum(leave_days) FROM pq13_leave').fetchone()[0]==before-old+D('.5')


@pytest.mark.parametrize('n,d,expected',[(None,1,None),(1,None,None),(1,0,None),(0,2,D(0)),(D('.5'),2,D('.25'))])
def test_ratios_missing_zero_partial_days(n,d,expected):
    assert ratio(n,d)==expected


def test_unknown_component_is_not_silently_dropped():
    assert complete_sum([dict(v=1),dict(v=None)],'v') is None


def test_weighted_period_ratios_and_protected_month():
    def row(exits,opening):
        return dict(employer_cost=D(100),gross_pay=D(90),overtime_cost=D(2),overtime_hours=D(3),leave_days=D('.5'),hires=0,exits=exits,
          headcount_start=opening,headcount_end=opening,paid_employees=opening,attrition_pct=D(100)*exits/opening)
    a=row(5,10);b=row(5,100);v=summarize([a,b])
    assert v['attrition_pct']==D(1000)/110 and v['leave_days_per_head']==D(1)/110
    b['attrition_pct']=None
    assert summarize([a,b])['attrition_pct'] is None


@pytest.mark.parametrize('people,positive,expected',[(4,4,False),(5,1,False),(5,4,False),(5,5,True),(5,0,True)])
def test_overtime_positive_contributor_and_salary_protection(people,positive,expected):
    records=[dict(employee_id=str(i),overtime_pay=D('1') if i<positive else D(0),earned_fixed_pay=D(100)) for i in range(people)]
    assert overtime_allowed(records)==expected


@pytest.fixture(scope='module')
def company(tmp_path_factory):
    a,c=clone_company(tmp_path_factory.mktemp('pq13')/'company')
    # Existing official PQ-09 reference is a separate authorized prerequisite.
    from shutil import copyfile
    copyfile(Path('data/remediation/pq09_reference.json'),a.parent/'pq09_reference.json')
    s=CompanyCrossDepartmentService(a);return a,c,s


def test_unauthenticated_request_fails_before_business_data(company):
    with pytest.raises(Denied,match='UNAUTHENTICATED'):company[2].query(object())


@pytest.mark.parametrize('kw',[dict(start=date(2026,9,2)),dict(start=date(2026,9,1),end=date(2026,8,1)),dict(departments=['D00']),dict(departments=[]),dict(departments=['group-0','group-0'])])
def test_invalid_filters_fail_closed(company,kw):
    with pytest.raises(Denied):company[2].query(company[1],**kw)


def test_authorized_output_and_chart_have_no_individuals(company):
    a,c,s=company;p=s.query(c)
    assert len(p['monthly'])==10 and len(p['findings'])>=3
    assert p['totals']['employer_cost']==sum(r['employer_cost'] for r in p['monthly'])
    assert all(r['exits'] is None or r['exits']==0 or r['exits']>=5 for r in p['monthly'])
    assert all(r['attrition_pct'] is None or r['headcount_start']>=10 for r in p['monthly'])
    assert 'EMP-' not in json.dumps(p,default=str)
    fig,mode,omitted=comparison_chart(p)
    assert fig.data and fig.data[0].hovertemplate
    if mode=='bubble':assert fig.data[0].marker.sizemode=='area'


def test_chart_explicit_fallback_does_not_fake_rates():
    p=dict(comparison=[dict(label='Example',employer_cost=D(50),overtime_cost_per_paid_employee=None,attrition_pct=None)])
    fig,mode,n=comparison_chart(p)
    assert mode=='cost_fallback' and n==1 and fig.data[0].x[0]==50


def test_identical_attrition_uses_legible_department_axis():
    records=[dict(label=n,employer_cost=D(50),overtime_cost=D(0),overtime_cost_per_paid_employee=D(0),attrition_pct=D(0)) for n in ('A','B')]
    fig,mode,n=comparison_chart(dict(comparison=records))
    assert mode=='department_bubbles' and list(fig.data[0].y)==['A','B'] and n==0


def test_bubble_padding_preserves_entire_zero_cost_area_and_theme():
    records=[dict(label=n,employer_cost=D(50),overtime_cost=D(0),overtime_cost_per_paid_employee=D(0),attrition_pct=D(0)) for n in ('A','B')]
    light,_,_=comparison_chart(dict(comparison=records));dark,_,_=comparison_chart(dict(comparison=records),dark=True)
    assert light.layout.xaxis.range[0]<0 and light.layout.xaxis.range[1]>0
    assert min(light.layout.xaxis.tickvals)>=0
    assert light.layout.font.color=='#1F3864' and dark.layout.font.color=='#FAFAFA'


def test_single_zero_overtime_group_has_explicit_cost_bar_alternative():
    records=[dict(label='A',employer_cost=D(50),overtime_cost=D(0),overtime_cost_per_paid_employee=D(0),attrition_pct=None)]
    fig,mode,_=comparison_chart(dict(comparison=records))
    assert mode=='cost_fallback' and list(fig.data[0].x)==[50]
    assert fig.layout.height<=220 and fig.data[0].width<=.4
    assert 'INR 50.00' in fig.layout.title.text


def narrative_row(label='Engineering',cost='100',overtime='0',leave='1',rate='0'):
    dec=lambda v:None if v is None else D(v)
    return dict(label=label,employer_cost=dec(cost),overtime_cost=dec(overtime),overtime_cost_per_paid_employee=dec(overtime),
      leave_days_per_head=dec(leave),leave_days=D(80),attrition_pct=dec(rate),exits=D(0))


def test_single_department_narratives_are_factual_not_rankings():
    text=' '.join(findings([narrative_row()]))
    assert not any(w in text.lower() for w in ('highest','lowest','ranking','share the','all 1'))
    assert 'INR 100.00' in text and 'INR 0.00' in text and 'genuine zero activity' in text
    assert 'not a protected value or evidence of exceptional performance' in text


@pytest.mark.parametrize('value',['0','5'])
def test_identical_released_narratives_explain_ties(value):
    items=[narrative_row('A',cost=value,overtime=value,leave=value,rate=value),narrative_row('B',cost=value,overtime=value,leave=value,rate=value)]
    text=' '.join(findings(items))
    assert 'highest' not in text and 'equal' in text and 'All 2' in text


def test_partial_tie_identifies_all_leaders():
    text=' '.join(findings([narrative_row('A',cost='100'),narrative_row('B',cost='100'),narrative_row('C',cost='50')]))
    assert 'A, B share the highest released employer cost' in text


def test_one_released_candidate_among_protected_departments_is_not_ranked():
    text=' '.join(findings([narrative_row(),narrative_row('Hidden',cost=None,overtime=None,leave=None,rate=None)]))
    assert 'highest' not in text and '1 selected comparison is protected or unavailable' in text


def test_protected_overtime_is_distinct_from_zero():
    text=' '.join(findings([narrative_row(overtime=None,leave=None,rate=None)]))
    assert 'Overtime cost intensity is protected or unavailable' in text
    assert 'genuine zero activity' not in text


def test_authorized_leave_days_are_described_without_recovering_denominator():
    text=' '.join(findings([narrative_row(leave=None)]))
    assert '80.0 approved request-start leave days' in text and 'no substitute denominator' in text


def test_missing_numeric_source_is_not_zero(mutable):
    r=mutable.execute('SELECT department_id,period_end_date FROM reporting.fact_payroll LIMIT 1').fetchone()
    mutable.execute('UPDATE reporting.fact_payroll SET overtime_pay=NULL WHERE department_id=? AND period_end_date=?',r)
    assert mutable.execute('SELECT overtime_cost FROM pq13_payroll WHERE department_id=? AND month=date_trunc(\'month\',?::DATE)',r).fetchone()[0] is None


@pytest.mark.parametrize('missing_reference',[False,True])
def test_reconciliation_nulls_tolerance_and_unavailable(tmp_path,monkeypatch,missing_reference):
    import csv
    import scripts.reconcile_pq13 as reconciliation
    out=tmp_path/'private';public=tmp_path/'public';out.mkdir()
    (out/'pre_reference_seal.json').write_text(json.dumps(dict(reference_accessed=False,files={})))
    monkeypatch.setattr(reconciliation,'OUT',out);monkeypatch.setattr(reconciliation,'PUBLIC',public)
    reference=tmp_path/'reference.csv'
    if missing_reference:
        assert reconciliation.reconcile(reference)['status']=='BLOCKED';return
    actual=dict(department_id='X',month='2026-09-01',employer_cost='100',gross_pay='90',overtime_cost='2',paid_employees='10',overtime_hours='3',attendance_rate='.95',headcount_end='10',hires='0',exits='0',attrition_pct='0',cost_per_paid_employee='10')
    expected=dict(department_id='X',month='2026-09-01',**{field:actual.get(target,'2') for field,(target,_) in reconciliation.FIELDS.items()})
    expected['employer_cost']='100.004';expected['overtime_share_pct']='2';expected['exits']='1'
    for path,record in [(out/'private_department_month.csv',actual),(reference,expected)]:
        with path.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(record));w.writeheader();w.writerow(record)
    result=reconciliation.reconcile(reference)
    assert result['matches']==11 and result['mismatches']==1 and result['matched_keys']==1
