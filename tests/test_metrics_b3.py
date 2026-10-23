"""Finance correctness and governance; mutations are confined to disposable DBs."""

from datetime import date
from decimal import Decimal
import json
from shutil import copyfile, copytree

import duckdb
from openpyxl import load_workbook
import pytest

from test_metrics import history_db, fetch, metrics_snapshot, dictionary_project, edit_csv
from test_metrics_b2 import payroll_db
from src.dq import data_fingerprint
from src.metric_catalog import B3_IDS, HEADER, MetricDefinitionError, load_metric_dictionary
from src.metric_inputs import MetricInputError
from src.metrics import (MAIN_DATABASE, SQL_DIR, MetricDeploymentError,
                         MetricReleaseBlocked, deploy_metrics, query_metric)
from src.verify_metrics import verify_metrics


@pytest.fixture
def finance_db(payroll_db):
    with duckdb.connect(str(payroll_db)) as c:
        c.execute('CREATE TABLE dw.dim_account(account_code VARCHAR,account_type VARCHAR,is_group VARCHAR)')
        c.executemany('INSERT INTO dw.dim_account VALUES (?,?,?)', [
            *[(str(a), 'INCOME', 'N') for a in (4001,4002,4003,4004,4900)],
            *[(str(a), 'EXPENSE', 'N') for a in (5001,5002,5003,5004,5005,5101)],
            ('4000','INCOME','Y'),('5000','EXPENSE','Y'),('2200','LIABILITY','N'),('1100','ASSET','N')])
        c.execute('''CREATE TABLE dw.fact_ledger(line_id VARCHAR,entry_id VARCHAR,entry_date DATE,
            posting_period VARCHAR,account_code VARCHAR,debit DECIMAL(38,4),credit DECIMAL(38,4),
            signed_amount_debit_positive DECIMAL(38,4))''')
        lines = [('4001',-1000),('4002',-300),('4900',-50),('5001',300),('5002',20),
                 ('5003',30),('5004',40),('5005',10),('5101',100),('2200',-234),('1100',1534)]
        for i,(account,signed) in enumerate(lines):
            c.execute("INSERT INTO dw.fact_ledger VALUES (?,?,'2024-01-31','2024-01',?,?,?,?)",
                      [str(i),str(i),account,max(signed,0),max(-signed,0),signed])
        c.execute("INSERT INTO dw.fact_ledger VALUES ('F1','F','2024-02-29','2024-02','4001',100,100,0),('F2','F','2024-02-29','2024-02','5001',40,0,40),('M','M','2024-03-31','2024-03','4900',0,10,-10)")
        c.execute("CREATE TABLE dw.dim_client AS SELECT * FROM (VALUES ('A'),('B')) t(client_id)")
        c.execute('''CREATE TABLE dw.fact_invoice(invoice_id VARCHAR,client_id VARCHAR,invoice_date DATE,
            due_date DATE,status VARCHAR,carried_in_from_prior_period VARCHAR,service_line_account VARCHAR,
            subtotal DECIMAL(38,4),gst_amount DECIMAL(38,4),total_amount DECIMAL(38,4),
            amount_paid DECIMAL(38,4),balance_due DECIMAL(38,4))''')
        c.executemany('INSERT INTO dw.fact_invoice VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', [
            ('carry','A','2025-03-01','2025-04-01','PARTIALLY_PAID','Y','4001',100,18,118,18,100),
            ('boundary','A','2026-07-02','2026-09-01','PARTIALLY_PAID','N','4001',100,18,118,18,100),
            ('recent','A','2026-07-03','2026-09-29','PARTIALLY_PAID','N','4002',200,36,236,36,200),
            ('today','B','2026-09-30','2026-09-30','PARTIALLY_PAID','N','4003',300,54,354,54,300),
            ('paid','A','2026-08-01','2026-08-31','PAID','N','4004',100,18,118,118,0),
            ('draft','B','2026-08-01','2026-08-31','DRAFT','N','4001',10000,1800,11800,0,11800),
            ('cancel','B','2026-08-01','2026-08-31','CANCELLED','N','4001',10000,1800,11800,0,11800),
            ('future','B','2026-10-01','2026-11-01','SENT','N','4001',10000,1800,11800,0,11800)])
        c.execute('''CREATE TABLE dw.fact_invoice_payment(payment_id VARCHAR,invoice_id VARCHAR,
            payment_date DATE,amount DECIMAL(38,4))''')
        c.execute("INSERT INTO dw.fact_invoice_payment VALUES ('P1','recent','2026-08-01',12),('P2','recent','2026-08-02',12),('P3','recent','2026-08-03',12)")
        c.execute('ALTER TABLE dw.fact_invoice ADD COLUMN ledger_entry_id VARCHAR')
        c.execute('ALTER TABLE dw.fact_ledger ADD COLUMN source_type VARCHAR')
        c.execute('ALTER TABLE dw.fact_ledger ADD COLUMN source_id VARCHAR')
        # Explicit synthetic credit-sale journals. Carried balances need no
        # unavailable pre-extract opening journal to enter the closing numerator.
        for invoice_id in ('recent','today','paid'):
            invoice_date,account,subtotal,gst,total=c.execute('''SELECT invoice_date,service_line_account,
                subtotal,gst_amount,total_amount FROM dw.fact_invoice WHERE invoice_id=?''',[invoice_id]).fetchone()
            entry='credit-'+invoice_id
            c.execute('UPDATE dw.fact_invoice SET ledger_entry_id=? WHERE invoice_id=?',[entry,invoice_id])
            c.executemany('''INSERT INTO dw.fact_ledger VALUES (?,?,?,?,?,?,?,?,?,?)''',[
                (entry+'-AR',entry,invoice_date,str(invoice_date)[:7],'1100',total,0,total,'INVOICE',invoice_id),
                (entry+'-REV',entry,invoice_date,str(invoice_date)[:7],account,0,subtotal,-subtotal,'INVOICE',invoice_id),
                (entry+'-GST',entry,invoice_date,str(invoice_date)[:7],'2200',0,gst,-gst,'INVOICE',invoice_id)])
    return payroll_db


def test_financial_sign_accounts_gst_interest_and_aggregate_margin(finance_db):
    deploy_metrics(finance_db,stage='B3')
    assert fetch(finance_db,"SELECT account_code,value FROM metrics.m16 WHERE month_start_date='2024-01-01' ORDER BY 1") == [('4001',Decimal(1000)),('4002',Decimal(300))]
    assert fetch(finance_db,"SELECT value FROM metrics.m17 WHERE month_start_date='2024-01-01'") == [(Decimal(850),)]
    assert fetch(finance_db,"SELECT numerator,denominator,value FROM metrics.m18 WHERE month_start_date='2024-01-01'")[0] == (Decimal(850),Decimal(1300),pytest.approx(850/1300*100))


def test_m19_ledger_caveat_and_m09_reconciliation_not_fanned_out(finance_db):
    deploy_metrics(finance_db,stage='B3')
    row=fetch(finance_db,"SELECT numerator,denominator,recorded_payroll_numerator,payroll_minus_ledger,business_duplicate_rows,unattributed_rows,numerator_basis FROM metrics.m19 WHERE month_start_date='2024-01-01'")[0]
    assert row == (Decimal(400),Decimal(1300),Decimal('1392.76'),Decimal('992.76'),2,1,'LEDGER_5001_5005_PER_DICTIONARY_CAVEAT')


def test_m20_exact_90_days_gst_carried_and_implemented_value(finance_db):
    r=deploy_metrics(finance_db,stage='B3')
    row=fetch(finance_db,'SELECT value,calculation_status,candidate_value,candidate_status,recorded_balance_sum,candidate_credit_sales_including_gst,source_rows,sales_rows,carried_in_rows,window_start_exclusive FROM metrics.m20')[0]
    expected=Decimal(700)/Decimal(708)*90
    assert row == (pytest.approx(float(expected)),'AVAILABLE',pytest.approx(float(expected)),'AVAILABLE',Decimal(700),Decimal(708),5,3,1,date(2026,7,2))
    assert r['partial_implementation']==[] and 'M20' in r['implemented']


def test_m21_strict_due_date_and_excluded_statuses(finance_db):
    deploy_metrics(finance_db,stage='B3')
    assert fetch(finance_db,'SELECT client_id,value,overdue_invoice_rows,source_rows,carried_in_rows FROM metrics.m21 ORDER BY 1') == [('A',Decimal(400),3,4,1),('B',Decimal(0),0,1,0)]


def test_payment_multiplicity_cannot_change_invoice_grain_results(finance_db):
    deploy_metrics(finance_db,stage='B3')
    before={m:fetch(finance_db,f'SELECT * FROM metrics.{m}') for m in ('m20','m21')}
    with duckdb.connect(str(finance_db)) as c:
        c.execute("INSERT INTO dw.fact_invoice_payment VALUES ('P4','recent','2026-09-30',10000)")
    deploy_metrics(finance_db,stage='B3')
    assert before=={m:fetch(finance_db,f'SELECT * FROM metrics.{m}') for m in before}


@pytest.mark.parametrize('change,expected',[
    ("UPDATE dw.fact_invoice SET ledger_entry_id=NULL WHERE invoice_id='recent'",'MISSING_INPUT'),
    ("UPDATE dw.fact_ledger SET source_id=NULL WHERE line_id='credit-recent-AR'",'MISSING_INPUT'),
    ("UPDATE dw.fact_ledger SET source_id='another-invoice' WHERE line_id='credit-recent-AR'",'INVALID_SOURCE'),
    ("UPDATE dw.fact_ledger SET source_type='INVOICE_PAYMENT' WHERE line_id='credit-recent-AR'",'INVALID_SOURCE'),
    ("UPDATE dw.fact_ledger SET entry_date='2026-07-04' WHERE line_id='credit-recent-AR'",'INVALID_SOURCE'),
    ("UPDATE dw.fact_ledger SET account_code='2200' WHERE line_id='credit-recent-AR'",'INVALID_SOURCE'),
    ("UPDATE dw.fact_ledger SET credit=37,signed_amount_debit_positive=-37 WHERE line_id='credit-recent-GST'",'INVALID_SOURCE'),
    ("UPDATE dw.fact_ledger SET debit=237,signed_amount_debit_positive=237 WHERE line_id='credit-recent-AR'",'INVALID_SOURCE'),
])
def test_m20_requires_documented_invoice_credit_journal(finance_db,change,expected):
    with duckdb.connect(str(finance_db)) as c:
        c.execute(change)
    result=verify_metrics(finance_db,stage='B3')
    assert result['engineering_verification_passed'],result
    assert fetch(finance_db,'SELECT value,calculation_status FROM metrics.m20')==[(None,expected)]


def test_m20_zero_rated_export_and_split_journal_do_not_fan_out(finance_db):
    with duckdb.connect(str(finance_db)) as c:
        c.execute("UPDATE dw.fact_invoice SET gst_amount=0,total_amount=200,amount_paid=0 WHERE invoice_id='recent'")
        c.execute("UPDATE dw.fact_ledger SET debit=200,signed_amount_debit_positive=200 WHERE line_id='credit-recent-AR'")
        c.execute("DELETE FROM dw.fact_ledger WHERE line_id='credit-recent-GST'")
        c.execute("UPDATE dw.fact_ledger SET credit=125,signed_amount_debit_positive=-125 WHERE line_id='credit-recent-REV'")
        c.execute("""INSERT INTO dw.fact_ledger VALUES ('split','credit-recent','2026-07-03','2026-07',
            '4002',0,75,-75,'INVOICE','recent')""")
    result=verify_metrics(finance_db,stage='B3')
    assert result['engineering_verification_passed'],result
    assert fetch(finance_db,'SELECT value,recorded_balance_sum,candidate_credit_sales_including_gst,sales_rows FROM metrics.m20')==[
        (pytest.approx(float(Decimal(700)/Decimal(672)*90)),Decimal(700),Decimal(672),3)]


def test_m20_keeps_subcent_monetary_components_exact(finance_db):
    with duckdb.connect(str(finance_db)) as c:
        c.execute("""UPDATE dw.fact_invoice SET subtotal=200.0001,gst_amount=36.0001,
            total_amount=236.0002,amount_paid=36.0002 WHERE invoice_id='recent'""")
        for suffix,field,amount in [('AR','debit',Decimal('236.0002')),
                                    ('REV','credit',Decimal('200.0001')),('GST','credit',Decimal('36.0001'))]:
            signed=amount if field=='debit' else -amount
            c.execute(f'UPDATE dw.fact_ledger SET {field}=?,signed_amount_debit_positive=? WHERE line_id=?',
                      [amount,signed,'credit-recent-'+suffix])
    result=verify_metrics(finance_db,stage='B3')
    assert result['engineering_verification_passed'],result
    assert fetch(finance_db,'SELECT recorded_balance_sum,candidate_credit_sales_including_gst,value FROM metrics.m20')==[
        (Decimal('700.0000'),Decimal('708.0002'),pytest.approx(float(Decimal(700)/Decimal('708.0002')*90)))]


def test_m20_genuine_zero_receivables_is_available_zero(finance_db):
    with duckdb.connect(str(finance_db)) as c:
        c.execute("UPDATE dw.fact_invoice SET balance_due=0,amount_paid=total_amount,status='PAID' WHERE status NOT IN ('DRAFT','CANCELLED')")
    result=verify_metrics(finance_db,stage='B3')
    assert result['engineering_verification_passed'],result
    assert fetch(finance_db,'SELECT value,calculation_status,candidate_credit_sales_including_gst FROM metrics.m20')==[
        (0.0,'AVAILABLE',Decimal(708))]


@pytest.mark.parametrize('report_date',['2026-09-29','2026-10-01','2025-03-31'])
def test_unsupported_dates_never_certified_even_historical(finance_db,report_date):
    r=verify_metrics(finance_db,stage='B3',report_date=report_date)
    assert r['engineering_verification_passed'], r
    assert fetch(finance_db,'SELECT value,candidate_value,recorded_balance_sum,calculation_status FROM metrics.m20')==[(None,None,None,'UNSUPPORTED_REPORT_DATE')]
    assert all(row==(None,None,'UNSUPPORTED_REPORT_DATE') for row in fetch(finance_db,'SELECT value,recorded_overdue_balance,calculation_status FROM metrics.m21'))


@pytest.mark.parametrize('change',[
    "balance_due=-100", "balance_due=NULL", "due_date=NULL", "invoice_date=NULL",
    "amount_paid=NULL", "total_amount=NULL", "status=NULL", "status='UNKNOWN'",
    "status='PAID'", "total_amount=237", "gst_amount=-1", "balance_due=201"])
def test_unsafe_invoice_cells_block_without_repair(finance_db,change):
    with duckdb.connect(str(finance_db)) as c:
        c.execute(f"UPDATE dw.fact_invoice SET {change} WHERE invoice_id='recent'")
    r=verify_metrics(finance_db,stage='B3')
    assert r['engineering_verification_passed'], r
    assert fetch(finance_db,'SELECT candidate_value FROM metrics.m20')==[(None,)]
    assert fetch(finance_db,"SELECT value FROM metrics.m21 WHERE client_id='A'")==[(None,)]
    assert fetch(finance_db,"SELECT value FROM metrics.m21 WHERE client_id='B'")==[(Decimal(0),)]


@pytest.mark.parametrize('account,mids', [('4001',('M16','M17','M18','M19')),('5001',('M17','M18','M19'))])
def test_ledger_null_cannot_be_ignored(finance_db,account,mids):
    with duckdb.connect(str(finance_db)) as c:
        c.execute("UPDATE dw.fact_ledger SET signed_amount_debit_positive=NULL WHERE account_code=? AND posting_period='2024-01'",[account])
    r=verify_metrics(finance_db,stage='B3')
    assert r['engineering_verification_passed'], r
    for mid in mids:
        assert fetch(finance_db,f"SELECT count(*) FROM metrics.{mid.lower()} WHERE month_start_date='2024-01-01' AND calculation_status='MISSING_INPUT'")[0][0]>0


def test_missing_m09_blocks_candidate_but_not_ledger_m19(finance_db):
    with duckdb.connect(str(finance_db)) as c:
        c.execute("UPDATE dw.fact_payroll SET employer_cost=NULL WHERE payroll_item_id='P1'")
    r=verify_metrics(finance_db,stage='B3')
    assert r['engineering_verification_passed'],r
    assert fetch(finance_db,"SELECT calculation_status,candidate_status,recorded_payroll_candidate,recorded_payroll_numerator,payroll_minus_ledger FROM metrics.m19 WHERE month_start_date='2024-01-01'")==[('AVAILABLE','MISSING_INPUT',None,None,None)]


@pytest.mark.parametrize('mid',['M18','M19'])
def test_zero_and_missing_revenue_periods_are_distinct(finance_db,mid):
    deploy_metrics(finance_db,stage='B3')
    assert fetch(finance_db,f"SELECT value,calculation_status FROM metrics.{mid.lower()} WHERE month_start_date='2024-02-01'")==[(None,'ZERO_DENOMINATOR')]
    assert fetch(finance_db,f"SELECT value,calculation_status FROM metrics.{mid.lower()} WHERE month_start_date='2024-03-01'")==[(None,'MISSING_PERIOD')]


@pytest.mark.parametrize('scope',['empty','no_window','zero_sales'])
def test_empty_and_absent_sales_are_not_zero_dso(finance_db,scope):
    with duckdb.connect(str(finance_db)) as c:
        if scope=='empty':
            c.execute('DELETE FROM dw.fact_invoice_payment')
            c.execute('DELETE FROM dw.fact_invoice')
            c.execute('DELETE FROM dw.fact_ledger')
        elif scope=='no_window':
            c.execute("UPDATE dw.fact_invoice SET invoice_date='2025-01-01'")
        else:
            c.execute('UPDATE dw.fact_invoice SET subtotal=0,gst_amount=0,total_amount=0,amount_paid=0,balance_due=0')
            c.execute("UPDATE dw.fact_ledger SET debit=0,credit=0,signed_amount_debit_positive=0 WHERE source_type='INVOICE'")
    r=verify_metrics(finance_db,stage='B3')
    assert r['engineering_verification_passed'],r
    expected={'empty':'NO_DATA','no_window':'MISSING_CREDIT_SALES','zero_sales':'ZERO_DENOMINATOR'}[scope]
    assert fetch(finance_db,'SELECT value,candidate_value,candidate_status FROM metrics.m20')==[(None,None,expected)]
    if scope=='empty': assert fetch(finance_db,'SELECT * FROM metrics.m21')==[]


def test_catalog_policies_no_fake_later_views_and_blocked_reporting(finance_db):
    r=deploy_metrics(finance_db,stage='B3')
    rows=fetch(finance_db,'SELECT metric_id,implementation_status,release_status,minimum_subjects,count_unit,policy_json FROM metrics.metric_catalog ORDER BY 1')
    assert len(rows)==28 and sum(row[1]=='IMPLEMENTED' for row in rows)==21
    assert rows[19][1:3]==('IMPLEMENTED','BLOCKED_B3')
    assert all(row[1:3]==('NOT_IMPLEMENTED','NOT_IMPLEMENTED') for row in rows[21:])
    for row in rows[15:21]:
        assert row[3:5]==(None,'not_applicable')
        assert json.loads(row[5])['public_release']=='UNAVAILABLE_PENDING_B5'
    assert r['release_status']=='BLOCKED_B3'
    with duckdb.connect(str(finance_db)) as c:
        c.execute("UPDATE metrics.metric_metadata SET release_status='ALLOW'")
    for mid in B3_IDS:
        with pytest.raises(MetricReleaseBlocked): query_metric(finance_db,mid,group_by=('client_id',))
    assert not fetch(finance_db,"SELECT view_name FROM duckdb_views() WHERE schema_name='metrics' AND view_name BETWEEN 'm22' AND 'm28'")


@pytest.mark.parametrize('initial_stage',[None,'B1','B2','B3'])
def test_transactional_failure_restores_views_context_and_builds(finance_db,tmp_path,initial_stage):
    if initial_stage is not None: deploy_metrics(finance_db,stage=initial_stage)
    before=metrics_snapshot(finance_db)
    sql_dir=tmp_path/'bad';copytree(SQL_DIR,sql_dir)
    revenue=sql_dir/'M16.sql'
    revenue.write_text(revenue.read_text(encoding='utf-8').replace('-sum(', '-2*sum('),encoding='utf-8')
    (sql_dir/'M21.sql').write_text('SELECT * FROM dw.missing_finance_table',encoding='utf-8')
    with pytest.raises(duckdb.Error): deploy_metrics(finance_db,stage='B3',sql_dir=sql_dir,report_date='2026-10-01')
    assert metrics_snapshot(finance_db)==before


@pytest.mark.parametrize('sql',['DELETE FROM dw.fact_invoice','SELECT 1; SELECT 2','SELECT FROM'])
def test_invalid_finance_sql_cannot_modify_sources_or_deployment(finance_db,tmp_path,sql):
    deploy_metrics(finance_db,stage='B3');before=metrics_snapshot(finance_db)
    with duckdb.connect(str(finance_db)) as c: upstream=data_fingerprint(c)
    sql_dir=tmp_path/'invalid';copytree(SQL_DIR,sql_dir)
    (sql_dir/'M21.sql').write_text(sql,encoding='utf-8')
    with pytest.raises((MetricDeploymentError,duckdb.Error)):
        deploy_metrics(finance_db,stage='B3',sql_dir=sql_dir)
    assert metrics_snapshot(finance_db)==before
    with duckdb.connect(str(finance_db)) as c: assert data_fingerprint(c)==upstream


def test_upgrade_preserves_all_b1_b2_values_and_repeatability(finance_db):
    deploy_metrics(finance_db,stage='B2')
    before={i:fetch(finance_db,f'SELECT * FROM metrics.m{i:02} ORDER BY ALL') for i in range(1,16)}
    with duckdb.connect(str(finance_db)) as c: upstream=data_fingerprint(c)
    first=deploy_metrics(finance_db,stage='B3'); snapshot=metrics_snapshot(finance_db)
    assert first==deploy_metrics(finance_db,stage='B3') and snapshot==metrics_snapshot(finance_db)
    assert before=={i:fetch(finance_db,f'SELECT * FROM metrics.m{i:02} ORDER BY ALL') for i in before}
    with duckdb.connect(str(finance_db)) as c: assert upstream==data_fingerprint(c)
    with pytest.raises(MetricDeploymentError): deploy_metrics(finance_db,stage='B2')
    assert snapshot==metrics_snapshot(finance_db)


@pytest.mark.parametrize('change',[
    "INSERT INTO dw.fact_invoice SELECT * FROM dw.fact_invoice WHERE invoice_id='recent'",
    "INSERT INTO dw.fact_invoice_payment SELECT * FROM dw.fact_invoice_payment WHERE payment_id='P1'",
    "INSERT INTO dw.fact_ledger SELECT * FROM dw.fact_ledger WHERE line_id='0'",
    "INSERT INTO dw.dim_account SELECT * FROM dw.dim_account WHERE account_code='4001'",
    "UPDATE dw.fact_invoice SET client_id='unknown' WHERE invoice_id='recent'",
    "UPDATE dw.fact_invoice_payment SET invoice_id='unknown' WHERE payment_id='P1'",
    "UPDATE dw.fact_ledger SET posting_period='2024-02' WHERE line_id='0'",
    "UPDATE dw.fact_ledger SET signed_amount_debit_positive=1 WHERE line_id='0'",
    "UPDATE dw.dim_account SET account_type='ASSET' WHERE account_code='4001'",
    "UPDATE dw.fact_ledger SET account_code='4000' WHERE line_id='0'",
    "DROP TABLE dw.fact_invoice_payment"])
def test_unsafe_identity_relationship_and_mapping_rejected(finance_db,change):
    with duckdb.connect(str(finance_db)) as c: c.execute(change)
    with pytest.raises(MetricInputError): deploy_metrics(finance_db,stage='B3')
    assert fetch(finance_db,"SELECT count(*) FROM information_schema.tables WHERE table_schema='metrics'")==[(0,)]


@pytest.mark.parametrize('mid',B3_IDS)
def test_changed_official_finance_formula_requires_review(dictionary_project,mid):
    source,workbook=dictionary_project
    edit_csv(source,lambda rows: rows[int(mid[1:])-1].__setitem__('formula','Unapproved replacement'))
    book=load_workbook(workbook)
    book['metric_dictionary'].cell(int(mid[1:])+1,HEADER.index('formula')+1,'Unapproved replacement')
    book.save(workbook);book.close()
    with pytest.raises(MetricDefinitionError,match='Unreviewed B3'): load_metric_dictionary(source,workbook)


def test_snapshot_definition_drift_requires_review(finance_db,tmp_path):
    source=tmp_path/'csv';copytree(MAIN_DATABASE.parents[1]/'03_Data/csv',source)
    path=source/'data_dictionary.csv'
    path.write_text(path.read_text(encoding='utf-8').replace('30 Sep 2026','31 Oct 2026'),encoding='utf-8')
    with pytest.raises(MetricInputError,match='snapshot'): deploy_metrics(finance_db,stage='B3',source_dir=source,workbook=MAIN_DATABASE.parents[1]/'03_Data/PulseIQ_Dataset.xlsx')


@pytest.mark.parametrize('report_date',['not-a-date','2026-02-30',123])
def test_invalid_report_date_rolls_back(finance_db,report_date):
    deploy_metrics(finance_db,stage='B3');before=metrics_snapshot(finance_db)
    with pytest.raises((ValueError,MetricInputError)): deploy_metrics(finance_db,stage='B3',report_date=report_date)
    assert metrics_snapshot(finance_db)==before


@pytest.fixture(scope='session')
def official_b3_copy(tmp_path_factory):
    database=tmp_path_factory.mktemp('pq04-b3-official')/'copy.duckdb'
    copyfile(MAIN_DATABASE,database)
    return database,verify_metrics(database,stage='B3')


def test_official_financial_verification_preserves_known_source_facts(official_b3_copy):
    database,r=official_b3_copy
    assert r['engineering_verification_passed'],r
    assert r['deployment']['governance']['full_quality_gate']=='BLOCK'
    assert all(v['matches'] for v in r['independent_comparisons'].values())
    assert fetch(database,"SELECT count(*),count(*) FILTER(WHERE carried_in_from_prior_period='Y'),count(*) FILTER(WHERE balance_due=-100) FROM dw.fact_invoice")==[(743,51,1)]
    assert fetch(database,'SELECT count(*) FROM (SELECT invoice_id FROM dw.fact_invoice_payment GROUP BY 1 HAVING count(*)>1)')==[(32,)]
    assert fetch(database,'SELECT value,candidate_value,candidate_status,carried_in_rows FROM metrics.m20')==[(None,None,'INVALID_SOURCE',51)]
    assert fetch(database,"SELECT count(*) FROM metrics.m21 WHERE calculation_status='INVALID_SOURCE' AND value IS NULL")==[(1,)]
    assert len(r['deployment']['payroll_reconciliation']['ledger_mismatches'])==5
