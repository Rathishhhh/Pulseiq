"""Read the authoritative workbook contract without opening answer-key sheets."""

from dataclasses import dataclass
from pathlib import Path
import re

from openpyxl import load_workbook


FACT_TABLES = (
    "fact_anomaly", "fact_attendance_monthly", "fact_attrition_risk",
    "fact_expense", "fact_forecast", "fact_headcount_monthly", "fact_invoice",
    "fact_invoice_payment", "fact_leave", "fact_ledger", "fact_payroll", "fact_task",
)
DIM_TABLES = (
    "dim_account", "dim_client", "dim_date", "dim_department", "dim_employee",
    "dim_leave_type", "dim_location", "dim_role", "dim_sprint", "dim_team", "dim_vendor",
)
# Explicit manifest: no directory-wide ingestion and no answer-key access.
SOURCE_TABLES = tuple(sorted(FACT_TABLES + DIM_TABLES + (
    "budget_payroll_dept_month", "kpi_targets", "data_contracts",
    "data_dictionary", "dq_checks_catalog", "metric_dictionary",
)))
CONTRACTED_TABLES = ("fact_anomaly", "fact_attrition_risk", "fact_forecast", "fact_task")
CONTRACT_HEADER = (
    "feed", "column_name", "data_type", "nullable", "rule_or_allowed_values", "description",
)
APPROVED_MODEL_LABELS = frozenset({"iforest-attendance-0.1", "iforest-payroll-0.1"})
# Project-specific assessment approval, 2026-10-20. This fixed list was verified
# against the supplied workbook and CSV; do not learn allowed values at runtime.
APPROVED_ANOMALY_REASON_CODES = frozenset({
    "FREQUENT_LATE", "GROSS_ABOVE_NORM", "GROSS_BELOW_EXPECTED",
    "LONG_UNPAID_ABSENCE", "NEGATIVE_NET_PAY", "NO_ATTENDANCE",
    "OVERTIME_ABOVE_CAP", "PATTERN_SHIFT", "PF_NOT_DEDUCTED",
    "STATISTICAL_OUTLIER", "ZERO_PAY",
})
# Verified supplied-fact references: source label -> table, key, input/output
# prefixes. These resolve references only; the scored record_id stays intact.
ANOMALY_REFERENCES = {
    "attendance_monthly_features": (
        "fact_attendance_monthly", "attendance_fact_id", "AF-", "FA-"),
    "payroll_monthly_features": (
        "fact_payroll", "payroll_item_id", "PI-", "PI-"),
}


@dataclass(frozen=True)
class ColumnContract:
    name: str
    data_type: str
    nullable: bool
    rule: str = ""
    description: str = ""


def read_contracts(workbook: Path, exported_rows: list[list[str]]):
    """Require workbook/CSV agreement; expand the documented 1..3 shorthand."""
    book = load_workbook(workbook, read_only=True, data_only=True)
    try:
        rows = [["" if x is None else str(x) for x in row]
                for row in book["data_contracts"].iter_rows(values_only=True)]
    finally:
        book.close()
    if not rows or tuple(rows[0]) != CONTRACT_HEADER:
        raise ValueError("Unexpected workbook data_contracts header")
    if rows[1:] != exported_rows:
        raise ValueError("Workbook and CSV data_contracts differ; sources left unchanged")
    result = {}
    for feed, name, data_type, nullable, rule, description in rows[1:]:
        match = re.search(r"\((fact_[a-z_]+)\)$", feed)
        if not match or nullable not in {"yes", "no"}:
            raise ValueError(f"Unsupported contract metadata: {feed}, {nullable}")
        table = match.group(1)
        if table not in CONTRACTED_TABLES:
            raise ValueError(f"Unreviewed contract feed: {table}")
        names = [f"top_reason_{n}" for n in range(1, 4)] if name == "top_reason_1..3" else [name]
        for column in names:
            if any(c.name == column for c in result.get(table, [])):
                raise ValueError(f"Duplicate contract column: {table}.{column}")
            result.setdefault(table, []).append(ColumnContract(
                column, data_type, nullable == "yes", rule, description))
    if set(result) != set(CONTRACTED_TABLES):
        raise ValueError("Missing required feed contracts")
    return result
