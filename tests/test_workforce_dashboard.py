"""PQ-05 calculations, independent source reconciliation and fail-closed release."""

import ast
from collections import Counter
from copy import copy
import csv
import hashlib
from datetime import date, timedelta
from itertools import combinations
from pathlib import Path
from shutil import copyfile

import duckdb
import pytest

from src.etl import ROOT
from src.metric_governance import Denied, Principal
from src.workforce_charts import BLUE, ORANGE, distribution, flows, summarize, trend
from src.workforce_demo import provision_demo
from src import workforce_metrics
from src.workforce_metrics import WorkforceService, _SyntheticBuild, _privacy_proof
from src.workforce_runtime import official_status


@pytest.fixture(scope='session')
def workforce(tmp_path_factory):
    return provision_demo(tmp_path_factory.mktemp('pq05'))


@pytest.fixture(scope='session')
def product(workforce):
    service,caller=workforce
    return service.query(caller)


@pytest.fixture
def changed(workforce,tmp_path):
    original,caller=workforce
    service=copy(original)
    service._gate=copy(original._gate)
    path=tmp_path/'changed.duckdb'
    copyfile(original._database,path)
    service._database=path
    service._gate._database=path
    return service,caller


def test_independent_csv_headcount_event_and_demographic_reconciliation(workforce,product):
    """Separate Python date predicates and counters, not the production SQL."""
    service,caller=workforce
    source=service._database.parent/'03_Data/csv'
    def read(name):
        with (source/f'{name}.csv').open(encoding='utf-8-sig',newline='') as f:
            return list(csv.DictReader(f))
    employees=read('dim_employee')
    assert {e['work_mode'] for e in employees}<={'Onsite','Hybrid','Remote'}
    location={r['work_location']:r['city_tier'] for r in read('dim_location')}
    departments={r['department_id']:r['department_name'] for r in read('dim_department')}
    for r in product['counts']:
        month=r['month_start_date']
        end=(month.replace(day=28)+timedelta(days=4)).replace(day=1)-timedelta(days=1)
        people=[e for e in employees if e['department_id']==r['department_id']]
        active={e['employee_id'] for e in people if e['valid_from']<=str(end)<=e['valid_to']
                and e['hire_date']<=str(end) and (not e['exit_date'] or e['exit_date']>str(end))}
        assert r['headcount']==len(active)
        for field,key in [('hire_date','hires'),('exit_date','exits')]:
            identities={e['employee_id'] for e in people if e[field] and str(month)<=e[field]<=str(end)
                        and e['valid_from']<=e[field]<=e['valid_to']}
            assert r[key]==len(identities)
    end=date(2026,9,30)
    expected=Counter()
    for e in employees:
        if e['hire_date']<=str(end) and (not e['exit_date'] or e['exit_date']>str(end)):
            expected[(e['department_id'],departments[e['department_id']],location[e['work_location']],
                      e['work_mode'],'Level '+e['job_level'])]+=1
    actual=Counter({(r['department_id'],r['department_name'],r['location_tier'],r['work_mode'],r['employee_level']):r['value']
                    for r in product['mix'] if r['value']})
    assert actual==expected
    before=hashlib.sha256(service._database.read_bytes()).hexdigest()
    assert service.query(caller)==product
    assert hashlib.sha256(service._database.read_bytes()).hexdigest()==before
    assert summarize(product)==dict(headcount=345,opening=300,hires=65,exits=20,change=45,
        percent=15.0,movement=0,monthly=[
            dict(month=date(2026,m,1),headcount=n,hires=h,exits=x)
            for m,n,h,x in [(1,300,0,0),(2,320,20,0),(3,315,0,5),(4,325,10,0),
                            (5,340,15,0),(6,335,0,5),(7,335,0,0),(8,335,10,10),(9,345,10,0)]])


def test_department_and_month_filters_update_every_component(workforce):
    service,caller=workforce
    result=service.query(caller,start=date(2026,8,1),end=date(2026,9,1),departments=['D01'])
    s=summarize(result)
    assert (s['headcount'],s['opening'],s['hires'],s['exits'],s['change'])==(140,140,10,10,0)
    assert {r['department_id'] for r in result['mix']}=={'D01'}
    assert sum(r['value'] for r in result['mix'])==s['headcount']
    assert len(s['monthly'])==2
    assert all(r['month_start_date']>=date(2026,8,1) for r in result['counts'])


def test_single_month_and_empty_selections(workforce):
    service,caller=workforce
    result=service.query(caller,start=date(2026,9,1),end=date(2026,9,1),departments=['D02'])
    assert summarize(result)['headcount']==70
    empty=service.query(caller,departments=[])
    assert not empty['counts'] and not empty['mix']
    assert summarize(empty)['headcount']==0
    assert summarize(empty)['percent'] is None


@pytest.mark.parametrize('kwargs',[
    {'start':date(2026,9,1),'end':date(2026,1,1)},
    {'start':date(2025,12,1)}, {'start':'2026-01-01'},
    {'end':date(2026,10,1)}, {'departments':['D99']},
    {'departments':'D01'}, {'departments':["D01' OR 1=1 --"]},
])
def test_invalid_filters_rejected(workforce,kwargs):
    service,caller=workforce
    with pytest.raises(Denied):
        service.query(caller,**kwargs)


def test_opaque_identity_and_metric_scope_required(workforce):
    service,_=workforce
    for forged in (None,{},'local-synthetic-viewer',object()):
        with pytest.raises(Denied,match='UNAUTHENTICATED'):
            service.query(forged)
    with pytest.raises(Denied,match='UNAUTHENTICATED'):
        service.authenticate('client-invented-admin')
    gate=service._gate
    handle=object()
    gate._callers[handle]=Principal('limited',frozenset({'M01'}),frozenset({'workforce'}))
    try:
        with pytest.raises(Denied,match='UNAUTHORIZED_SCOPE'):
            service.query(handle)
    finally:
        del gate._callers[handle]


def test_authorized_department_scope_cannot_be_expanded(workforce):
    service,_=workforce
    handle=object()
    service._gate._callers[handle]=Principal('D02-only',frozenset({'M01','M02','M03'}),
                                            frozenset({'workforce'}),frozenset({'D02'}))
    try:
        result=service.query(handle)
        assert {d for d,_ in result['departments']}=={'D02'}
        assert summarize(result)['headcount']==70
        with pytest.raises(Denied,match='UNAUTHORIZED_SCOPE'):
            service.query(handle,departments=['D01'])
    finally:
        del service._gate._callers[handle]


@pytest.mark.parametrize('mutation',[
    'UPDATE dw.dim_employee SET job_level=99 WHERE employee_key=900001',
    'DELETE FROM dq.dq_results',
    'DELETE FROM metrics.release_approvals',
    'UPDATE metrics.release_approvals SET signature=\'forged\'',
    'CREATE OR REPLACE VIEW metrics.pq05_mix AS SELECT * EXCLUDE(value),value+5 AS value FROM metrics.pq05_members',
    'CREATE OR REPLACE VIEW metrics.pq05_members AS SELECT * FROM metrics.pq05_members WHERE false',
])
def test_source_quality_or_view_tampering_blocks_release(changed,mutation):
    service,caller=changed
    with duckdb.connect(str(service._database)) as con:
        if 'EXCLUDE(value)' in mutation:
            con.execute('CREATE OR REPLACE VIEW metrics.pq05_mix AS SELECT month_start_date,department_id,department_name,location_tier,work_mode,employee_level,999::BIGINT AS value FROM metrics.pq05_members')
        elif 'WHERE false' in mutation:
            con.execute('CREATE OR REPLACE VIEW metrics.pq05_members AS SELECT * FROM dw.dim_employee WHERE false')
        else:
            con.execute(mutation)
    with pytest.raises(Denied):
        service.query(caller)


def test_stale_full_gate_cannot_release(changed):
    service,caller=changed
    now=service._gate._clock()
    service._gate._clock=lambda:now+timedelta(hours=25)
    with pytest.raises(Denied,match='STALE_QUALITY_OR_LOAD'):
        service.query(caller)


def test_no_official_path_or_self_asserted_demo_capability():
    for capability in (ROOT/'data/pulseiq.duckdb', {'synthetic':True},None):
        with pytest.raises(Denied,match='SYNTHETIC_HOST_CAPABILITY_REQUIRED'):
            WorkforceService(capability)
    status=official_status()
    assert status['reporting']=='BLOCKED'
    assert status['gate']=='BLOCK'
    assert status['counts']=={'PASS':1,'FAIL':13,'ERROR':0,'NOT_EVALUATED':0}


@pytest.mark.parametrize('size,safe',[(1,False),(4,False),(5,True),(6,True),(10,True)])
def test_whole_product_minimum_and_complementary_suppression(size,safe):
    with duckdb.connect() as con:
        con.execute('CREATE SCHEMA metrics')
        con.execute('''CREATE TABLE metrics.pq05_members AS
            SELECT range::VARCHAR employee_id, DATE '2026-01-01' month_start_date,
            'D01' department_id,'People' department_name,'Tier 1' location_tier,
            'Hybrid' work_mode,'Level 1' employee_level,1 active,0 hired,0 exited
            FROM range(?)''',[size])
        # Add a large complementary cohort: this never authorizes the small one.
        con.execute("INSERT INTO metrics.pq05_members SELECT 'other-'||range::VARCHAR,DATE '2026-01-01','D02','Operations','Tier 2','Office','Level 2',1,0,0 FROM range(10)")
        if safe:
            assert _privacy_proof(con)['smallest_class']==min(size,10)
        else:
            with pytest.raises(Denied,match='WORKFORCE_PRIVACY_WITHHELD'):
                _privacy_proof(con)


def test_temporal_difference_is_checked_globally():
    with duckdb.connect() as con:
        con.execute('CREATE SCHEMA metrics')
        con.execute("""CREATE TABLE metrics.pq05_members AS SELECT range::VARCHAR employee_id,
            DATE '2026-01-01' month_start_date,'D01' department_id,'People' department_name,
            'Tier 1' location_tier,'Hybrid' work_mode,'Level 1' employee_level,
            1 active,0 hired,0 exited FROM range(10)""")
        # Both months' totals pass naive k=5, but one person's change is exposed.
        con.execute("INSERT INTO metrics.pq05_members SELECT employee_id,DATE '2026-02-01',department_id,department_name,location_tier,work_mode,employee_level,1,0,0 FROM metrics.pq05_members WHERE employee_id<>'0'")
        with pytest.raises(Denied,match='WORKFORCE_PRIVACY_WITHHELD'):
            _privacy_proof(con)


@pytest.mark.parametrize('corruption',['null','duplicate'])
def test_ambiguous_or_missing_identity_withholds_the_whole_product(corruption):
    with duckdb.connect() as con:
        con.execute('CREATE SCHEMA metrics')
        con.execute("""CREATE TABLE metrics.pq05_members AS SELECT range::VARCHAR employee_id,
            DATE '2026-01-01' month_start_date,'D01' department_id,'People' department_name,
            'Tier 1' location_tier,'Hybrid' work_mode,'Level 1' employee_level,
            1 active,0 hired,0 exited FROM range(10)""")
        if corruption=='null':
            con.execute("UPDATE metrics.pq05_members SET employee_id=NULL WHERE employee_id='0'")
        else:
            con.execute('INSERT INTO metrics.pq05_members SELECT * FROM metrics.pq05_members LIMIT 1')
        with pytest.raises(Denied):
            _privacy_proof(con)


def test_failed_extension_provisioning_rolls_back(changed,tmp_path,monkeypatch):
    service,_=changed
    with duckdb.connect(str(service._database)) as con:
        con.execute('DROP VIEW metrics.pq05_mix')
        con.execute('DROP VIEW metrics.pq05_members')
    sql=workforce_metrics.SQL.read_text(encoding='utf-8')
    sql=sql.replace('o.work_mode,', "CASE WHEN o.employee_id='EMP-9001' THEN 'unique' ELSE o.work_mode END AS work_mode,")
    bad=tmp_path/'privacy_failure.sql'
    bad.write_text(sql,encoding='utf-8')
    monkeypatch.setattr(workforce_metrics,'SQL',bad)
    with pytest.raises(Denied,match='WORKFORCE_PRIVACY_WITHHELD'):
        WorkforceService(_SyntheticBuild(service._gate,service._gate._manifest['snapshot']))
    with duckdb.connect(str(service._database),read_only=True) as con:
        assert con.execute("SELECT count(*) FROM duckdb_views() WHERE view_name IN ('pq05_members','pq05_mix')").fetchone()[0]==0
        assert con.execute('SELECT count(*) FROM metrics.metric_metadata').fetchone()[0]==28


def test_repeated_complementary_queries_stay_in_five_person_blocks(product):
    # Every possible department subset and its complement, for every released
    # month. All published differences are multiples of five in this demo.
    ids=[d for d,_ in product['departments']]
    for n in range(5):
        for subset in combinations(ids,n):
            for month in product['months']:
                for key in ('headcount','hires','exits'):
                    value=sum(r[key] for r in product['counts'] if r['department_id'] in subset and r['month_start_date']==month)
                    assert value%5==0


@pytest.mark.parametrize('builder',[trend,flows,
    lambda p:distribution(p,'department_name'),lambda p:distribution(p,'location_tier'),
    lambda p:distribution(p,'work_mode'),lambda p:distribution(p,'employee_level')])
def test_findings_exact_tooltips_palette_and_axes(product,builder):
    title,takeaway,fig=builder(product)
    assert title and any(c.isdigit() for c in title)
    assert any(c.isdigit() for c in takeaway)
    assert fig.layout.font.family=='Arial'
    assert fig.layout.xaxis.tickangle==0
    for trace in fig.data:
        assert trace.hovertemplate and ':,.0f}' in trace.hovertemplate
        color=trace.line.color if trace.type=='scatter' else trace.marker.color
        assert color in {BLUE,ORANGE}
        axis=fig.layout.xaxis if trace.orientation=='h' else fig.layout.yaxis
        assert axis.rangemode=='tozero'
        if trace.orientation=='h':
            assert axis.showgrid and axis.gridcolor=='#E7E9ED'
    assert summarize(product)['headcount']==sum(r['value'] for r in product['mix'])


def test_dashboard_modules_have_no_warehouse_or_raw_access():
    for path in [ROOT/'app.py',*sorted((ROOT/'pages').glob('*.py')),ROOT/'src/workforce_charts.py']:
        tree=ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node,(ast.Import,ast.ImportFrom)):
                imports=[n.name for n in node.names] if isinstance(node,ast.Import) else [node.module or '']
                assert not any(x.startswith(('duckdb','pandas','src.workforce_demo')) for x in imports)
        assert 'dw.' not in path.read_text(encoding='utf-8')
        assert 'raw.' not in path.read_text(encoding='utf-8')
