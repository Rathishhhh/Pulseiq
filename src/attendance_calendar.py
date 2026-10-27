"""Source-supplied company calendar context; never an M13 denominator."""
from calendar import monthrange
from datetime import date, timedelta

REGIONAL_LIMITATION = (
    'Regional holiday applicability is not available in the supplied dataset. '
    'The calendar contains company-level holiday indicators but does not specify '
    'which holidays apply to individual states, offices, or employees. Therefore, '
    'holiday and working-day analysis uses the supplied company calendar. '
    'Region-specific holiday calculations cannot be independently verified.'
)


def month_end(month):
    return month.replace(day=monthrange(month.year, month.month)[1])


def months_between(start, end):
    result = []
    while start <= end:
        result.append(start)
        start = (month_end(start) + timedelta(days=1))
    return result


def calendar_context(records, start, end):
    """Classify complete months, retaining unknowns and counting overlapping runs.

    Long weekends need >=3 consecutive verified non-working dates, a flagged
    holiday, and known working boundaries. Unknown dates cannot bridge a run.
    The input can include surrounding months so filter edges do not truncate runs.
    """
    if type(start) is not date or type(end) is not date or start.day != 1 or end.day != 1 or start > end:
        raise ValueError('Calendar selection must contain ordered month starts')
    indexed = {}
    for row in records:
        day = row['date']
        if type(day) is not date or day in indexed:
            raise ValueError('Calendar dates must be unique, non-null dates')
        flags = tuple(row.get(k) for k in ('is_working_day', 'is_weekend', 'is_holiday'))
        known = row.get('_wh_date_origin', 'SOURCE') == 'SOURCE' and all(f in ('Y', 'N') for f in flags)
        working, weekend, holiday = flags
        if known:
            known = ((weekend == 'Y') == (day.weekday() >= 5)
                     and (working == 'Y') == (weekend == 'N' and holiday == 'N'))
        indexed[day] = dict(date=day, known=known, working=working == 'Y',
                            weekend=weekend == 'Y', holiday=holiday == 'Y')
    runs = []
    run = []
    previous = None
    left_known = False
    for day, row in sorted(indexed.items()):
        if previous is not None and day != previous + timedelta(days=1):
            run = []
            left_known = False
        if not row['known']:
            run = []
            left_known = False
        elif row['working']:
            if left_known and len(run) >= 3 and any(r['holiday'] for r in run):
                runs.append(dict(start=run[0]['date'], end=run[-1]['date'], days=len(run),
                                 holiday_dates=[r['date'] for r in run if r['holiday']]))
            run = []
            left_known = True
        else:
            run.append(row)
        previous = day
    monthly = []
    for month in months_between(start, end):
        last = month_end(month)
        days = [indexed.get(month + timedelta(days=i)) for i in range((last-month).days+1)]
        unknown = sum(r is None or not r['known'] for r in days)
        monthly.append(dict(month=month, status='UNKNOWN_CALENDAR' if unknown else 'AVAILABLE',
            unknown_days=unknown,
            working_days=None if unknown else sum(r['working'] for r in days),
            weekend_days=None if unknown else sum(r['weekend'] for r in days),
            holiday_count=None if unknown else sum(r['holiday'] for r in days),
            non_working_days=None if unknown else sum(not r['working'] for r in days),
            long_weekends=None if unknown else sum(r['start'] <= last and r['end'] >= month for r in runs)))
    return dict(monthly=monthly,
        holidays=[day for day,r in sorted(indexed.items()) if start <= day <= month_end(end) and r['known'] and r['holiday']],
        long_weekends=[r for r in runs if r['start'] <= month_end(end) and r['end'] >= start],
        regional_applicability='UNAVAILABLE', regional_limitation=REGIONAL_LIMITATION,
        basis='Source-supplied company calendar; regional coverage and holiday completeness unverified')
