import duckdb

from src.etl import run_pipeline


def test_pipeline_repeatability_and_historical_audit(fixture_project):
    first = run_pipeline(**fixture_project)
    second = run_pipeline(**fixture_project)
    assert first["status"] == second["status"] == "SUCCESS_WITH_WARNINGS"
    assert first["run_id"] != second["run_id"]
    assert first["tables"] == second["tables"]
    with duckdb.connect(str(fixture_project["database"])) as con:
        assert con.execute("SELECT id FROM clean.fact_task").fetchall() == [(1,)]
        assert con.execute("SELECT count(*) FROM raw.fact_task").fetchone()[0] == 3
        assert con.execute("SELECT count(*) FROM quarantine.fact_task").fetchone()[0] == 2
        assert con.execute("SELECT DISTINCT _pq_run_id FROM quarantine.fact_task").fetchall() == [(second["run_id"],)]
        assert con.execute("SELECT count(*) FROM audit.pipeline_runs").fetchone()[0] == 2
        assert con.execute("SELECT count(*) FROM audit.table_counts").fetchone()[0] == 2 * len(first["tables"])
