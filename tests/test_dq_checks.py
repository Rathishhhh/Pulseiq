"""Every official query is exercised with synthetic valid, invalid and missing inputs."""

from datetime import datetime, timezone

import duckdb
import pytest

from src.dq import CHECK_IDS, DEPENDENCIES, FIELDS, Unavailable, evaluate_check
from src.dq_catalog import load_catalog
from src.dq_privacy import PrivacyError, private_metric


EVALUATION = datetime(2026,10,1,tzinfo=timezone.utc)
CONTEXT = dict(batch_date='2026-09-30',evaluation_at=EVALUATION,load_at=EVALUATION)


def put(con, table, rows):
    columns = list(rows[0])
    con.executemany(f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
                    [[r[c] for c in columns] for r in rows])


@pytest.fixture
def dq_con():
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'")
    con.execute('CREATE SCHEMA raw; CREATE SCHEMA dw; CREATE SCHEMA audit')
    for table,fields in FIELDS.items():
        con.execute(f"CREATE TABLE raw.{table} ({','.join(c+' VARCHAR' for c in fields)})")
    records = {
        'dim_employee': [dict(employee_key='1',employee_id='E1',is_current='Y',exit_date=None,
                              valid_from='2020-01-01',valid_to='9999-12-31')],
        'fact_payroll': [dict(payroll_item_id='P1',employee_id='E1',run_id='PR-2026-09',
                              period_end_date='2026-09-30',employer_cost='100',lop_days='1')],
        'fact_ledger': [dict(line_id='L1',entry_id='J1',posting_period='2026-09',account_code='5001',debit='100',credit='0'),
                        dict(line_id='L2',entry_id='J1',posting_period='2026-09',account_code='1100',debit='0',credit='100')],
        'fact_attendance_monthly': [dict(attendance_fact_id='A1',employee_id='E1',period_end_date='2026-09-30',
                                        unpaid_absence_days='1',half_days_unpaid='0')],
        'fact_invoice': [dict(invoice_id='I1',amount_paid='100',total_amount='100',balance_due='0')],
        'fact_expense': [dict(expense_id='X1',amount_excl_gst='90',gst_amount='10',total_amount='100')],
        'fact_task': [dict(task_id='T1',assignee_employee_id='E1',status='Done',started_date='2026-09-01',completed_date='2026-09-02')],
        'fact_leave': [dict(leave_request_id='LR1',employee_id='E1',start_date='2026-09-01',end_date='2026-09-02')],
        'fact_attrition_risk': [dict(prediction_id='AR1',employee_id='E1',as_of_date='2026-09-30')],
        'fact_anomaly': [dict(result_id='AN1',employee_id='E1',scored_at='2026-10-01T00:00:00Z')],
    }
    for table,rows in records.items():
        put(con,'raw.'+table,rows)
    con.execute('CREATE TABLE audit.pipeline_runs(run_id VARCHAR,status VARCHAR,finished_at TIMESTAMPTZ)')
    con.execute("INSERT INTO audit.pipeline_runs VALUES ('r1','SUCCESS_WITH_WARNINGS','2026-10-01T00:00:00Z')")
    con.execute('CREATE TABLE raw.metric_dictionary(metric_id VARCHAR,minimum_group_size VARCHAR)')
    con.execute("INSERT INTO raw.metric_dictionary VALUES ('M09','5'),('M22','5 tasks')")
    con.execute('''CREATE TABLE dw.payroll_employee_attributed AS
        SELECT 'E'||i AS _wh_attributed_employee_id,'D1' AS _wh_attributed_department_id,
               DATE '2026-09-30' AS period_end_date,100::DECIMAL(20,2) AS employer_cost
        FROM range(1,6) t(i)''')
    con.execute('''CREATE TABLE dw.fact_task AS SELECT 'T'||i AS task_id,'TEAM' AS team_id,
        'SPRINT' AS sprint_id,'Done' AS status FROM range(1,6) t(i)''')
    yield con
    con.close()


def check(con, check_id, **context):
    return evaluate_check(con,check_id,**(CONTEXT|context))[0]


def test_official_registry_metadata_and_sql_files():
    rows = load_catalog()
    assert tuple(r['check_id'] for r in rows)==CHECK_IDS
    assert rows[0]['tolerance']=='0.01 INR'
    assert rows[-1]['tolerance']=='n/a' and rows[-1]['catalog_tolerance_csv']==''
    assert all(r['owner'] and r['fix_guidance'] and r['logic_sql_or_rule'] for r in rows)


@pytest.mark.parametrize('check_id',CHECK_IDS)
def test_every_check_valid(dq_con,check_id):
    assert check(dq_con,check_id)==[]


BAD = {
    'DQ-C01': "UPDATE raw.fact_payroll SET employer_cost='101'",
    'DQ-C02': "UPDATE raw.fact_ledger SET credit='99' WHERE line_id='L2'",
    'DQ-C03': 'INSERT INTO raw.fact_payroll SELECT * FROM raw.fact_payroll',
    'DQ-C04': "UPDATE raw.fact_leave SET employee_id='MISSING'",
    'DQ-C05': "UPDATE raw.dim_employee SET exit_date='2026-08-31'",
    'DQ-C06': "UPDATE raw.fact_payroll SET lop_days='0'",
    'DQ-C07': "UPDATE raw.fact_invoice SET amount_paid='101'",
    'DQ-C08': "UPDATE raw.fact_expense SET gst_amount='11'",
    'DQ-C09': "UPDATE raw.fact_task SET completed_date='2026-08-31'",
    'DQ-C10': "UPDATE raw.fact_leave SET end_date='2026-08-31'",
    'DQ-C11': "UPDATE raw.fact_attrition_risk SET as_of_date='2026-09-22'",
    'DQ-C12': "INSERT INTO raw.dim_employee VALUES ('2','E1','N',NULL,'2021-01-01','2022-01-01')",
    'DQ-C13': "UPDATE audit.pipeline_runs SET finished_at='2026-09-29T00:00:00Z'",
    'DQ-C14': "DELETE FROM dw.payroll_employee_attributed WHERE _wh_attributed_employee_id='E5'",
}


@pytest.mark.parametrize('check_id',CHECK_IDS)
def test_every_check_invalid(dq_con,check_id):
    dq_con.execute(BAD[check_id])
    rows = check(dq_con,check_id)
    assert rows and all(r['record_id'] and r['affected_rows']>0 for r in rows)


@pytest.mark.parametrize('check_id',CHECK_IDS)
def test_every_check_missing_dependency_is_not_a_pass(dq_con,check_id):
    table = ('audit.pipeline_runs' if check_id=='DQ-C13' else 'raw.metric_dictionary'
             if check_id=='DQ-C14' else 'raw.'+next(iter(DEPENDENCIES[check_id])))
    dq_con.execute('DROP TABLE '+table)
    with pytest.raises((ValueError,duckdb.Error)):
        check(dq_con,check_id)


@pytest.mark.parametrize('check_id',[c for c in CHECK_IDS if c not in {'DQ-C13','DQ-C14'}])
def test_empty_required_feed_is_unavailable(dq_con,check_id):
    # Clear all named feeds: absence cannot be a successful quality assertion.
    for table in DEPENDENCIES[check_id]:
        dq_con.execute('DELETE FROM raw.'+table)
    with pytest.raises(Unavailable):
        check(dq_con,check_id)


@pytest.mark.parametrize('amount,failed',[('100.01',False),('100.010001',True),('99.99',False),('99.989999',True)])
def test_payroll_ledger_decimal_boundary(dq_con,amount,failed):
    dq_con.execute('UPDATE raw.fact_payroll SET employer_cost=?',[amount])
    assert bool(check(dq_con,'DQ-C01')) is failed


def test_unmatched_months_do_not_disappear(dq_con):
    dq_con.execute("UPDATE raw.fact_payroll SET period_end_date='2026-08-31'")
    assert len(check(dq_con,'DQ-C01'))==2


@pytest.mark.parametrize('amount,failed',[('100.005',False),('100.005001',True)])
def test_journal_tolerance(dq_con,amount,failed):
    dq_con.execute("UPDATE raw.fact_ledger SET debit=? WHERE line_id='L1'",[amount])
    assert bool(check(dq_con,'DQ-C02')) is failed


def test_payroll_item_id_uniqueness_does_not_replace_business_key(dq_con):
    dq_con.execute("INSERT INTO raw.fact_payroll SELECT 'OTHER',employee_id,run_id,period_end_date,employer_cost,lop_days FROM raw.fact_payroll")
    rows = check(dq_con,'DQ-C03')
    assert len(rows)==1 and rows[0]['affected_rows']==2


def test_identity_history_does_not_multiply_orphans(dq_con):
    dq_con.execute("INSERT INTO raw.dim_employee SELECT '2',employee_id,'N',exit_date,valid_from,valid_to FROM raw.dim_employee")
    assert check(dq_con,'DQ-C04')==[]
    dq_con.execute("UPDATE raw.fact_payroll SET employee_id='MISSING'")
    assert len(check(dq_con,'DQ-C04'))==1


@pytest.mark.parametrize('exit_date,failed',[('2026-09-01',False),('2026-08-31',True)])
def test_exit_month_boundary(dq_con,exit_date,failed):
    dq_con.execute('UPDATE raw.dim_employee SET exit_date=?',[exit_date])
    assert bool(check(dq_con,'DQ-C05')) is failed


def test_ambiguous_current_employee_fails_closed(dq_con):
    dq_con.execute("INSERT INTO raw.dim_employee SELECT '2',employee_id,'Y',exit_date,valid_from,valid_to FROM raw.dim_employee")
    with pytest.raises(ValueError,match='ambiguous'):
        check(dq_con,'DQ-C05')


@pytest.mark.parametrize('lop,failed',[('0.5',False),('0.499999',True),('1.5',False),('1.500001',True)])
def test_lop_half_day_tolerance(dq_con,lop,failed):
    dq_con.execute('UPDATE raw.fact_payroll SET lop_days=?',[lop])
    assert bool(check(dq_con,'DQ-C06')) is failed


def test_half_days_and_missing_payroll_are_explicit(dq_con):
    dq_con.execute("UPDATE raw.fact_attendance_monthly SET half_days_unpaid='2'")
    dq_con.execute("UPDATE raw.fact_payroll SET lop_days='2'")
    assert check(dq_con,'DQ-C06')==[]
    dq_con.execute("UPDATE raw.fact_payroll SET employee_id='OTHER'")
    assert check(dq_con,'DQ-C06')[0]['reason']=='MISSING_PAYROLL'
    dq_con.execute("UPDATE raw.fact_payroll SET employee_id='E1'")
    dq_con.execute('INSERT INTO raw.fact_payroll SELECT * FROM raw.fact_payroll')
    assert check(dq_con,'DQ-C06')[0]['reason']=='AMBIGUOUS_MONTH'


@pytest.mark.parametrize('field,value,failed',[
    ('amount_paid','100.01',False),('amount_paid','100.010001',True),
    ('balance_due','-0.01',False),('balance_due','-0.010001',True)])
def test_invoice_tolerance(dq_con,field,value,failed):
    dq_con.execute(f'UPDATE raw.fact_invoice SET {field}=?',[value])
    assert bool(check(dq_con,'DQ-C07')) is failed


@pytest.mark.parametrize('value,failed',[('100.01',False),('100.010001',True),('99.99',False),('99.989999',True)])
def test_expense_tolerance(dq_con,value,failed):
    dq_con.execute('UPDATE raw.fact_expense SET total_amount=?',[value])
    assert bool(check(dq_con,'DQ-C08')) is failed


def test_task_done_missing_and_equal_dates(dq_con):
    dq_con.execute('UPDATE raw.fact_task SET completed_date=started_date')
    assert check(dq_con,'DQ-C09')==[]
    dq_con.execute('UPDATE raw.fact_task SET completed_date=NULL')
    assert len(check(dq_con,'DQ-C09'))==1
    dq_con.execute("UPDATE raw.fact_task SET status='To Do',started_date=NULL")
    assert check(dq_con,'DQ-C09')==[]


def test_leave_equal_dates(dq_con):
    dq_con.execute('UPDATE raw.fact_leave SET end_date=start_date')
    assert check(dq_con,'DQ-C10')==[]


@pytest.mark.parametrize('value,failed',[('2026-09-23',False),('2026-09-22',True),('2026-10-01',True)])
def test_prediction_freshness_explicit_batch(dq_con,value,failed):
    dq_con.execute('UPDATE raw.fact_attrition_risk SET as_of_date=?',[value])
    assert bool(check(dq_con,'DQ-C11')) is failed


@pytest.mark.parametrize('value,failed',[
    ('2026-09-30T00:00:00Z',False),('2026-09-29T23:59:59Z',True),('2026-10-01T00:00:01Z',True)])
def test_scoring_freshness(dq_con,value,failed):
    dq_con.execute('UPDATE raw.fact_anomaly SET scored_at=?',[value])
    assert bool(check(dq_con,'DQ-C11')) is failed


def test_missing_batch_date_is_unavailable(dq_con):
    with pytest.raises(Unavailable):
        check(dq_con,'DQ-C11',batch_date=None)


@pytest.mark.parametrize('start,end,failed',[
    ('2019-01-01','2019-12-31',False),('2019-01-01','2020-01-01',True),
    ('2021-01-01','2022-01-01',True),('2019-01-01','9999-12-31',True)])
def test_interval_boundaries_nested_and_key_order(dq_con,start,end,failed):
    dq_con.execute("INSERT INTO raw.dim_employee VALUES ('2','E1','N',NULL,?,?)",[start,end])
    assert bool(check(dq_con,'DQ-C12')) is failed


def test_invalid_interval_is_dependency_error(dq_con):
    dq_con.execute("UPDATE raw.dim_employee SET valid_to='2019-01-01'")
    with pytest.raises(ValueError):
        check(dq_con,'DQ-C12')


@pytest.mark.parametrize('value,failed',[
    ('2026-09-30T00:00:00Z',False),('2026-09-29T23:59:59Z',True),('2026-10-01T00:00:01Z',True)])
def test_pipeline_freshness_boundary(dq_con,value,failed):
    dq_con.execute('UPDATE audit.pipeline_runs SET finished_at=?',[value])
    assert bool(check(dq_con,'DQ-C13')) is failed


def test_failed_recent_run_and_missing_success(dq_con):
    dq_con.execute(BAD['DQ-C13'])
    dq_con.execute("INSERT INTO audit.pipeline_runs VALUES ('r2','FAILED','2026-10-01T00:00:00Z')")
    assert check(dq_con,'DQ-C13')
    dq_con.execute('DELETE FROM audit.pipeline_runs')
    assert check(dq_con,'DQ-C13')


@pytest.mark.parametrize('size',[4,5,6])
def test_privacy_below_equal_above_and_no_detail(dq_con,size):
    dq_con.execute('DELETE FROM dw.payroll_employee_attributed')
    dq_con.execute('''INSERT INTO dw.payroll_employee_attributed SELECT 'E'||i,'D1',DATE '2026-09-30',100
                      FROM range(1,?) t(i)''',[size+1])
    rows = private_metric(dq_con,'M09',('_wh_attributed_department_id',))
    assert bool(rows)==(size>=5)
    if rows:
        assert set(rows[0])=={'_wh_attributed_department_id','value'}
    assert bool(check(dq_con,'DQ-C14'))==(size<5)


def test_filtering_precedes_threshold(dq_con):
    dq_con.execute("UPDATE dw.payroll_employee_attributed SET period_end_date='2026-08-31' WHERE _wh_attributed_employee_id='E5'")
    assert private_metric(dq_con,'M09')
    assert private_metric(dq_con,'M09',filters={'period_end_date':'2026-09-30'})==[]


def test_tasks_count_tasks_not_people(dq_con):
    assert private_metric(dq_con,'M22')[0]['value']==100
    dq_con.execute("UPDATE raw.metric_dictionary SET minimum_group_size='5' WHERE metric_id='M22'")
    with pytest.raises(PrivacyError):
        private_metric(dq_con,'M22')


@pytest.mark.parametrize('threshold',['',None,'n/a','0','-1','5 employees','5.0','5 tasks; DROP TABLE raw.metric_dictionary'])
def test_invalid_privacy_metadata_fails_closed(dq_con,threshold):
    dq_con.execute("UPDATE raw.metric_dictionary SET minimum_group_size=? WHERE metric_id='M09'",[threshold])
    with pytest.raises(PrivacyError):
        private_metric(dq_con,'M09')


@pytest.mark.parametrize('kwargs',[
    {'metric_id':'M07'}, {'metric_id':'M09','group_by':['employee_id']},
    {'metric_id':'M09','filters':{'employee_id':'E1'}},
    {'metric_id':'M09','group_by':['value; DROP TABLE raw.metric_dictionary']},
])
def test_reporting_interface_rejects_detail_and_sql(dq_con,kwargs):
    with pytest.raises(PrivacyError):
        private_metric(dq_con,**kwargs)


def test_parameterized_filter_and_duplicate_metadata(dq_con):
    assert private_metric(dq_con,'M09',filters={'_wh_attributed_department_id':"D1' OR 1=1 --"})==[]
    dq_con.execute("INSERT INTO raw.metric_dictionary VALUES ('M09','5')")
    with pytest.raises(PrivacyError):
        private_metric(dq_con,'M09')


def test_bad_numeric_input_is_not_silently_ignored(dq_con):
    dq_con.execute("UPDATE raw.fact_expense SET gst_amount='nan'")
    with pytest.raises(ValueError,match='Unparseable'):
        check(dq_con,'DQ-C08')


def test_lowered_threshold_disagrees_with_official_definition(dq_con):
    dq_con.execute("UPDATE raw.metric_dictionary SET minimum_group_size='1' WHERE metric_id='M09'")
    with pytest.raises(PrivacyError,match='official'):
        private_metric(dq_con,'M09')


@pytest.mark.parametrize('blank',['','   '])
def test_nullable_blank_dates_follow_existing_contract_semantics(dq_con,blank):
    dq_con.execute('UPDATE raw.fact_task SET completed_date=?',[blank])
    assert len(check(dq_con,'DQ-C09'))==1
    dq_con.execute('UPDATE raw.dim_employee SET exit_date=?',[blank])
    assert check(dq_con,'DQ-C05')==[]
