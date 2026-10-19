import csv
import json

import duckdb
import pandas as pd
import pytest

from src.contracts import CONTRACTED_TABLES, SOURCE_TABLES, read_contracts
from src.database import quote, reconcile, write_frame
from src.etl import run_pipeline


def test_end_to_end_quarantine_raw_and_audit(fixture_project):
    result = run_pipeline(**fixture_project)
    assert result["status"] == "SUCCESS_WITH_WARNINGS"
    assert len(result["tables"]) == len(SOURCE_TABLES)
    with duckdb.connect(str(fixture_project["database"])) as con:
        assert con.execute("SELECT count(*) FROM raw.fact_task").fetchone()[0] == 3
        assert con.execute("SELECT id FROM clean.fact_task").fetchall() == [(1,)]
        assert con.execute("DESCRIBE clean.fact_task").fetchone()[1] == "BIGINT"
        rejects = con.execute("SELECT id, _pq_record_number, _pq_original_json, _pq_errors_json, _pq_run_id, _pq_processed_at, _pq_failure_level FROM quarantine.fact_task ORDER BY _pq_record_number").fetchall()
        assert rejects[0][0:2] == ("-1", 2)
        assert json.loads(rejects[0][2])["values"] == ["-1"]
        assert ">= 0" in json.loads(rejects[0][3])[0]
        assert rejects[0][4] == result["run_id"] and rejects[0][5] and rejects[0][6] == "ROW"
        assert con.execute("SELECT count(*) FROM audit.table_counts WHERE rows_in != rows_passed + rows_quarantined OR discrepancy != 0").fetchone()[0] == 0
        assert con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='clean'").fetchone()[0] == 4


def test_missing_required_feed_fails_before_snapshot(fixture_project):
    (fixture_project["source_dir"] / "fact_task.csv").unlink()
    result = run_pipeline(**fixture_project)
    assert result["status"] == "FAILED" and "fact_task.csv" in result["error"]
    with duckdb.connect(str(fixture_project["database"])) as con:
        assert con.execute("SELECT status FROM audit.pipeline_runs").fetchone()[0] == "FAILED"
        assert con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='raw'").fetchone()[0] == 0


def test_schema_failure_retains_raw_quarantines_all_and_removes_stale_clean(fixture_project):
    run_pipeline(**fixture_project)
    (fixture_project["source_dir"] / "fact_task.csv").write_text("unexpected\nx\ny\n", encoding="utf-8")
    result = run_pipeline(**fixture_project)
    assert result["status"] == "FAILED"
    with duckdb.connect(str(fixture_project["database"])) as con:
        assert con.execute("SELECT unexpected FROM raw.fact_task ORDER BY _pq_record_number").fetchall() == [("x",), ("y",)]
        assert con.execute("SELECT count(*) FROM quarantine.fact_task WHERE _pq_failure_level='SCHEMA'").fetchone()[0] == 2
        assert con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='clean' AND table_name='fact_task'").fetchone()[0] == 0
        assert con.execute("SELECT validation_status, rows_in, rows_passed, rows_quarantined FROM audit.table_counts WHERE run_id=? AND table_name='fact_task'", [result["run_id"]]).fetchone() == ("SCHEMA_FAILED", 2, 0, 2)


def test_empty_table_and_unexpected_columns(fixture_project):
    (fixture_project["source_dir"] / "fact_task.csv").write_text("id,extra\n", encoding="utf-8")
    (fixture_project["source_dir"] / "fact_forecast.csv").write_text("id,extra\n2,retain this\n", encoding="utf-8")
    result = run_pipeline(**fixture_project)
    assert result["status"] != "FAILED"
    with duckdb.connect(str(fixture_project["database"])) as con:
        assert con.execute("SELECT count(*) FROM clean.fact_task").fetchone()[0] == 0
        assert con.execute("SELECT extra FROM raw.fact_forecast").fetchone()[0] == "retain this"
        assert [r[0] for r in con.execute("DESCRIBE clean.fact_forecast").fetchall()] == ["id"]


def test_malformed_width_records_are_not_lost(fixture_project):
    (fixture_project["source_dir"] / "fact_task.csv").write_text("id\n1,extra\n\n2\n", encoding="utf-8")
    result = run_pipeline(**fixture_project)
    summary = next(t for t in result["tables"] if t["table"] == "fact_task")
    assert (summary["rows_in"], summary["rows_passed"], summary["rows_quarantined"]) == (3, 1, 2)
    with duckdb.connect(str(fixture_project["database"])) as con:
        assert json.loads(con.execute("SELECT _pq_original_json FROM quarantine.fact_task ORDER BY _pq_record_number LIMIT 1").fetchone()[0])["values"] == ["1", "extra"]


def test_failed_contract_change_preserves_previous_snapshot(fixture_project):
    first = run_pipeline(**fixture_project)
    path = fixture_project["source_dir"] / "data_contracts.csv"
    path.write_text(path.read_text(encoding="utf-8").replace(">= 0", ">= 1"), encoding="utf-8")
    second = run_pipeline(**fixture_project)
    assert second["status"] == "FAILED" and "differ" in second["error"]
    with duckdb.connect(str(fixture_project["database"])) as con:
        assert con.execute("SELECT DISTINCT _pq_run_id FROM raw.fact_task").fetchall() == [(first["run_id"],)]


def test_transaction_rolls_back_partial_load(fixture_project, monkeypatch):
    first = run_pipeline(**fixture_project)
    import src.etl as etl
    original = etl.publish_source
    def fail_at_task(con, table, *args):
        if table == "fact_task":
            raise ValueError("injected persistence failure")
        return original(con, table, *args)
    monkeypatch.setattr(etl, "publish_source", fail_at_task)
    second = run_pipeline(**fixture_project)
    assert second["status"] == "FAILED"
    with duckdb.connect(str(fixture_project["database"])) as con:
        assert con.execute("SELECT DISTINCT _pq_run_id FROM raw.dim_employee").fetchall() == [(first["run_id"],)]
        assert con.execute("SELECT count(*) FROM audit.table_counts WHERE run_id=?", [second["run_id"]]).fetchone()[0] == 0


def test_safe_identifier_quoting():
    dangerous = 'value"; DROP SCHEMA raw CASCADE; --'
    with duckdb.connect() as con:
        con.execute("CREATE SCHEMA raw")
        write_frame(con, "raw", 'table"with quote', pd.DataFrame({dangerous: ["original"]}))
        assert con.execute(f"SELECT {quote(dangerous)} FROM raw.{quote('table' + chr(34) + 'with quote')}").fetchone()[0] == "original"


@pytest.mark.parametrize("counts", [(10, 8, 1), (1, -1, 2), (0, 0, 1)])
def test_reconciliation_failures(counts):
    with pytest.raises(ValueError, match="discrepancy"):
        reconcile(*counts)


def test_reconciliation_success():
    assert reconcile(10, 8, 2) == 0


def test_official_contract_shorthand_and_workbook_agreement():
    from src.etl import ROOT
    from src.validation import read_csv
    source = read_csv(ROOT / "03_Data/csv/data_contracts.csv")
    contracts = read_contracts(ROOT / "03_Data/PulseIQ_Dataset.xlsx", source.values)
    assert set(contracts) == set(CONTRACTED_TABLES)
    assert {c.name for c in contracts["fact_attrition_risk"]} >= {"top_reason_1", "top_reason_2", "top_reason_3"}
    assert sum(len(c) for c in contracts.values()) == 44


@pytest.mark.parametrize("excel,exported,expected", [
    (None, "", True), (None, "NA", False), (1000, "1000.0", True),
    ("1000", "1000.0", False), ("n/a", "", False),
])
def test_source_comparison_preserves_string_differences(excel, exported, expected):
    from src.verify import equivalent
    assert equivalent(excel, exported) is expected


def test_source_comparison_distinguishes_date_and_timestamp():
    from datetime import datetime
    from src.verify import equivalent
    assert equivalent(datetime(2026, 10, 1, 2), "2026-10-01 02:00:00")
    assert not equivalent(datetime(2026, 10, 1, 2), "2026-10-01")
    assert equivalent(datetime(2026, 10, 1), "2026-10-01")
