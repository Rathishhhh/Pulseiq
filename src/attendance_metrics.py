"""Privileged PQ-06 calculations. The page receives only authorized aggregates.

No objects are deployed and none of the 28 official definitions are changed.
Services authorize the finite product before releasing a requested selection.
Legacy/synthetic sources retain their conservative whole-profile proof;
corrected company sources apply the fixed-atom quantitative release policy.
"""
from collections import defaultdict
from datetime import date
from decimal import Decimal
import json

from .attendance_calendar import calendar_context, month_end, months_between
from .metric_governance import deny, _rows

MINIMUM = 5
SCALE = 10000
FIELDS = ('scheduled_days', 'present_days', 'half_days_unpaid', 'late_arrivals', 'overtime_hours')
MEASURES = ('attendance_rate', 'late_arrivals', 'late_rate', 'overtime_hours', 'leave_days')


def read_inputs(con, schema, metric_schema):
    if (schema, metric_schema) not in (('dw', 'metrics'), ('reporting', 'reporting_metrics')):
        deny('PQ06_INVALID_SOURCE')
    data = dict(
        attendance=_rows(con, f'SELECT * FROM {schema}.fact_attendance_monthly ORDER BY attendance_fact_id'),
        leave=_rows(con, f'SELECT * FROM {schema}.fact_leave ORDER BY leave_request_id'),
        employees=_rows(con, f'SELECT employee_key,employee_id,department_id,valid_from,valid_to FROM {schema}.dim_employee'),
        departments=_rows(con, f'SELECT department_id,department_name FROM {schema}.dim_department'),
        types=_rows(con, f'SELECT leave_type_code,leave_type_name FROM {schema}.dim_leave_type'),
        calendar=_rows(con, f'SELECT date,is_working_day,is_weekend,is_holiday,_wh_date_origin FROM {schema}.dim_date'),
        m13=_rows(con, f'SELECT * FROM {metric_schema}.m13'),
        m14=_rows(con, f'SELECT * FROM {metric_schema}.m14'))
    minimum = con.execute(f"SELECT metric_id,minimum_group_size FROM {metric_schema}.metric_catalog WHERE metric_id IN ('M13','M14')").fetchall()
    if len(minimum) != 2 or any(str(value) != str(MINIMUM) for _,value in minimum):
        deny('PQ06_PRIVACY_METADATA_CHANGED')
    validate_inputs(data)
    return data


def validate_inputs(data):
    def unique(rows, key):
        values = [r[key] for r in rows]
        if any(v is None or v == '' for v in values) or len(set(values)) != len(values):
            deny('PQ06_NONUNIQUE_SOURCE')
    for name, key in [('attendance','attendance_fact_id'),('leave','leave_request_id'),
                      ('employees','employee_key'),('departments','department_id'),('types','leave_type_code')]:
        unique(data[name], key)
    unique(data['attendance'], 'attendance_fact_id')
    employees = {r['employee_key']: r for r in data['employees']}
    departments = {r['department_id'] for r in data['departments']}
    types = {r['leave_type_code'] for r in data['types']}
    dates = {r['date'] for r in data['calendar']}
    seen = set()
    for r in data['attendance']:
        e = employees.get(r['employee_key'])
        if not e or r['employee_id'] != e['employee_id'] or r['department_id'] != e['department_id'] or r['department_id'] not in departments:
            deny('PQ06_ATTRIBUTION_UNAVAILABLE')
        period = r['period_end_date']
        if type(period) is not date or period != month_end(period) or period not in dates or r['date_key'] != int(period.strftime('%Y%m%d')):
            deny('PQ06_INVALID_ATTENDANCE_PERIOD')
        key = r['employee_id'], period
        if key in seen:
            deny('PQ06_DUPLICATE_EMPLOYEE_MONTH')
        seen.add(key)
        if any(r[f] is not None and (not Decimal(r[f]).is_finite() or r[f] < 0) for f in FIELDS):
            deny('PQ06_INVALID_NUMERIC_INPUT')
    for r in data['leave']:
        e = employees.get(r['employee_key'])
        if not e or r['employee_id'] != e['employee_id'] or e['department_id'] not in departments or r['leave_type_code'] not in types:
            deny('PQ06_ATTRIBUTION_UNAVAILABLE')
        if r['days'] is not None and (not Decimal(r['days']).is_finite() or r['days'] < 0):
            deny('PQ06_INVALID_NUMERIC_INPUT')
        if r['status']=='Approved' and type(r['start_date']) is not date:
            # Without a start date there is no defensible month/filter scope.
            # Never silently omit the request and publish a partial total.
            deny('PQ06_LEAVE_PERIOD_UNAVAILABLE')


def product_vectors(data):
    """Exact integer contribution vectors for joint and historical disclosure checks.

    Fixed 1/10000 units are an exact representation, never a rounding operation.
    Presence vectors protect zeros, missingness and candidate eligibility as well
    as magnitudes. Request-start attribution uses the supplied employee_key.
    """
    periods = sorted({r['period_end_date'].replace(day=1) for r in data['attendance']})
    if not periods:
        deny('PQ06_NO_OBSERVATIONS')
    months = months_between(periods[0], periods[-1])
    context = calendar_context(data['calendar'], months[0], months[-1])
    working = {r['month']:r['working_days'] for r in context['monthly']}
    vectors = defaultdict(lambda: defaultdict(int))
    def add(key, person, value):
        if value is None:
            vectors[key + ('missing',)][person] += 1
            return
        scaled = Decimal(value) * SCALE
        if scaled != scaled.to_integral_value():
            deny('PQ06_UNSUPPORTED_PRECISION')
        vectors[key][person] += int(scaled)
        vectors[key + ('present',)][person] += 1
    for r in data['attendance']:
        month = r['period_end_date'].replace(day=1)
        key = ('attendance',r['department_id'],month.isoformat())
        for f in FIELDS:
            add(key+(f,), r['employee_id'], r[f])
        add(key+('warning',),r['employee_id'],int(r['_wh_reference_status'] != 'RESOLVED'))
        if working[month] is not None and r['scheduled_days'] is not None:
            for name,predicate in [('below',r['scheduled_days']<working[month]),
                                    ('equal',r['scheduled_days']==working[month]),
                                    ('above',r['scheduled_days']>working[month])]:
                add(key+('calendar_'+name,),r['employee_id'],int(predicate))
    employees = {r['employee_key']:r for r in data['employees']}
    for r in data['leave']:
        if r['status'] != 'Approved' or type(r['start_date']) is not date:
            continue
        month = r['start_date'].replace(day=1)
        if month not in months:
            continue
        e = employees[r['employee_key']]
        key = ('leave',e['department_id'],month.isoformat(),r['leave_type_code'])
        add(key+('days',),r['employee_id'],r['days'])
        supported = (type(r['end_date']) is date and r['end_date'] >= r['start_date']
                     and e['valid_from'] <= r['start_date'] <= e['valid_to']
                     and r['start_date_key'] == int(r['start_date'].strftime('%Y%m%d'))
                     and r['end_date_key'] == int(r['end_date'].strftime('%Y%m%d'))
                     and r['_wh_reference_status'] == 'RESOLVED')
        add(key+('warning',),r['employee_id'],int(not supported))
    return {json.dumps(k):dict(v) for k,v in sorted(vectors.items())}


def prove_product(vectors, history=()):
    """Conservative whole-product proof over all quantitative and past count vectors.

    Any future filter/ratio/total is a function of this fixed cube. None can split
    a joint profile. A small profile denies the entire product before labels or
    values are returned. This does not protect against arbitrary external facts.
    """
    profiles = defaultdict(list)
    universe = set().union(*(set(v) for v in vectors.values()), *(set(v) for v in history))
    all_vectors = list(vectors.values()) + list(history)
    for person in universe:
        profiles[tuple(v.get(person,0) for v in all_vectors)].append(person)
    if not profiles or any(len(group) < MINIMUM for group in profiles.values()):
        deny('PQ06_JOINT_PRIVACY_WITHHELD')
    return dict(method='whole_product_quantitative_profiles_with_history', minimum=MINIMUM)


def _sum(items, field):
    return None if any(r[field] is None for r in items) else sum((Decimal(r[field]) for r in items),Decimal(0))


def _ratio(num, den):
    return None if num is None or den is None or den == 0 else num/den


def calculate_product(data, *, start=None, end=None, departments=None, catalog_only=False):
    """Called only after the service authorizes the complete finite product."""
    observed = sorted({r['period_end_date'].replace(day=1) for r in data['attendance']})
    if not observed:
        deny('PQ06_NO_OBSERVATIONS')
    months = months_between(observed[0],observed[-1])
    employees = {r['employee_key']:r for r in data['employees']}
    used = {r['department_id'] for r in data['attendance']}
    options = sorted((r['department_id'],r['department_name']) for r in data['departments'] if r['department_id'] in used)
    meta = dict(months=months,departments=options,default_start=max(months[0],date(months[-1].year,1,1)),default_end=months[-1])
    if catalog_only:
        return meta
    start = meta['default_start'] if start is None else start
    end = meta['default_end'] if end is None else end
    if type(start) is not date or type(end) is not date or start not in months or end not in months or start > end:
        deny('INVALID_PERIOD')
    departments = [k for k,_ in options] if departments is None else departments
    if type(departments) not in (list,tuple) or any(type(d) is not str or d not in used for d in departments):
        deny('UNAUTHORIZED_SCOPE')
    selected = set(departments)
    context = calendar_context(data['calendar'], start, end)
    calendar_months = {r['month']:r for r in context['monthly']}
    native = {}
    for name in ('m13','m14'):
        mapping = {}
        for r in data[name]:
            key = r['department_id'],r['month_start_date']
            if key in mapping:
                deny('PQ06_NONUNIQUE_METRIC_GRAIN')
            mapping[key] = r
        native[name] = mapping
    def aggregate(depts, first, last):
        records = [r for r in data['attendance'] if r['department_id'] in depts and first <= r['period_end_date'].replace(day=1) <= last]
        approved = [r for r in data['leave'] if r['status']=='Approved' and type(r['start_date']) is date
            and employees[r['employee_key']]['department_id'] in depts and first <= r['start_date'].replace(day=1) <= last]
        result = {k:None for k in MEASURES}
        result.update(m13_numerator=None,m13_denominator=None,m14_denominator=None,
                      calendar_comparison=None,status='NO_DATA',leave_by_type=[],
                      calculation_status={k:'NO_DATA' for k in MEASURES})
        if not depts:
            return result
        if records:
            keys = {(d,m) for d in depts for m in months_between(first,last)}
            recorded_keys = {(r['department_id'],r['period_end_date'].replace(day=1)) for r in records}
            missing_period = not keys <= recorded_keys
            for name,numfield,denfield in [('m13','m13_numerator','m13_denominator'),('m14','late_arrivals','m14_denominator')]:
                cells = [native[name].get(k) for k in keys]
                field='attendance_rate' if name=='m13' else 'late_rate'
                status=('MISSING_PERIOD' if any(r is None for r in cells) else
                        'SOURCE_WARNING_WITHHELD' if any(r['source_warning_rows'] for r in cells) else
                        'MISSING_INPUT' if any(r['calculation_status']=='MISSING_INPUT' for r in cells) else
                        'ZERO_DENOMINATOR' if any(r['calculation_status']=='ZERO_DENOMINATOR' for r in cells) else
                        'AVAILABLE' if all(r['calculation_status']=='AVAILABLE' for r in cells) else 'UNAVAILABLE')
                result['calculation_status'][field]=status
                if name=='m14':result['calculation_status']['late_arrivals']=status
                if status in ('AVAILABLE','ZERO_DENOMINATOR'):
                    numerator = _sum(cells,'numerator');denominator = _sum(cells,'denominator')
                    raw_num = (_sum(records,'present_days') + Decimal('0.5')*_sum(records,'half_days_unpaid')
                               if name=='m13' else _sum(records,'late_arrivals'))
                    raw_den = _sum(records,'scheduled_days' if name=='m13' else 'present_days')
                    if numerator != raw_num or denominator != raw_den:
                        deny('PQ06_METRIC_RECONCILIATION_FAILED')
                    result[numfield]=numerator;result[denfield]=denominator
                    result[field] = _ratio(numerator,denominator) if status=='AVAILABLE' else None
            warning = any(r['_wh_reference_status']!='RESOLVED' for r in records)
            result['status'] = 'SOURCE_WARNING_WITHHELD' if warning else 'MISSING_PERIOD' if missing_period else 'AVAILABLE'
            if not warning and not missing_period:
                result['overtime_hours'] = _sum(records,'overtime_hours')
                result['calculation_status']['overtime_hours']='AVAILABLE' if result['overtime_hours'] is not None else 'MISSING_INPUT'
                if all(calendar_months[r['period_end_date'].replace(day=1)]['working_days'] is not None and r['scheduled_days'] is not None for r in records):
                    comparison = dict(employee_months=len(records),below=0,equal=0,above=0)
                    for r in records:
                        working=calendar_months[r['period_end_date'].replace(day=1)]['working_days']
                        comparison['below' if r['scheduled_days']<working else 'above' if r['scheduled_days']>working else 'equal']+=1
                    result['calendar_comparison']=comparison
            else:
                result['calculation_status']['overtime_hours']='SOURCE_WARNING_WITHHELD' if warning else 'MISSING_PERIOD'
            if any(result[k] is None for k in ('attendance_rate','late_rate','overtime_hours')) and not warning and not missing_period:
                result['status']='MISSING_INPUT_OR_ZERO_DENOMINATOR'
        valid_leave = all(type(r['end_date']) is date and r['end_date']>=r['start_date']
            and employees[r['employee_key']]['valid_from']<=r['start_date']<=employees[r['employee_key']]['valid_to']
            and r['start_date_key']==int(r['start_date'].strftime('%Y%m%d'))
            and r['end_date_key']==int(r['end_date'].strftime('%Y%m%d'))
            and r['_wh_reference_status']=='RESOLVED' for r in approved)
        if valid_leave and (records or approved):
            result['leave_days']=_sum(approved,'days')
            result['calculation_status']['leave_days']='AVAILABLE' if result['leave_days'] is not None else 'MISSING_INPUT'
            result['leave_by_type']=[dict(code=t['leave_type_code'],label=t['leave_type_name'],
                days=_sum([r for r in approved if r['leave_type_code']==t['leave_type_code']],'days'))
                for t in sorted(data['types'],key=lambda t:t['leave_type_code'])]
        elif not valid_leave:
            result['calculation_status']['leave_days']='SOURCE_WARNING_WITHHELD'
        return result
    monthly = [dict(month=m,**aggregate(selected,m,m)) for m in months if start<=m<=end]
    departmental = [dict(department_id=k,label=label,**aggregate({k},start,end)) for k,label in options if k in selected]
    department_monthly = [dict(department_id=k,label=label,month=m,**aggregate({k},m,m))
        for k,label in options if k in selected for m in months if start<=m<=end]
    return dict(**meta,start=start,end=end,selected_departments=sorted(selected),
        totals=aggregate(selected,start,end),monthly=monthly,departmental=departmental,department_monthly=department_monthly,
        calendar=context,minimum=MINIMUM,leave_basis='Approved leave days by request start month',
        cutoff=month_end(observed[-1]),regional_applicability='UNAVAILABLE')
