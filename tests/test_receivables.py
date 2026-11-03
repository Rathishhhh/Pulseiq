"""PQ-12 boundaries, adversarial financial inputs, authenticated service and actual UI."""
from datetime import date,timedelta
from decimal import Decimal as D
import json
from pathlib import Path
import duckdb
import pytest
from src.receivables_metrics import deploy,validate,BUCKETS,findings,QUESTIONS
from src.receivables_reporting import CompanyReceivablesService
from src.receivables_charts import charts
from src.metric_governance import Denied

ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def database():
    parent=ROOT/'data/remediation';g=json.loads((parent/'latest.json').read_text())['generation']
    con=duckdb.connect();con.execute('CREATE SCHEMA reporting')
    path=str(parent/g/'company.duckdb').replace("'","''")
    con.execute(f"ATTACH '{path}' AS official (READ_ONLY)")
    for t in ('fact_invoice','fact_invoice_payment','dim_client','fact_ledger','dim_account','fact_expense'):
        con.execute(f'CREATE TABLE reporting.{t} AS SELECT * FROM official.reporting.{t}')
    con.execute('DETACH official');deploy(con);validate(con)
    yield con
    con.close()


@pytest.fixture
def con(database):
    database.execute('BEGIN')
    yield database
    database.execute('ROLLBACK')


@pytest.mark.parametrize('days,bucket',[(-1,BUCKETS[0]),(0,BUCKETS[1]),(1,BUCKETS[1]),(30,BUCKETS[1]),(31,BUCKETS[2]),(60,BUCKETS[2]),(61,BUCKETS[3]),(90,BUCKETS[3]),(91,BUCKETS[4])])
def test_ageing_boundaries_are_exhaustive_and_due_today_is_not_overdue(con,days,bucket):
    con.execute("UPDATE reporting.fact_invoice SET due_date=? WHERE invoice_id='INV-00001'",[date(2026,9,30)-timedelta(days=days)])
    actual=con.execute("SELECT bucket,days_past_due>0 FROM pq12_invoice WHERE invoice_id='INV-00001'").fetchone()
    assert actual==(bucket,days>0)


@pytest.mark.parametrize('status,expected',[('SENT',True),('OVERDUE',True),('PARTIALLY_PAID',True),('PAID',False),('DRAFT',False),('CANCELLED',False)])
def test_exact_open_status_contract(con,status,expected):
    con.execute("UPDATE reporting.fact_invoice SET status=? WHERE invoice_id='INV-00001'",[status])
    assert con.execute("SELECT is_open FROM pq12_invoice WHERE invoice_id='INV-00001'").fetchone()[0] is expected


def test_partial_payment_preserves_unpaid_balance_and_no_settled_denominator(con):
    r=con.execute("SELECT total_amount,amount_paid,balance_due,event_paid,actual_days_to_pay FROM pq12_invoice WHERE status='PARTIALLY_PAID'").fetchone()
    assert r[0]-r[1]==r[2] and r[1]==r[3] and r[4] is None and r[2]>0


def test_multiple_events_aggregate_once_per_invoice(con):
    assert con.execute('SELECT count(*) FROM pq12_invoice').fetchone()[0]==743
    assert con.execute('SELECT count(*) FROM pq12_invoice WHERE payment_count>1').fetchone()[0]==32
    assert con.execute('SELECT sum(event_paid) FROM pq12_invoice').fetchone()[0]==con.execute('SELECT sum(amount) FROM reporting.fact_invoice_payment').fetchone()[0]


def test_zero_balance_contributes_no_money(con):
    con.execute("UPDATE reporting.fact_invoice SET status='SENT' WHERE invoice_id='INV-00001'")
    assert con.execute("SELECT balance_due,is_open FROM pq12_invoice WHERE invoice_id='INV-00001'").fetchone()==(D(0),True)


@pytest.mark.parametrize('sql,code',[
 ("UPDATE reporting.fact_invoice SET due_date=NULL WHERE invoice_id='INV-00001'",'INVALID_INVOICE'),
 ("UPDATE reporting.fact_invoice SET invoice_date=DATE '2026-10-01' WHERE invoice_id='INV-00001'",'INVALID_INVOICE'),
 ("UPDATE reporting.fact_invoice SET client_id='missing' WHERE invoice_id='INV-00001'",'INVALID_INVOICE'),
 ("UPDATE reporting.fact_invoice SET balance_due=-1 WHERE invoice_id='INV-00001'",'INVALID_INVOICE'),
 ("UPDATE reporting.fact_invoice SET amount_paid=total_amount+1,balance_due=0 WHERE invoice_id='INV-00001'",'INVALID_INVOICE'),
 ("UPDATE reporting.fact_invoice SET amount_paid=total_amount-1,balance_due=1,status='SENT' WHERE invoice_id='INV-00001'",'PAYMENT_RECONCILIATION'),
 ("UPDATE reporting.fact_invoice_payment SET payment_date=NULL WHERE payment_id='PAY-00001'",'INVALID_PAYMENT'),
 ("UPDATE reporting.fact_invoice_payment SET payment_date=DATE '2024-01-01' WHERE payment_id='PAY-00001'",'INVALID_PAYMENT'),
 ("UPDATE reporting.fact_invoice_payment SET amount=-1 WHERE payment_id='PAY-00001'",'INVALID_PAYMENT'),
 ("UPDATE reporting.fact_invoice_payment SET invoice_id='orphan' WHERE payment_id='PAY-00001'",'INVALID_PAYMENT'),
 ("INSERT INTO reporting.fact_invoice_payment SELECT * FROM reporting.fact_invoice_payment LIMIT 1",'DUPLICATE_OR_MISSING_PAYMENT_ID'),
 ("UPDATE reporting.fact_invoice_payment SET reference_no='duplicate' WHERE payment_id IN ('PAY-00001','PAY-00002')",'DUPLICATE_PAYMENT_REFERENCE'),
 ("INSERT INTO reporting.dim_client SELECT * FROM reporting.dim_client LIMIT 1",'DUPLICATE_OR_MISSING_CLIENT_ID'),
 ("UPDATE reporting.fact_invoice SET last_payment_date=invoice_date WHERE invoice_id='INV-00001'",'PAYMENT_RECONCILIATION'),
 ("UPDATE reporting.fact_ledger SET signed_amount_debit_positive=1 WHERE line_id='JL-000001'",'INVALID_LEDGER'),
 ("UPDATE reporting.dim_account SET account_type='EXPENSE' WHERE account_code='1001'",'CASH_ACCOUNT_MAPPING'),
 ("UPDATE reporting.fact_ledger SET source_type='UNREVIEWED' WHERE entry_id IN (SELECT entry_id FROM pq12_cash_journal WHERE source_type='INTEREST' LIMIT 1)",'UNREVIEWED_CASH_CLASS'),
])
def test_unexplained_financial_problems_fail_closed(con,sql,code):
    con.execute(sql)
    with pytest.raises(Denied,match=code):validate(con)


def test_source_observation_comparisons_are_exposed(con):
    con.execute("UPDATE reporting.fact_invoice SET days_to_pay=999 WHERE invoice_id='INV-00001'")
    con.execute("UPDATE reporting.fact_invoice SET ageing_bucket_at_cutoff='wrong' WHERE status='PARTIALLY_PAID'")
    audit=validate(con)
    assert audit['days_to_pay_disagreements']==1 and audit['ageing_disagreements']==1


def test_opening_excluded_cash_signs_and_customer_interest_bridge(con):
    cash=con.execute('SELECT sum(cash_out),sum(interest),sum(bank_movement) FROM pq12_cash_month').fetchone()
    credit=con.execute("SELECT sum(credit) FROM reporting.fact_ledger WHERE account_code='1001'").fetchone()[0]
    receipts=con.execute('SELECT sum(cash_in) FROM pq12_receipt_month').fetchone()[0]
    assert cash[0]==credit and receipts-cash[0]+cash[1]==cash[2]
    assert con.execute("SELECT sum(movement) FROM pq12_cash_journal WHERE source_type='OPENING'").fetchone()[0]>0


def test_internal_transfer_is_zero_external_movement(con):
    con.execute("""INSERT INTO reporting.fact_ledger (line_id,entry_id,entry_date,posting_period,account_code,debit,credit,signed_amount_debit_positive,source_type,source_id)
        VALUES ('transfer1','transfer',DATE '2026-09-30','2026-09','1001',0,100,-100,'TRANSFER','transfer'),
        ('transfer2','transfer',DATE '2026-09-30','2026-09','1002',100,0,100,'TRANSFER','transfer')""")
    assert con.execute("SELECT movement FROM pq12_cash_journal WHERE entry_id='transfer'").fetchone()[0]==0
    validate(con)


def test_cash_reversal_requires_review_not_silent_outflow(con):
    entry=con.execute("SELECT entry_id FROM pq12_cash_journal WHERE source_type='BANK_CHARGES' LIMIT 1").fetchone()[0]
    con.execute('UPDATE reporting.fact_ledger SET debit=credit,credit=debit,signed_amount_debit_positive=-signed_amount_debit_positive WHERE entry_id=?',[entry])
    with pytest.raises(Denied,match='CASH_DIRECTION'):validate(con)


def test_duplicate_cash_journal_with_new_line_and_entry_ids_is_rejected(con):
    entry=con.execute("SELECT entry_id FROM pq12_cash_journal WHERE source_type='BANK_CHARGES' LIMIT 1").fetchone()[0]
    con.execute("INSERT INTO reporting.fact_ledger SELECT * REPLACE(line_id||'-dup' AS line_id,entry_id||'-dup' AS entry_id) FROM reporting.fact_ledger WHERE entry_id=?",[entry])
    with pytest.raises(Denied,match='DUPLICATE_CASH_SOURCE'):validate(con)


@pytest.fixture(scope='module')
def company(tmp_path_factory):
    from test_attrition import clone_company
    a,c=clone_company(tmp_path_factory.mktemp('pq12-company'));s=CompanyReceivablesService(a)
    return a,c,s,s.query(c)


def test_real_totals_and_m21(company):
    a,c,s,p=company;t=p['totals']
    assert t['open']==D('139394278') and t['overdue']==D('27110866')
    assert sum(r['amount'] for r in p['ageing'])==t['open'] and p['reconciliation_difference']==0
    assert t['net']+t['interest']==t['bank_movement'] and len(p['cash'])==18
    assert len(p['findings'])==len(p['questions'])==3


def test_client_filters_all_relevant_outputs_and_no_allocated_net(company):
    a,c,s,p=company;q=s.query(c,client='CL-001',start=date(2026,9,1),end=date(2026,9,1))
    assert all(r['client_id']=='CL-001' for r in q['behaviour']+q['priority'])
    assert len(q['cash'])==1 and q['totals']['net'] is None and q['cash'][0]['net'] is None
    assert q['cash'][0]['cash_out']==p['cash'][-1]['cash_out']
    assert q['totals']['cash_in']<=p['cash'][-1]['cash_in']


def test_month_controls_do_not_restate_snapshot_or_behaviour(company):
    a,c,s,p=company;q=s.query(c,start=date(2025,4,1),end=date(2025,4,1))
    assert q['ageing']==p['ageing'] and q['behaviour']==p['behaviour'] and q['priority']==p['priority']
    assert q['totals']['cash_in']==p['cash'][0]['cash_in']


def test_bad_auth_filters_and_changed_code(company):
    a,c,s,p=company
    with pytest.raises(Denied,match='UNAUTHENTICATED'):s.query(object())
    for args in [dict(client='missing'),dict(client=['CL-001']),dict(start='2026-09-01'),dict(end=date(2020,1,1)),dict(start=date(2026,9,1),end=date(2025,4,1))]:
        with pytest.raises(Denied,match='INVALID_'):s.query(c,**args)
    old=s._code;s._code='changed'
    try:
        with pytest.raises(Denied,match='CODE_CHANGED'):s.query(c)
    finally:s._code=old


def test_financial_quality_failure_withholds_payload(company):
    a,c,s,p=company;r=next(r for r in a.report['reporting_quality']['checks'] if r['check_id']=='DQ-C08');old=r['status'];r['status']='FAIL'
    try:
        with pytest.raises(Denied,match='SCOPED_FINANCIAL_QUALITY_BLOCKED'):s.query(c)
    finally:r['status']=old


def test_payload_no_contacts_or_payroll_identifiers_and_interactive_figures(company):
    p=company[3];text=json.dumps(p,default=str)
    assert all(k not in text for k in ['contact_email','received_by','EMP-','owner_token','primary_service_line'])
    figures=charts(p);assert len(figures)==4
    assert all(t.hovertemplate for _,f in figures for t in f.data)
    assert len(findings(p))==3


def test_no_settlements_no_overdue_empty_states(company):
    p=company[3].copy();p['totals']=p['totals']|dict(open=D(0),overdue=D(0));p['behaviour']=[];p['priority']=[]
    assert len(findings(p))==3 and '0 verified' in findings(p)[2]


def test_payments_within_terms_are_not_called_delayed(company):
    p=company[3].copy();p['behaviour']=[dict(client_id='one',client_name='Timely client',settled_count=3,
        average_days=D(25),average_terms=D(30),beyond_terms=D(-5))]
    result=findings(p)[2]
    assert 'within terms' in result and 'delay beyond' not in result


def test_signed_out_actual_page_withholds_values(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.delenv('PULSEIQ_OWNER_TOKEN',raising=False);monkeypatch.delenv('PULSEIQ_LOCAL_OWNER',raising=False)
    app=AppTest.from_file(str(ROOT/'pages/9_Receivables_and_cash_flow.py')).run(timeout=30)
    assert not app.exception and not app.metric and not app.get('plotly_chart')


def test_actual_app_navigation_and_selectors(monkeypatch,company):
    from streamlit.testing.v1 import AppTest
    import src.workforce_runtime as runtime
    a,c,s,p=company
    monkeypatch.setattr(runtime,'company_resource',lambda:a);monkeypatch.setattr(runtime,'local_owner_session',lambda _:c)
    app=AppTest.from_file(str(ROOT/'app.py')).run(timeout=180)
    app.switch_page('pages/9_Receivables_and_cash_flow.py').run(timeout=90)
    assert not app.exception and len(app.metric)==7 and len(app.get('plotly_chart'))==4
    app.selectbox[0].set_value('CL-001').run(timeout=90)
    assert not app.exception and len(app.metric)==6
    app.selectbox[1].set_value(date(2026,9,1)).run(timeout=90)
    assert not app.exception
