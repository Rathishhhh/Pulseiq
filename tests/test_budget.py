"""PQ-10 independent financial, target, source-validation and reporting checks."""
from datetime import date
from decimal import Decimal as D
import csv,json
from pathlib import Path
import duckdb
import pytest
from src.budget_metrics import variance,rollup,light,KPIS,summarize,recommendations
from src.budget_warehouse import build,check,validated_rows,TABLES
from src.budget_reporting import CompanyBudgetService,release_attrition
from src.budget_charts import charts,findings
from src.metric_governance import Denied
from src.reporting_integrity import check_ledger
from src.company_reporting import DisclosureLedger
from test_attrition import clone_company

ROOT=Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('actual,budget,difference,pct,status',[
 ('120.01','100','20.01','20.01','OVERSPEND'),('80','100','-20','-20','UNDERSPEND'),
 ('100','100','0','0','ON_BUDGET'),('100','0','100',None,'OVERSPEND'),('0','0','0',None,'ON_BUDGET'),
 ('100',None,None,None,'MISSING_INPUT'),(None,'100',None,None,'MISSING_INPUT')])
def test_variances(actual,budget,difference,pct,status):
    dec=lambda v:None if v is None else D(v)
    r=variance(dec(actual),dec(budget))
    assert (r['variance'],r['variance_pct'],r['classification'])==(dec(difference),dec(pct),status)


def test_rollup_is_ratio_of_sums_and_accepts_iterators():
    r=rollup(iter([variance(D(200),D(100)),variance(D(900),D(1000))]))
    assert r['variance']==0 and r['variance_pct']==0
    assert rollup([variance(D(200),None),variance(D(900),D(1000))])['budget'] is None


@pytest.mark.parametrize('k',list(KPIS))
@pytest.mark.parametrize('delta,expected',[('-0.01','GREEN'),('0','GREEN'),('1','AMBER'),('1.000001','RED')])
def test_target_directions_and_exact_boundaries(k,delta,expected):
    spec=KPIS[k];width=spec['amber'];target=D('10');distance=D(delta)*width
    actual=target-distance if spec['higher'] else target+distance
    assert light(actual,target,higher=spec['higher'],amber=width)==expected


def test_missing_targets_actuals_and_tolerance():
    assert light(D(90),None,higher=True,amber=D(1))=='NO_TARGET'
    assert light(None,D(90),higher=True,amber=D(1))=='NOT_EVALUATED'
    assert light(D(89),D(90),higher=True,amber=D(0))=='RED'
    with pytest.raises(ValueError):light(D(90),D(90),higher=True,amber=D(-1))
    assert summarize([dict(status='GREEN'),dict(status='NO_TARGET')])['evaluated']==1


@pytest.mark.parametrize('bad,match',[
 ('D01,2026-01-15,100','invalid month'),('D99,2026-01-01,100','orphan'),
 ('D01,2026-01-01,-1','invalid'),('D01,2026-01-01,','missing'),
 ('D01,2026-01-01,NaN','finite|invalid|decimal'),
 ('D01,2026-01-01,100\nD01,2026-01-01,100','duplicate'),
 ('D01,2026-01-01,100,extra','row width')])
def test_bad_source_diagnostics(tmp_path,bad,match):
    p=tmp_path/'budget.csv';p.write_text('department_id,month,budget_payroll_cost\n'+bad+'\n')
    with pytest.raises(ValueError,match=match):validated_rows(p,'budget_payroll_dept_month',{'D01'},{date(2026,1,1)})


def test_target_units_nulls_and_range_validation(tmp_path):
    p=tmp_path/'targets.csv';header=','.join(TABLES['kpi_targets'])
    p.write_text(header+'\n2026-01-01,D01,0.94,0.5,1,\n')
    r=validated_rows(p,'kpi_targets',{'D01'},{date(2026,1,1)})[0]
    assert r['attendance_rate_target']==D('.94') and r['overtime_share_target_pct']==D('.5') and r['task_completion_target_pct'] is None
    p.write_text(header+'\n2026-01-01,D01,94,0.5,1,80\n')
    with pytest.raises(ValueError,match='invalid attendance'):validated_rows(p,'kpi_targets',{'D01'},{date(2026,1,1)})


@pytest.fixture(scope='module')
def company(tmp_path_factory):
    parent=tmp_path_factory.mktemp('pq10');authority,caller=clone_company(parent/'company')
    (authority.parent/'latest.json').write_text(json.dumps(dict(generation=authority.generation.name)))
    from shutil import copyfile
    copyfile(ROOT/'data/remediation/pq09_reference.json',authority.parent/'pq09_reference.json')
    warehouse=parent/'budget.duckdb';build(authority.parent,warehouse)
    service=CompanyBudgetService(authority,warehouse)
    product=service.query(caller)
    return authority,caller,service,product


def test_native_warehouse_and_repeatable_load(company):
    a,c,s,p=company
    first=check(a,s.warehouse)
    build(a.parent,s.warehouse);second=check(a,s.warehouse)
    assert first['audit']==second['audit']
    with duckdb.connect(str(s.warehouse),read_only=True) as con:
        assert con.execute('select count(*) from dw.budget_payroll_dept_month').fetchone()==(198,)
        assert con.execute('select count(*) from metrics.kpi_targets').fetchone()==(180,)
        assert con.execute('select count(*) from dw.kpi_targets where task_completion_target_pct is null').fetchone()==(18,)
        assert 'DECIMAL' in str(con.execute('describe dw.budget_payroll_dept_month').fetchall()[2][1])


def test_exact_company_reconciliation_and_all_ten_groups(company):
    a,c,s,p=company
    assert p['totals']['actual']==D('454911413.80') and p['totals']['budget']==D('456396000')
    assert p['totals']['variance']==D('-1484586.20')
    assert len(p['comparison'])==10 and all(r['actual'] is not None and r['budget'] is not None for r in p['comparison'])
    assert len(p['monthly'])==90 and len(p['scorecard'])==360
    assert p['reconciliation']==dict(status='EXACT',difference=D(0),pq09='MATCH')
    assert len({(r['key'],r['month']) for r in p['monthly']})==90


def test_independent_source_department_months_and_ranking(company):
    a,c,s,p=company
    with (ROOT/'03_Data/csv/budget_payroll_dept_month.csv').open() as f:budgets=list(csv.DictReader(f))
    with duckdb.connect(str(a.database),read_only=True) as con:
        names=dict(con.execute('select department_id,department_name from reporting.dim_department').fetchall())
        for r in p['monthly']:
            ids={d for d,n in names.items() if n in a._catalog[r['key']]['keys']}
            actual=con.execute("select sum(employer_cost) from reporting.fact_payroll where department_id in (select unnest(?)) and date_trunc('month',period_end_date)=?",[sorted(ids),r['month']]).fetchone()[0]
            budget=sum(D(b['budget_payroll_cost']) for b in budgets if b['department_id'] in ids and b['month']==str(r['month']))
            assert (r['actual'],r['budget'],r['variance'])==(actual,budget,actual-budget)
    assert [r['variance'] for r in p['ranking']]==sorted([r['variance'] for r in p['comparison']],reverse=True)
    assert len(p['recommendations'])==2
    assert [r['department'] for r in p['recommendations']]==[r['label'] for r in p['ranking'][:2]]


def test_complete_kpi_targets_units_pool_and_sample_mapping(company):
    a,c,s,p=company
    with (ROOT/'03_Data/csv/kpi_targets.csv').open() as f:
        source={(x['department_id'],x['month']):x for x in csv.DictReader(f)}
    with duckdb.connect(str(a.database),read_only=True) as con:
        for r in p['scorecard']:
            dep=next(d for d,n in con.execute('select department_id,department_name from reporting.dim_department').fetchall() if n==r['label'])
            value=source[dep,str(r['month'])][KPIS[r['kpi']]['field']]
            expected=D(value)*(100 if r['kpi']=='attendance' else 1) if value else None
            assert r['target']==expected
            if r['kpi']=='tasks' and r['actual'] is not None:
                ids={d for d,n in con.execute('select department_id,department_name from reporting.dim_department').fetchall() if n in a._catalog[r['key']]['keys']}
                n,d=con.execute("select count(*) filter(where t.status='Done'),count(*) filter(where t.status<>'Cancelled') from reporting.fact_task t join reporting.dim_team g using(team_id) join reporting.dim_sprint s using(sprint_id) where g.department_id in(select unnest(?)) and date_trunc('month',s.end_date)=?",[sorted(ids),r['month']]).fetchone()
                assert r['actual']==D(100)*n/d
    assert p['kpi_summary']==dict(met=257,evaluated=310,amber=23,red=30,no_target=9,not_evaluated=41)


def test_native_targets_are_separate_from_financial_pool_and_keep_actuals(company):
    a,c,s,p=company
    native=[r for r in p['scorecard'] if r.get('source_department')=='D10']
    assert len(native)==36 and {r['label'] for r in native}=={'Legal & Compliance'}
    assert len(p['pooled_actuals'])==36 and sum(r['actual'] is not None for r in p['pooled_actuals'])==27
    assert all(r['target'] is None for r in p['pooled_actuals'])
    assert sum(r['status']=='GREEN' for r in native)==13
    assert [r['month'].month for r in native if r['kpi']=='attendance' and r['actual'] is not None]==[2,4]
    assert [r['month'].month for r in native if r['kpi']=='attrition' and r['actual'] is not None]==[8,9]
    assert all(r['actual']==0 for r in native if r['kpi']=='overtime')
    assert all(r['reason']=='M04_POPULATION_BELOW_TEN' for r in native if r['kpi']=='attrition' and r['actual'] is None)
    assert len([r for r in p['scorecard'] if r['reason']=='M03_COUNT_RECONSTRUCTION'])==27
    with duckdb.connect(str(a.parent/'privacy_ledger.duckdb'),read_only=True) as ledger:
        ledger.execute("SET TimeZone='UTC'");check_ledger(a.parent,ledger)
        proofs=ledger.execute("select r.proof_json from pq06_quantitative_reproofs r join pq06_quantitative_atoms a using(atom_key) where r.proof_code='PQ10_NATIVE_ATTENDANCE_V1:D10' and a.period between '2026-01-01' and '2026-09-01'").fetchall()
        assert len(proofs)==2
    assert next(r for r in p['comparison'] if r['label']=='Other departments')['actual']==D('16699750.48')


def test_attendance_refinement_fails_closed_on_small_groups_and_unproved_solver(monkeypatch):
    import src.budget_privacy as bp
    records=tuple([('A',28,19,0,20,1)]*4+[('B',28,19,0,20,1)])
    assert bp.attendance_refinement(records,('A',),('attendance_rate',))[0] is False
    records=tuple([('A',28,19,0,20,1)]*9+[('B',28,19,0,20,1)])
    class Failed:
        x=None
    monkeypatch.setattr(bp,'milp',lambda *a,**k:Failed())
    bp.attendance_refinement.cache_clear()
    assert bp.attendance_refinement(records,('A',),('attendance_rate',))==(False,'INTEGER_WITNESS_NOT_PROVEN')
    bp.attendance_refinement.cache_clear()


def test_service_auth_filter_and_code_integrity(company):
    a,c,s,p=company
    s.validate_cache(c)
    with pytest.raises(Denied,match='UNAUTHENTICATED'):s.query(object())
    with pytest.raises(Denied,match='UNAUTHENTICATED'):s.validate_cache(object())
    for selection in [dict(departments=['D00']),dict(departments=[]),dict(kpis=['salary']),dict(amber_scale=D(-1)),dict(start=date(2020,1,1))]:
        with pytest.raises(Denied):s.query(c,**selection)
    old=s._code;s._code='changed'
    try:
        with pytest.raises(Denied,match='CODE_CHANGED'):s.query(c)
        with pytest.raises(Denied,match='CODE_CHANGED'):s.validate_cache(c)
    finally:s._code=old


def test_single_month_one_group_and_multi_group_filters(company):
    a,c,s,p=company
    keys=[r['key'] for r in p['comparison'][:2]]
    r=s.query(c,start=date(2026,9,1),end=date(2026,9,1),departments=keys,kpis=['overtime'])
    expected=[x for x in p['monthly'] if x['key'] in keys and x['month']==date(2026,9,1)]
    assert r['totals']['actual']==sum(x['actual'] for x in expected)
    assert len(r['comparison'])==2 and len(r['monthly'])==2 and len(r['scorecard'])==2
    r=s.query(c,start=date(2025,4,1),end=date(2025,4,1),departments=keys[:1])
    assert len(r['comparison'])==1 and len(r['scorecard'])==4


def test_no_individual_payload_chart_and_findings(company):
    a,c,s,p=company
    payload=json.dumps(p,default=str)
    assert all(t not in payload for t in ('EMP-','employee_id','payroll_item_id','full_name','owner_token'))
    assert len(charts(p))==4 and len(findings(p))>=3
    for title,fig in charts(p):
        assert all(trace.hovertemplate for trace in fig.data)
    with duckdb.connect(str(a.parent/'privacy_ledger.duckdb'),read_only=True) as ledger:
        ledger.execute("SET TimeZone='UTC'");check_ledger(a.parent,ledger)


@pytest.mark.parametrize('opening,exits,expected',[(9,0,None),(10,0,D(0)),(20,1,None),(20,4,None)])
def test_attrition_official_minimum_and_small_exit_reconstruction(opening,exits,expected):
    data=dict(identities={str(i) for i in range(opening)},opening=[dict(employee_id=str(i),department_id='A',month=date(2026,1,1)) for i in range(opening)],events=[dict(employee_id=str(i),department_id='A',month=date(2026,1,1)) for i in range(exits)])
    with duckdb.connect() as con:
        DisclosureLedger(con,data['identities'])
        r=release_attrition(data,{'a':{'A'}},[date(2026,1,1)],con,'test')
        assert r.get(('a',date(2026,1,1)))==expected


def test_no_fabricated_overspend_recommendation():
    assert recommendations([dict(label='A',**variance(D(90),D(100)))])==[]


@pytest.mark.parametrize('size,paying,expected',[(4,0,None),(5,0,D(0)),(5,1,None),(10,4,None),(10,5,D('.5'))])
def test_overtime_minimum_and_sensitive_paying_cohort(size,paying,expected):
    from src.budget_metrics import overtime_rate
    cells=[dict(numerator=D(paying),denominator=D(1000),calculation_status='AVAILABLE')]
    assert overtime_rate(cells,set(range(size)),set(range(paying)),1)==expected


def test_page_signed_out_does_not_read_business_values(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.delenv('PULSEIQ_LOCAL_OWNER',raising=False)
    monkeypatch.delenv('PULSEIQ_OWNER_TOKEN',raising=False)
    app=AppTest.from_file(str(ROOT/'pages/7_Budget_vs_actual.py')).run(timeout=30)
    assert not app.exception and len(app.metric)==0


def test_zero_budget_findings_and_missing_overtime_do_not_crash():
    from src.budget_metrics import overtime_rate
    r=dict(label='Zero baseline',**variance(D(10),D(0)))
    p=dict(totals=r,ranking=[r],trend=[],kpi_summary=dict(met=0,evaluated=0))
    assert 'undefined %' in findings(p)[1]
    p['totals']=dict(label='On budget',**variance(D(10),D(10)))
    assert 'exactly on' in findings(p)[0]
    assert overtime_rate([dict(numerator=None,denominator=None,calculation_status='MISSING_INPUT')],set(range(5)),set(),1) is None
