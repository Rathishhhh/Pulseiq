"""DuckDB persistence, quoted identifiers and count reconciliation."""

import json
import re
from decimal import Context

import pandas as pd

from .validation import is_blank, original_values


def quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def reconcile(rows_in, passed, quarantined):
    difference = rows_in - passed - quarantined
    if min(rows_in, passed, quarantined) < 0 or difference:
        raise ValueError(f"ROW_COUNT_FAILURE: in={rows_in}, passed={passed}, quarantined={quarantined}, discrepancy={difference}")
    return difference


def initialize(con):
    con.execute("SET TimeZone='UTC'")
    for schema in ("raw", "clean", "quarantine", "audit"):
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {quote(schema)}")
    con.execute("""CREATE TABLE IF NOT EXISTS audit.pipeline_runs (
        run_id VARCHAR PRIMARY KEY, started_at TIMESTAMPTZ, finished_at TIMESTAMPTZ,
        status VARCHAR, error VARCHAR, workbook_sha256 VARCHAR, contracts_sha256 VARCHAR)""")
    con.execute("""CREATE TABLE IF NOT EXISTS audit.table_counts (
        run_id VARCHAR, table_name VARCHAR, processed_at TIMESTAMPTZ,
        rows_in BIGINT, rows_passed BIGINT, rows_quarantined BIGINT,
        discrepancy BIGINT, validation_status VARCHAR, warnings_json VARCHAR,
        schema_errors_json VARCHAR, source_sha256 VARCHAR,
        PRIMARY KEY (run_id, table_name))""")


def write_frame(con, schema, table, frame, column_types=None):
    """Do not interpolate values or unquoted identifiers into SQL."""
    con.register("_pq_frame", frame)
    try:
        types = column_types or {c: "VARCHAR" for c in frame.columns}
        projection = ", ".join(f"CAST({quote(c)} AS {types[c]}) AS {quote(c)}" for c in frame.columns)
        con.execute(f"CREATE OR REPLACE TABLE {quote(schema)}.{quote(table)} AS SELECT {projection} FROM _pq_frame")
    finally:
        con.unregister("_pq_frame")


def sql_type(contract, values):
    kind = contract.data_type
    if kind in {"string", "text", "char(1)"}:
        return "VARCHAR"
    if kind in {"int", "integer"}:
        return "BIGINT"
    if kind == "date":
        return "DATE"
    if kind == "timestamp":
        return "TIMESTAMPTZ"
    if re.fullmatch(r"decimal\(\d+,\d+\)", kind):
        return kind.upper()
    if kind == "decimal":
        finite = [v.normalize(context=Context(prec=max(len(v.as_tuple().digits), 38))) for v in values if v is not None]
        scale = max([max(-v.as_tuple().exponent, 0) for v in finite] or [0])
        integral = max([max(v.adjusted() + 1, 0) for v in finite if v] or [0])
        if integral + scale > 38:
            raise ValueError(f"Cannot represent {contract.name} in one lossless DuckDB DECIMAL")
        return f"DECIMAL(38,{scale})"
    raise ValueError(f"Unsupported SQL type: {kind}")


def publish_source(con, table, source, validation, contracts, run_id, timestamp):
    raw = source.frame.copy()
    raw["_pq_source_table"] = table
    raw["_pq_record_number"] = list(range(1, len(raw) + 1))
    raw["_pq_line_end"] = source.line_ends
    raw["_pq_original_json"] = [original_values(source, i) for i in range(len(raw))]
    raw["_pq_run_id"] = run_id
    raw["_pq_processed_at"] = timestamp.isoformat()
    types = {c: "VARCHAR" for c in raw.columns}
    types.update({"_pq_record_number": "BIGINT", "_pq_line_end": "BIGINT", "_pq_processed_at": "TIMESTAMPTZ"})
    write_frame(con, "raw", table, raw, types)
    rejected = raw.iloc[validation.rejected].copy()
    rejected["_pq_failure_level"] = "SCHEMA" if validation.schema_errors else "ROW"
    rejected["_pq_errors_json"] = [json.dumps(validation.reasons[i], ensure_ascii=False) for i in validation.rejected]
    quarantine_types = types | {"_pq_failure_level": "VARCHAR", "_pq_errors_json": "VARCHAR"}
    write_frame(con, "quarantine", table, rejected, quarantine_types)
    if contracts and not validation.schema_errors:
        accepted = source.frame.iloc[validation.accepted][[c.name for c in contracts]].copy()
        for column in accepted.columns:
            accepted[column] = accepted[column].map(lambda v: None if is_blank(v) else v)
        clean_types = {c.name: sql_type(c, [validation.typed[c.name][i] for i in validation.accepted]) for c in contracts}
        write_frame(con, "clean", table, accepted, clean_types)
    else:
        # Missing schema never gets a fabricated, apparently valid clean table.
        con.execute(f"DROP TABLE IF EXISTS clean.{quote(table)}")
    rows_in = con.execute(f"SELECT count(*) FROM raw.{quote(table)}").fetchone()[0]
    rows_quarantined = con.execute(f"SELECT count(*) FROM quarantine.{quote(table)}").fetchone()[0]
    rows_passed = len(validation.accepted)
    if contracts and not validation.schema_errors:
        rows_passed = con.execute(f"SELECT count(*) FROM clean.{quote(table)}").fetchone()[0]
    difference = reconcile(rows_in, rows_passed, rows_quarantined)
    return rows_in, rows_passed, rows_quarantined, difference
