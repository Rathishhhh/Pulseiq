from datetime import datetime, timezone
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from public_app.explorer_policy import (
    DEPARTMENT_NAMES,
    HIDDEN_GROUP_MESSAGE,
    METRICS,
    METRICS_BY_ID,
    ROLES,
    TEAM_TO_DEPARTMENT,
    allowed_metric_ids,
    company_total_is_unsafe,
    metric_rows,
    role_filter_rows,
    row_is_hidden,
    split_safe_rows,
)
from src.public_data import _write_public_dashboard_snapshot, load_public_dashboard
from test_public_data import full_dashboard_payload


ROOT = Path(__file__).resolve().parents[1]


def _row(label="Tiny", value=123456, group_size=1, minimum=5, **extra):
    return {
        "label": label,
        "value": value,
        "group_size": group_size,
        "required_minimum": minimum,
        "section": "test",
        "month": "2026-09-01",
        "_dimension": "Department",
        **extra,
    }


@pytest.mark.parametrize("size", [0, 1, 2, None])
def test_small_and_missing_groups_are_hidden(size):
    assert row_is_hidden(_row(group_size=size), 5)


def test_hidden_values_never_enter_visible_rows():
    visible, hidden = split_safe_rows([_row(), _row("Safe", 9, 5)], 5)
    assert [row["label"] for row in visible] == ["Safe"]
    assert hidden == [_row()]


def test_every_metric_is_a_public_source_allowlist():
    assert len(METRICS) == 14
    assert all(metric["sources"] for metric in METRICS)
    assert not {"M07", "M08", "M09", "M15"} & set(METRICS_BY_ID)
    assert "OVERTIME_HOURS" not in METRICS_BY_ID
    assert all(not any("employee" in field or "salary" in field for field in metric) for metric in METRICS)


@pytest.mark.parametrize("role", ROLES)
def test_role_metric_allowlists(role):
    allowed = allowed_metric_ids(role)
    assert allowed
    if role in {"MANAGER", "EXECUTIVE"}:
        assert all(not METRICS_BY_ID[item]["pay"] for item in allowed)
    else:
        assert set(allowed) == set(METRICS_BY_ID)


@pytest.mark.parametrize("role", ["MANAGER", "EXECUTIVE"])
def test_pay_rows_are_removed_before_rendering(role):
    row = _row("Payroll gross", 999999, 20, 5)
    row["_dimension"] = "Department"
    assert role_filter_rows([row], role, "GROSS_PAY", "Engineering") == []


def test_manager_is_limited_to_assigned_department_and_team():
    rows = [
        _row("Engineering", 12, 12, 5),
        _row("Sales", 14, 14, 5),
        _row("DevOps & Reliability / Sprint 1", 8, 8, 5, _dimension="Team"),
        _row("Sales Enablement / Sprint 1", 7, 7, 5, _dimension="Team"),
    ]
    assert [r["label"] for r in role_filter_rows(rows, "MANAGER", "HEADCOUNT", "Engineering")] == ["Engineering"]
    teams = role_filter_rows(rows, "MANAGER", "TEAM_VELOCITY", "Engineering")
    assert [r["label"] for r in teams] == [
        "Engineering",
        "DevOps & Reliability / Sprint 1",
    ]


def test_additive_company_total_hides_small_complementary_gap():
    company = _row("Company", 20, None, 5)
    company["_dimension"] = "Company"
    groups = [_row("Engineering", 10, 10), _row("Sales", 8, 8)]
    assert company_total_is_unsafe("EXITS", [company, *groups], "2026-09-01")
    assert not company_total_is_unsafe("EXITS", [company, _row("Engineering", 10, 10), _row("Sales", 5, 5)], "2026-09-01")


def test_zero_and_subminimum_published_rows_are_never_exposed():
    rows = [_row("zero", 0, 0), _row("small", 1, 2)]
    assert split_safe_rows(rows, 5) == ([], rows)


def test_team_map_contains_only_known_public_team_labels():
    assert len(TEAM_TO_DEPARTMENT) == 16
    assert set(TEAM_TO_DEPARTMENT.values()) <= set(DEPARTMENT_NAMES)


def test_all_metric_sources_resolve_without_reaggregation(monkeypatch, tmp_path):
    path = tmp_path / "public_workforce.json"
    _write_public_dashboard_snapshot(path, full_dashboard_payload(datetime.now(timezone.utc)))
    monkeypatch.setenv("PULSEIQ_PUBLIC_DATA_PATH", str(path))
    snapshot = load_public_dashboard(path)
    for metric in METRICS:
        rows = metric_rows(snapshot, metric["id"])
        assert isinstance(rows, list)
        assert all("value" in row for row in rows)


def test_explorer_page_smoke(monkeypatch, tmp_path):
    path = tmp_path / "public_workforce.json"
    _write_public_dashboard_snapshot(path, full_dashboard_payload(datetime.now(timezone.utc)))
    monkeypatch.setenv("PULSEIQ_PUBLIC_DATA_PATH", str(path))
    app = AppTest.from_file(ROOT / "public_app" / "app.py").run()
    app.switch_page("pages/explorer.py").run()
    assert not app.exception
    assert any(item.label == "Reporting month" for item in app.selectbox)


def test_invalid_role_and_forced_pay_metric_fail_closed():
    assert role_filter_rows([_row("Company", 500, None)], "UNKNOWN", "GROSS_PAY") == []
    assert role_filter_rows([_row("Company", 500, None)], "EXECUTIVE", "GROSS_PAY") == []
    assert "GROSS_PAY" not in allowed_metric_ids("EXECUTIVE")


def test_unknown_team_mapping_cannot_expand_manager_scope():
    row = _row("Unmapped team / Sprint 1", 7, 7, 5, _dimension="Team")
    assert role_filter_rows([row], "MANAGER", "TEAM_VELOCITY", "Engineering") == []
