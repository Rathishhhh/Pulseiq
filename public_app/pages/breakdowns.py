"""Latest-period workforce breakdowns."""

from __future__ import annotations

from datetime import date
import sys
from pathlib import Path

_PUBLIC_APP_DIR = Path(__file__).resolve().parent
if _PUBLIC_APP_DIR.name != "public_app":
    _PUBLIC_APP_DIR = _PUBLIC_APP_DIR.parent
_REPO_ROOT = _PUBLIC_APP_DIR.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import plotly.graph_objects as go
import streamlit as st

from public_app.shared import (
    PALETTE,
    breakdown_finding,
    load_snapshot,
    render_plotly_chart,
    show_data_freshness,
)


DIMENSIONS = {
    "Department": "department_name",
    "Location tier": "location_tier",
    "Work mode": "work_mode",
    "Level": "employee_level",
}


def main() -> None:
    snapshot = load_snapshot()
    if snapshot is None:
        st.title("Workforce breakdowns")
        return
    show_data_freshness(snapshot)

    workforce = snapshot["workforce"]
    latest_month = date.fromisoformat(workforce["latest_month"])
    latest_count = next(
        row["headcount"]
        for row in workforce["months"]
        if row["month"] == workforce["latest_month"]
    )
    st.metric(
        f"Headcount · {latest_month:%B %Y}",
        "Unavailable" if latest_count is None else f"{latest_count:,}",
        help="Active employees at the end of the latest published workforce month.",
    )
    dimension_label = st.selectbox("Breakdown", list(DIMENSIONS))
    dimension = DIMENSIONS[dimension_label]
    rows = workforce["distributions"][dimension]
    visible_labels = st.multiselect(
        "Show groups",
        [row["label"] for row in rows],
        default=[row["label"] for row in rows],
    )
    visible = sorted(
        (row for row in rows if row["label"] in visible_labels),
        key=lambda row: row["value"],
    )
    if visible:
        leader = max(visible, key=lambda row: row["value"])
        latest_month = date.fromisoformat(workforce["latest_month"])
        st.title(
            f"{leader['label']} is the largest {dimension_label.lower()} group "
            f"with {leader['value']:,} employees in {latest_month:%B %Y}."
        )
    else:
        st.title("No workforce groups selected (0 groups shown)")
    st.caption(f"Breakdowns are published for {workforce['latest_month']}.")
    if not visible:
        st.info("Select at least one group to view the breakdown.")
        return

    chart = go.Figure(
        go.Bar(
            x=[row["value"] for row in visible],
            y=[row["label"] for row in visible],
            orientation="h",
            marker_color=PALETTE["blue"],
            hovertemplate="%{y}<br>Employees: %{x:,.0f}<extra></extra>",
        )
    )
    chart.update_layout(
        title={
            "text": f"{max(visible, key=lambda row: row['value'])['label']} led "
            f"with {max(row['value'] for row in visible):,}",
            "font": {"size": 14},
            "x": 0.02,
            "xanchor": "left",
        },
        xaxis_title="Employees",
        yaxis_title="",
        margin={"l": 10, "r": 10, "t": 70, "b": 10},
        height=max(300, min(520, len(visible) * 38 + 100)),
    )
    chart.update_xaxes(rangemode="tozero", tickformat=",d")
    render_plotly_chart(chart, width="stretch")


main()
