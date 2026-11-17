from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Mapping


from .report_builder import REPORT_SECTIONS


def _number(value: Any) -> Any:
    """Convert Decimal values into Excel-compatible numeric values."""
    if isinstance(value, Decimal):
        return float(value)
    return value


def _rows(
    headers: list[str],
    records: list[Mapping[str, Any]],
    keys: list[str],
) -> list[list[Any]]:
    return [
        [_number(record.get(key)) for key in keys]
        for record in records
    ]


def _block(
    title: str,
    headers: list[str],
    rows: list[list[Any]],
    *,
    chart: dict | None = None,
) -> dict:
    result = {
        "title": title,
        "headers": headers,
        "rows": rows,
    }

    if chart and rows:
        result["chart"] = chart

    return result


def _chart(
    title: str,
    category: str,
    series: list[str],
    rows: list[list[Any]],
    headers: list[str],
) -> dict | None:
    """Create a chart only when its selected data is numeric and complete."""
    if not rows:
        return None

    try:
        category_index = headers.index(category)
        series_indexes = [headers.index(name) for name in series]
    except ValueError:
        return None

    for row in rows:
        if row[category_index] is None:
            return None

        for index in series_indexes:
            value = row[index]
            if value is None or isinstance(value, bool):
                return None
            if not isinstance(value, (int, float)):
                return None

    return {
        "kind": "bar",
        "title": title,
        "category": category,
        "series": series,
    }


def _section(
    headers: list[str],
    rows: list[list[Any]],
    *,
    notes: str = "",
    status: str = "AVAILABLE",
    blocks: list[dict] | None = None,
) -> dict:
    return {
        "headers": headers,
        "rows": rows,
        "status": status,
        "notes": notes,
        "blocks": blocks or [],
    }


def _service_unavailable(name: str) -> dict:
    return _section(
        ["Information"],
        [[f"{name} output unavailable"]],
        status="UNAVAILABLE",
        notes=f"{name} service output was not present in the supplied evidence bundle.",
    )


def _records_block(
    title: str,
    records: list[Mapping[str, Any]],
    columns: list[tuple[str, str]],
    *,
    chart_title: str | None = None,
    chart_category: str | None = None,
    chart_series: list[str] | None = None,
) -> dict | None:
    if not records:
        return None

    headers = [label for label, _ in columns]
    keys = [key for _, key in columns]
    rows = _rows(headers, records, keys)

    chart = None
    if chart_title and chart_category and chart_series:
        chart = _chart(
            chart_title,
            chart_category,
            chart_series,
            rows,
            headers,
        )

    return _block(title, headers, rows, chart=chart)


def _append_if_present(blocks: list[dict], block: dict | None) -> None:
    if block is not None:
        blocks.append(block)


def adapt_service_outputs(
    outputs: Mapping[str, Any],
    *,
    reporting_month: date,
) -> tuple[dict, dict]:
    """
    Map governed service results into report sections.

    This adapter formats existing service outputs.
    It does not independently calculate or modify business KPIs.
    """

    if not isinstance(outputs, Mapping):
        raise ValueError("outputs must be a mapping")

    if not isinstance(reporting_month, date) or isinstance(reporting_month, datetime) or reporting_month.day != 1:
        raise ValueError("reporting_month must be the first day of a month")

    unknown_keys = set(outputs) - set(REPORT_SECTIONS)
    if unknown_keys:
        raise ValueError(f"Unexpected service outputs: {sorted(unknown_keys)}")
    missing_keys = set(REPORT_SECTIONS) - set(outputs)

    if missing_keys:
        raise ValueError(f"Missing service outputs: {sorted(missing_keys)}")

    for name in REPORT_SECTIONS:
        if not isinstance(outputs[name], Mapping):
            raise ValueError(f"{name} service output must be a mapping")

    expected_fields = {
        "Workforce": ("headcount", "opening", "change", "hires", "exits", "quality", "distributions"),
        "Payroll": ("status", "global_gate", "totals"),
        "Budget": ("status", "global_gate", "comparison"),
        "Profit and Loss": ("global_gate", "totals", "reference"),
        "Receivables": ("global_gate", "cutoff", "totals"),
    }
    for name, fields in expected_fields.items():
        missing = [field for field in fields if field not in outputs[name]]
        if missing:
            raise ValueError(f"{name} service output is missing required fields: {', '.join(missing)}")
    for name in ("Workforce", "Payroll", "Budget"):
        if not isinstance(outputs[name].get("status"), str) or not outputs[name]["status"].strip():
            raise ValueError(f"{name} service status must be a non-empty string")
    for name in ("Payroll", "Budget", "Profit and Loss", "Receivables"):
        if not isinstance(outputs[name].get("global_gate"), str) or not outputs[name]["global_gate"].strip():
            raise ValueError(f"{name} global_gate must be a non-empty string")
    for name in ("Payroll", "Profit and Loss", "Receivables"):
        if not isinstance(outputs[name].get("totals"), Mapping):
            raise ValueError(f"{name} service totals must be a mapping")
    if not isinstance(outputs["Workforce"].get("quality"), Mapping):
        raise ValueError("Workforce quality results must be a mapping")
    if not isinstance(outputs["Workforce"].get("distributions"), Mapping):
        raise ValueError("Workforce distributions must be a mapping")
    for dimension in ("department_name", "location_tier", "work_mode", "employee_level"):
        if not isinstance(outputs["Workforce"]["distributions"].get(dimension), (list, tuple)):
            raise ValueError(f"Workforce distribution {dimension} must be a list")
    for name in ("Payroll", "Profit and Loss", "Receivables"):
        if not isinstance(outputs[name].get("totals"), Mapping):
            raise ValueError(f"{name} service totals must be a mapping")
    for name, fields in {
        "Payroll": ("gross", "net", "employer", "payroll_employees", "cost_per_employee"),
        "Profit and Loss": ("revenue", "other_income", "expenses", "profit", "margin_pct"),
        "Receivables": ("open", "overdue", "overdue_share", "average_days", "cash_in", "cash_out", "net"),
    }.items():
        missing = [field for field in fields if field not in outputs[name]["totals"]]
        if missing:
            raise ValueError(f"{name} totals are missing required fields: {', '.join(missing)}")
    for name, field in (("Payroll", "comparison"), ("Budget", "comparison"),
                        ("Receivables", "ageing"), ("Receivables", "priority")):
        if not isinstance(outputs[name].get(field), (list, tuple)):
            raise ValueError(f"{name} {field} must be a list")
    for field in ("scorecard", "recommendations"):
        if not isinstance(outputs["Budget"].get(field, []), (list, tuple)):
            raise ValueError(f"Budget {field} must be a list")
    if not isinstance(outputs["Profit and Loss"].get("reference"), Mapping):
        raise ValueError("Profit and Loss reference result must be a mapping")
    record_sets = [
        ("Workforce", dimension, outputs["Workforce"]["distributions"][dimension])
        for dimension in ("department_name", "location_tier", "work_mode", "employee_level")
    ] + [
        (name, field, outputs[name].get(field, []))
        for name, field in (
            ("Payroll", "comparison"), ("Budget", "comparison"), ("Budget", "scorecard"),
            ("Budget", "recommendations"), ("Receivables", "ageing"), ("Receivables", "priority"),
            ("Profit and Loss", "categories"), ("Profit and Loss", "top_vendors"),
            ("Profit and Loss", "bill_ledger_bridge"), ("Profit and Loss", "tie_out"),
        )
    ]
    record_schemas = {
        ("Workforce", "department_name"): {"label", "value"},
        ("Workforce", "location_tier"): {"label", "value"},
        ("Workforce", "work_mode"): {"label", "value"},
        ("Workforce", "employee_level"): {"label", "value"},
        ("Payroll", "comparison"): {"label", "gross", "net", "employer", "cost_per_employee", "payroll_employees"},
        ("Budget", "comparison"): {"label", "actual", "budget", "variance", "variance_pct", "classification"},
        ("Budget", "scorecard"): {"label", "month", "kpi", "metric", "actual", "target", "status", "reason"},
        ("Budget", "recommendations"): {"department", "overspend", "variance_pct", "text"},
        ("Receivables", "ageing"): {"bucket", "amount", "invoices", "share_pct"},
        ("Receivables", "priority"): {"client_name", "overdue_balance", "overdue_count", "oldest_days", "rank", "overdue_share"},
        ("Profit and Loss", "categories"): {"account_code", "account_name", "amount", "source_rows", "share_pct"},
        ("Profit and Loss", "top_vendors"): {"vendor_name", "amount", "source_rows", "rank", "share_pct"},
        ("Profit and Loss", "bill_ledger_bridge"): {"month", "category_account", "bills", "ledger", "bill_rows", "matched_rows", "difference", "status"},
        ("Profit and Loss", "tie_out"): {"metric", "period", "calculated", "reference", "absolute_difference", "status", "reason"},
    }
    for name, field, records in record_sets:
        if not isinstance(records, (list, tuple)):
            raise ValueError(f"{name} {field} must be a list")
        for row_number, record in enumerate(records, start=1):
            if not isinstance(record, Mapping):
                raise ValueError(f"{name} {field} row {row_number} must be a mapping")
            missing = record_schemas.get((name, field), set()) - set(record)
            if missing:
                raise ValueError(
                    f"{name} {field} row {row_number} is missing required fields: {', '.join(sorted(missing))}"
                )
    counts = outputs["Workforce"]["quality"]
    for status in ("PASS", "FAIL", "ERROR", "NOT_EVALUATED"):
        count = counts.get(status)
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError(f"Workforce quality count {status} must be a non-negative integer")

    quality_checks = outputs["Workforce"].get("quality_checks", [])
    if not isinstance(quality_checks, (list, tuple)):
        raise ValueError("Workforce quality_checks must be a list")
    check_counts = {status: 0 for status in ("PASS", "FAIL", "ERROR", "NOT_EVALUATED")}
    for index, check in enumerate(quality_checks, start=1):
        if not isinstance(check, Mapping):
            raise ValueError(f"Workforce quality check {index} must be a mapping")
        status = str(check.get("status", "")).upper()
        if status not in check_counts or not check.get("check_id"):
            raise ValueError(f"Workforce quality check {index} has an invalid status or missing check_id")
        count = check.get("violation_count")
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError(f"Workforce quality check {check['check_id']} has an invalid violation_count")
        check_counts[status] += 1
    if quality_checks and check_counts != {status: counts[status] for status in check_counts}:
        raise ValueError("Workforce quality check details do not reconcile to service quality counts")
    dq11 = next((check for check in quality_checks if check.get("check_id") == "DQ-C11"), None)
    dq11_status = str(dq11.get("status", "NOT_SUPPLIED")).upper() if dq11 else "NOT_SUPPLIED"
    dq11_reason = (
        dq11.get("error")
        or ("No accepted current inputs: " + ", ".join(dq11.get("empty_accepted_inputs", []))
            if dq11 and dq11.get("empty_accepted_inputs") else "See the governed check record.")
        if dq11 else "No governed DQ-C11 record was supplied."
    )

    sections: dict[str, dict] = {}

    # ---------------------------------------------------------
    # WORKFORCE
    # ---------------------------------------------------------

    w = outputs["Workforce"]

    workforce_rows = [
        ["Headcount", _number(w.get("headcount"))],
        ["Opening headcount", _number(w.get("opening"))],
        ["Headcount change", _number(w.get("change"))],
        [
            "Hires",
            "Privacy Suppressed"
            if w.get("hires") is None
            else _number(w.get("hires")),
        ],
        [
            "Exits",
            "Privacy Suppressed"
            if w.get("exits") is None
            else _number(w.get("exits")),
        ],
    ]

    workforce_blocks = [
        _block(
            "Workforce Headline Metrics",
            ["Metric", "Value"],
            workforce_rows,
        )
    ]

    dimensions = {
        "department_name": "Department Distribution",
        "location_tier": "Location Distribution",
        "work_mode": "Work Mode Distribution",
        "employee_level": "Employee Level Distribution",
    }

    for dimension, title in dimensions.items():
        records = w.get("distributions", {}).get(dimension, [])

        _append_if_present(
            workforce_blocks,
            _records_block(
                title,
                records,
                [
                    ("Category", "label"),
                    ("Employee Count", "value"),
                ],
                chart_title=title,
                chart_category="Category",
                chart_series=["Employee Count"],
            ),
        )

    sections["Workforce"] = _section(
        ["Metric", "Value"],
        workforce_rows,
        notes=(
            "Hires and exits are privacy-suppressed where the governed "
            "service returned no value. They must not be interpreted as zero. "
            "Workforce and payroll populations may differ."
        ),
        status="AVAILABLE",
        blocks=workforce_blocks,
    )

    # ---------------------------------------------------------
    # PAYROLL
    # ---------------------------------------------------------

    p = outputs["Payroll"]
    totals = p.get("totals", {})

    payroll_rows = [
        ["Gross payroll", _number(totals.get("gross"))],
        ["Net payroll", _number(totals.get("net"))],
        ["Employer cost", _number(totals.get("employer"))],
        ["Payroll employees", _number(totals.get("payroll_employees"))],
        [
            "Employer cost per employee",
            _number(totals.get("cost_per_employee")),
        ],
    ]

    payroll_blocks = [
        _block(
            "Payroll Summary",
            ["Metric", "Value"],
            payroll_rows,
        )
    ]

    payroll_comparison = p.get("comparison", [])

    _append_if_present(
        payroll_blocks,
        _records_block(
            "Department Payroll Comparison",
            payroll_comparison,
            [
                ("Department", "label"),
                ("Gross Payroll", "gross"),
                ("Net Payroll", "net"),
                ("Employer Cost", "employer"),
                ("Cost per Employee", "cost_per_employee"),
                ("Employees Paid", "payroll_employees"),
            ],
            chart_title="Employer Cost by Department",
            chart_category="Department",
            chart_series=["Employer Cost"],
        ),
    )

    reconciliation = p.get("reconciliation", {})

    _append_if_present(
        payroll_blocks,
        _records_block(
            "Payroll Reconciliation",
            reconciliation.get("rows", []),
            [
                ("Period", "period"),
                ("Metric", "metric"),
                ("Calculated", "calculated"),
                ("Reference", "reference"),
                ("Difference", "difference"),
                ("Status", "status"),
            ],
        ),
    )

    sections["Payroll"] = _section(
        ["Metric", "Value"],
        payroll_rows,
        notes=(
            f"Service status: {p.get('status')}; "
            f"global gate: {p.get('global_gate')}. "
            f"Reconciliation status: {reconciliation.get('status', 'Not supplied')}."
        ),
        status="AVAILABLE",
        blocks=payroll_blocks,
    )

    # ---------------------------------------------------------
    # BUDGET
    # ---------------------------------------------------------

    b = outputs["Budget"]
    budget_comparison = b.get("comparison", [])

    budget_rows = [
        [
            row.get("label"),
            _number(row.get("actual")),
            _number(row.get("budget")),
            _number(row.get("variance")),
            _number(row.get("variance_pct")),
            row.get("classification"),
        ]
        for row in budget_comparison
    ]

    budget_blocks = []

    _append_if_present(
        budget_blocks,
        _records_block(
            "Department Budget Comparison",
            budget_comparison,
            [
                ("Department", "label"),
                ("Actual", "actual"),
                ("Budget", "budget"),
                ("Variance", "variance"),
                ("Variance %", "variance_pct"),
                ("Classification", "classification"),
            ],
            chart_title="Department Budget Variance",
            chart_category="Department",
            chart_series=["Variance"],
        ),
    )

    _append_if_present(
        budget_blocks,
        _records_block(
            "Budget KPI Scorecard",
            b.get("scorecard", []),
            [
                ("Department", "label"),
                ("Month", "month"),
                ("KPI", "kpi"),
                ("Metric", "metric"),
                ("Actual", "actual"),
                ("Target", "target"),
                ("Status", "status"),
                ("Reason", "reason"),
            ],
        ),
    )

    recommendations = b.get("recommendations", [])

    _append_if_present(
        budget_blocks,
        _records_block(
            "Budget Recommendations",
            recommendations,
            [
                ("Department", "department"),
                ("Overspend", "overspend"),
                ("Variance %", "variance_pct"),
                ("Recommendation", "text"),
            ],
        ),
    )

    budget_reconciliation = b.get("reconciliation", {})

    if isinstance(budget_reconciliation, Mapping):
        reconciliation_rows = [
            [
                key,
                str(value) if isinstance(value, (dict, list)) else _number(value),
            ]
            for key, value in budget_reconciliation.items()
        ]

        if reconciliation_rows:
            budget_blocks.append(
                _block(
                    "Budget Reconciliation",
                    ["Field", "Value"],
                    reconciliation_rows,
                )
            )

    sections["Budget"] = _section(
        [
            "Department",
            "Actual",
            "Budget",
            "Variance",
            "Variance %",
            "Classification",
        ],
        budget_rows,
        notes=(
            f"Service status: {b.get('status')}; "
            f"global gate: {b.get('global_gate')}. "
            "Recommendations are hypotheses, not established causes."
        ),
        status="AVAILABLE",
        blocks=budget_blocks,
    )

    # ---------------------------------------------------------
    # PROFIT AND LOSS
    # ---------------------------------------------------------

    pnl = outputs["Profit and Loss"]
    pnl_totals = pnl.get("totals", {})

    pnl_rows = [
        ["Revenue", _number(pnl_totals.get("revenue"))],
        ["Other income", _number(pnl_totals.get("other_income"))],
        ["Expenses", _number(pnl_totals.get("expenses"))],
        ["Profit", _number(pnl_totals.get("profit"))],
        ["Profit margin %", _number(pnl_totals.get("margin_pct"))],
    ]

    pnl_blocks = [
        _block(
            "Profit and Loss Summary",
            ["Metric", "Value"],
            pnl_rows,
        )
    ]

    performance_rows = [
        ["Revenue", _number(pnl_totals.get("revenue"))],
        ["Expenses", _number(pnl_totals.get("expenses"))],
        ["Profit", _number(pnl_totals.get("profit"))],
    ]

    pnl_blocks.append(
        _block(
            "Financial Performance",
            ["Metric", "Amount"],
            performance_rows,
            chart=_chart(
                "Financial Performance",
                "Metric",
                ["Amount"],
                performance_rows,
                ["Metric", "Amount"],
            ),
        )
    )

    _append_if_present(
        pnl_blocks,
        _records_block(
            "Expense Categories",
            pnl.get("categories", []),
            [
                ("Account Code", "account_code"),
                ("Expense Category", "account_name"),
                ("Amount", "amount"),
                ("Source Rows", "source_rows"),
                ("Share %", "share_pct"),
            ],
            chart_title="Expenses by Category",
            chart_category="Expense Category",
            chart_series=["Amount"],
        ),
    )

    _append_if_present(
        pnl_blocks,
        _records_block(
            "Top Vendors",
            pnl.get("top_vendors", []),
            [
                ("Vendor", "vendor_name"),
                ("Amount", "amount"),
                ("Source Rows", "source_rows"),
                ("Rank", "rank"),
                ("Share %", "share_pct"),
            ],
            chart_title="Top Vendor Spending",
            chart_category="Vendor",
            chart_series=["Amount"],
        ),
    )

    _append_if_present(
        pnl_blocks,
        _records_block(
            "Bill to Ledger Bridge",
            pnl.get("bill_ledger_bridge", []),
            [
                ("Month", "month"),
                ("Category Account", "category_account"),
                ("Bills", "bills"),
                ("Ledger", "ledger"),
                ("Bill Rows", "bill_rows"),
                ("Matched Rows", "matched_rows"),
                ("Difference", "difference"),
                ("Status", "status"),
            ],
        ),
    )

    _append_if_present(
        pnl_blocks,
        _records_block(
            "Financial Headline Tie-Out",
            pnl.get("tie_out", []),
            [
                ("Metric", "metric"),
                ("Period", "period"),
                ("Calculated", "calculated"),
                ("Reference", "reference"),
                ("Difference", "absolute_difference"),
                ("Status", "status"),
                ("Reason", "reason"),
            ],
        ),
    )

    reference = pnl.get("reference", {})

    sections["Profit and Loss"] = _section(
        ["Metric", "Value"],
        pnl_rows,
        notes=(
            f"Global gate: {pnl.get('global_gate')}. "
            f"Financial headline reference tie-out: "
            f"{reference.get('status', 'Not supplied')} — "
            f"{reference.get('reason', 'No reference detail')}. "
            "A blocked reference tie-out is not itself a data mismatch."
        ),
        status="AVAILABLE",
        blocks=pnl_blocks,
    )

    # ---------------------------------------------------------
    # RECEIVABLES
    # ---------------------------------------------------------

    r = outputs["Receivables"]
    receivables_totals = r.get("totals", {})

    receivables_rows = [
        ["Open receivables", _number(receivables_totals.get("open"))],
        ["Overdue receivables", _number(receivables_totals.get("overdue"))],
        ["Overdue share %", _number(receivables_totals.get("overdue_share"))],
        ["Average days", _number(receivables_totals.get("average_days"))],
        ["Cash in", _number(receivables_totals.get("cash_in"))],
        ["Cash out", _number(receivables_totals.get("cash_out"))],
        ["Net cash movement", _number(receivables_totals.get("net"))],
    ]

    receivables_blocks = [
        _block(
            "Receivables Summary",
            ["Metric", "Value"],
            receivables_rows,
        )
    ]

    _append_if_present(
        receivables_blocks,
        _records_block(
            "Receivables Ageing",
            r.get("ageing", []),
            [
                ("Ageing Bucket", "bucket"),
                ("Amount", "amount"),
                ("Invoices", "invoices"),
                ("Share %", "share_pct"),
            ],
            chart_title="Receivables by Ageing Bucket",
            chart_category="Ageing Bucket",
            chart_series=["Amount"],
        ),
    )

    _append_if_present(
        receivables_blocks,
        _records_block(
            "Collection Priority",
            r.get("priority", []),
            [
                ("Client", "client_name"),
                ("Overdue Balance", "overdue_balance"),
                ("Overdue Invoices", "overdue_count"),
                ("Oldest Days", "oldest_days"),
                ("Rank", "rank"),
                ("Overdue Share %", "overdue_share"),
            ],
            chart_title="Collection Priority by Overdue Balance",
            chart_category="Client",
            chart_series=["Overdue Balance"],
        ),
    )

    cash_rows = [
        ["Cash in", _number(receivables_totals.get("cash_in"))],
        ["Cash out", _number(receivables_totals.get("cash_out"))],
        ["Interest", _number(receivables_totals.get("interest"))],
        ["Bank movement", _number(receivables_totals.get("bank_movement"))],
        ["Net movement", _number(receivables_totals.get("net"))],
    ]

    receivables_blocks.append(
        _block(
            "Cash Movement Summary",
            ["Metric", "Amount"],
            cash_rows,
        )
    )

    ageing_difference = r.get("reconciliation_difference")
    receivables_blocks.append(
        _block(
            "Receivables Reconciliation",
            ["Check", "Value"],
            [["Ageing reconciliation difference", _number(ageing_difference)]],
        )
    )

    sections["Receivables"] = _section(
        ["Metric", "Value"],
        receivables_rows,
        notes=(
            f"Ageing and collection priority are a snapshot as of "
            f"{r.get('cutoff')}; global gate: {r.get('global_gate')}. "
            "This is a cutoff snapshot, not a historical monthly trend."
        ),
        status="AVAILABLE",
        blocks=receivables_blocks,
    )

    # ---------------------------------------------------------
    # GOVERNANCE AND REPORT METADATA
    # ---------------------------------------------------------

    quality = w["quality"]

    global_block = any(
        str(outputs[name].get("global_gate", "")).upper() == "BLOCK"
        for name in REPORT_SECTIONS
        if isinstance(outputs.get(name), Mapping)
    )

    metadata = {
        "data_cutoff": str(
            r.get("cutoff")
            or p.get("cutoff")
            or reporting_month.isoformat()
        ),
        "overall_status": "BLOCK" if global_block else str(
            w.get("status", "NOT CERTIFIED")
        ),
        "generation": str(
            (w.get("provenance") if isinstance(w.get("provenance"), str) else w.get("provenance", {}).get("generation", "Not supplied") if isinstance(w.get("provenance"), dict) else "Not supplied")
        ),
        "dq_pass": quality.get("PASS", "Not supplied"),
        "dq_fail": quality.get("FAIL", "Not supplied"),
        "dq_error": quality.get("ERROR", "Not supplied"),
        "dq_not_evaluated": quality.get("NOT_EVALUATED", "Not supplied"),
        "dq_checks": [dict(check) for check in quality_checks],
        "certification": "Owner preview; not production certified",
        "service_cutoffs": (
            f"Payroll period cutoff: {p.get('cutoff', 'Not supplied')}; "
            f"Receivables snapshot: {r.get('cutoff', 'Not supplied')}"
        ),
        "source_service_statuses": "; ".join(
            f"{name}: {outputs[name].get('status', 'Not supplied')}"
            for name in REPORT_SECTIONS
        ),
        "limitations": " ".join(part for part in [
            f"Global data-quality gate is {('BLOCK' if global_block else w.get('status', 'NOT CERTIFIED'))}.",
            f"DQ-C11 status is {dq11_status}: {dq11_reason}",
            "Workforce hires and exits are privacy-suppressed." if w.get("hires") is None or w.get("exits") is None else "",
            "Workforce headcount and payroll employee counts have different population definitions.",
            f"P&L headline reference tie-out is {reference.get('status', 'Not supplied')}: {reference.get('reason', 'No reference detail')}.",
            f"Receivables ageing and priority are a cutoff snapshot as of {r.get('cutoff')}, not a historical monthly trend.",
        ] if part),
        "executive_kpis": [
            {"label": "Month-end headcount", "value": _number(w.get("headcount")), "number_format": "#,##0", "note": "Governed workforce output"},
            {"label": "Employer payroll cost", "value": _number(totals.get("employer")), "number_format": '"INR "#,##0.00', "note": "Governed payroll service"},
            {"label": "Net profit", "value": _number(pnl_totals.get("profit")), "number_format": '"INR "#,##0.00', "note": "Governed P&L service"},
            {"label": "Overdue receivables", "value": _number(receivables_totals.get("overdue")), "number_format": '"INR "#,##0.00', "note": "Snapshot only; not a trend"},
        ],
        "executive_takeaways": [
            f"Governance remains {('BLOCK' if global_block else str(w.get('status', 'NOT CERTIFIED')))}: "
            f"{quality.get('PASS', 0)} PASS / {quality.get('FAIL', 0)} FAIL / "
            f"{quality.get('ERROR', 0)} ERROR / {quality.get('NOT_EVALUATED', 0)} NOT_EVALUATED.",
            f"DQ-C11 current-feed evaluation is {dq11_status}: {dq11_reason}",
            f"Receivables are a cutoff snapshot as of {r.get('cutoff')}; no monthly trend is implied.",
            f"Financial headline reference tie-out: {reference.get('status', 'Not supplied')} because the source headline reference is unavailable.",
        ],
    }

    return sections, metadata
