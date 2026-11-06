"""PQ-15 founder review; business definitions stay in the governed service."""
from html import escape
from pathlib import Path

import streamlit as st

from src.workforce_runtime import company_resource, local_owner_session
from src.metric_governance import Denied
from src.scorecard_reporting import CompanyScorecardService
import src.scorecard_ui as _scorecard_ui

# A worker opened before this interface was added may retain the older module.
# Refresh only the stateless presentation module; governance/services stay loaded.
if not hasattr(_scorecard_ui, 'summary_html'):
    from importlib import reload
    reload(_scorecard_ui)
from src.scorecard_ui import card_html, detail_context, detail_state, summary_html


st.html('<style>' + (Path(__file__).resolve().parents[1] / 'assets/scorecard.css').read_text() + '</style>')
try:
    authority = company_resource()
    caller = local_owner_session(authority)
    if caller is None:
        token = st.text_input('Company access token', type='password', key='pq15_token')
        if not token:
            st.info('Sign in to view authorized company aggregates.')
            st.stop()
        caller = authority.authenticate(token)
    service = CompanyScorecardService(authority)
    meta = service.query(caller, catalog_only=True)
    if 'pq15_month' not in st.session_state and st.session_state.get('pq15_return_month') in meta['months']:
        st.session_state['pq15_month'] = st.session_state['pq15_return_month']
    with st.container(key='pq15_controls'):
        month = st.selectbox('Executive reporting month', meta['months'], index=len(meta['months'])-1,
                             format_func=lambda m: m.strftime('%b %Y'), key='pq15_month')
        st.caption('Print this page with Ctrl+P → A4 landscape → 100% scale → headers/footers off. Internal review; handle exported copies as company information.')
    service.validate(caller)
    cache_key = (meta['generation'], service._code, month)
    cached = st.session_state.get('pq15_authorized_product')
    with st.spinner('Validating company metrics, native targets and disclosure history…'):
        if cached and cached[0] == cache_key:
            product = cached[1]
        else:
            product = service.query(caller, month=month)
            st.session_state['pq15_authorized_product'] = (cache_key, product)
except Denied as exc:
    st.warning('Executive reporting is withheld: ' + str(exc).replace('_', ' ').title() +
               '. Refresh validated reporting using the documented owner workflow.')
    st.stop()

theme = st.get_option('theme.base') or 'light'
st.html(f'<div class="st-key-pq15_{escape(theme)}"></div>')


def navigate(card):
    # Apply after Streamlit completes the old page's widget cleanup.
    st.session_state['pq15_pending_detail_state'] = detail_state(card, product['detail_sprints'])
    # Retain a non-widget copy when Streamlit cleans up page-specific widgets.
    st.session_state['pq15_return_month'] = month
    st.switch_page(card['page'])


with st.container(key='pq15_report'):
    st.html(f'''<div class="pq15-heading"><div class="eyebrow">PULSEIQ ANALYTICS / ZENITH NOVA TECHNOLOGIES</div>
    <h1>Executive company health</h1><p>{month:%B %Y} · Company aggregates · Observed data through 30 Sep 2026</p></div>
    ''')
    st.html(summary_html(product))
    for start in (0,4):
        columns = st.columns(4)
        for column, card in zip(columns,product['cards'][start:start+4]):
            with column, st.container(key='pq15_card_' + card['metric']):
                st.html(card_html(card))
                if st.button('Explore ' + card['label'] + ' →', key='pq15_link_' + card['metric'],
                             help=detail_context(card)):
                    navigate(card)
    changed = ''.join('<p>• ' + escape(line) + '</p>' for line in product['changes'])
    st.html('<section class="pq15-changes"><h2>What changed since last month?</h2>' + changed +
            '<p>Largest absolute movement within rates, money and counts; movements do not establish causes. Payroll and headcount changes need business context.</p></section>')
    st.html(f'''<p class="pq15-footnote">M05 uses a trailing 12-month window. M18 retains its official name but uses net profit, including interest. M21 is a fixed snapshot, with no historical trend. M22 is a sample feed.</p>
    <p class="pq15-footnote">Authenticated internal review · Global quality gate: {escape(product['global_gate'])} (current AI feed limitation) · Verification: {escape(product['evaluated_at'])} · No forecasts in headline actuals.</p>''')

with st.container(key='pq15_trace'):
    with st.expander('Definitions, exact values, target records and detail-page context'):
        st.write('Explicit company targets are absent for all eight KPIs. Source targets cover department-month attendance, overtime, monthly attrition and tasks. Task completion has complete target coverage of its supplied sample feed: its derived benchmark weights each department target by eligible tasks, using the same whole-sprint end-month population as the actual. It is not an approved whole-company goal. Attendance lacks a target for Executive Office; monthly attrition targets do not apply to rolling annual attrition.')
        st.write('Green means the source target is met, including equality. Red means missed. Amber has no official source threshold and is therefore unused. Missing targets and protected actuals are unscored.')
        for card in product['cards']:
            st.markdown(f"**{card['metric']} · {card['label']}** — {card['definition']}")
            st.write(f"View: {card['source_view']}; grain: {card['official_grain']}; official unit: {card['official_unit']}; minimum: {card['minimum'] or 'not applicable'}.")
            st.write(f"Selected month: {month}; source window: {card['source_start']} to {card['source_end']}; exact authorized actual: {card['value']}; previous: {card['previous']}.")
            st.write(card['formula'] + ' · ' + card['status_rule'])
            st.write('Target lineage: ' + card['target_view'] + ' · field: ' + str(card['target_field']) + ' · department records: ' + str(len(card['target_records'])))
            st.write('Detail: ' + card['destination'] + ' · ' + detail_context(card))
            if card['caveat']:
                st.caption(card['caveat'])
            if card.get('benchmark'):
                st.write('Derived benchmark: ' + str(card['benchmark']['target']) + '% · ' +
                         card['benchmark']['scope'] + ' · ' + card['benchmark']['status'] + ' · ' + card['benchmark']['rule'])
            if card.get('department_performance'):
                p = card['department_performance']
                st.write(p['title'] + ' · ' + p['scope'])
        st.dataframe(product['target_records'], hide_index=True, width='stretch')
        st.dataframe([dict(Department=r['label'],Metric=r['metric'],Month=r['month'],Actual_pct=r['actual'],
                           Target_pct=r['target'],Status=r['status'],Reason=r['reason'])
                      for r in product['department_comparisons']], hide_index=True, width='stretch')
        st.caption('Native actuals retain all PQ-10 disclosure checks. M13 targets convert fractions to percent. Task targets use whole sprint end months; D10 has no task target or applicable team. Supporting M04 rates use monthly exits / opening headcount and never score M05. Payroll baseline comes from metrics.budget_payroll_dept_month and is not a KPI target or a documented approved plan. Financial comparisons retain the authorized D00 + D10 Other departments pool.')
    st.page_link('pages/7_Budget_vs_actual.py', label='Investigate payroll budget and department targets')
