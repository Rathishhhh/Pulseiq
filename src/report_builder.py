from __future__ import annotations

import math
import os
import re
import tempfile

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.worksheet.pagebreak import Break


REPORT_SECTIONS = {
    "Workforce": "Workforce overview",
    "Payroll": "Payroll analysis",
    "Budget": "Budget performance",
    "Profit and Loss": "Financial performance",
    "Receivables": "Cash flow and receivables",
}

SUMMARY_SHEET = "Executive Summary"
DATA_QUALITY_SHEET = "Data Quality"
METADATA_SHEET = "Metadata"

EXPECTED_SHEETS = [
    SUMMARY_SHEET,
    *REPORT_SECTIONS,
    DATA_QUALITY_SHEET,
    METADATA_SHEET,
]

_RESERVED_METADATA = {
    "reporting_month",
    "reporting_start",
    "reporting_end",
    "data_cutoff",
    "generated_at_utc",
    "overall_status",
    "generation",
    "latest_generation",
    "latest_quality_gate",
    "latest_quality_counts",
    "latest_quality_exception",
    "generation_context",
    "dq_checks",
    "executive_kpis",
    "executive_takeaways",
}

_DARK = "17365D"
_WHITE = "FFFFFF"
_GREY = "666666"


def _valid_text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")

    return value.strip()


def _validate_table(title: str, table: Mapping[str, Any]) -> None:
    if not isinstance(table, Mapping):
        raise ValueError(f"{title}: table must be a mapping")

    headers = table.get("headers")
    rows = table.get("rows", [])

    if not isinstance(headers, (list, tuple)) or not headers:
        raise ValueError(
            f"{title}: headers must be a non-empty list"
        )

    normalized = [
        _valid_text(header, f"{title}: header")
        for header in headers
    ]

    if len(set(normalized)) != len(normalized):
        raise ValueError(
            f"{title}: duplicate column headers are not allowed"
        )

    if not isinstance(rows, (list, tuple)):
        raise ValueError(f"{title}: rows must be a list")

    for index, row in enumerate(rows, start=1):

        if not isinstance(row, (list, tuple)):
            raise ValueError(
                f"{title}: row {index} must be a list"
            )

        if len(row) != len(headers):
            raise ValueError(
                f"{title}: Column count mismatch in row {index}: "
                f"expected {len(headers)}, got {len(row)}"
            )

    chart = table.get("chart")

    if chart is None:
        return

    if not isinstance(chart, Mapping):
        raise ValueError(
            f"{title}: chart must be a mapping"
        )

    if chart.get("kind") not in {"bar", "line"}:
        raise ValueError(
            f"{title}: chart kind must be 'bar' or 'line'"
        )

    category = chart.get("category")
    series = chart.get("series")

    if category not in headers:
        raise ValueError(
            f"{title}: chart category must match a column header"
        )

    if not isinstance(series, (list, tuple)) or not series:
        raise ValueError(
            f"{title}: chart series must be a non-empty list"
        )

    for name in series:

        if name not in headers:
            raise ValueError(
                f"{title}: chart series {name!r} is not a column"
            )

        column = headers.index(name)

        values = [
            row[column]
            for row in rows
            if row[column] is not None
        ]

        if not values or any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
            for value in values
        ):
            raise ValueError(
                f"{title}: chart series {name!r} "
                "must contain finite numeric values"
            )


def _validate_section(
    title: str,
    section: Mapping[str, Any],
) -> None:

    if not isinstance(section, Mapping):
        raise ValueError(
            f"{title}: section must be a mapping"
        )

    status = section.get("status", "AVAILABLE")

    if not isinstance(status, str) or not status.strip():
        raise ValueError(
            f"{title}: status must be a non-empty string"
        )

    if status.upper() not in {
        "AVAILABLE",
        "UNAVAILABLE",
        "PARTIAL",
        "NOT_APPLICABLE",
    }:
        raise ValueError(
            f"{title}: unsupported status {status!r}"
        )

    if (
        status.upper() != "AVAILABLE"
        and not str(section.get("notes", "")).strip()
    ):
        raise ValueError(
            f"{title}: unavailable/partial sections "
            "require explanatory notes"
        )

    blocks = section.get("blocks")

    if blocks is not None:

        if not isinstance(blocks, (list, tuple)) or not blocks:
            raise ValueError(
                f"{title}: blocks must be a non-empty list"
            )

        for index, block in enumerate(blocks, start=1):

            if not isinstance(block, Mapping):
                raise ValueError(
                    f"{title}: block {index} must be a mapping"
                )

            _valid_text(
                block.get("title"),
                f"{title}: block title",
            )

            _validate_table(
                f"{title}, block {index}",
                block,
            )

    # Backward compatibility with the original
    # headers + rows + chart structure.

    if "headers" in section:
        _validate_table(title, section)

    elif blocks is None:
        raise ValueError(
            f"{title}: provide headers/rows or blocks"
        )


def _style_title(
    sheet,
    title: str,
    subtitle: str | None = None,
) -> None:

    sheet["A1"] = title

    sheet["A1"].font = Font(
        name="Aptos Display",
        size=18,
        bold=True,
        color=_DARK,
    )

    sheet["A1"].alignment = Alignment(
        vertical="center"
    )

    sheet.row_dimensions[1].height = 30

    if subtitle:

        sheet["A2"] = subtitle

        sheet["A2"].font = Font(
            italic=True,
            color=_GREY,
            size=10,
        )


def _style_header(
    sheet,
    row_number: int,
    end_column: int,
) -> None:

    for cells in sheet.iter_rows(
        min_row=row_number,
        max_row=row_number,
        min_col=1,
        max_col=end_column,
    ):

        for cell in cells:

            cell.font = Font(
                bold=True,
                color=_WHITE,
            )

            cell.fill = PatternFill(
                "solid",
                fgColor=_DARK,
            )

            cell.alignment = Alignment(
                wrap_text=True,
                vertical="center",
            )

    sheet.row_dimensions[row_number].height = 28


def _fit_columns(sheet) -> None:

    for column_cells in sheet.columns:

        letter = column_cells[0].column_letter

        width = max(
            (
                len(str(cell.value))
                if cell.value is not None
                else 0
                for cell in column_cells
            ),
            default=10,
        )

        sheet.column_dimensions[letter].width = min(
            max(width + 3, 13),
            42,
        )


def _add_chart(
    sheet,
    config: Mapping[str, Any],
    headers: list[str],
    header_row: int,
    first_data_row: int,
    last_data_row: int,
    anchor: str,
):

    chart_type = (
        LineChart
        if config["kind"] == "line"
        else BarChart
    )

    chart = chart_type()

    chart.title = str(
        config.get("title", "")
    )

    chart.style = 13
    chart.height = 8
    chart.width = 15

    chart.y_axis.title = ", ".join(
        config["series"]
    )

    chart.x_axis.title = config["category"]

    for series_name in config["series"]:

        series_col = headers.index(series_name) + 1

        data = Reference(
            sheet,
            min_col=series_col,
            max_col=series_col,
            min_row=header_row,
            max_row=last_data_row,
        )

        chart.add_data(
            data,
            titles_from_data=True,
        )

    category_col = headers.index(
        config["category"]
    ) + 1

    categories = Reference(
        sheet,
        min_col=category_col,
        max_col=category_col,
        min_row=first_data_row,
        max_row=last_data_row,
    )

    chart.set_categories(categories)

    chart.legend = (
        None
        if len(config["series"]) == 1
        else "b"
    )

    sheet.add_chart(chart, anchor)
    return chart


def _write_cell_value(cell, value: Any) -> None:

    if (
        isinstance(value, str)
        and value.startswith("PRIVACY_SUPPRESSED")
    ):
        value = "Privacy Suppressed"

    if value is None:
        value = "Unavailable"

    cell.value = value

    if isinstance(value, float):
        cell.number_format = (
            '#,##0.00;[Red](#,##0.00);-'
        )

    cell.alignment = Alignment(
        vertical="top",
        wrap_text=True,
    )


def _add_excel_table(
    sheet,
    headers: list[str],
    header_row: int,
    last_data_row: int,
    table_name: str,
) -> None:

    if last_data_row <= header_row:
        return

    end_column = len(headers)

    ref = (
        f"A{header_row}:"
        f"{sheet.cell(last_data_row, end_column).coordinate}"
    )

    table = Table(
        displayName=table_name,
        ref=ref,
    )

    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )

    sheet.add_table(table)


def _add_section_sheet(
    workbook,
    title: str,
    description: str,
    section: Mapping[str, Any],
    reporting_month: date,
):

    sheet = workbook.create_sheet(title)

    _style_title(
        sheet,
        title,
        description,
    )

    sheet["A3"] = "Reporting month"
    sheet["B3"] = reporting_month.strftime("%B %Y")

    sheet["A4"] = "Status"
    sheet["B4"] = str(
        section.get("status", "AVAILABLE")
    ).upper()

    sheet["A5"] = "Notes"
    sheet["B5"] = str(
        section.get("notes", "")
    )

    sheet["B5"].alignment = Alignment(
        wrap_text=True,
        vertical="top",
    )

    blocks = section.get("blocks")

    # Use the multi-table structure when supplied.
    # Otherwise, retain the original single-table structure.

    if blocks is not None:

        tables_to_render = list(blocks)

    else:

        tables_to_render = [
            {
                "title": title,
                "headers": section["headers"],
                "rows": section.get("rows", []),
                "chart": section.get("chart"),
            }
        ]

    next_row = 7

    for block_index, block in enumerate(
        tables_to_render,
        start=1,
    ):

        block_title = block["title"]

        headers = list(block["headers"])
        rows = block.get("rows", [])
        chart_config = block.get("chart")

        # Block heading.
        heading_cell = sheet.cell(
            next_row,
            1,
            block_title,
        )

        heading_cell.font = Font(
            bold=True,
            size=12,
            color=_DARK,
        )

        heading_cell.alignment = Alignment(
            vertical="center",
        )

        sheet.row_dimensions[next_row].height = 23

        header_row = next_row + 1
        first_data_row = header_row + 1

        for col, value in enumerate(
            headers,
            start=1,
        ):

            sheet.cell(
                header_row,
                col,
                str(value),
            )

        _style_header(
            sheet,
            header_row,
            len(headers),
        )

        for row_index, row in enumerate(
            rows,
            start=first_data_row,
        ):

            for col_index, value in enumerate(
                row,
                start=1,
            ):

                cell = sheet.cell(
                    row_index,
                    col_index,
                )

                _write_cell_value(
                    cell,
                    value,
                )

        last_data_row = (
            first_data_row + len(rows) - 1
        )

        # Create a uniquely named Excel table.
        table_name = (
            f"Report{EXPECTED_SHEETS.index(title)}"
            f"Block{block_index}Table"
        )

        _add_excel_table(
            sheet,
            headers,
            header_row,
            last_data_row,
            table_name,
        )

        # Each chart uses only the rows belonging
        # to its own block.
        chart_bottom_row = next_row
        if chart_config and rows:

            chart = _add_chart(
                sheet,
                chart_config,
                headers,
                header_row,
                first_data_row,
                last_data_row,
                f"J{next_row}",
            )
            chart_height_points = chart.height * 28.3464567
            default_row_height = sheet.sheet_format.defaultRowHeight or 15
            chart_bottom_row = next_row + math.ceil(
                chart_height_points / default_row_height
            ) - 1

        # Leave a blank row before the next block.
        next_row = max(
            last_data_row,
            chart_bottom_row,
        ) + 3

    sheet.freeze_panes = "A8"

    sheet.sheet_view.showGridLines = False

    _fit_columns(sheet)

    sheet.column_dimensions["B"].width = max(
        sheet.column_dimensions["B"].width,
        24,
    )

    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.print_area = f"A1:R{sheet.max_row}"

    return sheet


def _add_key_value_sheet(
    workbook,
    title: str,
    rows: list[tuple[str, Any]],
):

    sheet = workbook.create_sheet(title)

    _style_title(
        sheet,
        title,
    )

    sheet.append([
        "Field",
        "Value",
    ])

    _style_header(
        sheet,
        2,
        2,
    )

    for key, value in rows:
        sheet.append([
            key,
            value,
        ])

    sheet.freeze_panes = "A3"

    sheet.sheet_view.showGridLines = False

    _fit_columns(sheet)

    sheet.column_dimensions["A"].width = 32
    sheet.column_dimensions["B"].width = 65
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.print_title_rows = "$1:$2"
    if title == DATA_QUALITY_SHEET:
        limitations_row = next(
            row_index
            for row_index in range(3, sheet.max_row + 1)
            if sheet.cell(row_index, 1).value == "Limitations"
        )
        sheet.row_breaks.append(Break(id=limitations_row - 1))
    sheet.print_area = f"A1:B{sheet.max_row}"

    for row in sheet.iter_rows(
        min_row=3,
        min_col=1,
        max_col=2,
    ):

        row[0].alignment = Alignment(
            wrap_text=True,
            vertical="top",
        )
        row[1].alignment = Alignment(
            wrap_text=True,
            vertical="top",
        )

    return sheet


def build_monthly_workbook(
    output_path: str | Path,
    *,
    reporting_month: date,
    sections: Mapping[str, Mapping[str, Any]],
    metadata: Mapping[str, Any],
    overwrite: bool = False,
) -> Path:

    if (
        not isinstance(reporting_month, date)
        or isinstance(reporting_month, datetime)
    ):
        raise ValueError(
            "reporting_month must be a date representing "
            "the first day of the month"
        )

    if reporting_month.day != 1:
        raise ValueError(
            "reporting_month must be the first day of the month"
        )

    if not isinstance(sections, Mapping):
        raise ValueError(
            "sections must be a mapping"
        )

    if not isinstance(metadata, Mapping):
        raise ValueError(
            "metadata must be a mapping"
        )

    unknown = set(sections) - set(REPORT_SECTIONS)

    if unknown:
        raise ValueError(
            f"Unknown report sections: {sorted(unknown)}"
        )

    # Validate supplied sections before checking
    # missing sections. Invalid data must never
    # be hidden by a missing-section error.

    for title, section in sections.items():

        _validate_section(
            title,
            section,
        )

    missing = set(REPORT_SECTIONS) - set(sections)

    if missing:
        raise ValueError(
            f"Missing required report sections: {sorted(missing)}"
        )

    cutoff = metadata.get("data_cutoff")

    if not cutoff or (isinstance(cutoff, str) and not cutoff.strip()):
        raise ValueError(
            "metadata requires data_cutoff"
        )

    if not isinstance(
        cutoff,
        (str, date, datetime),
    ):
        raise ValueError(
            "data_cutoff must be a date or non-empty string"
        )

    dq_checks = metadata.get("dq_checks", [])
    if not isinstance(dq_checks, (list, tuple)):
        raise ValueError("metadata dq_checks must be a list")
    for index, check in enumerate(dq_checks, start=1):
        if not isinstance(check, Mapping):
            raise ValueError(f"metadata DQ check {index} must be a mapping")
        if not isinstance(check.get("check_id"), str) or not check["check_id"].strip():
            raise ValueError(f"metadata DQ check {index} requires a check_id")
        if str(check.get("status", "")).upper() not in {"PASS", "FAIL", "ERROR", "NOT_EVALUATED"}:
            raise ValueError(f"metadata DQ check {check['check_id']} has an unsupported status")
    for key in ("generation", "latest_generation", "latest_quality_gate", "latest_quality_counts", "latest_quality_exception", "generation_context"):
        if key in metadata and (not isinstance(metadata[key], str) or not metadata[key].strip()):
            raise ValueError(f"metadata {key} must be a non-empty string")

    kpis = metadata.get("executive_kpis", [])
    if not isinstance(kpis, (list, tuple)):
        raise ValueError("metadata executive_kpis must be a list")
    for index, item in enumerate(kpis, start=1):
        if not isinstance(item, Mapping) or not isinstance(item.get("label"), str) or not item["label"].strip():
            raise ValueError(f"metadata executive KPI {index} requires a non-empty label")

    takeaways = metadata.get("executive_takeaways", [])
    if not isinstance(takeaways, (list, tuple)) or any(not isinstance(item, str) or not item.strip() for item in takeaways):
        raise ValueError("metadata executive_takeaways must be a list of non-empty strings")

    builder_generated_keys = {
        "reporting_month",
        "reporting_start",
        "reporting_end",
        "generated_at_utc",
    }

    for key in builder_generated_keys:

        if key in metadata:
            raise ValueError(
                f"metadata key {key!r} is reserved "
                "and generated by the report builder"
            )

    output = Path(output_path)

    if output.suffix.lower() != ".xlsx":
        raise ValueError(
            "output_path must use the .xlsx extension"
        )

    if output.exists() and not overwrite:
        raise FileExistsError(
            f"output already exists; choose another path or explicitly allow overwrite: {output}"
        )

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    next_month = date(
        reporting_month.year
        + (reporting_month.month == 12),

        1 if reporting_month.month == 12
        else reporting_month.month + 1,

        1,
    )

    month_end = next_month - timedelta(days=1)

    generated = (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
    )

    workbook = Workbook()

    summary = workbook.active
    summary.title = SUMMARY_SHEET

    _style_title(
        summary,
        "PulseIQ Monthly Management Report",
    )

    summary.append([
        "Reporting month",
        reporting_month.strftime("%B %Y"),
    ])

    summary.append([
        "Reporting range",
        f"{reporting_month.isoformat()} to {month_end.isoformat()}",
    ])

    summary.append([
        "Data cutoff",
        str(cutoff),
    ])

    summary.append([
        "Generated at (UTC)",
        generated,
    ])

    summary.append([
        "Overall status",
        str(metadata.get("overall_status", "NOT CERTIFIED")),
    ])

    summary.append([
        "Generation",
        str(metadata.get("generation", "Not supplied")),
    ])

    summary.append([])

    # Turn the executive summary into a readable, print-friendly first page.
    summary.merge_cells("A1:H1")
    summary["A1"].alignment = Alignment(vertical="center", horizontal="left")
    summary.row_dimensions[1].height = 34
    for row_number in range(2, 8):
        summary.merge_cells(start_row=row_number, start_column=2, end_row=row_number, end_column=4)
        summary.cell(row_number, 1).font = Font(bold=True, color=_DARK)
        summary.cell(row_number, 2).alignment = Alignment(wrap_text=True, vertical="center")
        summary.row_dimensions[row_number].height = 22
    if str(metadata.get("overall_status", "")).upper() == "BLOCK":
        summary["B6"].fill = PatternFill("solid", fgColor="FCE4D6")
        summary["B6"].font = Font(bold=True, color="9C0006")
    else:
        summary["B6"].fill = PatternFill("solid", fgColor="EAF1F8")
        summary["B6"].font = Font(bold=True, color=_DARK)

    kpis = metadata.get("executive_kpis", [])
    if kpis:
        for index, item in enumerate(kpis[:4]):
            first_col = index * 2 + 1
            last_col = first_col + 1
            for row_number in (9, 10, 11):
                summary.merge_cells(start_row=row_number, start_column=first_col,
                                    end_row=row_number, end_column=last_col)
                summary.cell(row_number, first_col).fill = PatternFill("solid", fgColor="EAF1F8")
            label = summary.cell(9, first_col, str(item.get("label", "Metric")))
            label.font = Font(bold=True, color=_DARK, size=10)
            label.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            value = summary.cell(10, first_col, item.get("value"))
            if value.value is None:
                value.value = "Unavailable"
            value.font = Font(bold=True, color=_DARK, size=16)
            value.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            if item.get("number_format") and value.value != "Unavailable":
                value.number_format = item["number_format"]
            note = summary.cell(11, first_col, str(item.get("note", "")))
            note.font = Font(color=_GREY, size=9)
            note.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        summary.row_dimensions[9].height = 24
        summary.row_dimensions[10].height = 32
        summary.row_dimensions[11].height = 34

    takeaways = metadata.get("executive_takeaways", [])
    summary.merge_cells("A13:H13")
    summary["A13"] = "Key reporting notes"
    summary["A13"].font = Font(bold=True, size=12, color=_DARK)
    summary["A13"].fill = PatternFill("solid", fgColor="D9EAF7")
    summary.row_dimensions[13].height = 23
    next_summary_row = 14
    for takeaway in takeaways:
        summary.merge_cells(start_row=next_summary_row, start_column=1,
                            end_row=next_summary_row, end_column=8)
        cell = summary.cell(next_summary_row, 1, str(takeaway))
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        summary.row_dimensions[next_summary_row].height = max(24, min(48, 15 * (len(str(takeaway)) // 105 + 1)))
        next_summary_row += 1

    table_header_row = max(19, next_summary_row + 1)
    for col, value in enumerate(("Report section", "Status", "Notes"), start=1):
        summary.cell(table_header_row, col, value)
    summary.merge_cells(start_row=table_header_row, start_column=3,
                        end_row=table_header_row, end_column=8)
    _style_header(summary, table_header_row, 8)
    for title in REPORT_SECTIONS:
        section = sections[title]
        summary.append([
            title,
            str(section.get("status", "AVAILABLE")).upper(),
            str(section.get("notes", "")),
        ])
    section_first_row = table_header_row + 1
    for row_number in range(section_first_row, summary.max_row + 1):
        summary.merge_cells(start_row=row_number, start_column=3,
                            end_row=row_number, end_column=8)
        summary.cell(row_number, 1).alignment = Alignment(vertical="top", wrap_text=True)
        summary.cell(row_number, 2).alignment = Alignment(vertical="top", wrap_text=True)
        summary.cell(row_number, 3).alignment = Alignment(vertical="top", wrap_text=True)
        note_length = len(str(summary.cell(row_number, 3).value or ""))
        summary.row_dimensions[row_number].height = max(30, min(72, 15 * (note_length // 100 + 2)))

    summary.freeze_panes = f"A{section_first_row}"
    summary.sheet_view.showGridLines = False
    for column, width in {"A": 18, "B": 18, "C": 18, "D": 18,
                          "E": 18, "F": 18, "G": 18, "H": 18}.items():
        summary.column_dimensions[column].width = width
    summary.sheet_properties.pageSetUpPr.fitToPage = True
    summary.page_setup.orientation = "landscape"
    summary.page_setup.fitToWidth = 1
    summary.page_setup.fitToHeight = 1
    summary.print_area = f"A1:H{summary.max_row}"

    # Build the five report sections.

    for title, description in REPORT_SECTIONS.items():

        _add_section_sheet(
            workbook,
            title,
            description,
            sections[title],
            reporting_month,
        )

    dq_rows = [
        (
            "Reporting generation used",
            metadata.get("generation", "Not supplied"),
        ),
        (
            "Current latest generation",
            metadata.get("latest_generation", "Not supplied"),
        ),
        (
            "Latest-generation quality",
            metadata.get("latest_quality_gate", "Not supplied") + "; " + metadata.get("latest_quality_counts", "Not supplied"),
        ),
        (
            "Latest-generation exception",
            metadata.get("latest_quality_exception", "Not supplied"),
        ),
        (
            "Generation context",
            metadata.get("generation_context", "Not supplied"),
        ),
        (
            "Overall data quality gate",
            metadata.get("overall_status", "NOT CERTIFIED"),
        ),
        (
            "DQ checks passed",
            metadata.get("dq_pass", "Not supplied"),
        ),
        (
            "DQ checks failed",
            metadata.get("dq_fail", "Not supplied"),
        ),
        (
            "DQ checks errored",
            metadata.get("dq_error", "Not supplied"),
        ),
        (
            "DQ checks not evaluated",
            metadata.get("dq_not_evaluated", "Not supplied"),
        ),
        (
            "Certification",
            metadata.get(
                "certification",
                "Owner preview; not production certified",
            ),
        ),
        (
            "Limitations",
            metadata.get(
                "limitations",
                "See service-level notes in each report section.",
            ),
        ),
    ]
    dq_checks = metadata.get("dq_checks", [])
    for check in dq_checks:
        status = str(check.get("status", "UNKNOWN")).upper()
        description = (
            f"{status} | {check.get('severity', 'Not supplied')} | "
            f"{check.get('violation_count', 'Not supplied')} violation(s)"
        )
        if check.get("error"):
            description += f" | {check['error']}"
        elif check.get("empty_accepted_inputs"):
            description += " | No accepted current inputs: " + ", ".join(check["empty_accepted_inputs"])
        dq_rows.append((str(check.get("check_id", "DQ check")), description))

    exceptions = [
        f"{check.get('check_id', 'DQ check')}: {check.get('status')} — "
        f"{check.get('error') or ('No accepted current inputs: ' + ', '.join(check.get('empty_accepted_inputs', [])) if check.get('empty_accepted_inputs') else str(check.get('violation_count', 0)) + ' violation(s)')}"
        for check in dq_checks
        if str(check.get("status", "")).upper() in {"FAIL", "ERROR", "NOT_EVALUATED"}
    ]
    dq_rows.insert(6, ("Validation exceptions", "\n".join(exceptions) if exceptions else "None reported by governed checks"))

    data_quality_sheet = _add_key_value_sheet(
        workbook,
        DATA_QUALITY_SHEET,
        dq_rows,
    )
    _add_excel_table(
        data_quality_sheet,
        ["Field", "Value"],
        2,
        data_quality_sheet.max_row,
        "DataQualityResults",
    )

    meta_rows = [
        (
            "Reporting month",
            reporting_month.strftime("%Y-%m"),
        ),
        (
            "Reporting start",
            reporting_month.isoformat(),
        ),
        (
            "Reporting end",
            month_end.isoformat(),
        ),
        (
            "Data cutoff",
            str(cutoff),
        ),
        (
            "Generated at UTC",
            generated,
        ),
        (
            "Overall status",
            str(metadata.get("overall_status", "NOT CERTIFIED")),
        ),
        (
            "Generation",
            str(metadata.get("generation", "Not supplied")),
        ),
        (
            "Current latest generation",
            str(metadata.get("latest_generation", "Not supplied")),
        ),
        (
            "Latest-generation quality",
            f"{metadata.get('latest_quality_gate', 'Not supplied')}; {metadata.get('latest_quality_counts', 'Not supplied')}",
        ),
        (
            "Latest-generation exception",
            str(metadata.get("latest_quality_exception", "Not supplied")),
        ),
        (
            "Generation context",
            str(metadata.get("generation_context", "Not supplied")),
        ),
    ]

    meta_rows.extend(
        (str(key), str(value))
        for key, value in metadata.items()
        if key not in _RESERVED_METADATA
    )

    _add_key_value_sheet(
        workbook,
        METADATA_SHEET,
        meta_rows,
    )

    # Save to a temporary file first.
    # Publish only after reopening and verifying it.

    fd, temp_name = tempfile.mkstemp(
        prefix=f".{output.stem}.",
        suffix=".tmp.xlsx",
        dir=output.parent,
    )

    os.close(fd)

    temp_path = Path(temp_name)

    try:

        try:
            workbook.save(temp_path)
        finally:
            workbook.close()

        check = load_workbook(
            temp_path,
            read_only=False,
            data_only=False,
        )

        try:

            if check.sheetnames != EXPECTED_SHEETS:
                raise RuntimeError(
                    "Generated workbook has an unexpected sheet layout"
                )

            for title in REPORT_SECTIONS:

                if title not in check.sheetnames:
                    raise RuntimeError(
                        f"Generated workbook is missing sheet {title}"
                    )

        finally:

            check.close()

        if overwrite:
            os.replace(temp_path, output)
        else:
            # A same-directory hard link publishes atomically and fails if a
            # destination appears after the initial existence check.
            os.link(temp_path, output)

    finally:

        if temp_path.exists():
            temp_path.unlink()

    return output
