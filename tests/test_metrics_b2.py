"""B2 payroll/attendance fixtures and upgrade tests; B1 tests stay unchanged."""

from decimal import Decimal
import json
from shutil import copyfile, copytree

import duckdb
import pytest

from test_metrics import history_db, fetch, metrics_snapshot
from src.dq import data_fingerprint
from src.metric_catalog import B2_IDS, METRIC_IDS, STAGE_METRICS
from src.metric_inputs import MetricInputError
from src.metrics import MAIN_DATABASE, SQL_DIR, MetricReleaseBlocked, deploy_metrics, query_metric
from src.verify_metrics import verify_metrics
from src.warehouse import publish_reporting_views


@pytest.fixture
def payroll_db(history_db):
    with duckdb.connect(str(history_db)) as c:
        c.execute("ALTER TABLE dw.dim_employee ADD COLUMN role_id VARCHAR DEFAULT 'R'")
        c.execute('''CREATE TABLE dw.fact_payroll(payroll_item_id VARCHAR,run_id VARCHAR,employee_id VARCHAR,
            employee_key BIGINT,department_id VARCHAR,role_id VARCHAR,date_key BIGINT,period_end_date DATE,
            gross_pay DECIMAL(38,4),net_pay DECIMAL(38,4),employer_cost DECIMAL(38,4),
            overtime_pay DECIMAL(38,4),variable_pay DECIMAL(38,4),lop_days DECIMAL(38,1),_wh_reference_status VARCHAR)''')
        # New item ID P2 is an intentional business duplicate. P3 is a separate
        # legitimate run for E1. E3 is zero-pay and UNKNOWN is unattributed.
        rows = [
            ('P1','JAN','E1',1,'A','R',20240131,'2024-01-31','100.10','90.05','110.10','10','20','1','RESOLVED'),
            ('P2','JAN','E1',1,'A','R',20240131,'2024-01-31','100.10','90.05','110.10','10','20','1','RESOLVED'),
            ('P3','JAN-EXTRA','E1',1,'A','R',20240131,'2024-01-31','50.20','40.10','60.20','0','5','.5','RESOLVED'),
            ('P4','JAN','E2',3,'A','R',20240131,'2024-01-31','1000.11','900.10','1100.11','0','0','0','RESOLVED'),
            ('P5','JAN','E3',4,'A','R',20240131,'2024-01-31','0','0','0','0','0','0','RESOLVED'),
            ('P6','JAN','UNKNOWN',-1,'A','R',20240131,'2024-01-31','10.25','8.25','12.25','1','2','.5','UNRESOLVED_EXPLAINED'),
            ('P7','FEB','E1',2,'B','R',20240229,'2024-02-29','300.30','250.25','330.30','30','60','1.5','RESOLVED'),
            ('P8','FEB','E5',6,'B','R',20240229,'2024-02-29','700.70','600.60','770.70','0','0','0','RESOLVED'),
            ('P9','MAR','E6',7,'A','R',20240331,'2024-03-31','0','0','0','0','0','0','RESOLVED'),
        ]
        c.executemany('INSERT INTO dw.fact_payroll VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', rows)
        publish_reporting_views(c)
        c.execute('''CREATE TABLE dw.fact_attendance_monthly(attendance_fact_id VARCHAR,employee_id VARCHAR,
            employee_key BIGINT,department_id VARCHAR,date_key BIGINT,period_end_date DATE,
            present_days DECIMAL(38,1),half_days_unpaid DECIMAL(38,1),scheduled_days DECIMAL(38,1),
            late_arrivals DECIMAL(38,1),_wh_reference_status VARCHAR)''')
        c.executemany('INSERT INTO dw.fact_attendance_monthly VALUES (?,?,?,?,?,?,?,?,?,?,?)', [
            ('A1','E1',1,'A',20240131,'2024-01-31',10,1,20,2,'RESOLVED_WITH_SOURCE_WARNING'),
            ('A2','E2',3,'A',20240131,'2024-01-31',2,0,5,1,'RESOLVED'),
            ('A3','E1',2,'B',20240229,'2024-02-29',12,2,15,3,'RESOLVED'),
            ('A4','E5',6,'B',20240229,'2024-02-29',4,0,10,0,'RESOLVED'),
            ('A5','E6',7,'A',20240331,'2024-03-31',0,0,0,0,'RESOLVED'),
        ])
    return history_db


@pytest.mark.parametrize('mid,expected', [('M07','250.4000'),('M08','220.2000'),('M09','280.4000'),('M15','2.5')])
def test_employee_month_exact_sums_duplicates_and_legitimate_runs(payroll_db, mid, expected):
    deploy_metrics(payroll_db, stage='B2')
    row = fetch(payroll_db, f"SELECT value,attributed_value,unattributed_value,source_rows,business_duplicate_rows,contributor_count FROM metrics.{mid.lower()} WHERE employee_id='E1' AND month_start_date='2024-01-01'")[0]
    assert row == (Decimal(expected),Decimal(expected),Decimal(0),3,2,1)


@pytest.mark.parametrize('mid,expected', [('M07','10.25'),('M08','8.25'),('M09','12.25'),('M15','.5')])
def test_unattributed_records_retained_without_verified_contributors(payroll_db, mid, expected):
    deploy_metrics(payroll_db, stage='B2')
    assert fetch(payroll_db, f"SELECT value,attributed_value,unattributed_value,unattributed_rows,contributor_count FROM metrics.{mid.lower()} WHERE employee_id='UNKNOWN'") == [(Decimal(expected),Decimal(0),Decimal(expected),1,0)]


def test_department_payroll_ratios_literal_zero_pay_cohort_and_full_denominators(payroll_db):
    report=deploy_metrics(payroll_db, stage='B2')
    row=fetch(payroll_db,"SELECT value,numerator,denominator,contributor_count,source_rows,zero_gross_pay_contributors,cohort_policy FROM metrics.m10 WHERE department_id='A' AND month_start_date='2024-01-01'")[0]
    assert row[:6] == (460.17,Decimal('1380.51'),3,3,5,1)
    assert row[6]=='LITERAL_PAYROLL_IDENTITIES_INCLUDING_ZERO_PAY_UNAPPROVED'
    assert report['payroll_reconciliation']['paid_employee_definition']=='PENDING_OWNER_APPROVAL'
    assert fetch(payroll_db,"SELECT value FROM metrics.m11 WHERE department_id='A' AND month_start_date='2024-01-01'")[0][0] == pytest.approx(float(Decimal(20)/Decimal('1380.51')*100))
    assert fetch(payroll_db,"SELECT value FROM metrics.m12 WHERE department_id='A' AND month_start_date='2024-01-01'")[0][0] == pytest.approx(float(Decimal(45)/Decimal('1250.51')*100))


def test_transfer_uses_supplied_surrogate_key_without_fanout(payroll_db):
    deploy_metrics(payroll_db,stage='B2')
    assert fetch(payroll_db,"SELECT department_id,numerator,denominator FROM metrics.m10 WHERE month_start_date='2024-02-01'") == [('B',Decimal('1101.0'),2)]
    assert fetch(payroll_db,"SELECT business_duplicate_rows FROM metrics.m10 WHERE department_id='A' AND month_start_date='2024-01-01'") == [(2,)]


def test_zero_pay_is_in_literal_denominator_and_not_a_zero_denominator(payroll_db):
    deploy_metrics(payroll_db,stage='B2')
    assert fetch(payroll_db,"SELECT value,denominator,calculation_status FROM metrics.m10 WHERE month_start_date='2024-03-01'") == [(0.0,1,'AVAILABLE')]
    for mid in ('M11','M12'):
        assert fetch(payroll_db,f"SELECT value,calculation_status FROM metrics.{mid.lower()} WHERE month_start_date='2024-03-01'") == [(None,'ZERO_DENOMINATOR')]


def test_monetary_precision_beyond_cents_is_not_lost(payroll_db):
    with duckdb.connect(str(payroll_db)) as c:
        c.execute("UPDATE dw.fact_payroll SET gross_pay=100.1001 WHERE payroll_item_id='P1'")
    deploy_metrics(payroll_db,stage='B2')
    assert fetch(payroll_db,"SELECT value FROM metrics.m07 WHERE employee_id='E1' AND month_start_date='2024-01-01'") == [(Decimal('250.4001'),)]


def test_reconciliation_preserves_decimal_values_beyond_default_python_precision(payroll_db):
    with duckdb.connect(str(payroll_db)) as c:
        c.execute("UPDATE dw.fact_payroll SET gross_pay=1234567890123456789012345678.1234 WHERE payroll_item_id='P1'")
    report=deploy_metrics(payroll_db,stage='B2')
    assert report['payroll_reconciliation']['partition_status']=='EXACT'
    assert fetch(payroll_db,"SELECT value FROM metrics.m07 WHERE employee_id='E1' AND month_start_date='2024-01-01'") == [(Decimal('1234567890123456789012345828.4234'),)]


@pytest.mark.parametrize('mid,field',[('M07','gross_pay'),('M08','net_pay'),('M09','employer_cost'),('M15','lop_days')])
def test_employee_aggregate_null_not_silently_ignored(payroll_db,mid,field):
    with duckdb.connect(str(payroll_db)) as c:
        c.execute(f"UPDATE dw.fact_payroll SET {field}=NULL WHERE payroll_item_id='P1'")
    report=deploy_metrics(payroll_db,stage='B2')
    assert fetch(payroll_db,f"SELECT value,attributed_value,calculation_status FROM metrics.{mid.lower()} WHERE employee_id='E1' AND month_start_date='2024-01-01'") == [(None,None,'MISSING_INPUT')]
    assert report['payroll_reconciliation']['partition_status']=='MISSING_INPUT'


@pytest.mark.parametrize('mid,field',[('M10','employer_cost'),('M11','overtime_pay'),('M11','employer_cost'),('M12','variable_pay'),('M12','gross_pay')])
def test_department_payroll_nulls_block_calculation(payroll_db,mid,field):
    with duckdb.connect(str(payroll_db)) as c:
        c.execute(f"UPDATE dw.fact_payroll SET {field}=NULL WHERE payroll_item_id='P1'")
    deploy_metrics(payroll_db,stage='B2')
    assert fetch(payroll_db,f"SELECT value,calculation_status FROM metrics.{mid.lower()} WHERE department_id='A' AND month_start_date='2024-01-01'") == [(None,'MISSING_INPUT')]


def test_attendance_half_days_weighting_ratio_unit_and_warning_preservation(payroll_db):
    deploy_metrics(payroll_db,stage='B2')
    assert fetch(payroll_db,"SELECT value,numerator,denominator,contributor_count,source_rows,source_warning_rows FROM metrics.m13 WHERE department_id='A' AND month_start_date='2024-01-01'") == [(0.5,Decimal('12.5'),Decimal(25),2,2,1)]
    assert fetch(payroll_db,"SELECT value FROM metrics.m13 WHERE department_id='B'") == [(0.68,)]
    assert fetch(payroll_db,"SELECT value FROM metrics.m14 WHERE department_id='A' AND month_start_date='2024-01-01'") == [(0.25,)]
    assert fetch(payroll_db,"SELECT value FROM metrics.m14 WHERE department_id='B'") == [(0.1875,)]


@pytest.mark.parametrize('field,mids',[('scheduled_days',('M13',)),('half_days_unpaid',('M13',)),('present_days',('M13','M14')),('late_arrivals',('M14',))])
def test_attendance_missing_inputs_are_explicit(payroll_db,field,mids):
    with duckdb.connect(str(payroll_db)) as c:
        c.execute(f"UPDATE dw.fact_attendance_monthly SET {field}=NULL WHERE attendance_fact_id='A1'")
    deploy_metrics(payroll_db,stage='B2')
    for mid in mids:
        assert fetch(payroll_db,f"SELECT value,calculation_status FROM metrics.{mid.lower()} WHERE department_id='A' AND month_start_date='2024-01-01'") == [(None,'MISSING_INPUT')]


@pytest.mark.parametrize('mid',['M13','M14'])
def test_attendance_zero_denominators(payroll_db,mid):
    deploy_metrics(payroll_db,stage='B2')
    assert fetch(payroll_db,f"SELECT value,calculation_status FROM metrics.{mid.lower()} WHERE month_start_date='2024-03-01'") == [(None,'ZERO_DENOMINATOR')]


def test_reconciliation_preserves_every_record_and_exact_cohort_amounts(payroll_db):
    r=deploy_metrics(payroll_db,stage='B2')['payroll_reconciliation']
    assert r['partition_status']=='EXACT' and r['business_duplicate_groups']==1 and r['business_duplicate_rows']==2
    assert [v['rows'] for v in r['cohorts'].values()]==[9,8,1]
    for field in r['cohorts']['payroll_all_recorded']['totals']:
        all_value=Decimal(r['cohorts']['payroll_all_recorded']['totals'][field])
        attributed=Decimal(r['cohorts']['payroll_employee_attributed']['totals'][field])
        residual=Decimal(r['cohorts']['payroll_unattributed']['totals'][field])
        assert all_value==attributed+residual
    assert r['zero_gross_rows']==2 and r['zero_employer_cost_rows']==2


@pytest.mark.parametrize('change',[
    "CREATE OR REPLACE VIEW dw.payroll_employee_attributed AS SELECT * FROM dw.payroll_all_recorded",
    "CREATE OR REPLACE VIEW dw.payroll_all_recorded AS SELECT * FROM dw.payroll_all_recorded UNION ALL SELECT * FROM dw.payroll_all_recorded",
    "UPDATE dw.fact_attendance_monthly SET employee_key=2 WHERE attendance_fact_id='A1'",
    "INSERT INTO dw.fact_payroll SELECT * FROM dw.fact_payroll WHERE payroll_item_id='P1'",
])
def test_unsafe_projection_or_reference_rejected(payroll_db,change):
    with duckdb.connect(str(payroll_db)) as c:
        if 'FROM dw.payroll_all_recorded UNION' in change:
            # Materialize only in this disposable fixture to avoid a self-reference.
            c.execute('CREATE TABLE duplicate_projection AS SELECT * FROM dw.payroll_all_recorded')
            change='CREATE OR REPLACE VIEW dw.payroll_all_recorded AS SELECT * FROM duplicate_projection UNION ALL SELECT * FROM duplicate_projection'
        c.execute(change)
    with pytest.raises(MetricInputError):
        deploy_metrics(payroll_db,stage='B2')


def test_b1_upgrade_migrates_catalog_without_changing_b1_results(payroll_db):
    deploy_metrics(payroll_db)
    before={mid:fetch(payroll_db,f'SELECT * FROM metrics.{mid.lower()} ORDER BY ALL') for mid in STAGE_METRICS['B1']}
    with duckdb.connect(str(payroll_db)) as c:
        c.execute('DROP VIEW metrics.metric_catalog')
        c.execute('ALTER TABLE metrics.metric_metadata DROP COLUMN policy_json')
        c.execute('ALTER TABLE metrics.metric_metadata DROP COLUMN implementation_stage')
        c.execute('CREATE VIEW metrics.metric_catalog AS SELECT * FROM metrics.metric_metadata')
    first=deploy_metrics(payroll_db,stage='B2');snapshot=metrics_snapshot(payroll_db)
    assert deploy_metrics(payroll_db,stage='B2')==first
    assert metrics_snapshot(payroll_db)==snapshot
    assert before=={mid:fetch(payroll_db,f'SELECT * FROM metrics.{mid.lower()} ORDER BY ALL') for mid in STAGE_METRICS['B1']}


def test_catalog_fifteen_views_policies_and_remaining_thirteen(payroll_db):
    deploy_metrics(payroll_db,stage='B2')
    rows=fetch(payroll_db,'SELECT metric_id,implementation_status,release_status,view_name,policy_json FROM metrics.metric_catalog ORDER BY metric_id')
    assert [r[0] for r in rows]==list(METRIC_IDS)
    assert all(r[1:3]==('IMPLEMENTED','BLOCKED_B2') for r in rows[:15])
    assert all(r[1:]==('NOT_IMPLEMENTED','NOT_IMPLEMENTED',None,None) for r in rows[15:])
    assert {r[0] for r in fetch(payroll_db,"SELECT view_name FROM duckdb_views() WHERE schema_name='metrics'")} == {'metric_catalog',*(mid.lower() for mid in STAGE_METRICS['B2'])}
    assert all(json.loads(r[4])['minimum_subjects']==5 for r in rows[6:15])
    assert json.loads(rows[9][4])['cohort_approval']=='PAID_EMPLOYEE_DEFINITION_PENDING'


def test_b2_failure_rolls_back_new_views_and_catalog(payroll_db,tmp_path):
    deploy_metrics(payroll_db)
    before=metrics_snapshot(payroll_db)
    sql_dir=tmp_path/'bad-sql';copytree(SQL_DIR,sql_dir)
    (sql_dir/'M15.sql').write_text('SELECT * FROM dw.missing_b2_table',encoding='utf-8')
    with pytest.raises(duckdb.Error):
        deploy_metrics(payroll_db,stage='B2',sql_dir=sql_dir)
    assert metrics_snapshot(payroll_db)==before


def test_empty_payroll_attendance_do_not_fabricate_results(payroll_db):
    with duckdb.connect(str(payroll_db)) as c:
        c.execute('DELETE FROM dw.fact_payroll');c.execute('DELETE FROM dw.fact_attendance_monthly')
    report=deploy_metrics(payroll_db,stage='B2')
    assert all(report['availability'][mid]=='NO_DATA' for mid in B2_IDS)
    assert report['payroll_reconciliation']['partition_status']=='EXACT'


@pytest.mark.parametrize('mid',B2_IDS)
def test_reporting_cannot_release_employee_or_department_results(payroll_db,mid):
    with pytest.raises(MetricReleaseBlocked):
        query_metric(payroll_db,mid,group_by=('employee_id',),filters={'employee_id':'E1'})


def test_independent_b2_calculations_including_components(payroll_db):
    report=verify_metrics(payroll_db,stage='B2')
    assert report['engineering_verification_passed'] and all(report['checks'].values()), report
    assert all(x['matches'] and x.get('component_mismatches',0)==0 for x in report['independent_comparisons'].values())


def test_duplicate_warning_survives_attribution_partition(payroll_db):
    with duckdb.connect(str(payroll_db)) as c:
        c.execute("UPDATE dw.fact_payroll SET employee_id='E2' WHERE payroll_item_id='P6'")
    report=verify_metrics(payroll_db,stage='B2')
    assert report['engineering_verification_passed'], report
    for mid in ('M10','M11','M12'):
        assert fetch(payroll_db,f"SELECT business_duplicate_rows FROM metrics.{mid.lower()} WHERE department_id='A' AND month_start_date='2024-01-01'") == [(3,)]


@pytest.fixture(scope='session')
def official_b2_copy(tmp_path_factory):
    database=tmp_path_factory.mktemp('pq04-b2-official')/'copy.duckdb'
    copyfile(MAIN_DATABASE,database)
    report=deploy_metrics(database,stage='B2')
    return database,report


def test_official_b2_preserves_snapshot_cohorts_and_quality(official_b2_copy):
    database,report=official_b2_copy
    assert report['governance']['full_quality_gate']=='BLOCK'
    assert report['release_status']=='BLOCKED_B2'
    r=report['payroll_reconciliation']
    assert [v['rows'] for v in r['cohorts'].values()]==[7344,7342,2]
    assert r['partition_status']=='EXACT' and r['business_duplicate_groups']==2
    assert len(r['ledger_mismatches'])==5
    assert r['zero_gross_rows']==0 and r['zero_employer_cost_rows']==0
    assert fetch(database,'SELECT sum(value),sum(attributed_value),sum(unattributed_value) FROM metrics.m09') == [(Decimal('861997359.88'),Decimal('861803017.46'),Decimal('194342.42'))]
    with duckdb.connect(str(database),read_only=True) as c:
        assert data_fingerprint(c)==report['upstream_fingerprint']
