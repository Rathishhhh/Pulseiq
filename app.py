"""PQ-05 multipage Streamlit entry point."""

from pathlib import Path
import streamlit as st

st.set_page_config(page_title='PulseIQ | Workforce',page_icon='📊',layout='wide')
st.html('<style>'+ (Path(__file__).parent/'assets/workforce.css').read_text()+'</style>')
page=st.navigation([
    st.Page('pages/12_Executive_scorecard.py',title='Executive Company Health'),
    st.Page('pages/1_Workforce.py',title='Workforce & headcount',default=True),
    st.Page('pages/3_Attendance_and_leave.py',title='Attendance & leave trends'),
    st.Page('pages/4_Attrition.py',title='Attrition Analytics'),
    st.Page('pages/5_Team_productivity.py',title='Team Productivity'),
    st.Page('pages/6_Payroll.py',title='Payroll Cost & Reconciliation'),
    st.Page('pages/7_Budget_vs_actual.py',title='Budget vs Actual & KPI Targets'),
    st.Page('pages/8_Profit_and_loss.py',title='Profit & Loss and Expenses'),
    st.Page('pages/9_Receivables_and_cash_flow.py',title='Receivables & Cash Flow'),
    st.Page('pages/10_Cross_department.py',title='Cross-Department Impact'),
    st.Page('pages/11_AI_signals.py',title='AI Signals'),
    st.Page('pages/2_Data_and_definitions.py',title='Data & definitions'),
])
for key,value in st.session_state.pop('pq15_pending_detail_state',{}).items():
    if value is None:
        st.session_state.pop(key,None)
    else:
        st.session_state[key]=value
page.run()
