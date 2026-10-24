"""One-command PQ-01 pipeline: python -m src.etl."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import sys
from uuid import uuid4

import duckdb

from .contracts import SOURCE_TABLES, read_contracts
from .database import initialize, publish_source
from .validation import Validation, read_csv, validate


ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def source_hashes(source_dir):
    return {str(Path("03_Data") / "PulseIQ_Dataset.xlsx"): sha256(source_dir.parent / "PulseIQ_Dataset.xlsx")} | {
        str(Path("03_Data/csv") / f"{table}.csv"): sha256(source_dir / f"{table}.csv") for table in SOURCE_TABLES}


def make_logger(log_dir, run_id):
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(f"pulseiq.{run_id}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    formatter = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s")
    formatter.converter = __import__("time").gmtime
    for handler in (logging.StreamHandler(sys.stdout), logging.FileHandler(log_dir / f"etl_{run_id}.log", encoding="utf-8")):
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger


def run_pipeline(source_dir=None, workbook=None, database=None, log_dir=None,
                 *, tables=SOURCE_TABLES, dictionary_types=False, incremental=False):
    """Replace current snapshots atomically; retain separate audit runs.

    The default manifest is mandatory. The tables argument supports isolated
    synthetic integration fixtures; the CLI never accepts a partial manifest.
    """
    source_dir = Path(source_dir or ROOT / "03_Data/csv")
    workbook = Path(workbook or source_dir.parent / "PulseIQ_Dataset.xlsx")
    database = Path(database or ROOT / "data/pulseiq.duckdb")
    log_dir = Path(log_dir or database.parent / "logs")
    database.parent.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid4().hex[:8]
    started = datetime.now(timezone.utc)
    logger = make_logger(log_dir, run_id)
    logger.info("PQ-01 started run=%s; timestamps UTC; source=%s", run_id, source_dir)
    con = duckdb.connect(str(database))
    initialize(con)
    con.execute("INSERT INTO audit.pipeline_runs VALUES (?, ?, NULL, 'RUNNING', NULL, NULL, NULL)", [run_id, started])
    summaries = []
    in_transaction = False
    try:
        required = [workbook] + [source_dir / f"{table}.csv" for table in tables]
        missing = [str(p) for p in required if not p.is_file()]
        if missing:
            raise FileNotFoundError("Required sources missing: " + "; ".join(missing))
        hashes = {p: sha256(p) for p in required}
        sources = {table: read_csv(source_dir / f"{table}.csv") for table in tables}
        if "data_contracts" not in sources:
            raise ValueError("data_contracts.csv is required")
        contract_source = sources["data_contracts"]
        if contract_source.row_errors:
            raise ValueError("Malformed data_contracts.csv")
        from .contracts import CONTRACT_HEADER
        if tuple(contract_source.frame.columns) != CONTRACT_HEADER:
            raise ValueError("Unexpected CSV data_contracts header")
        contracts = read_contracts(workbook, contract_source.values)
        con.execute("UPDATE audit.pipeline_runs SET workbook_sha256=?, contracts_sha256=? WHERE run_id=?",
                    [hashes[workbook], hashes[source_dir / "data_contracts.csv"], run_id])
        context = {table: source.frame for table, source in sources.items()}
        con.execute("BEGIN TRANSACTION")
        in_transaction = True
        cache=None
        if incremental:
            from .incremental_etl import PartitionCache
            cache=PartitionCache(con,sources,contracts,hashes[workbook],dictionary_types)
        else:
            # A full rebuild invalidates decisions captured by an older cache.
            con.execute('DROP TABLE IF EXISTS audit.incremental_partitions')
            con.execute('DROP TABLE IF EXISTS audit.incremental_snapshots')
        for table, source in sources.items():
            rules = contracts.get(table, [])
            validation = validate(source, rules, context) if rules and not cache else Validation(
                [list(source.row_errors.get(i, [])) for i in range(len(source.frame))], {},
                ["NO_CONTRACT: loaded as raw only; passed count is ingestion acceptance, not business validation."], [])
            coverage=None
            incremental_info=None
            if cache:
                validation,coverage,incremental_info=cache.prepare(table,source,context)
            elif dictionary_types:
                from .dictionary_validation import supplement
                coverage=supplement(table,source,validation,rules,
                                    context['data_dictionary'].to_dict('records'))
            if cache and incremental_info['snapshot_intact'] and not incremental_info['changed_partitions'] and not incremental_info['removed_partitions']:
                # Retain accepted business rows. Only current-snapshot provenance
                # changes, as required by the PQ-02/PQ-03 single-run lineage.
                for schema in ('raw','quarantine'):
                    con.execute(f'UPDATE {schema}."{table}" SET _pq_run_id=?,_pq_processed_at=?',[run_id,started])
                counts=(len(source.frame),len(validation.accepted),len(validation.rejected),0)
                incremental_info['publication']='Business tables reused; snapshot provenance advanced'
            elif cache and incremental_info['snapshot_intact'] and incremental_info['reused_partitions'] and incremental_info['month_column'] and not validation.schema_errors and (not rules or incremental_info['month_column'] in {c.name for c in rules}):
                counts=cache.publish_delta(table,source,validation,rules,run_id,started,incremental_info)
            else:
                counts = publish_source(con, table, source, validation, rules, run_id, started)
            if cache: cache.store(table)
            rows_in, passed, quarantined, difference = counts
            if validation.schema_errors:
                status = "SCHEMA_FAILED"
            elif not rules:
                status = "LOADED_NO_CONTRACT"
            elif any(w.startswith("NOT_VERIFIED") for w in validation.warnings):
                status = "VALIDATED_WITH_LIMITATIONS"
            else:
                status = "VALIDATED"
            warning_json = json.dumps(validation.warnings, ensure_ascii=False)
            error_json = json.dumps(validation.schema_errors, ensure_ascii=False)
            con.execute("INSERT INTO audit.table_counts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        [run_id, table, started, rows_in, passed, quarantined, difference, status,
                         warning_json, error_json, hashes[source_dir / f"{table}.csv"]])
            error_counts = Counter(reason for row in validation.reasons for reason in row)
            summary = {"table": table, "rows_in": rows_in, "rows_passed": passed,
                       "rows_quarantined": quarantined, "discrepancy": difference,
                       "status": status, "warnings": validation.warnings,
                       "schema_errors": validation.schema_errors, "rejection_reasons": dict(error_counts),
                       "source_sha256": hashes[source_dir / f"{table}.csv"],
                       "columns": list(source.frame.columns), "column_count": len(source.frame.columns),
                       "source_storage_type": "VARCHAR (CSV has no declared types)",
                       "dictionary_types": dict(context["data_dictionary"].loc[
                           context["data_dictionary"]["sheet"] == table, ["column", "data_type"]].itertuples(index=False, name=None))
                           if "data_dictionary" in context and {"sheet", "column", "data_type"} <= set(context["data_dictionary"].columns) else {},
                       "contract_types": {c.name: c.data_type for c in rules}}
            if coverage is not None:
                summary['dictionary_validation']=coverage
            if incremental_info is not None:
                summary['incremental']=incremental_info
            summaries.append(summary)
            logger.info("%-28s IN=%6d PASSED=%6d QUARANTINED=%5d DELTA=%d %s", table, *counts, status)
            for warning in validation.warnings:
                logger.warning("%s: %s", table, warning)
            for schema_error in validation.schema_errors:
                logger.error("%s: %s", table, schema_error)
            for reason, count in sorted(error_counts.items()):
                logger.warning("%s: %d row(s): %s", table, count, reason)
        for path, original_hash in hashes.items():
            if sha256(path) != original_hash:
                raise ValueError(f"Source changed during processing: {path}; snapshot rolled back")
        status = "FAILED" if any(s["schema_errors"] for s in summaries) else "SUCCESS_WITH_WARNINGS"
        error = "Schema validation failed; inspect table_counts and quarantine" if status == "FAILED" else None
        con.execute("UPDATE audit.pipeline_runs SET finished_at=?, status=?, error=? WHERE run_id=?",
                    [datetime.now(timezone.utc), status, error, run_id])
        con.execute("COMMIT")
        in_transaction = False
        logger.info("ROW RECONCILIATION %s: every table IN = PASSED + QUARANTINED", "PASS")
        logger.info("PQ-01 %s run=%s; %d tables; total in=%d passed=%d quarantined=%d",
                    status, run_id, len(summaries), sum(s["rows_in"] for s in summaries),
                    sum(s["rows_passed"] for s in summaries), sum(s["rows_quarantined"] for s in summaries))
        result = {"run_id": run_id, "status": status, "error": error,
                  "started_at": started.isoformat(), "finished_at": datetime.now(timezone.utc).isoformat(),
                  "database": str(database), "tables": summaries,
                  "mode":"PARTITION_INCREMENTAL" if incremental else "FULL"}
    except Exception as error:
        if in_transaction:
            con.execute("ROLLBACK")
        con.execute("UPDATE audit.pipeline_runs SET finished_at=?, status='FAILED', error=? WHERE run_id=?",
                    [datetime.now(timezone.utc), str(error), run_id])
        logger.exception("PQ-01 FAILED; previous snapshot retained; run=%s", run_id)
        result = {"run_id": run_id, "status": "FAILED", "error": str(error), "tables": []}
    finally:
        con.close()
        for handler in logger.handlers[:]:
            handler.close()
            logger.removeHandler(handler)
    (log_dir / f"summary_{run_id}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=ROOT / "03_Data/csv")
    parser.add_argument("--workbook", type=Path, default=ROOT / "03_Data/PulseIQ_Dataset.xlsx")
    parser.add_argument("--database", type=Path, default=ROOT / "data/pulseiq.duckdb")
    parser.add_argument("--log-dir", type=Path, default=ROOT / "data/logs")
    parser.add_argument('--mode',choices=['full','incremental'],default='full')
    parser.add_argument('--dictionary-types',action='store_true')
    args = parser.parse_args()
    return 1 if run_pipeline(args.source_dir, args.workbook, args.database, args.log_dir,
                            incremental=args.mode=='incremental',dictionary_types=args.dictionary_types)["status"] == "FAILED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
