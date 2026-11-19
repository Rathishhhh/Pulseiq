import csv
import json
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import app


ROOT = Path(__file__).resolve().parents[1]
client = TestClient(app)


def independently_recompute_jan_sep_from_raw_csvs():
    with (ROOT / "03_Data/csv/dim_employee.csv").open(encoding="utf-8-sig", newline="") as handle:
        employees = {row["employee_key"]: row for row in csv.DictReader(handle)}
    known_employee_ids = {row["employee_id"] for row in employees.values()}
    with (ROOT / "03_Data/csv/fact_payroll.csv").open(encoding="utf-8-sig", newline="") as handle:
        payroll = list(csv.DictReader(handle))

    accepted = []
    seen = {}
    for row in payroll:
        business_key = row["employee_id"], row["run_id"]
        payload = {key: value for key, value in row.items() if key != "payroll_item_id"}
        if business_key in seen:
            assert payload == seen[business_key]
            continue
        seen[business_key] = payload
        if row["employee_id"] not in known_employee_ids:
            continue
        employee = employees[row["employee_key"]]
        assert all(row[field] == employee[field] for field in ("employee_id", "department_id", "role_id"))
        anchor = min(row["period_end_date"], employee["exit_date"] or row["period_end_date"])
        assert employee["valid_from"] <= anchor <= employee["valid_to"]
        accepted.append(row)

    actual = sum((
        Decimal(row["employer_cost"])
        for row in accepted
        if "2026-01-01" <= row["period_end_date"] <= "2026-09-30"
    ), Decimal(0))
    with (ROOT / "03_Data/csv/budget_payroll_dept_month.csv").open(encoding="utf-8-sig", newline="") as handle:
        budgets = list(csv.DictReader(handle))
    budget = sum((
        Decimal(row["budget_payroll_cost"])
        for row in budgets
        if "2026-01-01" <= row["month"] <= "2026-09-01"
    ), Decimal(0))
    return actual, budget


def test_raw_csv_rollup_sign_and_percentage():
    actual, budget = independently_recompute_jan_sep_from_raw_csvs()
    variance = actual - budget
    variance_pct = Decimal(100) * variance / budget
    assert actual == Decimal("454911413.80")
    assert budget == Decimal("456396000.00")
    assert variance == Decimal("-1484586.20")
    assert variance_pct.quantize(Decimal("0.01")) == Decimal("-0.33")
    assert variance_pct.quantize(Decimal("0.0001")) == Decimal("-0.3253")


def test_api_returns_company_only_metric_and_existing_metrics_unchanged():
    response = client.get("/metrics/budget-variance")
    assert response.status_code == 200
    body = response.json()
    assert {
        "metric_id", "name", "value", "unit", "period", "as_of", "definition",
        "grain", "formula", "source", "owner", "last_refresh", "data_cutoff",
        "freshness_statement", "privacy_note", "lineage", "actual", "budget",
        "variance_pct",
    } <= set(body)
    assert body["metric_id"] == "M29"
    assert body["value"] == "-1484586.20"
    assert body["actual"] == "454911413.80"
    assert body["budget"] == "456396000.00"
    assert Decimal(body["variance_pct"]).quantize(Decimal("0.0001")) == Decimal("-0.3253")
    assert body["period"] == "2026-09" and body["as_of"] == "2026-09-30"
    assert body["privacy_note"]
    assert "department" not in json.dumps(body).lower()
    assert client.get("/metrics").status_code == 200
    listed = client.get("/metrics").json()
    assert len(listed) == 6 and any(row["metric_id"] == "M29" for row in listed)

    expected_existing = {
        "headcount": ("441", "2026-09"),
        "exits": ("6.000000000000000000", "2026-07"),
        "employer-payroll-cost": ("55519621.870000000000000000", "2026-09"),
        "attendance-rate": ("0.951871364284930304", "2026-09"),
        "operating-margin": ("18.669883129308991606", "2026-09"),
    }
    for slug, expected in expected_existing.items():
        existing = client.get(f"/metrics/{slug}").json()
        assert (existing["value"], existing["period"]) == expected


def test_company_snapshot_rows_and_lineage_match_real_sources():
    from api.main import _snapshot

    root = ROOT
    snapshot = _snapshot()
    rows = [
        row for row in snapshot["pages"]["budget"]
        if row["section"].startswith("company_budget_")
    ]
    assert {row["section"] for row in rows} == {
        "company_budget_actual", "company_budget_budget",
        "company_budget_variance", "company_budget_variance_pct",
    }
    assert all(row["label"] == "Company" and row["month"].isoformat() == "2026-09-01" for row in rows)

    mapping = json.loads((root / "lineage/lineage.json").read_text(encoding="utf-8"))["metrics"]
    item = mapping["M29"]
    assert item["raw_columns"] == {
        "fact_payroll.csv": ["period_end_date", "employer_cost"],
        "budget_payroll_dept_month.csv": ["department_id", "month", "budget_payroll_cost"],
    }
    for filename, columns in item["raw_columns"].items():
        with (root / "03_Data/csv" / filename).open(encoding="utf-8-sig", newline="") as handle:
            assert set(columns) <= set(next(csv.reader(handle)))
    assert (root / item["metric_view"]).is_file()
    assert (root / "sql/metrics/M09.sql").is_file()
    assert (root / "src/budget_warehouse.py").is_file()
    assert "budget_payroll_dept_month" in (root / "src/budget_warehouse.py").read_text(encoding="utf-8")
    assert "CompanyBudgetService" in (root / "src/budget_reporting.py").read_text(encoding="utf-8")
    assert all(name in item["warehouse_tables"] for name in (
        "dw.payroll_all_recorded", "reporting_metrics.m09", "metrics.budget_payroll_dept_month",
    ))
    trace = client.get("/metrics/M29/lineage")
    assert trace.status_code == 200
    assert "fact_payroll.csv" in trace.json()["mermaid"]
    impact = client.get("/lineage/impact?column=budget_payroll_cost").json()
    assert "M29" in {row["metric_id"] for row in impact["affected_metrics"]}
