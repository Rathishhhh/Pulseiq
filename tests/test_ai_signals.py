"""PQ-14 arithmetic, adversarial feeds, protected groups and authenticated UI."""
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal as D
import json
from pathlib import Path
import pytest
from src.ai_signals_metrics import anomaly_groups, validate_anomalies, validate_forecasts, comparison, number
from src.ai_signals_reporting import CompanyAISignalsService
from src.ai_signals_charts import anomaly_chart, forecast_chart
from src.metric_governance import Denied
from test_attrition import clone_company


def forecast(month=1, **changes):
    return dict(forecast_id=f'FC-{month}',metric='headcount_end',department_id='ALL',
                forecast_month=date(2026,month,1),forecast_value=D(112),lower_80=D(90),upper_80=D(120),
                model_version='test',trained_through='2025-12',method='fixture') | changes


def anomaly(i, **changes):
    return dict(result_id=f'A{i}',source_dataset='payroll_monthly_features',record_id=f'R{i}',
                employee_id=f'E{i}',period=date(2026,1,1),flagged='Y',reason_code='TYPE_A',
                money_at_risk=D(100),model_version='fixture',scored_at=datetime(2026,2,1,tzinfo=timezone.utc)) | changes


def test_three_known_periods_and_zero_actual_arithmetic():
    f = [forecast(1),forecast(2,forecast_value=D(90),lower_80=D(80),upper_80=D(95)),forecast(3,forecast_value=D(0),lower_80=D(0),upper_80=D(10))]
    rows,p = comparison(f,{date(2026,1,1):D(100),date(2026,2,1):D(100),date(2026,3,1):D(0)},date(2026,3,1))
    assert [(r['signed_error'],r['absolute_error'],r['ape']) for r in rows] == [(D(12),D(12),D(12)),(D(-10),D(10),D(10)),(D(0),D(0),None)]
    assert p['paired']==3 and p['percentage_pairs']==2 and p['mape']==11 and p['mae']==D(22)/3
    assert rows[-1]['status']=='ZERO_ACTUAL_PERCENT_UNDEFINED'
    assert p['coverage']==D(200)/3 and p['latest']==date(2026,3,1)


def test_missing_and_future_actual_are_not_zero_or_leaked():
    rows,p = comparison([forecast(1),forecast(2)],{date(2026,2,1):100},date(2026,1,1))
    assert [r['status'] for r in rows]==['MISSING_OR_RESTRICTED_ACTUAL','AWAITING_ACTUAL']
    assert all(r['actual'] is r['ape'] is r['signed_error'] is None for r in rows)
    assert p['paired']==0 and p['mae'] is p['mape'] is None


@pytest.mark.parametrize('bounds',[(None,None),(D(90),None),(None,D(120))])
def test_missing_bounds_keep_point_and_omit_band(bounds):
    rows,p = comparison([forecast(lower_80=bounds[0],upper_80=bounds[1])],{date(2026,1,1):100},date(2026,1,1))
    assert rows[0]['interval_status']=='MISSING_BOUNDS' and rows[0]['ape']==12
    assert p['coverage'] is None


@pytest.mark.parametrize('changes',[
    {'forecast_value':None},{'forecast_value':-1},{'forecast_month':None},
    {'forecast_month':date(2026,1,2)},{'metric':'payroll'},{'model_version':''},
    {'trained_through':'2026-13'},{'trained_through':'0000-12'},
    {'trained_through':'2026-01'},{'lower_80':D(113)},{'upper_80':D(111)},
    {'lower_80':D('NaN')},{'forecast_value':D('Infinity')},
])
def test_invalid_forecasts_fail_closed(changes):
    with pytest.raises(Denied): validate_forecasts([forecast(**changes)])


def test_duplicate_series_and_identifiers_are_never_counted_twice():
    with pytest.raises(Denied,match='DUPLICATE_FORECAST_GRAIN'):
        validate_forecasts([forecast(),forecast(forecast_id='other')])
    with pytest.raises(Denied,match='FORECAST_IDENTITY'):
        validate_forecasts([forecast(),forecast(2,forecast_id='FC-1')])


@pytest.mark.parametrize('changes',[{'metric':'attrition_rate_monthly_pct'},{'model_version':'v2'},{'trained_through':'2025-11'},{'department_id':'D01'}])
def test_versions_metrics_and_scopes_cannot_be_averaged(changes):
    f=[forecast(),forecast(2,**changes)]
    validate_forecasts(f)
    with pytest.raises(Denied,match='MIXED_FORECAST_SERIES'): comparison(f,{},date(2026,1,1))


def test_empty_source_and_comparison():
    assert anomaly_groups([])==([],dict(input_rows=0,selected_run_rows=0,superseded_rows=0,restricted_sources=0))
    rows,p=comparison([],{},date(2026,1,1)); assert rows==[] and p['paired']==0


def test_fixed_partition_pools_small_categories_and_numeric_sort():
    records=[anomaly(i) for i in range(5)] + [anomaly(i,reason_code='SMALL',money_at_risk=D(10)) for i in range(5,9)]
    records += [anomaly(9,reason_code='TINY',money_at_risk=D(10))]
    out,_=anomaly_groups(records)
    assert [r['exposure'] for r in out]==[D(500),D(50)] and sum(r['count'] for r in out)==10
    assert out[1]['label']=='Other payroll flags (protected group)' and 'SMALL' not in str(out)
    assert all('employee_id' not in r and 'record_id' not in r for r in out)
    chart=anomaly_chart(out)
    assert list(chart.data[0].x)==[500.,50.] and chart.layout.yaxis.autorange=='reversed'


def test_unsafe_complement_borrows_whole_safe_category():
    records=[anomaly(i) for i in range(5)]+[anomaly(5,reason_code='SMALL')]
    out,_=anomaly_groups(records)
    assert len(out)==1 and out[0]['count']==6 and out[0]['label'].startswith('Other')


def test_four_people_and_repeated_person_do_not_meet_minimum():
    for records in ([anomaly(i) for i in range(4)], [anomaly(i,employee_id='ONE') for i in range(10)]):
        out,audit=anomaly_groups(records); assert out==[] and audit['restricted_sources']==1


def test_unpriced_attendance_is_not_zero_and_nonflags_excluded():
    records=[anomaly(i,source_dataset='attendance_monthly_features',money_at_risk=None) for i in range(5)]
    records.append(anomaly(6,source_dataset='attendance_monthly_features',money_at_risk=None,flagged='N'))
    out,_=anomaly_groups(records);assert out[0]['exposure'] is None and out[0]['count']==5


def test_latest_snapshot_selection_and_tied_model_rejection():
    older=[anomaly(i) for i in range(5)]
    newer=[anomaly(i+10,employee_id=f'E{i}',record_id=f'R{i}',scored_at=datetime(2026,2,2,tzinfo=timezone.utc)) for i in range(5)]
    out,audit=anomaly_groups(older+newer)
    assert sum(r['count'] for r in out)==5 and audit['superseded_rows']==5
    newer[-1]['model_version']='other'
    with pytest.raises(Denied,match='AMBIGUOUS_ANOMALY_RUN'): anomaly_groups(newer)


@pytest.mark.parametrize('changes',[{'money_at_risk':None},{'money_at_risk':-1},{'period':None},{'flagged':'maybe'},{'scored_at':None}])
def test_invalid_anomalies_not_silently_dropped(changes):
    with pytest.raises(Denied): validate_anomalies([anomaly(1,**changes)])


def test_duplicate_anomaly_event_and_id_rejected():
    with pytest.raises(Denied,match='SCORING_EVENT'): anomaly_groups([anomaly(1),anomaly(1,result_id='OTHER')])
    with pytest.raises(Denied,match='ANOMALY_IDENTITY'): anomaly_groups([anomaly(1),anomaly(1)])


@pytest.fixture(scope='module')
def company(tmp_path_factory):
    a,c=clone_company(tmp_path_factory.mktemp('pq14-company'))
    s=CompanyAISignalsService(a)
    return a,c,s,s.query(c)


def test_real_default_uses_historical_anomalies_and_future_forecasts(company):
    _,_,_,p=company
    assert p['flagged']==405 and p['exposure']==D('31421239.07') and p['unpriced']==221
    assert len(p['errors'])==6 and p['performance']['paired']==0
    assert all(r['status']=='AWAITING_ACTUAL' for r in p['errors'])
    assert p['actuals'][-1]['value']==441 and p['current_anomalies']==0 and p['current_risk']==0
    assert p['global_gate']=='BLOCK' and 'GROSS_BELOW_EXPECTED' not in str(p)
    fig=forecast_chart(p)
    assert fig.data[1].fill=='tonexty' and fig.data[-1].name=='Forecast · model'


def test_service_filters_and_empty_categories(company):
    _,caller,s,p=company
    key=p['anomalies'][0]['key'];one=s.query(caller,categories=[key])
    assert one['exposure']==p['anomalies'][0]['exposure'] and one['errors']==p['errors']
    empty=s.query(caller,categories=[])
    assert empty['anomalies']==[] and empty['flagged']==0 and empty['errors']==p['errors']
    future=s.query(caller,start=date(2026,12,1),end=date(2027,1,1))
    assert len(future['errors'])==2 and future['actuals']==[] and future['anomalies']==p['anomalies']


@pytest.mark.parametrize('kwargs',[{'metric':'payroll'},{'scope':'D00'},{'categories':['SMALL']},
    {'start':date(2028,1,1)},{'start':date(2027,1,1),'end':date(2026,1,1)},
    {'version':('unknown','2026-09')}])
def test_service_rejects_unapproved_filters(company,kwargs):
    _,c,s,_=company
    with pytest.raises(Denied):s.query(c,**kwargs)


def test_authentication_required(company):
    _,_,s,_=company
    with pytest.raises(Denied,match='UNAUTHENTICATED'):s.query(object())
    with pytest.raises(Denied,match='HOST_COMPANY_AUTHORITY_REQUIRED'):CompanyAISignalsService(object())


def test_no_raw_or_warehouse_bypass_in_service_or_ui():
    for path in ('src/ai_signals_reporting.py','pages/11_AI_signals.py'):
        text=Path(path).read_text(encoding='utf-8')
        assert 'raw.' not in text and 'dw.' not in text


def test_actual_streamlit_page(monkeypatch,company):
    from streamlit.testing.v1 import AppTest
    import src.workforce_runtime as runtime
    a,c,_,_=company
    monkeypatch.setattr(runtime,'company_resource',lambda:a)
    monkeypatch.setattr(runtime,'local_owner_session',lambda authority:c)
    app=AppTest.from_file(str(Path('app.py').resolve()),default_timeout=180).run()
    app.switch_page('pages/11_AI_signals.py').run()
    assert not app.exception
    assert [m.value for m in app.metric]==['405','INR 31,421,239.07']
    assert sum(x.value=='AI-generated, for human review' for x in app.caption)==2
    app.multiselect[0].set_value([]).run()
    assert not app.exception and app.metric[0].value=='0'
