"""Anomaly reference, consistency and approved reason-code validation."""

import csv
import json

import duckdb
import pandas as pd
import pytest
from openpyxl import load_workbook

from src.contracts import APPROVED_ANOMALY_REASON_CODES, ColumnContract as C
from src.etl import ROOT, run_pipeline
from src.validation import read_csv, validate


REASON_CODES = {
    "FREQUENT_LATE", "GROSS_ABOVE_NORM", "GROSS_BELOW_EXPECTED",
    "LONG_UNPAID_ABSENCE", "NEGATIVE_NET_PAY", "NO_ATTENDANCE",
    "OVERTIME_ABOVE_CAP", "PATTERN_SHIFT", "PF_NOT_DEDUCTED",
    "STATISTICAL_OUTLIER", "ZERO_PAY",
}
REFERENCE_RULES = [
    C("source_dataset", "string", False,
      "attendance_monthly_features | payroll_monthly_features"),
    C("record_id", "string", False, "exists in source dataset"),
    C("employee_id", "string", False, "exists in dim_employee"),
    C("period", "date", False, "month end or start date"),
]


@pytest.fixture
def reference_context():
    return {
        "fact_attendance_monthly": pd.DataFrame({
            "attendance_fact_id": ["FA-00001"], "employee_id": ["E1"],
            "period_end_date": ["2026-01-31"],
        }),
        "fact_payroll": pd.DataFrame({
            "payroll_item_id": ["PI-000001"], "employee_id": ["E1"],
            "period_end_date": ["2026-01-31"],
        }),
        "dim_employee": pd.DataFrame({"employee_id": ["E1", "E2"]}),
    }


@pytest.fixture(params=[
    ("attendance_monthly_features", "AF-00001", "fact_attendance_monthly", "attendance_fact_id"),
    ("payroll_monthly_features", "PI-000001", "fact_payroll", "payroll_item_id"),
], ids=["attendance", "payroll"])
def anomaly_case(request):
    return request.param


def anomaly_source(make_csv, case, **changes):
    row = dict(source_dataset=case[0], record_id=case[1], employee_id="E1", period="2026-01-01")
    row.update(changes)
    return read_csv(make_csv(list(row), [list(row.values())]))


@pytest.mark.parametrize("period", ["2026-01-01", "2026-01-31"])
def test_reference_accepts_same_month_and_preserves_ids(make_csv, reference_context, anomaly_case, period):
    source = anomaly_source(make_csv, anomaly_case, period=period)
    before = source.frame.copy(deep=True)
    context_before = {table: frame.copy(deep=True) for table, frame in reference_context.items()}
    result = validate(source, REFERENCE_RULES, reference_context)
    assert result.accepted == [0] and not result.reasons[0]
    assert result.typed["record_id"] == [anomaly_case[1]]
    pd.testing.assert_frame_equal(source.frame, before)
    for table, frame in context_before.items():
        pd.testing.assert_frame_equal(reference_context[table], frame)
    assert not any(w.startswith("NOT_VERIFIED") for w in result.warnings)


@pytest.mark.parametrize("record_id,reason", [
    ("", "NULL: record_id"), ("   ", "NULL: record_id"),
    ("AF-99999", "reference not found"), ("FA-00001", "expected AF-"),
    ("PI-000001", "expected AF-"), ("AF-", "expected AF-"),
    ("af-00001", "expected AF-"), (" AF-00001", "expected AF-"),
    ("AF-00001 ", "reference not found"),
])
def test_attendance_invalid_references(make_csv, reference_context, record_id, reason):
    case = ("attendance_monthly_features", "AF-00001")
    result = validate(anomaly_source(make_csv, case, record_id=record_id), REFERENCE_RULES, reference_context)
    assert result.rejected == [0]
    assert any(reason in r for r in result.reasons[0])


@pytest.mark.parametrize("record_id,reason", [
    ("", "NULL: record_id"), ("PI-999999", "reference not found"),
    ("AF-00001", "expected PI-"), ("PF-000001", "expected PI-"),
])
def test_payroll_invalid_references(make_csv, reference_context, record_id, reason):
    case = ("payroll_monthly_features", "PI-000001")
    result = validate(anomaly_source(make_csv, case, record_id=record_id), REFERENCE_RULES, reference_context)
    assert result.rejected == [0]
    assert any(reason in r for r in result.reasons[0])


@pytest.mark.parametrize("dataset", ["", "unknown", "Attendance_monthly_features"])
def test_unknown_source_has_no_fallback_mapping(make_csv, reference_context, dataset):
    result = validate(anomaly_source(make_csv, (dataset, "AF-00001")), REFERENCE_RULES, reference_context)
    assert result.rejected == [0]
    assert any("no reference mapping" in r for r in result.reasons[0])


@pytest.mark.parametrize("employee,reason", [
    ("E2", "employee_id mismatch"), ("", "NULL: employee_id"),
    ("missing", "does not satisfy exists in dim_employee"),
])
def test_anomaly_employee_consistency(make_csv, reference_context, anomaly_case, employee, reason):
    result = validate(anomaly_source(make_csv, anomaly_case, employee_id=employee), REFERENCE_RULES, reference_context)
    assert result.rejected == [0]
    assert any(reason in r for r in result.reasons[0])


@pytest.mark.parametrize("period,reason", [
    ("2026-02-01", "period month mismatch"),
    ("2025-01-31", "period month mismatch"),
    ("2026-01-02", "must be month start or month end"),
    ("2026-02-30", "TYPE: period"), ("", "NULL: period"),
])
def test_anomaly_period_consistency(make_csv, reference_context, anomaly_case, period, reason):
    result = validate(anomaly_source(make_csv, anomaly_case, period=period), REFERENCE_RULES, reference_context)
    assert result.rejected == [0]
    assert any(reason in r for r in result.reasons[0])


@pytest.mark.parametrize("field,value,reason", [
    ("employee_id", "", "employee_id is missing"),
    ("period_end_date", "", "period_end_date is missing or invalid"),
    ("period_end_date", "2026-02-30", "period_end_date is missing or invalid"),
    ("period_end_date", "2026-1-31", "period_end_date is missing or invalid"),
])
def test_invalid_reference_consistency_fields(make_csv, reference_context, anomaly_case, field, value, reason):
    reference_context[anomaly_case[2]].loc[0, field] = value
    result = validate(anomaly_source(make_csv, anomaly_case), REFERENCE_RULES, reference_context)
    assert result.rejected == [0]
    assert any(reason in r for r in result.reasons[0])


@pytest.mark.parametrize("conflicting", [False, True])
def test_duplicate_reference_ids_are_ambiguous(make_csv, reference_context, anomaly_case, conflicting):
    table = anomaly_case[2]
    duplicate = reference_context[table].copy()
    if conflicting:
        duplicate.loc[0, "employee_id"] = "E2"
        duplicate.loc[0, "period_end_date"] = "2026-02-28"
    reference_context[table] = pd.concat([reference_context[table], duplicate], ignore_index=True)
    # Include two affected anomaly rows: every occurrence must fail, even when
    # one of the duplicated reference rows matches employee and month exactly.
    source = anomaly_source(make_csv, anomaly_case)
    source = read_csv(make_csv(list(source.frame.columns), source.values * 2))
    result = validate(source, REFERENCE_RULES, reference_context)
    assert result.rejected == [0, 1]
    assert all(any("ambiguous reference" in r for r in reasons) for reasons in result.reasons)


@pytest.mark.parametrize("missing", ["table", "key", "employee_id", "period_end_date"])
def test_missing_reference_schema_fails_closed(make_csv, reference_context, anomaly_case, missing):
    table, key = anomaly_case[2:]
    if missing == "table":
        del reference_context[table]
    else:
        reference_context[table] = reference_context[table].drop(columns=[key if missing == "key" else missing])
    with pytest.raises(ValueError, match=f"Contract reference missing: {table}"):
        validate(anomaly_source(make_csv, anomaly_case), REFERENCE_RULES, reference_context)


def test_reference_consistency_accumulates_failures(make_csv, reference_context, anomaly_case):
    source = anomaly_source(make_csv, anomaly_case, employee_id="E2", period="2026-02-01")
    result = validate(source, REFERENCE_RULES, reference_context)
    assert result.rejected == [0]
    assert any("employee_id mismatch" in r for r in result.reasons[0])
    assert any("period month mismatch" in r for r in result.reasons[0])


@pytest.mark.parametrize("code", sorted(REASON_CODES))
def test_approved_reason_code_membership(make_csv, code):
    result = validate(read_csv(make_csv(["reason_code"], [[code]])),
                      [C("reason_code", "string", False, "one of the published codes")])
    assert result.accepted == [0]
    assert any(w.startswith("APPROVED_ASSUMPTION") for w in result.warnings)


@pytest.mark.parametrize("code", ["UNKNOWN", "NEW_REASON", "no_attendance", "NO_ATTENDANCE ", " NO_ATTENDANCE", "", "   "])
def test_unknown_or_blank_reason_code_fails(make_csv, code):
    result = validate(read_csv(make_csv(["reason_code"], [[code]])),
                      [C("reason_code", "string", False, "one of the published codes")])
    assert result.rejected == [0]
    assert any(("NULL: reason_code" if not code.strip() else "unknown reason_code") in r for r in result.reasons[0])


def test_supplied_reference_relationships_and_reason_codes():
    """Independently reproduce the supplied relationships without config lookup."""
    source = read_csv(ROOT / "03_Data/csv/fact_anomaly.csv")
    assert set(source.frame.reason_code) == REASON_CODES == APPROVED_ANOMALY_REASON_CODES
    assert len(REASON_CODES) == 11
    assert len(source.frame) == 405 and source.frame.result_id.is_unique
    assert not source.frame.duplicated(["source_dataset", "record_id"]).any()
    for dataset, table, key, count in [
        ("attendance_monthly_features", "fact_attendance_monthly", "attendance_fact_id", 221),
        ("payroll_monthly_features", "fact_payroll", "payroll_item_id", 184),
    ]:
        refs = read_csv(ROOT / "03_Data/csv" / f"{table}.csv").frame
        assert refs[key].is_unique and refs[key].str.strip().ne("").all()
        anomalies = source.frame.loc[source.frame.source_dataset == dataset].copy()
        assert len(anomalies) == count
        if table == "fact_attendance_monthly":
            assert anomalies.record_id.str.fullmatch(r"AF-[0-9]{5}").all()
            anomalies["mapped_id"] = "FA-" + anomalies.record_id.str[3:]
        else:
            assert anomalies.record_id.str.fullmatch(r"PI-[0-9]{6}").all()
            anomalies["mapped_id"] = anomalies.record_id
        merged = anomalies.merge(refs, left_on="mapped_id", right_on=key,
                                 how="left", validate="many_to_one", indicator=True)
        assert merged._merge.eq("both").all()
        assert merged.employee_id_x.eq(merged.employee_id_y).all()
        assert pd.to_datetime(merged.period).dt.to_period("M").eq(
            pd.to_datetime(merged.period_end_date).dt.to_period("M")).all()
        assert merged.period_key.eq(merged.date_key).all()


def test_anomaly_quarantine_persistence_and_repeatability(fixture_project):
    """Exercise real contract rules through raw/clean/quarantine publication."""
    source_dir = fixture_project["source_dir"]
    contracts_path = source_dir / "data_contracts.csv"
    contract_rows = read_csv(contracts_path).values
    official = read_csv(ROOT / "03_Data/csv/data_contracts.csv")
    contract_rows = [row for row in contract_rows if "(fact_anomaly)" not in row[0]] + [
        row for row in official.values if "(fact_anomaly)" in row[0]]
    def write(table, header, rows):
        with (source_dir / f"{table}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
    write("data_contracts", official.frame.columns, contract_rows)
    book = load_workbook(fixture_project["workbook"])
    sheet = book["data_contracts"]
    sheet.delete_rows(2, sheet.max_row)
    for row in contract_rows:
        sheet.append(row)
    book.save(fixture_project["workbook"])
    book.close()
    header = [row[1] for row in contract_rows if "(fact_anomaly)" in row[0]]
    valid = dict(zip(header, ["AN-0001", "attendance_monthly_features", "AF-00001", "E1", "2026-01-01",
                              "0.5", "Y", "NO_ATTENDANCE", "Test", "", "iforest-attendance-0.1", "2026-02-01 02:00:00"]))
    rows = []
    for i, changes in enumerate([
        {}, {"source_dataset": "payroll_monthly_features", "record_id": "PI-000001"},
        {"record_id": "AF-99999"}, {"employee_id": "E2"}, {"period": "2026-02-01"},
        {"reason_code": "UNKNOWN"}, {"record_id": "AF-00002"},
    ], 1):
        row = valid | changes | {"result_id": f"AN-{i:04d}"}
        rows.append([row[c] for c in header])
    write("fact_anomaly", header, rows)
    write("fact_attendance_monthly", ["attendance_fact_id", "employee_id", "period_end_date"], [
        ["FA-00001", "E1", "2026-01-31"], ["FA-00002", "E1", "2026-01-31"], ["FA-00002", "E2", "2026-02-28"]])
    write("fact_payroll", ["payroll_item_id", "employee_id", "period_end_date"], [["PI-000001", "E1", "2026-01-31"]])
    write("dim_employee", ["employee_id"], [["E1"], ["E2"]])
    first = run_pipeline(**fixture_project)
    second = run_pipeline(**fixture_project)
    assert first["status"] == second["status"] == "SUCCESS_WITH_WARNINGS"
    assert first["tables"] == second["tables"]
    summary = next(t for t in second["tables"] if t["table"] == "fact_anomaly")
    assert (summary["rows_in"], summary["rows_passed"], summary["rows_quarantined"], summary["discrepancy"]) == (7, 2, 5, 0)
    assert summary["status"] == "VALIDATED"
    with duckdb.connect(str(fixture_project["database"])) as con:
        assert con.execute("SELECT record_id FROM clean.fact_anomaly ORDER BY result_id").fetchall() == [("AF-00001",), ("PI-000001",)]
        assert con.execute("SELECT record_id FROM raw.fact_anomaly ORDER BY _pq_record_number").fetchall() == [(r[2],) for r in rows]
        rejected = con.execute("SELECT record_id, _pq_errors_json, _pq_original_json FROM quarantine.fact_anomaly ORDER BY _pq_record_number").fetchall()
        for (record_id, reasons, original), expected in zip(rejected, ["reference not found", "employee_id mismatch", "period month mismatch", "unknown reason_code", "ambiguous reference"]):
            assert any(expected in r for r in json.loads(reasons))
            assert json.loads(original)["values"][2] == record_id
        assert con.execute("SELECT count(*) FROM audit.table_counts WHERE discrepancy != 0 OR rows_in != rows_passed + rows_quarantined").fetchone()[0] == 0
