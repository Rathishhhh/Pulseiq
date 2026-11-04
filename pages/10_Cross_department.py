"""PQ-13 comparison at an authenticated, authorized aggregate boundary."""
import csv
import io
from html import escape
import streamlit as st
from src.workforce_runtime import company_resource,local_owner_session
from src.cross_department_reporting import CompanyCrossDepartmentService
from src.cross_department_charts import comparison_chart
from src.payroll_metrics import money
from src.metric_governance import Denied

st.title('Cross-Department Impact',anchor='pq13-impact')
st.caption('PulseIQ Analytics | Compare workforce cost, overtime pressure and retention · INR')
st.html('''<style>
#pq13-impact{color:inherit}
.st-key-pq13_page [data-testid="stVerticalBlock"]{background:transparent !important}
div.st-key-pq13_page.st-key-pq13_page[data-testid="stVerticalBlock"]{border:0 !important;padding:0}
.st-key-pq13_page [data-testid="stMetricValue"]{font-size:clamp(1rem,1.7vw,1.7rem)}
body:has(.st-key-pq13_page) h1,.st-key-pq13_page h3,.st-key-pq13_page [data-testid="stMetricValue"]{color:inherit}
body:has(.st-key-pq13_page) [data-testid="stCaptionContainer"]{color:inherit !important;opacity:.9}
body:has(.st-key-pq13_page) [data-testid="stCaptionContainer"] p{color:inherit !important;opacity:1}
body:has(.st-key-pq13_page) [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] [data-testid="stMetric"]),
body:has(.st-key-pq13_page) [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] [data-testid="stPlotlyChart"]){background:light-dark(#FFFFFF,#262730) !important}
.pq13-selection{display:none}
@media(max-width:767px){
 .st-key-pq13_page [data-testid="stMetricValue"]{font-size:1.3rem}
 .st-key-pq13_departments [data-tag]{display:none !important}
 .pq13-selection{display:block;line-height:1.6;overflow-wrap:anywhere}
 .pq13-selection summary{cursor:pointer;font-weight:600}
 .pq13-selection li{white-space:normal}
}
</style>''')
try:
    authority=company_resource();caller=local_owner_session(authority)
    if caller is None:
        token=st.text_input('Company access token',type='password',key='pq13_token')
        if not token:st.info('Sign in to view authorized department aggregates.');st.stop()
        caller=authority.authenticate(token)
    service=CompanyCrossDepartmentService(authority);meta=service.query(caller,catalog_only=True)
    names=dict(meta['departments']);months=meta['months']
    left,right=st.columns(2)
    start=left.selectbox('From month',months,index=len(months)-1,format_func=lambda d:d.strftime('%b %Y'),key='pq13_start')
    end=right.selectbox('Through month',months,index=len(months)-1,format_func=lambda d:d.strftime('%b %Y'),key='pq13_end')
    departments=st.multiselect('Department groups',list(names),default=list(names),format_func=names.get,key='pq13_departments')
    selected_names=''.join(f'<li>{escape(names[k])}</li>' for k in departments)
    st.html(f'<details class="pq13-selection"><summary>Selected departments: {len(departments)} of {len(names)} groups</summary><ul>{selected_names}</ul></details>')
    if start>end:st.info('Choose a through month on or after the from month.');st.stop()
    if not departments:st.info('Select at least one department group.');st.stop()
    # Validate authentication, receipts, freshness and signed history on every rerun.
    service.validate_cache(caller)
    cache_key=(authority.generation.name,service._code,start,end,tuple(departments))
    cached=st.session_state.get('pq13_aggregate')
    with st.spinner('Checking authorized department comparisons…'):
        if cached and cached[0]==cache_key:p=cached[1]
        else:
            p=service.query(caller,start=start,end=end,departments=departments)
            st.session_state['pq13_aggregate']=(cache_key,p)
except Denied as exc:
    st.warning('Reporting is withheld: '+str(exc).replace('_',' ').title()+'. Use the documented owner workflow to refresh validated evidence.');st.stop()

fmt=lambda v,precision=2:'Protected / missing' if v is None else f'{v:,.{precision}f}'
with st.container(key='pq13_page'):
    st.caption(f"{start:%b %Y} – {end:%b %Y} · {len(departments)} selected groups · Data through 30 Sep 2026 · Verified {p['evaluated_at']}")
    t=p['totals']
    leave_card=(('Approved leave days',fmt(t['leave_days'],1)) if t['leave_days'] is not None else
                ('Leave intensity comparisons available',f"{sum(r['leave_days_per_head'] is not None for r in p['comparison'])} / {len(p['comparison'])}"))
    cards=[('Employer cost',money(t['employer_cost'])),('Overtime cost',money(t['overtime_cost'])),
           leave_card,('Authorized department-months',str(len(p['monthly'])))]
    for i in (0,2):
        for box,(label,value) in zip(st.columns(2),cards[i:i+2]):box.metric(label,value)
    st.caption('Overtime is already included in employer cost. Protected monthly cells withhold dependent totals; they are never dropped or replaced with zero.')
    if t['leave_days'] is None:
        days_available=sum(r['leave_days'] is not None for r in p['comparison'])
        intensity_available=sum(r['leave_days_per_head'] is not None for r in p['comparison'])
        st.caption(f'Approved leave totals available: {days_available} of {len(p["comparison"])} groups. Per-head intensity comparisons available: {intensity_available} of {len(p["comparison"])}. Leave totals require authorized categories in every selected month; intensity also requires each ending-headcount denominator. Small contributor groups, fixed complementary pools or a protected monthly denominator can withhold a comparison. Protected means unavailable, not zero. A longer period does not remove monthly privacy restrictions.')
    st.subheader('Cost, overtime and attrition comparison')
    theme=st.context.theme.type or st.get_option('theme.base')
    figure,mode,omitted=comparison_chart(p,dark=theme=='dark')
    if mode=='bubble':
        st.caption('Bubble area = selected employer cost. X = overtime cost per paid employee-month; Y = exits per opening employee-month (%). Hover to identify each department. Single-month values are official monthly M04; ranges show a denominator-weighted monthly rate, not cumulative or annual attrition.')
        if omitted:st.caption(f'{omitted} selected groups have a protected or missing comparison component and are omitted from this chart; their available measures remain in the tables.')
    elif mode=='department_bubbles':
        st.caption('Department comparison alternative: released attrition rates have no variation, or the complete comparison is protected. X = overtime cost per paid employee-month; each row identifies a department; bubble area = employer cost. Hover shows the authorized attrition rate or its protected status. This avoids overlapping departments at an identical attrition value.')
        if omitted:st.caption(f'{omitted} groups have no authorized overtime-cost comparison and remain in the tables.')
    else:
        st.info('Cost comparison alternative: a bubble plot would add no meaningful spread for this selection, or required components are protected. Employer cost remains visible; overtime and attrition are available in the hover and tables where authorized.')
    st.plotly_chart(figure,width='stretch',key='pq13_comparison',config=dict(displayModeBar=False))
    st.caption('Correlation does not establish causation. Staffing shortages, workload, seasonality, role mix and management factors can influence overtime and attrition together. No causal effect is estimated.')
    st.subheader('What the selected data shows')
    st.caption('Findings compare authorized values only. A highest released value is not a claim about protected departments; unavailable comparisons are not ranked.')
    for finding in p['findings']:st.write('• '+finding)
    if len(p['findings'])<3:st.caption('This selection supports fewer than three distinct numerical findings; no additional conclusion is invented.')
    st.subheader('Department comparison')
    st.caption('Ranges use sums for money and days, and ratios of summed components for intensity. An employee-month counts a person once in each reporting month; it is not a distinct-person count across the range. Swipe tables horizontally on phones.')
    def view(r,monthly=False):
        out={'Department':r['label']}
        if monthly:
            out.update({'Month':r['month'].strftime('%b %Y'),'Opening HC':fmt(r['headcount_start'],0),'Ending HC':fmt(r['headcount_end'],0),'Average HC':fmt(r['average_headcount'],1),'Hires':fmt(r['hires'],0)})
        else:out.update({'Opening employee-months':fmt(r['headcount_start_months'],0),'Ending headcount-months':fmt(r['headcount_end_months'],0)})
        out.update({'Employer cost INR':money(r['employer_cost']),'Gross pay INR':money(r['gross_pay']),'Overtime hours':fmt(r['overtime_hours'],1),
          'Overtime cost INR':money(r['overtime_cost']),'Overtime INR / paid employee-month':fmt(r['overtime_cost_per_paid_employee']),
          'Approved leave days':fmt(r['leave_days'],1),'Leave days / head-month':fmt(r['leave_days_per_head'],3),'Exits':fmt(r['exits'],0),'Attrition %':fmt(r['attrition_pct'],3)})
        if monthly:out['Availability']='; '.join(f"{k.replace('_',' ').title()}: {v.replace('_',' ').capitalize()}" for k,v in r['status'].items() if v!='AVAILABLE') or 'Available'
        return out
    st.dataframe([view(r) for r in p['comparison']],hide_index=True,width='stretch')
    st.subheader('Monthly combined measures')
    st.dataframe([view(r,True) for r in p['monthly']],hide_index=True,width='stretch',height=390)
    export=[view(r,True) for r in p['monthly']];buffer=io.StringIO();writer=csv.DictWriter(buffer,fieldnames=list(export[0]));writer.writeheader();writer.writerows(export)
    st.download_button('Download authorized monthly comparison',buffer.getvalue(),file_name='pulseiq_department_month.csv',mime='text/csv')
    with st.expander('Authorized leave totals and availability'):
        st.caption('These are the existing released values for the selected departments and period. An authorized day total can remain useful when a per-head denominator is protected; no alternative denominator is substituted.')
        st.dataframe([{'Department':r['label'],'Approved leave days':fmt(r['leave_days'],1),'Leave days / head-month':fmt(r['leave_days_per_head'],3),
          'Availability':'Days and intensity available' if r['leave_days_per_head'] is not None else 'Days available; per-head comparison protected' if r['leave_days'] is not None else 'Leave total protected / unavailable'} for r in p['comparison']],hide_index=True,width='stretch')
    with st.expander('Definitions, privacy and reconciliation'):
        st.write('Private analytical key: department_id + calendar month. Four feeds are aggregated separately, then left joined to their observed-key union. The private view retains all 81 headcount months; dashboard controls cover the 18 payroll/attendance months. The fixed authorized financial partition combines D00 + D10 as Other departments. Source IDs remain stable internally; filters cannot split protected groups.')
        st.write('M09 employer cost and M07 gross pay reuse PQ-09. Overtime cost is recorded payroll overtime_pay; hours are the independent attendance overtime_hours. Overtime cost per head uses verified paid employees (M10 denominator). Leave includes Approved requests only, uses recorded days, and follows the existing PQ-06 request-start month and historical employee_key attribution. All days of a cross-month request remain in its start month, including partial days when recorded. This is a request measure, not days consumed within a month. Attendance leave is not added again.')
        st.write('Leave days per head = approved request-start days / M01 ending headcount. Average headcount = (opening + ending) / 2 is context only. M04 = exits / opening headcount × 100, with ten opening employees. M01–M03 use the existing five-person and historical count inference guard. Attrition is additionally withheld when its components could expose protected counts. Overtime pay requires five paid employees and either zero or five positive contributors; attendance and leave retain the complete PQ-06 quantitative protections. Null and zero denominators produce no rate.')
        st.success(f"Selected employer cost agrees exactly with PQ-09: difference {money(p['reconciliation']['payroll_difference'])}. PQ-09 reference status: {p['reconciliation']['pq09_status']}.")
        st.caption(f"{p['protected_cells']} sensitive monthly cells are protected or missing. Scoped internal review only. Global quality gate: {p['global_gate']}; the current AI-feed limitation remains. The PQ-13 answer-key reconciliation is documented separately in docs/pq13_cross_department.md; a PQ-09 match is not a PQ-13 reference match.")
