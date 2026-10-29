"""PQ-09 money, governed components, disclosure composition and rendered page."""
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import duckdb
import pytest
from src.payroll_metrics import components,permissions,aggregate,money,load,load_roles,role_partition,role_cells,ROLE_POOL
from src.payroll_reporting import CompanyPayrollService,reserve_cell,reserve_roles,release_m10_denominator
from src.payroll_charts import charts,findings
from src.attendance_privacy import ensure_tables,validate_count_history
from src.company_reporting import DisclosureLedger
from src.reporting_remediation import POLICY
from src.reporting_integrity import check_ledger
from src.metric_governance import Denied
from src.payroll_reconciliation import reference_rows,FINANCE_EXPLANATION
from test_attrition import clone_company

ROOT=Path(__file__).resolve().parents[1]


def record(i,month=date(2026,9,1),gross='100.11',net='80.09',employer='110.12'):
    return dict(payroll_item_id=f'PRIVATE-ITEM-{i}-{month}',employee_id=f'PRIVATE-PERSON-{i}',
        month=month,gross=Decimal(gross),net=Decimal(net),employer=Decimal(employer))


def test_exact_decimal_gross_net_employer_and_distinct_multi_month_denominator():
    a=[record(i) for i in range(5)];b=[record(i,date(2026,8,1)) for i in range(5)]
    c=components(a+b)
    assert (c['gross'],c['net'],c['employer'])==(Decimal('1001.10'),Decimal('800.90'),Decimal('1101.20'))
    assert len(c['people'])==5 and c['cost_per_employee']==Decimal('220.24')
    assert c['cost_per_employee']!=Decimal('110.12')


def test_pooled_money_and_rate_are_not_averages_of_department_averages():
    a=[record(i,employer='120') for i in range(5)];b=[record(i+5,employer='240') for i in range(10)]
    c=components(a+b);assert c['cost_per_employee']==Decimal('200')


@pytest.mark.parametrize('size,allowed',[(0,False),(1,False),(4,False),(5,True),(10,True)])
def test_minimum_employee_population(size,allowed):
    assert permissions([record(i) for i in range(size)])==allowed


def test_rows_do_not_inflate_distinct_contributors():
    assert not permissions([record(1) for _ in range(10)])


def test_missing_and_zero_denominators_are_not_fabricated_money():
    assert components([])['cost_per_employee'] is None
    r=record(1);r['employer']=None
    assert components([r])['employer'] is None and components([r])['cost_per_employee'] is None
    assert not permissions([r]*5)


def test_joint_salary_witnesses_preserve_three_sums_and_constraints():
    actual=[record(i) for i in range(5)]
    assert permissions(actual)
    for i in range(5):
        worlds=[]
        for sign in (-1,1):
            rows=[r.copy() for r in actual];j=(i+1)%5
            for k in ('gross','net','employer'):
                rows[i][k]+=sign*Decimal('.01');rows[j][k]-=sign*Decimal('.01')
            assert all(rows[t]['employer']-rows[t]['gross']==actual[t]['employer']-actual[t]['gross'] for t in range(5))
            assert all(rows[t]['gross']-rows[t]['net']==actual[t]['gross']-actual[t]['net'] for t in range(5))
            for k in ('gross','net','employer'):assert components(rows)[k]==components(actual)[k]
            worlds.append(rows[i])
        assert all(worlds[0][k]!=worlds[1][k] for k in ('gross','net','employer'))


def test_all_filter_combinations_preserve_small_block_and_complement():
    cells=[[record(i) for i in range(4)],[record(10+i) for i in range(8)],[record(30+i) for i in range(5)]]
    for bits in range(1,8):
        parts=[p for i,p in enumerate(cells) if bits&(1<<i)]
        r=aggregate(parts,[permissions(p) for p in parts])
        assert (r['employer'] is None)==bool(bits&1)
        if bits&1:assert all(r[k] is None for k in ('gross','net','employer','cost_per_employee'))
    # A stable pooled group can release the genuine total without releasing
    # either a small department or a subtractable standalone complement.
    assert aggregate([cells[0]+cells[2]],[permissions(cells[0]+cells[2])])['employer'] is not None


def test_fixed_money_history_replays_and_rejects_repartition_or_source_change():
    records=[record(i) for i in range(5)]
    with duckdb.connect() as c:
        ensure_tables(c);assert reserve_cell(c,'one',records,'history')
        before=c.execute('select * from pq06_quantitative_atoms').fetchall()
        assert reserve_cell(c,'one',records,'new-history')
        assert c.execute('select * from pq06_quantitative_atoms').fetchall()==before
        with pytest.raises(Denied,match='OVERLAPPING'):reserve_cell(c,'split',records[:4],'history')
        records[0]['gross']+=1
        with pytest.raises(Denied,match='PARTITION_CHANGED'):reserve_cell(c,'one',records,'history')


def test_payroll_count_history_composes_with_existing_guard_and_rejects_non_count():
    with duckdb.connect() as c:
        guard=DisclosureLedger(c,{str(i) for i in range(10)})
        key=json.dumps([POLICY,'artifact',['PQ09_PAYROLL_DISTINCT',['group'], 'start','end']])
        assert guard.release(key,{str(i):1 for i in range(10)},'artifact')==10
        assert validate_count_history(c)
        assert guard.release('unsafe',{str(i):1 for i in range(4)},'artifact') is None
        c.execute('update disclosures set weights_json=?',[json.dumps({'one':10})])
        with pytest.raises(Denied,match='HISTORY'):validate_count_history(c)


def test_currency_rounding_is_explicit_half_up():
    assert money(Decimal('1234.565'))=='INR 1,234.57'
    assert money(Decimal('0'))=='INR 0.00' and money(None)=='Unavailable'


def test_releasing_complement_cannot_reconstruct_four_employee_count():
    with duckdb.connect() as c:
        guard=DisclosureLedger(c,{str(i) for i in range(9)})
        assert guard.release('total',{str(i):1 for i in range(9)},'artifact')==9
        assert guard.release('complement',{str(i):1 for i in range(5)},'artifact') is None


def test_finance_explanation_has_exactly_three_sentences():
    assert len([s for s in FINANCE_EXPLANATION.split('.') if s.strip()])==3


@pytest.fixture(scope='module')
def company(tmp_path_factory):
    authority,caller=clone_company(tmp_path_factory.mktemp('pq09-company'))
    service=CompanyPayrollService(authority)
    return authority,caller,service,service.query(caller)


def test_authenticated_governed_default_and_historical_joins(company):
    a,u,s,p=company
    assert p['totals']['gross'] is not None and len(p['trend'])==9 and len(p['comparison'])==10
    with duckdb.connect(str(a.database),read_only=True) as c:
        native=load(c)
        expected=c.execute("select sum(gross_pay),sum(net_pay),sum(employer_cost),count(distinct employee_id) from reporting.fact_payroll where period_end_date>='2026-01-01'").fetchone()
        assert len(native)==7340
        assert c.execute("select count(*) from remediation.excluded_records where table_name='fact_payroll'").fetchone()[0]==4
    assert tuple(p['totals'][k] for k in ('gross','net','employer'))==expected[:3]
    if p['totals']['cost_per_employee'] is not None:assert p['totals']['cost_per_employee']==expected[2]/expected[3]
    with duckdb.connect(str(a.parent/'privacy_ledger.duckdb'),read_only=True) as c:
        c.execute("SET TimeZone='UTC'");check_ledger(a.parent,c);assert validate_count_history(c)


@pytest.mark.parametrize('kw',[dict(departments=[]),dict(departments=['D00']),dict(departments=['unknown']),
    dict(start=date(2020,1,1)),dict(start=date(2026,9,1),end=date(2026,1,1)),dict(departments=['group-0','group-0'])])
def test_invalid_filters_fail_closed(company,kw):
    a,u,s,p=company
    with pytest.raises(Denied):s.query(u,**kw)


def test_authentication_cannot_be_skipped(company):
    a,u,s,p=company
    with pytest.raises(Denied,match='UNAUTHENTICATED'):s.query(object())


def test_dependency_failure_fails_closed(company):
    a,u,s,p=company
    check=next(c for c in a.report['reporting_quality']['checks'] if c['check_id']=='DQ-C01');old=check['status']
    try:
        check['status']='FAIL'
        with pytest.raises(Denied,match='SCOPED_QUALITY_BLOCKED'):s.query(u)
    finally:check['status']=old


def test_unrecognized_signed_quantitative_history_fails_closed(company):
    from src.reporting_integrity import anchor_ledger
    a,u,s,p=company
    with duckdb.connect(str(a.parent/'privacy_ledger.duckdb')) as c:
        c.execute("SET TimeZone='UTC'")
        c.execute("INSERT INTO pq06_quantitative_atoms VALUES ('unknown-test','unknown-financial-family','','[]','hash','[]','{}')")
        anchor_ledger(a.parent,c)
    try:
        with pytest.raises(Denied,match='UNKNOWN_QUANTITATIVE_HISTORY'):s.query(u)
    finally:
        with duckdb.connect(str(a.parent/'privacy_ledger.duckdb')) as c:
            c.execute("SET TimeZone='UTC'");c.execute("DELETE FROM pq06_quantitative_atoms WHERE atom_key='unknown-test'")
            anchor_ledger(a.parent,c)


def test_reference_for_department_is_not_fabricated_and_invalid_signature_is_rejected(company):
    from src.reporting_integrity import signature
    a,u,s,p=company;path=a.parent/'pq09_reference.json'
    payload=dict(payroll_source_sha={k.replace('\\','/'):v for k,v in a.report['source_hashes'].items()}['03_Data/csv/fact_payroll.csv'],company_months=[],reference_sha='source')
    try:
        path.write_text(json.dumps(dict(payload=payload,signature=signature((a.parent/'host_key.bin').read_bytes(),payload))))
        assert reference_rows(a,p['totals'],p['trend'],False)['status']=='DEPARTMENT_REFERENCE_UNAVAILABLE'
        path.write_text(json.dumps(dict(payload=payload,signature='tampered')))
        assert reference_rows(a,p['totals'],p['trend'],True)['status']=='REFERENCE_INTEGRITY_FAILED'
    finally:path.unlink(missing_ok=True)


def test_local_launcher_preserves_existing_credential_on_explicit_reuse(tmp_path,monkeypatch):
    import src.local_dashboard as launcher
    parent=tmp_path/'data/remediation';parent.mkdir(parents=True)
    (parent/'latest.json').write_text('{}');token='existing-owner-credential-over-32-characters'
    (parent/'owner_token.txt').write_text(token);called=[]
    monkeypatch.setattr(launcher,'ROOT',tmp_path);monkeypatch.setattr('sys.argv',['launcher','--port','8529','--reuse-credential'])
    monkeypatch.setattr(launcher.subprocess,'call',lambda args,**kw:called.append((args,kw)) or 0)
    with pytest.raises(SystemExit) as exc:launcher.main()
    assert exc.value.code==0 and (parent/'owner_token.txt').read_text()==token
    assert not (parent/'owner_token.pending').exists()
    args,kw=called[0];assert args[-3:-1]==['127.0.0.1','--server.port'] and kw['env']['PULSEIQ_LOCAL_OWNER']=='1'


def test_page_renders_four_cards_four_charts_and_three_findings(company,monkeypatch):
    from streamlit.testing.v1 import AppTest
    import src.workforce_runtime as runtime
    a,u,s,p=company
    monkeypatch.setattr(runtime,'company_resource',lambda:a);monkeypatch.setattr(runtime,'local_owner_session',lambda authority:u)
    at=AppTest.from_file(str(ROOT/'pages/6_Payroll.py')).run(timeout=180)
    assert not at.exception
    assert len(at.metric)==4 and len(at.get('plotly_chart'))==4
    assert len([r for r in at.markdown if r.value.startswith(('**1.**','**2.**','**3.**'))])==3
    at.multiselect[0].set_value([]).run(timeout=180)
    assert not at.exception and len(at.metric)==0


def test_charts_and_findings_contain_only_safe_aggregates(company):
    a,u,s,p=company
    figures=charts(p);assert len(figures)==4 and len(findings(p))==3
    text=json.dumps(p,default=str)+''.join(f.to_json() for _,f in figures)
    assert 'employee_id' not in text and 'payroll_item_id' not in text and 'EMP-' not in text and 'PI-X' not in text
    assert all(t.hovertemplate for _,f in figures for t in f.data)
    assert all(t.orientation=='h' for t in figures[1][1].data)
    assert all(t.text for _,f in figures for t in f.data)
    restricted=dict(p,comparison=[dict(r,cost_per_employee=None) for r in p['comparison']])
    figure=charts(restricted)[2][1]
    assert figure.layout.xaxis.visible is False and figure.layout.yaxis.visible is False
    assert 'restricted' in figure.layout.annotations[0].text


def role_record(i,role,month=date(2026,9,1)):
    return record(i,month)|dict(role_id=role,role_title=role)


def test_role_chart_wraps_long_titles_and_preserves_exact_hover_values():
    values=dict(gross=Decimal('500.55'),net=Decimal('400.45'),employer=Decimal('550.60'),cost_per_employee=Decimal('110.12'))
    group=dict(values,label='Engineering',rate_status='AVAILABLE',status='AVAILABLE')
    role=dict(values,role='Senior Platform Engineering Manager',department='Engineering',label='Senior Platform Engineering Manager · Engineering',status='AVAILABLE')
    product=dict(trend=[dict(values,month=date(2026,9,1))],comparison=[group],roles=[role])
    rendered=charts(product)
    assert len(rendered)==4 and rendered[3][0]=='Payroll Cost by Role'
    figure=rendered[3][1]
    assert '<br>' in figure.layout.yaxis.ticktext[0]
    assert figure.data[2].customdata[0]=='INR 550.60'


def test_historical_role_surrogate_join_and_effective_dates():
    with duckdb.connect() as c:
        c.execute('CREATE SCHEMA reporting')
        c.execute('CREATE TABLE reporting.fact_payroll(payroll_item_id VARCHAR,employee_id VARCHAR,employee_key INTEGER,department_id VARCHAR,role_id VARCHAR,period_end_date DATE)')
        c.execute('CREATE TABLE reporting.dim_employee(employee_key INTEGER,employee_id VARCHAR,department_id VARCHAR,role_id VARCHAR,valid_from DATE,valid_to DATE,exit_date DATE)')
        c.execute('CREATE TABLE reporting.dim_role(role_id VARCHAR,role_title VARCHAR,department_id VARCHAR)')
        c.execute("INSERT INTO reporting.dim_employee VALUES (1,'person','old-dept','old','2026-01-01','2026-06-30',NULL),(2,'person','new-dept','new','2026-07-01','9999-12-31',NULL)")
        c.execute("INSERT INTO reporting.dim_role VALUES ('old','Old role','old-dept'),('new','New role','new-dept')")
        c.execute("INSERT INTO reporting.fact_payroll VALUES ('jan','person',1,'old-dept','old','2026-01-31'),('sep','person',2,'new-dept','new','2026-09-30')")
        source=[dict(payroll_item_id='jan'),dict(payroll_item_id='sep')]
        result=load_roles(c,source)
        assert [r['role_title'] for r in result]==['Old role','New role'] and len(result)==2
        c.execute("UPDATE reporting.fact_payroll SET employee_key=2 WHERE payroll_item_id='jan'")
        with pytest.raises(Denied,match='INVALID_ROLE_HISTORY'):load_roles(c,source)


def test_role_join_rejects_fanout_missing_and_null_role():
    with duckdb.connect() as c:
        c.execute('CREATE SCHEMA reporting')
        c.execute("CREATE TABLE reporting.fact_payroll AS SELECT 'item' payroll_item_id,'p' employee_id,1 employee_key,'d' department_id,'r' role_id,DATE '2026-09-30' period_end_date")
        c.execute("CREATE TABLE reporting.dim_employee AS SELECT 1 employee_key,'p' employee_id,'d' department_id,'r' role_id,DATE '2026-01-01' valid_from,DATE '2026-12-31' valid_to,NULL::DATE exit_date")
        c.execute("CREATE TABLE reporting.dim_role AS SELECT 'r' role_id,'Role' role_title,'d' department_id")
        assert len(load_roles(c,[dict(payroll_item_id='item')]))==1
        c.execute('INSERT INTO reporting.dim_role SELECT * FROM reporting.dim_role')
        with pytest.raises(Denied,match='INVALID_ROLE_HISTORY'):load_roles(c,[dict(payroll_item_id='item')])
        c.execute('UPDATE reporting.dim_role SET role_title=NULL')
        with pytest.raises(Denied,match='INVALID_ROLE_HISTORY'):load_roles(c,[dict(payroll_item_id='item')])


def test_fixed_roles_pool_small_month_and_complement_across_filters():
    jan=date(2026,1,1);sep=date(2026,9,1)
    items=[role_record(i,'tiny',m) for m in (jan,sep) for i in range(2)]
    items += [role_record(i+10,'five',m) for m in (jan,sep) for i in range(5)]
    items += [role_record(i+30,'large',m) for m in (jan,sep) for i in range(8)]
    partition=role_partition(items)
    assert partition=={'tiny':ROLE_POOL,'five':ROLE_POOL,'large':'large'}
    cells=role_cells(items,partition)
    assert sum(map(len,cells.values()))==len(items)
    assert all(permissions(v) for v in cells.values())
    for periods in ([jan],[sep],[jan,sep]):
        selected=[r for r in items if r['month'] in periods]
        released=[aggregate([v],[permissions(v)]) for (b,m),v in cells.items() if m in periods]
        for field in ('gross','net','employer'):
            assert sum(r[field] for r in released)==components(selected)[field]
        assert all(len(r['people'])>=5 for r in released)


def test_role_pool_does_not_replan_when_month_count_crosses_five():
    jan=date(2026,1,1);sep=date(2026,9,1)
    items=[role_record(i,'changing',jan) for i in range(4)]+[role_record(i,'changing',sep) for i in range(7)]
    items += [role_record(i+20,'other',m) for m in (jan,sep) for i in range(10)]
    assert set(role_partition(items).values())=={ROLE_POOL}


def test_role_refinement_signed_replay_rejects_repartition_and_preserves_old_atom():
    items=[role_record(i,'a') for i in range(5)]+[role_record(i+5,'b') for i in range(6)]
    native=[{k:v for k,v in r.items() if k not in ('role_id','role_title')} for r in items]
    with duckdb.connect() as c:
        ensure_tables(c);assert reserve_cell(c,'parent',native,'history')
        original=c.execute('SELECT * FROM pq06_quantitative_atoms').fetchall()
        partition=role_partition(items)
        assert reserve_roles(c,'parent',items,partition,'history')
        assert reserve_roles(c,'parent',items,partition,'later-history')
        assert c.execute('SELECT * FROM pq06_quantitative_atoms').fetchall()==original
        assert c.execute('SELECT count(*) FROM pq06_quantitative_reproofs').fetchone()[0]==1
        with pytest.raises(Denied,match='PARTITION_CHANGED'):
            reserve_roles(c,'parent',items,{k:ROLE_POOL for k in partition},'history')


def test_role_refinement_rejects_unsafe_complement_and_parent():
    items=[role_record(i,'a') for i in range(4)]+[role_record(i+5,'b') for i in range(6)]
    native=[{k:v for k,v in r.items() if k not in ('role_id','role_title')} for r in items]
    with duckdb.connect() as c:
        ensure_tables(c);reserve_cell(c,'parent',native,'history')
        assert not reserve_roles(c,'parent',items,{'a':'a','b':'b'},'history')
        assert c.execute('SELECT count(*) FROM pq06_quantitative_reproofs').fetchone()[0]==0
        with pytest.raises(Denied,match='ROLE_PARENT_CHANGED'):reserve_roles(c,'parent',items[:-1],role_partition(items),'history')


def test_role_money_witnesses_preserve_all_old_and_new_totals():
    items=[role_record(i,'a') for i in range(5)]+[role_record(i+5,'b') for i in range(6)]
    partition=role_partition(items);original=role_cells(items,partition)
    for target in range(len(items)):
        block=partition[items[target]['role_id']]
        partner=next(i for i,r in enumerate(items) if i!=target and partition[r['role_id']]==block)
        changed=[r.copy() for r in items]
        for field in ('gross','net','employer'):
            changed[target][field]+=Decimal('.01');changed[partner][field]-=Decimal('.01')
        revised=role_cells(changed,partition)
        for field in ('gross','net','employer'):
            assert components(changed)[field]==components(items)[field]
            assert all(components(revised[k])[field]==components(v)[field] for k,v in original.items())


def test_sales_style_multi_equation_count_reconstruction_stays_restricted():
    # Neither closing nor exits alone leaves a small remainder. Together they
    # reconstruct four contributors; this differs from a two-set subtraction.
    with duckdb.connect() as c:
        guard=DisclosureLedger(c,{str(i) for i in range(30)})
        closing={str(i):1 for i in range(10)};exits={str(i):1 for i in range(10,20)}
        assert guard.release('closing',closing,'artifact')==10
        assert guard.release('exits',exits,'artifact')==10
        payroll={str(i):1 for i in range(24)}
        assert guard.release('payroll',payroll,'artifact') is None


def test_m10_large_group_is_available_despite_small_employment_count_difference():
    # Old rule refuses 9-5=4 employees; this does not supply those four's pay.
    items=[record(i) for i in range(9)]
    with duckdb.connect() as c:
        ensure_tables(c);guard=DisclosureLedger(c,{record(i)['employee_id'] for i in range(14)})
        key=json.dumps([POLICY,'artifact',['PQ09_PAYROLL_DISTINCT',['group'],'2026-09-01','2026-09-01']])
        closing=json.dumps([POLICY,'artifact',['M01','closing']])
        assert guard.release(closing,{r['employee_id']:1 for r in items[:5]},'artifact')==5
        assert guard.release('old-payroll-rule',{r['employee_id']:1 for r in items},'artifact') is None
        assert release_m10_denominator(c,key,items,[items],'artifact')==9
        assert validate_count_history(c)
        before=c.execute('SELECT * FROM disclosures ORDER BY query_key').fetchall()
        assert release_m10_denominator(c,key,items,[items],'artifact')==9
        assert c.execute('SELECT * FROM disclosures ORDER BY query_key').fetchall()==before
        # The inferred four-person cohort's payroll is not fixed by any release.
        changed=[r.copy() for r in items]
        for field in ('gross','net','employer'):
            changed[5][field]+=Decimal('.01');changed[0][field]-=Decimal('.01')
            assert components(changed)[field]==components(items)[field]
            assert components(changed[5:])[field]!=components(items[5:])[field]
        assert components(changed)['cost_per_employee']==components(items)['cost_per_employee']


@pytest.mark.parametrize('size',[0,1,4])
def test_m10_official_threshold_is_not_lowered(size):
    items=[record(i) for i in range(size)]
    with duckdb.connect() as c:
        ensure_tables(c);DisclosureLedger(c,{r['employee_id'] for r in items})
        assert release_m10_denominator(c,'denominator',items,[items] if items else [],'artifact') is None
        assert c.execute('SELECT count(*) FROM disclosures').fetchone()[0]==0


def test_m10_money_blocks_and_small_complement_still_fail_closed():
    items=[record(i) for i in range(10)]
    with duckdb.connect() as c:
        ensure_tables(c);DisclosureLedger(c,{r['employee_id'] for r in items})
        assert release_m10_denominator(c,'one',items,[items[:4],items[4:]],'artifact') is None
        assert release_m10_denominator(c,'missing',items,[items[:5]],'artifact') is None
        assert release_m10_denominator(c,'duplicate',items,[items,items[:1]],'artifact') is None
        altered=[r.copy() for r in items];altered[0]['employer']+=1
        assert release_m10_denominator(c,'substituted',items,[altered],'artifact') is None
        assert c.execute('SELECT count(*) FROM disclosures').fetchone()[0]==0


def test_m10_ratios_with_all_counts_known_preserve_salary_witnesses_across_month_filters():
    periods=[date(2026,1,1),date(2026,2,1)]
    groups=[[record(i,m) for i in range(5)] for m in periods]
    for target_month in range(2):
        changed=[[r.copy() for r in block] for block in groups]
        for field in ('gross','net','employer'):
            changed[target_month][0][field]+=Decimal('.01')
            changed[target_month][1][field]-=Decimal('.01')
        for selected in ([0],[1],[0,1]):
            original=components([r for i in selected for r in groups[i]])
            revised=components([r for i in selected for r in changed[i]])
            for field in ('gross','net','employer','cost_per_employee'):
                assert original[field]==revised[field]
            assert len(original['people'])==len(revised['people'])==5


def test_default_ten_m10_groups_and_monthly_native_components(company):
    a,u,s,p=company
    assert len(p['comparison'])==10
    assert all(r['rate_status']=='AVAILABLE' and r['cost_per_employee'] is not None for r in p['comparison'])
    assert len(p['monthly_comparison'])==90
    with duckdb.connect(str(a.database),read_only=True) as c:
        for row in p['comparison']:
            names=a._catalog[row['key']]['keys']
            native=c.execute('''SELECT sum(employer_cost),count(DISTINCT p.employee_id)
                FROM reporting.fact_payroll p JOIN reporting.dim_department d USING(department_id)
                WHERE d.department_name IN (SELECT unnest(?)) AND p.period_end_date BETWEEN ? AND last_day(?)''',
                [names,p['start'],p['end']]).fetchone()
            assert row['employer']==native[0] and row['payroll_employees']==native[1]
            assert row['cost_per_employee']==native[0]/native[1]
        for row in p['monthly_comparison']:
            names=a._catalog[row['key']]['keys']
            native=c.execute('''SELECT sum(numerator),sum(denominator) FROM reporting_metrics.M10 m
                JOIN reporting.dim_department d USING(department_id)
                WHERE d.department_name IN (SELECT unnest(?)) AND m.month_start_date=?''',[names,row['month']]).fetchone()
            assert row['employer']==native[0] and row['payroll_employees']==native[1]
            assert row['cost_per_employee']==native[0]/native[1]


def test_role_company_population_totals_and_filters(company):
    a,u,s,p=company
    assert all(r['status']=='AVAILABLE' for r in p['roles'])
    for field in ('gross','net','employer'):
        assert sum(r[field] for r in p['roles'])==p['totals'][field]
    with duckdb.connect(str(a.database),read_only=True) as c:
        original=load(c);historical=load_roles(c,original)
        assert len(historical)==len(original)==7340
        assert len({r['payroll_item_id'] for r in historical})==7340
    key=next(k for k,label in p['departments'] if label=='Engineering')
    filtered=s.query(u,departments=[key],start=date(2026,9,1),end=date(2026,9,1))
    assert all(r['department']=='Engineering' for r in filtered['roles'])
    for field in ('gross','net','employer'):
        assert sum(r[field] for r in filtered['roles'])==filtered['totals'][field]
