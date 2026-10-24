"""Dashboard: authorized aggregate API only; no raw or warehouse access."""

from html import escape
import streamlit as st

from src.metric_governance import Denied
from src.workforce_charts import distribution, flows, month_label, summarize, trend
from src.workforce_runtime import demo_resource, official_status

st.title('Workforce & headcount')
st.caption('PulseIQ Analytics · People and organisation')
mode=st.radio('Reporting dataset',['Cleaned Company Data','Synthetic Demonstration'],horizontal=True)
if mode=='Cleaned Company Data':
    from src.company_dashboard import render_company
    render_company()
    st.stop()

st.info('SYNTHETIC DEMONSTRATION · Generated verification data, not company results. As of 30 Sep 2026. All five CEO questions use governed aggregates.')
try:
    with st.spinner('Validating the synthetic governed product and its full quality gate…'):
        service,caller=demo_resource()
        available=service.query(caller)
    st.caption(f"Synthetic full gate: {available['quality']} · Minimum group size: {available['minimum']} · Safe across the complete published history and all supported selections")
    months=available['months']
    a,b,c=st.columns([1,1,2])
    with a:
        start=st.selectbox('From month',months,format_func=month_label,key='from_month')
    with b:
        end=st.selectbox('Through month',months,index=len(months)-1,format_func=month_label,key='through_month')
    labels=dict(available['departments'])
    with c:
        departments=st.multiselect('Departments',list(labels),default=list(labels),
                                  format_func=labels.get,key='departments')
    if start>end:
        st.warning('Choose a start month on or before the end month.')
        st.stop()
    product=service.query(caller,start=start,end=end,departments=departments)
except Denied:
    st.error('The synthetic demonstration could not pass its release checks. No workforce values are available. Restart the app to provision a fresh demonstration if its approval has expired.')
    st.stop()
except Exception:
    st.error('The synthetic demonstration could not be prepared. No workforce values released. Inspect the private application logs.')
    st.stop()

if not departments:
    st.info('Select at least one authorized department to display workforce metrics.')
    st.stop()
s=summarize(product)
st.caption(f"Selected period: {month_label(start)} – {month_label(end)} · {len(departments)} departments · Headcount and mix use the selected ending month; hires and exits cover the full selected period.")
cards=st.columns(4)
for col,label,value,help_text in zip(cards,
        ['Month-end employees','Change from opening','Hires in period','Exits in period'],
        [f"{s['headcount']:,}",f"{s['change']:+,}",f"{s['hires']:,}",f"{s['exits']:,}"],
        ['M01 · Active on the selected month end.','Closing M01 less M01 before the selected period.',
         'M02 · Distinct employees at the hire event.','M03 · Distinct employees at the exit event.']):
    with col:
        with st.container(border=True):
            st.metric(label,value,help=help_text)

def chart(item):
    title,takeaway,figure=item
    with st.container(border=True):
        st.subheader(title)
        st.markdown('<p class="takeaway">'+escape(takeaway)+'</p>',unsafe_allow_html=True)
        st.plotly_chart(figure,width='stretch',config={'displaylogo':False})

for left,right in [(trend(product),flows(product)),
                   (distribution(product,'department_name'),distribution(product,'location_tier')),
                   (distribution(product,'work_mode'),distribution(product,'employee_level'))]:
    a,b=st.columns(2)
    with a:
        chart(left)
    with b:
        chart(right)
st.caption('Metric lineage: official M01 / M02 / M03 views; mix is a reconciled, synthetic-only governed extension. No individual employee records are exposed.')
with st.expander('View exact displayed totals'):
    st.dataframe([{'Month':month_label(r['month']),'Employees':r['headcount'],
                   'Hires':r['hires'],'Exits':r['exits']} for r in s['monthly']],
                 hide_index=True,width='stretch')
