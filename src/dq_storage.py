"""Append-only quality history; completed request IDs are idempotent."""

import json


def initialize(con):
    con.execute('CREATE SCHEMA IF NOT EXISTS dq')
    con.execute('''CREATE TABLE IF NOT EXISTS dq.dq_runs (
        dq_run_id VARCHAR PRIMARY KEY, request_hash VARCHAR NOT NULL,
        etl_run_id VARCHAR, warehouse_run_id VARCHAR, mode VARCHAR,
        batch_date DATE, evaluation_at TIMESTAMPTZ,
        started_at TIMESTAMPTZ, finished_at TIMESTAMPTZ,
        execution_status VARCHAR, quality_outcome VARCHAR, gate_decision VARCHAR,
        policy VARCHAR, report_json VARCHAR)''')
    con.execute('''CREATE TABLE IF NOT EXISTS dq.dq_check_versions (
        check_version VARCHAR PRIMARY KEY, check_id VARCHAR,
        metadata_json VARCHAR, sql_sha256 VARCHAR, sql_text VARCHAR,
        decision_version VARCHAR)''')
    con.execute('''CREATE TABLE IF NOT EXISTS dq.dq_results (
        dq_run_id VARCHAR,check_id VARCHAR,evaluation_scope VARCHAR,
        check_version VARCHAR,severity VARCHAR,result_status VARCHAR,
        violation_count BIGINT,affected_row_count BIGINT,evaluated_count BIGINT,
        quarantine_count BIGINT,tolerance VARCHAR,tolerance_unit VARCHAR,
        started_at TIMESTAMPTZ,finished_at TIMESTAMPTZ,execution_ms DOUBLE,
        source_fingerprint VARCHAR,evidence_reference VARCHAR,error_description VARCHAR,
        PRIMARY KEY(dq_run_id,check_id,evaluation_scope))''')
    con.execute('''CREATE TABLE IF NOT EXISTS dq.dq_violations (
        dq_run_id VARCHAR,check_id VARCHAR,evaluation_scope VARCHAR,ordinal BIGINT,
        evidence_json VARCHAR,
        PRIMARY KEY(dq_run_id,check_id,evaluation_scope,ordinal))''')


def previous(con, run_id, request_hash):
    row = con.execute('SELECT request_hash,report_json FROM dq.dq_runs WHERE dq_run_id=?', [run_id]).fetchone()
    if not row:
        return None
    if row[0] != request_hash:
        raise ValueError('Request ID already used for a different input or snapshot')
    return json.loads(row[1])


def persist(con, report, versions, evidence):
    """Called in the runner's snapshot transaction; failures never erase history."""
    for version in versions:
        con.execute('INSERT INTO dq.dq_check_versions VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING', version)
    for r in report['checks']:
        con.execute('INSERT INTO dq.dq_results VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', [
            report['dq_run_id'],r['check_id'],r['evaluation_scope'],r['check_version'],
            r['severity'],r['status'],r['violation_count'],r['affected_row_count'],
            r['evaluated_count'],r['quarantine_count'],r['tolerance'],r['tolerance_unit'],
            r['started_at'],r['finished_at'],r['execution_ms'],report['source_fingerprint'],
            'dq.dq_violations (privileged)',r.get('error_description')])
    for check_id, rows in evidence.items():
        if rows:
            scope = ('operational' if check_id=='DQ-C13' else
                     'registered_queries' if check_id=='DQ-C14' else 'source')
            con.executemany('INSERT INTO dq.dq_violations VALUES (?,?,?,?,?)', [
                (report['dq_run_id'],check_id,scope,i,json.dumps(row,default=str,sort_keys=True))
                for i,row in enumerate(rows)])
    con.execute('INSERT INTO dq.dq_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)', [
        report['dq_run_id'],report['request_hash'],report['etl_run_id'],report['warehouse_run_id'],
        report['mode'],report['batch_date'],report['evaluation_at'],report['started_at'],
        report['finished_at'],report['execution_status'],report['quality_outcome'],
        report['gate_decision'],report['policy'],json.dumps(report,default=str,sort_keys=True)])
