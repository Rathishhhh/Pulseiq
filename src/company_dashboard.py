"""Executive presentation of authorized aggregates only; no source-table I/O."""
from datetime import timedelta
from html import escape
import hashlib

import plotly.graph_objects as go
import streamlit as st

from .metric_governance import Denied
from .workforce_runtime import company_resource, local_owner_session
from .workforce_charts import _style, BLUE, ORANGE, month_label

QUESTIONS=(
    'How many employees do we currently have?',
    'How has our workforce changed over time?',
    'Which departments have the largest workforce?',
    'How is our workforce distributed across location tiers?',
    'How is our workforce distributed by work mode?',
)


def show_number(value,signed=False):
    return 'Unavailable' if value is None else f'{value:+,}' if signed else f'{value:,}'


def hiring_exit_kpi(product):
    result=product['hiring_exit_ratio']
    status=result['calculation_status']
    if status=='AVAILABLE':
        value=f'{result["value"]:.2f}'
        explanation=(f'{product["hires"]:,} hires ÷ {product["exits"]:,} exits. '
            f'For every employee who exited, approximately {value} employees were hired.')
    elif status=='ZERO_EXITS':
        value='Not defined'
        explanation='No exits were recorded for this selection; a hires-per-exit ratio is not defined.'
    elif status=='PRIVACY_SUPPRESSED':
        value='Unavailable'
        explanation='The ratio is withheld because one or both movement counts are protected by privacy controls.'
    else:
        value='Unavailable'
        explanation='Verified hires or exits are missing for this selection.'
    return value,explanation


def company_charts(product):
    """Finding, chart, numerical insight. Missing observations stay gaps."""
    monthly=product['monthly']
    current,opening=product['headcount'],product['opening']
    previous=(product['start']-timedelta(days=1)).replace(day=1)
    pct=(current-opening)/opening*100 if current is not None and opening else None
    title=(f'Workforce {"increased" if pct>=0 else "decreased"} by {abs(pct):.1f}% during the selected period'
           if pct is not None else f'Workforce at {month_label(product["end"])}')
    insight=(f'{opening:,} opening employees to {current:,} closing employees: {current-opening:+,} ({pct:+.1f}%).'
             if pct is not None else f'{show_number(current)} employees at the selected month end.')
    missing=sum(r['headcount'] is None for r in monthly)
    if missing:
        insight+=f' {len(monthly)-missing} monthly observations shown; unavailable observations remain gaps.'
    fig=go.Figure(go.Scatter(x=[previous]+[r['month'] for r in monthly],
        y=[opening]+[r['headcount'] for r in monthly],mode='lines+markers',connectgaps=False,
        marker=dict(size=5),line=dict(color=BLUE,width=3),
        hovertemplate='%{x|%b %Y}<br>Employees: %{y:,.0f}<extra></extra>'))
    fig.update_xaxes(tickformat='%b %Y',nticks=6)
    output=[(title,insight,_style(fig,x_title='Month end',y_title='Employees'))]
    # Period totals are independently authorized, not sums of partial chart cells.
    event_values=[product['hires'],product['exits']]
    if all(v is not None for v in event_values):
        fig=go.Figure(go.Bar(x=['Hires','Exits'],y=event_values,marker_color=[BLUE,ORANGE],
            text=[f'{v:,}' for v in event_values],textposition='auto',
            hovertemplate='%{x}<br>Employees: %{y:,.0f}<extra></extra>'))
        title=f'{event_values[0]:,} hires and {event_values[1]:,} exits during the selected period'
        insight=f'Hires less exits: {event_values[0]-event_values[1]:+,} employees between {month_label(product["start"])} and {month_label(product["end"])}.'
        output.append((title,insight,_style(fig,x_title='Workforce movement',y_title='Employees')))
    else:
        output.append(('Workforce movement for the selected period',
            f'{show_number(product["hires"])} hires; {show_number(product["exits"])} exits. Broader selections may support more detail.',None))
    for dimension,label in [('department_name','Department'),('location_tier','Location tier'),('work_mode','Work mode'),('employee_level','Employee level')]:
        values=sorted(product['distributions'].get(dimension,[]),key=lambda r:(-r['value'],r['label']))
        named=[r for r in values if r['label'] not in ('Other groups','Other departments')]
        if not named:
            output.append((f'{label} comparison unavailable for this selection',
                f'{show_number(current)} employees in the selected population. This category comparison is unavailable; no estimated values are shown.',None))
            continue
        total=sum(r['value'] for r in values)
        leader=max(named,key=lambda r:r['value'])
        title=f'{leader["label"]} leads with {leader["value"]:,} employees'
        insight=f'{leader["label"]} represents {leader["value"]:,} of {total:,} employees ({leader["value"]/total:.1%}).'
        if any(r['label'].startswith('Other ') for r in values):
            insight+=' Smaller categories are combined in Other.'
        fig=go.Figure(go.Bar(y=[r['label'] for r in values],x=[r['value'] for r in values],
            orientation='h',marker_color=BLUE,text=[f'{r["value"]:,}' for r in values],textposition='auto',
            customdata=[[r['value']/total*100] for r in values],
            hovertemplate='%{y}<br>Employees: %{x:,.0f}<br>Share: %{customdata[0]:.1f}%<extra></extra>'))
        fig.update_yaxes(autorange='reversed',showgrid=False)
        fig=_style(fig,x_title='Employees',y_title=label,count_axis='x')
        if dimension=='department_name':
            fig.update_layout(height=max(320,len(values)*32+90))
        output.append((title,insight,fig))
    return output


def chart_card(item,key):
    title,insight,figure=item
    with st.container(border=True,key=f'company_chart_{key}'):
        st.markdown('<h3 class="chart-title">'+escape(title)+'</h3>',unsafe_allow_html=True)
        if figure is not None:
            st.plotly_chart(figure,width='stretch',config={'displaylogo':False})
        st.markdown('<p class="takeaway">'+escape(insight)+'</p>',unsafe_allow_html=True)


def render_company():
    try:
        service=company_resource()
        caller=local_owner_session(service)
        if caller is None:
            token=st.text_input('Company access token',type='password',key='owner_access_token',
                                help='Authenticated access is required outside the dedicated local launcher.')
            if not token:
                st.info('Sign in to view company workforce information. For local use, start python -m src.local_dashboard.')
                return
            digest=hashlib.sha256(token.encode()).hexdigest()
            cached=st.session_state.get('_owner_session')
            if cached is None or cached[:2]!=(service.generation.name,digest):
                caller=service.authenticate(token)
                st.session_state['_owner_session']=(service.generation.name,digest,caller)
            else:
                caller=cached[2]
        meta=service.query(caller,catalog_only=True)
        months=meta['months']
        a,b,c=st.columns([1,1,2])
        with a:
            start=st.selectbox('From month',months,index=months.index(meta['default_start']),format_func=month_label,key='company_from')
        with b:
            end=st.selectbox('Through month',months,index=len(months)-1,format_func=month_label,key='company_through')
        labels=dict(meta['departments'])
        with c:
            departments=st.multiselect('Departments',list(labels),default=list(labels),format_func=labels.get,key='company_departments')
        if start>end:
            st.warning('Choose a start month on or before the end month.')
            return
        if not departments:
            st.info('Select at least one department group.')
            return
        product=service.query(caller,start=start,end=end,departments=departments)
    except (Denied,OSError):
        st.error('Company information is unavailable for this request. Check access and refresh the reporting dataset if needed.')
        return
    st.caption(f'Cleaned Company Data | {end:%B %Y} | Internal Review')
    st.subheader(QUESTIONS[0])
    with st.container(border=True):
        st.metric('Employees at month end',show_number(product['headcount']))
        st.markdown(f'**{show_number(product["headcount"])} employees as of {end:%B %Y}.**')
    st.subheader(QUESTIONS[1])
    columns=st.columns(4)
    pct=product['change']/product['opening']*100 if product['change'] is not None and product['opening'] else None
    for col,label,value in zip(columns,['Net growth','Growth rate','Hires','Exits'],
        [show_number(product['change'],True),f'{pct:+.1f}%' if pct is not None else 'Unavailable',show_number(product['hires']),show_number(product['exits'])]):
        with col:
            st.metric(label,value)
    with st.container(border=True,key='hiring_exit_ratio'):
        value,explanation=hiring_exit_kpi(product)
        st.metric('Hiring-to-Exit Ratio',value)
        st.caption('Supplementary metric · Total hires ÷ total exits · Hires per exit')
        st.markdown(explanation)
    items=company_charts(product)
    for col,item,key in zip(st.columns(2),items[:2],['trend','flows']):
        with col:
            chart_card(item,key)
    for col,question,item,key in zip(st.columns(2),QUESTIONS[2:4],items[2:4],['department','location']):
        with col:
            st.subheader(question)
            chart_card(item,key)
    left,right=st.columns(2)
    with left:
        st.subheader(QUESTIONS[4])
        chart_card(items[4],'mode')
    with right:
        st.subheader('Employee levels')
        chart_card(items[5],'level')
    st.caption(f'Selected period: {month_label(start)} – {month_label(end)}. Headcount and distributions use the ending month; hires and exits cover the selected period.')
