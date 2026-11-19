from datetime import date
import calendar

from fastapi.testclient import TestClient

import csv
import json
from decimal import Decimal
from pathlib import Path

from api.main import METRICS, app, metric_value, _snapshot
from src.metric_catalog import load_metric_dictionary
from src.public_freshness import freshness_statement


client = TestClient(app)


def test_service_metrics_and_metadata_endpoints():
    assert client.get("/health").status_code == 200
    listed = client.get("/metrics")
    assert listed.status_code == 200 and len(listed.json()) == 6
    for spec in METRICS.values():
        response = client.get(f"/metrics/{spec['slug']}")
        assert response.status_code == 200
        body = response.json()
        assert body["value"] is not None
        assert body["definition"] and body["source"] and body["last_refresh"]
        assert body["metric_id"] in METRICS
        period = date.fromisoformat(body["as_of"])
        assert period.day == calendar.monthrange(period.year, period.month)[1]
        assert client.get(body["lineage"]).status_code == 200


def test_errors_freshness_and_impact():
    assert client.get("/metrics/nope").status_code == 404
    assert client.get("/metrics/headcount?month=2026-13").status_code == 422
    assert client.get("/metrics/exits?month=2026-09").status_code == 404
    fresh = client.get("/freshness").json()
    assert "Data cutoff:" in fresh["freshness_statement"]
    assert client.get("/lineage/impact?column=employer_cost").json()["affected_metrics"][0]["metric_id"] == "M09"


def test_openapi_contains_real_saved_examples():
    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "PulseIQ Metrics API"
    assert "headcount" in schema["paths"]["/metrics/{metric}"]["get"]["responses"]["200"]["content"]["application/json"]["examples"]
    assert "published_freshness" in schema["paths"]["/freshness"]["get"]["responses"]["200"]["content"]["application/json"]["examples"]


def test_api_values_match_published_metric_values_for_periods():
    snapshot = _snapshot()
    comparisons = 0
    comparisons_by_metric = {}
    for metric_id in METRICS:
        spec = METRICS[metric_id]
        if metric_id == "M01":
            months = sorted({r["month"][:7] for r in snapshot["workforce"]["months"] if r["headcount"] is not None})
        else:
            minimum = snapshot["workforce"]["minimum_group_size"]
            months = sorted({
                r["month"].strftime("%Y-%m") for r in snapshot["pages"].get(spec["page"], [])
                if r["section"] == spec["section"] and r["label"] == spec["label"]
                and r.get("value") is not None and r.get("month") is not None
                and (r.get("group_size") in (None, 0) or r["group_size"] >= max(minimum, r.get("required_minimum") or minimum))
            })
        months = sorted({months[0], months[len(months) // 2], months[-1]})
        comparisons_by_metric[metric_id] = 0
        for month in months[-3:]:
            response = client.get(f"/metrics/{spec['slug']}?month={month}")
            if response.status_code == 404:
                continue
            assert response.status_code == 200
            expected, _ = metric_value(metric_id, snapshot, date.fromisoformat(month + "-01"))
            expected_value = f"{expected.quantize(Decimal('0.01')):.2f}" if metric_id == "M29" else str(expected)
            assert response.json()["value"] == expected_value
            comparisons += 1
            comparisons_by_metric[metric_id] += 1
    assert comparisons >= 15
    assert all(comparisons_by_metric[mid] == (1 if mid == "M29" else 3) for mid in comparisons_by_metric)


def test_no_person_fields_and_lineage_for_all_metrics():
    forbidden = {"employee_id", "employee_key", "full_name", "salary", "payroll_item_id"}
    for spec in METRICS.values():
        body = client.get(f"/metrics/{spec['slug']}").json()
        assert not (forbidden & set(body))
        assert client.get(f"/metrics/{spec['slug']}/lineage").json()["nodes"][-1] == "Published Streamlit dashboard"


def test_machine_lineage_matches_raw_columns_catalog_and_metric_sql():
    root = Path(__file__).resolve().parents[1]
    mapping = json.loads((root / "lineage" / "lineage.json").read_text(encoding="utf-8"))["metrics"]
    catalog = {row["metric_id"]: row for row in load_metric_dictionary(root / "03_Data" / "csv", root / "03_Data" / "PulseIQ_Dataset.xlsx")}
    catalog_ids = set(catalog)
    assert set(mapping) == set(METRICS)
    assert set(mapping) - {"M29"} <= catalog_ids
    warehouse_sources = (root / "src" / "warehouse.py").read_text(encoding="utf-8") + (root / "src" / "warehouse_schema.py").read_text(encoding="utf-8")
    for metric_id, item in mapping.items():
        if metric_id == "M29":
            assert (root / item["metric_view"]).is_file()
            variance_source = (root / item["metric_view"]).read_text(encoding="utf-8")
            assert 'row.get("actual")' in variance_source and 'row.get("budget")' in variance_source
            budget_source = (root / "src" / "budget_reporting.py").read_text(encoding="utf-8")
            assert "CompanyPayrollService" in budget_source and "metrics.budget_payroll_dept_month" in budget_source
            payroll_source = (root / "src" / "payroll_metrics.py").read_text(encoding="utf-8")
            assert "reporting_metrics.{mid}" in payroll_source and "'M07','M08','M09'" in payroll_source
            assert (root / "sql" / "metrics" / "M09.sql").is_file()
            assert "reporting_metrics.m09" in {table.lower() for table in item["warehouse_tables"]}
            assert "metrics.budget_payroll_dept_month" in item["warehouse_tables"]
            assert "budget_payroll_dept_month" in (root / "src" / "budget_warehouse.py").read_text(encoding="utf-8")
            for filename, columns in item["raw_columns"].items():
                with (root / "03_Data" / "csv" / filename).open(encoding="utf-8-sig", newline="") as handle:
                    assert set(columns) <= set(next(csv.reader(handle)))
            diagram = client.get(f"/metrics/{item['slug']}/lineage").json()["mermaid"]
            for expected in [*item["raw_columns"], *item["warehouse_tables"], item["metric_view"], item["dashboard_page"]]:
                assert expected in diagram
            continue
        definition = catalog[metric_id]
        assert METRICS[metric_id]["name"] in {definition["metric_name"], "Payroll cost (employer cost)"}
        assert METRICS[metric_id]["definition"] == definition["business_definition"]
        assert METRICS[metric_id]["formula"] == definition["formula"]
        assert METRICS[metric_id]["owner"] == definition["owner_team"]
        assert f"catalog grain: {definition['grain']}" in METRICS[metric_id]["grain"]
        assert (root / item["metric_view"]).is_file()
        assert metric_id in item["metric_view"]
        for table in item["warehouse_tables"]:
            name = table.split(".")[-1]
            if table.startswith("metrics."):
                assert (root / "sql" / "metrics" / f"{name.upper()}.sql").is_file()
            else:
                assert name in warehouse_sources
        for filename, columns in item["raw_columns"].items():
            with (root / "03_Data" / "csv" / filename).open(encoding="utf-8-sig", newline="") as handle:
                header = next(csv.reader(handle))
            assert set(columns) <= set(header)
        for dashboard_file in item["dashboard_page"].split(" and "):
            assert (root / dashboard_file).is_file()
        diagram = client.get(f"/metrics/{item['slug']}/lineage").json()["mermaid"]
        for expected in [*item["raw_columns"], *item["warehouse_tables"], item["metric_view"], *item["dashboard_page"].split(" and ")]:
            assert expected in diagram


def test_api_and_dashboard_use_the_same_freshness_statement():
    snapshot = _snapshot()
    api_statement = client.get("/freshness").json()["freshness_statement"]
    assert api_statement == freshness_statement(snapshot)


def test_api_does_not_list_privacy_blocked_or_unavailable_metrics():
    ids = {row["metric_id"] for row in client.get("/metrics").json()}
    assert "M04" not in ids
    assert "M27" not in ids and "M28" not in ids


def test_returned_company_rows_follow_existing_minimum_group_policy():
    snapshot = _snapshot()
    for metric_id, spec in METRICS.items():
        value, period = metric_value(metric_id, snapshot)
        if metric_id == "M01":
            assert value >= snapshot["workforce"]["minimum_group_size"]
            continue
        matches = [
            row for row in snapshot["pages"][spec["page"]]
            if row["section"] == spec["section"] and row["label"] == spec["label"]
            and row["month"] == period
        ]
        assert matches
        if metric_id == "M29":
            assert all(row["label"] == "Company" and row["group_size"] is None for row in matches)
            continue
        group_size = matches[0]["group_size"]
        required = matches[0]["required_minimum"] or snapshot["workforce"]["minimum_group_size"]
        assert group_size in (None, 0) or group_size >= required


def test_column_impact_covers_every_recorded_raw_dependency():
    root = Path(__file__).resolve().parents[1]
    mapping = json.loads((root / "lineage" / "lineage.json").read_text(encoding="utf-8"))["metrics"]
    for metric_id, item in mapping.items():
        for filename, columns in item["raw_columns"].items():
            for column in columns:
                impact = client.get("/lineage/impact", params={"column": f"{filename}:{column}"}).json()
                assert metric_id in {row["metric_id"] for row in impact["affected_metrics"]}
