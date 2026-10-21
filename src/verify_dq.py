"""Verify PQ-03 audit integrity and preservation; business FAIL is not a test failure."""

import argparse
import hashlib
import json
from pathlib import Path
from uuid import uuid4

import duckdb

from .dq import data_fingerprint, run_quality, utc
from .dq_catalog import CHECK_IDS, load_catalog
from .etl import ROOT, source_hashes


def protected_evidence(database):
    log_dir = Path(database).parent/'logs'
    paths = list(p for p in log_dir.glob('*') if p.is_file())
    paths += list(p for p in (log_dir/'pq02').glob('*') if p.is_file())
    return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def verify_quality(database=None, evidence_dir=None, *, batch_date=None,
                   evaluation_at=None, load_at=None):
    database = Path(database or ROOT/'data/pulseiq.duckdb')
    evidence_dir = Path(evidence_dir or database.parent/'logs/pq03')
    evaluation_at = utc(evaluation_at)
    before_sources = source_hashes(ROOT/'03_Data/csv')
    before_evidence = protected_evidence(database)
    with duckdb.connect(str(database),read_only=True) as con:
        before_data = data_fingerprint(con)
    first = run_quality(database,evidence_dir,batch_date=batch_date,evaluation_at=evaluation_at,load_at=load_at)
    second = run_quality(database,evidence_dir,batch_date=batch_date,evaluation_at=evaluation_at,load_at=load_at)
    repeated = run_quality(database,evidence_dir,batch_date=batch_date,evaluation_at=evaluation_at,
                           load_at=load_at,request_id=first['dq_run_id'])
    fields = ('check_id','status','violation_count','affected_row_count','quarantine_count','check_version')
    with duckdb.connect(str(database),read_only=True) as con:
        after_data = data_fingerprint(con)
        records = con.execute('SELECT count(*) FROM dq.dq_results WHERE dq_run_id IN (?,?)',
                              [first['dq_run_id'],second['dq_run_id']]).fetchone()[0]
        audit_checks = []
        for report in (first,second):
            result = con.execute('''SELECT check_id,result_status,violation_count,affected_row_count
                FROM dq.dq_results WHERE dq_run_id=? ORDER BY check_id''',[report['dq_run_id']]).fetchall()
            audit_checks.append(result==[(r['check_id'],r['status'],r['violation_count'],r['affected_row_count'])
                                          for r in report['checks']])
            violations = con.execute('''SELECT check_id,count(*) FROM dq.dq_violations
                WHERE dq_run_id=? AND json_extract_string(evidence_json,'$.execution_error') IS NULL
                GROUP BY 1''',[report['dq_run_id']]).fetchall()
            audit_checks.append(dict(violations)=={r['check_id']:r['violation_count'] for r in report['checks']
                                                   if r['violation_count']})
    checks = dict(
        registered_exactly_14=[r['check_id'] for r in load_catalog()]==list(CHECK_IDS),
        sources_preserved=before_sources==source_hashes(ROOT/'03_Data/csv'),
        upstream_evidence_preserved=before_evidence==protected_evidence(database),
        protected_database_preserved=before_data==after_data,
        deterministic_results=[[r[f] for f in fields] for r in first['checks']]==[
            [r[f] for f in fields] for r in second['checks']],
        retry_idempotent=repeated==first,
        persisted_28_results=records==28,
        audit_counts_match=all(audit_checks),
        no_execution_errors=first['counts']['ERROR']==0,
        warehouse_lineage_verified=first['engineering']['status']=='PASS',
    )
    result = dict(engineering_verification_passed=all(checks.values()),checks=checks,
                  quality_gate=first['gate_decision'],quality_counts=first['counts'],
                  runs=[first['dq_run_id'],second['dq_run_id']],
                  source_hashes_before=before_sources,source_hashes_after=source_hashes(ROOT/'03_Data/csv'),
                  protected_data_before=before_data,protected_data_after=after_data,
                  scope='PQ-03 execution/preservation verification; no answer-key comparison or schedule activation')
    evidence_dir.mkdir(parents=True,exist_ok=True)
    path = evidence_dir/f'verification_{uuid4().hex}.json'
    path.write_text(json.dumps(result,indent=2,default=str),encoding='utf-8')
    result['evidence_path'] = str(path)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',type=Path,default=ROOT/'data/pulseiq.duckdb')
    parser.add_argument('--evidence-dir',type=Path)
    parser.add_argument('--batch-date',required=True)
    parser.add_argument('--evaluation-at',type=utc)
    parser.add_argument('--load-at',type=utc)
    result = verify_quality(**vars(parser.parse_args()))
    print(json.dumps({key:value for key,value in result.items()
                      if key not in {'source_hashes_before','source_hashes_after'}},indent=2))
    return int(not result['engineering_verification_passed'])


if __name__=='__main__':
    raise SystemExit(main())
