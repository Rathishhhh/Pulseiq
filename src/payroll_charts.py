"""Aggregate-only payroll presentation; exact values remain in the value table."""
from decimal import Decimal
from textwrap import wrap as wrap_text
import plotly.graph_objects as go
from .payroll_metrics import FIELDS,money

LABELS=dict(gross='Gross payroll',net='Net payroll',employer='Employer cost')
COLORS=dict(gross='#436FA5',net='#63A4A6',employer='#1F3864')


def compact(value):
    if value is None:return ''
    if abs(value)>=1000000:return f'{value/1000000:.2f}m'
    if abs(value)>=1000:return f'{value/1000:.1f}k'
    return f'{value:.2f}'


def charts(product):
    trend=product['trend'];groups=sorted(product['comparison'],key=lambda r:r['employer'] or Decimal(-1))
    label_indices={0,len(trend)-1}
    observed=[i for i,r in enumerate(trend) if r['employer'] is not None]
    if observed:label_indices.add(max(observed,key=lambda i:trend[i]['employer']))
    line=go.Figure()
    for field in FIELDS:
        # Label the employer series; all three have exact hover/table values.
        line.add_scatter(x=[r['month'].strftime('%b %Y') for r in trend],y=[float(r[field]) if r[field] is not None else None for r in trend],
            name=LABELS[field],mode='lines+markers+text' if field=='employer' else 'lines+markers',
            text=[compact(r[field]) if field=='employer' and i in label_indices else '' for i,r in enumerate(trend)],textposition='top center',
            customdata=[money(r[field]) for r in trend],connectgaps=False,line=dict(color=COLORS[field]),
            hovertemplate='%{x}<br>%{fullData.name}: %{customdata}<extra></extra>')
    bars=go.Figure()
    for field in FIELDS:
        bars.add_bar(y=[r['label'] for r in groups],x=[float(r[field]) if r[field] is not None else None for r in groups],orientation='h',
            name=LABELS[field],marker_color=COLORS[field],text=[compact(r[field]) for r in groups],textposition='outside',cliponaxis=False,
            customdata=[money(r[field]) for r in groups],hovertemplate='%{y}<br>%{fullData.name}: %{customdata}<extra></extra>')
    bars.update_layout(barmode='group',height=max(420,95*len(groups)),margin=dict(l=12,r=70,t=20,b=45))
    rate_groups=[r for r in groups if r['cost_per_employee'] is not None]
    rate=go.Figure(go.Bar(y=[r['label'] for r in rate_groups],x=[float(r['cost_per_employee']) for r in rate_groups],
        orientation='h',marker_color='#436FA5',text=[compact(r['cost_per_employee']) for r in rate_groups],textposition='outside',cliponaxis=False,
        customdata=[money(r['cost_per_employee']) for r in rate_groups],hovertemplate='%{y}<br>Cost per employee: %{customdata}<extra></extra>'))
    rate.update_layout(height=max(300,45*len(rate_groups)),margin=dict(l=12,r=70,t=20,b=45))
    if not rate_groups:
        rate.add_annotation(text='Cost per employee is restricted for this selection',xref='paper',yref='paper',x=.5,y=.5,showarrow=False)
        rate.update_layout(height=160)
        rate.update_xaxes(visible=False);rate.update_yaxes(visible=False)
    role_groups=sorted((r for r in product.get('roles',[]) if r['status']=='AVAILABLE'),key=lambda r:r['employer'])
    roles=go.Figure()
    for field in FIELDS:
        roles.add_bar(y=[r['label'] for r in role_groups],x=[float(r[field]) for r in role_groups],orientation='h',
            name=LABELS[field],marker_color=COLORS[field],text=[compact(r[field]) for r in role_groups],textposition='outside',cliponaxis=False,
            customdata=[money(r[field]) for r in role_groups],hovertemplate='%{y}<br>%{fullData.name}: %{customdata}<extra></extra>')
    roles.update_layout(barmode='group',height=max(300,90*len(role_groups)),margin=dict(l=12,r=70,t=55,b=45))
    roles.update_xaxes(title='INR',rangemode='tozero')
    roles.update_yaxes(tickmode='array',tickvals=[r['label'] for r in role_groups],
        ticktext=['<br>'.join(wrap_text(r['role'],22))+'<br>· '+'<br>'.join(wrap_text(r['department'],22)) for r in role_groups])
    if not role_groups:
        roles.add_annotation(text='Role payroll is unavailable for this selection',xref='paper',yref='paper',x=.5,y=.5,showarrow=False)
        roles.update_xaxes(visible=False);roles.update_yaxes(visible=False);roles.update_layout(height=160)
    for fig in (line,bars,rate,roles):
        fig.update_layout(font=dict(family='Arial',color='#1F3864',size=12),paper_bgcolor='white',plot_bgcolor='white',
            legend=dict(orientation='h',y=1.13,x=0),dragmode=False,autosize=True)
        fig.update_xaxes(automargin=True);fig.update_yaxes(automargin=True)
    line.update_layout(height=380,margin=dict(t=60,b=65,l=15,r=35),yaxis_title='INR',legend=dict(y=1.2))
    step=max(1,(len(trend)+3)//4)
    ticks=sorted(set(range(0,len(trend),step))|{len(trend)-1})
    line.update_xaxes(tickangle=-35 if len(trend)>5 else 0,tickmode='array',tickvals=[trend[i]['month'].strftime('%b %Y') for i in ticks])
    monthly=product.get('start') is not None and product.get('start')==product.get('end')
    rate_title='M10 employer cost per employee — department-month' if monthly else 'Selected-period employer cost per employee'
    bars.update_xaxes(title='INR',rangemode='tozero');rate.update_xaxes(title='INR per distinct payroll employee<br>'+('Department-month M10' if monthly else 'Selected-period extension'),rangemode='tozero')
    roles.update_layout(legend=dict(y=1,yanchor='bottom'),margin=dict(t=90))
    # Long department names wrap on narrow screens without changing labels.
    wrap=lambda name:name.replace(' & ',' &<br>').replace('Customer Support','Customer<br>Support').replace('Other departments','Other<br>departments').replace('Human Resources','Human<br>Resources')
    for fig,values in ((bars,groups),(rate,rate_groups)):
        fig.update_yaxes(tickmode='array',tickvals=[r['label'] for r in values],ticktext=[wrap(r['label']) for r in values])
    return [('Monthly payroll trend',line),('Department payroll comparison',bars),(rate_title,rate),('Payroll Cost by Role',roles)]


def findings(product):
    totals=product['totals'];trend=[r for r in product['trend'] if r['employer'] is not None]
    groups=[r for r in product['comparison'] if r['employer'] is not None]
    out=[]
    if len(trend)>1 and trend[0]['employer']:
        change=100*(trend[-1]['employer']/trend[0]['employer']-1)
        out.append(f"Employer cost moved from {money(trend[0]['employer'])} in {trend[0]['month']:%b %Y} to {money(trend[-1]['employer'])} in {trend[-1]['month']:%b %Y} ({change:+.2f}%). This is a payroll movement, not a budget variance.")
    elif trend:
        out.append(f"{trend[0]['month']:%b %Y} employer cost is {money(trend[0]['employer'])} for the selected authorized departments; a single month does not establish a trend.")
    if groups and totals['employer']:
        highest=max(groups,key=lambda r:r['employer']);share=100*highest['employer']/totals['employer']
        out.append(f"{highest['label']} accounts for {money(highest['employer'])}, or {share:.2f}% of selected employer cost. Cost concentration alone does not establish overspending.")
    if totals['gross']:
        extra=totals['employer']-totals['gross']
        out.append(f"Employer contributions add {money(extra)} above gross payroll ({100*extra/totals['gross']:.2f}% of gross) in this selection; take-home pay is {money(totals['net'])}.")
    return out[:3]
