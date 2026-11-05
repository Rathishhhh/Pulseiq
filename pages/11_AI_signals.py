"""PQ-14 historical AI leads, supplied forecasts and observed error availability."""
import csv
import io
import streamlit as st
from src.workforce_runtime import company_resource, local_owner_session
from src.ai_signals_reporting import CompanyAISignalsService
from src.ai_signals_metrics import DISCLAIMER, METRICS
from src.ai_signals_charts import anomaly_chart, forecast_chart
from src.metric_governance import Denied

st.title('AI Signals')
st.caption('PulseIQ Analytics | Investigate historical flags. Read forecasts with context.')
st.html('''<style>
body:has(.st-key-pq14_page) h1,.st-key-pq14_page h3,.st-key-pq14_page [data-testid="stMetricValue"]{color:inherit}
body:has(.st-key-pq14_page) [data-testid="stCaptionContainer"] p{color:inherit !important;opacity:1}
body:has(.st-key-pq14_page) [data-testid="stCaptionContainer"]{color:inherit !important;opacity:.88}
.st-key-pq14_page [data-testid="stVerticalBlock"]{background:transparent !important}
div.st-key-pq14_page.st-key-pq14_page[data-testid="stVerticalBlock"]{border:0 !important;padding:0;background:transparent !important}
.st-key-pq14_page [data-testid="stMetricValue"]{font-size:clamp(1.1rem,1.65vw,1.65rem)}
.st-key-pq14_page [data-testid="stAlertContainer"],.st-key-pq14_page [data-testid="stAlertContentInfo"]{background:light-dark(#e8f1fb,#1c3449) !important;color:light-dark(#174a7e,#e1efff) !important}
.st-key-pq14_page [data-testid="stAlertContainer"] p{color:inherit !important}
.st-key-pq14_page [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] [data-testid="stMetric"]),
.st-key-pq14_page [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] [data-testid="stPlotlyChart"]){background:light-dark(#fff,#262730) !important;padding:12px}
</style>''')

try:
    authority = company_resource()
    caller = local_owner_session(authority)
    if caller is None:
        token = st.text_input('Company access token',type='password',key='pq14_token')
        if not token:
            st.info('Sign in to view authorized AI aggregates.'); st.stop()
        caller = authority.authenticate(token)
    service = CompanyAISignalsService(authority)
    meta = service.query(caller,catalog_only=True)
    with st.container(key='pq14_page'):
        st.info('AI-generated, for human review. Flags recommend investigation; they do not prove wrongdoing or financial loss. Forecasts are estimates, not commitments.')
        st.caption(f"Actual data through {meta['cutoff']:%b %Y} · Reporting verification {meta['evaluated_at']} · Global quality gate {meta['global_gate']} · Internal review, not production-certified")
        st.subheader('Historical anomaly review')
        if meta['anomaly_start']:
            st.caption(f"Event periods {meta['anomaly_start']:%b %Y}–{meta['anomaly_end']:%b %Y} · Scored {meta['scored_at']:%d %b %Y %H:%M UTC}. Original timestamps retained; {meta['current_anomalies']} current accepted anomaly rows.")
        labels = dict(meta['categories'])
        categories = st.multiselect('Historical anomaly categories',list(labels),default=list(labels),format_func=labels.get)
        st.caption('Category selection affects anomaly cards, ranking and investigation only. Fixed historical groups protect small categories; no employee, department or date drill-down is released.')
        anomaly_section = st.container()
        # Forecast controls have their own scope and dates.
        st.subheader('Forecast selection')
        metric = st.selectbox('Forecast metric',meta['metrics'],format_func=lambda m: METRICS[m][0],index=meta['metrics'].index('headcount_end'))
        meta = service.query(caller,metric=metric,catalog_only=True)
        scope_labels = dict(meta['scopes'])
        scope = st.selectbox('Forecast scope',list(scope_labels),format_func=scope_labels.get,key='pq14_scope_'+metric)
        meta = service.query(caller,metric=metric,scope=scope,catalog_only=True)
        version = st.selectbox('Model / training vintage',meta['versions'],index=len(meta['versions'])-1,
                               format_func=lambda v:v[0]+' · trained through '+v[1],key='pq14_version_'+metric+scope)
        meta = service.query(caller,metric=metric,scope=scope,version=version,catalog_only=True)
        a,b = st.columns(2)
        start = a.selectbox('Forecast display start',meta['months'],index=meta['months'].index(meta['default_start']),format_func=lambda d:d.strftime('%b %Y'),key='pq14_start_'+metric+scope+str(version))
        end = b.selectbox('Forecast display end',meta['months'],index=len(meta['months'])-1,format_func=lambda d:d.strftime('%b %Y'),key='pq14_end_'+metric+scope+str(version))
        if start > end:
            st.info('Choose a display end on or after the start.'); st.stop()
        with st.spinner('Checking signed sources and authorized actuals…'):
            p = service.query(caller,metric=metric,scope=scope,version=version,start=start,end=end,categories=categories)
        with anomaly_section:
            money = lambda n:f'INR {n:,.2f}'
            priced = [r for r in p['anomalies'] if r['exposure'] is not None]
            for col,(label,value) in zip(st.columns(2),[('Historical flagged cases',f"{p['flagged']:,}"),('Estimated payroll exposure',money(p['exposure']) if priced else 'No monetary categories')]):
                col.metric(label,value)
            st.caption(f"{p['unpriced']:,} selected attendance flags have no monetary estimate. Missing exposure is unavailable, never assumed zero. Counts are supplied flags, not unique people or all operational transactions.")
            if priced:
                lead = priced[0]
                st.subheader(f"{lead['label']} leads selected estimated exposure")
                st.plotly_chart(anomaly_chart(p['anomalies']),width='stretch',key='pq14_anomaly',config=dict(displayModeBar=False))
                st.caption(DISCLAIMER)
                st.write(f"{lead['label']} accounts for {money(lead['exposure'])} across {lead['count']} flagged cases. Selected payroll exposure totals {money(p['exposure'])}. Check source transactions and model explanations before taking action.")
            elif p['anomalies']:
                st.info('Selected attendance flags have no supported monetary exposure. Review their counts below; no money ranking is available for this selection.')
            else:
                st.info('No historical anomaly categories selected. Select a category to view its authorized aggregate.')
            st.subheader('Anomaly investigation context')
            if p['anomalies']:
                st.dataframe([{'Anomaly type':r['label'],'Source':r['source'],'Flagged cases':r['count'],
                               'Estimated exposure':money(r['exposure']) if r['exposure'] is not None else 'Not provided'} for r in p['anomalies']],hide_index=True,width='stretch')
            if p['audit']['restricted_sources']:
                st.warning('At least one source cannot form safe historical groups and is withheld, including its total. Displayed counts and money cover released groups only.')
        st.subheader('Recorded history and model outlook')
        st.caption(f"{METRICS[metric][0]} · {p['scope']} · {METRICS[metric][1]} · {start:%b %Y}–{end:%b %Y}")
        if p['actuals'] or p['errors']:
            st.plotly_chart(forecast_chart(p),width='stretch',key='pq14_forecast',config=dict(displayModeBar=False))
            st.caption(DISCLAIMER)
            actual = next((r for r in reversed(p['actuals']) if r['value'] is not None),None)
            prediction = p['errors'][0] if p['errors'] else None
            if actual:
                st.write(f"Latest released actual: {actual['value']:,.2f} {METRICS[metric][1]} in {actual['month']:%b %Y}. " +
                         (f"First selected forecast: {prediction['forecast']:,.2f} in {prediction['month']:%b %Y}. Review staffing plans and assumptions before using this outlook." if prediction else 'No forecast falls in this display range.'))
            else:
                st.write('No released actual values in this display range. Forecasts remain estimates; unavailable or privacy-restricted actuals appear as gaps.')
            st.caption('Blue solid line: recorded actuals. Orange dashed line: model forecasts. Shaded area: source-supplied 80% range; the source does not specify confidence versus prediction interval or demonstrate calibration. Dotted vertical line: last observed source month. No fabricated link joins history to predictions.')
            st.caption('The vertical axis focuses on displayed values and supplied bounds so changes and uncertainty remain readable; it may not start at zero.')
        else:
            st.info('No actuals or forecasts in this range.')
        st.caption(f"Model: {version[0]} · Training cutoff: {version[1]} · Method: {p['method']}. The feed has no forecast issue timestamp; training vintage is not proof of issue time. Latest training vintage is the default, with model name as a reproducible tie-break; versions can be selected explicitly.")
        st.subheader('Forecast errors and reliability')
        perf = p['performance']
        if not perf['paired']:
            st.info(f"{len(p['errors'])} selected forecast periods; 0 comparable known actuals. Forecast months start after the observed cutoff in the supplied feed. MAE, MAPE, latest observed error and interval coverage cannot yet be measured.")
        else:
            st.write(f"{perf['paired']} comparable periods · MAE {perf['mae']:.2f} {METRICS[metric][1]} · " +
                     (f"MAPE {perf['mape']:.2f}% across {perf['percentage_pairs']} nonzero actuals." if perf['mape'] is not None else 'MAPE undefined: no nonzero actuals.'))
            st.caption(f"Latest comparable period: {perf['latest']:%b %Y}. " +
                       (f"Observed range coverage {perf['coverage']:.2f}% across {perf['interval_pairs']} bounded pairs. " if perf['coverage'] is not None else 'No bounded actual/forecast pairs. ') +
                       'These descriptive errors do not establish model quality without a baseline, horizon and business tolerance.')
        st.caption('Signed error = Forecast − Actual; absolute error = |Forecast − Actual|; APE = |Forecast − Actual| / |Actual| × 100. Zero actuals leave APE undefined. Attrition signed errors use percentage points. Missing or restricted actuals leave all errors blank. MAE is the mean absolute error; MAPE is the mean eligible APE, within one metric, scope and version.')
        st.caption('Swipe the table horizontally on phones. Unavailable errors indicate missing comparisons; the CSV keeps these fields blank.')
        table = [{'Period':r['month'].isoformat(),'Status':r['status'],'Metric':r['metric'],'Unit':r['unit'],'Forecast':r['forecast'],'Actual':r['actual'],
                  'Signed error':r['signed_error'],'Absolute error':r['absolute_error'],'APE %':r['ape'],
                  'Lower 80':r['lower'],'Upper 80':r['upper'],'Interval':r['interval_status'],
                  'Scope':p['scope'],'Model':version[0],'Training cutoff':version[1]} for r in p['errors']]
        display = []
        for row in table:
            entry = {k:row[k] for k in ('Period','Status','Metric','Unit','Forecast','Actual','Signed error','Absolute error','APE %')}
            entry['Status'] = entry['Status'].replace('_',' ').title()
            for field in ('Forecast','Actual','Signed error','Absolute error','APE %'):
                entry[field] = 'Unavailable' if entry[field] is None else f"{entry[field]:,.2f}"
            display.append(entry)
        st.dataframe(display,hide_index=True,width='stretch')
        stream = io.StringIO()
        fields = list(table[0]) if table else ['Period','Metric','Forecast','Actual','Signed error','Absolute error','APE %','Status']
        writer = csv.DictWriter(stream,fieldnames=fields); writer.writeheader(); writer.writerows(table)
        st.download_button('Download forecast error table',stream.getvalue(),'pq14_forecast_errors.csv','text/csv')
        st.markdown('**“Forecast error was 12% last month. Is that good?”**')
        st.write('12% cannot be judged alone. Confirm the measured variable, error formula and forecast horizon; compare a historical or simple baseline, normal variation, financial or staffing consequences, and an agreed business tolerance. Check uncertainty calibration across enough observed periods. The 12% example is not an observed PulseIQ result; this feed has no matching actual months and no measured performance baseline.')
        st.subheader('Attrition-risk review')
        st.write(f"{meta['current_risk']} current accepted attrition-risk predictions. Current risk remains restricted. PQ-07 already provides the validated historical 30 September 2026 aggregate snapshot, with M27’s 10-person minimum and protected High/non-High groups. Review it there; individual predictions are never displayed here.")
        st.page_link('pages/4_Attrition.py',label='Open governed Attrition Analytics')
        with st.expander('Methodology, source quality and exclusions'):
            st.write('Anomalies use reporting_history.fact_anomaly, retained by the established validated pipeline. Select the latest scored_at run per source; tied model versions or duplicate scoring events block release. Categories use the entire historical period and at least five distinct people, plus five positive contributors for monetary groups. Small categories and complementary remainders are pooled before filters. Their constituent names and sizes are withheld.')
            st.write('Estimated exposure is SUM(money_at_risk) over selected flagged payroll results, in INR, once per source record in the chosen run. It is supplied estimated event exposure, not confirmed loss, not an employee salary, not a recoverable amount, and not a deduplicated incident total across periods. Attendance amounts are absent. Population coverage is unverified; a supplied flag count is not operational anomaly prevalence.')
            st.write('Forecast grain: metric × department × month × model × training vintage; duplicate identifiers or series periods block release. Company forecasts use explicit ALL rows, never summed departments or interval endpoints. Actuals pass through PQ-05 headcount or PQ-07 monthly attrition releases; privacy suppression stays in force. A forecast can match only the same measure, scope and exact month, no later than the source cutoff. Future actuals are never inferred from today’s calendar date.')
            st.write('Supplied bounds are labelled an 80% range only. Missing bounds omit the band; malformed bounds block release. No new model, backcast, synthetic actual or historical prediction is generated. Current AI freshness and the global BLOCK remain unchanged. Forecast error statistics require overlapping observations, which the current source does not contain.')
            st.caption('Anomaly models: '+', '.join(meta['anomaly_models'])+f". Selected latest-run rows {p['audit']['selected_run_rows']}; superseded rows excluded {p['audit']['superseded_rows']}.")
except Denied as exc:
    st.warning('AI signals are withheld: '+str(exc).replace('_',' ').title()+'. Refresh validated reporting using the documented local owner workflow.')
    st.stop()
