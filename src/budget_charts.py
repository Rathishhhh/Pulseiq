"""Executive PQ-10 charts, with exact-value hovers and responsive labels."""
import plotly.graph_objects as go
from .payroll_metrics import money

COLORS={'budget':'#7b94b4','actual':'#21b6a8','red':'#ed7378','green':'#55c6a0'}


def style(fig,height=340):
    fig.update_layout(template='plotly_white',height=height,paper_bgcolor='white',plot_bgcolor='white',
        margin=dict(l=8,r=12,t=12,b=8),legend=dict(orientation='h',y=1.15,x=0),font=dict(size=12),
        separators='.,',hoverlabel=dict(namelength=-1),font_color='#1F3864')
    fig.update_xaxes(automargin=True);fig.update_yaxes(automargin=True)
    return fig


def charts(product,sort='INR variance'):
    trend=product['trend'];x=[r['month'].strftime('%b %Y') for r in trend]
    fig=go.Figure()
    for k in ('budget','actual'):
        fig.add_bar(name=k.title(),x=x,y=[float(r[k]) if r[k] is not None else None for r in trend],
            marker_color=COLORS[k],customdata=[money(r[k]) for r in trend],hovertemplate='%{x}<br>%{customdata}<extra>%{fullData.name}</extra>')
    fig.update_layout(barmode='group');fig.update_yaxes(title='INR',tickformat='~s')
    monthly=style(fig)
    ticks=list(range(0,len(x),max(1,(len(x)+3)//4)))
    if x and len(x)-1 not in ticks:ticks.append(len(x)-1)
    monthly.update_xaxes(tickmode='array',tickvals=[x[i] for i in ticks])
    fig=go.Figure(go.Bar(x=x,y=[float(r['variance']) if r['variance'] is not None else None for r in trend],
        marker_color=[COLORS['red'] if (r['variance'] or 0)>0 else COLORS['green'] for r in trend],
        customdata=[money(r['variance']) for r in trend],hovertemplate='%{x}<br>%{customdata}<extra>Actual minus budget</extra>'))
    fig.update_yaxes(title='INR variance',tickformat='~s',zeroline=True)
    variance=style(fig,250)
    variance.update_xaxes(tickmode='array',tickvals=[x[i] for i in ticks])
    comparison=sorted(product['comparison'],key=lambda r:r['actual'] or -1)
    fig=go.Figure()
    for k in ('budget','actual'):
        fig.add_bar(name=k.title(),orientation='h',y=[r['label'] for r in comparison],x=[float(r[k]) if r[k] is not None else None for r in comparison],
            marker_color=COLORS[k],customdata=[money(r[k]) for r in comparison],hovertemplate='%{y}<br>%{customdata}<extra>%{fullData.name}</extra>')
    fig.update_layout(barmode='group');fig.update_xaxes(title='INR',tickformat='~s');fig.update_yaxes(automargin=True)
    dept=style(fig,max(300,45*len(comparison)+60))
    key='variance' if sort=='INR variance' else 'variance_pct'
    ranking=sorted(product['comparison'],key=lambda r:r[key] if r[key] is not None else float('-inf'))
    fig=go.Figure(go.Bar(orientation='h',y=[r['label'] for r in ranking],x=[float(r[key]) if r[key] is not None else None for r in ranking],
        marker_color=[COLORS['red'] if (r['variance'] or 0)>0 else COLORS['green'] for r in ranking],
        customdata=[[money(r['variance']),'Undefined' if r['variance_pct'] is None else f"{r['variance_pct']:.4f}%"] for r in ranking],
        hovertemplate='%{y}<br>Variance %{customdata[0]}<br>%{customdata[1]}<extra></extra>'))
    fig.update_xaxes(title='INR overspend (+) / underspend (−)' if key=='variance' else 'Variance %',tickformat='~s' if key=='variance' else '.1f')
    fig.update_yaxes(automargin=True)
    return [('Monthly budget and employer cost',monthly),('Monthly variance',variance),('Department budget and actual',dept),('Department variance ranking',style(fig,max(300,36*len(ranking)+60)))]


def findings(p):
    t=p['totals'];ranking=p['ranking'];months=p['trend'];summary=p['kpi_summary']
    gap=t['variance']
    comparison=('exactly on' if gap==0 else f"{money(abs(gap))} {'over' if gap>0 else 'under'}" if gap is not None else 'not comparable with')
    output=[f"Employer cost is {money(t['actual'])}, {comparison} the source budget of {money(t['budget'])}. Underspend alone does not establish efficiency."]
    over=[r for r in ranking if r['variance'] is not None and r['variance']>0]
    if over:
        r=over[0];pct='undefined % against a zero budget' if r['variance_pct'] is None else f"{r['variance_pct']:.2f}% of budget"
        output.append(f"{r['label']} has the largest INR overspend: {money(r['variance'])} ({pct}). {len(over)} selected groups are over budget.")
    else:output.append(f"None of the {len(ranking)} selected groups has a positive period overspend; check service delivery and vacancies before interpreting savings as better performance.")
    if months:
        r=max((r for r in months if r['variance'] is not None),key=lambda r:r['variance'],default=None)
        if r:output.append(f"{r['month']:%b %Y} has the highest monthly variance: {money(r['variance'])}. KPI targets are met in {summary['met']} of {summary['evaluated']} evaluated department-month-KPI comparisons; missing targets are excluded.")
    return output
