"""PQ-08 authenticated internal reporting on fixed, non-overlapping task cells."""
import hashlib
import json
from pathlib import Path
import duckdb
from .company_reporting import CompanyService, LOCK
from .reporting_integrity import check_ledger, anchor_ledger, sha
from .attendance_privacy import digest, validate_count_history
from .dq_privacy import minimum_group
from .metric_governance import Denied, deny
from .productivity_metrics import load, permissions, aggregate


def code_hash():
    return hashlib.sha256(b''.join((Path(__file__).parent/n).read_bytes() for n in
        ('productivity_metrics.py','productivity_reporting.py'))).hexdigest()


def reserve_cell(ledger, team, sprint, tasks, allowed, history):
    """Reuse the signed atom store, with a task-specific proof (not employee witnesses).

    Every supported selection is a union of these native cells. No assignee,
    work-type or status filters can split a cell; totals containing a withheld
    cell are withheld for that measure. Prior employee disclosures contain no
    task-membership constraints, and all employee data is held fixed. Published
    task metrics do not add employment-count equations to the workforce guard.
    """
    key=json.dumps(['PQ08',team,sprint]);subjects=json.dumps(sorted(r['task_id'] for r in tasks))
    fingerprint=digest(tasks);approved=json.dumps(sorted(allowed))
    old=ledger.execute('SELECT subjects_json,source_hash,approved_json,proof_json FROM pq06_quantitative_atoms WHERE atom_key=?',[key]).fetchone()
    if old:
        if old[:3]!=(subjects,fingerprint,approved) or json.loads(old[3]).get('version')!='PQ08_TASK_PARTITION_V1':
            deny('PQ08_DISCLOSURE_PARTITION_CHANGED')
        return set(json.loads(old[2]))
    for text, in ledger.execute("SELECT subjects_json FROM pq06_quantitative_atoms WHERE family='pq08_task_metrics'").fetchall():
        if set(json.loads(text)) & {r['task_id'] for r in tasks}:deny('PQ08_OVERLAPPING_TASK_PARTITION')
    proof=json.dumps(dict(version='PQ08_TASK_PARTITION_V1',method='whole_team_sprint_task_population_minima',
        minimum=5,history_digest=history,employment_counts_held_fixed=True,
        filters='whole teams and whole sprints only; unsafe constituent masks propagate to totals'))
    ledger.execute('INSERT INTO pq06_quantitative_atoms VALUES (?,?,?,?,?,?,?)',
        [key,'pq08_task_metrics',sprint,subjects,fingerprint,approved,proof])
    return allowed


class CompanyProductivityService:
    def __init__(self,authority):
        if type(authority) is not CompanyService:deny('HOST_COMPANY_AUTHORITY_REQUIRED')
        self.authority=authority;self._code=code_hash()

    def query(self,caller,*,team=None,sprints=None,catalog_only=False):
        self.authority._check(caller)
        if self._code!=code_hash():deny('PQ08_CODE_CHANGED')
        checks={r['check_id']:r['status'] for r in self.authority.report['reporting_quality']['checks']}
        if any(checks.get(k)!='PASS' for k in ('DQ-C04','DQ-C09','DQ-C13')):deny('PQ08_SOURCE_QUALITY_BLOCKED')
        try:
            with LOCK,duckdb.connect(str(self.authority.database),read_only=True) as con:
                con.execute("SET TimeZone='UTC'");con.execute('BEGIN')
                for mid in ('M22','M23','M25'):
                    if minimum_group(con,mid)!=(5,'tasks') or con.execute(
                        'SELECT minimum_group_size FROM reporting_metrics.metric_catalog WHERE metric_id=?',[mid]).fetchall()!=[('5 tasks',)]:
                        deny('PQ08_PRIVACY_METADATA_CHANGED')
                teams,periods,native=load(con)
                team=teams[0]['team_id'] if team is None else team
                sprints=[r['sprint_id'] for r in periods[-6:]] if sprints is None else sprints
                tids={r['team_id'] for r in teams};pids={r['sprint_id'] for r in periods}
                if type(team) is not str or team not in tids:deny('UNAUTHORIZED_SCOPE')
                if (type(sprints) not in (list,tuple) or not sprints or
                    any(type(s) is not str or s not in pids for s in sprints) or len(set(sprints))!=len(sprints)):
                    deny('INVALID_FILTER')
                chosen=[r for r in periods if r['sprint_id'] in sprints]
                meta=dict(teams=teams,sprints=periods,selected_team=team,selected_sprints=[r['sprint_id'] for r in chosen],
                    global_gate=self.authority.report['reporting_quality']['gate'],
                    status='PRODUCTIVITY_INTERNAL_REVIEW_NOT_PRODUCTION_CERTIFIED')
                if catalog_only:return meta
                parent=self.authority.parent
                with duckdb.connect(str(parent/'privacy_ledger.duckdb')) as ledger:
                    ledger.execute("SET TimeZone='UTC'");ledger.execute('BEGIN');check_ledger(parent,ledger)
                    history=validate_count_history(ledger);masks={}
                    for t in teams:
                        for p in chosen:
                            key=(t['team_id'],p['sprint_id']);records=native.get(key,[])
                            masks[key]=reserve_cell(ledger,*key,records,permissions(records),history)
                    def values(tid,ids):
                        keys=[(tid,s) for s in ids]
                        return aggregate([native.get(k,[]) for k in keys],[masks[k] for k in keys])
                    totals=values(team,meta['selected_sprints'])
                    trend=[dict(p,**values(team,[p['sprint_id']])) for p in chosen]
                    comparison=[dict(t,**values(t['team_id'],meta['selected_sprints'])) for t in teams]
                    # A cross-team velocity total/ranking is deliberately not a public output.
                    for row in comparison:row.pop('velocity');row['statuses'].pop('velocity')
                    if sha(self.authority.database)!=self.authority.receipt['database']:deny('REPORTING_ARTIFACT_CHANGED')
                    ledger.execute('COMMIT');anchor_ledger(parent,ledger)
                return dict(meta,totals=totals,trend=trend,comparison=comparison)
        except Denied:raise
        except Exception:deny('PQ08_REPORTING_UNAVAILABLE')
