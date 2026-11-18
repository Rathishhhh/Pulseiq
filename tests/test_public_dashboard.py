from datetime import datetime, timedelta, timezone
from pathlib import Path

from streamlit.testing.v1 import AppTest

from public_app.shared import _data_path, headcount_finding
from test_public_data import full_dashboard_payload
from src.package_public_dashboard import _PAGE_SOURCE_FILES
from src.public_data import (
    PublicDataBlocked,
    _write_public_dashboard_snapshot,
)


def approved_payload(refreshed_at):
    return full_dashboard_payload(refreshed_at)


def test_headcount_finding_disambiguates_same_month_across_years():
    finding = headcount_finding([
        {"month": "2025-09-01", "headcount": 394},
        {"month": "2026-09-01", "headcount": 441},
    ])

    assert finding == (
        "Headcount grew from 394 to 441 between September 2025 and September 2026."
    )


def test_default_public_snapshot_path_uses_repository_public_data(monkeypatch):
    monkeypatch.delenv("PULSEIQ_PUBLIC_DATA_PATH", raising=False)

    assert _data_path() == Path(__file__).resolve().parents[1] / "public_data" / "public_workforce.json"


def test_public_app_starts_without_data_and_shows_actionable_message(monkeypatch, tmp_path):
    missing = tmp_path / "missing.json"
    monkeypatch.setenv("PULSEIQ_PUBLIC_DATA_PATH", str(missing))

    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "public_app" / "app.py").run()

    assert not app.exception
    assert any("Approved public workforce data is not available" in item.value for item in app.error)


def test_public_app_handles_rejected_snapshot_without_showing_values(monkeypatch, tmp_path):
    monkeypatch.setenv("PULSEIQ_PUBLIC_DATA_PATH", str(tmp_path / "rejected.json"))

    def reject_snapshot(_path, **_kwargs):
        raise PublicDataBlocked("a workforce group is below the privacy minimum")

    monkeypatch.setattr("public_app.shared.load_public_dashboard", reject_snapshot)
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "public_app" / "app.py").run()

    assert not app.exception
    assert not app.metric
    assert any("Approved public workforce data is not available" in item.value for item in app.error)


def test_public_app_makes_headcount_easy_to_find(monkeypatch, tmp_path):
    path = tmp_path / "public_workforce.json"
    _write_public_dashboard_snapshot(
        path,
        approved_payload(datetime.now(timezone.utc)),
    )
    monkeypatch.setenv("PULSEIQ_PUBLIC_DATA_PATH", str(path))

    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "public_app" / "app.py").run()

    assert not app.exception
    assert any("Data cutoff: 2026-09-30" in item.value for item in app.caption)
    assert not any("headcount" in item.label.casefold() for item in app.metric)
    app.switch_page("pages/breakdowns.py").run()
    assert app.metric[0].label.endswith("September 2026")
    assert app.metric[0].value == "10"
    app.switch_page("pages/home.py").run()
    app.switch_page("pages/about.py").run()
    assert not app.exception
    assert any(item.value.startswith("About this data:") for item in app.title)
    assert any("What is not published" in item.value for item in app.subheader)


def test_public_app_breakdowns_page_has_dimension_and_group_filters(monkeypatch, tmp_path):
    path = tmp_path / "public_workforce.json"
    _write_public_dashboard_snapshot(path, approved_payload(datetime.now(timezone.utc)))
    monkeypatch.setenv("PULSEIQ_PUBLIC_DATA_PATH", str(path))

    app = (
        AppTest.from_file(Path(__file__).resolve().parents[1] / "public_app" / "app.py")
        .run()
        .switch_page("pages/breakdowns.py")
        .run()
    )

    assert not app.exception
    assert any(item.label == "Breakdown" for item in app.selectbox)
    assert any(item.label == "Show groups" for item in app.multiselect)


def test_departmental_pages_have_department_and_month_filters(monkeypatch, tmp_path):
    path = tmp_path / "public_workforce.json"
    _write_public_dashboard_snapshot(path, approved_payload(datetime.now(timezone.utc)))
    monkeypatch.setenv("PULSEIQ_PUBLIC_DATA_PATH", str(path))

    app = (
        AppTest.from_file(Path(__file__).resolve().parents[1] / "public_app" / "app.py")
        .run()
        .switch_page("pages/budget.py")
        .run()
    )

    assert any(item.label == "Reporting month" for item in app.selectbox)
    assert any(item.label == "Departments" for item in app.multiselect)


def test_public_app_discloses_accepted_company_wide_exceptions(monkeypatch, tmp_path):
    refreshed = datetime.now(timezone.utc)
    payload = approved_payload(refreshed)
    path = tmp_path / "public_workforce.json"
    _write_public_dashboard_snapshot(path, payload)
    monkeypatch.setenv("PULSEIQ_PUBLIC_DATA_PATH", str(path))

    app = (
        AppTest.from_file(Path(__file__).resolve().parents[1] / "public_app" / "app.py")
        .run()
        .switch_page("pages/about.py")
        .run()
    )

    assert not app.exception
    assert any(
        "DQ-C01" in item.value and "FAIL" in item.value
        for item in app.markdown
    )
    assert any("company-wide gate remains visible" in item.value for item in app.caption)


def test_public_app_warns_about_stale_snapshot_but_keeps_values_visible(monkeypatch, tmp_path):
    stale = datetime.now(timezone.utc) - timedelta(days=2)
    path = tmp_path / "public_workforce.json"
    _write_public_dashboard_snapshot(path, approved_payload(stale))
    monkeypatch.setenv("PULSEIQ_PUBLIC_DATA_PATH", str(path))

    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "public_app" / "app.py").run()

    assert not app.exception
    assert app.metric
    assert any(
        "Stale data" in item.value and "48.0 hours ago" in item.value
        for item in app.warning
    )
    assert any("Data cutoff: 2026-09-30" in item.value for item in app.caption)


def test_every_public_page_loads_and_displays_the_data_cutoff(monkeypatch, tmp_path):
    path = tmp_path / "public_workforce.json"
    _write_public_dashboard_snapshot(path, approved_payload(datetime.now(timezone.utc)))
    monkeypatch.setenv("PULSEIQ_PUBLIC_DATA_PATH", str(path))
    app_file = Path(__file__).resolve().parents[1] / "public_app" / "app.py"
    app = AppTest.from_file(app_file).run()
    page_routes = (
        "pages/home.py",
        "pages/explorer.py",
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
    )

    for route in page_routes:
        app.switch_page(route).run()
        assert not app.exception, (route, app.exception)
        if route == "pages/home.py":
            assert any(item.value == "PulseIQ Analytics" for item in app.title)
        elif route == "pages/explorer.py":
            assert any(item.value == "KPI explorer" for item in app.title)
        else:
            assert any(
                any(character.isdigit() for character in item.value)
                for item in app.title
            ), route
        assert any(
            "Data cutoff: 2026-09-30" in item.value
            for item in app.caption
        ), route


def test_dq_c01_disclosure_appears_on_finance_and_scorecard_pages(monkeypatch, tmp_path):
    path = tmp_path / "public_workforce.json"
    _write_public_dashboard_snapshot(path, approved_payload(datetime.now(timezone.utc)))
    monkeypatch.setenv("PULSEIQ_PUBLIC_DATA_PATH", str(path))
    app = AppTest.from_file(
        Path(__file__).resolve().parents[1] / "public_app" / "app.py"
    ).run()

    for route in (
        "pages/payroll.py",
        "pages/budget.py",
        "pages/profit_loss.py",
        "pages/cross_department.py",
        "pages/scorecard.py",
        "pages/about.py",
    ):
        app.switch_page(route).run()
        assert not app.exception, (route, app.exception)
        assert any(
            "INR 18,450" in item.value and "reconciled" in item.value
            for item in app.info
        ), route


def test_ai_and_attrition_pages_disclose_restrictions(monkeypatch, tmp_path):
    path = tmp_path / "public_workforce.json"
    _write_public_dashboard_snapshot(path, approved_payload(datetime.now(timezone.utc)))
    monkeypatch.setenv("PULSEIQ_PUBLIC_DATA_PATH", str(path))
    app = AppTest.from_file(
        Path(__file__).resolve().parents[1] / "public_app" / "app.py"
    ).run()

    app.switch_page("pages/ai_signals.py").run()
    assert not app.exception
    assert any("AI-generated, for human review" in item.value for item in app.info)
    assert any(
        "DQ-C11) is NOT_EVALUATED" in item.value
        and "430 rows were quarantined" in item.value
        and "Forecast error is unavailable until actuals exist." in item.value
        for item in app.warning
    )

    app.switch_page("pages/attrition.py").run()
    assert not app.exception
    assert any(
        "Predicted-risk data is not published because the attrition-risk feed "
        "failed validation (DQ-C11 NOT_EVALUATED)."
        in item.value
        for item in app.markdown
    )


def test_public_pages_do_not_import_duckdb_or_reference_raw_tables():
    root = Path(__file__).resolve().parents[1]
    forbidden = (
        "import duckdb",
        "from duckdb",
        "reporting_metrics.pq05_members",
        "reporting.fact_payroll",
        "reporting.fact_ledger",
        "reporting.fact_expense",
        "reporting.fact_attrition_risk",
        "pq12_invoice",
    )
    for relative in _PAGE_SOURCE_FILES:
        contents = (root / relative).read_text(encoding="utf-8").casefold()
        assert not any(token in contents for token in forbidden), relative
