"""Public, aggregate-only PulseIQ dashboard."""

from __future__ import annotations

import sys
from pathlib import Path

_PUBLIC_APP_DIR = Path(__file__).resolve().parent
if _PUBLIC_APP_DIR.name != "public_app":
    _PUBLIC_APP_DIR = _PUBLIC_APP_DIR.parent
_REPO_ROOT = _PUBLIC_APP_DIR.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import streamlit as st


APP_DIR = _PUBLIC_APP_DIR


def main() -> None:
    st.set_page_config(
        page_title="PulseIQ Analytics",
        page_icon="📊",
        layout="centered",
        initial_sidebar_state="collapsed",
    )
    pages = {
        "Home": [
            st.Page(APP_DIR / "pages" / "home.py", title="Home", default=True),
        ],
        "People": [
            st.Page(APP_DIR / "pages" / "breakdowns.py", title="Workforce breakdowns"),
            st.Page(APP_DIR / "pages" / "attendance.py", title="Attendance and leave"),
            st.Page(APP_DIR / "pages" / "attrition.py", title="Attrition"),
        ],
        "Teams": [
            st.Page(APP_DIR / "pages" / "productivity.py", title="Team productivity"),
            st.Page(APP_DIR / "pages" / "cross_department.py", title="Cross-department"),
        ],
        "Finance": [
            st.Page(APP_DIR / "pages" / "payroll.py", title="Payroll"),
            st.Page(APP_DIR / "pages" / "budget.py", title="Budget vs actual"),
            st.Page(APP_DIR / "pages" / "profit_loss.py", title="Profit and loss"),
            st.Page(APP_DIR / "pages" / "receivables.py", title="Receivables and cash flow"),
        ],
        "AI signals": [
            st.Page(APP_DIR / "pages" / "ai_signals.py", title="AI signals"),
        ],
        "Scorecard": [
            st.Page(APP_DIR / "pages" / "scorecard.py", title="Executive scorecard"),
        ],
        "About": [
            st.Page(APP_DIR / "pages" / "definitions.py", title="Data and definitions"),
            st.Page(APP_DIR / "pages" / "about.py", title="About this data"),
            st.Page(APP_DIR / "pages" / "lineage_api.py", title="Lineage and Metrics API"),
        ],
    }
    explorer_page = APP_DIR / "pages" / "explorer.py"
    if explorer_page.is_file():
        pages["Home"].append(st.Page(explorer_page, title="KPI explorer"))
    st.navigation(pages).run()


if __name__ == "__main__":
    main()
