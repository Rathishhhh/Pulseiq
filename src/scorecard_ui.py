"""Escaped, shared screen/print content and supported detail filter context."""
from html import escape

from .scorecard_metrics import decimal, format_value, shift_month


def trend_html(card):
    change = card['trend']
    if change['delta'] is None:
        reason = change['text'].removeprefix('MoM unavailable: ')
        return '<b>Trend</b> · Unavailable<br><small>MoM: ' + escape(reason) + '</small>'
    arrow = '▲' if change['delta'] > 0 else '▼' if change['delta'] < 0 else '↔'
    amount = change['text'].split(' MoM')[0]
    if card['unit']=='count':
        amount += ' employees'
    return ('<b>Trend</b> · ' + arrow + ' ' + escape(amount) + ' · ' + escape(change['interpretation']) +
            '<br><small>MoM · Previous: ' + escape(format_value(card['previous'],card['unit'])) + '</small>')


def attention_rows(performance):
    """Rank authorized exceptions by INR overspend or same-metric pp shortfall."""
    def gap(row):
        if performance['kind']=='budget':
            return decimal(row['variance'])
        actual,target=decimal(row['actual']),decimal(row['target'])
        return actual-target if performance['metric']=='M04' else target-actual
    return sorted(performance['misses'],key=gap,reverse=True)


def performance_html(performance):
    """Only missed authorized rows are listed; every outcome remains counted."""
    e = lambda value: escape(str(value))
    budget = performance['kind']=='budget'
    achieved, missed = ('within budget','over budget') if budget else ('achieved','missed')
    if budget:
        achieved='within<span class="pq15-screen-word"> budget</span>'
        missed='over<span class="pq15-screen-word"> budget</span>'
    counts = (f'<p class="pq15-counts"><span class="pq15-green">● {performance["achieved"]} {achieved}</span> | '
              f'<span class="pq15-red">● {performance["missed"]} {missed}</span> | '
              f'<span>○ {performance["not_evaluated"]} not evaluated</span></p>')
    def detail(row):
        if budget:
            values = ('Actual ' + format_value(row['actual'],'INR') + ' | Budget ' +
                      format_value(row['target'],'INR') + ' | Overspend ' + format_value(row['variance'],'INR'))
        else:
            values = 'Actual ' + format_value(row['actual'],'percent') + ' | Target ' + format_value(row['target'],'percent')
        return '<p class="pq15-miss"><b>' + e(row['label']) + '</b> — ' + e(values) + '</p>'
    misses = attention_rows(performance)
    visible = ''.join(detail(row) for row in misses[:2])
    more = ('<details class="pq15-more"><summary>' + str(len(misses)-2) + ' more ' +
            ('over-budget groups' if budget else 'missed departments') + '</summary>' +
            ''.join(detail(row) for row in misses[2:]) + '</details>') if len(misses)>2 else ''
    print_more = ('<p class="pq15-more-notice">+' + str(len(misses)-2) +
                  ' additional exceptions; full list in dashboard.</p>') if len(misses)>2 else ''
    print_misses = '<div class="pq15-print-misses">' + visible + print_more + '</div>' if misses else ''
    success = ('<p class="pq15-success">All evaluated departments achieved their targets.</p>'
               if performance['metric']=='M22' and performance['achieved'] and not performance['missed'] else '')
    title = ('Department budget performance' if budget else
             'Department monthly attrition targets (M04)' if performance['metric']=='M04' else
             'Department target status')
    note = 'Protected or unavailable actuals and missing targets are not failures.'
    if budget:
        note = performance['scope']
    elif performance['metric']=='M04':
        values = sorted({r['target'] for r in performance['rows'] if r['target'] is not None})
        note = ('M04 monthly target ≤ ' + ' / '.join(format_value(v,'percent') for v in values) +
                '; not an M05 target. Privacy restrictions retained.')
    elif performance['metric']=='M22':
        note = 'Sample feed only; D10 has no target or task team.'
    elif not performance['not_evaluated']:
        note = 'D00 has no target; company remains unscored.'
    note_html = e(note)
    if budget:
        note_html = '<span class="pq15-screen-note">' + note_html + '</span><span class="pq15-print-note">Other departments = D00 + D10; budget baseline.</span>'
    return ('<div class="pq15-performance" data-support-metric="' + e(performance['metric']) + '">'
            '<p class="pq15-status pq15-performance-title"><b>Status · ' + e(title) + '</b></p>' + counts + success +
            '<div class="pq15-screen-misses">' + visible + more + '</div>' + print_misses +
            '<p class="pq15-performance-note">' + note_html + '</p></div>')


def factual_signal(card):
    """Describe an authorized observation/movement; never infer target compliance."""
    mid, delta = card['metric'], card['trend']['delta']
    if card['value'] is None:
        return 'Observation unavailable; ' + card['availability']
    if mid=='M21':
        return 'Overdue exposure: ' + format_value(card['value'],'INR') + ' unpaid past due at 30 Sep 2026.'
    if delta is None:
        return 'Movement unavailable: ' + card['trend']['text'].removeprefix('MoM unavailable: ')
    if mid=='M01':
        return 'Workforce movement: ' + format_value(delta,'count',signed=True) + ' employees vs previous month; context dependent.'
    subject = 'Profit' if mid=='M17' else 'Margin'
    if delta==0:
        return subject + ' unchanged vs previous month.'
    amount = format_value(abs(delta),'INR') if mid=='M17' else f'{abs(delta):.2f} percentage points'
    return subject + (' increased by ' if delta>0 else ' decreased by ') + amount + ' vs previous month.'


def summary_html(product):
    """Decision summary of separate populations, without a blended health score."""
    cards = {c['metric']:c for c in product['cards']}
    parts=[]
    for mid,label in (('M13','Attendance'),('M22','Tasks'),('M05','Monthly attrition (M04)')):
        p=cards[mid]['department_performance']
        parts.append(f"{label}: {p['achieved']} achieved / {p['missed']} missed / {p['not_evaluated']} not evaluated")
    p=cards['M09']['department_performance']
    parts.append(f"Payroll: {p['missed']} over-budget groups")
    worsening=[c['label'] for c in product['cards'] if c['trend']['interpretation']=='Worsened']
    attention = 'Worsening MoM: ' + ', '.join(worsening) + '.' if worsening else 'No comparable KPI deterioration observed.'
    return ('<div class="pq15-summary"><strong>Department performance · ' + str(product['observed']) +
            ' / 8 company actuals observed</strong><br>' + escape(' · '.join(parts)) + '<br><b>' + escape(attention) +
            '</b><span class="pq15-policy"> Governed company actuals; department targets and payroll budgets are separate comparisons. '
            'No official company target or amber policy; trend signals do not imply target achievement.</span></div>')


def card_html(card):
    e = lambda value: escape(str(value))
    mid = card['metric']
    target = 'No official policy'
    performance = card.get('department_performance')
    if performance and performance['kind']=='target':
        values = sorted({r['target'] for r in performance['rows'] if r['target'] is not None})
        if values:
            direction = '≤' if performance['metric']=='M04' else '≥'
            value_text = (format_value(values[0],'percent') if len(values)==1 else
                          format_value(values[0],'percent') + '–' + format_value(values[-1],'percent') + ' (varies by department)')
            target = ('M05: no annual policy; M04 monthly departments ' if mid=='M05' else 'Departments ') + direction + ' ' + value_text
        elif mid=='M05':
            target = 'M05: no annual policy; M04 targets unavailable'
    if mid=='M09':
        target = 'Payroll budget baseline ' + format_value(card['budget']['budget'],'INR')
    context = {'M01': 'Month-end workforce · includes Executive Office',
               'M05': '12 months · exits / average month-end headcount',
               'M13': 'Present-day equivalent / scheduled days',
               'M22': 'Sample feed · whole sprints ending this month',
               'M09': 'Gross pay + employer PF and ESI',
               'M17': 'Includes interest income (4900)',
               'M18': 'Official name · net profit / revenue',
               'M21': '30 Sep 2026 snapshot only · unpaid past due'}[mid]
    extra = (performance_html(performance) if performance else
             '<p class="pq15-status"><b>Status</b> · ' + e(factual_signal(card)) + '</p>')
    if mid=='M09':
        extra += '<p class="pq15-budget-gap">Company actual − budget: ' + e(format_value(card['budget']['variance'],'INR',signed=True)) + '</p>'
    unavailable = ('<p class="pq15-availability">' + e(card['availability']) + '</p>') if card['value'] is None else ''
    return f'''<article class="pq15-card" data-metric="{e(mid)}">
      <div class="pq15-card-top"><span>{e(mid)}</span><span>VALUE · COMPANY</span></div>
      <h3>{e(card['label'])}</h3>
      <section data-category="value">
      <div class="pq15-value">{e(format_value(card['value'],card['unit']))}</div>
      <p class="pq15-basis">{e(context)}</p>{unavailable}</section>
      <section data-category="target"><p class="pq15-target"><b>Target</b> · {e(target)}</p></section>
      <section data-category="trend"><p class="pq15-trend">{trend_html(card)}</p></section>
      <section data-category="status">{extra}</section>
    </article>'''


def detail_context(card):
    mid = card['metric']
    month = card['month']
    if mid == 'M05':
        return 'Opens the same 12-month window. Detail rates use opening headcount; the headline uses M05 average month-end headcount.'
    if mid == 'M22':
        return 'Opens sprints ending in this month. Detail page shows one team at a time; choose the team to investigate.'
    if mid == 'M21':
        return 'Detail ageing is the fixed 30 Sep 2026 snapshot. Its cash-period controls are independent.'
    return f'Opens company detail for {month:%b %Y}; you can change the detail filters there.'


def detail_state(card, sprints):
    """Only established widget keys. None requests their existing all-group default."""
    mid, month = card['metric'], card['month']
    if mid == 'M01':
        return {'company_from': month, 'company_through': month, 'company_departments': None}
    if mid == 'M05':
        return {'pq07_from': shift_month(month,-11), 'pq07_through': month, 'pq07_departments': None}
    if mid == 'M13':
        return {'pq06_mode': 'Cleaned Company Data', 'pq06_from': month,
                'pq06_through': month, 'pq06_departments': None}
    if mid == 'M22':
        return {'pq08_sprints': sprints}
    if mid == 'M09':
        return {'pq09_start': month, 'pq09_end': month, 'pq09_departments': None}
    if mid in ('M17','M18'):
        return {'pq11_month': month}
    return {}
