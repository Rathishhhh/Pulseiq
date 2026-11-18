"""Shared data and presentation helpers for public dashboard pages."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import html
import os
from pathlib import Path
import sys
from typing import Any, Mapping

_PUBLIC_APP_DIR = Path(__file__).resolve().parent
if _PUBLIC_APP_DIR.name != "public_app":
    _PUBLIC_APP_DIR = _PUBLIC_APP_DIR.parent
_REPO_ROOT = _PUBLIC_APP_DIR.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import plotly.graph_objects as go
import streamlit as st

from src.public_data import PublicDataBlocked, load_public_dashboard


ROOT = _REPO_ROOT
PALETTE = {
    "blue": "#2E75B6",
    "green": "#35A16B",
    "amber": "#E6A23C",
}
DQ_C01_NOTE = (
    "Data note: June 2026 payroll and ledger records differed by INR 18,450. "
    "The difference was reconciled using a documented rule. Finance "
    "confirmation is still recommended. Details are on the About this data page."
)
_DEPARTMENT_FILTER_PAGES = {
    "attendance",
    "payroll",
    "budget",
    "cross_department",
    "scorecard",
}


def _data_path() -> Path:
    configured = os.environ.get("PULSEIQ_PUBLIC_DATA_PATH")
    return Path(configured) if configured else ROOT / "public_data" / "public_workforce.json"


def load_snapshot() -> dict[str, Any] | None:
    try:
        snapshot = load_public_dashboard(_data_path())
    except (OSError, ValueError, PublicDataBlocked) as exc:
        st.error(
            "Approved public workforce data is not available. "
            "The latest refresh may be blocked by data-quality checks."
        )
        st.caption("No workforce values were loaded. Review the scheduled refresh run before publishing data.")
        st.caption(f"Data status: {exc}")
        return None


    return snapshot


def show_data_freshness(snapshot: Mapping[str, Any]) -> None:
    refreshed_at = datetime.fromisoformat(snapshot["refreshed_at_utc"]).astimezone(timezone.utc)
    now = datetime.now(timezone.utc)
    age = now - refreshed_at
    st.caption(
        f"Data cutoff: {snapshot['data_cutoff']} · "
        f"Last successful refresh (UTC): {refreshed_at:%Y-%m-%d %H:%M}"
    )
    if age > timedelta(hours=24):
        st.warning(
            f"Stale data: last refreshed {age.total_seconds() / 3600:.1f} hours ago. "
            f"Cutoff: {snapshot['data_cutoff']}. Values remain visible."
        )
    elif age < timedelta(0):
        st.warning(
            f"Refresh timestamp is {-age.total_seconds() / 3600:.1f} hours in the future. "
            f"Cutoff: {snapshot['data_cutoff']}. Values remain visible."
        )


def public_rows(snapshot: Mapping[str, Any], page: str) -> list[dict[str, Any]]:
    pages = snapshot.get("pages", {})
    return list(pages.get(page, [])) if isinstance(pages, Mapping) else []


def show_dq_c01_note() -> None:
    st.info(DQ_C01_NOTE)


def render_plotly_chart(figure: go.Figure, **kwargs: Any) -> None:
    """Render an interactive chart without touch zoom or drag selection."""
    figure.update_layout(
        dragmode=False,
        xaxis_fixedrange=True,
        yaxis_fixedrange=True,
    )
    if figure.layout.hovermode is None:
        figure.update_layout(hovermode="closest")
    st.plotly_chart(
        figure,
        config={
            "scrollZoom": False,
            "doubleClick": False,
            "displayModeBar": False,
            "showTips": False,
            "displaylogo": False,
        },
        **kwargs,
    )


def format_value(value: Any, unit: str) -> str:
    if value is None:
        return "Unavailable"
    if unit == "INR":
        return f"INR {value:,.2f}"
    if unit in {
        "employees",
        "tasks",
        "events",
        "flagged cases",
        "days",
        "periods",
        "count",
    }:
        number = float(value)
        return f"{number:,.0f}" if number.is_integer() else f"{number:,.2f}"
    if unit == "%":
        return f"{float(value):,.2f}%"
    return f"{value:,.2f} {unit}"


def available_months(rows: list[Mapping[str, Any]]) -> list[date]:
    return sorted({row["month"] for row in rows if isinstance(row.get("month"), date)})


def select_page_month(rows: list[Mapping[str, Any]], key: str) -> date | None:
    months = available_months(rows)
    if not months:
        return None
    labels = {None: "All available months"}
    labels.update({month: month.strftime("%B %Y") for month in months})
    return st.selectbox(
        "Reporting month",
        [None, *months],
        index=0,
        format_func=labels.get,
        key=f"{key}_month",
    )


def render_public_page(
    *,
    page: str,
    title: str,
    dq_c01: bool = False,
    ai_generated: bool = False,
) -> None:
    snapshot = load_snapshot()
    if snapshot is None:
        st.title(title)
        return
    rows = public_rows(snapshot, page)
    st.title(_page_finding(title, rows, snapshot["data_cutoff"]))
    show_data_freshness(snapshot)
    if dq_c01:
        show_dq_c01_note()
    if ai_generated:
        st.info("AI-generated, for human review.")
        st.warning(
            "The AI quality gate (DQ-C11) is NOT_EVALUATED because the "
            "attrition-risk feed failed validation (430 rows were quarantined "
            "because as_of_date differs within the batch). Forecast error is "
            "unavailable until actuals exist. Treat model outputs as estimates "
            "for human review, not automated decisions."
        )
    if not rows:
        st.info(
            "This aggregate page is not present in the loaded snapshot. "
            "No values are inferred or fetched from private source tables."
        )
        return

    month = select_page_month(rows, page)
    visible = [
        row for row in rows
        if row.get("month") is None or month is None or row.get("month") == month
    ]
    department_labels = {
        row["label"]
        for row in snapshot["workforce"]["distributions"]["department_name"]
    }
    if page in _DEPARTMENT_FILTER_PAGES and department_labels:
        selected_departments = st.multiselect(
            "Departments",
            sorted(department_labels),
            default=sorted(department_labels),
            key=f"{page}_departments",
        )
        visible = [
            row for row in visible
            if row["label"] in {"Company", "Whole company", "Selected period"}
            or not _departments_in_label(row["label"], department_labels)
            or bool(
                _departments_in_label(row["label"], department_labels)
                & set(selected_departments)
            )
        ]
    else:
        groups = sorted({row["label"] for row in visible if row["label"] != "Company"})
        if len(groups) > 1:
            selected_groups = st.multiselect(
                "Groups",
                groups,
                default=groups,
                key=f"{page}_groups",
            )
            visible = [
                row for row in visible
                if row["label"] == "Company" or row["label"] in selected_groups
            ]
    for row in visible:
        if row.get("text_value"):
            st.markdown(f"**{row['label']}** — {row['text_value']}")

    numeric = [row for row in visible if row.get("value") is not None]
    if not numeric:
        return
    if ai_generated:
        _render_forecast_bands(numeric)
        numeric = [
            row for row in numeric
            if not row["section"].startswith(("forecast_", "lower_80_", "upper_80_"))
        ]
    sections: dict[str, list[Mapping[str, Any]]] = {}
    for row in numeric:
        sections.setdefault(row["section"], []).append(row)
    for section, items in sections.items():
        st.subheader(section.replace("_", " ").title())
        if len(items) <= 4 and all(item.get("month") is None for item in items):
            columns = st.columns(min(2, len(items)))
            for index, item in enumerate(items):
                columns[index % len(columns)].metric(
                    item["label"], format_value(item["value"], item["unit"])
                )
            continue
        temporal = [item for item in items if item.get("month") is not None]
        if temporal:
            labels = sorted({item["label"] for item in temporal})
            latest_values = {
                label: abs(
                    float(
                        max(
                            (row for row in temporal if row["label"] == label),
                            key=lambda row: row["month"],
                        )["value"]
                    )
                )
                for label in labels
            }
            chart_labels = sorted(
                labels,
                key=lambda label: latest_values[label],
                reverse=True,
            )[:3]
            if len(labels) > len(chart_labels):
                st.caption(
                    "Chart shows the three largest absolute values in the latest "
                    "period; the table below contains all selected groups."
                )
            figure = go.Figure()
            colors = (PALETTE["blue"], PALETTE["green"], PALETTE["amber"])
            for index, label in enumerate(chart_labels):
                series = sorted(
                    (item for item in temporal if item["label"] == label),
                    key=lambda item: item["month"],
                )
                figure.add_scatter(
                    x=[item["month"] for item in series],
                    y=[float(item["value"]) for item in series],
                    mode="lines+markers",
                    name=label,
                    line={"color": colors[index], "width": 2},
                )
            figure.update_layout(
                title={
                    "text": (
                        "AI-generated, for human review"
                        if ai_generated
                        else _chart_finding_title(
                            [
                                item
                                for item in temporal
                                if item["label"] in chart_labels
                            ]
                        )
                    ),
                    "font": {"size": 14},
                    "x": 0.02,
                    "xanchor": "left",
                },
                xaxis_title="Month",
                yaxis_title=items[0]["unit"],
                height=380 if len(chart_labels) > 1 else 340,
                margin={"l": 8, "r": 8, "t": 70, "b": 8},
                legend={"orientation": "h", "font": {"size": 9}},
            )
            figure.update_xaxes(tickformat="%b %Y", nticks=6)
            render_plotly_chart(
                figure,
                width="stretch",
                key=f"{page}-{section}",
            )
        _render_aggregate_table(items)


def _render_aggregate_table(items: list[Mapping[str, Any]]) -> None:
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item['label']))}</td>"
        f"<td>{item['month'].strftime('%b %Y') if item.get('month') else '—'}</td>"
        f"<td>{html.escape(format_value(item['value'], item['unit']))}</td>"
        f"<td>{html.escape(str(item.get('status') or 'Available'))}</td>"
        "</tr>"
        for item in items
    )
    st.html(
        "<div style='max-width:100%;max-height:34rem;overflow:auto'>"
        "<table style='border-collapse:collapse;min-width:32rem;width:100%'>"
        "<thead style='position:sticky;top:0;background:#fff'><tr>"
        "<th>Group</th><th>Month</th><th>Value</th><th>Availability</th>"
        "</tr></thead><tbody>"
        f"{rows}</tbody></table></div>"
    )


def _page_finding(title: str, rows: list[Mapping[str, Any]], cutoff: str) -> str:
    numeric = [row for row in rows if row.get("value") is not None]
    if numeric:
        latest = max(
            numeric,
            key=lambda row: row["month"] or date.min,
        )
        period = latest["month"].strftime("%B %Y") if latest.get("month") else cutoff
        return (
            f"{title}: {latest['label']} was "
            f"{format_value(latest['value'], latest['unit'])} in {period}"
        )
    return f"{title}: {len(rows):,} aggregate rows are published"


def _departments_in_label(label: str, departments: set[str]) -> set[str]:
    return {
        department
        for department in departments
        if label == department
        or label.startswith(f"{department} · ")
        or label.endswith(f" · {department}")
    }


def _render_forecast_bands(rows: list[Mapping[str, Any]]) -> None:
    metrics = sorted({
        row["section"][len("forecast_"):]
        for row in rows
        if row["section"].startswith("forecast_")
    })
    for metric in metrics:
        points = {
            row["month"]: row
            for row in rows
            if row["section"] == f"forecast_{metric}" and row.get("month") is not None
        }
        lower = {
            row["month"]: row
            for row in rows
            if row["section"] == f"lower_80_{metric}" and row.get("month") is not None
        }
        upper = {
            row["month"]: row
            for row in rows
            if row["section"] == f"upper_80_{metric}" and row.get("month") is not None
        }
        if not points:
            continue
        months = sorted(points)
        figure = go.Figure()
        band_months = [month for month in months if month in lower and month in upper]
        if band_months:
            figure.add_scatter(
                x=band_months,
                y=[float(lower[month]["value"]) for month in band_months],
                mode="lines",
                line={"color": PALETTE["blue"], "width": 0},
                showlegend=False,
                hoverinfo="skip",
            )
            figure.add_scatter(
                x=band_months,
                y=[float(upper[month]["value"]) for month in band_months],
                mode="lines",
                line={"color": PALETTE["blue"], "width": 0},
                fill="tonexty",
                fillcolor="rgba(46,117,182,0.18)",
                name="Source-provided 80% range",
            )
        figure.add_scatter(
            x=months,
            y=[float(points[month]["value"]) for month in months],
            mode="lines+markers",
            line={"color": PALETTE["amber"], "width": 2},
            name="Forecast",
        )
        figure.update_layout(
            title={
                "text": "AI-generated, for human review",
                "font": {"size": 14},
                "x": 0.02,
                "xanchor": "left",
            },
            xaxis_title="Forecast month",
            yaxis_title=points[months[0]]["unit"],
            height=340,
            margin={"l": 8, "r": 8, "t": 70, "b": 8},
            legend={"orientation": "h"},
        )
        figure.update_xaxes(tickformat="%b %Y", nticks=6)
        render_plotly_chart(figure, width="stretch")
        if band_months:
            st.caption("Shaded area is the source-provided 80% range; it is not asserted to be calibrated.")


def _chart_finding_title(rows: list[Mapping[str, Any]]) -> str:
    latest = max(rows, key=lambda row: row["month"])
    value = float(latest["value"])
    if latest["unit"] == "INR":
        absolute = abs(value)
        if absolute >= 1_000_000_000:
            value_text = f"INR {value / 1_000_000_000:.1f}B"
        elif absolute >= 1_000_000:
            value_text = f"INR {value / 1_000_000:.1f}M"
        elif absolute >= 1_000:
            value_text = f"INR {value / 1_000:.1f}K"
        else:
            value_text = format_value(value, latest["unit"])
    else:
        value_text = format_value(latest["value"], latest["unit"])
    label = latest["label"]
    if len(label) > 18:
        label = f"{label[:15]}..."
    return f"{label} was {value_text} in {latest['month']:%b %Y}"


def selected_month(snapshot: Mapping[str, Any]) -> tuple[date, int | None]:
    months = snapshot["workforce"]["months"]
    month_dates = [date.fromisoformat(row["month"]) for row in months]
    month_labels = {month: month.strftime("%B %Y") for month in month_dates}
    month = st.sidebar.selectbox(
        "Reporting month",
        month_dates,
        index=len(month_dates) - 1,
        format_func=month_labels.get,
        key="reporting_month",
    )
    row = next(item for item in months if item["month"] == month.isoformat())
    return month, row["headcount"]


def headcount_finding(months: list[Mapping[str, Any]]) -> str:
    valid = [row for row in months if row["headcount"] is not None]
    first, last = valid[0], valid[-1]
    first_month = date.fromisoformat(first["month"])
    last_month = date.fromisoformat(last["month"])
    start_count, end_count = first["headcount"], last["headcount"]
    first_label = (
        first_month.strftime("%B %Y")
        if first_month.year != last_month.year
        else first_month.strftime("%B")
    )
    last_label = (
        last_month.strftime("%B %Y")
        if first_month.year != last_month.year
        else last_month.strftime("%B")
    )
    if first_month == last_month:
        return f"Headcount was {end_count:,} in {last_month:%B %Y}."
    if start_count == end_count:
        return (
            f"Headcount was unchanged at {end_count:,} between "
            f"{first_label} and {last_label}."
        )
    trend = "grew" if end_count > start_count else "fell"
    return (
        f"Headcount {trend} from {start_count:,} to {end_count:,} between "
        f"{first_label} and {last_label}."
    )


def breakdown_finding(
    dimension_label: str,
    rows: list[Mapping[str, Any]],
    latest_month: str,
) -> str:
    top_value = max(row["value"] for row in rows)
    leaders = [row["label"] for row in rows if row["value"] == top_value]
    month = date.fromisoformat(latest_month)
    if len(leaders) == 1:
        return (
            f"{leaders[0]} is the largest {dimension_label.lower()} group with "
            f"{top_value:,} employees in {month:%B %Y}."
        )
    names = ", ".join(leaders)
    return (
        f"{names} share the largest {dimension_label.lower()} group at "
        f"{top_value:,} employees in {month:%B %Y}."
    )
