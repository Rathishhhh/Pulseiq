"""Presentation of authorized PQ-07 aggregates only."""
import plotly.graph_objects as go
from textwrap import wrap
from .workforce_charts import _style,BLUE,ORANGE,month_label


def number(value,percent=False):
    return 'Unavailable' if value is None else f'{value:.4f}%' if percent else f'{value:,}'


def charts(product):
    result=[];monthly=product['monthly'];departments=product['departmental']
    for field,title,unit,percent in (
        ('exits','Monthly employee exits','Employees',False),
        ('rate','Monthly attrition percentage','Attrition (%)',True)):
        values=[r[field] for r in monthly]
        if percent:
            fig=go.Figure(go.Scatter(x=[r['month'] for r in monthly],y=values,
                mode='lines+markers',connectgaps=False,line=dict(color=BLUE,width=3),
                hovertemplate='%{x|%b %Y}<br>Attrition: %{y:.4f}%<extra></extra>'))
        else:
            fig=go.Figure(go.Bar(x=[r['month'] for r in monthly],y=values,
                marker_color=BLUE,text=['' if v is None else str(v) for v in values],textposition='auto',
                hovertemplate='%{x|%b %Y}<br>Exits: %{y:,.0f}<extra></extra>'))
        _style(fig,x_title='Reporting month',y_title=unit)
        fig.update_xaxes(tickformat='%b<br>%Y',nticks=4)
        if percent:fig.update_yaxes(tickformat='.2f',dtick=None)
        result.append((title,'Governed M04: exits ÷ opening headcount × 100.' if percent else
            'Governed M03. Privacy-restricted months remain gaps.',fig if any(v is not None for v in values) else None))
    for field,title,unit,percent in (
        ('exits','Employee exits by department','Employees',False),
        ('rate','Departmental attrition percentage','Weighted monthly attrition (%)',True)):
        labels=[r['label'] for r in departments];values=[r[field] for r in departments]
        fig=go.Figure(go.Bar(y=labels,x=values,orientation='h',marker_color=BLUE,
            text=['' if v is None else f'{v:.2f}%' if percent else str(v) for v in values],textposition='auto',
            hovertemplate='%{y}<br>'+('Attrition: %{x:.4f}%' if percent else 'Exits: %{x:,.0f}')+'<extra></extra>'))
        _style(fig,x_title=unit,y_title='Department',count_axis='x')
        fig.update_yaxes(autorange='reversed',dtick=None)
        fig.update_yaxes(tickvals=labels,ticktext=['<br>'.join(wrap(label,17)) for label in labels])
        for label,value in zip(labels,values):
            if value is None or value==0:
                fig.add_annotation(x=0,y=label,text='Restricted' if value is None else '0.00%' if percent else '0',
                    showarrow=False,xanchor='left',xshift=4,font=dict(size=11,color=BLUE))
        fig.update_layout(height=max(310,len(labels)*39+85))
        if percent:fig.update_xaxes(tickformat='.2f',dtick=None)
        result.append((title,'Rates use summed M04 numerators and denominators, not averaged percentages. Restricted denominators are marked explicitly; zero is a valid calculated value.' if percent else
            'Small or inference-restricted departments are pooled only when their combined result is authorized.',fig if any(v is not None for v in values) else None))
    tenure=product['tenure']
    fig=go.Figure(go.Bar(y=[r['label'] for r in tenure],x=[r['value'] for r in tenure],orientation='h',
        marker_color=BLUE,text=['' if r['value'] is None else str(r['value']) for r in tenure],textposition='auto',
        hovertemplate='%{y}<br>Exits: %{x:,.0f}<extra></extra>'))
    _style(fig,x_title='Employees who exited',y_title='Tenure at exit',count_axis='x')
    fig.update_yaxes(autorange='reversed',dtick=None)
    result.append(('Tenure at exit','Calendar-year anniversary bands use the event-effective hire and exit dates. Leap-day anniversaries fall on 28 February.',
        fig if any(r['value'] is not None and not r['label'].startswith('All tenure') for r in tenure) else None))
    windows=product['categories']['windows']
    fig=go.Figure()
    for field,label in [('voluntary','Voluntary'),('other','Other exits')]:
        fig.add_trace(go.Bar(x=[month_label(w['start'])+' – '+month_label(w['end']) for w in windows],
            y=[w[field] for w in windows],name=label,text=[str(w[field]) for w in windows],textposition='auto',
            marker_color=BLUE if field=='voluntary' else '#7F7F7F',
            hovertemplate='%{x}<br>'+label+': %{y:,.0f}<extra></extra>'))
    _style(fig,x_title='Authorized reporting window within selection',y_title='Employees')
    fig.update_layout(barmode='group')
    result.append(('Voluntary versus other exits',product['categories']['explanation'],fig if windows else None))
    return result


def findings(product):
    """Exactly three distinct numerical findings when the selection permits."""
    candidates=[];totals=product['totals'];period=f"{month_label(product['start'])}–{month_label(product['end'])}"
    departments=[r for r in product['departmental'] if r['rate'] is not None and r['exits'] and not r['label'].startswith('Other')]
    if departments:
        lead=max(departments,key=lambda r:r['exits'])
        comparison=f", versus {totals['rate']:.4f}% for the selected population" if totals['rate'] is not None else ''
        share=f" ({100*lead['exits']/totals['exits']:.1f}% of {totals['exits']:,} departures)" if totals['exits'] else ''
        candidates.append(f"{lead['label']} recorded {lead['exits']:,} exits{share} and {lead['rate']:.4f}% weighted monthly attrition{comparison} ({period}). Consider both departure volume and workforce exposure when prioritizing retention review; the data does not identify a cause.")
    monthly=[r for r in product['monthly'] if r['rate'] is not None and r['exits']]
    if monthly:
        peak=max(monthly,key=lambda r:r['rate'])
        candidates.append(f"{month_label(peak['month'])} had {peak['exits']:,} exits and {peak['rate']:.4f}% attrition, the highest among {len(monthly)} authorized nonzero monthly observations in this selection. Review that month's departures; restricted months cannot be ranked.")
    tenure=[r for r in product['tenure'] if r['value'] and not r['label'].startswith('Other')]
    if tenure and totals['exits']:
        lead=max(tenure,key=lambda r:r['value'])
        candidates.append(f"{lead['value']:,} of {totals['exits']:,} departures ({100*lead['value']/totals['exits']:.1f}%) occurred in the '{lead['label']}' tenure band ({period}). This identifies where to investigate retention, not a tenure-specific attrition rate; the employee population in each tenure band is not the denominator.")
    if len(candidates)<3 and totals['exits'] is not None and totals['rate'] is not None:
        candidates.append(f"The selected population recorded {totals['exits']:,} exits across {len(product['monthly'])} months, with {totals['rate']:.4f}% weighted monthly attrition ({period}). This combines governed monthly exposure components and is not a cumulative probability of leaving.")
    return candidates[:3]


def risk_chart(risk):
    if risk['status']!='AVAILABLE':return None
    points=risk['observations']
    fig=go.Figure(go.Bar(y=[r['label'] for r in points],x=[r['value'] for r in points],
        orientation='h',marker_color=ORANGE,text=[f"{r['value']:.2f}%" for r in points],textposition='outside',textangle=0,cliponaxis=False,
        hovertemplate='%{y}<br>Predicted high-risk share: %{x:.4f}%<extra></extra>'))
    _style(fig,x_title='Predicted high-risk share (%)',y_title='Authorized group',count_axis='x')
    fig.update_yaxes(autorange='reversed',dtick=None,
        tickvals=[r['label'] for r in points],ticktext=['<br>'.join(wrap(r['label'],22)) for r in points])
    fig.update_layout(height=max(310,len(points)*55+90))
    fig.update_xaxes(tickformat='.1f',dtick=None,range=[0,100]);return fig
