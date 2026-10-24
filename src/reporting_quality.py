"""Evaluate official DQ rules over typed, remediated reporting inputs.

Keep source checks/history untouched. Empty dependencies are NOT_EVALUATED.
Privacy candidates remain audited; C14 tests the guarded disclosure boundary.
"""

from collections import defaultdict
import json

import duckdb

from .dq import FIELDS, DEPENDENCIES, EMPLOYEE_FACTS, SQL_DIR
from .dq_catalog import load_catalog
from .reporting_remediation import rows
from .warehouse_schema import RELATIONSHIPS, TABLES
from .database import quote


def evaluate_privacy(con):
    """C14: test suppression through the same guard used on every PQ-05 query.

    Privileged metric views are candidate inputs, not manager disclosures. Keep
    their original C14 findings separately, including zero-count candidates.
    Exercise positive small cohorts across all three registered count metrics
    and mix dimensions. No test disclosures enter the persistent user ledger.
    This scoped result does not authorize other metrics or certify production.
    """
    from .company_reporting import DisclosureLedger
    from .dq_privacy import minimum_group

    thresholds={}
    for mid in ('M01','M02','M03'):
        minimum,unit=minimum_group(con,mid)
        configured=con.execute('''SELECT minimum_group_size FROM reporting_metrics.metric_catalog
            WHERE metric_id=?''',[mid]).fetchall()
        if unit!='employees' or len(configured)!=1 or int(configured[0][0])!=minimum:
            raise ValueError('Reporting privacy metadata disagrees with dictionary')
        thresholds[mid]=minimum
    con.execute('''CREATE OR REPLACE TEMP VIEW i_privacy_groups AS SELECT 'M01' metric_id,
        department_id||':'||month_start_date::VARCHAR group_key,value group_size,
        ?::BIGINT minimum_group_size,'employees' count_unit FROM reporting_metrics.m01'''.replace(
            '?',str(thresholds['M01'])))
    candidates=rows(con,(SQL_DIR/'DQ-C14.sql').read_text())
    con.execute('''CREATE TABLE remediation.privacy_candidates AS
        SELECT * FROM i_privacy_groups WHERE group_size<minimum_group_size''')
    members=rows(con,'SELECT * FROM reporting_metrics.pq05_members')
    if not members:
        raise ValueError('No workforce privacy inputs available')
    universe={r['employee_id'] for r in members}
    cohorts=defaultdict(set)
    for r in members:
        for mid,flag in (('M01','active'),('M02','hired'),('M03','exited')):
            if r[flag]:
                cohorts[(mid,'department_id',str(r['department_id']),str(r['month_start_date']))].add(r['employee_id'])
        if r['active']:
            for dimension in ('department_name','location_tier','work_mode','employee_level'):
                cohorts[('M01',dimension,str(r[dimension]),str(r['month_start_date']))].add(r['employee_id'])
    audit=[]
    violations=[]
    with duckdb.connect() as ledger:
        for key,people in sorted(cohorts.items()):
            minimum=thresholds[key[0]]
            if len(people)>=minimum:
                continue
            guard=DisclosureLedger(ledger,universe,minimum)
            released=guard.release(json.dumps(key),{p:1 for p in people},'C14-suppression-audit')
            result=dict(record_id=json.dumps(key),metric_id=key[0],group_size=len(people),
                        minimum_group_size=minimum,count_unit='employees',
                        disposition='SUPPRESSED' if released is None else 'EXPOSED',affected_rows=1)
            audit.append(result)
            if released is not None:
                violations.append(result)
    con.execute('CREATE TABLE remediation.privacy_suppression_audit(report_json VARCHAR)')
    if audit:
        con.executemany('INSERT INTO remediation.privacy_suppression_audit VALUES (?)',
                        [(json.dumps(r),) for r in audit])
    return dict(evidence=violations,candidate_count=len(candidates),candidate_evidence=candidates,
                suppression_audit=audit,scope='Authenticated PQ-05 workforce boundary; enforced on every query')


def evaluate_reporting(con, evaluated_at):
    con.execute("SET TimeZone='UTC'")
    con.execute('''CREATE OR REPLACE TEMP TABLE i_context(batch_date DATE,evaluation_at TIMESTAMPTZ,load_at TIMESTAMPTZ)''')
    con.execute('INSERT INTO i_context VALUES (?,?,?)',[evaluated_at.date(),evaluated_at,evaluated_at])
    for table,fields in FIELDS.items():
        projection=','.join('"'+f+'"' for f in fields)
        con.execute(f'CREATE OR REPLACE TEMP VIEW i_{table} AS SELECT {projection} FROM reporting.{table}')
    parts=[f"SELECT '{t}' table_name,cast({key} AS VARCHAR) record_id,{employee} employee_id FROM i_{t}" for t,(key,employee) in EMPLOYEE_FACTS.items()]
    con.execute('CREATE OR REPLACE TEMP VIEW i_employee_facts AS '+' UNION ALL '.join(parts))
    checks=[]
    for metadata in load_catalog():
        cid=metadata['check_id']
        absent=[t for t in DEPENDENCIES[cid] if not con.execute(f'SELECT count(*) FROM reporting.{t}').fetchone()[0]]
        error=None
        violations=[]
        detail={}
        try:
            # C04 is a NOT EXISTS orphan test over the union of accepted facts.
            # A present but legitimately empty AI feed is not a missing table
            # and cannot stop evaluation of thousands of other accepted facts.
            if absent and cid!='DQ-C04':
                status='NOT_EVALUATED'
                error='No accepted current inputs: '+','.join(absent)
            elif cid=='DQ-C14':
                detail=evaluate_privacy(con)
                violations=detail.pop('evidence')
                status='FAIL' if violations else 'PASS'
            else:
                violations=rows(con,(SQL_DIR/f'{cid}.sql').read_text())
                status='FAIL' if violations else 'PASS'
        except Exception as exc:
            status='ERROR'
            error=type(exc).__name__
        checks.append(dict(check_id=cid,status=status,violation_count=len(violations),
                           error=error,severity=metadata['severity'],evidence=violations,
                           empty_accepted_inputs=absent,**detail))
    con.execute('CREATE TABLE remediation.quality_results(check_id VARCHAR,status VARCHAR,report_json VARCHAR)')
    con.executemany('INSERT INTO remediation.quality_results VALUES (?,?,?)',
                    [(r['check_id'],r['status'],json.dumps(r,default=str)) for r in checks])
    counts={s:sum(r['status']==s for r in checks) for s in ('PASS','FAIL','ERROR','NOT_EVALUATED')}
    # Scope checks permit no source-identity/history/headcount ambiguity. Global
    # financial/AI failure remains explicit and is never called a quality PASS.
    scope=[]
    required=('dim_employee','fact_headcount_monthly','dim_department','dim_location')
    if any(not con.execute(f'SELECT count(*) FROM reporting.{table}').fetchone()[0] for table in required):
        raise ValueError('Workforce source dependency is unavailable; no zero-data approval')
    if next(r for r in checks if r['check_id']=='DQ-C12')['status']!='PASS':
        raise ValueError('Workforce history has not passed validation')
    for mid,col in [('m01','active'),('m02','hired'),('m03','exited')]:
        bad=con.execute(f'''WITH p AS(SELECT department_id,month_start_date,sum({col}) n
            FROM reporting_metrics.pq05_members GROUP BY ALL)
            SELECT count(*) FROM reporting_metrics.{mid} m FULL JOIN p USING(department_id,month_start_date)
            WHERE m.value IS NULL OR m.value<>coalesce(p.n,0)''').fetchone()[0]
        scope.append(dict(metric=mid.upper(),status='FAIL' if bad else 'PASS',mismatches=bad))
    relationships=[]
    for rel in RELATIONSHIPS:
        optional=f's.{quote(rel.column)} IS NULL' if rel.nullable else 'false'
        all_scope=f"s.{quote(rel.column)}='ALL'" if rel.all_scope else 'false'
        bad=con.execute(f'''SELECT count(*) FROM reporting.{quote(rel.table)} s WHERE
            NOT({optional} OR {all_scope} OR EXISTS(SELECT 1 FROM reporting.{quote(rel.target)} t
                WHERE s.{quote(rel.column)}=t.{quote(rel.target_column)}))''').fetchone()[0]
        relationships.append(dict(table=rel.table,column=rel.column,unexplained_orphans=bad))
    primary_keys=[]
    for table,spec in TABLES.items():
        keys=','.join(quote(k) for k in spec.primary_key)
        bad=con.execute(f'''SELECT count(*) FROM(SELECT {keys},count(*) n FROM reporting.{quote(table)}
            GROUP BY {keys} HAVING count(*)<>1 OR {' OR '.join(quote(k)+' IS NULL' for k in spec.primary_key)})''').fetchone()[0]
        primary_keys.append(dict(table=table,invalid_keys=bad))
    if any(r['status']=='ERROR' for r in checks) or any(r['status']!='PASS' for r in scope):
        raise ValueError('Remediated reporting verification failed')
    if any(r['unexplained_orphans'] for r in relationships) or any(r['invalid_keys'] for r in primary_keys):
        raise ValueError('Reporting relationships or primary keys are invalid')
    return dict(counts=counts,gate='BLOCK' if any(r['status']!='PASS' for r in checks) else 'ALLOW',
                status='NOT_CERTIFIED',workforce_scope=scope,checks=checks,
                relationships=relationships,primary_keys=primary_keys)
