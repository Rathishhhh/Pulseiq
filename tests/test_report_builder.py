from datetime import date

import pytest
from openpyxl import load_workbook

from src import report_builder
from src.report_builder import EXPECTED_SHEETS, REPORT_SECTIONS, build_monthly_workbook


def sample_sections():
    result = {}
    for name in REPORT_SECTIONS:
        result[name] = {
            "status": "AVAILABLE",
            "notes": "Governed service output",
            "headers": ["Month", "Value"],
            "rows": [["2026-10", 12]],
            "chart": {"kind": "line", "title": f"{name} trend", "category": "Month", "series": ["Value"]},
        }
    return result


def sample_metadata():
    return {"data_cutoff": "2026-10-31", "overall_status": "VALIDATED", "generation": "test-generation"}


def test_creates_expected_workbook_sheets(tmp_path):
    output = build_monthly_workbook(tmp_path / "monthly_report.xlsx",
        reporting_month=date(2026, 10, 1), sections=sample_sections(), metadata=sample_metadata())
    workbook = load_workbook(output)
    assert workbook.sheetnames == EXPECTED_SHEETS
    workbook.close()


def test_includes_table_chart_and_reporting_dates(tmp_path):
    output = tmp_path / "monthly_report.xlsx"
    build_monthly_workbook(output, reporting_month=date(2026, 10, 1),
                           sections=sample_sections(), metadata=sample_metadata())
    workbook = load_workbook(output)
    assert len(workbook["Workforce"].tables) == 1
    assert len(workbook["Workforce"]._charts) == 1
    summary = workbook["Executive Summary"]
    assert summary["B2"].value == "October 2026"
    assert summary["B3"].value == "2026-10-01 to 2026-10-31"
    assert summary["B4"].value == "2026-10-31"
    assert summary.freeze_panes == "A20"
    workbook.close()


def test_charts_in_separate_blocks_do_not_overlap(tmp_path):
    sections = sample_sections()
    chart = {"kind": "bar", "title": "Block chart", "category": "Month", "series": ["Value"]}
    sections["Workforce"] = {
        "status": "AVAILABLE",
        "notes": "Governed service output",
        "blocks": [
            {"title": f"Block {index}", "headers": ["Month", "Value"],
             "rows": [[f"2026-0{index}", index]], "chart": chart}
            for index in range(1, 4)
        ],
    }
    output = tmp_path / "non-overlapping-charts.xlsx"
    build_monthly_workbook(output, reporting_month=date(2026, 10, 1),
                           sections=sections, metadata=sample_metadata())
    workbook = load_workbook(output)
    workforce = workbook["Workforce"]
    chart_rows = sorted(chart.anchor._from.row for chart in workforce._charts)
    minimum_rows = 16
    assert len(chart_rows) == 3
    assert all(right - left >= minimum_rows for left, right in zip(chart_rows, chart_rows[1:]))
    workbook.close()


def test_executive_summary_has_readable_kpi_cards_and_wrapped_sections(tmp_path):
    metadata = sample_metadata() | {
        "overall_status": "BLOCK",
        "executive_kpis": [
            {"label": f"KPI {i}", "value": i * 100, "number_format": "#,##0", "note": "Governed output"}
            for i in range(1, 5)
        ],
        "executive_takeaways": ["Governance remains BLOCK; source limitations are retained."],
    }
    output = build_monthly_workbook(tmp_path / "summary.xlsx", reporting_month=date(2026, 9, 1),
                                    sections=sample_sections(), metadata=metadata)
    workbook = load_workbook(output)
    summary = workbook["Executive Summary"]
    assert summary["A9"].value == "KPI 1"
    assert summary["A10"].value == 100
    assert summary["A13"].value == "Key reporting notes"
    assert summary["A14"].value.startswith("Governance remains BLOCK")
    assert summary["A19"].value == "Report section"
    assert summary["C20"].alignment.wrap_text is True
    assert summary.page_setup.fitToWidth == 1
    workforce = workbook["Workforce"]
    assert workforce.page_setup.orientation == "landscape"
    assert workforce.page_setup.fitToWidth == 1
    assert workforce.page_setup.fitToHeight == 0
    assert workforce.sheet_properties.pageSetUpPr.fitToPage is True
    assert str(workforce.print_area).endswith(f"$A$1:$R${workforce.max_row}")
    workbook.close()


def test_data_quality_sheet_includes_check_results_and_exceptions(tmp_path):
    checks = [
        {"check_id": "DQ-C11", "status": "NOT_EVALUATED", "severity": "Warning",
         "violation_count": 0, "error": "No accepted current inputs", "empty_accepted_inputs": ["fact_anomaly"]}
    ]
    metadata = sample_metadata() | {"dq_checks": checks, "overall_status": "BLOCK"}
    output = build_monthly_workbook(tmp_path / "quality.xlsx", reporting_month=date(2026, 9, 1),
                                    sections=sample_sections(), metadata=metadata)
    workbook = load_workbook(output, data_only=True)
    quality = workbook["Data Quality"]
    assert list(quality.tables) == ["DataQualityResults"]
    values = {quality.cell(row, 1).value: quality.cell(row, 2).value for row in range(1, quality.max_row + 1)}
    assert values["Overall data quality gate"] == "BLOCK"
    assert values["DQ-C11"] == "NOT_EVALUATED | Warning | 0 violation(s) | No accepted current inputs"
    assert "DQ-C11: NOT_EVALUATED" in values["Validation exceptions"]
    assert quality.page_setup.orientation == "landscape"
    assert quality.page_setup.fitToWidth == 1
    assert quality.page_setup.fitToHeight == 0
    assert quality.print_title_rows == "$1:$2"
    assert quality.row_breaks.brk[0].id == 14
    assert quality["A15"].alignment.vertical == "top"
    assert quality.sheet_properties.pageSetUpPr.fitToPage is True
    assert str(quality.print_area).endswith("$A$1:$B$" + str(quality.max_row))
    workbook.close()


def test_missing_metric_value_is_labelled_unavailable(tmp_path):
    sections = sample_sections()
    sections["Workforce"]["rows"] = [["2026-10", None]]
    sections["Workforce"].pop("chart")
    output = build_monthly_workbook(tmp_path / "unavailable.xlsx", reporting_month=date(2026, 10, 1),
                                    sections=sections, metadata=sample_metadata())
    workbook = load_workbook(output, data_only=True)
    assert workbook["Workforce"]["B9"].value == "Unavailable"
    workbook.close()


def test_existing_deliverable_is_not_overwritten(tmp_path):
    output = tmp_path / "existing.xlsx"
    output.write_bytes(b"user deliverable")
    with pytest.raises(FileExistsError, match="already exists"):
        build_monthly_workbook(output, reporting_month=date(2026, 10, 1),
                               sections=sample_sections(), metadata=sample_metadata())
    assert output.read_bytes() == b"user deliverable"


def test_concurrent_destination_collision_is_not_overwritten(monkeypatch, tmp_path):
    output = tmp_path / "racing.xlsx"
    original_link = report_builder.os.link

    def create_collision(source, destination):
        from pathlib import Path
        Path(destination).write_bytes(b"concurrent deliverable")
        return original_link(source, destination)

    monkeypatch.setattr(report_builder.os, "link", create_collision)
    with pytest.raises(FileExistsError):
        build_monthly_workbook(output, reporting_month=date(2026, 10, 1),
                               sections=sample_sections(), metadata=sample_metadata())
    assert output.read_bytes() == b"concurrent deliverable"
    assert list(tmp_path.glob(".racing.*.tmp.xlsx")) == []


def test_failed_generation_cleans_temp_and_preserves_existing_file(monkeypatch, tmp_path):
    output = tmp_path / "existing.xlsx"
    output.write_bytes(b"user deliverable")
    def fail_save(_self, _path):
        raise OSError("simulated workbook write failure")
    monkeypatch.setattr(report_builder.Workbook, "save", fail_save)
    with pytest.raises(OSError, match="simulated workbook write failure"):
        build_monthly_workbook(output, reporting_month=date(2026, 10, 1),
                               sections=sample_sections(), metadata=sample_metadata(), overwrite=True)
    assert output.read_bytes() == b"user deliverable"
    assert list(tmp_path.glob(".*.tmp.xlsx")) == []


def test_requires_data_cutoff(tmp_path):
    with pytest.raises(ValueError, match="data_cutoff"):
        build_monthly_workbook(tmp_path / "report.xlsx", reporting_month=date(2026, 10, 1),
                               sections=sample_sections(), metadata={})


def test_rejects_invalid_reporting_month(tmp_path):
    with pytest.raises(ValueError, match="first day"):
        build_monthly_workbook(tmp_path / "report.xlsx", reporting_month=date(2026, 10, 15),
                               sections=sample_sections(), metadata=sample_metadata())


def test_rejects_mismatched_table_rows(tmp_path):
    sections = sample_sections()
    sections["Workforce"] = {"headers": ["Month", "Value"], "rows": [["2026-10"]]}
    with pytest.raises(ValueError, match="Column count mismatch"):
        build_monthly_workbook(tmp_path / "report.xlsx", reporting_month=date(2026, 10, 1),
                               sections=sections, metadata=sample_metadata())


def test_requires_all_five_sections(tmp_path):
    sections = sample_sections()
    sections.pop("Receivables")
    with pytest.raises(ValueError, match="Missing required"):
        build_monthly_workbook(tmp_path / "report.xlsx", reporting_month=date(2026, 10, 1),
                               sections=sections, metadata=sample_metadata())


def test_rejects_non_numeric_chart_series(tmp_path):
    sections = sample_sections()
    sections["Workforce"]["rows"] = [["2026-10", "not numeric"]]
    with pytest.raises(ValueError, match="finite numeric"):
        build_monthly_workbook(tmp_path / "report.xlsx", reporting_month=date(2026, 10, 1),
                               sections=sections, metadata=sample_metadata())


def test_protects_reserved_metadata(tmp_path):
    metadata = sample_metadata() | {"reporting_month": "2026-10-15"}
    with pytest.raises(ValueError, match="reserved"):
        build_monthly_workbook(tmp_path / "report.xlsx", reporting_month=date(2026, 10, 1),
                               sections=sample_sections(), metadata=metadata)


def test_supports_multiple_tables_and_independent_charts(tmp_path):
    sections = sample_sections()

    sections["Payroll"] = {
        "status": "AVAILABLE",
        "notes": "Payroll report with separate data blocks",
        "blocks": [
            {
                "title": "Payroll Summary",
                "headers": ["Metric", "Value"],
                "rows": [["Gross Payroll", 100]],
                "chart": {
                    "kind": "bar",
                    "title": "Payroll Summary",
                    "category": "Metric",
                    "series": ["Value"],
                },
            },
            {
                "title": "Department Comparison",
                "headers": ["Department", "Employer Cost"],
                "rows": [["Engineering", 110]],
                "chart": {
                    "kind": "bar",
                    "title": "Department Costs",
                    "category": "Department",
                    "series": ["Employer Cost"],
                },
            },
        ],
    }

    output = build_monthly_workbook(
        tmp_path / "multi_table.xlsx",
        reporting_month=date(2026, 10, 1),
        sections=sections,
        metadata=sample_metadata(),
    )

    workbook = load_workbook(output)
    sheet = workbook["Payroll"]

    assert len(sheet.tables) == 2
    assert len(sheet._charts) == 2

    # First chart must reference only its own data block.
    first_chart_range = sheet._charts[0].series[0].val.numRef.f
    assert "'Payroll'!$B$9" == first_chart_range

    # Second chart must reference only its own data block.
    second_chart_range = sheet._charts[1].series[0].val.numRef.f
    assert "'Payroll'!$B$27" == second_chart_range

    workbook.close()


def test_rejects_invalid_multi_table_block(tmp_path):
    sections = sample_sections()

    sections["Payroll"] = {
        "status": "AVAILABLE",
        "notes": "Invalid block test",
        "blocks": [
            {
                "title": "Invalid Payroll Table",
                "headers": ["Metric", "Value"],
                "rows": [["Gross Payroll"]],
            }
        ],
    }

    with pytest.raises(ValueError, match="Column count mismatch"):
        build_monthly_workbook(
            tmp_path / "invalid_blocks.xlsx",
            reporting_month=date(2026, 10, 1),
            sections=sections,
            metadata=sample_metadata(),
        )

