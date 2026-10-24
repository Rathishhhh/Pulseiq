"""Pure presentation of authorized aggregate payloads; no database access."""

from collections import defaultdict
from datetime import timedelta

import plotly.graph_objects as go

NAVY = '#1F3864'
BLUE = '#2E75B6'
ORANGE = '#C55A11'
GREEN = '#548235'
GREY = '#7F7F7F'


def month_label(value):
    return value.strftime('%b %Y')


def summarize(product):
    counts=product['counts']
    monthly=[]
    for month in product['months']:
        if product['start']<=month<=product['end']:
            rows=[r for r in counts if r['month_start_date']==month]
            monthly.append(dict(month=month, **{k:sum(r[k] for r in rows) for k in ('headcount','hires','exits')}))
    latest=monthly[-1]['headcount']
    opening=product['opening']
    hires=sum(r['hires'] for r in monthly)
    exits=sum(r['exits'] for r in monthly)
    change=latest-opening
    return dict(headcount=latest,opening=opening,hires=hires,exits=exits,change=change,
                percent=change/opening*100 if opening else None,
                movement=change-hires+exits,monthly=monthly)


def _style(fig, *, x_title, y_title, count_axis='y'):
    fig.update_layout(font=dict(family='Arial',size=14,color=NAVY),
        paper_bgcolor='white',plot_bgcolor='white',height=320,
        margin=dict(l=12,r=20,t=20,b=30),
        xaxis_title=x_title,yaxis_title=y_title,
        legend=dict(orientation='h',y=1.16,x=0),
        hoverlabel=dict(font_family='Arial',font_size=14),
        modebar=dict(remove=['lasso2d','select2d']))
    fig.update_xaxes(tickangle=0,color=GREY,showgrid=False,automargin=True)
    fig.update_yaxes(color=GREY,gridcolor='#E7E9ED',automargin=True,zeroline=False)
    fig.update_layout(**{f'{count_axis}axis':dict(rangemode='tozero',tickformat=',.0f',dtick=1 if _max_count(fig)<10 else None)})
    if count_axis=='x':
        fig.update_xaxes(showgrid=True,gridcolor='#E7E9ED')
    return fig


def _max_count(fig):
    return max((max([v for v in (t.x if t.orientation=='h' else t.y) if v is not None],default=0) for t in fig.data),default=0)


def trend(product):
    s=summarize(product)
    change=s['change']
    direction='grew' if change>0 else 'fell' if change<0 else 'was unchanged'
    title=f"Headcount {direction}"+(f" by {abs(change):,}" if change else '')
    opening_label=month_label(product['start'])
    point=[dict(month=product['start'].replace(day=1),headcount=s['opening'])]
    # Show the actual previous month end as an opening data point.
    first=product['start']
    point[0]['month']=(first-timedelta(days=1)).replace(day=1)
    point+=s['monthly']
    fig=go.Figure(go.Scatter(x=[r['month'] for r in point],y=[r['headcount'] for r in point],
        mode='lines',name='Month-end headcount',line=dict(color=BLUE,width=3),
        hovertemplate='%{x|%b %Y}<br>Employees: %{y:,.0f}<extra></extra>'))
    fig.update_xaxes(tickformat='%b %Y',nticks=6)
    pct=f" ({s['percent']:+.1f}%)" if s['percent'] is not None else ' (no opening denominator)'
    takeaway=f"{s['opening']:,} before {opening_label} → {s['headcount']:,} at {month_label(product['end'])} month end: {change:+,} employees{pct}."
    return title,takeaway,_style(fig,x_title='Month end',y_title='Employees')


def flows(product):
    s=summarize(product)
    title=f"{s['hires']:,} hires and {s['exits']:,} exits across the selected period"
    fig=go.Figure()
    for key,label,color in [('hires','Hires',BLUE),('exits','Exits',ORANGE)]:
        fig.add_bar(x=[r['month'] for r in s['monthly']],y=[r[key] for r in s['monthly']],
            name=label,marker_color=color,
            hovertemplate='%{x|%b %Y}<br>'+label+': %{y:,.0f}<extra></extra>')
    fig.update_layout(barmode='group')
    fig.update_xaxes(tickformat='%b %Y',nticks=6)
    takeaway=f"Hires less exits total {s['hires']-s['exits']:+,} employees; headcount changed by {s['change']:+,}."
    if s['movement']:
        takeaway+=f" The remaining department movement balance is {s['movement']:+,}; hires and exits alone do not explain it."
    return title,takeaway,_style(fig,x_title='Event month',y_title='Employees')


def distribution(product, dimension):
    totals=defaultdict(int)
    if dimension=='department_name':
        for r in product['counts']:
            if r['month_start_date']==product['end']:
                totals[r[dimension]]+=r['headcount']
    else:
        for r in product['mix']:
            totals[r[dimension]]+=r['value']
    ordered=sorted(((k,v) for k,v in totals.items() if v),key=lambda p:(-p[1],p[0]))
    total=sum(v for _,v in ordered)
    label={'department_name':'Department','location_tier':'Location tier','work_mode':'Work mode','employee_level':'Employee level'}[dimension]
    if ordered:
        leader,value=ordered[0]
        title=f"{leader} leads {label.lower()} mix with {value:,} employees"
        takeaway=f"{leader} accounts for {value:,} of {total:,} employees ({value/total:.1%}) at {month_label(product['end'])} month end."
    else:
        title=f'No employees in the selected {label.lower()} mix'
        takeaway='No employees match the authorized selection.'
    fig=go.Figure(go.Bar(y=[k for k,_ in ordered],x=[v for _,v in ordered],orientation='h',
        marker_color=BLUE,text=[f'{v:,}' for _,v in ordered],textposition='auto',
        hovertemplate='%{y}<br>Employees: %{x:,.0f}<extra></extra>'))
    fig.update_yaxes(autorange='reversed',showgrid=False)
    fig.update_xaxes(showgrid=True,gridcolor='#E7E9ED')
    return title,takeaway,_style(fig,x_title='Employees',y_title=label,count_axis='x')
