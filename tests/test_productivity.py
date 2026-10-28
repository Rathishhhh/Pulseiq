"""PQ-08 numerical edge cases, native-partition privacy and authenticated UI."""
from datetime import date,timedelta
import json
from pathlib import Path
import duckdb
import pytest
from src.productivity_metrics import components,permissions,aggregate
from src.productivity_reporting import CompanyProductivityService,reserve_cell
from src.productivity_charts import charts,findings
from src.metric_governance import Denied
from src.attendance_privacy import ensure_tables
from src.reporting_integrity import check_ledger,ledger_state
from test_attrition import clone_company

ROOT=Path(__file__).resolve().parents[1]


def task(i,status='Done',points=3,days=2,reopens=0,timely=True):
    start=date(2026,9,7);end=date(2026,9,18)
    return dict(task_id=f'PRIVATE-TASK-{i}',status=status,story_points=points,started_date=start,
        completed_date=start+timedelta(days=days) if timely else end+timedelta(days=1),
        due_date=end,reopened_count=reopens,task_type='Feature')


def test_reopened_done_counts_once_cancelled_excluded_and_overdue_cutoff():
    c=components([task(1,reopens=2),task(2,'Cancelled',reopens=2),task(3,'Blocked'),task(4,'In Progress')])
    assert (c['velocity'],c['done'],c['reopened'],c['cancelled'],c['blocked'],c['overdue'])==(3,1,1,1,1,2)
    assert c['cycle']==2 and c['on_time']==100


@pytest.mark.parametrize('size,allowed',[(0,False),(4,False),(5,True),(10,True)])
def test_official_five_task_minimum(size,allowed):
    assert ('cycle' in permissions([task(i) for i in range(size)]))==allowed


def test_done_population_cannot_be_enlarged_by_unfinished_tasks():
    records=[task(i) for i in range(4)]+[task(i+4,'Blocked') for i in range(6)]
    result=aggregate([records],[permissions(records)])
    assert result['cycle'] is None and result['on_time'] is None
    assert result['statuses']['cycle']=='PRIVACY_RESTRICTED'
    assert result['blocked']==6 and result['velocity']==12


def test_zero_done_has_undefined_rates_and_measured_zero_points():
    records=[task(i,'Cancelled') for i in range(8)]
    result=aggregate([records],[permissions(records)])
    assert result['velocity']==result['blocked']==result['reopened']==0
    assert result['cycle'] is None and result['on_time'] is None
    assert result['statuses']['cycle']=='ZERO_DENOMINATOR'


def test_missing_native_source_is_not_a_zero_or_privacy_restriction():
    result=aggregate([[]],[set()])
    assert result['velocity'] is None and result['statuses']['velocity']=='NO_SOURCE_DATA'


def test_weighted_components_not_average_of_sprint_rates():
    a=[task(i,days=1,timely=False) for i in range(5)]
    b=[task(100+i,days=3) for i in range(15)]
    c=aggregate([a,b],[permissions(a),permissions(b)])
    assert c['on_time']==75 and c['cycle']==(5*12+15*3)/20


def test_switching_filters_cannot_reconstruct_a_small_native_cell():
    cells=[[task(i) for i in range(4)],[task(100+i) for i in range(8)],[task(200+i) for i in range(5)]]
    for bits in range(1,8):
        parts=[p for i,p in enumerate(cells) if bits&(1<<i)]
        result=aggregate(parts,[permissions(p) for p in parts])
        assert (result['cycle'] is None)==bool(bits&1)
        assert (result['velocity'] is None)==bool(bits&1)
    # No released union contains the protected cell, so subtraction has no
    # coefficient on it. This remains true for every combination of filters.


def test_cancelled_complement_cannot_reconstruct_four_eligible_tasks():
    unsafe=[task(i) for i in range(4)]+[task(10+i,'Cancelled') for i in range(6)]
    safe=[task(100+i) for i in range(8)]
    assert components(unsafe)['assigned']-components(unsafe)['cancelled']==4
    # Without joint masking, Done / (Assigned - Cancelled) would reveal the
    # below-minimum M22 rate even while Eligible itself appeared restricted.
    for parts in ([unsafe],[safe,unsafe]):
        result=aggregate(parts,[permissions(p) for p in parts])
        assert all(result[k] is None for k in ('done','eligible','assigned','cancelled','velocity'))
        assert result['work_mix'] is None
    assert aggregate([safe],[permissions(safe)])['velocity']==24


def test_fixed_partition_rejects_overlap_source_changes_and_mask_changes():
    records=[task(i) for i in range(5)]
    with duckdb.connect() as c:
        ensure_tables(c)
        reserve_cell(c,'a','one',records,permissions(records),'history')
        before=c.execute('SELECT * FROM pq06_quantitative_atoms').fetchall()
        reserve_cell(c,'a','one',records,permissions(records),'new-history')
        assert c.execute('SELECT * FROM pq06_quantitative_atoms').fetchall()==before
        with pytest.raises(Denied,match='OVERLAPPING'):reserve_cell(c,'b','two',records,permissions(records),'history')
        with pytest.raises(Denied,match='PARTITION_CHANGED'):reserve_cell(c,'a','one',records,set(),'history')
        records[0]['story_points']=13
        with pytest.raises(Denied,match='PARTITION_CHANGED'):reserve_cell(c,'a','one',records,permissions(records),'history')


@pytest.fixture(scope='module')
def company(tmp_path_factory):
    authority,caller=clone_company(tmp_path_factory.mktemp('pq08-company'))
    service=CompanyProductivityService(authority)
    return authority,caller,service,service.query(caller)


@pytest.mark.parametrize('kw',[dict(team='unknown'),dict(sprints=[]),dict(sprints=['SP-38','SP-38']),
    dict(sprints=['unknown']),dict(sprints='SP-38'),dict(team=['T01'])])
def test_authorized_scope_rejects_unrecognized_or_partial_filters(company,kw):
    _,caller,service,_=company
    with pytest.raises(Denied):service.query(caller,**kw)


def test_caller_and_host_authority_are_required(company):
    _,_,service,_=company
    with pytest.raises(Denied,match='UNAUTHENTICATED'):service.query(object())
    with pytest.raises(Denied,match='HOST_COMPANY_AUTHORITY'):CompanyProductivityService(object())


def test_source_scoped_checks_fail_closed(company):
    authority,caller,service,_=company
    quality=authority.report['reporting_quality']['checks']
    row=next(r for r in quality if r['check_id']=='DQ-C09');old=row['status']
    try:
        row['status']='FAIL'
        with pytest.raises(Denied,match='SOURCE_QUALITY_BLOCKED'):service.query(caller)
    finally:row['status']=old


def test_real_charts_findings_scope_and_no_individual_fields(company):
    _,caller,service,p=company
    assert len(charts(p))==6 and len(findings(p))==3
    assert len(p['comparison'])==16 and len(p['trend'])==6
    text=json.dumps(p,default=str)
    for forbidden in ('TASK-','EMP-','assignee','employee_key','team_lead_employee'):assert forbidden not in text
    assert all('velocity' not in r for r in p['comparison'])
    changed=service.query(caller,team='T02',sprints=['SP-38','SP-01'])
    assert [r['sprint_id'] for r in changed['trend']]==['SP-01','SP-38']
    assert changed['totals']['velocity']!=p['totals']['velocity']
    assert len(findings(service.query(caller,team='T02',sprints=['SP-38'])))==3
    for _,fig in charts(p):assert all(t.hovertemplate for t in fig.data)


def test_repeated_authenticated_filters_preserve_signed_history(company):
    authority,caller,service,_=company
    with duckdb.connect(str(authority.parent/'privacy_ledger.duckdb')) as c:
        c.execute("SET TimeZone='UTC'")
        check_ledger(authority.parent,c);before=ledger_state(c)
    service.query(caller);service.query(caller)
    with duckdb.connect(str(authority.parent/'privacy_ledger.duckdb')) as c:
        c.execute("SET TimeZone='UTC'")
        check_ledger(authority.parent,c);assert ledger_state(c)==before


def test_real_page_authentication_filters_and_three_findings(company,monkeypatch):
    from streamlit.testing.v1 import AppTest
    authority,_,_,p=company
    monkeypatch.setattr('src.workforce_runtime.company_resource',lambda:authority)
    monkeypatch.delenv('PULSEIQ_LOCAL_OWNER',raising=False)
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=300).run()
    app.switch_page('pages/5_Team_productivity.py').run()
    assert not app.exception and not app.metric
    app.text_input(key='pq08_owner_token').set_value('not-authorized').run()
    assert not app.exception and not app.metric
    app.text_input(key='pq08_owner_token').set_value((authority.parent/'owner_token.txt').read_text().strip()).run()
    assert not app.exception and len(app.metric)==5 and len(app.get('plotly_chart'))==6
    assert sum(m.value.startswith(('**1.**','**2.**','**3.**')) for m in app.markdown)==3
    assert app.metric[0].value==f"{p['totals']['velocity']:,}"
    app.selectbox(key='pq08_team').set_value('T02').run()
    app.multiselect(key='pq08_sprints').set_value(['SP-38']).run()
    assert not app.exception and len(app.metric)==5
    app.multiselect(key='pq08_sprints').set_value([]).run()
    assert not app.exception and not app.metric and not app.get('plotly_chart')
