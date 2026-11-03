"""PQ-11 charts: transparent canvases, compact labels and exact financial hovers."""
import textwrap
import plotly.graph_objects as go

from .payroll_metrics import money

BLUE='#478de1';TEAL='#24b2a0';RED='#e88679'


def compact_inr(amount):
    for scale,suffix in ((1_000_000_000,'B'),(1_000_000,'M'),(1_000,'K')):
        if abs(amount)>=scale:
            value=f'{amount/scale:.2f}'
            return f'₹{value.rstrip("0").rstrip(".") if suffix=="K" else value}{suffix}'
    return '₹'+f'{amount:.2f}'.rstrip('0').rstrip('.')


def style(fig,height=350):
    fig.update_layout(height=height,paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=4,r=18,t=20,b=12),legend=dict(orientation='h',y=1.16,x=0),
        font=dict(family='Arial',size=12),hoverlabel=dict(namelength=-1),separators='.,')
    fig.update_xaxes(automargin=True,showgrid=False)
    fig.update_yaxes(automargin=True,gridcolor='rgba(128,128,128,.16)',zerolinecolor='rgba(128,128,128,.35)')
    return fig


def charts(p):
    trend=p['trend'];x=[r['month'].strftime('%b %Y') for r in trend];fig=go.Figure()
    for field,label,color in [('revenue','Service revenue',BLUE),('expenses','Total expenses',RED)]:
        fig.add_bar(name=label,x=x,y=[float(r[field]) for r in trend],marker_color=color,
            customdata=[money(r[field]) for r in trend],hovertemplate='%{x}<br>%{customdata}<extra>%{fullData.name}</extra>')
    fig.add_scatter(name='Net profit',x=x,y=[float(r['profit']) for r in trend],mode='lines+markers',line=dict(color=TEAL,width=3),
        customdata=[[money(r['profit']),f"{r['margin_pct']:.4f}%" if r['margin_pct'] is not None else 'Undefined'] for r in trend],
        hovertemplate='%{x}<br>%{customdata[0]}<br>Profit / service revenue %{customdata[1]}<extra>Net profit</extra>')
    fig.update_layout(barmode='group');fig.update_yaxes(title='INR',tickformat='~s')
    ticks=sorted({round(i*(len(x)-1)/3) for i in range(4)})
    fig.update_xaxes(tickmode='array',tickvals=[x[i] for i in ticks],tickangle=-30)
    output=[('Monthly financial performance',style(fig,340))]
    for title,items,namefield,color in [('Expense categories',p['categories'],'account_name',RED),('Top 10 vendors',p['top_vendors'],'vendor_name',TEAL)]:
        labels=['<br>'.join(textwrap.wrap(r[namefield],22)) for r in items]
        custom=[[r[namefield],money(r['amount']),'Undefined' if r['share_pct'] is None else f"{r['share_pct']:.2f}%",r['rank']] for r in items]
        fig=go.Figure(go.Bar(orientation='h',y=labels,x=[float(r['amount']) for r in items],marker_color=color,customdata=custom,
            hovertemplate='%{customdata[0]}<br>%{customdata[1]} · %{customdata[2]} of population<br>Rank %{customdata[3]}<extra></extra>'))
        if title=='Expense categories':
            fig.update_traces(text=[compact_inr(r['amount']) for r in items],textposition='outside',
                textangle=0,textfont=dict(size=12),constraintext='none',cliponaxis=False)
            amounts=[float(r['amount']) for r in items]
            low=min([0]+amounts);high=max([0]+amounts);padding=(high-low or 1)*.65
            fig.update_xaxes(range=[low-padding if low<0 else 0,high+padding])
        fig.update_xaxes(title='INR · before GST',tickformat='~s')
        fig.update_yaxes(autorange='reversed',type='category',showgrid=False)
        output.append((title,style(fig,max(300,42*len(items)+65))))
    return output
