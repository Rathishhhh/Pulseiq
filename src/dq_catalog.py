"""Allowlisted official quality metadata; no answer-key discovery."""

import csv
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from openpyxl import load_workbook

from .etl import ROOT


CHECK_IDS = tuple(f"DQ-C{i:02}" for i in range(1, 15))
SQL_DIR = ROOT / "sql/dq"
DECISION_VERSION = "pq03-v1"


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def load_catalog(source_dir=None, workbook=None):
    source_dir = Path(source_dir or ROOT / "03_Data/csv")
    workbook = Path(workbook or source_dir.parent / "PulseIQ_Dataset.xlsx")
    with (source_dir / "dq_checks_catalog.csv").open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        exported_header = tuple(reader.fieldnames or ())
        exported = list(reader)
    book = load_workbook(workbook, read_only=True, data_only=True)
    try:
        rows = iter(book["dq_checks_catalog"].values)
        header = next(rows)
        official = [dict(zip(header, ("" if v is None else str(v) for v in r))) for r in rows]
    finally:
        book.close()
    if exported_header != tuple(header):
        raise ValueError('Catalog workbook/CSV headers disagree')
    if len(official) != 14 or {r["check_id"] for r in official} != set(CHECK_IDS):
        raise ValueError("Official catalog must contain exactly the 14 unique check IDs")
    if len(exported) != 14 or {r["check_id"] for r in exported} != set(CHECK_IDS):
        raise ValueError("CSV catalog has missing or duplicate check IDs")
    csv_rows = {r["check_id"]: r for r in exported}
    for row in official:
        for key, value in row.items():
            other = csv_rows[row["check_id"]].get(key)
            permitted = row["check_id"] == "DQ-C14" and key == "tolerance" and value == "n/a" and other == ""
            if value != other and not permitted:
                raise ValueError(f"Catalog workbook/CSV disagreement: {row['check_id']}.{key}")
        if row["severity"] not in {"Critical", "Warning"} or any(not row[k] for k in (
                "description", "owner", "fix_guidance", "logic_sql_or_rule", "frequency")):
            raise ValueError("Incomplete catalog metadata")
        if row["frequency"] not in {"Every load", "Daily", "Hourly", "On every query"}:
            raise ValueError("Unsupported check frequency")
        tolerance = row["tolerance"]
        row["tolerance_value"] = None if tolerance == "n/a" else str(Decimal(tolerance.split()[0]))
        row["tolerance_unit"] = tolerance.partition(" ")[2] or {
            "DQ-C02": "INR", "DQ-C07": "INR", "DQ-C08": "INR",
        }.get(row["check_id"], "count" if tolerance == "0" else None)
        row["catalog_tolerance_csv"] = csv_rows[row["check_id"]]["tolerance"]
    return sorted(official, key=lambda r: r["check_id"])
