"""PQ-10 management dashboard; all business values come from an authorized service."""
from decimal import Decimal
from collections import Counter
import streamlit as st
from src.workforce_runtime import company_resource,local_owner_session
from src.budget_reporting import CompanyBudgetService
from src.budget_metrics import KPIS,summarize
from src.budget_charts import charts,findings
from src.payroll_metrics import money
from src.metric_governance import Denied

st.title('Budget vs Actual & KPI Targets')
st.caption('PulseIQ Analytics | Authenticated company review • Source budget baseline')
st.html('<style>.st-key-pq10_cards [data-testid="stMetricValue"]{font-size:clamp(1rem,1.6vw,1.65rem)} @media(max-width:767px){.st-key-pq10_cards [data-testid="stMetricValue"]{font-size:1.6rem}}</style>')
try:
    authority=company_resource();caller=local_owner_session(authority)
    if caller is None:
        token=st.text_input('Company access token',type='password',key='pq10_token')
        if not token:st.info('Sign in to view authorized aggregate reporting.');st.stop()
        caller=authority.authenticate(token)
    service=CompanyBudgetService(authority);meta=service.query(caller,catalog_only=True)
    names=dict(meta['departments']);months=meta['months']
    with st.expander('Reporting filters',expanded=False):
        departments=st.multiselect('Department groups',list(names),default=list(names),format_func=names.get,key='pq10_departments')
        a,b=st.columns(2)
        with a:start=st.selectbox('From month',months,index=months.index(meta['start']),format_func=lambda d:d.strftime('%b %Y'),key='pq10_start')
        with b:end=st.selectbox('Through month',months,index=months.index(meta['end']),format_func=lambda d:d.strftime('%b %Y'),key='pq10_end')
        kpis=st.multiselect('KPIs',list(KPIS),default=list(KPIS),format_func=lambda k:KPIS[k]['label'],key='pq10_kpis')
        tolerance=st.selectbox('Amber tolerance multiplier',[0,1,2,3,4,5],index=1,key='pq10_tolerance',help='Discretionary display tolerance; source targets remain unchanged. Zero gives strict target comparisons.')
    if not departments:st.info('Select at least one department group.');st.stop()
    if start>end:st.info('Choose a through month on or after the from month.');st.stop()
    # Session-local aggregate cache, reached only after fresh authentication,
    # source receipts and signed-history checks on every rerun.
    service.validate_cache(caller)
    cache_key=(authority.generation.name,service._code,start,end,tuple(departments),tuple(kpis),tolerance)
    cached=st.session_state.get('pq10_authorized_aggregate')
    with st.spinner('Reconciling budget, payroll and governed KPI releases…'):
        if cached and cached[0]==cache_key:p=cached[1]
        else:
            p=service.query(caller,start=start,end=end,departments=departments,kpis=kpis,amber_scale=Decimal(tolerance))
            st.session_state['pq10_authorized_aggregate']=(cache_key,p)
except Denied as exc:
    st.warning('Reporting is withheld: '+str(exc).replace('_',' ').title()+'. Refresh validated evidence using the documented owner workflow.');st.stop()

st.caption(f"{start:%b %Y} – {end:%b %Y} • {len(departments)} authorized groups • Full source coverage: Apr 2025–Sep 2026")
st.markdown('**Variance = Actual − Budget.** Positive = overspend; negative = underspend. Variance % = total variance ÷ total budget × 100. Actual uses validated **M09 employer cost**.')
t=p['totals'];summary=p['kpi_summary']
with st.container(key='pq10_cards'):
    cards=st.columns(3)
    for box,label,value in zip(cards,['Payroll Budget','Actual Employer Cost','Budget Variance'],[money(t['budget']),money(t['actual']),money(t['variance'])]):
        with box:st.metric(label,value)
    cards=st.columns(3)
    for box,label,value in zip(cards,['Budget Variance %','Groups Over Budget','KPI Targets Met / Evaluated'],['Undefined' if t['variance_pct'] is None else f"{t['variance_pct']:+.2f}%",f"{p['departments_over']} / {len(departments)}",f"{summary['met']} / {summary['evaluated']}"]):
        with box:st.metric(label,value)
st.caption('Source budget includes Executive Office. Other departments is the existing fixed privacy pool; its budget and cost include every member exactly once.')
for text in findings(p):st.write('• '+text)

sort=st.radio('Rank departments by',['INR variance','Variance %'],horizontal=True,key='pq10_sort')
for title,figure in charts(p,sort):
    st.subheader(title);st.plotly_chart(figure,width='stretch',config=dict(displayModeBar=False))
st.caption('The default priority is INR overspend. Percentage ranking is a separate comparison; ratios are recomputed from summed amounts. Zero budgets have no variance %. Missing budgets remain missing.')

st.subheader('KPI target scorecard')
st.caption('Each observation compares a source department × month × KPI to its own target. Legal & Compliance targets apply to D10; selecting the financial Other departments group includes these comparisons. D00 has no source target. Pooled actuals remain in the detailed table below. Multi-month summaries count statuses, never average rates. Tasks describe the supplied sample feed.')
symbols={'GREEN':'🟢 On target','AMBER':'🟠 Near target','RED':'🔴 Outside tolerance','NO_TARGET':'— No comparable target','NOT_EVALUATED':'— Actual protected / absent'}
cols=st.columns(2)
for i,k in enumerate(kpis):
    s=summarize(r for r in p['scorecard'] if r['kpi']==k)
    with cols[i%2]:st.metric(KPIS[k]['label'],f"{s['met']} / {s['evaluated']} met",help=f"{s['amber']} amber; {s['red']} red; {s['no_target']} no target; {s['not_evaluated']} actual protected/absent")
matrix=[]
for key,label in meta['departments']:
    if key not in departments:continue
    row={'Department':next((r['label'] for r in p['scorecard'] if r['key']==key),label)}
    for k in kpis:
        s=summarize(r for r in p['scorecard'] if r['key']==key and r['kpi']==k)
        row[{'attendance':'Attendance','overtime':'Overtime','attrition':'Attrition','tasks':'Tasks'}[k]]=f"{s['met']}G · {s['amber']}A · {s['red']}R / {s['evaluated']}" if s['evaluated'] else 'No target' if s['no_target'] else 'Protected / absent'
    matrix.append(row)
st.markdown('**Department status matrix — counts of monthly comparisons**')
st.caption('G = green / on target; A = amber / near target; R = red / outside tolerance. The number after / is the evaluated monthly count. Scroll tables horizontally on small screens.')
st.dataframe(matrix,hide_index=True,width='stretch')
view_month=st.selectbox('Inspect monthly KPI actuals and targets',[m for m in months if start<=m<=end],index=len(p['trend'])-1,format_func=lambda d:d.strftime('%b %Y'),key='pq10_inspect')
def score_rows(items):
    reasons={'AVAILABLE':'Validated actual','AVAILABLE_SAMPLE_FEED':'Sample task feed','PQ06_QUANTITATIVE_PRIVACY':'Attendance privacy protection',
        'M04_POPULATION_BELOW_TEN':'M04 opening population below ten',
        'M03_COUNT_RECONSTRUCTION':'Rate would reconstruct a protected M03 exit count',
        'M03_COUNT_RECONSTRUCTION_OR_HISTORY':'Protected exit-count reconstruction or count history',
        'COUNT_HISTORY_INFERENCE':'Historical count inference protection',
        'JOINT_INTEGER_ATTENDANCE_WITNESSES':'Native rate passed joint individual-attendance protection',
        'COMPLEMENT_ATTENDANCE_COORDINATE_FIXED':'Native rate would fix an individual attendance component',
        'COMPLEMENT_ATTENDANCE_RATE_FIXED':'Native rate would fix an individual attendance rate',
        'NATIVE_ATTENDANCE_COORDINATE_FIXED':'Individual attendance component would be fixed',
        'NATIVE_ATTENDANCE_RATE_FIXED':'Individual attendance rate would be fixed',
        'INTEGER_WITNESS_NOT_PROVEN':'Joint privacy proof could not be established',
        'POOLED_ZERO_OVERTIME_NO_NEW_DISCLOSURE':'Zero overtime already implied by the authorized pool',
        'OVERTIME_COMPLEMENT_PRIVACY':'Native overtime ratio would require a complementary payroll proof',
        'OVERTIME_SMALL_PAYING_COHORT_OR_SOURCE_GAP':'Small overtime-paying cohort or missing source',
        'NO_APPLICABLE_TEAM_OR_SPRINT':'No applicable team or sprint','PQ08_NATIVE_CELL_MINIMUM':'Small team-sprint task population',
        'NO_SOURCE_DATA':'No source actual'}
    target_reasons={'CONFIGURED':'Configured source target','PARTIAL_POOLED_TARGET_COVERAGE':'Target does not cover the complete pool','SOURCE_TARGET_NOT_CONFIGURED':'Source target not configured'}
    return [dict(Department=r['label'],Month=r['month'].strftime('%b %Y'),KPI=KPIS[r['kpi']]['label'],
        Actual=('No applicable source tasks' if r['reason']=='NO_APPLICABLE_TEAM_OR_SPRINT' else 'Privacy protected') if r['actual'] is None else f"{r['actual']:.4f}%",Target='Source target missing' if r['target'] is None else f"{r['target']:.4f}%",
        Status=symbols[r['status']],Actual_basis=reasons.get(r['reason'],r['reason'].replace('_',' ').title()),Target_basis=target_reasons[r['target_reason']]) for r in items]
st.dataframe(score_rows(r for r in p['scorecard'] if r['month']==view_month),hide_index=True,width='stretch',height=330)
st.caption('Green meets the source target; amber misses by at most the display tolerance; red misses by more. Higher is better for attendance and task completion; lower is better for overtime and attrition. Default amber widths: attendance 1 pp, overtime 0.1 pp, attrition 0.1 pp, tasks 5 pp, multiplied by the selected setting. These widths are configurable engineering choices, not source targets.')
st.info('Target coverage: only D10 task completion lacks a source target (nine default months); D10 also has no applicable team or sprint. D00 has no target row. Financial pooling stays unchanged. D10 attendance rates require a joint proof protecting the small complementary group; M04 requires ten opening employees. A rate that reconstructs a protected M03 exit count is withheld separately. Missing targets and privacy restrictions have distinct explanations.')

st.subheader('Management actions')
if p['recommendations']:
    for i,r in enumerate(p['recommendations'],1):st.markdown(f"**{i}.** {r['text']}")
else:st.write('No positive overspend in this selection. Review vacancies, output and service levels before treating underspend as efficiency; no overspending recommendation is fabricated.')

st.subheader('Could an outdated budget change the interpretation?')
st.write('The source budget is the original comparison baseline. The supplied data does not establish its approval history, a hiring-freeze date or an approved revision. A freeze can reduce spending through vacancies without improving performance. Ask Finance and HR for funded positions, freeze decisions and delivery outcomes before calling underspend a saving.')
with st.expander('Optional hypothetical baseline scenario'):
    reduction=st.slider('Hypothetical reduction in source budget (%)',0,50,0,key='pq10_scenario')
    scenario=t['budget']*(1-Decimal(reduction)/100) if t['budget'] is not None else None
    st.write(f"Original source budget: {money(t['budget'])}. Hypothetical baseline: {money(scenario)}. Actual minus scenario: {money(t['actual']-scenario) if scenario is not None and t['actual'] is not None else 'Undefined'}.")
    st.caption('Illustrative sensitivity only. No freeze, vacancy count or approved revised budget is inferred. The source comparison, rankings and KPI targets above remain unchanged.')

def finance_rows(items):
    return [dict(Department=r.get('label','Selected company'),Month=r['month'].strftime('%b %Y') if 'month' in r else 'Selected period',
        Budget=money(r['budget']),Actual=money(r['actual']),Variance=money(r['variance']),Variance_pct='Undefined' if r['variance_pct'] is None else f"{r['variance_pct']:.6f}%",Status=r['classification'].replace('_',' ').title(),Budget_basis={'AVAILABLE':'Source budget','ZERO_BUDGET':'Zero source budget','MISSING_BUDGET':'Missing budget row'}[r['budget_status']]) for r in items]
with st.expander('Exact authorized financial values'):
    st.dataframe(finance_rows(p['ranking']),hide_index=True,width='stretch')
    st.dataframe(finance_rows(p['monthly']),hide_index=True,width='stretch')
with st.expander('Full monthly KPI verification and configured source targets'):
    st.dataframe(score_rows(p['scorecard']),hide_index=True,width='stretch')
    st.dataframe(p['configured_targets'],hide_index=True,width='stretch')
with st.expander('Authorized pooled KPI actuals — no complete-pool target'):
    st.caption('These D00 + D10 actuals are retained for useful reporting. D10 targets are never assigned to this different population. They are excluded from target coverage counts.')
    st.dataframe(score_rows(p['pooled_actuals']),hide_index=True,width='stretch')
with st.expander('Definitions, privacy and reconciliation'):
    st.write('M13 = (present days + 0.5 × unpaid half days) / scheduled days; targets are converted from fractions to percent. M11 = overtime pay / full employer cost × 100. M04 = monthly exits / opening headcount × 100, with at least ten opening employees; an additional safeguard protects reconstructable small M03 exit counts. M22 = Done / non-cancelled tasks × 100; teams map through dim_team.department_id, and whole sprints belong to their end month. Rates use underlying components, never an average of team percentages.')
    st.write('Official minima: M09, M11 and M13 five employees; M04 ten employees; M22 five tasks per native team-sprint. Existing attendance, attrition and task safeguards are reused. Overtime additionally requires either zero paying contributors or at least five: a small known paying cohort could otherwise have its aggregate pay inferred from M11 and released employer cost. No individual payroll, identifiers, role filters or raw downloads are delivered.')
    st.success(f"Exact reconciliation to PQ-09 for matching filters: difference {money(p['reconciliation']['difference'])}. Four invalid payroll records remain excluded. PQ-09 official reference status: {p['reconciliation']['pq09']}.")
    st.caption(f"Dependency-scoped authenticated internal review; global quality gate {p['global_gate']}. The unrelated unavailable AI feed prevents production certification. Source budgets and targets pass schema, key, date, range, workbook and raw-ingestion checks in the additive PQ-10 warehouse.")
