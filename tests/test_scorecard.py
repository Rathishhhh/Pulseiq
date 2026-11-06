"""PQ-15 source-derived policy boundaries, calendar arithmetic and real releases."""
import csv
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import duckdb
import pytest

from src.metric_governance import Denied
from src.scorecard_metrics import (SPECS, TARGETS, classify, decimal, format_value,
                                   movements, shift_month, trend, covered_rate_benchmark, performance_summary)
from src.scorecard_reporting import CompanyScorecardService, reconcile, COMPANY_SQL
from src.scorecard_ui import card_html, detail_state, detail_context
from test_attrition import clone_company

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('mid', SPECS)
def test_eight_official_mappings_and_real_destinations(mid):
    with (ROOT/'03_Data/csv/metric_dictionary.csv').open(encoding='utf-8-sig') as f:
        dictionary = {r['metric_id']:r for r in csv.DictReader(f)}
    assert len(SPECS) == 8 and mid in dictionary
    assert (ROOT/SPECS[mid]['page']).is_file()
    assert SPECS[mid]['purpose'] and SPECS[mid]['destination']


@pytest.mark.parametrize('mid', TARGETS)
def test_every_source_target_direction_and_inclusive_boundary(mid):
    spec = TARGETS[mid]
    with (ROOT/'03_Data/csv/kpi_targets.csv').open(encoding='utf-8-sig') as f:
        source = list(csv.DictReader(f))
    tested = 0
    for record in source:
        if not record[spec['field']]:
            continue
        target = D(record[spec['field']]) * (100 if mid=='M13' else 1)
        sign = D(1) if spec['higher'] else D(-1)
        assert classify(target,target,higher=spec['higher']) == 'GREEN'
        assert classify(target+sign*D('.0001'),target,higher=spec['higher']) == 'GREEN'
        assert classify(target-sign*D('.0001'),target,higher=spec['higher']) == 'RED'
        assert classify(None,target,higher=spec['higher']) == 'NOT_EVALUATED'
        tested += 1
    assert tested > 0


@pytest.mark.parametrize('higher', [True,False])
def test_explicit_band_fixture_and_no_implicit_amber(higher):
    # Labelled policy fixture only: the real source has no amber threshold.
    target, band = D(10), D('.1')
    sign = -1 if higher else 1
    assert classify(target+sign*band,target,higher=higher,amber=band) == 'AMBER'
    assert classify(target+sign*(band+D('.0001')),target,higher=higher,amber=band) == 'RED'
    assert classify(target+sign*band,target,higher=higher) == 'RED'
    assert classify(target,target,higher=higher,amber=D(-1)) == 'INVALID_POLICY'


@pytest.mark.parametrize('value', [None,D('NaN'),D('Infinity'),float('-inf')])
def test_missing_or_nonfinite_is_not_zero_or_passing(value):
    assert decimal(value) is None
    assert format_value(value,'INR') == 'Unavailable'
    assert classify(D(1),value,higher=True) == 'NO_TARGET'
    assert classify(value,D(1),higher=True) == 'NOT_EVALUATED'


def test_calendar_boundaries_leap_year_and_sparse_history():
    assert shift_month(date(2026,1,1),-1) == date(2025,12,1)
    assert shift_month(date(2024,3,1),-1) == date(2024,2,1)
    assert shift_month(date(2026,9,1),-11) == date(2025,10,1)
    assert trend(D(1),None,'count',None)['delta'] is None


def test_trend_percentage_points_zero_negative_and_context():
    assert trend(95,94,'percent',True)['text'].startswith('+1.00 pp')
    assert trend(1,2,'percent',False)['interpretation'] == 'Improved'
    assert trend(2,1,'percent',False)['interpretation'] == 'Worsened'
    assert trend(0,0,'INR',True)['interpretation'] == 'Unchanged'
    assert trend(5,0,'INR',True)['relative_pct'] is None
    assert trend(-5,-10,'INR',True)['relative_pct'] == 50
    assert trend(12,10,'INR',None)['interpretation'] == 'Context dependent'


def test_formatting_exact_money_sign_rates_and_counts():
    assert format_value(D('1234567.895'),'INR') == 'INR 1,234,567.90'
    assert format_value(D('-10.01'),'INR',signed=True) == 'INR -10.01'
    assert format_value(D('5'),'count',signed=True) == '+5'
    assert format_value(D('0.945'),'percent') == '0.94%'
    assert format_value(D('1000'),'count') == '1,000'


def test_reconciliation_does_not_restore_restricted_data():
    assert reconcile(D(123),None) is None
    assert reconcile(None,D(123)) is None
    with pytest.raises(Denied,match='PQ15_GOVERNED_RECONCILIATION_FAILED'):
        reconcile(D(123),D(122))


@pytest.fixture(scope='module')
def release(tmp_path_factory):
    parent = tmp_path_factory.mktemp('pq15')/'company'
    authority, caller = clone_company(parent)
    service = CompanyScorecardService(authority)
    product = service.query(caller)
    return authority, caller, service, product


def test_authentication_before_catalog_or_business_values(release):
    authority, caller, service, product = release
    with pytest.raises(Denied,match='UNAUTHENTICATED'):
        service.query(object(),catalog_only=True)
    with pytest.raises(Denied,match='HOST_COMPANY_AUTHORITY_REQUIRED'):
        CompanyScorecardService(object())


def test_exact_selected_month_all_cards_and_source_limitations(release):
    _, _, _, p = release
    assert p['month'] == date(2026,9,1) and p['observed'] == 8 and p['evaluated'] == 0
    assert [r['metric'] for r in p['cards']] == list(SPECS)
    for r in p['cards']:
        assert r['month'] == p['month'] and r['target'] is None and r['status']=='NO_TARGET'
        assert r['value'] is not None and r['source_view'].startswith('reporting_metrics.')
        assert r['definition'] and r['formula'] and r['status_rule']
    assert p['cards'][7]['previous'] is None
    assert p['cards'][1]['source_start'] == date(2025,10,1)


def test_real_company_values_independently_match_governed_views(release):
    authority, _, _, p = release
    values={r['metric']:r['value'] for r in p['cards']}
    with duckdb.connect(str(authority.database),read_only=True) as con:
        assert values['M09'] == con.execute("SELECT sum(value) FROM reporting_metrics.m09 WHERE month_start_date='2026-09-01'").fetchone()[0]
        assert values['M17'] == con.execute("SELECT value FROM reporting_metrics.m17 WHERE month_start_date='2026-09-01'").fetchone()[0]
        assert values['M21'] == con.execute('SELECT sum(value) FROM reporting_metrics.m21').fetchone()[0]


def test_source_target_records_statuses_and_no_company_policy(release):
    _, _, _, p = release
    assert len(p['target_records']) == 10
    for r in p['department_comparisons']:
        assert r['month'] == p['month']
        assert r['status'] == classify(r['actual'],r['target'],higher=TARGETS[r['metric']]['higher'])
        assert r['status'] != 'AMBER' and r['amber_pp'] == 0
    assert len(next(c for c in p['cards'] if c['metric']=='M13')['target_records']) == 10
    assert len(next(c for c in p['cards'] if c['metric']=='M22')['target_records']) == 9
    assert not next(c for c in p['cards'] if c['metric']=='M05')['target_records']


@pytest.mark.parametrize('components,targets,expected',[
    ([('A',10),('B',30)], {'A':60,'B':80}, D(75)),
    ([('A',10),('B',30)], {'A':80,'B':80}, D(80)),
    ([('A',10),('B',0)], {'A':80}, D(80)),
    ([('A',10),('B',1)], {'A':80}, None),
    ([('A',10)], {'A':None}, None),
    ([('A',10)], {'A':D('NaN')}, None),
    ([('A',10)], {'A':101}, None),
    ([('A',-1)], {'A':80}, None),
    ([('A',None)], {'A':80}, None),
    ([], {}, None),
    ([('A',0)], {'A':80}, None),
])
def test_rate_benchmark_requires_exact_covered_denominators(components,targets,expected):
    assert covered_rate_benchmark(components,targets) == expected


def test_task_benchmark_is_derived_and_never_a_company_goal(release):
    authority, _, _, p = release
    task = next(c for c in p['cards'] if c['metric']=='M22')
    assert task['target'] is None and task['status']=='NO_TARGET' and p['evaluated']==0
    assert task['benchmark']['target']==80 and task['benchmark']['status']=='GREEN'
    assert 'sample' in task['benchmark']['scope'].lower()
    with duckdb.connect(str(authority.database),read_only=True) as con:
        represented={r[0] for r in con.execute("SELECT DISTINCT t.department_id FROM reporting_metrics.m22 m JOIN reporting.dim_team t USING(team_id) WHERE date_trunc('month',sprint_end)=? AND denominator>0",[p['month']]).fetchall()}
    assert represented == {r['department_id'] for r in task['target_records']}
    for status in ('GREEN','RED','NOT_EVALUATED','NO_TARGET'):
        html=card_html(task | dict(benchmark=task['benchmark'] | dict(status=status)))
        assert 'Department target status' in html and 'Company status' not in html
        assert 'class="pq15-status pq15-green"' not in html


@pytest.mark.parametrize('bad_month',[date(2027,1,1),date(2026,9,2),'2026-09-01'])
def test_invalid_or_forecast_month_rejected(release,bad_month):
    _, caller, service, _ = release
    with pytest.raises(Denied,match='PQ15_INVALID_MONTH'):
        service.query(caller,month=bad_month)


def test_earliest_month_uses_each_metrics_own_history_without_fabricated_snapshot(release,monkeypatch):
    authority, caller, service, _ = release
    original=authority.query
    authorization=[]
    def observe(*args,**kwargs):
        result=original(*args,**kwargs)
        if kwargs.get('start')==date(2025,3,1) and kwargs.get('end')==date(2025,4,1):
            authorization.extend(r['headcount'] for r in result['monthly'] if r['month']==date(2025,3,1))
        return result
    monkeypatch.setattr(authority,'query',observe)
    p = service.query(caller,month=date(2025,4,1))
    assert len(authorization)==1
    assert next(c for c in p['cards'] if c['metric']=='M01')['previous'] == decimal(authorization[0])
    assert all(c['previous'] is None for c in p['cards'] if c['metric'] not in ('M01','M05'))
    assert p['cards'][7]['value'] is None
    assert 'historical balances cannot be reconstructed' in p['cards'][7]['availability']
    assert all(r['month']==date(2025,4,1) for r in p['target_records'])
    assert all(r['month']==date(2025,4,1) for c in p['cards'] if c.get('department_performance')
               for r in c['department_performance']['rows'])


@pytest.mark.parametrize('mid',SPECS)
def test_detail_context_and_safe_escaped_rendering(release,mid):
    _, _, _, p = release
    c = next(r for r in p['cards'] if r['metric']==mid)
    state=detail_state(c,p['detail_sprints'])
    assert detail_context(c) and isinstance(state,dict)
    if mid=='M01':
        assert state['company_from'] == state['company_through'] == p['month']
        assert 'from_month' not in state
    if mid in ('M17','M18'): assert state['pq11_month'] == p['month']
    if mid=='M22': assert state['pq08_sprints'] == p['detail_sprints'] and 'pq08_team' not in state
    html=card_html(c | dict(label='<script>bad</script>'))
    assert '<script>' not in html and '&lt;script&gt;' in html
    assert 'Status' in html and 'Target' in html and 'MoM' in html
    assert 'Company status' not in html and 'Neutral · Unscored' not in html
    assert [html.index('data-category="'+k+'"') for k in ('value','target','trend','status')]==sorted(
        html.index('data-category="'+k+'"') for k in ('value','target','trend','status'))
    assert 'VALUE' in html and 'Status' in html and 'Trend' in html


@pytest.mark.parametrize('mid,support,kind',[('M05','M04','target'),('M13','M13','target'),
                                           ('M22','M22','target'),('M09','M09','budget')])
def test_authorized_department_summary_is_complete_and_separate(release,mid,support,kind):
    p=release[3]
    card=next(c for c in p['cards'] if c['metric']==mid)
    summary=card['department_performance']
    assert summary['metric']==support and summary['kind']==kind
    assert len(summary['rows'])==len({r['id'] for r in summary['rows']})==10
    assert summary['achieved']+summary['missed']+summary['not_evaluated']==10
    assert summary['misses']==[r for r in summary['rows'] if r['status']=='RED']
    assert all(r['actual'] is not None and r['target'] is not None for r in summary['misses'])
    assert card['target'] is None and card['status']=='NO_TARGET'
    if mid=='M05':
        assert not card['department_comparisons'] and not card['target_records']
        assert 'not an M05 target' in summary['scope']
        html=card_html(card)
        target_section=html.split('data-category="target"')[1].split('</section>')[0]
        assert 'M05: no annual policy' in target_section and 'M04 monthly departments ≤ 1.00%' in target_section
        assert 'M04 monthly target ≤ 1.00%' in html
    if mid=='M09':
        assert 'D00 + D10' in summary['scope']
        assert all(r['variance']>0 for r in summary['misses'])
        assert sum(r['actual'] for r in summary['rows'])==card['value']


def test_status_summary_preserves_missing_and_protected_populations():
    items=[dict(id='A',status='GREEN',actual=D(94),target=D(94)),
           dict(id='B',status='RED',actual=D(93),target=D(94)),
           dict(id='C',status='NOT_EVALUATED',actual=None,target=D(94)),
           dict(id='D',status='NO_TARGET',actual=D(95),target=None)]
    result=performance_summary(items,title='Fixture',metric='M13',kind='target',scope='fixture')
    assert (result['achieved'],result['missed'],result['not_evaluated'])==(1,1,2)
    assert result['misses']==[items[1]]
    with pytest.raises(ValueError,match='Duplicate'):
        performance_summary(items+items[:1],title='',metric='',kind='',scope='')
    with pytest.raises(ValueError,match='Invalid'):
        performance_summary([items[0] | dict(actual=None)],title='',metric='',kind='',scope='')


def test_missed_lists_are_authorized_escaped_and_not_success_lists(release):
    from html import escape
    from src.scorecard_ui import performance_html
    summary=next(c for c in release[3]['cards'] if c['metric']=='M13')['department_performance']
    html=performance_html(summary)
    for r in summary['rows']:
        assert (escape(r['label']) in html)==(r['status']=='RED')
    bad=summary | dict(misses=[dict(label='<script>bad</script>',actual=D(90),target=D(94))]*4)
    rendered=performance_html(bad)
    assert '<script>' not in rendered and '&lt;script&gt;' in rendered
    assert '<details' in rendered and '2 more missed departments' in rendered


def test_decision_signals_never_imply_target_compliance(release):
    from src.scorecard_ui import factual_signal, summary_html
    cards={c['metric']:c for c in release[3]['cards']}
    assert 'Workforce movement: +14 employees' in factual_signal(cards['M01'])
    assert 'context dependent' in factual_signal(cards['M01'])
    assert 'Profit decreased by INR 7,140,667.63' in factual_signal(cards['M17'])
    assert 'Margin decreased by 8.49 percentage points' in factual_signal(cards['M18'])
    assert 'Overdue exposure: INR 27,110,866.00' in factual_signal(cards['M21'])
    assert 'Observation unavailable' in factual_signal(cards['M21'] | dict(value=None))
    assert 'unchanged' in factual_signal(cards['M18'] | dict(trend=cards['M18']['trend'] | dict(delta=D(0))))
    text=summary_html(release[3])
    assert 'Attendance: 7 achieved / 2 missed / 1 not evaluated' in text
    assert 'Payroll: 3 over-budget groups' in text and 'Worsening MoM:' in text
    assert 'No official company target or amber policy' in text


def test_print_exceptions_keep_values_and_additional_notice(release):
    from src.scorecard_ui import performance_html
    cards={c['metric']:c for c in release[3]['cards']}
    text=performance_html(cards['M13']['department_performance']).split('class="pq15-print-misses"')[1]
    assert 'Actual 92.43%' in text and 'Actual 88.87%' in text and 'Target 94.00%' in text
    text=performance_html(cards['M09']['department_performance']).split('class="pq15-print-misses"')[1]
    assert 'Overspend INR 214,404.24' in text and 'Budget INR 20,787,000.00' in text
    assert '+1 additional exceptions; full list in dashboard' in text
    text=performance_html(cards['M22']['department_performance'])
    assert 'All evaluated departments achieved their targets.' in text
    # Distinct source targets must remain visibly distinct, rather than averaged.
    p=cards['M13']['department_performance']
    rows=[r | dict(target=D(90) if i==0 else D(94)) for i,r in enumerate(p['rows'])]
    text=card_html(cards['M13'] | dict(department_performance=p | dict(rows=rows)))
    assert '90.00%–94.00% (varies by department)' in text


def test_governed_rollup_propagates_missing_components_and_grain(release):
    authority, _, _, _ = release
    with duckdb.connect(str(authority.database),read_only=True) as con:
        con.execute(COMPANY_SQL)
        assert con.execute('SELECT count(*) FROM (SELECT metric,month FROM pq15_company_metrics GROUP BY ALL HAVING count(*)<>1)').fetchone()[0] == 0
        assert con.execute("SELECT value FROM pq15_company_metrics WHERE metric='M05' ORDER BY month LIMIT 1").fetchone()[0] is None
        assert str(con.execute('DESCRIBE pq15_company_metrics').fetchall()[2][1]) == 'DECIMAL(38,12)'


def test_movement_strip_uses_verified_values_and_no_causes(release):
    p=release[3]
    assert p['changes'] == movements(p['cards']) and len(p['changes']) <= 3
    assert all('MoM' in s for s in p['changes'])
    assert movements([]) == ['No comparable nonzero movements in the authorized KPIs.']


@pytest.mark.parametrize('cached_interface_missing',[False,True])
def test_real_executive_page_imports_and_initializes(release,monkeypatch,cached_interface_missing):
    """Run the real page with both current and pre-update presentation modules."""
    from streamlit.testing.v1 import AppTest
    import src.scorecard_ui as ui
    authority,_,_,_=release
    monkeypatch.setattr('src.workforce_runtime.company_resource',lambda:authority)
    monkeypatch.delenv('PULSEIQ_LOCAL_OWNER',raising=False)
    monkeypatch.delenv('PULSEIQ_OWNER_TOKEN',raising=False)
    if cached_interface_missing:
        # A long-lived Streamlit worker can retain the older module object.
        monkeypatch.delattr(ui,'summary_html')
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=300).run()
    app.switch_page('pages/12_Executive_scorecard.py').run()
    assert not app.exception, [e.message for e in app.exception]
    assert not any('<article class="pq15-card"' in e.proto.body for e in app.get('html'))
    app.text_input(key='pq15_token').set_value((authority.parent/'owner_token.txt').read_text().strip()).run()
    assert not app.exception, [e.message for e in app.exception]
    html=''.join(e.proto.body for e in app.get('html'))
    assert html.count('<article class="pq15-card"')==8
    assert 'Department performance' in html and 'Attendance: 7 achieved / 2 missed / 1 not evaluated' in html
    assert 'Department monthly attrition targets (M04)' in html
    assert 'Department budget performance' in html
    assert len([b for b in app.button if b.label.startswith('Explore ')])==8
    assert app.selectbox(key='pq15_month').value==date(2026,9,1)
    app.selectbox(key='pq15_month').set_value(date(2026,7,1)).run()
    assert not app.exception, [e.message for e in app.exception]
    html=''.join(e.proto.body for e in app.get('html'))
    assert html.count('<article class="pq15-card"')==8
    assert 'July 2026' in html and 'Attendance: 5 achieved / 4 missed / 1 not evaluated' in html


@pytest.mark.parametrize('mid,mutation',[
    ('M01',"SELECT * FROM official.reporting_metrics.m01 WHERE department_id<>'D01'"),
    ('M13',"SELECT * REPLACE(CASE WHEN department_id='D01' THEN NULL ELSE numerator END AS numerator) FROM official.reporting_metrics.m13"),
    ('M22',"SELECT * REPLACE(CASE WHEN team_id='T01' THEN NULL ELSE numerator END AS numerator) FROM official.reporting_metrics.m22"),
    ('M09',"SELECT * REPLACE(NULL::DECIMAL(38,2) AS value) FROM official.reporting_metrics.m09"),
])
def test_incomplete_constituents_never_become_partial_company_actual(release,mid,mutation):
    authority=release[0]
    with duckdb.connect() as con:
        path=str(authority.database).replace("'","''")
        con.execute(f"ATTACH '{path}' AS official (READ_ONLY)")
        con.execute('CREATE SCHEMA reporting')
        con.execute('CREATE SCHEMA reporting_metrics')
        con.execute('CREATE VIEW reporting.dim_department AS SELECT * FROM official.reporting.dim_department')
        for metric in SPECS:
            query=mutation if metric==mid else 'SELECT * FROM official.reporting_metrics.'+metric.lower()
            con.execute('CREATE VIEW reporting_metrics.'+metric.lower()+' AS '+query)
        con.execute(COMPANY_SQL)
        assert con.execute("SELECT value FROM pq15_company_metrics WHERE metric=? AND month='2026-09-01'",[mid]).fetchone()[0] is None
