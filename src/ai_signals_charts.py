"""PQ-14 visualizations receive only authorized aggregates."""
import textwrap
import plotly.graph_objects as go
from .profit_loss_charts import style
from .ai_signals_metrics import METRICS


def anomaly_chart(items):
    items = [r for r in items if r['exposure'] is not None]
    fig = go.Figure(go.Bar(x=[float(r['exposure']) for r in items],
        y=['<br>'.join(textwrap.wrap(r['label'],24)) for r in items],orientation='h',
        marker_color='#C55A11',customdata=[[r['label'],f"INR {r['exposure']:,.2f}",r['count']] for r in items],
        hovertemplate='%{customdata[0]}<br>%{customdata[1]} estimated exposure<br>%{customdata[2]} flagged cases<extra></extra>'))
    fig.update_yaxes(autorange='reversed',showgrid=False)
    fig.update_xaxes(title='Estimated exposure · INR',tickformat='~s',rangemode='tozero')
    return style(fig,max(350,65*len(items)+65))


def forecast_chart(p):
    fig = go.Figure()
    data = p['errors']
    x = [r['month'] for r in data]
    for field,name in [('lower','Supplied 80% range · lower'),('upper','Supplied 80% range')]:
        fig.add_scatter(x=x,y=[float(r[field]) if r['interval_status']=='SUPPLIED_80_RANGE' else None for r in data],
            name=name,line=dict(width=0),mode='lines',connectgaps=False,
            fill='tonexty' if field=='upper' else None,fillcolor='rgba(197,90,17,.26)',
            showlegend=field=='upper',hovertemplate='%{x|%b %Y}<br>%{y:.2f}<extra>%{fullData.name}</extra>')
    fig.add_scatter(x=[r['month'] for r in p['actuals']],y=[float(r['value']) if r['value'] is not None else None for r in p['actuals']],
        name='Actual · recorded',mode='lines+markers',line=dict(color='#478de1',width=3),connectgaps=False,
        hovertemplate='%{x|%b %Y}<br>%{y:.2f}<extra>Actual · recorded</extra>')
    fig.add_scatter(x=x,y=[float(r['forecast']) for r in data],name='Forecast · model',mode='lines+markers',
        line=dict(color='#C55A11',width=3,dash='dash'),marker=dict(symbol='diamond',size=7),
        hovertemplate='%{x|%b %Y}<br>%{y:.2f}<extra>Forecast · model</extra>')
    fig.add_vline(x=str(p['cutoff']),line_dash='dot',line_color='#888888')
    values = [float(r['value']) for r in p['actuals'] if r['value'] is not None]
    values += [float(r[k]) for r in data for k in ('forecast','lower','upper') if r[k] is not None]
    fig.update_yaxes(title=METRICS[p['metric']][1])
    if values:
        low, high = min(values), max(values)
        padding = max((high-low)*.15, 1 if p['metric']=='headcount_end' else .1)
        fig.update_yaxes(range=[low-padding,high+padding])
    fig.update_xaxes(type='date',tickformat='%b<br>%Y',nticks=6)
    style(fig,410)
    fig.update_layout(legend=dict(orientation='h',y=1.25,x=0,font=dict(size=11)),margin=dict(t=85,b=15,l=4,r=12))
    return fig
