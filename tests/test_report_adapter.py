from datetime import date
from decimal import Decimal

import pytest

from src.report_adapter import adapt_service_outputs


def minimal_outputs():
    checks = [
        {"check_id": f"DQ-C{index:02d}", "status": "PASS", "violation_count": 0,
         "severity": "Critical", "error": None, "empty_accepted_inputs": []}
        for index in (*range(1, 11), 12, 13, 14)
    ]
    checks.append({"check_id": "DQ-C11", "status": "NOT_EVALUATED", "violation_count": 0,
                   "severity": "Warning", "error": "No accepted current inputs: fact_attrition_risk,fact_anomaly",
                   "empty_accepted_inputs": ["fact_attrition_risk", "fact_anomaly"]})
    return {
        "Workforce": {
            "headcount": 441, "opening": 427, "change": 14, "hires": None, "exits": None,
            "status": "VALIDATED_OWNER_PREVIEW_NOT_CERTIFIED",
            "quality": {"PASS": 13, "FAIL": 0, "ERROR": 0, "NOT_EVALUATED": 1},
            "quality_checks": checks,
            "distributions": {"department_name": [], "location_tier": [], "work_mode": [], "employee_level": []},
            "provenance": {"generation": "candidate-123"},
        },
        "Payroll": {
            "status": "PAYROLL_INTERNAL_REVIEW_NOT_PRODUCTION_CERTIFIED", "global_gate": "BLOCK",
            "cutoff": "2026-09-01",
            "totals": {"gross": Decimal("100"), "net": Decimal("90"), "employer": Decimal("110"),
                       "payroll_employees": 4, "cost_per_employee": Decimal("27.5")},
            "reconciliation": {"status": "MATCH", "rows": []},
            "comparison": [{"label": "Engineering", "gross": Decimal("100"), "net": Decimal("90"),
                            "employer": Decimal("110"), "cost_per_employee": Decimal("27.5"),
                            "payroll_employees": 4}],
        },
        "Budget": {"status": "INTERNAL_REVIEW", "global_gate": "BLOCK", "scorecard": [], "recommendations": [],
                   "comparison": [{"label": "Engineering", "actual": Decimal("90"),
                                   "budget": Decimal("100"), "variance": Decimal("-10"),
                                   "variance_pct": Decimal("-10"), "classification": "UNDERSPEND"}]},
        "Profit and Loss": {"global_gate": "BLOCK",
            "totals": {"revenue": Decimal("200"), "other_income": Decimal("5"),
                       "expenses": Decimal("100"), "profit": Decimal("105"), "margin_pct": Decimal("52.5")},
            "categories": [], "top_vendors": [],
            "reference": {"status": "BLOCKED", "reason": "README_HAS_NO_FINANCIAL_HEADLINES"}},
        "Receivables": {"global_gate": "BLOCK", "cutoff": "2026-09-30",
            "totals": {"open": Decimal("50"), "overdue": Decimal("10"), "overdue_share": Decimal("20"),
                       "average_days": Decimal("5"), "cash_in": Decimal("20"), "cash_out": Decimal("10"),
                       "net": Decimal("10")},
            "ageing": [], "priority": []},
    }


def test_maps_all_sections_and_governance_metadata():
    sections, metadata = adapt_service_outputs(minimal_outputs(), reporting_month=date(2026, 9, 1))
    assert set(sections) == {"Workforce", "Payroll", "Budget", "Profit and Loss", "Receivables"}
    assert metadata["overall_status"] == "BLOCK"
    assert metadata["generation"] == "candidate-123"
    assert "not production certified" in metadata["certification"].lower()
    assert all(section["status"] == "AVAILABLE" for section in sections.values())
    assert metadata["source_service_statuses"].startswith("Workforce:")
    assert len(metadata["dq_checks"]) == 14
    assert metadata["dq_checks"][-1]["check_id"] == "DQ-C11"
    assert "not a trend" in metadata["executive_kpis"][-1]["note"]


def test_privacy_suppressed_values_are_not_replaced_with_zero():
    sections, _ = adapt_service_outputs(minimal_outputs(), reporting_month=date(2026, 9, 1))
    workforce_values = dict(sections["Workforce"]["rows"])
    assert workforce_values["Hires"] == "Privacy Suppressed"
    assert workforce_values["Exits"] == "Privacy Suppressed"


def test_preserves_decimal_values_as_numeric_values():
    sections, _ = adapt_service_outputs(minimal_outputs(), reporting_month=date(2026, 9, 1))
    payroll_values = dict(sections["Payroll"]["rows"])
    assert payroll_values["Employer cost"] == 110.0


def test_requires_all_service_outputs():
    outputs = minimal_outputs()
    outputs.pop("Budget")
    with pytest.raises(ValueError, match="Missing service outputs"):
        adapt_service_outputs(outputs, reporting_month=date(2026, 9, 1))


def test_rejects_missing_nested_service_schema():
    outputs = minimal_outputs()
    del outputs["Payroll"]["totals"]
    with pytest.raises(ValueError, match="Payroll service output is missing required fields: totals"):
        adapt_service_outputs(outputs, reporting_month=date(2026, 9, 1))


def test_rejects_unknown_service_output():
    outputs = minimal_outputs() | {"Forecast": {}}
    with pytest.raises(ValueError, match="Unexpected service outputs"):
        adapt_service_outputs(outputs, reporting_month=date(2026, 9, 1))


def test_rejects_malformed_service_record():
    outputs = minimal_outputs()
    outputs["Payroll"]["comparison"] = ["not a service record"]
    with pytest.raises(ValueError, match="Payroll comparison row 1 must be a mapping"):
        adapt_service_outputs(outputs, reporting_month=date(2026, 9, 1))


def test_rejects_missing_required_record_column():
    outputs = minimal_outputs()
    del outputs["Payroll"]["comparison"][0]["employer"]
    with pytest.raises(ValueError, match="Payroll comparison row 1 is missing required fields: employer"):
        adapt_service_outputs(outputs, reporting_month=date(2026, 9, 1))


def test_rejects_quality_check_count_mismatch():
    outputs = minimal_outputs()
    outputs["Workforce"]["quality_checks"].pop()
    with pytest.raises(ValueError, match="do not reconcile"):
        adapt_service_outputs(outputs, reporting_month=date(2026, 9, 1))


def test_rejects_non_first_of_month():
    with pytest.raises(ValueError, match="first day"):
        adapt_service_outputs(minimal_outputs(), reporting_month=date(2026, 9, 12))
