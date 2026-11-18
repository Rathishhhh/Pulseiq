"""Public workforce data provenance, privacy and limitations."""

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

from public_app.shared import load_snapshot, show_data_freshness, show_dq_c01_note
from src.public_data import PUBLIC_EXPORT_ACCEPTED_EXCEPTIONS


REFRESH_SCHEDULE = "Daily refresh at 03:29 UTC (08:59 IST), subject to source checks."
NOT_PUBLISHED = (
    "Employee-level records or employee identifiers",
    "Individual salaries or payroll records",
    "Invoice-level and bill-level rows",
    "Quarantine tables and raw CSV/XLSX source files",
    "DuckDB databases",
    "Person-level attrition risk and other person-level AI outputs",
)


def main() -> None:
    snapshot = load_snapshot()
    if snapshot is None:
        st.title("About this data")
        return
    st.title(f"About this data: {len(snapshot['pages']):,} aggregate tables are published")
    show_data_freshness(snapshot)
    show_dq_c01_note()

    st.subheader("Payroll and ledger reconciliation (DQ-C01)")
    st.write(
        "June 2026 payroll and ledger source records differed by INR 18,450. "
        "The reporting correction reconciled the paired entries under the "
        "documented PAYROLL_RUN_COMPONENT_CORROBORATION rule. Finance "
        "confirmation is still recommended."
    )

    workforce = snapshot["workforce"]
    st.subheader("Reporting period")
    st.write(f"Data cutoff: **{snapshot['data_cutoff']}**")
    st.write(f"Latest workforce month: **{workforce['latest_month']}**")
    st.write(f"Refresh schedule: **{REFRESH_SCHEDULE}**")
    st.caption(
        "A successful refresh opens a review pull request; merging it updates "
        "the app. Failed source, DQ, export, or privacy validation creates no "
        "pull request."
    )

    st.subheader("What is published")
    st.write(
        "Workforce, attendance, attrition actuals, team productivity, cross-department, "
        "payroll, budget, P&L, receivables/cash-flow, AI-signal and scorecard aggregates. "
        "P&L includes monthly revenue/expense/margin, expense categories and top-10 "
        "vendor totals. Receivables includes ageing, monthly cash movement and "
        "privacy-checked client totals."
    )

    st.subheader("Privacy")
    st.write(
        f"Groups smaller than {workforce['minimum_group_size']} are suppressed or "
        "combined before release. Fixed linked partitions use complementary "
        "suppression; filters cannot reconstruct a withheld small group."
    )

    st.subheader("Accepted quality exceptions")
    active = {
        item["check_id"]: item["status"]
        for item in snapshot["accepted_quality_exceptions"]
    }
    for check_id, reason in PUBLIC_EXPORT_ACCEPTED_EXCEPTIONS.items():
        status = active.get(check_id, "PASS (no exception active)")
        st.markdown(f"**{check_id} · {status}**")
        st.write(reason)
    st.caption(
        "The company-wide gate remains visible in the snapshot metadata. "
        "Exceptions apply only to FAIL or NOT_EVALUATED; ERROR blocks export."
    )

    st.subheader("What is not published")
    for item in NOT_PUBLISHED:
        st.markdown(f"- {item}")


main()
