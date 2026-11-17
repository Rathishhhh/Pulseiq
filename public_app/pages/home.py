"""Headcount landing page."""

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
    headcount_finding,
    load_snapshot,
    selected_month,
    show_data_freshness,
)


def main() -> None:
    snapshot = load_snapshot()
    if snapshot is None:
        st.title("PulseIQ Analytics")
        return

    workforce = snapshot["workforce"]
    month, headcount = selected_month(snapshot)
    st.title(
        f"Headcount was {headcount:,} in {month:%B %Y}"
        if headcount is not None
        else f"Headcount unavailable in {month:%B %Y}"
    )
    st.metric(
        f"Headcount · {month:%B %Y}",
        "Unavailable" if headcount is None else f"{headcount:,}",
        help="Active employees at the end of the selected reporting month.",
    )
    show_data_freshness(snapshot)
    st.caption(f"Selected reporting month: {month:%B %Y}")

    months = workforce["months"]
    valid = [row for row in months if row["headcount"] is not None]
    start_count, end_count = valid[0]["headcount"], valid[-1]["headcount"]
    color = (
        PALETTE["green"]
        if end_count > start_count
        else PALETTE["amber"]
        if end_count < start_count
        else PALETTE["blue"]
    )
    chart = go.Figure(
        go.Scatter(
            x=[date.fromisoformat(row["month"]) for row in months],
            y=[row["headcount"] for row in months],
            mode="lines+markers",
            connectgaps=False,
            line={"color": PALETTE["blue"], "width": 3},
            marker={"color": color, "size": 7},
            hovertemplate="%{x|%b %Y}<br>Employees: %{y:,.0f}<extra></extra>",
        )
    )
    chart.update_layout(
        title={
            "text": f"Headcount was {end_count:,} in {month:%b %Y}",
            "font": {"size": 14},
            "x": 0.02,
            "xanchor": "left",
        },
        xaxis_title="Month",
        yaxis_title="Employees",
        margin={"l": 10, "r": 10, "t": 70, "b": 10},
        height=340,
    )
    chart.update_xaxes(nticks=6, tickformat="%b %Y")
    chart.update_yaxes(rangemode="tozero", tickformat=",d")
    st.plotly_chart(chart, width="stretch", config={"displaylogo": False})


main()
