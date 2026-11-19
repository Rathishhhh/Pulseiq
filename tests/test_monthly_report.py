from datetime import date
import json

import pytest
import duckdb
from openpyxl import load_workbook

from src import monthly_report
from src.metric_governance import Denied
from test_report_adapter import minimal_outputs


def outputs_for_month(month):
    outputs = minimal_outputs()
    outputs["Workforce"].update(start=month, end=month, provenance={"generation": "other-generation"})
    outputs["Payroll"].update(start=month, end=month)
    outputs["Budget"].update(start=month, end=month)
    outputs["Receivables"].update(start=month, end=month)
    outputs["Profit and Loss"].update(selected_month=month)
    return outputs


def test_default_fixture_path_is_repository_relative():
    expected = monthly_report.ROOT / "data" / "logs" / "pq16_candidate" / "service_outputs_2026-09.pkl"
    assert monthly_report.DEFAULT_FIXTURE == expected
    assert not monthly_report.DEFAULT_FIXTURE.is_absolute() or monthly_report.DEFAULT_FIXTURE.is_relative_to(monthly_report.ROOT)


def test_clean_install_initializes_empty_privacy_ledger(tmp_path):
    parent = tmp_path / "remediation"
    parent.mkdir()
    (parent / "host_key.bin").write_bytes(b"k" * 32)
    with duckdb.connect(str(parent / "privacy_ledger.duckdb")) as ledger:
        monthly_report._prepare_privacy_ledger(parent, ledger)
        names = {row[0] for row in ledger.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
        ).fetchall()}
        assert {"disclosures", "pq06_quantitative_atoms", "pq06_quantitative_reproofs", "pq06_leave_partitions"} <= names
        from src.reporting_integrity import check_ledger
        check_ledger(parent, ledger)


def test_incomplete_existing_privacy_ledger_is_not_reinitialized(tmp_path):
    parent = tmp_path / "remediation"
    parent.mkdir()
    (parent / "host_key.bin").write_bytes(b"k" * 32)
    receipt = parent / "privacy_receipt.json"
    receipt.write_text("preserve existing receipt", encoding="utf-8")
    with duckdb.connect(str(parent / "privacy_ledger.duckdb")) as ledger:
        ledger.execute("CREATE TABLE existing_history(value INTEGER)")
        with pytest.raises(RuntimeError, match="ledger is incomplete"):
            monthly_report._prepare_privacy_ledger(parent, ledger)
        names = {row[0] for row in ledger.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
        ).fetchall()}
        assert "disclosures" not in names
        assert receipt.read_text(encoding="utf-8") == "preserve existing receipt"


def test_latest_generation_context_reports_selected_and_latest_status(monkeypatch, tmp_path):
    parent = tmp_path / "data" / "remediation"
    latest = "0aee55ac9cac47c1b3ad0e06fd34f970"
    generation = parent / latest
    generation.mkdir(parents=True)
    (parent / "latest.json").write_text('{"generation":"' + latest + '"}', encoding="utf-8")
    report = {
        "generation": latest,
        "reporting_quality": {
            "gate": "BLOCK",
            "counts": {"PASS": 12, "FAIL": 1, "ERROR": 0, "NOT_EVALUATED": 1},
            "checks": [{"check_id": "DQ-C01", "status": "FAIL", "evidence": [
                {"record_id": "2026-06", "difference": "-18450.00", "affected_rows": 452}
            ]}],
        },
    }
    (generation / "report.json").write_text(json.dumps(report), encoding="utf-8")
    monkeypatch.setattr(monthly_report, "ROOT", tmp_path)
    import src.reporting_integrity as integrity
    monkeypatch.setattr(integrity, "verify", lambda *_args: {"database": "verified"})

    context = monthly_report._latest_generation_context("508b105518df49aa837a0bf9d593ee1c")

    assert context["latest_generation"] == latest
    assert context["latest_quality_gate"] == "BLOCK"
    assert context["latest_quality_counts"] == "12 PASS / 1 FAIL / 0 ERROR / 1 NOT_EVALUATED"
    assert "508b105518df49aa837a0bf9d593ee1c is historical" in context["generation_context"]
    assert "2026-06" in context["latest_quality_exception"]
    assert "-18450.00" in context["latest_quality_exception"]


@pytest.mark.parametrize("value", ["2026-13", "2026-00", "26-09", "2026-9", "2026-09-01"])
def test_parse_month_rejects_invalid_values(value):
    with pytest.raises(Exception, match="YYYY-MM"):
        monthly_report.parse_month(value)


def test_fixture_is_never_relabelled_for_another_month(tmp_path):
    fixture = tmp_path / "fixture.pkl"
    fixture.write_bytes(b"not used")
    with pytest.raises(ValueError, match="valid only for 2026-09"):
        monthly_report._load_september_fixture(date(2026, 10, 1), fixture)


def test_missing_and_invalid_fixture_errors_are_clear(tmp_path):
    missing = tmp_path / "missing.pkl"
    with pytest.raises(FileNotFoundError, match="fixture not found"):
        monthly_report._load_september_fixture(date(2026, 9, 1), missing)
    invalid = tmp_path / "invalid.pkl"
    invalid.write_bytes(b"not a pickle")
    # I keep integrity verification ahead of pickle loading. This pinned
    # generation predates the current company-reporting code hash.
    with pytest.raises(Denied, match="REPORTING_ARTIFACT_CHANGED"):
        monthly_report._load_september_fixture(date(2026, 9, 1), invalid)


def test_output_bundle_must_match_requested_period():
    outputs = minimal_outputs()
    outputs["Workforce"].update(start=date(2026, 9, 1), end=date(2026, 9, 1))
    outputs["Payroll"].update(start=date(2026, 9, 1), end=date(2026, 9, 1))
    outputs["Budget"].update(start=date(2026, 9, 1), end=date(2026, 9, 1))
    outputs["Receivables"].update(start=date(2026, 9, 1), end=date(2026, 9, 1))
    outputs["Profit and Loss"].update(selected_month=date(2026, 9, 1))
    with pytest.raises(ValueError, match="does not match"):
        monthly_report._validate_outputs(outputs, date(2026, 10, 1))


def test_output_bundle_rejects_incomplete_service_schema():
    outputs = outputs_for_month(date(2026, 9, 1))
    outputs["Payroll"].pop("totals")
    with pytest.raises(ValueError, match="Payroll output is missing required fields: totals"):
        monthly_report._validate_outputs(outputs, date(2026, 9, 1))


def test_profit_and_loss_period_cannot_be_relabelled():
    outputs = minimal_outputs()
    month = date(2026, 9, 1)
    outputs["Workforce"].update(start=month, end=month)
    outputs["Payroll"].update(start=month, end=month)
    outputs["Budget"].update(start=month, end=month)
    outputs["Receivables"].update(start=month, end=month)
    outputs["Profit and Loss"].update(selected_month=date(2026, 8, 1))
    with pytest.raises(ValueError, match="Profit and Loss output period"):
        monthly_report._validate_outputs(outputs, month)


def test_unavailable_period_error_names_affected_services_and_coverage():
    error = monthly_report._coverage_error(
        date(2026, 10, 1),
        {"Payroll": [date(2026, 8, 1), date(2026, 9, 1)], "Profit and Loss": []},
    )
    assert "2026-10 is unavailable in Payroll, Profit and Loss" in error
    assert "Payroll covers 2 months (2026-08 through 2026-09)" in error
    assert "Profit and Loss has no available months" in error


def test_unavailable_period_fails_without_creating_output(monkeypatch, tmp_path):
    month = date(2026, 10, 1)
    def unavailable(requested_month, _generation):
        raise ValueError(monthly_report._coverage_error(requested_month, {
            "Workforce": [date(2026, 9, 1)], "Payroll": [date(2026, 9, 1)],
            "Budget": [date(2026, 9, 1)], "Profit and Loss": [date(2026, 9, 1)],
            "Receivables": [date(2026, 9, 1)],
        }))
    monkeypatch.setattr(monthly_report, "_query_services", unavailable)
    output = tmp_path / "october.xlsx"
    with pytest.raises(ValueError, match="2026-10 is unavailable in Workforce, Payroll, Budget, Profit and Loss, Receivables"):
        monthly_report.generate(month, output, fixture_path=None)
    assert not output.exists()


def test_generate_creates_report_and_preserves_governance(monkeypatch, tmp_path):
    month = date(2026, 9, 1)
    outputs = outputs_for_month(month)
    monkeypatch.setattr(monthly_report, "_query_services", lambda *_args: outputs)
    monkeypatch.setattr(monthly_report, "_latest_generation_context", lambda _generation: {
        "latest_generation": "latest-generation",
        "latest_quality_gate": "BLOCK",
        "latest_quality_counts": "12 PASS / 1 FAIL / 0 ERROR / 1 NOT_EVALUATED",
        "latest_quality_exception": "DQ-C01 FAIL: 2026-06 difference -18450.00, 452 affected rows",
        "generation_context": "Generation used other-generation is historical; current latest generation latest-generation with gate BLOCK.",
    })
    output = tmp_path / "report.xlsx"
    monthly_report.generate(month, output, fixture_path=None)
    workbook = load_workbook(output, data_only=True)
    assert workbook["Executive Summary"]["B6"].value == "BLOCK"
    quality_rows = {workbook["Data Quality"].cell(row, 1).value: workbook["Data Quality"].cell(row, 2).value
                    for row in range(3, workbook["Data Quality"].max_row + 1)}
    assert quality_rows["Certification"] == "Owner preview; not production certified"
    assert quality_rows["Reporting generation used"] == "other-generation"
    assert quality_rows["Current latest generation"] == "latest-generation"
    assert "12 PASS / 1 FAIL" in quality_rows["Latest-generation quality"]
    assert "-18450.00" in quality_rows["Latest-generation exception"]
    workforce = list(workbook["Workforce"].values)
    assert ("Hires", "Privacy Suppressed") in workforce
    metadata_rows = {workbook["Metadata"].cell(row, 1).value: workbook["Metadata"].cell(row, 2).value
                     for row in range(1, workbook["Metadata"].max_row + 1)}
    assert metadata_rows["service_cutoffs"].startswith("Payroll period cutoff:")
    workbook.close()
    with pytest.raises(FileExistsError, match="already exists"):
        monthly_report.generate(month, output, fixture_path=None)


def test_explicit_other_generation_does_not_use_september_fixture(monkeypatch, tmp_path):
    month = date(2026, 9, 1)
    fixture = tmp_path / "host-fixture.pkl"
    fixture.write_bytes(b"fixture exists")
    output = tmp_path / "other-generation.xlsx"
    outputs = outputs_for_month(month)
    queried = []
    monkeypatch.setattr(monthly_report, "_query_services", lambda m, g: queried.append((m, g)) or outputs)
    monkeypatch.setattr(
        monthly_report,
        "_load_september_fixture",
        lambda *_args: pytest.fail("explicit different generation must bypass the fixture"),
    )
    monthly_report.generate(month, output, generation="other-generation", fixture_path=fixture)
    assert queried == [(month, "other-generation")]
