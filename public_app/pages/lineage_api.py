"""Published metric paths and API setup."""

from __future__ import annotations

import os
import sys
from pathlib import Path

_PUBLIC_APP_DIR = Path(__file__).resolve().parents[1]
_REPO_ROOT = _PUBLIC_APP_DIR.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import streamlit as st
from public_app.shared import load_snapshot, show_data_freshness


METRICS_API_BASE_URL = os.environ.get(
    "PULSEIQ_METRICS_API_URL", "https://pulseiq-9byx.onrender.com"
)
_METRICS_API_ROOT = METRICS_API_BASE_URL.rstrip("/")
METRICS_URL = f"{_METRICS_API_ROOT}/metrics"
DOCS_URL = f"{_METRICS_API_ROOT}/docs"

METRICS = [
    ("M01", "Headcount", "fact_headcount_monthly + dim_employee", "workforce"),
    ("M03", "Exits", "fact_headcount_monthly", "attrition"),
    ("M09", "Employer payroll cost", "fact_payroll / authorized public aggregate", "payroll"),
    ("M13", "Attendance rate", "fact_attendance_monthly", "attendance"),
    ("M18", "Operating margin", "fact_ledger", "profit_loss"),
    ("M29", "Company budget variance", "fact_payroll + budget_payroll_dept_month", "budget"),
]

snapshot = load_snapshot()
st.title("Lineage and Metrics API")
st.write("The approved public snapshot contains six company-level measures and applies the dashboard's minimum-group and suppression rules.")
if snapshot:
    show_data_freshness(snapshot)
for metric_id, name, table, page in METRICS:
    with st.expander(f"{metric_id} · {name}", expanded=False):
        st.graphviz_chart(f'digraph {{ rankdir="LR"; node [shape=box]; raw [label="Raw feed"]; etl [label="ETL contract, validation, quarantine"]; warehouse [label="{table}"]; view [label="Governed {metric_id}"]; dashboard [label="Streamlit {page} page"]; raw -> etl -> warehouse -> view -> dashboard; }}', width="stretch")
        st.caption(f"Documentation for column-level lineage, Mermaid source, and rename impact is in docs/lineage/{metric_id.lower()}.md and docs/api/column_rename_impact.md.")
st.subheader("API")
st.write(
    "The FastAPI service is deployed to Render. "
    "The live API is at the URL below. "
    "It runs on the free plan, which sleeps after idle time; the first request can take about a minute to wake it."
)
st.markdown(f"[Live API]({METRICS_URL}) | [Interactive docs]({DOCS_URL})")


def _show_guide(title: str, filename: str) -> None:
    """Show a public guide inside an expander, with a clear note if the file is missing."""
    path = _PUBLIC_APP_DIR / "content" / filename
    with st.expander(title, expanded=False):
        try:
            content = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            st.info(f"The {title} file is missing from this public app package.")
            return
        except (OSError, UnicodeError):
            st.info(f"The {title} file cannot be read in this public app package.")
            return
        st.markdown(content)


_show_guide("API guide", "api_guide.md")
_show_guide("Deployment steps", "deployment_steps.md")
