"""PQ-07: actual departures and separately labelled, authorized predictions."""
import streamlit as st
from src.attrition_reporting import CompanyAttritionService
from src.attrition_charts import charts,findings,number,risk_chart
from src.workforce_runtime import company_resource,local_owner_session
from src.workforce_charts import month_label
from src.metric_governance import Denied

st.title('Attrition Analytics')
st.caption('PulseIQ Analytics | Actual employee departures, tenure and responsibly labelled predictions')
st.caption('Cleaned Company Data • Authenticated internal review')
try:
    authority=company_resource();caller=local_owner_session(authority)
    if caller is None:
        token=st.text_input('Company access token',type='password',key='pq07_owner_token')
        if not token:
            st.info('Sign in to request company attrition information.');st.stop()
        caller=authority.authenticate(token)
    service=CompanyAttritionService(authority)
    meta=service.query(caller,catalog_only=True)
    a,b,c=st.columns([1,1,2])
    with a:start=st.selectbox('From month',meta['months'],index=meta['months'].index(meta['default_start']),format_func=month_label,key='pq07_from')
    with b:end=st.selectbox('Through month',meta['months'],index=meta['months'].index(meta['default_end']),format_func=month_label,key='pq07_through')
    labels=dict(meta['departments'])
    with c:selected=st.multiselect('Departments',list(labels),default=list(labels),format_func=labels.get,key='pq07_departments')
    if start>end or not selected:
        st.info('Choose an ordered month range and at least one authorized department.');st.stop()
    with st.spinner('Loading authorized company reporting…'):
        product=service.query(caller,start=start,end=end,departments=selected)
except Denied as exc:
    reasons={
        'UNAUTHENTICATED':'Company attrition information is unavailable for this request.',
        'HOST_OWNER_AUTHENTICATION_REQUIRED':'Sign in through the configured company host or existing local owner launcher.',
        'STALE_REPORTING_VERIFICATION':'Reporting verification is older than 24 hours. The owner must refresh it through the documented procedure.',
        'PQ07_SOURCE_QUALITY_BLOCKED':'Required employee, headcount or history source checks have not passed.',
        'PQ07_GOVERNED_RECONCILIATION_FAILED':'Attrition inputs do not reconcile to the governed views; reporting is withheld.',
        'DISCLOSURE_HISTORY_INTEGRITY':'Signed disclosure history could not be verified.',
    }
    st.warning(reasons.get(str(exc),'Verified, authorized attrition information is unavailable for this request.'))
    st.stop()

st.caption(f'Selected period: {month_label(start)} – {month_label(end)} | {len(selected)} authorized department group(s)')
st.info(f"Actual departures | Scoped source validation passed. Global quality gate: {product['global_gate']}; this internal review is not production certification.")
totals=product['totals'];cards=st.columns(3)
for box,label,field,percent in zip(cards,
    ('Employee exits','Weighted monthly attrition','Voluntary exits'),('exits','rate','voluntary'),(False,True,False)):
    with box:st.metric(label,number(totals[field],percent))
st.caption('Attrition is Σ governed M04 exits ÷ Σ monthly opening headcount × 100. Across multiple months this is an exposure-weighted monthly rate, not a cumulative period rate or an average of department percentages. M03 requires 5 contributors; M04 requires an opening population of at least 10.')
if totals['voluntary'] is None:st.caption('Voluntary KPI: privacy restricted for this exact selection; no estimated or zero value is substituted.')

st.subheader('Three numerical findings')
observations=findings(product)
for i,text in enumerate(observations,1):st.markdown(f'**{i}.** {text}')
if len(observations)<3:st.info(f'{len(observations)} authorized numerical findings are available for this selection. Broaden the period or department selection to obtain three; protected values are not inferred.')

st.subheader('Actual employee departures')
figures=charts(product)
for offset in (0,2,4):
    columns=st.columns(2)
    for index in (offset,offset+1):
        title,explanation,figure=figures[index]
        with columns[index-offset]:
            st.markdown(f'### {title}')
            st.caption(explanation)
            if figure is None:
                if 'percentage' in title and all(r['rate_status']=='ZERO_DENOMINATOR' for r in (product['monthly'] if index==1 else product['departmental'])):
                    st.info('Not defined: opening headcount is zero for this selection.')
                else:st.info('Privacy restricted for this selection. Broader authorized selections may provide results; unavailable observations are not zeros.')
            else:st.plotly_chart(figure,use_container_width=True,key=f'pq07_chart_{index}')
with st.expander('Monthly values and availability'):
    st.dataframe([dict(Month=month_label(r['month']),Exits=number(r['exits']),
        Attrition=number(r['rate'],True),Status=r['rate_status']) for r in product['monthly']],hide_index=True,use_container_width=True)

st.divider()
st.subheader('Predicted, not certain')
st.info('Predicted attrition risk is an estimate that can support investigation and conversations. It is not a certain future outcome and must not be used as an automatic decision about an individual.')
risk=product['risk'];st.caption(risk['explanation'])
if risk['status']!='AVAILABLE':
    st.warning('Prediction reporting is blocked by source quality or authorization.')
    if risk.get('historical_count'):
        st.caption(f"{risk['historical_count']:,} recovered historical records are dated {risk['historical_as_of']:%d %b %Y}. They remain archival and are not displayed as current predictions.")
else:
    st.caption(f"Historical prediction snapshot: {risk['as_of']:%B %d, %Y} | Model: {risk['model']} | M27 minimum group size: {product['minimum']['M27']}")
    st.caption('These source-supplied historical estimates describe risk of leaving within 12 months of the snapshot. They are not actual exits, newly generated predictions or evidence of current risk. The current-feed quality gate remains unchanged.')
    st.plotly_chart(risk_chart(risk),use_container_width=True,key='pq07_risk_chart')
    if risk.get('partial_groups_restricted'):st.info('Part of this department selection splits a protected prediction group. Safe whole groups remain visible; the partial group is withheld.')
st.caption('Risk reporting shows authorized groups only: no names, employee IDs, individual scores or personal prediction reasons. Four-person groups are withheld; the official M27 minimum is 10, stricter than the general five-person minimum. Predictions do not establish a cause, timing or certainty of a future departure.')

with st.expander('Definitions and privacy'):
    st.markdown('Actual exits follow the event-effective SCD employee version, matching M03. Opening headcount and numerator components reconcile to M04. Tenure uses calendar-year anniversaries between hire and exit, with leap-day anniversaries clipped to 28 February. Voluntary/other counts are supplied by the headcount fact; individual exit reasons are not inferred. Fixed October–September category blocks and protected complementary departments prevent smaller categories being reconstructed by switching filters. Signed disclosure history is shared with the existing dashboards. Missing, invalid, zero-denominator and privacy-restricted results retain distinct service statuses.')
