from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import textwrap

import pytest
import pyarrow as pa
import pyarrow.parquet as pq

from src.company_reporting import CompanyService, POLICY, quality_checks_pass
from src.metric_governance import Denied

import src.public_data as public_data
from src.public_data import (
    MAX_PUBLIC_DATA_BYTES,
    PUBLIC_PAGE_IDS,
    PublicDataBlocked,
    WORKFORCE_DIMENSIONS,
    _write_public_dashboard_snapshot,
    _write_snapshot,
    build_public_dashboard_payload,
    build_public_workforce_payload,
    export_public_workforce,
    is_public_snapshot_fresh,
    load_public_dashboard,
    load_public_workforce,
    validate_public_workforce_payload,
)
from src.package_public_dashboard import (
    PACKAGE_FILES,
    PACKAGE_OUTPUT_FILES,
    package_public_dashboard,
)


def report(gate="ALLOW", check_statuses=None, workforce_scope=None, evaluated_at=None):
    check_statuses = check_statuses or {}
    return {
        "evaluated_at": evaluated_at or "2026-10-01T04:00:00+00:00",
        "reporting_quality": {
            "gate": gate,
            "status": "NOT_CERTIFIED",
            "checks": [
                {
                    "check_id": f"DQ-C{number:02}",
                    "status": check_statuses.get(f"DQ-C{number:02}", "PASS"),
                }
                for number in range(1, 15)
            ],
            "workforce_scope": workforce_scope or [
                {"metric": metric, "status": "PASS", "mismatches": 0}
                for metric in ("M01", "M02", "M03")
            ],
        },
    }


def product():
    return {
        "minimum": 5,
        "end": date(2026, 9, 1),
        "headcount": 10,
        "monthly": [
            {"month": date(2026, 8, 1), "headcount": 10},
            {"month": date(2026, 9, 1), "headcount": 10},
        ],
        "distributions": {
            dimension: [{"label": label, "value": 10}]
            for dimension, label in (
                ("department_name", "Engineering"),
                ("location_tier", "Tier 1"),
                ("work_mode", "Hybrid"),
                ("employee_level", "Level 1"),
            )
        },
    }


def dashboard_products():
    months = (date(2026, 8, 1), date(2026, 9, 1))
    return {
        "attendance": {
            "totals": {
                "attendance_rate": 96.0,
                "late_arrivals": 2,
                "late_rate": 0.2,
                "overtime_hours": 3.5,
                "leave_days": 4,
                "calculation_status": {},
            },
            "monthly": [
                {
                    "month": month,
                    "attendance_rate": 96.0,
                    "late_arrivals": 2,
                    "late_rate": 0.2,
                    "overtime_hours": 3.5,
                    "leave_days": 4,
                    "calculation_status": {},
                }
                for month in months
            ],
            "calendar": {"monthly": []},
        },
        "attrition": {
            "end": months[-1],
            "monthly": [
                {"month": months[0], "exits": 5, "rate": 1.0},
                {"month": months[1], "exits": 1, "rate": 0.2},
            ],
            "departmental": [{"label": "Engineering", "exits": 5, "rate": 1.0}],
            "tenure": [{"label": "1-5 years", "value": 5}],
        },
        "productivity": [{
            "teams": [{"team_id": "team-1", "team_name": "Platform"}],
            "selected_team": "team-1",
            "trend": [
                {
                    "sprint_id": "sprint-1",
                    "sprint_name": "Sprint 1",
                    "end_date": date(2026, 8, 31),
                    "assigned": 10,
                    "velocity": 20,
                    "cycle": 3,
                    "on_time": 90,
                    "blocked": 1,
                    "reopened": 0,
                    "overdue": 1,
                    "done": 9,
                },
                {
                    "sprint_id": "sprint-2",
                    "sprint_name": "Sprint 2",
                    "end_date": date(2026, 9, 30),
                    "assigned": 10,
                    "velocity": 24,
                    "cycle": 2,
                    "on_time": 95,
                    "blocked": 0,
                    "reopened": 0,
                    "overdue": 0,
                    "done": 10,
                },
            ],
            "comparison": [{
                "team_name": "Platform",
                "assigned": 10,
                "cycle": 2,
                "on_time": 95,
                "blocked": 0,
                "reopened": 0,
                "overdue": 0,
                "done": 10,
            }],
        }],
        "payroll": {
            "trend": [
                {
                    "month": month,
                    "gross": 1000,
                    "net": 800,
                    "employer": 1100,
                    "payroll_employees": 10,
                    "cost_per_employee": 110,
                    "status": "AVAILABLE",
                }
                for month in months
            ],
            "monthly_comparison": [
                {
                    "label": "Engineering",
                    "month": months[-1],
                    "gross": 1000,
                    "net": 800,
                    "employer": 1100,
                    "payroll_employees": 10,
                    "cost_per_employee": 110,
                    "status": "AVAILABLE",
                }
            ],
            "roles": [{
                "label": "Engineer · Engineering",
                "gross": 1000,
                "net": 800,
                "employer": 1100,
                "status": "AVAILABLE",
            }],
        },
        "budget": {
            "monthly": [
                {
                    "label": "Engineering",
                    "month": month,
                    "budget": 1200,
                    "actual": 1100,
                    "variance": -100,
                    "variance_pct": -8.3,
                }
                for month in months
            ],
            "scorecard": [{
                "kpi": "attendance",
                "label": "Engineering",
                "month": months[-1],
                "actual": 96,
                "target": 95,
                "status": "GREEN",
            }],
        },
        "profit_loss": [{
            "selected_month": months[-1],
            "totals": {
                "revenue": 5000,
                "expenses": 3000,
                "profit": 2000,
                "margin_pct": 40,
            },
            "categories": [{
                "account_name": "Operations",
                "amount": 1000,
                "source_rows": 6,
            }],
            "top_vendors": [{
                "vendor_name": "Example Vendor",
                "amount": 500,
                "source_rows": 6,
            }],
        }],
        "receivables": {
            "ageing": [{"bucket": "Current", "amount": 1000, "invoices": 10}],
            "cash": [
                {"month": month, "cash_in": 1000, "cash_out": 800}
                for month in months
            ],
            "priority": [{
                "client_id": "client-1",
                "overdue_balance": 300,
                "overdue_count": 6,
            }],
            "behaviour": [{
                "client_id": "client-1",
                "client_name": "Example Client",
                "settled_count": 8,
                "average_days": 30,
            }],
        },
        "cross_department": {
            "monthly": [
                {
                    "label": "Engineering",
                    "month": month,
                    "headcount_start": 10,
                    "headcount_end": 10,
                    "hires": 5,
                    "exits": 5,
                    "employer_cost": 1100,
                    "gross_pay": 1000,
                    "paid_employees": 10,
                    "overtime_hours": 3,
                    "overtime_cost": 100,
                    "leave_days": 4,
                    "attendance_rate": 96,
                    "attrition_pct": 0,
                }
                for month in months
            ],
        },
        "ai_signals": {
            "anomalies": [{
                "label": "Unusual pattern",
                "count": 5,
                "exposure": 250,
                "source": "historical",
            }],
            "forecasts": [{
                "scope": "Whole company",
                "errors": [
                    {
                        "metric": "headcount_end",
                        "month": months[-1],
                        "forecast": 10,
                        "lower": 9,
                        "upper": 11,
                        "unit": "employees",
                    },
                    {
                        "metric": "headcount_end",
                        "month": date(2026, 10, 1),
                        "forecast": 11,
                        "lower": 10,
                        "upper": 12,
                        "unit": "employees",
                    },
                ],
            }],
        },
        "scorecard": [{
            "cards": [{
                "metric": "M01",
                "label": "Headcount",
                "month": months[-1],
                "value": 10,
                "unit": "employees",
                "minimum": "5 employees",
            }],
            "department_comparisons": [{
                "metric": "M13",
                "label": "Engineering",
                "month": months[-1],
                "actual": 96,
                "target": 95,
                "status": "GREEN",
            }],
        }],
    }


def full_dashboard_payload(refreshed_at=None):
    refreshed_at = refreshed_at or datetime.now(timezone.utc)
    return build_public_dashboard_payload(
        product(),
        dashboard_products(),
        report(
            gate="BLOCK",
            check_statuses={"DQ-C01": "FAIL", "DQ-C11": "NOT_EVALUATED"},
            evaluated_at=refreshed_at.isoformat(),
        ),
        refreshed_at=refreshed_at,
    )


def write_snapshot(metadata_path, payload):
    return _write_snapshot(metadata_path, payload)


def test_public_payload_has_cutoff_freshness_and_only_approved_aggregates():
    refreshed = datetime(2026, 10, 1, 5, tzinfo=timezone.utc)
    payload = build_public_workforce_payload(product(), report(), refreshed_at=refreshed)

    assert payload["data_cutoff"] == "2026-09-30"
    assert payload["refreshed_at_utc"] == refreshed.isoformat()
    assert payload["overall_quality_gate"] == "ALLOW"
    assert payload["accepted_quality_exceptions"] == []
    assert payload["workforce"]["latest_headcount"] == 10
    assert payload["workforce"]["months"][-1] == {"month": "2026-09-01", "headcount": 10}
    assert set(payload["workforce"]["distributions"]) == {
        "department_name",
        "location_tier",
        "work_mode",
        "employee_level",
    }
    assert "employee_id" not in json.dumps(payload)
    assert "salary" not in json.dumps(payload).lower()
    validate_public_workforce_payload(payload)


def test_public_payload_allows_only_declared_reporting_exceptions():
    payload = build_public_workforce_payload(
        product(),
        report(
            gate="BLOCK",
            check_statuses={"DQ-C01": "FAIL", "DQ-C11": "NOT_EVALUATED"},
        ),
    )

    assert payload["overall_quality_gate"] == "BLOCK"
    assert payload["public_export_gate"] == "ALLOW"


def test_public_export_gate_allows_c01_pass_with_c11_not_evaluated():
    quality = report(
        gate="BLOCK",
        check_statuses={"DQ-C01": "PASS", "DQ-C11": "NOT_EVALUATED"},
    )["reporting_quality"]

    assert public_data._validate_reporting_quality(quality) == [
        {
            "check_id": "DQ-C11",
            "status": "NOT_EVALUATED",
            "reason": public_data.PUBLIC_EXPORT_ACCEPTED_EXCEPTIONS["DQ-C11"],
        }
    ]


def test_public_export_gate_allows_only_accepted_c01_fail():
    quality = report(
        gate="BLOCK",
        check_statuses={"DQ-C01": "FAIL", "DQ-C11": "PASS"},
    )["reporting_quality"]

    assert public_data._validate_reporting_quality(quality) == [
        {
            "check_id": "DQ-C01",
            "status": "FAIL",
            "reason": public_data.PUBLIC_EXPORT_ACCEPTED_EXCEPTIONS["DQ-C01"],
        }
    ]


def test_public_payload_metadata_lists_exception_statuses_and_reasons():
    payload = build_public_workforce_payload(
        product(),
        report(
            gate="BLOCK",
            check_statuses={"DQ-C01": "FAIL", "DQ-C11": "NOT_EVALUATED"},
        ),
    )

    assert {
        row["check_id"]: (row["status"], row["reason"])
        for row in payload["accepted_quality_exceptions"]
    } == {
        check_id: (status, reason)
        for check_id, status, reason in (
            (
                "DQ-C01",
                "FAIL",
                public_data.PUBLIC_EXPORT_ACCEPTED_EXCEPTIONS["DQ-C01"],
            ),
            (
                "DQ-C11",
                "NOT_EVALUATED",
                public_data.PUBLIC_EXPORT_ACCEPTED_EXCEPTIONS["DQ-C11"],
            ),
        )
    }
    assert validate_public_workforce_payload(payload) == payload


def test_public_payload_blocks_any_other_failed_check():
    with pytest.raises(PublicDataBlocked, match="DQ-C02 has blocking status FAIL"):
        build_public_workforce_payload(
            product(),
            report(gate="BLOCK", check_statuses={"DQ-C02": "FAIL"}),
        )


def test_public_payload_blocks_error_in_excepted_check():
    with pytest.raises(PublicDataBlocked, match="DQ-C01 has blocking status ERROR"):
        build_public_workforce_payload(
            product(),
            report(gate="BLOCK", check_statuses={"DQ-C01": "ERROR"}),
        )


def test_public_payload_blocks_workforce_metric_mismatch():
    scope = [
        {"metric": "M01", "status": "PASS", "mismatches": 1},
        {"metric": "M02", "status": "PASS", "mismatches": 0},
        {"metric": "M03", "status": "PASS", "mismatches": 0},
    ]
    with pytest.raises(PublicDataBlocked, match="M01 must pass with 0 mismatches"):
        build_public_workforce_payload(product(), report(workforce_scope=scope))


def test_default_reporting_gate_blocks_c01_fail_but_public_exception_is_opt_in():
    class Authority:
        _public_export_exceptions = frozenset()

        def accepts_public_quality_exception(self, check_id, status):
            return check_id in self._public_export_exceptions and status == "FAIL"

    strict_authority = Authority()
    assert not quality_checks_pass(strict_authority, {"DQ-C01": "FAIL"}, ("DQ-C01",))
    assert quality_checks_pass(strict_authority, {"DQ-C01": "PASS"}, ("DQ-C01",))
    public_authority = Authority()
    public_authority._public_export_exceptions = frozenset({"DQ-C01"})
    assert quality_checks_pass(
        public_authority, {"DQ-C01": "FAIL"}, ("DQ-C01",)
    )
    assert not quality_checks_pass(
        public_authority, {"DQ-C01": "ERROR"}, ("DQ-C01",)
    )


def _company_service_for_gate_test(tmp_path, monkeypatch, statuses, exceptions=()):
    generation = "a" * 32
    parent = tmp_path / "remediation"
    generation_dir = parent / generation
    generation_dir.mkdir(parents=True)
    (parent / "owner_token.txt").write_text("t" * 43, encoding="utf-8")
    (generation_dir / "report.json").write_text(
        json.dumps(
            {
                "policy": POLICY,
                "reporting_quality": {
                    "workforce_scope": [{"status": "PASS"}],
                    "checks": [
                        {"check_id": check_id, "status": status}
                        for check_id, status in statuses.items()
                    ],
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("src.company_reporting.verify", lambda *_args: {})
    return CompanyService(
        parent,
        generation,
        owner_token="t" * 43,
        public_export_exceptions=exceptions,
    )


def test_company_service_default_gate_blocks_dq_c01_fail(tmp_path, monkeypatch):
    service = _company_service_for_gate_test(
        tmp_path, monkeypatch, {"DQ-C01": "FAIL"}
    )

    assert not quality_checks_pass(
        service, {"DQ-C01": "FAIL"}, ("DQ-C01",)
    )
    assert not service.accepts_public_quality_exception("DQ-C01", "FAIL")


def test_company_service_public_exception_is_limited_to_dq_c01_fail(
    tmp_path, monkeypatch
):
    service = _company_service_for_gate_test(
        tmp_path,
        monkeypatch,
        {"DQ-C01": "FAIL", "DQ-C02": "FAIL"},
        exceptions=("DQ-C01",),
    )

    assert service.accepts_public_quality_exception("DQ-C01", "FAIL")
    assert not service.accepts_public_quality_exception("DQ-C02", "FAIL")
    assert not service.accepts_public_quality_exception("DQ-C01", "PASS")
    assert not service.accepts_public_quality_exception("DQ-C01", "ERROR")
    assert not quality_checks_pass(
        service, {"DQ-C01": "ERROR"}, ("DQ-C01",)
    )


@pytest.mark.parametrize(
    ("statuses", "exceptions"),
    [
        ({"DQ-C01": "FAIL", "DQ-C02": "FAIL"}, ("DQ-C02",)),
        ({"DQ-C01": "PASS"}, ("DQ-C01",)),
    ],
)
def test_company_service_rejects_misconfigured_public_exceptions(
    tmp_path, monkeypatch, statuses, exceptions
):
    with pytest.raises(Denied, match="INVALID_PUBLIC_QUALITY_EXCEPTION"):
        _company_service_for_gate_test(
            tmp_path, monkeypatch, statuses, exceptions=exceptions
        )


def test_public_payload_rejects_small_groups():
    small_group = product()
    small_group["distributions"]["department_name"] = [
        {"label": "Engineering", "value": 6},
        {"label": "Small group", "value": 4},
    ]
    with pytest.raises(PublicDataBlocked, match="minimum group size"):
        build_public_workforce_payload(small_group, report())


def test_public_page_values_fit_parquet_decimal_scale():
    row = public_data._public_row(
        "attendance_rate",
        "Company",
        value="0.9418600779194832006926176285",
        unit="%",
    )

    assert row["value"] == Decimal("0.941860077919483201")
    assert row["value"].as_tuple().exponent == -18


def test_exporter_does_not_replace_last_published_data_when_gate_blocks(tmp_path):
    parent = tmp_path / "remediation"
    generation = "a" * 32
    generation_dir = parent / generation
    generation_dir.mkdir(parents=True)
    (parent / "latest.json").write_text(json.dumps({"generation": generation}), encoding="utf-8")
    (generation_dir / "report.json").write_text(
        json.dumps(report(gate="BLOCK", check_statuses={"DQ-C02": "FAIL"})),
        encoding="utf-8",
    )
    output = tmp_path / "public_workforce.json"
    output.write_text('{"previous":"valid"}', encoding="utf-8")

    with pytest.raises(PublicDataBlocked, match="DQ-C02 has blocking status FAIL"):
        export_public_workforce(parent=parent, output=output)

    assert output.read_text(encoding="utf-8") == '{"previous":"valid"}'
    assert list(tmp_path.glob(".public_workforce.*.tmp")) == []


def test_exporter_writes_a_small_valid_snapshot_with_scoped_exceptions(monkeypatch, tmp_path):
    parent = tmp_path / "remediation"
    generation = "b" * 32
    generation_dir = parent / generation
    generation_dir.mkdir(parents=True)
    (parent / "latest.json").write_text(json.dumps({"generation": generation}), encoding="utf-8")
    (generation_dir / "report.json").write_text(
        json.dumps(
            report(
                gate="BLOCK",
                check_statuses={"DQ-C01": "FAIL", "DQ-C11": "NOT_EVALUATED"},
            )
        ),
        encoding="utf-8",
    )
    (parent / "owner_token.txt").write_text("private-test-token", encoding="utf-8")

    class ApprovedService:
        def __init__(self, _parent, _generation, *, owner_token):
            assert owner_token == "private-test-token"

        def authenticate(self, token):
            assert token == "private-test-token"
            return object()

        def query(self, _caller, *, catalog_only=False, **_kwargs):
            if catalog_only:
                return {
                    "default_start": date(2026, 8, 1),
                    "default_end": date(2026, 9, 1),
                    "departments": [("approved-group", "Engineering")],
                }
            return product()

    monkeypatch.setattr("src.company_reporting.CompanyService", ApprovedService)
    output = tmp_path / "public_workforce.json"

    result = export_public_workforce(parent=parent, output=output)
    exported = load_public_workforce(result)
    encoded = output.read_bytes()

    assert exported["data_cutoff"] == "2026-09-30"
    assert exported["workforce"]["latest_headcount"] == 10
    assert exported["overall_quality_gate"] == "BLOCK"
    assert [row["check_id"] for row in exported["accepted_quality_exceptions"]] == [
        "DQ-C01",
        "DQ-C11",
    ]
    assert len(exported["workforce"]["months"]) == 2
    assert len(encoded) < MAX_PUBLIC_DATA_BYTES
    assert b"private-test-token" not in encoded
    assert (tmp_path / "public_workforce.parquet").is_file()
    assert (
        output.stat().st_size
        + (tmp_path / "public_workforce.parquet").stat().st_size
        < MAX_PUBLIC_DATA_BYTES
    )
    metadata = json.loads(output.read_text(encoding="utf-8"))
    assert "workforce" not in metadata
    assert metadata["minimum_group_size"] == 5
    assert metadata["data_cutoff"] == "2026-09-30"
    assert metadata["refreshed_at_utc"]
    assert len(metadata["accepted_quality_exceptions"]) == 2


def test_loader_validates_snapshot_and_freshness(tmp_path):
    payload = build_public_workforce_payload(
        product(),
        report(),
        refreshed_at=datetime(2026, 10, 1, 5, tzinfo=timezone.utc),
    )
    path = tmp_path / "public_workforce.json"
    write_snapshot(path, payload)

    assert load_public_workforce(path)["workforce"]["latest_headcount"] == 10
    table = pq.read_table(path.with_suffix(".parquet"))
    assert table.schema.names == ["section", "label", "month", "value"]
    assert table.schema.field("section").type == pa.string()
    assert table.schema.field("label").type == pa.string()
    assert table.schema.field("month").type == pa.date32()
    assert table.schema.field("value").type == pa.int64()
    assert table.num_rows == 2 + len(WORKFORCE_DIMENSIONS)
    assert is_public_snapshot_fresh(
        payload,
        now=datetime(2026, 10, 1, 5, 30, tzinfo=timezone.utc),
    )
    assert not is_public_snapshot_fresh(
        payload,
        now=datetime(2026, 10, 2, 6, tzinfo=timezone.utc),
    )


def test_loader_rejects_tampered_small_group(tmp_path):
    payload = build_public_workforce_payload(product(), report())
    path = tmp_path / "public_workforce.json"
    write_snapshot(path, payload)
    parquet_path = path.with_suffix(".parquet")
    table = pq.read_table(parquet_path)
    rows = table.to_pylist()
    for row in rows:
        if row["section"] == "work_mode":
            row["value"] = 4
    pq.write_table(pa.Table.from_pylist(rows, schema=table.schema), parquet_path)
    metadata = json.loads(path.read_text(encoding="utf-8"))
    metadata["parquet_sha256"] = hashlib.sha256(parquet_path.read_bytes()).hexdigest()
    path.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(PublicDataBlocked, match="minimum group size"):
        load_public_workforce(path)


def test_loader_rejects_cutoff_that_disagrees_with_month(tmp_path):
    payload = build_public_workforce_payload(product(), report())
    path = tmp_path / "public_workforce.json"
    write_snapshot(path, payload)
    metadata = json.loads(path.read_text(encoding="utf-8"))
    metadata["data_cutoff"] = "2026-08-31"
    path.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(ValueError, match="cutoff does not match"):
        load_public_workforce(path)


def test_snapshot_write_failure_preserves_existing_parquet_and_metadata(monkeypatch, tmp_path):
    path = tmp_path / "public_workforce.json"
    original = build_public_workforce_payload(product(), report())
    write_snapshot(path, original)
    original_metadata = path.read_bytes()
    original_parquet = path.with_suffix(".parquet").read_bytes()

    changed_product = product()
    changed_product["headcount"] = 12
    changed_product["monthly"][-1]["headcount"] = 12
    for groups in changed_product["distributions"].values():
        groups[0]["value"] = 12
    changed = build_public_workforce_payload(changed_product, report())
    replace = public_data.os.replace
    failed = False

    def fail_metadata_replace(source, destination):
        nonlocal failed
        if Path(destination) == path and not failed:
            failed = True
            raise OSError("simulated metadata publication failure")
        return replace(source, destination)

    monkeypatch.setattr("src.public_data.os.replace", fail_metadata_replace)
    with pytest.raises(OSError, match="simulated metadata publication failure"):
        write_snapshot(path, changed)

    assert path.read_bytes() == original_metadata
    assert path.with_suffix(".parquet").read_bytes() == original_parquet
    assert load_public_workforce(path)["workforce"]["latest_headcount"] == 10
    assert not list(tmp_path.glob(".*.tmp"))


def test_full_dashboard_export_round_trips_every_approved_page(tmp_path):
    refreshed = datetime.now(timezone.utc)
    payload = full_dashboard_payload(refreshed)
    assert set(payload["page_rows"]) == set(PUBLIC_PAGE_IDS)
    assert payload["data_cutoff"] == "2026-09-30"
    assert {row["check_id"] for row in payload["accepted_quality_exceptions"]} == {
        "DQ-C01",
        "DQ-C11",
    }

    path = tmp_path / "public_workforce.json"
    _write_public_dashboard_snapshot(path, payload)
    loaded = load_public_dashboard(path)
    metadata = json.loads(path.read_text(encoding="utf-8"))
    assert loaded["data_cutoff"] == "2026-09-30"
    assert loaded["refreshed_at_utc"] == refreshed.isoformat()
    assert set(metadata["public_page_tables"]) == set(PUBLIC_PAGE_IDS)

    forbidden = {"employee_id", "salary", "invoice_id", "bill_id"}
    for page in PUBLIC_PAGE_IDS:
        filename = (
            "public_workforce.parquet"
            if page == "workforce"
            else f"public_{page}.parquet"
        )
        table = pq.read_table(path.parent / filename)
        assert not forbidden.intersection(name.casefold() for name in table.schema.names)
        info = metadata["public_page_tables"][page]
        assert info["row_count"] == table.num_rows
        assert info["sha256"]
        assert table.num_rows > 0

    assert any(
        row["section"] == "top_vendor_total" and row["label"] == "Example Vendor"
        for row in loaded["pages"]["profit_loss"]
    )
    assert not any(
        row["section"] == "client_id"
        for row in loaded["pages"]["receivables"]
    )
    assert all(
        row["group_size"] is None or row["group_size"] == 0 or row["group_size"] >= 5
        for page in PUBLIC_PAGE_IDS
        for row in loaded["pages"].get(page, [])
    )
    assert all(
        row["label"] != "Small group"
        for page in PUBLIC_PAGE_IDS
        for row in loaded["pages"].get(page, [])
    )


def test_complementary_suppression_withholds_linked_published_totals():
    linked = "attrition-period-2026-09"
    tables = {
        "page-a": [
            public_data._public_row(
                "known_group",
                "Published group",
                value=6,
                group_size=6,
                required_minimum=5,
                suppression_group=linked,
            ),
            public_data._public_row(
                "small_group",
                "Small group",
                value=4,
                group_size=4,
                required_minimum=5,
                suppression_group=linked,
            ),
            public_data._public_row(
                "independent",
                "Safe group",
                value=10,
                group_size=10,
                required_minimum=5,
                suppression_group="independent-period",
            ),
        ],
        "page-b": [
            public_data._public_row(
                "published_total",
                "Period total",
                value=10,
                group_size=10,
                required_minimum=5,
                suppression_group=linked,
            )
        ],
    }

    result = public_data.suppress_complementary_groups(tables)

    assert [row["section"] for row in result["page-a"]] == ["independent"]
    assert result["page-b"] == []


def create_test_package(tmp_path):
    repo = tmp_path / "repo"
    source_root = Path(__file__).resolve().parents[1]
    for relative in PACKAGE_FILES:
        if relative.parts[0] == "public_data":
            continue
        path = repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_root / relative, path)
    config = repo / "public_app" / ".streamlit" / "config.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_root / "public_app" / ".streamlit" / "config.toml", config)
    private = repo / "03_Data" / "csv" / "fact_payroll.csv"
    private.parent.mkdir(parents=True, exist_ok=True)
    private.write_text("private fixture", encoding="utf-8")
    _write_public_dashboard_snapshot(
        repo / "public_data" / "public_workforce.json",
        full_dashboard_payload(),
    )
    output = tmp_path / "deployment"

    package_public_dashboard(output, repo_root=repo)
    return output


def test_deployment_package_contains_only_allowlisted_public_files(tmp_path):
    output = create_test_package(tmp_path)
    actual_files = {
        path.relative_to(output)
        for path in output.rglob("*")
        if path.is_file()
    }
    assert actual_files == PACKAGE_OUTPUT_FILES
    assert not (output / "03_Data").exists()
    assert (output / "public_app" / "content" / "api_guide.md").is_file()
    assert (output / "public_app" / "content" / "deployment_steps.md").is_file()
    assert load_public_workforce(output / "public_data" / "public_workforce.json")["workforce"]["latest_headcount"] == 10


def test_deployment_package_contains_no_token_like_strings(tmp_path):
    output = create_test_package(tmp_path)
    markers = ("ghp_", "github_pat_", "akia", "password", "secret =")
    for path in output.rglob("*"):
        if path.is_file():
            contents = path.read_bytes().decode("utf-8", errors="ignore").casefold()
            assert not any(marker in contents for marker in markers), f"Token-like string found in {path}"


def test_sanitized_package_runs_from_package_root_without_repo_pythonpath(tmp_path):
    package = create_test_package(tmp_path)
    probe = textwrap.dedent(
        """
        from pathlib import Path
        import sys

        package_root = Path.cwd().resolve()
        script_directory = package_root / "public_app"
        site_paths = [
            entry
            for entry in sys.path
            if entry and Path(entry).resolve() != package_root
        ]
        sys.path[:] = [str(script_directory), *site_paths]
        assert all(
            Path(entry).resolve() != package_root
            for entry in sys.path
            if entry
        )

        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file(str(script_directory / "app.py")).run()
        assert not app.exception, app.exception
        assert not any("headcount" in metric.label.casefold() for metric in app.metric)
        app.switch_page("pages/breakdowns.py").run()
        assert not app.exception
        assert app.metric[0].value == "10"
        app.switch_page("pages/home.py").run()
        private_modules = (
            "duckdb",
            "pandas",
            "src.company_reporting",
            "src.attendance_reporting",
            "src.attrition_reporting",
            "src.productivity_reporting",
            "src.payroll_reporting",
            "src.budget_reporting",
            "src.profit_loss_reporting",
            "src.receivables_reporting",
            "src.cross_department_reporting",
            "src.ai_signals_reporting",
            "src.scorecard_reporting",
            "src.reporting_remediation",
            "src.budget_warehouse",
            "src.report_builder",
        )
        page_routes = (
            "pages/breakdowns.py",
            "pages/definitions.py",
            "pages/attendance.py",
            "pages/attrition.py",
            "pages/productivity.py",
            "pages/payroll.py",
            "pages/budget.py",
            "pages/profit_loss.py",
            "pages/receivables.py",
            "pages/cross_department.py",
            "pages/ai_signals.py",
            "pages/scorecard.py",
            "pages/about.py",
            "pages/lineage_api.py",
        )
        for route in page_routes:
            app.switch_page(route).run()
            assert not app.exception, (route, app.exception)
            loaded_forbidden = [
                name
                for name in private_modules
                if any(
                    module == name or module.startswith(name + ".")
                    for module in sys.modules
                )
            ]
            assert not loaded_forbidden, (route, loaded_forbidden)
        print("All 15 pages loaded with no private reporting modules.")
        """
    )
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PULSEIQ_PUBLIC_DATA_PATH", None)
    result = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=package,
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
    assert "All 15 pages loaded" in result.stdout


def test_deployment_package_refuses_existing_destination(tmp_path):
    output = tmp_path / "deployment"
    output.mkdir()
    marker = output / "keep.txt"
    marker.write_text("existing work", encoding="utf-8")

    with pytest.raises(FileExistsError, match="already exists"):
        package_public_dashboard(output, repo_root=tmp_path)

    assert marker.read_text(encoding="utf-8") == "existing work"
