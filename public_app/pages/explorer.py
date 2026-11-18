"""Self service selector for already published aggregate KPI rows."""

from __future__ import annotations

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

from public_app.explorer_policy import (
    DEPARTMENT_NAMES,
    HIDDEN_GROUP_MESSAGE,
    METRICS,
    METRICS_BY_ID,
    PEOPLE_TEAM_MESSAGE,
    PRODUCTIVITY_DEPARTMENT_MESSAGE,
    PRODUCTIVITY_METRIC_IDS,
    ROLE_DISCLOSURE,
    ROLES,
    SAFE_DEFAULT_MANAGER_DEPARTMENT,
    SAFE_DEFAULT_ROLE,
    TEAM_TO_DEPARTMENT,
    allowed_metric_ids,
    company_total_is_unsafe,
    is_company_label,
    metric_rows,
    role_dimensions,
    role_filter_rows,
    row_is_hidden,
    row_month_key,
    split_safe_rows,
)
from public_app.shared import (
    format_value,
    load_snapshot,
    render_plotly_chart,
    show_data_freshness,
)


_ROLE_KEY = "explorer_role"
_MANAGER_DEPARTMENT_KEY = "explorer_manager_department"
_THEME_KEY = "explorer_theme"
_METRIC_KEY = "explorer_metric_id"
_DIMENSION_KEY = "explorer_dimension"
_MONTH_KEY = "explorer_month"
_DRILL_KEY = "explorer_drill"
_DEPARTMENT_KEY = "explorer_department"
_TEAM_KEY = "explorer_team"
_PREVIOUS_ROLE_KEY = "_explorer_previous_role"
_PREVIOUS_METRIC_KEY = "_explorer_previous_metric"
_PREVIOUS_DIMENSION_KEY = "_explorer_previous_dimension"
_PREVIOUS_MANAGER_DEPARTMENT_KEY = "_explorer_previous_manager_department"
_TEAM_SEPARATOR = " \u00b7 "


def _month_label(value: str) -> str:
    return f"{value[5:7]}/{value[:4]}"


def _dimension_rows(rows, dimension: str):
    return [row for row in rows if row.get("_dimension") == dimension]


def _department_options(rows, metric, role: str, manager_department: str | None):
    if metric["id"] in PRODUCTIVITY_METRIC_IDS:
        available_teams = {
            str(row.get("label", "")).split(_TEAM_SEPARATOR, 1)[0]
            for row in _dimension_rows(rows, "Team")
        }
        departments = sorted({
            TEAM_TO_DEPARTMENT[team]
            for team in available_teams
            if team in TEAM_TO_DEPARTMENT
        })
    else:
        departments = sorted({
            str(row.get("label"))
            for row in _dimension_rows(rows, "Department")
            if not is_company_label(row.get("label"))
        })
    if role == "MANAGER":
        return [manager_department] if manager_department in departments else []
    return departments


def _team_options(rows, department: str | None, month: str | None):
    teams = {
        str(row.get("label", "")).split(_TEAM_SEPARATOR, 1)[0]
        for row in _dimension_rows(rows, "Team")
        if row_month_key(row) == month
    }
    return sorted(
        team for team in teams
        if team in TEAM_TO_DEPARTMENT and TEAM_TO_DEPARTMENT[team] == department
    )


def _rows_for_view(
    rows,
    metric,
    role: str,
    manager_department: str | None,
    drill: str,
    month: str | None,
    department: str | None,
    team: str | None,
):
    authorized = role_filter_rows(rows, role, metric["id"], manager_department)
    period_rows = [row for row in authorized if row_month_key(row) == month]
    if drill == "Company":
        return [row for row in period_rows if is_company_label(row.get("label"))]
    if drill == "Department":
        return [
            row for row in period_rows
            if row.get("_dimension") == "Department"
            and row.get("label") == department
            and not is_company_label(row.get("label"))
        ] if department else []
    if drill == "Team" and metric["id"] in PRODUCTIVITY_METRIC_IDS:
        prefix = f"{team}{_TEAM_SEPARATOR}"
        return [
            row for row in period_rows
            if row.get("_dimension") == "Team"
            and team is not None
            and str(row.get("label", "")).startswith(prefix)
        ]
    return []


def _draw_rows(rows, metric, period_label: str):
    visible, hidden = split_safe_rows(rows, metric["minimum_group_size"])
    if hidden:
        st.info(HIDDEN_GROUP_MESSAGE)
    visible = [row for row in visible if row.get("value") is not None]
    if not visible:
        return

    unit = str(visible[0].get("unit") or "value")
    chart = go.Figure(
        go.Bar(
            x=[str(row.get("label", "Published group")) for row in visible],
            y=[float(row["value"]) for row in visible],
            marker_color="#2E75B6",
            customdata=[period_label] * len(visible),
            hovertemplate="%{x}<br>%{customdata}<br>%{y:,.2f} "
            + unit
            + "<extra></extra>",
        )
    )
    if len(visible) == 1:
        title = f"{metric['label']} for {visible[0]['label']} in {period_label}"
    else:
        title = f"Published {metric['label'].lower()} by group in {period_label}"
    chart.update_layout(title=title, xaxis_title=None, yaxis_title=unit)
    render_plotly_chart(chart, width="stretch")

    table_rows = [
        {
            "Group": str(row.get("label", "Published group")),
            "Month": row_month_key(row) or "Not published",
            "Value": format_value(row.get("value"), unit),
            "Unit": unit,
        }
        for row in visible
    ]
    st.dataframe(table_rows, width="stretch", hide_index=True)


def _clear_detail_state() -> None:
    st.session_state.pop(_DEPARTMENT_KEY, None)
    st.session_state.pop(_TEAM_KEY, None)


def main() -> None:
    snapshot = load_snapshot()
    if snapshot is None:
        st.title("KPI explorer")
        return

    st.title("KPI explorer")
    st.caption(ROLE_DISCLOSURE)
    show_data_freshness(snapshot)
    st.caption(
        "Small groups are hidden. The explorer selects published rows and does "
        "not calculate new totals across groups."
    )

    if st.session_state.get(_ROLE_KEY) not in ROLES:
        st.session_state[_ROLE_KEY] = SAFE_DEFAULT_ROLE
        st.info("Unknown role cleared. Using the safe default role.")
    role = st.selectbox("Demo role", ROLES, key=_ROLE_KEY)
    previous_role = st.session_state.get(_PREVIOUS_ROLE_KEY)
    if previous_role is not None and role != previous_role:
        st.session_state[_METRIC_KEY] = "HEADCOUNT"
        st.session_state[_DRILL_KEY] = "Company"
        _clear_detail_state()
    st.session_state[_PREVIOUS_ROLE_KEY] = role

    manager_department = None
    if role == "MANAGER":
        if st.session_state.get(_MANAGER_DEPARTMENT_KEY) not in DEPARTMENT_NAMES:
            st.session_state[_MANAGER_DEPARTMENT_KEY] = SAFE_DEFAULT_MANAGER_DEPARTMENT
            st.info("Unknown department cleared. Using a safe demo department.")
        manager_department = st.selectbox(
            "Demo manager of:",
            DEPARTMENT_NAMES,
            key=_MANAGER_DEPARTMENT_KEY,
        )
        previous_manager_department = st.session_state.get(_PREVIOUS_MANAGER_DEPARTMENT_KEY)
        if (
            previous_manager_department is not None
            and manager_department != previous_manager_department
        ):
            st.session_state[_DRILL_KEY] = "Company"
            _clear_detail_state()
        st.session_state[_PREVIOUS_MANAGER_DEPARTMENT_KEY] = manager_department
    else:
        st.session_state.pop(_PREVIOUS_MANAGER_DEPARTMENT_KEY, None)

    metric_ids = allowed_metric_ids(role)
    if not metric_ids:
        st.info("No metrics are available for this role.")
        return
    if st.session_state.get(_METRIC_KEY) not in metric_ids:
        st.session_state[_METRIC_KEY] = metric_ids[0]
        st.info("That metric is not available for this role. A safe metric was selected.")

    themes = tuple(dict.fromkeys(METRICS_BY_ID[item]["theme"] for item in metric_ids))
    current_metric = METRICS_BY_ID[st.session_state[_METRIC_KEY]]
    if st.session_state.get(_THEME_KEY) not in themes:
        st.session_state[_THEME_KEY] = current_metric["theme"]
    theme = st.selectbox("Metric theme", themes, key=_THEME_KEY)
    theme_metrics = [
        metric_id for metric_id in metric_ids
        if METRICS_BY_ID[metric_id]["theme"] == theme
    ]
    if st.session_state.get(_METRIC_KEY) not in theme_metrics:
        st.session_state[_METRIC_KEY] = theme_metrics[0]
        st.session_state[_DRILL_KEY] = "Company"
        _clear_detail_state()
    metric_id = st.selectbox(
        "Metric",
        theme_metrics,
        format_func=lambda value: METRICS_BY_ID[value]["label"],
        key=_METRIC_KEY,
    )
    previous_metric = st.session_state.get(_PREVIOUS_METRIC_KEY)
    if previous_metric is not None and metric_id != previous_metric:
        st.session_state[_DRILL_KEY] = "Company"
        _clear_detail_state()
    st.session_state[_PREVIOUS_METRIC_KEY] = metric_id
    metric = METRICS_BY_ID[metric_id]
    st.caption(
        f"{metric['definition']} Minimum group size: "
        f"{metric['minimum_group_size']}. Row specific minimums take precedence."
    )

    dimensions = role_dimensions(role, metric_id)
    if st.session_state.get(_DIMENSION_KEY) not in dimensions:
        if _DIMENSION_KEY in st.session_state:
            st.info("That dimension is not available for this metric. A safe dimension was selected.")
        st.session_state[_DIMENSION_KEY] = dimensions[0]
    dimension = st.selectbox("Dimension", dimensions, key=_DIMENSION_KEY)
    previous_dimension = st.session_state.get(_PREVIOUS_DIMENSION_KEY)
    if previous_dimension is not None and dimension != previous_dimension:
        st.session_state[_DRILL_KEY] = "Company"
        _clear_detail_state()
    st.session_state[_PREVIOUS_DIMENSION_KEY] = dimension

    all_rows = metric_rows(snapshot, metric_id)
    months = sorted({
        key for row in all_rows
        if (key := row_month_key(row)) is not None
    })
    if months:
        if st.session_state.get(_MONTH_KEY) not in months:
            st.session_state[_MONTH_KEY] = months[-1]
        month = st.selectbox(
            "Reporting month",
            months,
            format_func=_month_label,
            key=_MONTH_KEY,
        )
        period_label = _month_label(month)
    else:
        month = None
        period_label = "All published periods"
        st.caption("No reporting month is published for this metric.")

    valid_drills = ("Company",) if dimension == "Flag type" else ("Company", "Department", "Team")
    if st.session_state.get(_DRILL_KEY) not in valid_drills:
        st.session_state[_DRILL_KEY] = "Company"
        st.info("Invalid drill step cleared. Returned to Company.")
    drill = st.session_state[_DRILL_KEY]

    if dimension != "Flag type":
        breadcrumb = st.columns(4)
        for index, step in enumerate(("Company", "Department", "Team")):
            if breadcrumb[index].button(step, key=f"explorer_breadcrumb_{step.lower()}"):
                st.session_state[_DRILL_KEY] = step
                drill = step
        if breadcrumb[3].button("Back", key="explorer_back", disabled=drill == "Company"):
            st.session_state[_DRILL_KEY] = "Department" if drill == "Team" else "Company"
            drill = st.session_state[_DRILL_KEY]

    departments = _department_options(all_rows, metric, role, manager_department)
    department = None
    team = None
    if drill in {"Department", "Team"} and dimension != "Flag type":
        if not departments:
            st.info("Department values are not published for this metric.")
        else:
            if st.session_state.get(_DEPARTMENT_KEY) not in departments:
                st.session_state[_DEPARTMENT_KEY] = departments[0]
            department = st.selectbox("Department", departments, key=_DEPARTMENT_KEY)
            if role == "MANAGER" and department != manager_department:
                st.session_state[_DEPARTMENT_KEY] = manager_department
                department = manager_department
                st.info("Department selection reset to the assigned demo department.")

    if drill == "Team" and metric_id in PRODUCTIVITY_METRIC_IDS:
        teams = _team_options(all_rows, department, month)
        if teams:
            if st.session_state.get(_TEAM_KEY) not in teams:
                st.session_state[_TEAM_KEY] = teams[0]
            team = st.selectbox("Team", teams, key=_TEAM_KEY)
        else:
            st.info("No published team rows are available for this department and month.")

    if drill == "Company":
        if dimension == "Flag type":
            flag_rows = [
                row for row in all_rows
                if row.get("_dimension") == "Flag type"
                and row_month_key(row) == month
            ]
            authorized = role_filter_rows(flag_rows, role, metric_id, manager_department)
            _draw_rows(authorized, metric, period_label)
        else:
            company_rows = [
                row for row in all_rows
                if is_company_label(row.get("label"))
                and row_month_key(row) == month
            ]
            if not company_rows:
                st.info("Company total is not published for this metric and period.")
            elif company_total_is_unsafe(metric_id, all_rows, month):
                st.info(HIDDEN_GROUP_MESSAGE)
            else:
                selected = _rows_for_view(
                    all_rows, metric, role, manager_department,
                    "Company", month, department, team,
                )
                _draw_rows(selected, metric, period_label)
            if st.button("Explore departments", key="explorer_to_department"):
                st.session_state[_DRILL_KEY] = "Department"
                st.rerun()
    elif drill == "Department":
        if metric_id in PRODUCTIVITY_METRIC_IDS:
            st.info(PRODUCTIVITY_DEPARTMENT_MESSAGE)
            teams = _team_options(all_rows, department, month)
            if teams:
                st.caption("Published teams in this department")
                st.write(", ".join(teams))
            if st.button("View teams", key="explorer_view_teams"):
                st.session_state[_DRILL_KEY] = "Team"
                st.rerun()
        else:
            selected = _rows_for_view(
                all_rows, metric, role, manager_department,
                "Department", month, department, None,
            )
            if not selected:
                st.info("No published value is available for this department and period.")
            else:
                _draw_rows(selected, metric, period_label)
            if st.button("Team level", key="explorer_people_team_level"):
                st.session_state[_DRILL_KEY] = "Team"
                st.rerun()
    elif drill == "Team" and metric_id in PRODUCTIVITY_METRIC_IDS:
        if team is None:
            st.info("No published team rows are available for this department and month.")
        else:
            selected = _rows_for_view(
                all_rows, metric, role, manager_department,
                "Team", month, department, team,
            )
            if not selected:
                st.info("No published value is available for this team and period.")
            else:
                _draw_rows(selected, metric, period_label)
    else:
        st.info(PEOPLE_TEAM_MESSAGE)
        selected = _rows_for_view(
            all_rows, metric, role, manager_department,
            "Department", month, department, None,
        )
        if selected:
            _draw_rows(selected, metric, period_label)
        else:
            st.info(HIDDEN_GROUP_MESSAGE)


main()
