"""I serve approved company aggregates from the published dashboard snapshot."""

from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal
import json
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.openapi.utils import get_openapi
from pydantic import BaseModel, field_serializer

from src.public_data import load_public_dashboard
from src.public_freshness import REFRESH_SCHEDULE, freshness_statement


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = Path(os.environ.get("PULSEIQ_PUBLIC_DATA_PATH", ROOT / "public_data" / "public_workforce.json"))
PRIVACY_NOTE = "Company-level published aggregate only; the dashboard minimum-group and suppression rules apply."
MONEY_QUANTUM = Decimal("0.01")
METRICS: dict[str, dict[str, Any]] = {
    "M01": {"slug": "headcount", "name": "Headcount", "definition": "Active employees on the last day of the month (permanent and contract).", "unit": "employees", "grain": "Company aggregate at month end; catalog grain: Department x month", "formula": "COUNT(DISTINCT employee_id) with hire_date <= month_end AND (exit_date IS NULL OR exit_date > month_end)", "source": "03_Data/csv/fact_headcount_monthly.csv + dim_employee.csv -> dw.fact_headcount_monthly + dw.dim_employee -> M01 governed metric -> published workforce dashboard", "owner": "HR Analytics", "page": "workforce", "section": "headcount_history", "label": "Company", "metric_view": "M01", "columns": {"fact_headcount_monthly.csv": ["month_start_date", "department_id"], "dim_employee.csv": ["employee_id", "hire_date", "exit_date", "valid_from", "valid_to"]}},
    "M03": {"slug": "exits", "name": "Exits", "definition": "Employees whose exit_date falls in the month (resigned, terminated or contract ended).", "unit": "employees", "grain": "Company aggregate by month; catalog grain: Department x month", "formula": "COUNT(employee_id) where exit_date in month", "source": "03_Data/csv/dim_employee.csv + fact_headcount_monthly.csv -> ETL validation and SCD history load -> dw.dim_employee + dw.fact_headcount_monthly -> M03 governed metric -> published attrition dashboard", "owner": "HR Analytics", "page": "attrition", "section": "exits", "label": "Company", "metric_view": "M03", "columns": {"dim_employee.csv": ["employee_id", "department_id", "exit_date", "valid_from", "valid_to"], "fact_headcount_monthly.csv": ["month_start_date", "department_id"]}},
    "M09": {"slug": "employer-payroll-cost", "name": "Payroll cost (employer cost)", "definition": "Full cost of employees to the company: gross pay plus employer PF and ESI.", "unit": "INR", "grain": "Company aggregate by month; catalog grain: Employee x month", "formula": "SUM(employer_cost)", "source": "03_Data/csv/fact_payroll.csv -> ETL validation and attribution checks -> dw.payroll_all_recorded / M09 -> authorized public payroll aggregate -> published payroll dashboard", "owner": "Finance", "page": "payroll", "section": "employer", "label": "Company", "metric_view": "M09", "columns": {"fact_payroll.csv": ["period_end_date", "gross_pay", "pf_employer", "esi_employer", "employer_cost"]}},
    "M13": {"slug": "attendance-rate", "name": "Attendance rate", "definition": "Days present (half day counts 0.5) divided by scheduled working days.", "unit": "ratio", "grain": "Company aggregate by month; catalog grain: Department x month", "formula": "(SUM(present_days) + 0.5 x SUM(half_days_unpaid)) / SUM(scheduled_days)", "source": "03_Data/csv/fact_attendance_monthly.csv -> ETL validation and reference checks -> dw.fact_attendance_monthly -> M13 governed metric -> published attendance dashboard", "owner": "HR Analytics", "page": "attendance", "section": "attendance_rate", "label": "Company", "metric_view": "M13", "columns": {"fact_attendance_monthly.csv": ["period_end_date", "present_days", "half_days_unpaid", "scheduled_days"]}},
    "M18": {"slug": "operating-margin", "name": "Operating margin", "definition": "Net profit as a share of revenue.", "unit": "%", "grain": "Company aggregate by month; catalog grain: Month", "formula": "Net profit / Revenue x 100", "source": "03_Data/csv/fact_ledger.csv + dim_account.csv -> ETL account validation -> dw.fact_ledger + dw.dim_account -> M18 metric using M16 and M17 -> approved public profit-and-loss aggregate", "owner": "Finance", "page": "profit_loss", "section": "margin_pct", "label": "Company", "metric_view": "M18", "columns": {"fact_ledger.csv": ["account_code", "posting_period", "signed_amount_debit_positive"], "dim_account.csv": ["account_code", "is_group"]}},
    "M29": {"slug": "budget-variance", "name": "Company budget variance", "definition": "January-September 2026 employer cost minus payroll budget for the whole company. Negative values mean underspend; positive values mean overspend.", "unit": "INR", "grain": "Company aggregate for January-September 2026", "formula": "SUM(M09 employer cost) - SUM(budget_payroll_cost); variance % = variance / budget x 100", "source": "03_Data/csv/fact_payroll.csv + budget_payroll_dept_month.csv -> payroll and budget validation -> dw.payroll_all_recorded / reporting_metrics.m09 + metrics.budget_payroll_dept_month -> authorized CompanyBudgetService company-month rollup -> published budget snapshot", "owner": "Finance", "page": "budget", "section": "company_budget_variance", "label": "Company", "metric_view": "src/company_budget_variance.py", "columns": {"fact_payroll.csv": ["period_end_date", "employer_cost"], "budget_payroll_dept_month.csv": ["department_id", "month", "budget_payroll_cost"]}},
}
ALIASES = {v["slug"]: k for k, v in METRICS.items()}
ALIASES.update({k.lower(): k for k in METRICS})
with (ROOT / "lineage" / "lineage.json").open(encoding="utf-8") as _lineage_file:
    _lineage_map = json.load(_lineage_file)["metrics"]
LINEAGE = {
    key: {
        **value,
        "metric_id": key,
        "raw_file": list(value["raw_columns"]),
        "etl": value.get("etl", "src/etl.py: contract checks, validation, quarantine and load"),
        "metric_view": value["metric_view"],
        "dashboard": METRICS[key]["page"],
        "nodes": ["Raw CSV", "ETL contract, validation and quarantine", "DuckDB warehouse", "Governed metric", "Published Streamlit dashboard"],
        "edges": [["Raw CSV", "ETL contract, validation and quarantine"], ["ETL contract, validation and quarantine", "DuckDB warehouse"], ["DuckDB warehouse", "Governed metric"], ["Governed metric", "Published Streamlit dashboard"]],
    }
    for key, value in _lineage_map.items()
}


class MetricSummary(BaseModel):
    metric_id: str
    slug: str
    name: str
    definition: str
    endpoint: str


class MetricResponse(BaseModel):
    metric_id: str
    name: str
    value: Decimal
    unit: str
    period: str
    as_of: str
    definition: str
    grain: str
    formula: str
    source: str
    owner: str
    last_refresh: str
    data_cutoff: str
    freshness_statement: str
    privacy_note: str
    lineage: str
    actual: Decimal | None = None
    budget: Decimal | None = None
    variance_pct: Decimal | None = None

    @field_serializer("value", "actual", "budget", "variance_pct")
    def serialize_decimal(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None


def _snapshot() -> dict[str, Any]:
    try:
        return load_public_dashboard(DATA_PATH)
    except (OSError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=f"I cannot read the approved public snapshot: {exc}") from exc


def _resolve(metric: str) -> str:
    metric_id = ALIASES.get(metric.lower())
    if metric_id is None:
        raise HTTPException(status_code=404, detail=f"I could not find metric '{metric}'. I list available metrics at /metrics.")
    return metric_id


def metric_value(metric_id: str, snapshot: dict[str, Any], month: date | None = None) -> tuple[Decimal, date]:
    spec = METRICS[metric_id]
    rows = snapshot["pages"].get(spec["page"], [])
    if metric_id == "M29":
        rows = [r for r in rows if r["section"] == spec["section"] and r["label"] == spec["label"] and r["value"] is not None]
        period = date(2026, 9, 1)
        if month is not None and (month.year, month.month) != (period.year, period.month):
            raise HTTPException(status_code=404, detail="I have no published Company budget variance value for that month.")
        match = next((r for r in rows if r["month"] == period), None)
        if match is None:
            raise HTTPException(status_code=404, detail="I have no published company value for Company budget variance.")
        return Decimal(match["value"]), period
    if metric_id == "M01":
        rows = [{"month": date.fromisoformat(r["month"]), "value": r["headcount"]} for r in snapshot["workforce"]["months"] if r["headcount"] is not None]
    else:
        rows = [r for r in rows if r["section"] == spec["section"] and r["label"] == spec["label"] and r["value"] is not None]
        minimum = snapshot["workforce"]["minimum_group_size"]
        rows = [r for r in rows if r.get("group_size") in (None, 0) or r["group_size"] >= max(minimum, r.get("required_minimum") or minimum)]
        rows = [{"month": r["month"], "value": r["value"]} for r in rows if r.get("month") is not None]
    if month is not None:
        match = next((r for r in rows if r["month"].year == month.year and r["month"].month == month.month), None)
        if match is None:
            raise HTTPException(status_code=404, detail=f"I have no published {spec['name']} value for {month:%Y-%m}.")
        return Decimal(match["value"]), match["month"]
    if not rows:
        raise HTTPException(status_code=404, detail=f"I have no published company value for {spec['name']}.")
    row = max(rows, key=lambda r: r["month"])
    return Decimal(row["value"]), row["month"]


app = FastAPI(title="PulseIQ Metrics API", version="1.0.0", description="I expose six privacy-safe company aggregates from the same published snapshot used by the Streamlit dashboard. Values remain subject to source checks and snapshot freshness.")


@app.get("/health", summary="I check API status", tags=["service"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "PulseIQ Metrics API"}


@app.get("/metrics", response_model=list[MetricSummary], summary="I list published metrics", tags=["metrics"])
def list_metrics() -> list[MetricSummary]:
    return [MetricSummary(metric_id=k, slug=v["slug"], name=v["name"], definition=v["definition"], endpoint=f"/metrics/{v['slug']}") for k, v in METRICS.items()]


@app.get("/metrics/{metric}", response_model=MetricResponse, response_model_exclude_none=True, summary="I read one metric", tags=["metrics"], responses={404: {"description": "I could not find this metric or published period."}, 422: {"description": "I need a month in YYYY-MM format."}})
def get_metric(metric: str, month: str | None = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="Reporting month in YYYY-MM format", examples=["2026-09"])) -> MetricResponse:
    metric_id = _resolve(metric)
    snapshot = _snapshot()
    selected = date.fromisoformat(month + "-01") if month else None
    value, period = metric_value(metric_id, snapshot, selected)
    spec = METRICS[metric_id]
    as_of = date(period.year, period.month, calendar.monthrange(period.year, period.month)[1])
    extras = {}
    if metric_id == "M29":
        fields = {"company_budget_actual": "actual", "company_budget_budget": "budget", "company_budget_variance_pct": "variance_pct"}
        values = {field: next((r["value"] for r in snapshot["pages"]["budget"] if r["section"] == section and r["label"] == "Company" and r["month"] == period), None) for section, field in fields.items()}
        if any(value is None for value in values.values()):
            raise HTTPException(status_code=503, detail="I cannot read complete company budget variance components from the approved snapshot.")
        value = value.quantize(MONEY_QUANTUM)
        extras = {
            field: Decimal(component).quantize(MONEY_QUANTUM) if field in {"actual", "budget"} else Decimal(component)
            for field, component in values.items()
        }
    return MetricResponse(metric_id=metric_id, name=spec["name"], value=value, unit=spec["unit"], period=period.strftime("%Y-%m"), as_of=as_of.isoformat(), definition=spec["definition"], grain=spec["grain"], formula=spec["formula"], source=spec["source"], owner=spec["owner"], last_refresh=snapshot["refreshed_at_utc"], data_cutoff=snapshot["data_cutoff"], freshness_statement=freshness_statement(snapshot), privacy_note=PRIVACY_NOTE, lineage=f"/metrics/{spec['slug']}/lineage", **extras)


@app.get("/metrics/{metric}/lineage", summary="I read metric lineage", tags=["lineage"])
def get_lineage(metric: str) -> dict[str, Any]:
    metric_id = _resolve(metric)
    item = LINEAGE[metric_id]
    nodes = [
        f"Raw: {', '.join(item['raw_file'])}",
        f"ETL: {item['etl']}",
        f"Warehouse: {', '.join(item['warehouse_tables'])}",
        f"Metric: {item['metric_view']}",
        f"Dashboard: {item['dashboard_page']}",
    ]
    diagram = "flowchart LR\n" + "\n".join(f"  {chr(65+i)}[{node}]" for i, node in enumerate(nodes)) + "\n" + "\n".join(f"  {chr(65+i)} --> {chr(66+i)}" for i in range(len(nodes)-1))
    return {**item, "mermaid": diagram}


@app.get("/freshness", summary="I read published data freshness", tags=["service"])
def get_freshness() -> dict[str, str]:
    snapshot = _snapshot()
    return {"data_cutoff": snapshot["data_cutoff"], "last_refresh": snapshot["refreshed_at_utc"], "refresh_schedule": REFRESH_SCHEDULE, "freshness_statement": freshness_statement(snapshot)}


@app.get("/lineage/impact", summary="I trace metric impact of a renamed raw column", tags=["lineage"])
def lineage_impact(column: str = Query(min_length=1, max_length=100, description="Raw column name, optionally prefixed with a CSV file name")) -> dict[str, Any]:
    matches = []
    filename_filter, separator, column_name = column.rpartition(":")
    if not separator:
        column_name = column
        filename_filter = ""
    for metric_id, item in LINEAGE.items():
        for filename, columns in item["raw_columns"].items():
            if column_name in columns and (not filename_filter or filename_filter == filename):
                matches.append({"metric_id": metric_id, "name": METRICS[metric_id]["name"], "dashboard": item["dashboard"], "pipeline_step": "ETL contract and validation, then dependent warehouse load"})
    return {"column": column, "affected_metrics": matches, "impact": "I expect a renamed column to fail ETL validation first, then affect the listed warehouse metrics and dashboard page." if matches else "I recorded no dependency on this raw column for the six metrics."}


def _openapi_with_saved_examples() -> dict[str, Any]:
    """I add current response bodies to the interactive API reference."""
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version=app.version, description=app.description, routes=app.routes)
    examples = {
        "/health": ("service_status", "I checked the API service status.", health()),
        "/metrics": ("published_metric_list", "I checked the six published metrics.", [item.model_dump(mode="json") for item in list_metrics()]),
        "/freshness": ("published_freshness", "I checked the snapshot freshness.", get_freshness()),
        "/metrics/{metric}": ("headcount", "I checked the current published Headcount response.", get_metric("headcount", month=None).model_dump(mode="json", exclude_none=True)),
        "/metrics/{metric}/lineage": ("headcount_lineage", "I checked the Headcount lineage.", get_lineage("headcount")),
        "/lineage/impact": ("payroll_column_impact", "I checked the employer_cost rename impact.", lineage_impact("employer_cost")),
    }
    for path, (key, description, value) in examples.items():
        responses = schema["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]
        responses["examples"] = {key: {"summary": description, "value": value}}
    app.openapi_schema = schema
    return schema


app.openapi = _openapi_with_saved_examples
