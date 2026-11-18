"""Public dashboard landing page."""

from __future__ import annotations

from datetime import datetime, timezone
import sys
from pathlib import Path

_PUBLIC_APP_DIR = Path(__file__).resolve().parent
if _PUBLIC_APP_DIR.name != "public_app":
    _PUBLIC_APP_DIR = _PUBLIC_APP_DIR.parent
_REPO_ROOT = _PUBLIC_APP_DIR.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import streamlit as st
from streamlit.errors import StreamlitPageNotFoundError

from public_app.shared import format_value, load_snapshot, public_rows


CARDS = (
    (
        "How many people work here?",
        "See the latest workforce count and explore the workforce mix.",
        (("Workforce breakdowns", "pages/breakdowns.py"),),
    ),
    (
        "What is changing across the workforce?",
        "Review attendance, attrition, team productivity and cross-department trends.",
        (
            ("Attendance and leave", "pages/attendance.py"),
            ("Attrition", "pages/attrition.py"),
            ("Team productivity", "pages/productivity.py"),
            ("Cross-department", "pages/cross_department.py"),
        ),
    ),
    (
        "How are payroll and budgets tracking?",
        "Compare payroll costs and budget results over time.",
        (("Payroll", "pages/payroll.py"), ("Budget vs actual", "pages/budget.py")),
    ),
    (
        "How are profit and cash moving?",
        "Review profit and loss alongside receivables and cash movement.",
        (
            ("Profit and loss", "pages/profit_loss.py"),
            ("Receivables and cash flow", "pages/receivables.py"),
        ),
    ),
    (
        "What should leaders review?",
        "Explore labelled AI signals and the executive scorecard.",
        (("AI signals", "pages/ai_signals.py"), ("Executive scorecard", "pages/scorecard.py")),
    ),
    (
        "What do the measures mean?",
        "Find metric definitions, publication limits and data quality notes.",
        (("Data and definitions", "pages/definitions.py"),),
    ),
)


def _latest_company_value(snapshot, page: str, section: str):
    rows = [
        row
        for row in public_rows(snapshot, page)
        if row.get("section") == section
        and row.get("label") == "Company"
        and row.get("value") is not None
        and row.get("month") is not None
    ]
    return max(rows, key=lambda row: row["month"]) if rows else None


def _page_link(target: str, label: str) -> None:
    try:
        st.page_link(_PUBLIC_APP_DIR / target, label=label)
    except StreamlitPageNotFoundError:
        # AppTest can execute this page as a standalone entrypoint, outside the
        # app navigation that registers its destinations.
        st.markdown(label)


def main() -> None:
    snapshot = load_snapshot()
    if snapshot is None:
        st.title("PulseIQ Analytics")
        return

    st.title("PulseIQ Analytics")
    st.write("Explore published, aggregated workforce and business reporting in one place.")

    refreshed_at = datetime.fromisoformat(snapshot["refreshed_at_utc"]).astimezone(timezone.utc)
    status = st.columns(3)
    status[0].caption(f"**Data cut-off**\n\n{snapshot['data_cutoff']}")
    status[1].caption(
        f"**Last successful refresh (UTC)**\n\n{refreshed_at:%Y-%m-%d %H:%M}"
    )
    status[2].caption("**Data scope**\n\naggregated data only")

    st.header("What do you want to know?")
    grid = st.columns(2)
    for index, (question, description, links) in enumerate(CARDS):
        with grid[index % 2].container(border=True):
            st.subheader(question)
            st.write(description)
            for label, page in links:
                _page_link(page, label)

    st.header("Latest highlights")
    highlights = (
        ("Payroll gross", "payroll", "gross"),
        ("Company profit", "profit_loss", "profit"),
        ("Cash received", "receivables", "cash_in"),
    )
    supported = [
        (label, row)
        for label, page, section in highlights
        if (row := _latest_company_value(snapshot, page, section)) is not None
    ]
    if supported:
        columns = st.columns(len(supported))
        for column, (label, row) in zip(columns, supported):
            month_label = row["month"].strftime("%b %Y")
            column.metric(
                label,
                format_value(row["value"], row["unit"]),
                help=f"Published {label.lower()} for {month_label}.",
            )
            column.caption(f"{month_label} · {row['label']}")

    st.header("How to use this dashboard")
    st.markdown(
        "1. Pick a page that matches your question.\n"
        "2. Use the reporting month and group filters to focus the view.\n"
        "3. Read the page title for the finding and its reporting period."
    )

    st.header("Trust and privacy")
    st.write(
        f"Small groups below {snapshot['workforce']['minimum_group_size']} are hidden or combined. "
        "This dashboard contains aggregated data only. AI pages are labelled for human review."
    )
    _page_link("pages/definitions.py", "Data and definitions")

    st.caption(
        f"Data cut-off: {snapshot['data_cutoff']} · "
        "Refresh: daily at 03:29 UTC, subject to source checks · "
        "About: "
    )
    _page_link("pages/about.py", "About this data")


main()
