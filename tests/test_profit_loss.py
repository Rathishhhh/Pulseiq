"""PQ-11 financial edge cases, source controls and actual authenticated integration."""
from datetime import date
from decimal import Decimal as D
import json
from pathlib import Path

import duckdb
import pytest

from src.profit_loss_metrics import validate,deploy,ranked,ratio,financial_total,pnl_lines,findings,category_changes,HYPOTHESES
from src.profit_loss_reporting import CompanyProfitLossService,read_reference,tie_out
from src.profit_loss_charts import charts
from src.metric_governance import Denied

ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture
def financial():
    c=duckdb.connect();c.execute('CREATE SCHEMA reporting');c.execute('CREATE SCHEMA reporting_metrics')
    c.execute('''CREATE TABLE reporting.dim_account(account_code VARCHAR,account_name VARCHAR,account_type VARCHAR,
                 normal_balance VARCHAR,is_group VARCHAR,parent_account_code VARCHAR)''')
    c.executemany('INSERT INTO reporting.dim_account VALUES (?,?,?,?,?,?)',[
        ('4000','Income','INCOME','CREDIT','Y',None),('4001','Services','INCOME','CREDIT','N','4000'),
        ('4900','Interest','INCOME','CREDIT','N','4000'),('5000','Expenses','EXPENSE','DEBIT','Y',None),
        ('5001','Salaries','EXPENSE','DEBIT','N','5000'),('5108','Fees','EXPENSE','DEBIT','N','5000')])
    c.execute('CREATE TABLE reporting.dim_vendor(vendor_id VARCHAR,vendor_name VARCHAR)')
    c.execute("INSERT INTO reporting.dim_vendor VALUES ('V1','Vendor One')")
    c.execute('''CREATE TABLE reporting.fact_ledger(line_id VARCHAR,entry_id VARCHAR,entry_date DATE,date_key BIGINT,
        posting_period VARCHAR,account_code VARCHAR,debit DECIMAL(18,2),credit DECIMAL(18,2),
        signed_amount_debit_positive DECIMAL(18,2),source_type VARCHAR,source_id VARCHAR)''')
    data=[('4001',0,100),('4900',0,10),('5001',50,0),('5108',20,0),('5108',0,5),('4000',0,9999),('5000',9999,0)]
    for i,(ac,debit,credit) in enumerate(data):
        c.execute("INSERT INTO reporting.fact_ledger VALUES (?,?,'2026-01-01',20260101,'2026-01',?,?,?,?,?,?)",
                  [str(i),str(i),ac,debit,credit,debit-credit,'EXPENSE' if i==3 else 'MANUAL','E1' if i==3 else str(i)])
    c.execute("INSERT INTO reporting.fact_ledger VALUES ('z','z','2026-02-01',20260201,'2026-02','4001',0,0,0,'MANUAL','z')")
    c.execute('''CREATE TABLE reporting.fact_expense(expense_id VARCHAR,expense_date DATE,expense_date_key BIGINT,
        category_account VARCHAR,vendor_id VARCHAR,amount_excl_gst DECIMAL(18,2),ledger_entry_id VARCHAR)''')
    c.execute("INSERT INTO reporting.fact_expense VALUES ('E1','2026-01-01',20260101,'5108','V1',20,'3')")
    for mid in ('M16','M17','M18'):
        sql=(ROOT/'sql/metrics'/f'{mid}.sql').read_text().replace('dw.','reporting.').replace('metrics.','reporting_metrics.')
        c.execute('CREATE VIEW reporting_metrics.'+mid+' AS '+sql)
    yield c;c.close()


def test_official_revenue_profit_margin_and_group_headings(financial):
    audit=validate(financial);deploy(financial)
    a,b=financial.execute('SELECT revenue,other_income,expenses,profit,margin_pct FROM pq11_financial_month ORDER BY month').fetchall()
    assert a==(D(100),D(10),D(65),D(45),45.0)
    assert b==(D(0),D(0),D(0),D(0),None)
    assert audit['heading_ledger_rows_excluded']==2
    assert financial.execute('SELECT sum(amount) FROM pq11_expense_category_month').fetchone()[0]==65


def test_expense_credit_reversal_and_bill_overlap(financial):
    validate(financial);deploy(financial)
    assert financial.execute("SELECT amount FROM pq11_expense_category_month WHERE account_code='5108'").fetchone()[0]==15
    assert financial.execute('SELECT sum(amount) FROM pq11_vendor_month').fetchone()[0]==20
    assert financial.execute('SELECT sum(expenses) FROM pq11_financial_month').fetchone()[0]==65  # never 85


@pytest.mark.parametrize('table,key',[('dim_account','4001'),('dim_vendor','V1'),('fact_expense','E1'),('fact_ledger','0')])
def test_duplicate_identities_cannot_inflate_joins(financial,table,key):
    idfield={'dim_account':'account_code','dim_vendor':'vendor_id','fact_expense':'expense_id','fact_ledger':'line_id'}[table]
    financial.execute(f'INSERT INTO reporting.{table} SELECT * FROM reporting.{table} WHERE {idfield}=?',[key])
    with pytest.raises(Denied,match='DUPLICATE'):validate(financial)


@pytest.mark.parametrize('mutation,match',[
    ("UPDATE reporting.dim_account SET parent_account_code='5001' WHERE account_code='5000'",'HIERARCHY'),
    ("UPDATE reporting.dim_account SET parent_account_code='9999' WHERE account_code='5001'",'HIERARCHY'),
    ("UPDATE reporting.dim_account SET parent_account_code='4000' WHERE account_code='5001'",'HIERARCHY'),
    ("UPDATE reporting.dim_account SET account_type='ASSET' WHERE account_code='5001'",'CLASSIFICATION'),
    ("UPDATE reporting.dim_account SET is_group='?' WHERE account_code='5001'",'CLASSIFICATION'),
    ("UPDATE reporting.fact_ledger SET signed_amount_debit_positive=999 WHERE line_id='0'",'LEDGER'),
    ("UPDATE reporting.fact_ledger SET posting_period='2026-02' WHERE line_id='0'",'PERIOD'),
    ("UPDATE reporting.fact_ledger SET date_key=20260201 WHERE line_id='0'",'LEDGER'),
    ("UPDATE reporting.fact_ledger SET account_code='9999' WHERE line_id='0'",'MAPPING'),
    ("UPDATE reporting.fact_ledger SET debit=NULL WHERE line_id='0'",'AMOUNT'),
    ("UPDATE reporting.fact_expense SET amount_excl_gst=NULL",'AMOUNT'),
    ("UPDATE reporting.fact_expense SET expense_date_key=20260201",'DATE'),
    ('DROP TABLE reporting.fact_expense','MISSING_SOURCE'),
])
def test_invalid_source_is_explicit(financial,mutation,match):
    financial.execute(mutation)
    with pytest.raises(Denied,match=match):validate(financial)


def test_unknown_vendor_and_category_keep_legitimate_bills(financial):
    financial.execute("UPDATE reporting.fact_expense SET vendor_id='UNKNOWN',category_account='UNKNOWN'")
    a=validate(financial);deploy(financial)
    assert a['unmapped_vendor_bills']==a['unmapped_category_bills']==1
    assert financial.execute('SELECT vendor_name,amount FROM pq11_vendor_month').fetchone()==('Unmapped vendor [UNKNOWN]',D(20))
    assert financial.execute('SELECT account_name,amount FROM pq11_bill_category_month').fetchone()==('Unmapped category [UNKNOWN]',D(20))


def test_missing_amount_stays_missing_in_governed_sql(financial):
    financial.execute("UPDATE reporting.fact_ledger SET signed_amount_debit_positive=NULL WHERE line_id='2'")
    deploy(financial)
    assert financial.execute('SELECT expenses,profit FROM pq11_financial_month ORDER BY month LIMIT 1').fetchone()==(None,None)


def test_parent_totals_derive_only_from_detail(financial):
    validate(financial);deploy(financial)
    assert financial.execute("SELECT parent_account_code,sum(debit_positive) FROM pq11_account_month WHERE account_type='EXPENSE' GROUP BY 1").fetchone()==('5000',D(65))
    assert financial.execute("SELECT count(*) FROM pq11_account_month WHERE account_code IN ('5000','4000')").fetchone()[0]==0


def test_ranking_reaggregates_months_stable_ties_and_all_vendor_denominator():
    data=[dict(vendor_id=f'V{i:02}',vendor_name=f'Name {i}',amount=D(100-i),source_rows=1) for i in range(12)]
    data.append(dict(vendor_id='V11',vendor_name='Name 11',amount=D(100),source_rows=1))
    r=ranked(data,'vendor_id','vendor_name')
    assert r[0]['vendor_id']=='V11' and r[0]['amount']==189
    assert len(r)==12 and sum(x['share_pct'] for x in r[:10])<100
    ties=ranked([dict(vendor_id=k,vendor_name=k,amount=D(10),source_rows=1) for k in ['B','A']],'vendor_id','vendor_name')
    assert [r['vendor_id'] for r in ties]==['A','B']


@pytest.mark.parametrize('n,d,v',[(1,0,None),(0,0,None),(0,100,D(0)),(-10,100,D(-10)),(10,-100,D(-10)),(10,None,None)])
def test_safe_percentages(n,d,v):assert ratio(D(n),None if d is None else D(d))==v


def test_reference_missing_is_not_a_match():
    ref=read_reference()
    assert ref['status']=='BLOCKED' and ref['reason']=='README_HAS_NO_FINANCIAL_HEADLINES'
    assert len(ref['headline_rows'])==10 and ref['financial_headlines']==[]
    t=tie_out([dict(revenue=D(100),other_income=D(0),expenses=D(80),profit=D(20))],ref,'fixture')
    assert all(r['reference'] is None and r['absolute_difference'] is None and r['status']=='BLOCKED' for r in t)


def test_ratio_of_sums_and_no_invented_empty_period():
    p=financial_total([dict(revenue=D(100),other_income=D(0),expenses=D(80),profit=D(20)),
                       dict(revenue=D(1000),other_income=D(0),expenses=D(900),profit=D(100))])
    assert p['margin_pct']==D(12000)/1100 and p['margin_pct']!=15
    assert financial_total([])['profit'] is None
    assert len(pnl_lines(p))==5 and len(HYPOTHESES)==3


def test_category_changes_keep_disappearing_and_new_categories():
    current=[dict(account_code='A',account_name='A',amount=D(20)),dict(account_code='B',account_name='B',amount=D(10))]
    previous=[dict(account_code='A',account_name='A',amount=D(10)),dict(account_code='C',account_name='C',amount=D(30))]
    result=category_changes(current,previous)
    assert [r['account_code'] for r in result]==['A','B','C']
    assert sum(r['change'] for r in result)==-10
    assert result[-1]['current']==0 and result[-1]['previous']==30


@pytest.fixture(scope='module')
def company(tmp_path_factory):
    from test_attrition import clone_company
    a,c=clone_company(tmp_path_factory.mktemp('pq11-company'))
    s=CompanyProfitLossService(a);p=s.query(c)
    return a,c,s,p


def test_real_all_months_bridge_and_bill_population(company):
    a,c,s,p=company
    assert len(p['months'])==18 and p['bill_ledger_status']=='PASS'
    assert p['audit']['bill_ledger_exceptions']==0 and p['audit']['fact_expense']==501
    assert p['bill_total']==D('168245930')
    assert p['totals']['revenue']+p['totals']['other_income']-p['totals']['expenses']==p['totals']['profit']
    assert sum(r['amount'] for r in p['categories'])==p['totals']['expenses']
    assert sum(r['amount'] for r in p['vendors'])==p['bill_total']


@pytest.mark.parametrize('month',[date(2025,4,1),date(2026,3,1),date(2026,4,1),date(2026,6,1),date(2026,9,1)])
def test_real_month_scope_and_pnl(company,month):
    a,c,s,allp=company;p=s.query(c,month=month)
    expected=next(r for r in allp['trend'] if r['month']==month)
    for k in ('revenue','other_income','expenses','profit'):assert p['totals'][k]==expected[k]
    assert p['pnl'][3]['value']==expected['profit']
    assert len(p['findings'])==3
    assert p['trend']==allp['trend']
    if p['previous']:
        assert sum(r['change'] for r in p['category_changes'])==p['totals']['expenses']-p['previous']['expenses']
    else:assert p['category_changes']==[]


def test_authentication_and_bad_filters(company):
    a,c,s,p=company
    with pytest.raises(Denied,match='UNAUTHENTICATED'):s.query(object())
    for month in ('2026-09-01',date(2020,1,1),date(2026,9,30)):
        with pytest.raises(Denied,match='INVALID_MONTH'):s.query(c,month=month)
    old=s._code;s._code='changed'
    try:
        with pytest.raises(Denied,match='CODE_CHANGED'):s.query(c)
    finally:s._code=old
    for check in ('DQ-C02','DQ-C08'):
        status=next(r for r in a.report['reporting_quality']['checks'] if r['check_id']==check)
        old=status['status'];status['status']='FAIL'
        try:
            with pytest.raises(Denied,match='SCOPED_FINANCIAL_QUALITY_BLOCKED'):s.query(c)
        finally:status['status']=old


def test_aggregate_only_payload_and_interactive_charts(company):
    a,c,s,p=company
    text=json.dumps(p,default=str)
    assert all(x not in text for x in ('EMP-','employee_id','payroll_item_id','owner_token','submitted_by','approved_by'))
    assert len(charts(p))==3
    assert len(findings(p))==3
    for title,fig in charts(p):assert all(t.hovertemplate for t in fig.data)


def test_page_signed_out_withholds_values(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.delenv('PULSEIQ_OWNER_TOKEN',raising=False);monkeypatch.delenv('PULSEIQ_LOCAL_OWNER',raising=False)
    app=AppTest.from_file(str(ROOT/'pages/8_Profit_and_loss.py')).run(timeout=30)
    assert not app.exception and not app.metric and not app.get('plotly_chart')


def test_actual_page_selector_and_navigation(monkeypatch,company):
    from streamlit.testing.v1 import AppTest
    import src.workforce_runtime as runtime
    a,c,s,p=company
    monkeypatch.setattr(runtime,'company_resource',lambda:a);monkeypatch.setattr(runtime,'local_owner_session',lambda _:c)
    app=AppTest.from_file(str(ROOT/'app.py')).run(timeout=180)
    app.switch_page('pages/8_Profit_and_loss.py').run(timeout=90)
    assert not app.exception and len(app.metric)==4 and len(app.get('plotly_chart'))==3
    before=app.metric[0].value
    app.selectbox(key='pq11_month').select('Apr 2025').run(timeout=90)
    assert not app.exception and app.metric[0].value!=before
    assert app.dataframe[0].value.iloc[3]['Value']==f"INR {s.query(c,month=date(2025,4,1))['totals']['profit']:,.2f}"
