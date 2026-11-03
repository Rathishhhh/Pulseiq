"""PQ-12 presentation of authorized financial aggregates only."""
import textwrap
import plotly.graph_objects as go
from .payroll_metrics import money
from .profit_loss_charts import style

BLUE='#2E75B6';ORANGE='#C55A11';NAVY='#1F3864'


def charts(p):
    a=p['ageing'];fig=go.Figure(go.Bar(orientation='h',y=[r['bucket'] for r in a],x=[float(r['amount']) for r in a],
        marker_color=[BLUE]+[ORANGE]*4,customdata=[[money(r['amount']),f"{r['share_pct']:.2f}%" if r['share_pct'] is not None else 'Undefined',r['invoices']] for r in a],
        hovertemplate='%{y}<br>%{customdata[0]} · %{customdata[1]}<br>%{customdata[2]} invoices<extra></extra>'))
    fig.update_yaxes(autorange='reversed');fig.update_xaxes(title='Outstanding INR',tickformat='~s')
    output=[('Receivables ageing',style(fig,300))]
    for title,items,field in [
        ('Observed payment speed',sorted([r for r in p['behaviour'] if r['settled_count']],key=lambda r:(-r['average_days'],r['client_id']))[:10],'average_days'),
        ('Highest overdue exposure',p['priority'][:10],'overdue_balance')]:
        labels=['<br>'.join(textwrap.wrap(r['client_name'],24)) for r in items];fig=go.Figure()
        if field=='average_days':
            for k,name,col in [('average_days','Observed days',ORANGE),('average_terms','Invoice terms',BLUE)]:
                fig.add_bar(orientation='h',y=labels,x=[float(r[k]) for r in items],name=name,marker_color=col,
                    customdata=[[r['client_name'],f'{r[k]:.2f}',r['settled_count']] for r in items],
                    hovertemplate='%{customdata[0]}<br>%{customdata[1]} days · %{customdata[2]} settled invoices<extra>%{fullData.name}</extra>')
            fig.update_layout(barmode='group');fig.update_xaxes(title='Calendar days')
        else:
            fig.add_bar(orientation='h',y=labels,x=[float(r[field]) for r in items],marker_color=ORANGE,
                customdata=[[r['client_name'],money(r[field]),r['oldest_days']] for r in items],
                hovertemplate='%{customdata[0]}<br>%{customdata[1]}<br>Oldest %{customdata[2]} days past due<extra></extra>')
            fig.update_xaxes(title='Overdue INR',tickformat='~s')
        fig.update_yaxes(autorange='reversed');output.append((title,style(fig,max(300,65*len(items)+70))))
    cash=p['cash'];fig=go.Figure();x=[r['month'].strftime('%b %Y') for r in cash]
    for k,name,col in [('cash_in','Customer cash in',BLUE),('cash_out','Company cash out',ORANGE)]:
        fig.add_bar(x=x,y=[float(r[k]) for r in cash],name=name,marker_color=col,customdata=[money(r[k]) for r in cash],
            hovertemplate='%{x}<br>%{customdata}<extra>%{fullData.name}</extra>')
    if p['client'] is None:
        fig.add_scatter(x=x,y=[float(r['net']) for r in cash],name='Net · collections less outflows',mode='lines+markers',line=dict(color='#7F7F7F',width=3),
            customdata=[money(r['net']) for r in cash],hovertemplate='%{x}<br>%{customdata}<extra>Net</extra>')
    fig.update_layout(barmode='group');fig.update_yaxes(title='INR',tickformat='~s')
    ticks=sorted({round(i*(len(x)-1)/3) for i in range(4)})
    fig.update_xaxes(tickmode='array',tickvals=[x[i] for i in ticks],tickangle=-30)
    output.append(('Monthly customer collections vs company outflows',style(fig,370)))
    return output
