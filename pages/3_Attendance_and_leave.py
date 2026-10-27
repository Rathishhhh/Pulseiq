"""PQ-06 presentation: authenticated aggregate services only."""
from html import escape
import streamlit as st

from src.attendance_calendar import REGIONAL_LIMITATION
from src.attendance_charts import charts, fallback_observations, insights, number, reason_text
from src.attendance_reporting import CompanyAttendanceService
from src.metric_governance import Denied
from src.workforce_charts import month_label
from src.workforce_runtime import company_resource, local_owner_session

st.title('Attendance & leave trends')
st.caption('PulseIQ Analytics | Attendance, approved requests and source-supplied company calendar')
st.html('''<style>
[class*="st-key-pq06_kpi_"] [data-testid="stMetricLabel"] p {
 white-space: normal; overflow: visible; text-overflow: clip; min-height: 2.5rem;
}
[class*="st-key-pq06_kpi_"] [data-testid="stMetricValue"] {
 white-space: normal; overflow: visible; text-overflow: clip;
 overflow-wrap: anywhere; font-size: clamp(1.1rem, 1.8vw, 1.7rem);
}
@media(max-width:600px) {
 [data-testid="stHorizontalBlock"]:has(.st-key-pq06_kpi_attendance_rate) {
  display: grid !important; grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
  gap: .55rem !important;
 }
 [data-testid="stHorizontalBlock"]:has(.st-key-pq06_kpi_attendance_rate) > [data-testid="stColumn"] {
  width: auto !important; min-width: 0 !important; flex: 1 1 0% !important;
 }
 :is(.st-key-pq06_chart_0,.st-key-pq06_chart_2,.st-key-pq06_chart_5,
     .st-key-pq06_chart_6,.st-key-pq06_chart_7) .scatterlayer .textpoint:not(:nth-child(3n+1)),
 :is(.st-key-pq06_chart_2,.st-key-pq06_chart_6,.st-key-pq06_chart_7)
     .barlayer .point:not(:nth-child(3n+1)) text.bartext {
  display:none !important;
 }
}
</style>''')
mode=st.radio('Reporting dataset',['Cleaned Company Data','Synthetic Demonstration'],horizontal=True,key='pq06_mode')


@st.cache_resource(ttl=3600,show_spinner=False)
def synthetic_resource():
    from src.attendance_demo import provision_attendance_demo
    return provision_attendance_demo()


def methodology():
    with st.expander('Methodology and source limitations',expanded=True):
        st.markdown('''Attendance rate (M13) = (present days + 0.5 × unpaid half-days) ÷ employee scheduled days.
Work-from-home days are already included in present days. Paid leave is not present.
Late-arrival rate (M14) = late check-ins ÷ present days. Overtime is recorded attendance hours.

**Approved leave days by request start month:** only Approved requests, using recorded source duration and the
supplied historical employee key. Cross-month requests stay in their starting month. A request crossing a
version boundary does not establish the department on every leave day. Recorded durations can disagree with
calendar working days. The reviewed 26-week maternity spans use a weekday-equivalent duration; no verified
policy requires company-holiday deductions. Approved requests, including future end dates, are not proof of leave taken.
For company review, privacy-safe leave-type groups are available. Department observations use a fixed
partition with a protected complementary remainder. A selection splitting that remainder is withheld.

Calendar working days use the supplied working-day, weekend and holiday indicators. They are counted once
per calendar month; employee schedules can differ because they describe individual scheduled exposure,
including partial months and schedules the calendar does not explain. Calendar counts never replace M13's
denominator. Unknown, contradictory or derived future flags are unavailable, rather than presumed working days.

A long weekend is at least three consecutive verified non-working days containing a source-flagged holiday.
Monthly indicators count runs overlapping that month; do not sum them to count distinct runs. Incomplete
calendar boundaries cannot certify a run. Holiday markers are calendar context, not daily attendance observations
or evidence of causation. Holiday completeness is unverified.

Company results require authentication, fresh intact reporting evidence, explicit attendance/leave source checks,
and exact quantitative privacy witnesses. The overall company gate remains visible and separate. Unresolved
warning-affected attendance cells are withheld. Verified exit-month schedules retain their source quantities;
other warnings are not cleared. Existing workforce approval alone is insufficient.
Unavailable values remain gaps. Synthetic values never become company results.''')
        st.info(REGIONAL_LIMITATION)


try:
    if mode=='Synthetic Demonstration':
        st.info('SYNTHETIC DEMONSTRATION | Generated controlled data, not company findings. The unchanged full 14-check quality gate is required.')
        with st.spinner('Validating the synthetic attendance product…'):
            service,caller=synthetic_resource()
    else:
        authority=company_resource()
        caller=local_owner_session(authority)
        if caller is None:
            token=st.text_input('Company access token',type='password',key='pq06_owner_token')
            if not token:
                st.info('Sign in to request company attendance information. Company data can remain unavailable after sign-in when verification or quality checks block release.')
                methodology();st.stop()
            caller=authority.authenticate(token)
        service=CompanyAttendanceService(authority)
    meta=service.query(caller,catalog_only=True)
    a,b,c=st.columns([1,1,2])
    with a:
        start=st.selectbox('From month',meta['months'],index=meta['months'].index(meta['default_start']),format_func=month_label,key='pq06_from')
    with b:
        end=st.selectbox('Through month',meta['months'],index=len(meta['months'])-1,format_func=month_label,key='pq06_through')
    labels=dict(meta['departments'])
    with c:
        selected=st.multiselect('Departments',list(labels),default=list(labels),format_func=labels.get,key='pq06_departments')
    if start>end or not selected:
        st.info('Choose an ordered month range and at least one authorized department.')
        methodology();st.stop()
    product=service.query(caller,start=start,end=end,departments=selected)
except Denied as exc:
    reason=str(exc)
    messages={
        'STALE_REPORTING_VERIFICATION':'Company reporting verification is older than 24 hours. Attendance values and filters are unavailable until the owner refreshes verification through the documented procedure.',
        'PQ06_FULL_QUALITY_BLOCKED':'The full company quality gate blocks PQ-06. Workforce-only review approval does not authorize attendance and leave.',
        'PQ06_SCOPED_QUALITY_BLOCKED':'The attendance and leave source checks have not passed. No values are released from this reporting area.',
        'PQ06_JOINT_PRIVACY_WITHHELD':'The complete attendance-and-leave product cannot pass joint disclosure checks. Values, totals, filters and insights are withheld.',
        'HOST_OWNER_AUTHENTICATION_REQUIRED':'Sign in through the configured company host or the existing local owner launcher to request company data.'}
    st.warning(messages.get(reason,'Attendance information is unavailable for this request. Authentication, freshness, integrity and privacy checks must all pass.'))
    methodology();st.stop()
except Exception:
    st.error('Attendance information could not be prepared. No values released. Inspect the private application logs.')
    methodology();st.stop()

st.caption(f"Selected period: {month_label(start)} – {month_label(end)} | Observation cut-off: {product['cutoff']:%d %b %Y} | {'Synthetic verification' if product['synthetic'] else 'Internal review, not production certification'}")
if not product['synthetic']:
    counts=product['global_quality']
    st.info(f"PQ-06 attendance & leave source checks passed; each displayed output passed quantitative disclosure checks. Separately, the overall company-quality gate remains {product['global_gate']} — {counts['PASS']} PASS / {counts['FAIL']} FAIL / {counts['NOT_EVALUATED']} NOT_EVALUATED. Current AI data remains unavailable; this is scoped internal review, not full-company approval.")
totals=product['totals']
fallbacks=fallback_observations(product)
all_departments={d for d,_ in product['departments']}
selected_scope=('all authorized department groups' if set(selected)==all_departments
    else ', '.join(labels[d] for d in selected))
for col,key,label,kind in zip(st.columns(5),
        ['attendance_rate','late_arrivals','late_rate','overtime_hours','leave_days'],
        ['Attendance rate','Late-arrival events','Late-arrival rate','Recorded overtime hours','Approved leave days¹'],
        ['ratio','count','ratio','hours','count']):
    with col:
        with st.container(border=True,key=f'pq06_kpi_{key}'):
            value=totals[key]
            card_label=label
            scope_note=None
            if value is None and key=='late_rate' and fallbacks['late_rate'] is not None:
                observation=fallbacks['late_rate']
                value=observation['late_rate']
                card_label=f"Late-arrival rate · {month_label(observation['month'])}"
                scope_note=(f"Authorized monthly observation for {selected_scope}; "
                    'not the selected-period company total.')
            elif value is None and key=='overtime_hours' and fallbacks['overtime_hours'] is not None:
                observation=fallbacks['overtime_hours']
                value=observation['overtime_hours']
                card_label=f"Recorded overtime · {observation['label']} · {month_label(observation['month'])}"
                scope_note='Authorized department-month observation; not a total for the selected period or company.'
            st.metric(card_label,number(value,kind),help=reason_text(totals['calculation_status'][key]))
            if totals[key] is None:
                st.caption(scope_note or reason_text(totals['calculation_status'][key]))
st.caption('¹ Approved leave days by request start month; recorded duration, not leave taken.')
if any(totals[field] is None for field in ['attendance_rate','late_arrivals','late_rate','overtime_hours','leave_days']):
    st.caption('Unavailable values are withheld by source or disclosure checks. They are not zero; some narrower reporting selections may be authorized.')
st.subheader('Three unusual attendance months, where supported')
st.caption('Ranked by largest absolute month-over-month percentage-point change among consecutive authorized observations; ties use chronological order. Prior-year comparisons use only available selected observations.')
findings=insights(product)
for finding in findings:
    st.markdown('- '+finding)
if len(findings)<3:
    st.info(f'{len(findings)} comparable findings are supported by this selection. Three require enough consecutive authorized monthly observations; unavailable months are not interpolated.')
items=charts(product)
st.caption('Phone layouts space monthly data labels for readability. Tap any point or bar for its exact value; all calendar counts are also listed below.')
for offset in range(0,len(items),2):
    for position,(col,(title,insight,figure)) in enumerate(zip(st.columns(2),items[offset:offset+2]),start=offset):
        with col:
            with st.container(border=True,key=f'pq06_chart_{position}'):
                st.markdown('<h3 class="chart-title">'+escape(title)+'</h3>',unsafe_allow_html=True)
                st.plotly_chart(figure,width='stretch',config={'displaylogo':False})
                st.markdown('<p class="takeaway">'+escape(insight)+'</p>',unsafe_allow_html=True)
st.subheader('Monthly calendar context')
st.dataframe([{'Month':month_label(r['month']),'Calendar working days':r['working_days'],
    'Source-flagged holidays':r['holiday_count'],'Weekend days':r['weekend_days'],
    'Long weekends overlapping month':r['long_weekends'],'Calendar status':r['status']} for r in product['calendar']['monthly']],
    hide_index=True,width='stretch')
comparison=totals['calendar_comparison']
if comparison is None:
    st.info('The employee-schedule comparison is unavailable for this selection. Calendar counts are not a substitute for scheduled employee-days.')
else:
    st.markdown(f"**Calendar versus recorded schedules:** {comparison['equal']:,} of {comparison['employee_months']:,} employee-month records match the full-month company-calendar working-day count; {comparison['below']:,} are lower and {comparison['above']:,} are higher. M13 retains recorded scheduled days.")
if product['calendar']['long_weekends']:
    st.caption('Source-supported long weekends: '+ '; '.join(f"{r['start']:%d %b}–{r['end']:%d %b %Y} ({r['days']} non-working days)" for r in product['calendar']['long_weekends']))
methodology()
