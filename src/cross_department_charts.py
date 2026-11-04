"""Single honest comparison: bubbles when rates are safe, cost strip otherwise."""
import plotly.graph_objects as go
import math


def pad_bubbles(fig,axis,values):
    """Leave room for complete marker areas at zero, including phone widths."""
    scale=max([float(v) for v in values]+[1.0])
    raw_step=scale/3;power=10**math.floor(math.log10(raw_step))
    step=next(n for n in (1,2,5,10) if n*power>=raw_step)*power
    ticks=[i*step for i in range(int(scale/step)+1)]
    update=dict(range=[-.25*scale,1.15*scale],tickvals=ticks,zeroline=False)
    (fig.update_xaxes if axis=='x' else fig.update_yaxes)(**update)


def comparison_chart(product,*,dark=False):
    foreground='#FAFAFA' if dark else '#1F3864'
    hover=dict(font_size=12,font_color=foreground,bgcolor='#262730' if dark else '#FFFFFF')
    rows=product['comparison']
    safe=[r for r in rows if all(r[k] is not None for k in ('overtime_cost_per_paid_employee','attrition_pct','employer_cost'))]
    if safe and len({r['attrition_pct'] for r in safe})>1:
        custom=[[r['label'],float(r['employer_cost']),float(r['overtime_cost']),
                 float(r['exits']),float(r['headcount_start_months']),
                 'Protected / missing' if r['leave_days_per_head'] is None else f"{r['leave_days_per_head']:.3f}"] for r in safe]
        # Plotly area mode makes area proportional to money, not radius.
        fig=go.Figure(go.Scatter(x=[float(r['overtime_cost_per_paid_employee']) for r in safe],
          y=[float(r['attrition_pct']) for r in safe],mode='markers',customdata=custom,
          marker=dict(size=[float(r['employer_cost']) for r in safe],sizemode='area',
              sizeref=2*max(float(r['employer_cost']) for r in safe)/(65**2),sizemin=7,
              color='#238B95',opacity=.75,line=dict(width=1.5,color='#12626B')),
          hovertemplate='<b>%{customdata[0]}</b><br>Overtime / paid employee-month: INR %{x:,.2f}<br>Attrition: %{y:.3f}%<br>Employer cost: INR %{customdata[1]:,.2f}<br>Overtime cost: INR %{customdata[2]:,.2f}<br>Exits: %{customdata[3]:.0f}<br>Opening employee-months: %{customdata[4]:.0f}<br>Leave / head-month: %{customdata[5]} days<extra></extra>'))
        fig.update_layout(xaxis_title='Overtime cost per paid<br>employee-month (INR)',yaxis_title='Exits / opening employee-months (%)')
        pad_bubbles(fig,'x',[r['overtime_cost_per_paid_employee'] for r in safe])
        pad_bubbles(fig,'y',[r['attrition_pct'] for r in safe])
        mode='bubble';omitted=len(rows)-len(safe)
    else:
        overtime=[r for r in rows if all(r[k] is not None for k in ('overtime_cost_per_paid_employee','employer_cost'))]
        if overtime and (len(overtime)>1 or overtime[0]['overtime_cost_per_paid_employee']!=0):
            overtime.sort(key=lambda r:r['overtime_cost_per_paid_employee'])
            fig=go.Figure(go.Scatter(x=[float(r['overtime_cost_per_paid_employee']) for r in overtime],
              y=[r['label'] for r in overtime],mode='markers',
              marker=dict(size=[float(r['employer_cost']) for r in overtime],sizemode='area',sizeref=2*max(float(r['employer_cost']) for r in overtime)/(55**2),sizemin=7,color='#238B95',opacity=.8,line=dict(width=1,color='#12626B')),
              customdata=[[r['label'],float(r['employer_cost']),float(r['overtime_cost']),
                'Protected / missing' if r['attrition_pct'] is None else f"{r['attrition_pct']:.3f}%"] for r in overtime],
              hovertemplate='<b>%{customdata[0]}</b><br>Overtime / paid employee-month: INR %{x:,.2f}<br>Employer cost: INR %{customdata[1]:,.2f}<br>Overtime cost: INR %{customdata[2]:,.2f}<br>Attrition: %{customdata[3]}<extra></extra>'))
            fig.update_layout(xaxis_title='Overtime cost per paid<br>employee-month (INR)',yaxis_title=None)
            pad_bubbles(fig,'x',[r['overtime_cost_per_paid_employee'] for r in overtime])
            fig.update_layout(height=max(430,48*len(overtime)),margin=dict(l=5,r=45,t=15,b=70),showlegend=False,
               paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',font=dict(family='Arial',size=12,color=foreground),hoverlabel=hover)
            fig.update_yaxes(automargin=True)
            return fig,'department_bubbles',len(rows)-len(overtime)
        shown=[r for r in rows if r['employer_cost'] is not None]
        shown.sort(key=lambda r:r['employer_cost'])
        fig=go.Figure(go.Bar(x=[float(r['employer_cost']) for r in shown],y=[r['label'] for r in shown],orientation='h',marker_color='#238B95',width=.3,
          customdata=[['Protected / missing' if r['overtime_cost_per_paid_employee'] is None else f"INR {r['overtime_cost_per_paid_employee']:,.2f}",
                       'Protected / missing' if r['attrition_pct'] is None else f"{r['attrition_pct']:.3f}%"] for r in shown],
          hovertemplate='<b>%{y}</b><br>Employer cost: INR %{x:,.2f}<br>Overtime / paid employee-month: %{customdata[0]}<br>Attrition: %{customdata[1]}<extra></extra>'))
        fig.update_layout(xaxis_title='Selected employer cost (INR)',yaxis_title=None)
        mode='cost_fallback';omitted=len(rows)
    fig.update_layout(height=460,margin=dict(l=10,r=20,t=15,b=65),showlegend=False,
       paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',font=dict(family='Arial',size=12,color=foreground),hoverlabel=hover)
    if mode=='cost_fallback' and len(shown)==1:
        fig.update_layout(height=200,margin=dict(l=10,r=20,t=45,b=60),
          title=dict(text=f"Employer cost: INR {shown[0]['employer_cost']:,.2f}",font=dict(size=14,color=foreground),x=0,xanchor='left'))
    return fig,mode,omitted
