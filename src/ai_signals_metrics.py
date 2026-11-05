"""PQ-14 source validation, fixed historical groups and exact point errors.

Only the authenticated service may release these internal records. Exposure is
the supplied nonnegative INR estimate, never a payroll sum or confirmed loss.
"""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
import re

from .metric_governance import deny
from .reporting_remediation import rows

ZERO = Decimal(0)
DISCLAIMER = 'AI-generated, for human review'
METRICS = {'headcount_end': ('Month-end headcount', 'people'),
           'attrition_rate_monthly_pct': ('Monthly attrition rate', '%')}


def number(value):
    if value is None:
        return None
    try:
        result = Decimal(str(value))
    except Exception:
        deny('PQ14_INVALID_NUMBER')
    if not result.is_finite():
        deny('PQ14_INVALID_NUMBER')
    return result


def validate_anomalies(records):
    ids = [r['result_id'] for r in records]
    if any(not v for v in ids) or len(set(ids)) != len(ids):
        deny('PQ14_ANOMALY_IDENTITY')
    events = set()
    for r in records:
        if (type(r['period']) is not date or r['period'].day != 1 or
                not r['employee_id'] or not r['record_id'] or not r['reason_code'] or
                not r['model_version'] or r['scored_at'] is None or
                r['flagged'] not in ('Y', 'N') or r['source_dataset'] not in
                ('attendance_monthly_features', 'payroll_monthly_features')):
            deny('PQ14_ANOMALY_CONTRACT')
        event = tuple(r[k] for k in ('source_dataset', 'record_id', 'period', 'model_version', 'scored_at'))
        if event in events:
            deny('PQ14_DUPLICATE_SCORING_EVENT')
        events.add(event)
        amount = number(r['money_at_risk'])
        payroll = r['source_dataset'] == 'payroll_monthly_features'
        if (payroll and (amount is None or amount < 0) or not payroll and amount is not None):
            deny('PQ14_ANOMALY_MONEY_CONTRACT')


def anomaly_groups(records, minimum=5):
    """Fixed full-history cells. Filters can select whole cells only.

    Never reveal the labels or sizes of small constituent categories. Pool a
    complementary category if necessary; withhold a source if no safe pool is
    possible. The partition does not depend on user filter selections.
    """
    validate_anomalies(records)
    selected = []
    # One explicit latest run per source; ambiguous tied models fail closed.
    for source in sorted({r['source_dataset'] for r in records}):
        candidates = [r for r in records if r['source_dataset'] == source]
        latest = max(r['scored_at'] for r in candidates)
        run = [r for r in candidates if r['scored_at'] == latest]
        if len({r['model_version'] for r in run}) != 1:
            deny('PQ14_AMBIGUOUS_ANOMALY_RUN')
        selected.extend(run)
    output = []
    restricted_sources = 0
    for source in sorted({r['source_dataset'] for r in selected}):
        source_rows = [r for r in selected if r['source_dataset'] == source and r['flagged'] == 'Y']
        groups = defaultdict(list)
        for r in source_rows:
            groups[r['reason_code']].append(r)
        monetary = source == 'payroll_monthly_features'

        def safe(items):
            people = {r['employee_id'] for r in items}
            positive = {r['employee_id'] for r in items if number(r['money_at_risk']) is not None and number(r['money_at_risk']) > 0}
            return len(people) >= minimum and (not monetary or len(positive) >= minimum)

        good = {k: v for k, v in groups.items() if safe(v)}
        pool = [r for k, v in groups.items() if k not in good for r in v]
        if pool and not safe(pool):
            for key in sorted(good, key=lambda k: (len(good[k]), k)):
                pool.extend(good.pop(key))
                if safe(pool):
                    break
        if pool and not safe(pool):
            restricted_sources += 1
            continue
        cells = [(key, key.replace('_', ' ').title(), items) for key, items in good.items()]
        if pool:
            cells.append(('OTHER', 'Other payroll flags (protected group)' if monetary else 'Other attendance flags (protected group)', pool))
        for key, label, items in cells:
            output.append(dict(key=source + ':' + key, label=label,
                               source='Payroll' if monetary else 'Attendance',
                               count=len(items), exposure=sum((number(r['money_at_risk']) for r in items), ZERO) if monetary else None))
    output.sort(key=lambda r: (r['exposure'] is None, -(r['exposure'] or ZERO), r['key']))
    return output, dict(input_rows=len(records), selected_run_rows=len(selected),
                        superseded_rows=len(records)-len(selected), restricted_sources=restricted_sources)


def forecasts(con):
    data = rows(con, '''SELECT forecast_id,metric,department_id,forecast_month,forecast_value,
        lower_80,upper_80,method,trained_through,model_version FROM reporting.fact_forecast
        ORDER BY metric,department_id,model_version,trained_through,forecast_month''')
    validate_forecasts(data)
    return data


def validate_forecasts(data):
    ids = [r['forecast_id'] for r in data]
    if any(not v for v in ids) or len(set(ids)) != len(ids):
        deny('PQ14_FORECAST_IDENTITY')
    grains = set()
    for r in data:
        month = r['forecast_month']
        vintage = r['trained_through']
        if (r['metric'] not in METRICS or type(month) is not date or month.day != 1 or
                not r['department_id'] or not r['model_version'] or not r['method'] or
                not isinstance(vintage, str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', vintage)):
            deny('PQ14_FORECAST_CONTRACT')
        try:
            cutoff = date.fromisoformat(vintage + '-01')
        except ValueError:
            deny('PQ14_FORECAST_CONTRACT')
        if cutoff >= month:
            deny('PQ14_IN_SAMPLE_FORECAST')
        grain = tuple(r[k] for k in ('metric','department_id','forecast_month','model_version','trained_through'))
        if grain in grains:
            deny('PQ14_DUPLICATE_FORECAST_GRAIN')
        grains.add(grain)
        point, low, high = (number(r[k]) for k in ('forecast_value','lower_80','upper_80'))
        if point is None or point < 0:
            deny('PQ14_INVALID_FORECAST')
        if (low is not None and low > point or high is not None and high < point):
            deny('PQ14_INVALID_INTERVAL')


def comparison(predictions, actuals, cutoff):
    """Same measure/scope actuals must already be authorized by the host.

    Missing and future actuals are never zero-filled. Zero actuals permit
    signed/absolute error but have an undefined percentage denominator.
    """
    validate_forecasts(predictions)
    if len({tuple(r[k] for k in ('metric','department_id','model_version','trained_through')) for r in predictions}) > 1:
        deny('PQ14_MIXED_FORECAST_SERIES')
    result = []
    for r in sorted(predictions, key=lambda r: r['forecast_month']):
        point = number(r['forecast_value'])
        actual = number(actuals.get(r['forecast_month'])) if r['forecast_month'] <= cutoff else None
        signed = point-actual if actual is not None else None
        low, high = number(r['lower_80']), number(r['upper_80'])
        result.append(dict(month=r['forecast_month'],metric=r['metric'],unit=METRICS[r['metric']][1],
                           forecast=point,actual=actual,signed_error=signed,
                           absolute_error=abs(signed) if signed is not None else None,
                           ape=100*abs(signed)/abs(actual) if actual else None,
                           lower=low,upper=high,
                           interval_status='SUPPLIED_80_RANGE' if low is not None and high is not None else 'MISSING_BOUNDS',
                           status='AWAITING_ACTUAL' if r['forecast_month'] > cutoff else
                                  'MISSING_OR_RESTRICTED_ACTUAL' if actual is None else
                                  'ZERO_ACTUAL_PERCENT_UNDEFINED' if actual == 0 else 'COMPARABLE'))
    paired = [r for r in result if r['actual'] is not None]
    percentages = [r['ape'] for r in paired if r['ape'] is not None]
    bounded = [r for r in paired if r['interval_status'] == 'SUPPLIED_80_RANGE']
    return result, dict(paired=len(paired),percentage_pairs=len(percentages),
                        mae=sum((r['absolute_error'] for r in paired),ZERO)/len(paired) if paired else None,
                        mape=sum(percentages,ZERO)/len(percentages) if percentages else None,
                        interval_pairs=len(bounded),
                        coverage=100*Decimal(sum(r['lower'] <= r['actual'] <= r['upper'] for r in bounded))/len(bounded) if bounded else None,
                        latest=paired[-1]['month'] if paired else None)
