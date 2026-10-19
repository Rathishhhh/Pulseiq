from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from src.contracts import ColumnContract as C
from src.validation import parse_value, read_csv, validate


def test_csv_preserves_literals_multiline_and_ragged_rows(make_csv):
    source = read_csv(make_csv(["id", "value"], [["001", "NA"], ["002", "a\nb"], ["003"], ["004", "x", "extra"]]))
    assert source.frame.iloc[0].tolist() == ["001", "NA"]
    assert source.frame.iloc[1]["value"] == "a\nb"
    assert source.values[-1] == ["004", "x", "extra"]
    assert source.line_ends == [2, 4, 5, 6]
    assert set(source.row_errors) == {2, 3}


@pytest.mark.parametrize("header", [[], ["id", "ID"], ["id", ""], ["_pq_run_id"]])
def test_unsafe_headers_are_rejected(make_csv, header):
    with pytest.raises(ValueError):
        read_csv(make_csv(header, []))


def test_missing_nullable_column_is_schema_failure(make_csv):
    source = read_csv(make_csv(["id"], [["1"]]))
    result = validate(source, [C("id", "int", False), C("optional", "string", True)])
    assert result.accepted == []
    assert result.schema_errors == ["SCHEMA_MISSING_COLUMN: optional"]
    assert "optional" not in source.frame.columns


def test_missing_column_in_empty_input_still_fails(make_csv):
    result = validate(read_csv(make_csv(["other"], [])), [C("id", "int", False)])
    assert result.schema_errors and not result.accepted


def test_empty_input_with_header_is_valid(make_csv):
    result = validate(read_csv(make_csv(["id"], [])), [C("id", "int", False)])
    assert not result.schema_errors and not result.rejected


def test_null_type_enum_and_multiple_reasons(make_csv):
    source = read_csv(make_csv(["id", "status", "score"], [["", "Invalid", "1.5"], ["1.1", "Done", "NaN"], ["2", "Done", "0.500"]]))
    result = validate(source, [C("id", "int", False), C("status", "string", False, "Done | To Do"), C("score", "decimal(4,3)", False, "0 to 1")])
    assert result.accepted == [2]
    assert len(result.reasons[0]) == 3
    assert any("NULL: id" in r for r in result.reasons[0])
    assert any("allowed values" in r for r in result.reasons[0])
    assert len(result.reasons[1]) == 2


@pytest.mark.parametrize("value,kind", [
    ("2026-02-30", "date"), ("2026-1-01", "date"), ("1.2345", "decimal(4,3)"),
    ("10.000", "decimal(4,3)"), ("inf", "decimal"), ("1.0", "int"),
    (str(2**63), "int"), ("2026-10-01 02:00:00+05:30", "timestamp"),
    ("2026-10-01", "timestamp"), ("YY", "char(1)"),
])
def test_invalid_types_do_not_coerce(value, kind):
    with pytest.raises(ValueError):
        parse_value(value, kind)


def test_exact_decimal_and_timestamp_parsing():
    assert parse_value("12345678901234567890123456789012345678", "decimal") == Decimal("12345678901234567890123456789012345678")
    assert parse_value("0.00000000000000000000000000000000000001", "decimal") == Decimal("1e-38")
    assert parse_value("1.2300", "decimal(4,3)") == Decimal("1.23")
    assert parse_value("2026-10-01T02:00:00Z", "timestamp").utcoffset().total_seconds() == 0
    assert parse_value("9999-12-31", "date") == date(9999, 12, 31)


def test_unexpected_columns_warn_without_rejecting(make_csv):
    source = read_csv(make_csv(["id", "extra"], [["1", "keep"]]))
    result = validate(source, [C("id", "int", False)])
    assert result.accepted == [0]
    assert result.warnings[0].startswith("UNEXPECTED_COLUMNS")
    assert source.frame.extra.tolist() == ["keep"]


def test_duplicates_reject_all_occurrences_and_bad_format(make_csv):
    result = validate(read_csv(make_csv(["task_id"], [["TASK-00001"], ["TASK-00001"], ["TASK-1"]])), [C("task_id", "string", False, "unique TASK-nnnnn")])
    assert result.rejected == [0, 1, 2]
    assert "duplicate" in result.reasons[0][0]
    assert "expected" in result.reasons[2][0]


def test_batch_dates_fail_without_guessing_majority(make_csv):
    source = read_csv(make_csv(["as_of_date"], [["2026-09-30"], ["2026-09-30"], ["2026-03-31"]]))
    result = validate(source, [C("as_of_date", "date", False, "same for the whole batch")])
    assert result.rejected == [0, 1, 2]


def test_forecast_ranges_and_calendar_rules(make_csv):
    source = read_csv(make_csv(["forecast_value", "lower_80", "upper_80", "forecast_month", "trained_through"], [["10", "11", "9", "2026-10-02", "2026-13"], ["10.2", "9.8", "10.5", "2026-10-01", "2026-09"]]))
    rules = [C("forecast_value", "decimal", False, ">= 0"), C("lower_80", "decimal", False, "<= forecast_value"), C("upper_80", "decimal", False, ">= forecast_value"), C("forecast_month", "date", False, "first day of month"), C("trained_through", "string", False, "YYYY-MM")]
    result = validate(source, rules)
    assert len(result.reasons[0]) == 4
    assert result.accepted == [1]


def test_task_conditional_dates_sprint_and_references(make_csv):
    header = ["team_id", "sprint_id", "assignee_employee_id", "created_date", "started_date", "completed_date", "due_date", "status"]
    source = read_csv(make_csv(header, [["bad", "SP-01", "EMP-1", "2026-01-05", "2026-01-04", "2026-01-03", "2026-01-09", "Done"], ["T1", "SP-01", "EMP-1", "2026-01-01", "", "", "2026-01-10", "Done"], ["T1", "SP-01", "EMP-1", "2026-01-01", "", "", "2026-01-10", "To Do"]]))
    context = {"dim_team": pd.DataFrame({"team_id": ["T1"]}), "dim_sprint": pd.DataFrame({"sprint_id": ["SP-01"], "end_date": ["2026-01-10"]}), "dim_employee": pd.DataFrame({"employee_id": ["EMP-1"]})}
    rules = [C("team_id", "string", False, "exists in dim_team"), C("sprint_id", "string", False, "exists in dim_sprint"), C("assignee_employee_id", "string", False, "exists in dim_employee"), C("created_date", "date", False, "<= started_date"), C("started_date", "date", True, "blank only when To Do"), C("completed_date", "date", True, "required when status = Done; >= started_date"), C("due_date", "date", False, "sprint end date"), C("status", "string", False)]
    result = validate(source, rules, context)
    assert result.accepted == [2]
    assert len(result.reasons[0]) == 4
    assert len(result.reasons[1]) == 2


def test_employee_active_as_of_and_all_scope(make_csv):
    source = read_csv(make_csv(["employee_id", "as_of_date", "department_id"], [["E1", "2026-09-30", "ALL"], ["E2", "2026-09-30", "D1"], ["missing", "2026-09-30", "bad"]]))
    context = {"dim_employee": pd.DataFrame({"employee_id": ["E1", "E1", "E2"], "hire_date": ["2020-01-01"] * 3, "exit_date": ["", "", "2026-03-31"]}), "dim_department": pd.DataFrame({"department_id": ["D1"]})}
    rules = [C("employee_id", "string", False, "exists in dim_employee and active"), C("as_of_date", "date", False), C("department_id", "string", False, "dept id or ALL")]
    result = validate(source, rules, context)
    assert result.accepted == [0]
    assert "not active" in result.reasons[1][0]
    assert len(result.reasons[2]) == 2


def test_anomaly_limitations_exception_and_utc(make_csv):
    source = read_csv(make_csv(["record_id", "reason_code", "model_version", "period", "source_dataset", "money_at_risk"], [["AF-1", "unknown", "iforest-attendance-0.1", "2026-01-01", "attendance_monthly_features", ""], ["AF-2", "unknown", "anything", "2026-01-02", "attendance_monthly_features", "1"]]))
    rules = [C("record_id", "string", False, "exists in source dataset"), C("reason_code", "string", False, "one of the published codes"), C("model_version", "string", False, "semantic version text"), C("period", "date", False, "month end or start date"), C("source_dataset", "string", False), C("money_at_risk", "decimal(14,2)", True, "blank for attendance rows")]
    result = validate(source, rules)
    assert result.accepted == [0]
    assert len(result.reasons[1]) == 3
    assert sum(w.startswith("NOT_VERIFIED") for w in result.warnings) == 2
    assert any(w.startswith("APPROVED_EXCEPTION") for w in result.warnings)


def test_missing_reference_and_unknown_rule_fail_explicitly(make_csv):
    source = read_csv(make_csv(["team_id"], [["T1"]]))
    with pytest.raises(ValueError, match="reference missing"):
        validate(source, [C("team_id", "string", False, "exists in dim_team")])
    with pytest.raises(ValueError, match="Unsupported contract rule"):
        validate(source, [C("team_id", "string", False, "invented rule")])
