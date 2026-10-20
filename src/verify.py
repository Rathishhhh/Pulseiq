"""Generate real PQ-01 evidence: two loads, content hashes and reconciliation."""

import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path

import duckdb
from openpyxl import load_workbook

from .contracts import SOURCE_TABLES
from .database import quote
from .etl import ROOT, run_pipeline, sha256, source_hashes
from .validation import read_csv


def snapshot(database):
    result = {}
    with duckdb.connect(str(database), read_only=True) as con:
        for schema, table in con.execute("SELECT table_schema, table_name FROM information_schema.tables WHERE table_schema IN ('raw','clean','quarantine') ORDER BY 1,2").fetchall():
            columns = [row[0] for row in con.execute(f"DESCRIBE {quote(schema)}.{quote(table)}").fetchall()
                       if row[0] not in {"_pq_run_id", "_pq_processed_at"}]
            projection = ", ".join(quote(c) for c in columns)
            rows = con.execute(f"SELECT {projection} FROM {quote(schema)}.{quote(table)} ORDER BY ALL").fetchall()
            digest = hashlib.sha256(json.dumps(rows, default=str, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
            result[f"{schema}.{table}"] = {"rows": len(rows), "sha256": digest, "columns": columns}
    return result


def equivalent(excel, exported):
    if excel is None:
        return exported == ""
    if isinstance(excel, datetime):
        try:
            if len(exported) == 10:
                return excel.time().isoformat() == "00:00:00" and excel.date() == date.fromisoformat(exported)
            return excel == datetime.fromisoformat(exported)
        except ValueError:
            return False
    if isinstance(excel, date):
        return exported == excel.isoformat()
    if isinstance(excel, (int, float, Decimal)):
        try:
            return Decimal(str(excel)) == Decimal(exported)
        except InvalidOperation:
            return False
    return str(excel) == exported


def compare_workbook(source_dir, workbook):
    """Read only allowlisted source sheets; report every structural difference."""
    book = load_workbook(workbook, read_only=True, data_only=True)
    result = {}
    try:
        for table in SOURCE_TABLES:
            source = read_csv(source_dir / f"{table}.csv")
            sheet = book[table]
            iterator = sheet.iter_rows(values_only=True)
            header = next(iterator)
            count, differences, examples = 0, 0, []
            for i, row in enumerate(iterator):
                count += 1
                if i >= len(source.values):
                    differences += 1
                    continue
                for column, (excel, exported) in enumerate(zip(row, source.values[i])):
                    if not equivalent(excel, exported):
                        differences += 1
                        examples.append({"record": i + 1, "column": header[column], "excel": str(excel), "csv": exported})
            result[table] = {"csv_rows": len(source.values), "workbook_rows": count,
                             "csv_columns": len(source.frame.columns), "workbook_columns": len(header),
                             "header_matches": list(header) == list(source.frame.columns),
                             "value_differences": differences, "examples": examples}
    finally:
        book.close()
    return result


def main():
    source_dir = ROOT / "03_Data/csv"
    database = ROOT / "data/pulseiq.duckdb"
    log_dir = ROOT / "data/logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    before = source_hashes(source_dir)
    # Named official files only; never enumerate or read the answer-key directory.
    kit = ROOT.parent / "official working kit"
    references = [kit / name for name in ("00_START_HERE.html", "01_Project_Overview.html", "02_Task_Playbook.html", "05_Starter/load_to_duckdb.py", "05_Starter/requirements.txt", "07_Working_Templates/README_TEMPLATE.md", "07_Working_Templates/DAILY_LOG.md")]
    kit_before = {str(p): sha256(p) for p in references}
    comparison = compare_workbook(source_dir, source_dir.parent / "PulseIQ_Dataset.xlsx")
    first = run_pipeline()
    if first["status"] == "FAILED":
        raise RuntimeError(f"First ETL failed: {first['error']}")
    first_snapshot = snapshot(database)
    second = run_pipeline()
    if second["status"] == "FAILED":
        raise RuntimeError(f"Second ETL failed: {second['error']}")
    second_snapshot = snapshot(database)
    after = source_hashes(source_dir)
    kit_after = {str(p): sha256(p) for p in references}
    reconciliation = all(s["rows_in"] == s["rows_passed"] + s["rows_quarantined"] and s["discrepancy"] == 0 for s in second["tables"])
    with duckdb.connect(str(database), read_only=True) as con:
        quarantine_examples = {}
        for table in ("fact_attrition_risk", "fact_task"):
            columns = [r[0] for r in con.execute(f"DESCRIBE quarantine.{quote(table)}").fetchall()]
            rows = con.execute(f"SELECT * FROM quarantine.{quote(table)} ORDER BY _pq_record_number LIMIT 3").fetchall()
            quarantine_examples[table] = [dict(zip(columns, row)) for row in rows]
        audited_runs = con.execute("SELECT run_id, status FROM audit.pipeline_runs WHERE run_id IN (?, ?) ORDER BY started_at", [first["run_id"], second["run_id"]]).fetchall()
    verified = (before == after and kit_before == kit_after and first_snapshot == second_snapshot and reconciliation)
    structural_match = all(v["header_matches"] and v["csv_rows"] == v["workbook_rows"] and v["csv_columns"] == v["workbook_columns"] for v in comparison.values())
    value_match = all(v["value_differences"] == 0 for v in comparison.values())
    evidence = {
        # Existing value differences are evidence, not ETL failures. CSV is the
        # raw input; the workbook remains authoritative for contract definitions.
        "verification_passed": verified and structural_match,
        "runs": audited_runs, "source_hashes_unchanged": before == after,
        "source_hashes_before": before, "source_hashes_after": after,
        "official_references_unchanged": kit_before == kit_after,
        "official_reference_hashes": kit_after,
        "repeatability_passed": first_snapshot == second_snapshot,
        "fingerprint_exclusions": ["_pq_run_id", "_pq_processed_at"],
        "first_snapshot": first_snapshot, "second_snapshot": second_snapshot,
        "reconciliation_passed": reconciliation,
        "workbook_csv_structure_matches": structural_match,
        "workbook_csv_values_match": value_match,
        "workbook_csv_comparison": comparison,
        "quarantine_examples": quarantine_examples,
        "limitations": ["Anomaly references use verified supplied attendance/payroll facts; feature datasets are not supplied.", "Anomaly reason_code membership uses the project-approved fixed 11-code list, not a published company-wide list.", "Two anomaly model labels are owner-approved exceptions.", "Tables without contracts are raw ingestion only."]}
    evidence_path = log_dir / "pq01_verification.json"
    evidence_path.write_text(json.dumps(evidence, indent=2, default=str), encoding="utf-8")
    with (log_dir / "row_count_summary.csv").open("w", encoding="utf-8", newline="") as handle:
        fields = ["table", "rows_in", "rows_passed", "rows_quarantined", "discrepancy", "status"]
        writer = csv.DictWriter(handle, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(second["tables"])
    print(f"SOURCE HASHES: {'PASS' if before == after else 'FAIL'}")
    print(f"OFFICIAL REFERENCE HASHES: {'PASS' if kit_before == kit_after else 'FAIL'}")
    print(f"WORKBOOK/CSV STRUCTURE: {'PASS' if structural_match else 'FAIL'}; VALUES: {'PASS' if value_match else 'SOURCE DIFFERENCES RECORDED'}")
    print(f"REPEATABILITY: {'PASS' if first_snapshot == second_snapshot else 'FAIL'} ({len(first_snapshot)} current tables; run/time metadata excluded)")
    print(f"RECONCILIATION: {'PASS' if reconciliation else 'FAIL'}")
    print(f"Evidence: {evidence_path}")
    return 0 if evidence["verification_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
