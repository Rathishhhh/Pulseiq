"""Privileged independent B5 oracle. Outputs booleans/counts, never hidden cells."""
from datetime import date
import hashlib
import hmac
import json
from pathlib import Path

import duckdb

from .metric_catalog import HEADER, load_metric_dictionary
from .metrics import query_metric, MetricReleaseBlocked
from .dq import data_fingerprint


def verify_governance(database, service, caller, *, verification_key, metric_id='M01',
                      period='2026-09-01', evidence_path=None):
    """M01/M22 controlled release oracle independent of the release calculations.

    The caller must have all product partitions for this full-product comparison.
    Validates release/rejection separately from the B1-B4 calculation verifier.
    """
    official = load_metric_dictionary()
    definition = next(r for r in official if r['metric_id']==metric_id)
    expected = {}
    with duckdb.connect(str(database),read_only=True) as c:
        c.execute("SET TimeZone='UTC'")
        metadata = c.execute('SELECT '+','.join('"'+k+'"' for k in HEADER)+
                             ' FROM metrics.metric_metadata ORDER BY metric_id').fetchall()
        metadata_ok = metadata==[tuple(r[k] for k in HEADER) for r in official]
        if metric_id=='M01':
            start=date.fromisoformat(period)
            import calendar
            end=date(start.year,start.month,calendar.monthrange(start.year,start.month)[1])
            cohorts={}
            for identity,dept,hired,exited,valid_from,valid_to in c.execute('''SELECT employee_id,department_id,
                hire_date,exit_date,valid_from,valid_to FROM dw.dim_employee''').fetchall():
                if valid_from<=end<=valid_to and hired<=end and (exited is None or exited>end):
                    cohorts.setdefault(dept,set()).add(identity)
            expected={k:len(ids) for k,ids in cohorts.items() if len(ids)>=definition['minimum_subjects']}
            dimension='department_id'
        elif metric_id=='M22':
            cohorts={}
            for identity,team,sprint,status in c.execute('SELECT task_id,team_id,sprint_id,status FROM dw.fact_task').fetchall():
                if sprint==period and status!='Cancelled':
                    cohorts.setdefault(team,{})[identity]=status
            expected={k:100*sum(v=='Done' for v in ids.values())/len(ids)
                      for k,ids in cohorts.items() if len(ids)>=definition['minimum_subjects']}
            dimension='team_id'
        else:
            raise ValueError('Independent release oracle supports M01 and M22')
        approvals=c.execute('SELECT payload_json,signature FROM metrics.release_approvals').fetchall()
        signed=all(hmac.compare_digest(signature,hmac.new(verification_key,
            json.dumps(json.loads(raw),sort_keys=True,default=str).encode(),hashlib.sha256).hexdigest())
            for raw,signature in approvals)
        payload=max((json.loads(raw) for raw,_ in approvals),key=lambda p:p['issued_at'])
        run=c.execute('SELECT mode,policy,gate_decision,report_json FROM dq.dq_runs WHERE dq_run_id=?',
                      [payload['quality_run']]).fetchone()
        report=json.loads(run[3])
        evidence=c.execute('''SELECT count(*),count(DISTINCT check_id),count(*) FILTER(
            WHERE result_status='PASS' AND violation_count=0 AND affected_row_count=0)
            FROM dq.dq_results WHERE dq_run_id=?''',[payload['quality_run']]).fetchone()
        quality_ok=run[:3]==('daily','all','ALLOW') and evidence==(14,14,14)
        snapshot_ok=data_fingerprint(c)==payload['upstream']==report['source_fingerprint']
        upstream_before=data_fingerprint(c)
        dq_before=c.execute('SELECT * FROM dq.dq_runs ORDER BY ALL').fetchall()
    response=query_metric(database,metric_id,(dimension,),service=service,caller=caller)
    actual={r[dimension]:r['value'] for r in response['rows']}
    import math
    values_ok=set(expected)==set(actual) and all(math.isclose(float(actual[k]),float(v),rel_tol=1e-12) for k,v in expected.items())
    checks=dict(exact_official_28_metadata=metadata_ok,external_key_signatures_valid=signed,
                full_real_quality_approval=quality_ok,matching_source_snapshot=snapshot_ok,
                independent_distinct_contributors_and_primary_suppression=values_ok,
                no_private_components=all(set(r)=={dimension,'value','status'} for r in response['rows']),
                honest_certification=response['status']==('CERTIFIED' if metric_id=='M01' else 'PROVISIONAL_NOT_CERTIFIED'))
    attempts=[dict(group_by=()),dict(group_by=(dimension,'employee_id')),
              dict(group_by=(dimension,),filters={'employee_id':'EMP-1001'}),
              dict(group_by=(dimension,),filters={dimension:"x' OR 1=1 --"}),
              dict(group_by=(dimension,),filters={'period_start':'2026-01-01'}),
              dict(group_by=(dimension,),caller={'role':'admin'})]
    rejected=0
    for attack in attempts:
        try:
            query_metric(database,metric_id,service=service,**({'caller':caller}|attack))
        except MetricReleaseBlocked as error:
            rejected+=1
            if len(str(error))>110 or 'EMP-' in str(error) or 'SELECT ' in str(error):
                checks['safe_errors']=False
    checks.setdefault('safe_errors',True)
    checks['complementary_and_overlapping_requests_rejected']=rejected==len(attempts)
    checks['repeated_query_stable']=response==query_metric(database,metric_id,(dimension,),service=service,caller=caller)
    with duckdb.connect(str(database),read_only=True) as c:
        checks['verification_preserves_upstream_and_quality_history']=(data_fingerprint(c)==upstream_before and
            c.execute('SELECT * FROM dq.dq_runs ORDER BY ALL').fetchall()==dq_before)
    result=dict(verification_passed=all(checks.values()),checks=checks,
                source_kind='SYNTHETIC_CONTROLLED',metric_id=metric_id,visible_cells=len(actual),
                attacks_rejected=rejected,quality_run=payload['quality_run'],
                provisional=metric_id=='M22')
    if evidence_path:
        Path(evidence_path).write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result
