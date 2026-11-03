"""PQ-11 financial dashboard. Company values are released by the host service."""
from decimal import Decimal
import csv
import io

import streamlit as st

from src.workforce_runtime import company_resource,local_owner_session
from src.profit_loss_reporting import CompanyProfitLossService
from src.profit_loss_charts import charts
from src.payroll_metrics import money
from src.metric_governance import Denied

st.title('Profit & Loss and Expenses')
st.caption('PulseIQ Analytics | Finance review • INR • Accrual basis • Source cutoff: 30 Sep 2026')
st.html('''<style>
.st-key-pq11_cards [data-testid="stMetricValue"]{font-size:clamp(1rem,1.6vw,1.65rem)}
.st-key-pq11_page [data-testid="stDataFrame"]{max-width:100%}
.st-key-pq11_page [data-testid="stVerticalBlock"]{background:transparent !important}
div.st-key-pq11_page.st-key-pq11_page[data-testid="stVerticalBlock"]{background:transparent !important;border:0 !important;padding:0}
body:has(.st-key-pq11_page) h1,.st-key-pq11_page h3,.st-key-pq11_page [data-testid="stMetricValue"]{color:inherit}
body:has(.st-key-pq11_page) [data-testid="stCaptionContainer"]{color:inherit !important;opacity:.8}
body:has(.st-key-pq11_page) [data-testid="stCaptionContainer"] p{color:inherit !important;opacity:1}
.st-key-pq11_categories .bartext{fill:currentColor !important}
.st-key-pq11_page [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] [data-testid="stPlotlyChart"]){padding:14px}
@media(max-width:767px){.st-key-pq11_cards [data-testid="stMetricValue"]{font-size:1.55rem}}
</style>''')
try:
    authority=company_resource();caller=local_owner_session(authority)
    if caller is None:
        token=st.text_input('Company access token',type='password',key='pq11_token')
        if not token:st.info('Sign in to view company financial aggregates.');st.stop()
        caller=authority.authenticate(token)
    service=CompanyProfitLossService(authority);meta=service.query(caller,catalog_only=True)
    options=[None]+meta['months']
    month=st.selectbox('Reporting month',options,index=len(options)-1,
        format_func=lambda m:'All available months' if m is None else m.strftime('%b %Y'),key='pq11_month')
    p=service.query(caller,month=month)
except Denied as exc:
    st.warning('Financial reporting is withheld: '+str(exc).replace('_',' ').title()+'. Refresh validated reporting using the documented owner workflow.');st.stop()

pct=lambda v:'Undefined' if v is None else f'{v:.2f}%'
t=p['totals']
with st.container(key='pq11_page'):
    st.caption(f"Selected scope: {p['scope']} • Company totals • All spending views and P&L below follow this selector.")
    with st.container(key='pq11_cards'):
        for columns,fields in [(st.columns(2),[('Service revenue','revenue'),('Total expenses','expenses')]),
                               (st.columns(2),[('Net profit','profit'),('Net profit / service revenue','margin_pct')])]:
            for box,(label,field) in zip(columns,fields):
                with box:st.metric(label,pct(t[field]) if field=='margin_pct' else money(t[field]))
    st.caption(f"Net profit = service revenue + interest ({money(t['other_income'])}) − ledger expenses. M18 uses net profit / service revenue; it includes interest and is not a gross-margin measure.")
    figures=charts(p)
    st.subheader(figures[0][0]);st.caption('Full available history · Apr 2025–Sep 2026 · Same INR axis for all three measures. The month selector controls the detail views below.')
    st.plotly_chart(figures[0][1],width='stretch',config=dict(displayModeBar=False),key='pq11_trend')
    st.subheader('Monthly P&L')
    st.caption(f"{p['scope']} · Amounts in INR; expenses are costs, including negative credits where recorded.")
    st.dataframe([{'Financial line':r['line'],'Value':pct(r['value']) if r['unit']=='%' else money(r['value'])} for r in p['pnl']],
                 hide_index=True,width='stretch')
    left,right=st.columns(2)
    with left:
        st.subheader('Expense categories')
        st.caption('All ledger expenses · Shares use total ledger expenditure, including adjustments.')
        if p['category_changes']:
            driver=p['category_changes'][0]
            direction='Largest increase' if driver['change']>0 else 'Smallest decrease' if driver['change']<0 else 'Largest change (no increase)'
            st.caption(f"{direction} vs {p['previous']['month']:%b %Y}: {driver['account_name']} ({money(driver['change'])}).")
        st.plotly_chart(figures[1][1],width='stretch',config=dict(displayModeBar=False),key='pq11_categories')
    with right:
        st.subheader('Top 10 vendors')
        st.caption('Vendor bills before GST · Shares use all selected bills, including vendors outside the top 10.')
        st.plotly_chart(figures[2][1],width='stretch',config=dict(displayModeBar=False),key='pq11_vendors')
    st.caption(f"Vendor-bill population: {money(p['bill_total'])}; top {len(p['top_vendors'])}: {money(sum((r['amount'] for r in p['top_vendors']),Decimal(0)))}. Ledger expenses outside bills: {money(p['ledger_outside_bills'])}. Bills are already in the ledger and are never added again.")
    if p['bill_ledger_status']=='PASS':st.success('Bill-to-ledger control: every bill matches one category posting, on the same date and for the same amount before GST.')
    else:st.error(f"Bill-to-ledger control failed for {p['audit']['bill_ledger_exceptions']} bills. Vendor and ledger populations remain separate; investigate before acceptance.")
    if p['audit']['unmapped_vendor_bills'] or p['audit']['unmapped_category_bills']:
        st.warning(f"Unmapped vendor bills: {p['audit']['unmapped_vendor_bills']}; unmapped category bills: {p['audit']['unmapped_category_bills']}. Amounts are retained with explicit labels.")
    with st.expander('Exact category and vendor values'):
        st.dataframe([{'Category':r['account_name'],'Amount (INR)':money(r['amount']),'Share':pct(r['share_pct'])} for r in p['categories']],hide_index=True,width='stretch')
        st.dataframe([{'Rank':r['rank'],'Vendor':r['vendor_name'],'Spend (INR)':money(r['amount']),'Bill share':pct(r['share_pct'])} for r in p['vendors']],hide_index=True,width='stretch')
        if p['category_changes']:
            st.caption(f"Category movement vs {p['previous']['month']:%b %Y}. Categories with no postings in a complete ledger month contribute zero to this comparison.")
            st.dataframe([{'Category':r['account_name'],'Selected month':money(r['current']),'Previous month':money(r['previous']),'Change (INR)':money(r['change'])} for r in p['category_changes']],hide_index=True,width='stretch')
    st.subheader('Management findings')
    for i,text in enumerate(p['findings'],1):st.markdown(f'**{i}.** {text}')
    st.subheader('Financial reconciliation')
    st.caption('Tables scroll horizontally on phones; the financial tie-out is also available as CSV.')
    tie=[{'Metric':r['metric'],'Period':r['period'],'Calculated (INR)':money(r['calculated']),
          'Headline reference':'Not supplied','Absolute difference':'Not evaluable','Status':r['status']} for r in p['tie_out']]
    st.dataframe(tie,hide_index=True,width='stretch')
    stream=io.StringIO();writer=csv.DictWriter(stream,fieldnames=list(p['tie_out'][0]));writer.writeheader();writer.writerows(p['tie_out'])
    st.download_button('Download financial tie-out',stream.getvalue(),'pq11_financial_tie_out.csv','text/csv')
    with st.expander('Source lineage and financial controls'):
        st.write('M16: service income accounts 4001–4004, credit-positive. Other income: interest account 4900. M17: negative sum of signed ledger amounts on detail 4xxx and 5xxx accounts. M18: M17 / M16 × 100; zero revenue gives an undefined percentage. Group headings are excluded; parent totals are derived from their detail accounts.')
        st.write('Categories use signed ledger expense amounts. Vendor spending uses fact_expense.amount_excl_gst by bill date, joined once to dim_vendor; paid and unpaid bills are included. GST and payment journal legs are excluded from expense measurement. Negative adjustments remain in the ledger. Vendor totals need not equal all ledger expenses.')
        st.write(f"Used {p['audit']['pnl_ledger_rows_used']:,} P&L journal lines; {p['audit']['balance_sheet_rows_outside_pnl']:,} balance-sheet lines are outside P&L; {p['audit']['heading_ledger_rows_excluded']} heading postings excluded; all {p['audit']['fact_expense']} bills retained. Full-source counts apply across all available months.")
        st.caption(f"Authenticated internal review • Global quality gate: {p['global_gate']} (unrelated current AI feed). No individual payroll or employee identifiers are released. Financial aggregates have no employee-group minimum in M16–M18; existing workforce privacy controls remain intact.")
    st.subheader('Revenue grew, but margin fell — what could explain it?')
    st.caption('Three hypotheses to investigate. These are possible causes, not established explanations of the selected period.')
    for i,h in enumerate(p['hypotheses'],1):
        with st.expander(f"{i}. {h['cause']}"):
            st.write(h['why']);st.markdown('**Data needed:** '+h['data'])
            st.markdown('**Verification:** '+h['method']);st.markdown('**Current support:** '+h['support'])
