"""PQ-07 independent SQL, historical attribution, disclosure and actual page checks."""
from datetime import date
import json
from pathlib import Path
from shutil import copyfile

import duckdb
import pytest

from src.attrition_metrics import inputs,tenure_band,TENURE,category_blocks,year_block
from src.attrition_reporting import CompanyAttritionService,risk_groups
from src.attrition_charts import charts,findings
from src.company_reporting import CompanyService
from src.metric_governance import Denied
from src.reporting_integrity import check_ledger,ledger_state

ROOT=Path(__file__).resolve().parents[1]


def clone_company(target):
    """Copy immutable artifacts and a transactional signed-history snapshot."""
    source=ROOT/'data/remediation'
    generation=json.loads((source/'latest.json').read_text())['generation']
    target.mkdir(parents=True,exist_ok=True);(target/generation).mkdir()
    for name in ('company.duckdb','report.json','manifest.json'):
        copyfile(source/generation/name,target/generation/name)
    for name in ('owner_token.txt','host_key.bin','privacy_receipt.json'):
        copyfile(source/name,target/name)
    with duckdb.connect(str(source/'privacy_ledger.duckdb'),read_only=True) as original,duckdb.connect(str(target/'privacy_ledger.duckdb')) as copy:
        original.execute("SET TimeZone='UTC'");copy.execute("SET TimeZone='UTC'");original.execute('BEGIN')
        check_ledger(source,original)
        for name,sql in original.execute("SELECT table_name,sql FROM duckdb_tables() WHERE schema_name='main' ORDER BY table_name").fetchall():
            copy.execute(sql)
            values=original.execute(f'SELECT * FROM "{name}"').fetchall()
            if values:copy.executemany(f'INSERT INTO "{name}" VALUES ({",".join("?" for _ in values[0])})',values)
        check_ledger(target,copy)
    token=(target/'owner_token.txt').read_text().strip()
    authority=CompanyService(target,generation,owner_token=token)
    return authority,authority.authenticate(token)


@pytest.fixture(scope='module')
def company(tmp_path_factory):
    authority,caller=clone_company(tmp_path_factory.mktemp('pq07-company'))
    service=CompanyAttritionService(authority)
    product=service.query(caller)
    return authority,caller,service,product


@pytest.mark.parametrize('hire,exit_date,band',[
    (date(2025,1,15),date(2026,1,14),TENURE[0]),
    (date(2025,1,15),date(2026,1,15),TENURE[1]),
    (date(2023,1,15),date(2026,1,15),TENURE[2]),
    (date(2021,1,15),date(2026,1,15),TENURE[3]),
    (date(2024,2,29),date(2025,2,28),TENURE[1]),
])
def test_calendar_tenure_boundaries(hire,exit_date,band):
    assert tenure_band(hire,exit_date)==band


def test_invalid_tenure_is_not_repaired():
    with pytest.raises(Denied,match='INVALID_TENURE'):tenure_band(date(2026,2,1),date(2026,1,1))


@pytest.mark.parametrize('size,high,allowed',[(4,2,False),(9,4,False),(10,5,True),(10,10,False),(10,1,False),(20,10,True)])
def test_four_employee_risk_and_dictionary_minimum(size,high,allowed):
    records=[dict(employee_id=f'private-{i}',department_id='A',as_of_date=date(2026,10,27),
        model_version='fixture',risk_band='High' if i<high else 'Low',risk_score_12m='.9',full_name='PRIVATE NAME') for i in range(size)]
    output=risk_groups(records,[('a','Department A',{'A'})],['a'],minimum=10)
    assert (output[0]['value'] is not None)==allowed
    text=json.dumps(output,default=str)
    assert 'PRIVATE NAME' not in text and 'private-' not in text and 'risk_score' not in text
    if allowed:assert output[0]['value']==100*high/size


def test_risk_duplicate_employee_is_not_a_larger_group():
    row=dict(employee_id='one',department_id='A',as_of_date=date(2026,10,27),model_version='fixture',risk_band='High')
    with pytest.raises(Denied,match='INVALID_RISK_COHORT'):risk_groups([row]*10,[('a','A',{'A'})],['a'])


def test_category_partition_preserves_small_complements():
    native=[dict(department_id='A',exits=20,voluntary=10),dict(department_id='B',exits=10,voluntary=8),dict(department_id='C',exits=8,voluntary=5)]
    blocks,safe=category_blocks(native,{'A','B','C'})
    assert safe and {frozenset(b) for b in blocks}=={frozenset({'A'}),frozenset({'B','C'})}
    for bits in range(8):
        chosen={d for i,d in enumerate('ABC') if bits&(1<<i)}
        allowed=all(not (b&chosen) or b<=chosen for b in blocks)
        assert allowed==(chosen in [set(),{'A'},{'B','C'},{'A','B','C'}])
    assert year_block(date(2026,1,1))==(date(2025,10,1),date(2026,9,1))


def test_prediction_totals_and_filters_cannot_expose_a_four_person_remainder():
    from src.attendance_privacy import ensure_tables,validate_count_history
    from src.company_reporting import DisclosureLedger
    groups=[('a','Department A',{'A'}),('b','Department B',{'B'})]
    service=CompanyAttritionService.__new__(CompanyAttritionService)
    quality=dict(gate='ALLOW',checks=[dict(check_id=f'DQ-C{i:02}',status='PASS') for i in range(1,15)])
    with duckdb.connect() as con,duckdb.connect() as ledger:
        con.execute('CREATE SCHEMA reporting');con.execute('CREATE SCHEMA reporting_metrics');con.execute('CREATE SCHEMA reporting_history')
        con.execute('CREATE TABLE reporting.fact_attrition_risk(employee_id VARCHAR,department_id VARCHAR,as_of_date DATE,risk_band VARCHAR,model_version VARCHAR)')
        for d,n in [('A',20),('B',4)]:
            con.executemany('INSERT INTO reporting.fact_attrition_risk VALUES (?,?,?,?,?)',
                [(f'{d}{i}',d,date.today(),'High' if i<n//2 else 'Low','fixture') for i in range(n)])
        con.execute('CREATE TABLE reporting_history.fact_attrition_risk(as_of_date DATE)')
        con.execute("CREATE VIEW reporting_metrics.m27 AS SELECT department_id,count(*) FILTER(WHERE risk_band='High') numerator,count(*) denominator,'AVAILABLE' calculation_status FROM reporting.fact_attrition_risk GROUP BY 1")
        DisclosureLedger(ledger,{r[0] for r in con.execute('SELECT employee_id FROM reporting.fact_attrition_risk').fetchall()})
        ensure_tables(ledger);history=validate_count_history(ledger)
        full=service._risk(con,{},groups,['a','b'],quality,10,ledger,history)
        assert full['status']=='AVAILABLE' and full['observations'][0]['value']==50
        assert service._risk(con,{},groups,['a'],quality,10,ledger,history)['status']=='BLOCKED'
        assert service._risk(con,{},groups,['b'],quality,10,ledger,history)['status']=='BLOCKED'
        assert 'A0' not in str(full) and 'B0' not in str(full)


def test_actual_governed_components_and_historical_tenure(company):
    authority,_,_,product=company
    with duckdb.connect(str(authority.database),read_only=True) as c:
        data=inputs(c)
        assert len(data['native'])==891
        assert len(data['events'])==len({r['employee_id'] for r in data['events']})
        expected=c.execute('''SELECT sum(value),sum(numerator),sum(denominator) FROM reporting_metrics.m04
            WHERE month_start_date BETWEEN ? AND ?''',[product['start'],product['end']]).fetchone()
        assert product['totals']['exits']==expected[1]
        assert float(product['totals']['rate'])==pytest.approx(100*expected[1]/expected[2])
        for r in product['monthly']:
            n,d=c.execute('SELECT sum(numerator),sum(denominator) FROM reporting_metrics.m04 WHERE month_start_date=?',[r['month']]).fetchone()
            if r['exits'] is not None:assert r['exits']==n
            if r['rate'] is not None:assert float(r['rate'])==pytest.approx(100*n/d)
        expected_tenure=dict(c.execute('''SELECT CASE WHEN exit_date<hire_date+INTERVAL '1 year' THEN 'Under 1 year'
            WHEN exit_date<hire_date+INTERVAL '3 years' THEN '1–under 3 years'
            WHEN exit_date<hire_date+INTERVAL '5 years' THEN '3–under 5 years' ELSE '5 years or more' END,
            count(DISTINCT employee_id) FROM reporting.dim_employee
            WHERE exit_date BETWEEN ? AND last_day(?) AND exit_date BETWEEN valid_from AND valid_to GROUP BY 1''',
            [product['start'],product['end']]).fetchall())
        for r in product['tenure']:
            if r['value'] is not None:assert r['value']==sum(expected_tenure.get(b,0) for b in r['bands'])
        marketing=next(r for r in product['departmental'] if r['label']=='Marketing')
        assert marketing['exits']==0 and marketing['rate']==0
        v,o=c.execute('SELECT sum(voluntary_exits),sum(exits-voluntary_exits) FROM reporting.fact_headcount_monthly WHERE month_start_date BETWEEN ? AND ?',
            [product['start'],product['end']]).fetchone()
        assert product['categories']['voluntary']==v and product['categories']['other']==o
    assert len(findings(product))==3
    assert len(charts(product))==6 and all(fig is not None for _,_,fig in charts(product))
    assert product['risk']['status']=='AVAILABLE' and product['risk']['snapshot_kind']=='HISTORICAL'
    assert product['risk']['validation']['source_rows']==425 and product['risk']['as_of']==date(2026,9,30)


def test_filters_authentication_and_partial_category_blocks(company):
    authority,caller,service,product=company
    with pytest.raises(Denied,match='UNAUTHENTICATED'):service.query(object())
    with pytest.raises(Denied,match='UNAUTHORIZED_SCOPE'):service.query(caller,departments=['D00'])
    with pytest.raises(Denied,match='INVALID_PERIOD'):service.query(caller,start=date(2030,1,1))
    with pytest.raises(Denied,match='INVALID_PERIOD'):service.query(caller,start=date(2026,9,1),end=date(2026,1,1))
    key=next(k for k,label in product['departments'] if label=='Engineering')
    selected=service.query(caller,departments=[key],start=date(2026,1,1),end=date(2026,9,1))
    assert selected['totals']['exits']==16
    assert float(selected['totals']['rate'])==pytest.approx(100*16/1402)
    assert selected['totals']['voluntary'] is None
    assert all(r['exits'] is None or r['exits']==0 or r['exits']>=5 for r in selected['monthly'])
    partial=service.query(caller,start=date(2026,1,1),end=date(2026,9,1))
    assert partial['totals']['exits']==37 and partial['categories']['voluntary'] is None and partial['categories']['other'] is None
    marketing=next(k for k,label in product['departments'] if label=='Marketing')
    zero=service.query(caller,start=date(2026,1,1),end=date(2026,9,1),departments=[marketing])
    assert zero['totals']['exits']==zero['totals']['voluntary']==zero['categories']['other']==0
    assert zero['categories']['status']=='AVAILABLE' and zero['categories']['windows']==[
        dict(start=date(2026,1,1),end=date(2026,9,1),voluntary=0,other=0)]
    assert charts(zero)[5][2] is not None
    assert service.query(caller,departments=[])['totals']['exits']==0


def test_new_history_remains_signed_and_compatible_with_pq06(company):
    from src.attendance_privacy import validate_count_history
    authority,caller,service,product=company
    parent=authority.parent
    with duckdb.connect(str(parent/'privacy_ledger.duckdb'),read_only=True) as c:
        c.execute("SET TimeZone='UTC'");check_ledger(parent,c);validate_count_history(c)
        tables=['disclosures','pq06_quantitative_atoms','pq06_quantitative_reproofs','pq06_leave_partitions']
        before={t:c.execute(f'SELECT * FROM {t} ORDER BY ALL').fetchall() for t in tables}
    again=service.query(caller)
    assert again['totals']==product['totals']
    with duckdb.connect(str(parent/'privacy_ledger.duckdb'),read_only=True) as c:
        c.execute("SET TimeZone='UTC'");check_ledger(parent,c);validate_count_history(c)
        after={t:c.execute(f'SELECT * FROM {t} ORDER BY ALL').fetchall() for t in tables}
    for table in tables:assert set(before[table])<=set(after[table])
    assert all(before[t]==after[t] for t in tables if t!='disclosures')
    # A formerly uncertain count may become provable after other authorized
    # constraints are added. Replay every addition through the ORIGINAL guard;
    # never require discarding a valid append or modifying signed history.
    from src.company_reporting import DisclosureLedger
    new=sorted(set(after['disclosures'])-set(before['disclosures']),key=lambda r:r[4])
    with duckdb.connect(str(authority.database),read_only=True) as c:
        identities={r[0] for r in c.execute('SELECT DISTINCT employee_id FROM reporting.dim_employee').fetchall()}
    with duckdb.connect() as proof:
        proof.execute('CREATE TABLE disclosures(query_key VARCHAR PRIMARY KEY,weights_json VARCHAR,released_value BIGINT,artifact VARCHAR,released_at TIMESTAMPTZ)')
        proof.executemany('INSERT INTO disclosures VALUES (?,?,?,?,?)',before['disclosures'])
        guard=DisclosureLedger(proof,identities)
        for key,weights,value,artifact,_ in new:assert guard.release(key,json.loads(weights),artifact)==value
    print(f'Historical rows unchanged; {len(new)} appended count approvals replayed through the original guard.')


def test_three_findings_use_volume_exposure_and_tenure_without_causal_claims():
    from decimal import Decimal
    product=dict(start=date(2025,10,1),end=date(2026,9,1),
        totals=dict(exits=57,rate=Decimal('1.167554281')),
        departmental=[dict(label='Engineering',exits=21,rate=Decimal('1.138211382')),
            dict(label='Data & AI',exits=7,rate=Decimal('1.182432432'))],
        monthly=[dict(month=date(2025,10,1),exits=10,rate=Decimal('2.538071066'))],
        tenure=[dict(label='Under 1 year',value=11),dict(label='5 years or more',value=7)])
    result=findings(product)
    assert len(result)==3
    assert '21 exits' in result[0] and '36.8%' in result[0] and '1.1382%' in result[0]
    assert '10 exits' in result[1] and '2.5381%' in result[1]
    assert '11 of 57' in result[2] and '19.3%' in result[2] and 'not a tenure-specific attrition rate' in result[2]


def test_complement_requires_authorized_per_employee_equations_and_keeps_minimum():
    from src.attrition_reporting import complement
    parent={str(i):1 for i in range(20)};part={str(i):1 for i in range(10)}
    target={str(i):1 for i in range(10,20)}
    known={tuple(sorted(parent.items())):20,tuple(sorted(part.items())):10}
    assert complement(known,parent,[part],target)==10
    assert complement({},parent,[part],target) is None
    assert complement(known,parent,[part],{str(i):1 for i in range(9,19)}) is None
    part={str(i):1 for i in range(16)};target={str(i):1 for i in range(16,20)}
    known[tuple(sorted(part.items()))]=16
    assert complement(known,parent,[part],target) is None


def test_real_streamlit_page_filters_and_exact_prediction_label(company,monkeypatch):
    from streamlit.testing.v1 import AppTest
    authority,_,_,product=company
    monkeypatch.setattr('src.workforce_runtime.company_resource',lambda:authority)
    monkeypatch.delenv('PULSEIQ_LOCAL_OWNER',raising=False)
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=300).run()
    app.switch_page('pages/4_Attrition.py').run()
    assert not app.exception and not app.metric
    app.text_input(key='pq07_owner_token').set_value('not-authorized').run()
    assert not app.exception and not app.metric and any('unavailable for this request' in w.value for w in app.warning)
    app.text_input(key='pq07_owner_token').set_value((authority.parent/'owner_token.txt').read_text().strip()).run()
    assert not app.exception and len(app.metric)==3 and len(app.get('plotly_chart'))==7
    assert any(s.value=='Predicted, not certain' for s in app.subheader)
    assert sum(m.value.startswith(('**1.**','**2.**','**3.**')) for m in app.markdown)==3
    app.multiselect(key='pq07_departments').set_value([]).run()
    assert not app.exception and not app.metric and not app.get('plotly_chart')


def test_historical_m27_and_fixed_remainder_filters(company):
    authority,caller,service,product=company
    risk=product['risk']
    expected={'Engineering':100*12/163,'Customer Support':100*20/58,
        'Other authorized departments (combined)':100*11/204}
    assert {r['label']:float(r['value']) for r in risk['observations']}==pytest.approx(expected)
    assert risk['validation']['contract_rejections']==risk['validation']['historical_reference_violations']==0
    assert risk['validation']['governed_m27_cells']==10
    keys=dict((label,key) for key,label in product['departments'])
    partial=service.query(caller,departments=[keys['Engineering'],keys['Sales']])['risk']
    assert partial['status']=='AVAILABLE' and partial['partial_groups_restricted']
    assert [r['label'] for r in partial['observations']]==['Engineering']
    withheld=service.query(caller,departments=[keys['Sales']])['risk']
    assert withheld['status']=='PRIVACY_RESTRICTED' and not withheld['observations']
    with duckdb.connect(str(authority.database),read_only=True) as c:
        assert c.execute('SELECT count(*) FROM reporting.fact_attrition_risk').fetchone()[0]==0
        assert c.execute("SELECT status FROM remediation.quality_results WHERE check_id='DQ-C11'").fetchone()[0]=='NOT_EVALUATED'
    text=json.dumps(risk,default=str)
    assert 'employee_id' not in text and 'risk_score' not in text and 'top_reason' not in text


@pytest.mark.parametrize('sql,reason',[
    ("UPDATE raw.fact_attrition_risk SET risk_score_12m='2' WHERE prediction_id=(SELECT min(prediction_id) FROM reporting_history.fact_attrition_risk)",'CONTRACT_INVALID'),
    ("UPDATE reporting_history.fact_attrition_risk SET risk_band='High' WHERE prediction_id=(SELECT min(prediction_id) FROM reporting_history.fact_attrition_risk WHERE risk_band='Low')",'SOURCE_CHANGED'),
    ("UPDATE reporting.dim_employee SET department_id='INVALID' WHERE employee_id=(SELECT min(employee_id) FROM reporting_history.fact_attrition_risk)",'REFERENCE_INVALID'),
    ("UPDATE remediation.risk_cohort_review SET decision='REJECTED' WHERE prediction_id=(SELECT min(prediction_id) FROM reporting_history.fact_attrition_risk)",'LINEAGE_INVALID'),
])
def test_historical_snapshot_rejects_invalid_contract_source_history_and_lineage(company,tmp_path,sql,reason):
    from src.attrition_snapshot import historical_snapshot
    authority,_,_,_=company
    target=tmp_path/'private-validation-copy.duckdb';copyfile(authority.database,target)
    with duckdb.connect(str(target)) as c:
        c.execute(sql)
        with pytest.raises(Denied,match=reason):historical_snapshot(c)


def test_historical_partition_keeps_four_person_complements_and_small_high_categories():
    from src.attrition_snapshot import risk_partition
    def records(department,n,high):
        return [dict(department_id=department,risk_band='High' if i<high else 'Low') for i in range(n)]
    groups=[('a','A',{'A'}),('b','B',{'B'})]
    assert risk_partition(records('A',20,10)+records('B',4,2),groups,10)==[{'a','b'}]
    assert risk_partition(records('A',4,2),groups,10)==[]
    assert risk_partition(records('A',20,10)+records('B',10,0),groups,10)==[{'a','b'}]


def test_pooled_rate_stays_restricted_and_zero_is_distinct(company):
    _,_,_,product=company
    pooled=next(r for r in product['departmental'] if r['label']=='Other selected departments')
    assert pooled['exits']==17 and pooled['rate'] is None and pooled['rate_status']=='PRIVACY_RESTRICTED'
    percentage=charts(product)[3][2]
    annotations={(a.y,a.text) for a in percentage.layout.annotations}
    assert ('Marketing','0.00%') in annotations
    assert ('Other selected departments','Restricted') in annotations
