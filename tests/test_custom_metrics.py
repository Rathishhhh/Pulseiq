"""Custom view arithmetic, safe missingness and authorized derivation."""
from datetime import date
from decimal import Decimal
import math

import duckdb
import pytest

from src.custom_metrics import deploy, select_ratio, authorized_ratio
from src.company_dashboard import hiring_exit_kpi
from src.metric_governance import Denied


@pytest.fixture
def metric_con():
    with duckdb.connect() as con:
        con.execute('CREATE SCHEMA reporting_metrics')
        for mid in ('m01','m02','m03'):
            con.execute(f'''CREATE TABLE reporting_metrics.{mid}(
                department_id VARCHAR,month_start_date DATE,value BIGINT,calculation_status VARCHAR)''')
        for dept,month,hires,exits in [('D01','2026-01-01',10,5),('D01','2026-02-01',20,0),
                                     ('D02','2026-01-01',8,4),('D02','2026-02-01',2,1)]:
            for mid,value in [('m01',100),('m02',hires),('m03',exits)]:
                con.execute(f'INSERT INTO reporting_metrics.{mid} VALUES (?,?,?,?)',[dept,month,value,'AVAILABLE'])
        deploy(con)
        yield con


def test_sql_view_and_independent_calculator_ratio_of_totals(metric_con):
    row=select_ratio(metric_con,date(2026,1,1),date(2026,2,1),['D01','D02'])
    # Manual input values, independent of view output or its implementation.
    expected=Decimal(10+20+8+2)/Decimal(5+0+4+1)
    assert row['total_hires']==40 and row['total_exits']==10
    assert row['calculation_status']=='AVAILABLE' and row['value']==float(expected)==4
    assert metric_con.execute("SELECT value FROM reporting_custom.hiring_to_exit_ratio WHERE department_id='D01' AND month_start_date='2026-01-01'").fetchone()[0]==2


@pytest.mark.parametrize('departments,start,end,expected',[
    (['D01'],date(2026,1,1),date(2026,2,1),6),
    (['D02'],date(2026,1,1),date(2026,2,1),2),
    (['D01','D02'],date(2026,1,1),date(2026,1,1),2),
])
def test_department_and_date_filters(metric_con,departments,start,end,expected):
    assert select_ratio(metric_con,start,end,departments)['value']==expected


def test_zero_exits_is_not_infinity_or_zero(metric_con):
    row=select_ratio(metric_con,date(2026,2,1),date(2026,2,1),['D01'])
    assert row['value'] is None and row['calculation_status']=='ZERO_EXITS'
    value,text=hiring_exit_kpi(dict(hiring_exit_ratio=authorized_ratio(row,20,0),hires=20,exits=0))
    assert value=='Not defined' and 'No exits' in text


def test_zero_hires_with_positive_exits_is_zero(metric_con):
    metric_con.execute("UPDATE reporting_metrics.m02 SET value=0 WHERE department_id='D01'")
    row=select_ratio(metric_con,date(2026,1,1),date(2026,2,1),['D01'])
    assert row['value']==0 and row['calculation_status']=='AVAILABLE'


@pytest.mark.parametrize('mutation',[
    "UPDATE reporting_metrics.m02 SET value=NULL WHERE month_start_date='2026-01-01'",
    "UPDATE reporting_metrics.m03 SET calculation_status='UNAVAILABLE' WHERE month_start_date='2026-01-01'",
    "DELETE FROM reporting_metrics.m03 WHERE month_start_date='2026-01-01'",
    "DELETE FROM reporting_metrics.m02 WHERE month_start_date='2026-01-01'; DELETE FROM reporting_metrics.m03 WHERE month_start_date='2026-01-01'",
    'UPDATE reporting_metrics.m02 SET value=-1',
])
def test_missing_inputs_never_produce_partial_ratio(metric_con,mutation):
    metric_con.execute(mutation)
    row=select_ratio(metric_con,date(2026,1,1),date(2026,2,1),['D01','D02'])
    assert row['value'] is None and row['calculation_status']=='MISSING_INPUT'


def test_empty_scope_is_missing(metric_con):
    row=select_ratio(metric_con,date(2020,1,1),date(2020,2,1),['D01'])
    assert row['value'] is None and row['calculation_status']=='MISSING_INPUT'


@pytest.mark.parametrize('hires,exits',[(None,10),(40,None),(None,None)])
def test_suppressed_input_never_disclosed_through_ratio(metric_con,hires,exits):
    raw=select_ratio(metric_con,date(2026,1,1),date(2026,2,1),['D01','D02'])
    guarded=authorized_ratio(raw,hires,exits)
    assert guarded==dict(value=None,calculation_status='PRIVACY_SUPPRESSED')
    value,text=hiring_exit_kpi(dict(hiring_exit_ratio=guarded,hires=hires,exits=exits))
    assert value=='Unavailable' and '40' not in text and '10' not in text


def test_mismatched_scope_is_rejected(metric_con):
    row=select_ratio(metric_con,date(2026,1,1),date(2026,2,1),['D01','D02'])
    with pytest.raises(Denied,match='CUSTOM_METRIC_RECONCILIATION_FAILED'):
        authorized_ratio(row,30,5)


def test_default_numerical_explanation_is_dynamic():
    row=dict(value=float(Decimal(80)/Decimal(37)),calculation_status='AVAILABLE')
    value,text=hiring_exit_kpi(dict(hiring_exit_ratio=row,hires=80,exits=37))
    assert value=='2.16' and '80 hires ÷ 37 exits' in text and '2.16 employees were hired' in text
    value,text=hiring_exit_kpi(dict(hiring_exit_ratio=dict(value=3,calculation_status='AVAILABLE'),hires=30,exits=10))
    assert value=='3.00' and '30 hires ÷ 10 exits' in text


def test_missing_value_presentation_does_not_invent_zero():
    value,text=hiring_exit_kpi(dict(hiring_exit_ratio=dict(value=None,calculation_status='MISSING_INPUT')))
    assert value=='Unavailable' and 'missing' in text
