"""PQ-12 executive collections and cash movement dashboard."""
import csv
import io
import streamlit as st
from src.workforce_runtime import company_resource,local_owner_session
from src.receivables_reporting import CompanyReceivablesService
from src.receivables_charts import charts
from src.payroll_metrics import money
from src.metric_governance import Denied

st.title('Receivables & Cash Flow')
st.caption('PulseIQ Analytics | Prioritize collections, understand payment cycles and plan cash requirements · INR')
st.html('''<style>
.st-key-pq12_page [data-testid="stVerticalBlock"]{background:transparent !important}
div.st-key-pq12_page.st-key-pq12_page[data-testid="stVerticalBlock"]{border:0 !important;padding:0}
.st-key-pq12_page [data-testid="stMetricValue"]{font-size:clamp(1rem,1.7vw,1.7rem)}
body:has(.st-key-pq12_page) h1,.st-key-pq12_page h3,.st-key-pq12_page [data-testid="stMetricValue"]{color:inherit}
body:has(.st-key-pq12_page) [data-testid="stCaptionContainer"]{color:inherit !important;opacity:.85}
body:has(.st-key-pq12_page) [data-testid="stCaptionContainer"] p{color:inherit !important;opacity:1}
.st-key-pq12_page [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] [data-testid="stPlotlyChart"]){padding:12px}
body:has(.st-key-pq12_page) [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] [data-testid="stMetric"]),
body:has(.st-key-pq12_page) [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] [data-testid="stPlotlyChart"]){background:light-dark(#FFFFFF,#262730) !important}
@media(max-width:767px){.st-key-pq12_page [data-testid="stMetricValue"]{font-size:1.3rem}}
</style>''')
try:
    authority=company_resource();caller=local_owner_session(authority)
    if caller is None:
        token=st.text_input('Company access token',type='password',key='pq12_token')
        if not token:st.info('Sign in to view company financial aggregates.');st.stop()
        caller=authority.authenticate(token)
    service=CompanyReceivablesService(authority);meta=service.query(caller,catalog_only=True)
    names={r['client_id']:r['client_name'] for r in meta['clients']}
    with st.container(key='pq12_filters'):
        client=st.selectbox('Client',[None]+list(names),format_func=lambda v:'All clients' if v is None else names[v])
        left,right=st.columns(2)
        start=left.selectbox('Cash period start',meta['months'],format_func=lambda d:d.strftime('%b %Y'))
        end=right.selectbox('Cash period end',meta['months'],index=len(meta['months'])-1,format_func=lambda d:d.strftime('%b %Y'))
    if start>end:st.info('Choose a cash period end on or after the start.');st.stop()
    p=service.query(caller,client=client,start=start,end=end)
except Denied as exc:
    st.warning('Financial reporting is withheld: '+str(exc).replace('_',' ').title()+'. Refresh validated reporting using the documented owner workflow.');st.stop()

t=p['totals'];pct=lambda v:'Undefined' if v is None else f'{v:.2f}%'
with st.container(key='pq12_page'):
    st.caption(f"Fixed snapshot: {p['cutoff']:%d %b %Y} · Historical data, not live balances · Verified: {p['evaluated_at']} · {names.get(client,'All clients')}")
    st.caption('Open statuses: SENT, OVERDUE, PARTIALLY_PAID. Snapshot ageing and lifetime settled-invoice behaviour follow Client only; cash-period controls affect monthly cash figures only.')
    with st.container(key='pq12_cards'):
        fields=[('Open receivables',money(t['open'])),('Overdue receivables · M21',money(t['overdue'])),('Overdue share',pct(t['overdue_share'])),
                ('Average days to pay','No settlements' if t['average_days'] is None else f"{t['average_days']:.2f} days")]
        for i in (0,2):
            for col,(label,value) in zip(st.columns(2),fields[i:i+2]):col.metric(label,value)
    st.caption(f"Payment-speed denominator: {t['settled_count']} verified fully settled invoices through the cutoff. Average is per invoice; this is not M20 DSO.")
    figures=charts(p)
    st.subheader('Receivables ageing');st.caption('Current means due after cutoff; due today is day 0 in 0–30. Past due means due date strictly before cutoff. Day 90 belongs to 61–90; >90 starts at day 91.')
    st.plotly_chart(figures[0][1],width='stretch',key='pq12_ageing',config=dict(displayModeBar=False))
    st.success(f"Ageing reconciliation: open {money(t['open'])} = five categories {money(t['open']-p['reconciliation_difference'])}; difference {money(p['reconciliation_difference'])} (exact).")
    st.caption('On phones, swipe tables horizontally to see every amount, count and ageing detail.')
    st.dataframe([{'Ageing':r['bucket'],'Outstanding INR':money(r['amount']),'Share':pct(r['share_pct']),'Invoices':r['invoices']} for r in p['ageing']],hide_index=True,width='stretch')
    left,right=st.columns(2)
    with left:
        st.subheader('Observed payment speed');st.caption('Top 10 by actual average calendar days, compared with invoice contractual terms. Long agreed terms alone do not imply late payment.')
        if t['settled_count']:st.plotly_chart(figures[1][1],width='stretch',key='pq12_speed',config=dict(displayModeBar=False))
        else:st.info('No verified fully settled invoices for this client.')
    with right:
        st.subheader('Highest overdue exposure');st.caption('Top 10 by outstanding money strictly past due at the fixed snapshot.')
        if p['priority']:st.plotly_chart(figures[2][1],width='stretch',key='pq12_exposure',config=dict(displayModeBar=False))
        else:st.info('No overdue outstanding balances for this client.')
    st.subheader('Collections priority')
    st.caption('Rank by overdue INR descending, then oldest overdue days descending, then client ID. Confirm disputes and promised dates before action; no unvalidated risk score.')
    if p['priority']:
        st.dataframe([{'Rank':r['rank'],'Client':r['client_name'],'Overdue INR':money(r['overdue_balance']),'Overdue share':pct(r['overdue_share']),'Invoices':r['overdue_count'],'Oldest days':r['oldest_days']} for r in p['priority']],hide_index=True,width='stretch')
    else:st.info('The collections queue is empty in this client scope.')
    with st.expander('All client payment behaviour and sample sizes'):
        st.caption('Observed invoice terms come from due date minus invoice date. Client terms and descriptive behaviour labels are source context; they do not prove observed lateness.')
        st.dataframe([{'Client':r['client_name'],'Settled invoices':r['settled_count'],'Average days':r['average_days'],'Median days':r['median_days'],'Average invoice terms':r['average_terms'],'Days beyond terms':r['beyond_terms'],'Client terms':r['payment_terms_days'],'Source label':r['payment_behaviour']} for r in p['behaviour']],hide_index=True,width='stretch')
    st.subheader('Monthly customer collections vs company outflows')
    st.caption(f"Cash period: {start:%b %Y} – {end:%b %Y}. Receipts use payment dates; outflows use bank posting dates. All amounts are INR including GST where paid.")
    st.info('Coverage: customer collections versus all identifiable company bank outflows (vendors, salaries, GST, statutory payments and bank charges). Interest is excluded from Cash In; opening cash and internal transfers are excluded. This is not a complete cash-flow statement.')
    if client is not None:st.info('Client filter applies to customer receipts. Company cash out remains company-wide; net movement is withheld because client costs are not allocated.')
    with st.container(key='pq12_cards_cash'):
        for col,(label,value) in zip(st.columns(2),[('Customer cash in',t['cash_in']),('Company cash out',t['cash_out'])]):col.metric(label,money(value))
        if client is None:st.metric('Net · customer collections less company outflows',money(t['net']))
    st.plotly_chart(figures[3][1],width='stretch',key='pq12_cash',config=dict(displayModeBar=False))
    if client is None:st.caption(f"Bank bridge: scoped net {money(t['net'])} + interest {money(t['interest'])} = bank movement {money(t['bank_movement'])}. Difference INR 0.00.")
    with st.expander('Exact monthly cash values and export'):
        st.dataframe([{'Month':r['month'].strftime('%b %Y'),'Customer cash in':money(r['cash_in']),'Company cash out':money(r['cash_out']),'Scoped net':money(r['net']) if r['net'] is not None else 'Not allocated'} for r in p['cash']],hide_index=True,width='stretch')
        stream=io.StringIO();writer=csv.DictWriter(stream,fieldnames=list(p['cash'][0]));writer.writeheader();writer.writerows(p['cash'])
        st.download_button('Download monthly cash values',stream.getvalue(),'pq12_monthly_cash.csv','text/csv')
    st.subheader('Three verified findings')
    for i,finding in enumerate(p['findings'],1):st.markdown(f'**{i}.** {finding}')
    st.subheader('Three Finance questions')
    st.caption('Questions to investigate; these are not established causes or collection instructions.')
    for i,q in enumerate(p['questions'],1):st.markdown(f'**{i}.** {q}')
    with st.expander('Methodology, source controls and quality'):
        st.write('Invoice totals include GST. Open balance is unpaid balance, not lifetime invoiced value. Payments aggregate once per invoice before client joins. Fully settled means PAID, zero balance and verified event sum equal to invoice total; final payment date determines actual days to pay. Partial payments remain outside this denominator.')
        st.write('Cash mapping: 1001 Bank - Operating Account and 1002 Petty Cash. Cash debits increase cash; credits decrease it. Aggregate cash legs once per balanced journal; exclude OPENING and net-zero internal transfers. Vendor bills, payroll expense and accruals are not added to bank payments. Unknown cash classes or unexplained payment differences withhold the report.')
        st.write(f"Source ageing disagreements: {p['audit']['ageing_disagreements']}; source days-to-pay disagreements: {p['audit']['days_to_pay_disagreements']}. Source >90 label is normalized from 90+ days; day 90 remains 61–90. Any disagreements require investigation.")
        st.caption(f"Authenticated internal financial review · global quality gate {p['global_gate']} due to current AI-feed eligibility. No production certification. Existing workforce privacy remains enforced; no employee or contact identifiers are released.")
