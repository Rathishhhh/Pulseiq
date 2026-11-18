"""Allowlist and privacy rules for the public KPI explorer.

This module is pure Python. It reads only rows already loaded from the public
snapshot and never builds aggregates for display.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Mapping, Sequence


DEFAULT_MINIMUM_GROUP_SIZE = 5
ROLES = ("ADMIN", "HR", "MANAGER", "EXECUTIVE")
SAFE_DEFAULT_ROLE = "EXECUTIVE"
HIDDEN_GROUP_MESSAGE = "Not shown: this group is too small to display safely."
PEOPLE_TEAM_MESSAGE = (
    "Team level is not published for this metric because teams are too small to "
    "show people metrics safely. Showing the department instead."
)
PRODUCTIVITY_DEPARTMENT_MESSAGE = "Department total is not published for this metric."
ROLE_DISCLOSURE = (
    "Demo role switch. This is not authentication. This public dashboard has no "
    "login and only shows already published aggregates."
)

# These are organizational group labels only. The mapping was checked against
# dim_team.csv and dim_department.csv using no employee columns.
TEAM_TO_DEPARTMENT = {
    "Analytics & BI": "Data & AI",
    "Data Platform": "Data & AI",
    "Design Systems": "Product & Design",
    "DevOps & Reliability": "Engineering",
    "Finance Automation": "Finance & Accounts",
    "Growth Marketing": "Marketing",
    "HR Systems": "Human Resources",
    "Internal IT": "Operations & IT",
    "ML Services": "Data & AI",
    "Mobile Apps": "Engineering",
    "Payments & Billing": "Engineering",
    "Platform Core": "Engineering",
    "Product Squad": "Product & Design",
    "QA Automation": "Engineering",
    "Sales Enablement": "Sales",
    "Support Tooling": "Customer Support",
}

DEPARTMENT_NAMES = tuple(sorted(set(TEAM_TO_DEPARTMENT.values()) | {
    "Customer Support",
    "Engineering",
    "Finance & Accounts",
    "Human Resources",
    "Marketing",
    "Operations & IT",
    "Product & Design",
    "Sales",
    "Executive Office",
    "Legal & Compliance",
}))
SAFE_DEFAULT_MANAGER_DEPARTMENT = "Engineering"


def _source(file: str, page: str, section: str, dimension: str) -> dict[str, str]:
    return {
        "file": file,
        "page": page,
        "section": section,
        "dimension": dimension,
    }


METRICS = (
    {
        "id": "HEADCOUNT",
        "label": "Headcount",
        "theme": "Workforce",
        "definition": "Employees active at the end of the published month.",
        "sources": (
            _source("public_workforce.parquet", "workforce", "headcount_history", "Company"),
            _source("public_cross_department.parquet", "cross_department", "headcount_end", "Department"),
        ),
        "dimensions": ("Department",),
        "minimum_group_size": 5,
        "pay": False,
        "additive_count": True,
        "company_labels": ("Company headcount",),
    },
    {
        "id": "HIRES",
        "label": "Hires",
        "theme": "Workforce",
        "definition": "Published hires by department and month.",
        "sources": (_source("public_cross_department.parquet", "cross_department", "hires", "Department"),),
        "dimensions": ("Department",),
        "minimum_group_size": 5,
        "pay": False,
        "additive_count": True,
        "company_labels": (),
    },
    {
        "id": "EXITS",
        "label": "Exits",
        "theme": "Workforce",
        "definition": "Published exits by company or department group and month.",
        "sources": (_source("public_attrition.parquet", "attrition", "exits", "Department"),),
        "dimensions": ("Department",),
        "minimum_group_size": 5,
        "pay": False,
        "additive_count": True,
        "company_labels": ("Company", "Whole company"),
    },
    {
        "id": "ATTRITION_RATE",
        "label": "Attrition rate",
        "theme": "Workforce",
        "definition": "Published attrition percentage; no rate is recomputed here.",
        "sources": (
            _source("public_attrition.parquet", "attrition", "attrition_rate", "Company"),
            _source("public_cross_department.parquet", "cross_department", "attrition_pct", "Department"),
        ),
        "dimensions": ("Department",),
        "minimum_group_size": 10,
        "pay": False,
        "additive_count": False,
        "company_labels": ("Company", "Whole company"),
    },
    {
        "id": "ATTENDANCE_RATE",
        "label": "Attendance rate",
        "theme": "Attendance",
        "definition": "Published attendance percentage for the selected period.",
        "sources": (_source("public_attendance.parquet", "attendance", "attendance_rate", "Department"),),
        "dimensions": ("Department",),
        "minimum_group_size": 5,
        "pay": False,
        "additive_count": False,
        "company_labels": ("Company", "Whole company"),
    },
    {
        "id": "LATE_ARRIVALS",
        "label": "Late arrivals",
        "theme": "Attendance",
        "definition": "Published late arrival event count. Departments without group evidence are hidden.",
        "sources": (_source("public_attendance.parquet", "attendance", "late_arrivals", "Department"),),
        "dimensions": ("Department",),
        "minimum_group_size": 5,
        "pay": False,
        "additive_count": True,
        "company_labels": ("Company", "Whole company"),
    },
    {
        "id": "TEAM_VELOCITY",
        "label": "Team velocity",
        "theme": "Productivity",
        "definition": "Published team and sprint velocity points.",
        "sources": (_source("public_productivity.parquet", "productivity", "velocity", "Team"),),
        "dimensions": ("Department", "Team"),
        "minimum_group_size": 5,
        "pay": False,
        "additive_count": False,
        "company_labels": (),
    },
    {
        "id": "ON_TIME_DELIVERY",
        "label": "On time delivery rate",
        "theme": "Productivity",
        "definition": "Published on time delivery percentage by team and sprint.",
        "sources": (_source("public_productivity.parquet", "productivity", "on_time", "Team"),),
        "dimensions": ("Department", "Team"),
        "minimum_group_size": 5,
        "pay": False,
        "additive_count": False,
        "company_labels": (),
    },
    {
        "id": "CYCLE_TIME",
        "label": "Cycle time",
        "theme": "Productivity",
        "definition": "Published cycle time in days by team and sprint.",
        "sources": (_source("public_productivity.parquet", "productivity", "cycle", "Team"),),
        "dimensions": ("Department", "Team"),
        "minimum_group_size": 5,
        "pay": False,
        "additive_count": False,
        "company_labels": (),
    },
    {
        "id": "GROSS_PAY",
        "label": "Gross pay",
        "theme": "Pay aggregates",
        "definition": "Published aggregate gross pay. No employee pay rows are used.",
        "sources": (_source("public_payroll.parquet", "payroll", "gross", "Department"),),
        "dimensions": ("Department",),
        "minimum_group_size": 5,
        "pay": True,
        "additive_count": False,
        "company_labels": ("Company", "Whole company"),
    },
    {
        "id": "NET_PAY",
        "label": "Net pay",
        "theme": "Pay aggregates",
        "definition": "Published aggregate net pay. No employee pay rows are used.",
        "sources": (_source("public_payroll.parquet", "payroll", "net", "Department"),),
        "dimensions": ("Department",),
        "minimum_group_size": 5,
        "pay": True,
        "additive_count": False,
        "company_labels": ("Company", "Whole company"),
    },
    {
        "id": "EMPLOYER_COST",
        "label": "Employer cost",
        "theme": "Pay aggregates",
        "definition": "Published aggregate employer payroll cost.",
        "sources": (_source("public_payroll.parquet", "payroll", "employer", "Department"),),
        "dimensions": ("Department",),
        "minimum_group_size": 5,
        "pay": True,
        "additive_count": False,
        "company_labels": ("Company", "Whole company"),
    },
    {
        "id": "COST_PER_EMPLOYEE",
        "label": "Cost per employee",
        "theme": "Pay aggregates",
        "definition": "Published aggregate cost per employee; no average is recomputed.",
        "sources": (_source("public_payroll.parquet", "payroll", "cost_per_employee", "Department"),),
        "dimensions": ("Department",),
        "minimum_group_size": 5,
        "pay": True,
        "additive_count": False,
        "company_labels": ("Company", "Whole company"),
    },
    {
        "id": "FLAGGED_PAY_CASES",
        "label": "Flagged pay cases",
        "theme": "Pay aggregates",
        "definition": "Published aggregate payroll anomaly counts by flag type.",
        "sources": (_source("public_ai_signals.parquet", "ai_signals", "anomaly_count", "Flag type"),),
        "dimensions": ("Flag type",),
        "minimum_group_size": 5,
        "pay": True,
        "additive_count": False,
        "company_labels": (),
        "label_prefix": "Payroll ",
    },
)
METRICS_BY_ID = {metric["id"]: metric for metric in METRICS}
PAY_METRIC_IDS = frozenset(metric["id"] for metric in METRICS if metric["pay"])
PRODUCTIVITY_METRIC_IDS = frozenset(
    metric["id"] for metric in METRICS if "Team" in metric["dimensions"]
)

# synthetic demo roles, not authentication
SYNTHETIC_DEMO_ROLES = ROLES


def is_missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        return bool(value != value)
    except (TypeError, ValueError):
        return False


def is_company_label(label: Any) -> bool:
    return label in {"Company", "Whole company", "Company headcount"}


def row_minimum(row: Mapping[str, Any], fallback: int) -> int:
    value = row.get("required_minimum")
    if is_missing(value):
        return fallback
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return fallback


def row_is_hidden(row: Mapping[str, Any], fallback: int) -> bool:
    group_size = row.get("group_size")
    if is_company_label(row.get("label")) and is_missing(group_size):
        return False
    if is_missing(group_size):
        return True
    try:
        return float(group_size) < row_minimum(row, fallback)
    except (TypeError, ValueError, OverflowError):
        return True


def split_safe_rows(
    rows: Sequence[Mapping[str, Any]], minimum: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    visible: list[dict[str, Any]] = []
    hidden: list[dict[str, Any]] = []
    for row in rows:
        (hidden if row_is_hidden(row, minimum) else visible).append(dict(row))
    return visible, hidden


def allowed_metric_ids(role: str) -> tuple[str, ...]:
    if role not in ROLES:
        return ()
    if role in {"ADMIN", "HR"}:
        return tuple(metric["id"] for metric in METRICS)
    return tuple(metric["id"] for metric in METRICS if not metric["pay"])


def role_allows_metric(role: str, metric_id: str) -> bool:
    return metric_id in allowed_metric_ids(role)


def role_dimensions(role: str, metric_id: str) -> tuple[str, ...]:
    if not role_allows_metric(role, metric_id):
        return ()
    return tuple(METRICS_BY_ID[metric_id]["dimensions"])


def metric_rows(snapshot: Mapping[str, Any], metric_id: str) -> list[dict[str, Any]]:
    """Select source rows named by the policy; do not combine metric values."""
    metric = METRICS_BY_ID.get(metric_id)
    if metric is None:
        return []
    selected: list[dict[str, Any]] = []
    for source in metric["sources"]:
        if source["page"] == "workforce":
            workforce = snapshot.get("workforce", {})
            for row in workforce.get("months", []):
                value = row.get("headcount")
                if value is None:
                    continue
                selected.append({
                    "label": "Company headcount",
                    "month": date.fromisoformat(str(row["month"])),
                    "value": value,
                    "unit": "employees",
                    "group_size": None,
                    "required_minimum": None,
                    "_dimension": source["dimension"],
                    "_source_file": source["file"],
                })
            continue
        rows = snapshot.get("pages", {}).get(source["page"], [])
        for row in rows:
            if row.get("section") != source["section"]:
                continue
            prefix = metric.get("label_prefix")
            if prefix and not str(row.get("label", "")).startswith(prefix):
                continue
            item = dict(row)
            item["_dimension"] = source["dimension"]
            item["_source_file"] = source["file"]
            selected.append(item)
    return selected


def row_month_key(row: Mapping[str, Any]) -> str | None:
    value = row.get("month")
    if is_missing(value):
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def manager_row_allowed(
    row: Mapping[str, Any], manager_department: str | None
) -> bool:
    if is_company_label(row.get("label")):
        return True
    dimension = row.get("_dimension")
    if dimension == "Department":
        return bool(manager_department) and row.get("label") == manager_department
    if dimension == "Team":
        label = str(row.get("label", ""))
        team_name = next((team for team in TEAM_TO_DEPARTMENT if label.startswith(team)), None)
        return TEAM_TO_DEPARTMENT.get(team_name) == manager_department
    return False


def role_filter_rows(
    rows: Sequence[Mapping[str, Any]],
    role: str,
    metric_id: str,
    manager_department: str | None = None,
) -> list[dict[str, Any]]:
    """Apply role policy before any row is sent to a renderer."""
    if not role_allows_metric(role, metric_id):
        return []
    result = []
    for row in rows:
        if not is_company_label(row.get("label")) and row.get("_dimension") not in METRICS_BY_ID[metric_id]["dimensions"]:
            continue
        if role == "MANAGER" and not manager_row_allowed(row, manager_department):
            continue
        result.append(dict(row))
    return result


def small_complementary_gap(
    company_row: Mapping[str, Any],
    visible_group_rows: Sequence[Mapping[str, Any]],
    minimum: int,
) -> bool:
    """Return whether an additive company total exposes a small remainder."""
    try:
        company_total = float(company_row["value"])
        group_total = sum(float(row["value"]) for row in visible_group_rows)
    except (KeyError, TypeError, ValueError, OverflowError):
        return False
    gap = company_total - group_total
    return 0 < gap < minimum


def company_total_is_unsafe(
    metric_id: str,
    rows: Sequence[Mapping[str, Any]],
    month: str | None,
) -> bool:
    metric = METRICS_BY_ID.get(metric_id)
    if metric is None or not metric["additive_count"]:
        return False
    period_rows = [row for row in rows if row_month_key(row) == month]
    company_rows = [row for row in period_rows if is_company_label(row.get("label"))]
    groups = [
        row for row in period_rows
        if row.get("_dimension") == "Department" and not is_company_label(row.get("label"))
    ]
    if not company_rows:
        return False
    visible_groups, _ = split_safe_rows(groups, metric["minimum_group_size"])
    threshold = max(
        (row_minimum(row, metric["minimum_group_size"]) for row in groups),
        default=metric["minimum_group_size"],
    )
    return any(
        small_complementary_gap(company, visible_groups, threshold)
        for company in company_rows
    )
