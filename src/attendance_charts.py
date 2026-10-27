"""Pure presentation and reproducible insights from authorized PQ-06 payloads."""
from datetime import date
from decimal import Decimal
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .workforce_charts import _style, BLUE, ORANGE, month_label


def number(value, kind='count'):
    if value is None:
        return 'Unavailable'
    return f'{value:.4%}' if kind=='ratio' else f'{value:,.1f}' if kind=='hours' else f'{value:,.0f}'


def reason_text(status):
    """Scope-safe explanations: never identify the protected residual cohort."""
    return {
        'AVAILABLE':'Available: validated calculation and disclosure checks passed.',
        'NO_DATA':'No records for the chosen period and departments.',
        'MISSING_PERIOD':'Source data missing for part of this period; a partial total would be misleading.',
        'MISSING_INPUT':'A required source value is missing; this is not a privacy restriction.',
        'ZERO_DENOMINATOR':'The recorded denominator is zero; a rate cannot be calculated.',
        'SOURCE_WARNING_WITHHELD':'Source validation has unresolved warnings; this is not a privacy restriction.',
        'PRIVACY_CROSS_METRIC_INFERENCE':'Privacy restricted: combining this rate with other released measures could reveal individual attendance information. Some department or month selections are available.',
        'PRIVACY_OVERTIME_CONTRIBUTORS_OR_ZERO_RESIDUAL':'Privacy restricted: contributor or historical differencing checks prevent this overtime total. Authorized department observations are shown separately below.',
        'QUANTITATIVE_PRIVACY_WITHHELD':'Privacy restricted: this scope has not passed joint disclosure checks. Try an authorized department or month.',
        'UNAVAILABLE':'The reporting calculation did not produce a valid result; review the reporting checks.',
    }.get(status,'A reporting check did not produce a releasable result.')


def gap_notes(rows,field):
    return list(dict.fromkeys(reason_text(r.get('calculation_status',{}).get(field,'NO_DATA'))
        for r in rows if r[field] is None))


def fallback_observations(product):
    """Choose the latest independently authorized observations for restricted KPIs."""
    late_rate=max((r for r in product['monthly']
        if r['late_rate'] is not None and r['calculation_status']['late_rate']=='AVAILABLE'),
        key=lambda r:r['month'],default=None)
    overtime=max((r for r in product.get('department_monthly',[])
        if r['overtime_hours'] is not None and r['calculation_status']['overtime_hours']=='AVAILABLE'),
        key=lambda r:(r['month'],r['label']),default=None)
    return dict(late_rate=late_rate,overtime_hours=overtime)


def insights(product):
    rows={r['month']:r for r in product['monthly']}
    calendar={r['month']:r for r in product['calendar']['monthly']}
    scope=', '.join(r['label'] for r in product['departmental']) or 'Selected departments'
    if product.get('synthetic') is False and set(product['selected_departments'])=={d for d,_ in product['departments']}:
        scope='Company (all authorized department groups)'
    candidates=[]
    for month,row in rows.items():
        previous=date(month.year-1,12,1) if month.month==1 else month.replace(month=month.month-1)
        old=rows.get(previous,{}).get('attendance_rate')
        value=row['attendance_rate']
        if old is None or value is None:
            continue
        change=(value-old)*100
        text=(f'{month_label(month)} | {scope}: attendance {value:.2%}, '
              f'{change:+.2f} percentage points versus {month_label(previous)} ({old:.2%}).')
        prior=rows.get(month.replace(year=month.year-1),{}).get('attendance_rate')
        if prior is not None:
            text+=f' Same month last year: {prior:.2%}; change {(value-prior)*100:+.2f} percentage points.'
        context=calendar[month]
        if context['status']=='AVAILABLE':
            text+=f" Source-supplied calendar: {context['holiday_count']} flagged holidays and {context['working_days']} working days."
            prior_context=calendar.get(previous)
            if prior_context and prior_context['status']=='AVAILABLE':
                text+=(f" Calendar context to investigate, not a cause: "
                    f"{context['working_days']} versus {prior_context['working_days']} company-calendar "
                    f"working days and {context['holiday_count']} versus {prior_context['holiday_count']} "
                    'source-flagged holidays month over month.')
        direction='a smaller' if change<0 else 'a larger' if change>0 else 'an unchanged'
        text+=f' Recorded presence covered {direction} share of scheduled employee-days; this movement is a candidate for attendance-record review.'
        text+=' This is a monthly observation; the data does not establish a daily pattern or a cause.'
        candidates.append((abs(change),month,text))
    return [text for _,_,text in sorted(candidates,key=lambda x:(-x[0],x[1]))[:3]]


def charts(product):
    monthly=product['monthly'];departments=product['departmental'];context=product['calendar']
    x=[r['month'] for r in monthly]
    def line(field,label,ratio=False):
        values=[r[field] for r in monthly]
        fig=go.Figure(go.Scatter(x=x,y=values,mode='lines+markers+text',
            text=['' if v is None else f'{v:.1%}' if ratio else f'{v:,.1f}' for v in values],
            textposition=['top center' if i%2==0 else 'bottom center' for i in range(len(values))],
            textfont=dict(size=11),cliponaxis=False,
            connectgaps=False,line=dict(color=BLUE,width=3),name=label,
            hovertemplate='%{x|%b %Y}<br>'+label+(': %{y:.4%}' if ratio else ': %{y:,.1f} h')+'<extra></extra>'))
        fig=_style(fig,x_title='Observation month',y_title=label)
        fig.update_yaxes(tickformat='.2%' if ratio else ',.1f',dtick=None)
        fig.update_xaxes(tickformat='%b<br>%Y',nticks=5)
        if all(r[field] is None for r in monthly):
            fig.add_annotation(text='See the availability explanation below.',xref='paper',yref='paper',x=.5,y=.5,showarrow=False,font=dict(size=11))
            fig.update_yaxes(range=[0,1])
        return fig
    # Calendar markers occupy their own strip: no marker y coordinate can be
    # mistaken for an invented daily attendance measurement.
    attendance=make_subplots(rows=2,cols=1,shared_xaxes=True,row_heights=[.85,.15],vertical_spacing=.08)
    attendance.add_trace(line('attendance_rate','Attendance rate',True).data[0],row=1,col=1)
    if context['holidays']:
        attendance.add_trace(go.Scatter(x=context['holidays'],y=[0]*len(context['holidays']),
            mode='markers',marker=dict(symbol='diamond',color=ORANGE,size=7),
            name='Company-calendar holiday',hovertemplate='%{x|%d %b %Y}<br>Source-flagged holiday; no daily attendance observation<extra></extra>'),row=2,col=1)
    for run in context['long_weekends']:
        attendance.add_vrect(x0=run['start'],x1=run['end'],fillcolor=ORANGE,opacity=.18,line_width=0,row=2,col=1)
    attendance.add_trace(go.Scatter(x=[r['month'].replace(day=15) for r in context['monthly']],
        y=[-.5]*len(context['monthly']),mode='text',
        text=['' if r['holiday_count'] is None else str(r['holiday_count']) for r in context['monthly']],
        textfont=dict(size=10),showlegend=False,name='Monthly flagged holiday count',
        hovertemplate='%{x|%b %Y}<br>Source-flagged holidays: %{text}<extra></extra>'),row=2,col=1)
    attendance=_style(attendance,x_title='',y_title='Attendance rate')
    attendance.update_yaxes(tickformat='.2%',dtick=None,row=1,col=1)
    attendance.update_yaxes(visible=False,range=[-1,1],row=2,col=1)
    attendance.update_xaxes(tickformat='%b<br>%Y',nticks=5,row=2,col=1)
    result=[('Monthly attendance and company-calendar context',
        'Attendance uses scheduled employee-days. Diamonds mark source-supplied holidays; strip numbers count flagged holidays per month. Shaded spans mark long weekends. Calendar context does not establish causation.',attendance)]
    fig=go.Figure(go.Bar(x=[r['attendance_rate'] for r in departments],y=[r['label'] for r in departments],
        orientation='h',marker_color=BLUE,text=['' if r['attendance_rate'] is None else f"{r['attendance_rate']:.1%}" for r in departments],
        textposition='outside',cliponaxis=False,hovertemplate='%{y}<br>Attendance: %{x:.4%}<extra></extra>'))
    fig=_style(fig,x_title='Attendance rate',y_title='Department',count_axis='x')
    fig.update_xaxes(tickformat='.2%',dtick=None);fig.update_yaxes(autorange='reversed')
    result.append(('Department attendance comparison','Rates use summed authorized components over the selected period. Unavailable departments remain gaps.',fig))
    fig=go.Figure(go.Bar(x=x,y=[r['late_arrivals'] for r in monthly],marker_color=BLUE,
        text=['' if r['late_arrivals'] is None else f"{r['late_arrivals']:,.0f}" for r in monthly],textposition='outside',cliponaxis=False,
        hovertemplate='%{x|%b %Y}<br>Late arrivals: %{y:,.0f}<extra></extra>'))
    result.append(('Monthly late-arrival events','Event counts are distinct from the late-arrival rate denominator of present days.',_style(fig,x_title='Month',y_title='Late-arrival events')))
    late_rate=line('late_rate','Late-arrival rate',True)
    restricted=[r for r in monthly if r['late_rate'] is None and
        r.get('calculation_status',{}).get('late_rate','NO_DATA').startswith(('PRIVACY','QUANTITATIVE_PRIVACY'))]
    source_unavailable=[r for r in monthly if r['late_rate'] is None and r not in restricted]
    late_rate_note='Late check-ins divided by present days; no averaging of employee rates.'
    if restricted or source_unavailable:
        status=make_subplots(rows=2,cols=1,shared_xaxes=True,
            row_heights=[.84,.16],vertical_spacing=.04)
        status.add_trace(late_rate.data[0],row=1,col=1)
        for rows,name,symbol,color,description in (
            (restricted,'Privacy restricted','x',ORANGE,'Privacy restricted'),
            (source_unavailable,'Source / calculation unavailable','circle-open','#7F7F7F','Source or calculation unavailable')):
            status.add_trace(go.Scatter(x=[r['month'] for r in rows],y=[0]*len(rows),
                mode='markers',marker=dict(symbol=symbol,color=color,size=10),name=name,
                customdata=[reason_text(r.get('calculation_status',{}).get('late_rate','NO_DATA')) for r in rows],
                hovertemplate='%{x|%b %Y}<br>'+description+': %{customdata}<extra></extra>'),
                row=2,col=1)
        late_rate=_style(status,x_title='Observation month',y_title='Late-arrival rate')
        late_rate.update_layout(height=360,margin=dict(t=65,r=28,b=45))
        late_rate.update_yaxes(tickformat='.2%',dtick=None,rangemode='normal',row=1,col=1)
        late_rate.update_yaxes(visible=False,range=[-1,1],row=2,col=1)
        late_rate.update_xaxes(showticklabels=False,row=1,col=1)
        late_rate.update_xaxes(tickformat='%b<br>%Y',nticks=5,row=2,col=1)
        late_rate_note+=' X markers identify privacy-restricted months; open circles identify source or calculation unavailability. Line segments do not cross unavailable months.'
    result.append(('Monthly late-arrival rate',late_rate_note,late_rate))
    fig=go.Figure(go.Bar(y=[r['label'] for r in departments],x=[r['late_arrivals'] for r in departments],orientation='h',
        marker_color=BLUE,text=['' if r['late_arrivals'] is None else f"{r['late_arrivals']:,.0f}" for r in departments],
        textposition='outside',cliponaxis=False,
        customdata=[['Privacy restricted / unavailable' if r['late_rate'] is None else f"{r['late_rate']:.4%}"] for r in departments],
        hovertemplate='%{y}<br>Late events: %{x:,.0f}<br>Late rate: %{customdata[0]}<extra></extra>'))
    fig=_style(fig,x_title='Late-arrival events',y_title='Department',count_axis='x')
    fig.update_yaxes(autorange='reversed')
    result.append(('Department late arrivals','Counts and rates cover the same selected department-month records.',fig))
    overtime=line('overtime_hours','Recorded overtime hours')
    overtime_note='Attendance-recorded hours; payroll pay and payroll-paid hours are separate measures.'
    if any(r['overtime_hours'] is None for r in monthly):
        # Safe component observations remain useful when their combined total
        # would expose a protected residual. Never label their sum company total.
        detail=product.get('department_monthly',[])
        safe_labels={r['department_id']:r['label'] for r in detail if r['overtime_hours'] is not None}
        if safe_labels:
            overtime=make_subplots(rows=len(safe_labels),cols=1,shared_xaxes=True,
                subplot_titles=list(safe_labels.values()),vertical_spacing=.08)
            for index,(dept,label) in enumerate(safe_labels.items()):
                rows=[r for r in detail if r['department_id']==dept]
                overtime.add_scatter(x=[r['month'] for r in rows],y=[r['overtime_hours'] for r in rows],name=label,
                    mode='lines+markers+text',connectgaps=False,text=['' if r['overtime_hours'] is None else f"{r['overtime_hours']:,.1f}" for r in rows],
                    textposition=['top center' if i%2==0 else 'bottom center' for i in range(len(rows))],
                    textfont=dict(size=10),cliponaxis=False,showlegend=False,line=dict(color=BLUE,width=2),
                    hovertemplate='%{x|%b %Y}<br>'+label+': %{y:,.1f} h<extra></extra>',row=index+1,col=1)
            overtime=_style(overtime,x_title='',y_title='Hours')
            overtime.update_xaxes(tickformat='%b<br>%Y',nticks=5)
            overtime.update_xaxes(title='Observation month',row=len(safe_labels),col=1)
            overtime.update_yaxes(title='Hours',tickformat=',.0f',dtick=None)
            overtime.update_annotations(font=dict(size=12))
            overtime.update_layout(height=max(360,180*len(safe_labels)),margin=dict(b=55))
            overtime_note='Authorized department observations only; the combined selection remains restricted. Gaps preserve withheld observations. These lines are not a company total.'
    result.append(('Recorded overtime hours',overtime_note,overtime))
    fig=go.Figure()
    labels={r['code']:r['label'] for row in monthly for r in row['leave_by_type']}
    for index,(code,label) in enumerate(sorted(labels.items())):
        fig.add_bar(x=x,y=[next((r['days'] for r in row['leave_by_type'] if r['code']==code),None) for row in monthly],
            text=['' if (v:=next((r['days'] for r in row['leave_by_type'] if r['code']==code),None)) is None else f'{v:,.0f}' for row in monthly],textposition='inside',
            name=label,marker_color=BLUE if index%2==0 else ORANGE,marker_pattern_shape=['','/','x','.','\\','-'][index%6],
            hovertemplate='%{x|%b %Y}<br>'+label+': %{y:,.0f} recorded days<extra></extra>')
    fig.update_layout(barmode='stack')
    fig.add_scatter(x=x,y=[r['leave_days'] for r in monthly],mode='text',name='Approved total',showlegend=False,
        text=['' if r['leave_days'] is None else f"{r['leave_days']:,.0f}" for r in monthly],textposition='top center',
        cliponaxis=False,hovertemplate='%{x|%b %Y}<br>Approved total: %{y:,.0f} recorded days<extra></extra>')
    result.append(('Approved leave days by request start month',
        'Recorded source duration is assigned wholly to the starting month, including cross-month requests. These are approved requests, not leave taken.',_style(fig,x_title='Request start month',y_title='Recorded approved days')))
    fig=go.Figure()
    for field,label,color in [('working_days','Calendar working days',BLUE),('holiday_count','Source-flagged holidays',ORANGE)]:
        fig.add_bar(x=[r['month'] for r in context['monthly']],y=[r[field] for r in context['monthly']],name=label,marker_color=color,
            text=['' if r[field] is None else f"{r[field]:,.0f}" for r in context['monthly']],textposition='outside',cliponaxis=False,
            hovertemplate='%{x|%b %Y}<br>'+label+': %{y:,.0f}<extra></extra>')
    fig.update_layout(barmode='group')
    result.append(('Source-supplied company calendar','Calendar days are counted once per month, independently of department size. Unknown flags produce unavailable counts.',_style(fig,x_title='Month',y_title='Calendar days')))
    fields=['attendance_rate','attendance_rate','late_arrivals','late_rate','late_arrivals','overtime_hours','leave_days',None]
    final=[]
    for index,((title,note,fig),field) in enumerate(zip(result,fields)):
        if field:
            rows=departments if index in (1,4) else monthly
            note+=' '+' '.join(gap_notes(rows,field))
        fig.update_layout(margin=dict(t=42,r=55),uniformtext=dict(minsize=9,mode='hide'))
        if index in (1,4):
            fig.update_layout(height=max(320,len(departments)*48),margin=dict(l=8,r=62))
            fig.update_yaxes(tickvals=[r['label'] for r in departments],
                ticktext=[r['label'].replace(' & ',' &<br>') for r in departments],tickfont=dict(size=11),title=None)
            fig.update_xaxes(range=[0,max([float(v) for v in fig.data[0].x if v is not None],default=1)*1.3])
            if index==4:fig.update_xaxes(nticks=4,tickformat='~s',dtick=None)
        elif index not in (0,5):
            fig.update_xaxes(tickformat='%b<br>%Y',nticks=5)
            fig.update_layout(legend=dict(orientation='h',y=-.3,font=dict(size=11)),margin=dict(b=95))
        if index in (2,7):fig.update_layout(uniformtext=dict(minsize=9,mode='show'))
        if index in (0,3,5):fig.update_yaxes(rangemode='normal',dtick=None)
        final.append((title,note.strip(),fig))
    return final
