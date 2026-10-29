"""PQ-09: authenticated governed payroll and reference reconciliation."""
import streamlit as st
from src.payroll_reporting import CompanyPayrollService
from src.payroll_charts import charts,findings
from src.payroll_metrics import money
from src.payroll_reconciliation import FINANCE_EXPLANATION
from src.workforce_runtime import company_resource,local_owner_session
from src.metric_governance import Denied

st.title('Payroll Cost & Reconciliation')
st.html('<style>.st-key-pq09_kpis [data-testid="stMetricValue"] {font-size:clamp(1rem,1.45vw,1.45rem)} @media(max-width:767px){.st-key-pq09_kpis [data-testid="stMetricValue"] {font-size:1.5rem}}</style>')
st.caption('PulseIQ Analytics | Cleaned Company Data · Authenticated internal review')
st.write('Gross earnings, take-home pay and employer cost by payroll month, historical department and role.')
try:
    authority=company_resource();caller=local_owner_session(authority)
    if caller is None:
        token=st.text_input('Company access token',type='password',key='pq09_owner_token')
        if not token:st.info('Sign in to view authorized aggregate payroll reporting.');st.stop()
        caller=authority.authenticate(token)
    service=CompanyPayrollService(authority);meta=service.query(caller,catalog_only=True)
    names=dict(meta['departments']);months=meta['months']
    selected=st.multiselect('Authorized department groups',list(names),default=list(names),format_func=names.get,key='pq09_departments')
    a,b=st.columns(2)
    with a:start=st.selectbox('From month',months,index=months.index(meta['start']),format_func=lambda d:d.strftime('%b %Y'),key='pq09_start')
    with b:end=st.selectbox('Through month',months,index=months.index(meta['end']),format_func=lambda d:d.strftime('%b %Y'),key='pq09_end')
    if not selected:st.info('Select at least one authorized department group.');st.stop()
    if start>end:st.info('Choose a through month on or after the from month.');st.stop()
    with st.spinner('Checking payroll metrics and disclosure history…'):
        product=service.query(caller,start=start,end=end,departments=selected)
except Denied as exc:
    messages={'STALE_REPORTING_VERIFICATION':'Reporting verification is older than 24 hours. Refresh it using the documented owner procedure.',
        'PQ09_SCOPED_QUALITY_BLOCKED':'A required payroll quality check has not passed; payroll reporting is withheld.',
        'PQ09_GOVERNED_MISMATCH':'Payroll components do not reconcile to governed metrics; reporting is withheld.'}
    st.warning(messages.get(str(exc),'Verified, authorized payroll reporting is unavailable for this request.'));st.stop()

st.caption(f"{start:%b %Y} – {end:%b %Y} | {', '.join(names[k] for k in selected)} | Data cutoff: 30 {product['cutoff']:%B %Y}")
st.caption('Valid, historically attributed payroll only. Other departments is a fixed privacy-safe pooled group; its members cannot be selected separately.')
c=product['totals']
with st.container(key='pq09_kpis'):boxes=st.columns(4)
for box,label,field in zip(boxes,('Gross Payroll','Net Payroll','Employer Cost','Cost Per Employee'),('gross','net','employer','cost_per_employee')):
    with box:st.metric(label,money(c[field]))
if c['status']!='AVAILABLE':st.info('Payroll sums: '+c['status'].replace('_',' ').lower()+'. Withheld values are not zero.')
if c['rate_status']=='PAYROLL_DISCLOSURE_RESTRICTED':st.info('Cost per employee is withheld because its underlying salary blocks do not pass the financial disclosure check. Unavailable is not zero.')
st.caption('Official M10 is department × month: employer cost ÷ distinct verified payroll employees. A multi-month selection uses the selected-period extension: total employer cost ÷ distinct payroll employees across the whole selection. It is cumulative period cost per person, not average monthly salary. Part-month joiners are included; no positive-pay filter is added.')

st.subheader('Three numerical findings')
observations=findings(product)
for i,text in enumerate(observations,1):st.markdown(f'**{i}.** {text}')
if len(observations)<3:st.info('Fewer than three numerical findings are authorized for this selection.')
for i,(title,figure) in enumerate(charts(product)):
    st.subheader(title);st.plotly_chart(figure,width='stretch',key=f'pq09_chart_{i}',config=dict(displayModeBar=False))
    if i==2:
        for row in product['comparison']:
            if row['rate_status']!='AVAILABLE':
                st.info(row['label']+': '+row['rate_reason']+' Unavailable values are not zero.')
        st.caption('Each displayed group passes the five-person minimum and salary-block checks. Payroll employee counts can differ from closing headcount; that difference does not provide the payroll amount of the differing cohort. Monthly M10 values are included in the exact values table.')
    if title=='Payroll Cost by Role':
        st.caption('Historical roles use the payroll employee version. Small role groups share a fixed pool across every source month; its members cannot be selected separately. Each disclosed department–role–month block has at least five verified payroll employees. Role cost per employee is not released.')
        if any(r['status']!='AVAILABLE' for r in product['roles']):
            st.info('Some role payroll blocks remain privacy-restricted. The displayed breakdown may be incomplete; withheld values are not zero and no restricted residual is shown.')
        with st.expander('Exact authorized role-level values'):
            st.dataframe([dict(Role=r['role'],Department=r['department'],Gross_Payroll=money(r['gross']),Net_Payroll=money(r['net']),Employer_Cost=money(r['employer']),Availability=r['status'].replace('_',' ').title()) for r in product['roles']],hide_index=True,width='stretch')
st.caption('Values are INR; k = thousand, m = million. Hover or open the values table for exact amounts. Gaps are unavailable observations, not zero. Higher employee cost alone does not imply lower performance.')
with st.expander('Exact authorized values'):
    st.caption('Company-month aggregates')
    st.dataframe([dict(Month=r['month'].strftime('%b %Y'),Gross=money(r['gross']),Net=money(r['net']),Employer=money(r['employer']),Payroll_employees=r['payroll_employees'],Cost_per_employee=money(r['cost_per_employee']),Availability=r['status'].replace('_',' ').title()) for r in product['trend']],hide_index=True,width='stretch')
    st.caption('Selected-period department extension when multiple months are selected')
    st.dataframe([dict(Department=r['label'],Gross=money(r['gross']),Net=money(r['net']),Employer=money(r['employer']),Payroll_employees=r['payroll_employees'],Cost_per_employee=money(r['cost_per_employee']),Rate_availability=r['rate_status'].replace('_',' ').title(),Reason=r['rate_reason']) for r in product['comparison']],hide_index=True,width='stretch')
    st.caption('Official M10: department × month. Other departments is the existing pooled-group extension.')
    st.dataframe([dict(Department=r['label'],Month=r['month'].strftime('%b %Y'),Employer=money(r['employer']),Payroll_employees=r['payroll_employees'],M10_cost_per_head=money(r['cost_per_employee']),Availability=r['rate_status'].replace('_',' ').title()) for r in product['monthly_comparison']],hide_index=True,width='stretch')
st.subheader('Payroll reconciliation')
reconciliation=product['reconciliation']
if reconciliation['status']=='MATCH':st.success('MATCH · Selected company totals reconcile exactly to the official PQ-09 monthly reference. Difference: INR 0.00 for gross, net and employer cost.')
else:st.info('Official reference comparison: '+reconciliation['status'].replace('_',' ').lower()+'. '+reconciliation.get('explanation','No unverified reference is described as a match.'))
if reconciliation['rows']:
    with st.expander('Monthly and selected-period reference comparisons'):
        st.dataframe([dict(Period=r['period'],Measure=r['metric'].title(),Calculated=money(r['calculated']),
            Reference=money(r['reference']),Difference=money(r['difference']),Status=r['status']) for r in reconciliation['rows']],hide_index=True,width='stretch')
with st.expander('Definitions, exclusions and privacy'):
    st.markdown('**M07:** sum gross pay, including overtime and variable pay. **M08:** sum recorded net pay after employee deductions. **M09:** sum gross pay plus employer PF and ESI. **M10:** employer cost divided by distinct payroll employees at department × month. The selected-period extension pools numerators and counts distinct identities across months; it never averages monthly or departmental ratios.')
    if reconciliation['status']=='MATCH':st.write(FINANCE_EXPLANATION)
    else:st.write('The source contains two exact business-key duplicates and two records with unresolved employee references. Existing quality rules exclude them from the reporting population and retain their original evidence separately.')
    st.write('The official minimum is five employees per reporting group. Additional financial safeguards retain fixed monetary blocks, safe role pools and protected complements so individual payroll cannot be reconstructed from supported totals, ratios or filters. Small employment-count differences may be inferred; they do not disclose that cohort’s payroll. The existing reporting correction reconciles all 18 payroll months to ledger salary accounts; no balancing entry was added for this dashboard.')
    st.caption(f"Payroll-scoped checks pass. Global quality gate: {product['global_gate']}; the unavailable current AI feed is separate from payroll. This is authorized internal review, not production certification. No individual salary records or identifiers are delivered to the browser.")
