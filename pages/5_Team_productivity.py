"""PQ-08: governed team delivery, with fair-comparison context."""
import streamlit as st
from src.productivity_reporting import CompanyProductivityService
from src.productivity_charts import charts, findings, number
from src.workforce_runtime import company_resource, local_owner_session
from src.metric_governance import Denied

st.title('Team Productivity')
st.caption('PulseIQ Analytics | Cleaned Company Data · Authenticated internal review')
st.caption('Company-provided sample task-board feed · 16 teams · 38 sprints · Not a live board')
try:
    authority=company_resource();caller=local_owner_session(authority)
    if caller is None:
        token=st.text_input('Company access token',type='password',key='pq08_owner_token')
        if not token:st.info('Sign in to view authorized team delivery reporting.');st.stop()
        caller=authority.authenticate(token)
    service=CompanyProductivityService(authority);meta=service.query(caller,catalog_only=True)
    teams={t['team_id']:t for t in meta['teams']};sprints={p['sprint_id']:p for p in meta['sprints']}
    a,b=st.columns([1,2])
    with a:team=st.selectbox('Team',list(teams),format_func=lambda k:teams[k]['team_name'],key='pq08_team')
    with b:selected=st.multiselect('Sprints',list(sprints),default=meta['selected_sprints'],
        format_func=lambda k:f"{sprints[k]['sprint_name']} · {sprints[k]['start_date']:%d %b %Y} – {sprints[k]['end_date']:%d %b %Y}",key='pq08_sprints')
    if not selected:st.info('Select at least one sprint. No data is substituted for an empty selection.');st.stop()
    with st.spinner('Validating governed task metrics and disclosure history…'):
        product=service.query(caller,team=team,sprints=selected)
except Denied as exc:
    messages={'UNAUTHENTICATED':'Company productivity information is unavailable for this request.',
        'STALE_REPORTING_VERIFICATION':'Reporting verification is older than 24 hours. Refresh it using the documented owner procedure.',
        'PQ08_RECONCILIATION_FAILED':'Task calculations do not reconcile to governed views; reporting is withheld.',
        'PQ08_INVALID_SOURCE':'Task inputs failed scoped source validation; reporting is withheld.',
        'PQ08_SOURCE_QUALITY_BLOCKED':'Required task, reference or freshness quality checks have not passed.'}
    st.warning(messages.get(str(exc),'Verified, authorized team productivity reporting is unavailable for this request.'));st.stop()

c=product['totals'];periods=product['trend']
st.caption(f"{teams[team]['team_name']} | {len(periods)} selected sprint(s), {periods[0]['start_date']:%d %b %Y} – {periods[-1]['end_date']:%d %b %Y}")
st.caption(f"Reference team size: {teams[team]['active_members']} members (snapshot, not historical capacity). Selected sprints: {', '.join(str(n) for n in sorted({r['working_days'] for r in periods}))} working days each. Work mix: "+(', '.join(f'{k} {v:,}' for k,v in sorted(c['work_mix'].items())) if c['work_mix'] is not None else 'restricted'))
boxes=st.columns(5)
for box,label,field,unit in zip(boxes,('Completed points','Cycle time','On-time delivery','Blocked tasks','Reopened tasks'),
    ('velocity','cycle','on_time','blocked','reopened'),('',' days','%','','')):
    with box:st.metric(label,number(c[field],unit))
    if c[field] is None:st.caption(f"{label}: {c['statuses'][field].replace('_',' ').lower()}.")
st.caption('Points sum the selected sprints for this team. Cycle time and on-time rate pool governed numerators and Done-task denominators; percentages are not averaged. Blocked is recorded status; reopened counts distinct non-cancelled tasks with ≥1 reopen, not reopen events.')

st.subheader('Three numerical findings')
observations=findings(product)
for i,text in enumerate(observations,1):st.markdown(f'**{i}.** {text}')
if len(observations)<3:st.info('This selection has fewer than three authorized numerical findings; unavailable values are not inferred.')

st.subheader('Selected team: sprint delivery')
figures=charts(product)
for offset in (0,2):
    cols=st.columns(2)
    for j in (0,1):
        with cols[j]:
            title,figure=figures[offset+j];st.markdown(f'### {title}')
            st.plotly_chart(figure,use_container_width=True,key=f'pq08_chart_{offset+j}')
st.caption('Friction series can overlap. Blocked and reopened are recorded task attributes, not historical daily status transitions. Overdue means unfinished, non-cancelled work past due at the source cutoff, 30 September 2026; sprint grouping identifies the assigned sprint, not when it became overdue.')

st.subheader('Team comparisons in the selected sprints')
st.caption('All authorized teams use the same sprint selection. Blue highlights the selected team. Team selection scopes the KPIs and trends; it changes the highlight here. Comparisons are ordered by team identifier, not ranked by points.')
cols=st.columns(2)
for j in (0,1):
    with cols[j]:
        title,figure=figures[4+j];st.markdown(f'### {title}');st.plotly_chart(figure,use_container_width=True,key=f'pq08_chart_{4+j}')
st.info('Is a team with the highest velocity and most reopens necessarily healthier? No. Story points use team-local estimation scales and must not be compared across teams. Read reliability, cycle time, rework, work type, sprint length and staffing context together; none alone establishes team health.')
with st.expander('Values, workload and fair-comparison context'):
    st.caption('Reference members are a dimension snapshot, not historical staffing or a capacity denominator. Work-type counts include assigned cancelled tasks for workload context. Reopened, blocked and overdue counts exclude cancelled work.')
    st.dataframe([dict(Team=r['team_name'],Reference_members=r['active_members'],Assigned=r['assigned'],Done=r['done'],
        Cancelled=r['cancelled'],Blocked=r['blocked'],Reopened=r['reopened'],Overdue_at_cutoff=r['overdue'],
        On_time=number(r['on_time'],'%'),Cycle=number(r['cycle'],' days'),Work_mix=str(r['work_mix'])) for r in product['comparison']],hide_index=True,use_container_width=True)
    st.dataframe([dict(Sprint=r['sprint_name'],Points=r['velocity'],Done=r['done'],On_time_done=r['on_time_done'],
        Cycle_days_sum=r['cycle_days'],On_time=number(r['on_time'],'%'),Cycle=number(r['cycle'],' days'),
        Blocked=r['blocked'],Reopened=r['reopened'],Overdue=r['overdue'],Availability=str(r['statuses'])) for r in periods],hide_index=True,use_container_width=True)
with st.expander('Definitions, source quality and privacy'):
    st.markdown('**M24 velocity:** sum story points of Done tasks in each assigned sprint. **M25 cycle time:** mean completed date minus started date, in calendar days, for Done tasks. **M23 on-time:** Done by sprint end ÷ all Done tasks × 100. Due dates must match sprint end. **M22 completion:** Done ÷ non-cancelled tasks. Cancelled tasks are excluded from delivery and unfinished-work counts; they are not treated as failures. Reopened tasks count once when the supplied reopen count is positive; a currently Done reopened task contributes points and cycle time once. No reopen chronology or blocking duration is invented.')
    st.markdown('Minimum populations are five tasks at the team × sprint grain; on-time and cycle require five Done tasks. M24 has no official population minimum and is restricted internal; this dashboard additionally requires five assigned tasks. Selections combine whole native cells only. If a constituent cell is unsafe, its measure remains withheld in totals; switching filters cannot subtract it from a released total. No task IDs, employee identifiers or names are exposed. Zero is a measured zero; missing source, zero denominator and privacy restriction have separate availability statuses.')
    st.caption(f"Scoped task checks and governed reconciliation passed. Global quality gate: {product['global_gate']}; this authenticated internal review does not change production certification or the current AI-feed gate. Twenty invalid source tasks remain quarantined and excluded. Employee assignment-effective history is unresolved, so no employee/SCD attribution is inferred from task dates.")
