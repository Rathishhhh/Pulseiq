"""Presentation consumes authorized aggregates only."""
import plotly.graph_objects as go
from .workforce_charts import _style, BLUE, ORANGE, GREY, GREEN


def number(value,unit=''):
    if value is None:return 'Unavailable'
    return (f'{value:,.1f}' if unit in ('%',' days') else f'{value:,.0f}')+unit


def charts(product):
    trend=product['trend'];figures=[]
    for field,title,unit in [('velocity','Completed points by sprint','points'),
                              ('on_time','On-time delivery by sprint','%'),
                              ('cycle','Cycle time by sprint','calendar days')]:
        values=[r[field] for r in trend]
        custom=[[r['sprint_name'],str(r['start_date']),str(r['end_date']),r['statuses'][field]] for r in trend]
        text=[(f'{v:.1f}' if field=='cycle' else number(v,'%' if field=='on_time' else '')) if v is not None else '' for v in values]
        common=dict(x=[r['end_date'] for r in trend],y=values,customdata=custom,
            text=text,textfont=dict(size=11),hovertemplate=f'%{{customdata[0]}}<br>%{{customdata[1]}} to %{{customdata[2]}}<br>%{{y:.2f}} {unit}<br>%{{customdata[3]}}<extra></extra>')
        trace=(go.Bar(**common,marker_color=BLUE,textposition='outside' if len(trend)<=8 else 'none',cliponaxis=False) if field=='velocity'
               else go.Scatter(**common,mode='lines+markers'+('+text' if len(trend)<=8 else ''),
                   textposition='top center',connectgaps=False,cliponaxis=False,line=dict(color=BLUE)))
        fig=_style(go.Figure(trace),x_title='Sprint end',y_title=unit)
        fig.update_yaxes(tickformat='.1f' if field!='velocity' else ',.0f',dtick=None)
        fig.update_xaxes(type='date',tickformat='%d %b<br>%Y',nticks=5)
        fig.update_layout(margin=dict(t=38))
        if field=='on_time':fig.update_yaxes(range=[0,112],ticksuffix='%')
        if field=='cycle':fig.update_yaxes(range=[0,max([v or 0 for v in values],default=1)*1.3 or 1])
        figures.append((title,fig))
    flow=go.Figure()
    for field,label,color in [('blocked','Blocked',ORANGE),('reopened','Reopened tasks',BLUE),('overdue','Overdue unfinished',GREY)]:
        flow.add_bar(x=[r['end_date'] for r in trend],y=[r[field] for r in trend],name=label,
            marker_color=color,text=[number(r[field]) if r[field] is not None else '' for r in trend],
            textposition='outside' if len(trend)<=8 else 'none',textfont=dict(size=11),cliponaxis=False,
            hovertemplate=label+': %{y:,.0f} tasks<br>Sprint end: %{x|%d %b %Y}<extra></extra>')
    _style(flow,x_title='Assigned sprint end',y_title='Tasks')
    flow.update_layout(barmode='group',height=360,legend=dict(y=1.25,font=dict(size=11)),margin=dict(t=75))
    flow.update_xaxes(type='date',tickformat='%d %b<br>%Y',nticks=5)
    figures.append(('Recorded delivery friction',flow))
    for field,title,unit in [('on_time','Team delivery reliability','%'),('cycle','Team cycle time','calendar days')]:
        records=product['comparison']
        fig=go.Figure(go.Bar(y=[r['team_name'] for r in records],x=[r[field] for r in records],orientation='h',
            marker_color=[BLUE if r['team_id']==product['selected_team'] else '#A9C6E0' for r in records],
            text=[number(r[field],'%' if field=='on_time' else ' days') if r[field] is not None else 'Restricted' for r in records],
            textposition='outside',cliponaxis=False,
            hovertemplate='%{y}<br>%{x:.2f} '+unit+'<extra></extra>'))
        _style(fig,x_title=unit,y_title='',count_axis='x')
        fig.update_xaxes(tickformat='.1f',dtick=None)
        fig.update_yaxes(autorange='reversed')
        fig.update_layout(height=620,margin=dict(l=8,r=80,t=20,b=35),showlegend=False)
        if field=='on_time':fig.update_xaxes(range=[0,120],ticksuffix='%')
        else:fig.update_xaxes(range=[0,max([r[field] or 0 for r in records],default=1)*1.3 or 1])
        figures.append((title,fig))
    return figures


def findings(product):
    c=product['totals'];team=next(t for t in product['teams'] if t['team_id']==product['selected_team'])['team_name']
    comparison=product['comparison'];safe=all(r['done'] is not None and r['on_time_done'] is not None for r in comparison)
    n=sum(r['done'] for r in comparison) if safe else 0
    benchmark=100*sum(r['on_time_done'] for r in comparison)/n if n else None
    output=[]
    if c['on_time'] is not None and benchmark is not None:
        output.append(f"{team} delivered {c['on_time_done']:,} of {c['done']:,} completed tasks on time ({c['on_time']:.2f}%), versus {benchmark:.2f}% across all teams in these sprints ({c['on_time']-benchmark:+.2f} percentage points). This compares delivery reliability, not output volume.")
    if all(c[k] is not None for k in ('blocked','reopened','overdue','eligible')):
        output.append(f"Of {c['eligible']:,} non-cancelled tasks, {c['blocked']:,} are recorded as blocked, {c['reopened']:,} have at least one reopen, and {c['overdue']:,} were unfinished and overdue at 30 September 2026. These overlapping signals suggest where to investigate friction; they do not establish its cause.")
    first,last=product['trend'][0],product['trend'][-1]
    if len(product['trend'])>1 and all(r[k] is not None for r in (first,last) for k in ('velocity','cycle')):
        output.append(f"Within {team}, completed points changed from {first['velocity']:,} in {first['sprint_name']} to {last['velocity']:,} in {last['sprint_name']}; cycle time changed from {first['cycle']:.2f} to {last['cycle']:.2f} calendar days. The endpoint comparison should be read with work mix, not as proof of improving or declining health.")
    elif c['done'] is not None and c['eligible'] and c['velocity'] is not None:
        output.append(f"{team} completed {c['done']:,} of {c['eligible']:,} non-cancelled tasks ({100*c['done']/c['eligible']:.1f}%), delivering {c['velocity']:,} locally estimated points. Completion and points describe this workload; they do not establish team health.")
    return output
