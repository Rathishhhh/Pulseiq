"""Independent PQ-06 calendar/math/privacy tests; never edit project sources."""
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import csv
import json

import duckdb
import pandas as pd
import pytest

from src.attendance_calendar import calendar_context, REGIONAL_LIMITATION
from src.attendance_metrics import (calculate_product, validate_inputs, product_vectors,
                                    prove_product, read_inputs)
from src.attendance_charts import charts, insights, number
from src.attendance_reporting import CompanyAttendanceService
from src.company_reporting import CompanyService, DisclosureLedger
from src.metric_governance import Denied, deny

ROOT=Path(__file__).resolve().parents[1]


def days(first=date(2025,12,1),last=date(2026,5,31),holidays=(date(2026,1,26),date(2026,3,20))):
    result=[]
    while first<=last:
        weekend=first.weekday()>=5;holiday=first in holidays
        result.append(dict(date=first,is_weekend='Y' if weekend else 'N',
            is_holiday='Y' if holiday else 'N',is_working_day='N' if weekend or holiday else 'Y',_wh_date_origin='SOURCE'))
        first+=timedelta(days=1)
    return result


def native(data):
    with duckdb.connect() as con:
        con.execute('CREATE SCHEMA dw')
        con.register('frame',pd.DataFrame(data['attendance']))
        con.execute('CREATE TABLE dw.fact_attendance_monthly AS SELECT * FROM frame')
        for name in ('m13','m14'):
            cur=con.execute((ROOT/'sql/metrics'/f'{name.upper()}.sql').read_text())
            data[name]=[dict(zip([c[0] for c in cur.description],r)) for r in cur.fetchall()]
    return data


@pytest.fixture
def facts():
    data=dict(attendance=[],leave=[],employees=[],departments=[dict(department_id=d,department_name=d) for d in ['A','B']],
        types=[dict(leave_type_code=c,leave_type_name=c) for c in ['CL','SL']],calendar=days())
    for d,n in [('A',0),('B',1)]:
        for i in range(5):
            e=dict(employee_key=n*100+i,employee_id=f'{d}{i}',department_id=d,valid_from=date(2020,1,1),valid_to=date(9999,12,31))
            data['employees'].append(e)
            for m in range(1,5):
                last=(date(2026,m+1,1)-timedelta(days=1))
                data['attendance'].append(dict(attendance_fact_id=f'{d}{i}-{m}',employee_id=e['employee_id'],employee_key=e['employee_key'],
                    department_id=d,date_key=int(last.strftime('%Y%m%d')),period_end_date=last,
                    present_days=Decimal(15+m+n),scheduled_days=Decimal(20+n),half_days_unpaid=Decimal(n),
                    late_arrivals=Decimal(m+n),overtime_hours=Decimal(f'{m+n}.5'),wfh_days=Decimal(3),_wh_reference_status='RESOLVED'))
                for status in ['Approved','Pending','Rejected','Cancelled']:
                    first=date(2026,m,28);end=first+timedelta(days=5)
                    data['leave'].append(dict(leave_request_id=f'{d}{i}-{m}-{status}',employee_id=e['employee_id'],employee_key=e['employee_key'],
                        leave_type_code='CL' if m%2 else 'SL',start_date=first,end_date=end,
                        start_date_key=int(first.strftime('%Y%m%d')),end_date_key=int(end.strftime('%Y%m%d')),
                        days=Decimal(m),status=status,_wh_reference_status='RESOLVED'))
    return native(data)


def test_calendar_independent_counts_and_weekend_holiday_overlap():
    records=days(holidays=(date(2026,1,24),date(2026,1,26)))
    result=calendar_context(records,date(2026,1,1),date(2026,4,1))
    for row in result['monthly']:
        selected=[r for r in records if (r['date'].year,r['date'].month)==(row['month'].year,row['month'].month)]
        assert row['working_days']==len([r for r in selected if r['is_working_day']=='Y'])
        assert row['holiday_count']==len([r for r in selected if r['is_holiday']=='Y'])
        assert row['weekend_days']==len([r for r in selected if r['date'].weekday() in [5,6]])
        assert row['non_working_days']+row['working_days']==len(selected)
    january=result['monthly'][0]
    assert january['working_days']==21 and january['holiday_count']==2 and january['weekend_days']==9
    assert result['long_weekends']==[dict(start=date(2026,1,24),end=date(2026,1,26),days=3,holiday_dates=[date(2026,1,24),date(2026,1,26)])]


@pytest.mark.parametrize('holiday,expected',[(date(2026,1,23),True),(date(2026,1,26),True),(date(2026,1,21),False),(date(2026,1,24),False)])
def test_long_weekend_exact_definition(holiday,expected):
    result=calendar_context(days(holidays=(holiday,)),date(2026,1,1),date(2026,1,1))
    assert bool(result['long_weekends']) is expected


def test_long_weekend_crosses_month_and_filters_keep_whole_run():
    records=days(holidays=(date(2026,1,30),date(2026,2,2)))
    result=calendar_context(records,date(2026,2,1),date(2026,2,1))
    assert result['long_weekends'][0]['start']==date(2026,1,30)
    assert result['long_weekends'][0]['end']==date(2026,2,2)
    assert result['monthly'][0]['long_weekends']==1
    assert all(d.month==2 for d in result['holidays'])


@pytest.mark.parametrize('field,value',[(f,v) for f in ['is_holiday','is_working_day','is_weekend'] for v in [None,'','unknown']])
def test_unknown_flags_never_certify_days_or_bridge_runs(field,value):
    records=days();next(r for r in records if r['date']==date(2026,1,25))[field]=value
    result=calendar_context(records,date(2026,1,1),date(2026,1,1))
    assert result['monthly'][0]['working_days'] is None
    assert result['monthly'][0]['holiday_count'] is None
    assert not result['long_weekends']


def test_calendar_missing_date_and_inconsistent_flags_fail_safe():
    records=[r for r in days() if r['date']!=date(2026,1,25)]
    result=calendar_context(records,date(2026,1,1),date(2026,1,1))
    assert result['monthly'][0]['status']=='UNKNOWN_CALENDAR' and not result['long_weekends']
    records=days();next(r for r in records if r['date']==date(2026,1,26))['is_working_day']='Y'
    assert calendar_context(records,date(2026,1,1),date(2026,1,1))['monthly'][0]['working_days'] is None


def test_derived_future_calendar_is_not_verified():
    records=days()
    for row in records:
        row['_wh_date_origin']='DERIVED_FORECAST_CALENDAR'
    result=calendar_context(records,date(2026,1,1),date(2026,1,1))
    assert not result['holidays'] and not result['long_weekends']
    assert result['monthly'][0]['working_days'] is None


def test_incomplete_run_boundaries_never_certify_long_weekend():
    result=calendar_context(days(first=date(2026,1,24),last=date(2026,1,26)),date(2026,1,1),date(2026,1,1))
    assert not result['long_weekends']


def test_duplicate_calendar_day_is_rejected():
    records=days();records.append(records[0])
    with pytest.raises(ValueError):calendar_context(records,date(2026,1,1),date(2026,1,1))


def test_regional_information_is_never_claimed():
    result=calendar_context(days(),date(2026,1,1),date(2026,1,1))
    assert result['regional_applicability']=='UNAVAILABLE'
    assert 'cannot be independently verified' in result['regional_limitation']
    assert 'individual states, offices, or employees' in REGIONAL_LIMITATION


def test_actual_source_calendar_counts_are_verified_without_production_constants():
    with (ROOT/'03_Data/csv/dim_date.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=[dict(r,date=date.fromisoformat(r['date'])) for r in csv.DictReader(f)]
    context=calendar_context(rows,date(2025,4,1),date(2026,9,1))
    for month in context['monthly']:
        selected=[r for r in rows if r['date'].replace(day=1)==month['month']]
        assert month['holiday_count']==sum(r['is_holiday']=='Y' for r in selected)
        assert month['working_days']==sum(r['is_working_day']=='Y' for r in selected)
    assert set(context['holidays'])=={r['date'] for r in rows if date(2025,4,1)<=r['date']<=date(2026,9,30) and r['is_holiday']=='Y'}


def test_weighted_official_ratios_schedule_denominator_and_no_wfh_double_count(facts):
    validate_inputs(facts);product=calculate_product(facts)
    source=facts['attendance'];total=product['totals']
    scheduled=sum(r['scheduled_days'] for r in source)
    present=sum(r['present_days'] for r in source)
    half=sum(r['half_days_unpaid'] for r in source)
    assert total['m13_denominator']==scheduled
    assert total['attendance_rate']==(present+half/2)/scheduled
    assert total['late_rate']==sum(r['late_arrivals'] for r in source)/present
    assert total['late_arrivals']==sum(r['late_arrivals'] for r in source)
    assert total['attendance_rate']!=sum(r['present_days']/r['scheduled_days'] for r in source)/len(source)
    assert total['calendar_comparison']['employee_months']==len(source)
    assert scheduled!=sum(r['working_days'] for r in product['calendar']['monthly'])


def test_calendar_schedule_comparison_independent(facts):
    product=calculate_product(facts);calendar=facts['calendar']
    expected=dict(equal=0,above=0,below=0,employee_months=len(facts['attendance']))
    for r in facts['attendance']:
        count=sum(c['is_working_day']=='Y' for c in calendar if c['date'].replace(day=1)==r['period_end_date'].replace(day=1))
        expected['equal' if r['scheduled_days']==count else 'below' if r['scheduled_days']<count else 'above']+=1
    assert product['totals']['calendar_comparison']==expected


def test_recorded_overtime_precision(facts):
    value=calculate_product(facts)['totals']['overtime_hours']
    assert isinstance(value,Decimal)
    assert value==sum(r['overtime_hours'] for r in facts['attendance'])
    assert number(Decimal('0.5'),'hours')=='0.5'


def test_approved_only_leave_by_type_recorded_duration_start_month(facts):
    product=calculate_product(facts,start=date(2026,2,1),end=date(2026,2,1),departments=['A'])
    assert product['totals']['leave_days']==10
    assert product['totals']['leave_by_type']==[dict(code='CL',label='CL',days=0),dict(code='SL',label='SL',days=10)]
    assert product['leave_basis']=='Approved leave days by request start month'
    assert all(r['month']==date(2026,2,1) for r in product['monthly'])


def test_employee_key_attribution_preserves_cross_version_start_department(facts):
    for row in facts['leave']:
        if row['employee_key']<100:
            row['end_date']=date(2027,1,1);row['end_date_key']=20270101
    for e in facts['employees']:
        if e['employee_key']<100:e['valid_to']=date(2026,12,31)
    result=calculate_product(facts,departments=['A'])
    assert result['totals']['leave_days']==50
    assert len(facts['leave'])==160  # Joined neither to attendance nor to SCD history by identity.


def test_invalid_leave_start_attribution_is_withheld(facts):
    facts['employees'][0]['valid_from']=date(2026,2,1)
    assert calculate_product(facts)['totals']['leave_days'] is None


def test_missing_approved_start_date_never_silently_disappears(facts):
    facts['leave'][0]['start_date']=None
    with pytest.raises(Denied,match='LEAVE_PERIOD_UNAVAILABLE'):validate_inputs(facts)


def test_missing_recorded_leave_duration_is_not_summed_as_zero(facts):
    facts['leave'][0]['days']=None
    result=calculate_product(facts)['totals']
    assert result['leave_days'] is None
    assert result['calculation_status']['leave_days']=='MISSING_INPUT'


@pytest.mark.parametrize('field,mids',[('present_days',['attendance_rate','late_rate']),('half_days_unpaid',['attendance_rate']),('scheduled_days',['attendance_rate']),('late_arrivals',['late_rate']),('overtime_hours',['overtime_hours'])])
def test_missing_inputs_are_unavailable(facts,field,mids):
    facts['attendance'][0][field]=None;native(facts)
    result=calculate_product(facts)['totals']
    assert all(result[mid] is None for mid in mids)


def test_zero_denominators_are_not_zero_rates(facts):
    for r in facts['attendance']:
        r['scheduled_days']=Decimal(0);r['present_days']=Decimal(0)
    native(facts);result=calculate_product(facts)['totals']
    assert result['attendance_rate'] is None and result['late_rate'] is None
    assert result['calculation_status']['attendance_rate']=='ZERO_DENOMINATOR'
    assert result['m13_denominator']==0


def test_missing_month_does_not_produce_partial_total(facts):
    facts['attendance']=[r for r in facts['attendance'] if not (r['department_id']=='A' and r['period_end_date'].month==2)]
    native(facts);result=calculate_product(facts)['totals']
    assert result['attendance_rate'] is None and result['overtime_hours'] is None
    assert result['calculation_status']['attendance_rate']=='MISSING_PERIOD'


def test_unsupported_decimal_precision_fails_closed(facts):
    facts['attendance'][0]['overtime_hours']=Decimal('0.00001')
    with pytest.raises(Denied,match='UNSUPPORTED_PRECISION'):product_vectors(facts)


def test_warning_cells_cannot_escape_via_rollups_counts_overtime_or_schedule_comparison(facts):
    facts['attendance'][0]['_wh_reference_status']='RESOLVED_WITH_SOURCE_WARNING';native(facts)
    product=calculate_product(facts)
    for key in ['attendance_rate','late_rate','late_arrivals','overtime_hours','calendar_comparison']:
        assert product['totals'][key] is None
        assert product['monthly'][0][key] is None
        assert product['departmental'][0][key] is None
    assert product['monthly'][1]['attendance_rate'] is not None


@pytest.mark.parametrize('change', ['duplicate_employee_month','duplicate_physical_id','wrong_employee_key','wrong_department','wrong_date','negative_hours'])
def test_bad_identity_and_grain_fail_closed(facts,change):
    if change=='duplicate_employee_month':
        row=dict(facts['attendance'][0]);row['attendance_fact_id']='other';facts['attendance'].append(row)
    elif change=='duplicate_physical_id':facts['attendance'].append(facts['attendance'][0])
    elif change=='wrong_employee_key':facts['attendance'][0]['employee_key']=99999
    elif change=='wrong_department':facts['attendance'][0]['department_id']='B'
    elif change=='wrong_date':facts['attendance'][0]['date_key']=20260101
    else:facts['attendance'][0]['overtime_hours']=Decimal(-1)
    with pytest.raises(Denied):validate_inputs(facts)


@pytest.mark.parametrize('selection',[dict(start=date(2026,3,1),end=date(2026,2,1)),dict(start='2026-01-01'),dict(departments=['unknown']),dict(departments='A')])
def test_invalid_filters_are_rejected(facts,selection):
    with pytest.raises(Denied):calculate_product(facts,**selection)


def test_filters_update_every_measure_and_empty_selection(facts):
    product=calculate_product(facts,start=date(2026,2,1),end=date(2026,3,1),departments=['B'])
    raw=[r for r in facts['attendance'] if r['department_id']=='B' and r['period_end_date'].month in [2,3]]
    assert product['totals']['overtime_hours']==sum(r['overtime_hours'] for r in raw)
    assert product['totals']['leave_days']==25
    assert len(product['monthly'])==2 and len(product['departmental'])==1 and len(product['calendar']['monthly'])==2
    empty=calculate_product(facts,departments=[])
    assert all(empty['totals'][k] is None for k in ['attendance_rate','late_rate','late_arrivals','leave_days','overtime_hours'])


def test_three_dynamic_findings_rank_actual_changes_and_do_not_bridge_gaps(facts):
    product=calculate_product(facts);result=insights(product)
    assert len(result)==3
    assert all('percentage points' in r and 'does not establish' in r for r in result)
    assert all('Calendar context to investigate, not a cause' in r for r in result)
    assert all('source-flagged holidays month over month' in r for r in result)
    assert insights(calculate_product(facts,start=date(2026,4,1),end=date(2026,4,1)))==[]
    product['monthly'][1]['attendance_rate']=None
    assert len(insights(product))==1


def test_joint_profiles_protect_filter_differences_and_metric_combinations(facts):
    vectors=product_vectors(facts);assert prove_product(vectors)['minimum']==5
    # A new one-person quantitative profile poisons the WHOLE product, before
    # any department/month options, totals, alternate metrics or insights escape.
    facts['attendance'][0]['late_arrivals']+=1
    with pytest.raises(Denied,match='JOINT_PRIVACY'):prove_product(product_vectors(facts))


def test_historical_count_disclosures_compose_with_quantitative_product(facts):
    vectors=product_vectors(facts)
    with pytest.raises(Denied,match='JOINT_PRIVACY'):prove_product(vectors,[{'A0':1}])
    assert prove_product(vectors,[{f'A{i}':1 for i in range(5)}])
    # Existing ledger accepts exact scaled contributions and then refuses a
    # distinguishing follow-up through the original count guard.
    with duckdb.connect() as con:
        guard=DisclosureLedger(con,{f'{d}{i}' for d in 'AB' for i in range(5)})
        for key,weights in vectors.items():assert guard.release(key,weights,'fixture') is not None
        assert guard.release('attack',{'A0':1},'fixture') is None


@pytest.mark.parametrize('size',[1,4])
def test_distinct_contributors_are_not_accumulated_across_months(facts,size):
    people={f'{d}{i}' for d in 'AB' for i in range(size)}
    facts['attendance']=[r for r in facts['attendance'] if r['employee_id'] in people]
    facts['leave']=[r for r in facts['leave'] if r['employee_id'] in people]
    with pytest.raises(Denied):prove_product(product_vectors(facts))


def test_unknown_calendar_never_changes_official_schedule_denominator(facts):
    before=calculate_product(facts)['totals']['attendance_rate']
    facts['calendar'][40]['is_holiday']=None
    product=calculate_product(facts)
    assert product['totals']['attendance_rate']==before
    assert product['totals']['calendar_comparison'] is None


def test_charts_preserve_gaps_units_and_calendar_markers(facts):
    product=calculate_product(facts);product['monthly'][1]['attendance_rate']=None
    figures=charts(product)
    assert len(figures)==8 and figures[0][2].data[0].connectgaps is False
    assert figures[0][2].data[0].y[1] is None
    assert figures[0][2].data[1].name=='Company-calendar holiday'
    assert 'no daily attendance observation' in figures[0][2].data[1].hovertemplate
    assert figures[0][2].layout.yaxis.tickformat=='.2%'
    assert number(None)=='Unavailable'


def test_company_adapter_requires_existing_authority():
    with pytest.raises(Denied):CompanyAttendanceService(object())


@pytest.mark.parametrize('reason',['UNAUTHENTICATED','STALE_REPORTING_VERIFICATION','REPORTING_ARTIFACT_CHANGED','OWNER_CREDENTIAL_ROTATED'])
def test_existing_company_checks_run_before_access_or_disclosure(reason):
    authority=object.__new__(CompanyService)
    authority._check=lambda caller:deny(reason)
    with pytest.raises(Denied,match=reason):CompanyAttendanceService(authority).query(object())


def test_workforce_scope_approval_does_not_authorize_attendance():
    authority=object.__new__(CompanyService);authority._check=lambda caller:None
    authority.report={'reporting_quality':{'gate':'BLOCK','checks':[],'workforce_scope':[{'status':'PASS'}]}}
    with pytest.raises(Denied,match='FULL_QUALITY_BLOCKED'):CompanyAttendanceService(authority).query(object())


def test_page_uses_aggregate_services_and_existing_authentication_only():
    text=(ROOT/'pages/3_Attendance_and_leave.py').read_text(encoding='utf-8')
    assert all(s not in text for s in ['duckdb','SELECT ','read_csv','reporting.fact_','dw.fact_'])
    assert 'company_resource' in text and 'local_owner_session' in text
