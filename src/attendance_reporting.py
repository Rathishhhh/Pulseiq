"""PQ-06 adapters of existing company authentication and signed synthetic gates."""
import hashlib
import hmac
import json
from pathlib import Path

import duckdb

from .attendance_metrics import read_inputs, product_vectors, prove_product, calculate_product
from .company_reporting import CompanyService, DisclosureLedger, LOCK
from .metric_governance import ReportingService, Denied, deny, utc
from .reporting_integrity import check_ledger, anchor_ledger, sha
from .dq_catalog import CHECK_IDS


def code_hash():
    directory = Path(__file__).parent
    return hashlib.sha256(b''.join((directory/name).read_bytes() for name in
        ('attendance_calendar.py','attendance_metrics.py','attendance_reporting.py'))).hexdigest()


class CompanyAttendanceService:
    """Authenticate and verify immutable evidence before quantitative release.

    Corrected generations require explicit dependency-scoped source checks and
    fixed-atom quantitative proofs composed with signed historical disclosures.
    Legacy generations retain the full gate and conservative whole-profile rule.
    PQ-05 workforce authorization alone cannot authorize attendance measures.
    """
    def __init__(self, authority):
        if type(authority) is not CompanyService:
            deny('HOST_COMPANY_AUTHORITY_REQUIRED')
        self.authority = authority
        self._code = code_hash()

    def query(self, caller, **selection):
        self.authority._check(caller)
        if self._code != code_hash():
            deny('PQ06_CODE_CHANGED')
        quality = self.authority.report['reporting_quality']
        scope=quality.get('attendance_scope',{})
        if scope:
            return self._scoped_query(scope,caller,selection)
        checks = quality.get('checks',[])
        if (quality.get('gate') != 'ALLOW' or len(checks) != 14
                or {r['check_id'] for r in checks} != set(CHECK_IDS)
                or any(r['status'] != 'PASS' for r in checks)):
            deny('PQ06_FULL_QUALITY_BLOCKED')
        try:
            with LOCK, duckdb.connect(str(self.authority.database),read_only=True) as con:
                con.execute("SET TimeZone='UTC'")
                data = read_inputs(con,'reporting','reporting_metrics')
                vectors = product_vectors(data)
                # This proof must succeed before opening a writable ledger.
                prove_product(vectors)
                parent = self.authority.parent
                if not (parent/'privacy_ledger.duckdb').exists():
                    deny('DISCLOSURE_HISTORY_INTEGRITY')
                with duckdb.connect(str(parent/'privacy_ledger.duckdb')) as ledger:
                    ledger.execute('BEGIN TRANSACTION')
                    check_ledger(parent,ledger)
                    old = [json.loads(r[0]) for r in ledger.execute('SELECT weights_json FROM disclosures ORDER BY query_key').fetchall()]
                    prove_product(vectors,old)
                    people=set().union(*(set(v) for v in vectors.values()))
                    guard=DisclosureLedger(ledger,people)
                    # Reserve the entire finite product, including the components
                    # of all totals and ratios, to protect subsequent sessions and
                    # rebuilds. This can conservatively constrain later PQ-05 counts.
                    for key,weights in vectors.items():
                        ledger_key=json.dumps(['PQ06-quantitative-v1',self.authority.generation.name,key])
                        if guard.release(ledger_key,weights,self.authority.generation.name) is None:
                            deny('PQ06_JOINT_PRIVACY_WITHHELD')
                    result=calculate_product(data,**selection)
                    if sha(self.authority.database) != self.authority.receipt['database']:
                        deny('REPORTING_ARTIFACT_CHANGED')
                    ledger.execute('COMMIT')
                    anchor_ledger(parent,ledger)
            return dict(result,synthetic=False,status='FULL_GATE_VALIDATED_NOT_PRODUCTION_CERTIFIED')
        except Denied:
            raise
        except Exception:
            deny('PQ06_COMPANY_REPORTING_UNAVAILABLE')

    def _scoped_query(self,scope,caller,selection):
        from .attendance_privacy import VERSION,project_groups,authorize_product
        from .attendance_calendar import months_between
        required={'DQ-C04','DQ-C05','DQ-C06','DQ-C10','DQ-C12','DQ-C13'}
        if (scope.get('status')!='SOURCE_CHECKS_PASS_PRIVACY_REQUIRED' or scope.get('privacy_boundary')!=VERSION
            or set(scope.get('checks',{}))!=required or any(v!='PASS' for v in scope['checks'].values())):
            deny('PQ06_SCOPED_QUALITY_BLOCKED')
        try:
            with LOCK,duckdb.connect(str(self.authority.database),read_only=True) as con:
                con.execute("SET TimeZone='UTC'");con.execute('BEGIN TRANSACTION')
                data=read_inputs(con,'reporting','reporting_metrics')
                # The host enriches only employment bounds; no source records
                # or official metric definitions are rewritten by this projection.
                data['employees']=rows_for_scope(con)
                data=project_groups(data)
                full=calculate_product(data,start=min(r['period_end_date'] for r in data['attendance']).replace(day=1),
                    end=max(r['period_end_date'] for r in data['attendance']).replace(day=1))
                parent=self.authority.parent
                with duckdb.connect(str(parent/'privacy_ledger.duckdb')) as ledger:
                    ledger.execute("SET TimeZone='UTC'");ledger.execute('BEGIN TRANSACTION')
                    DisclosureLedger(ledger,{r['employee_id'] for r in data['employees']})
                    check_ledger(parent,ledger)
                    full=authorize_product(data,full,ledger,data['employees'])
                    safe={r['department_id'] for r in full['departmental'] if any(
                        m[field] is not None for m in [r] for field in ['attendance_rate','late_arrivals','late_rate','overtime_hours','leave_days'])}
                    # Period totals can be withheld while individual months are
                    # safe. Keep a group only if at least one native cell passed.
                    for d in full['selected_departments']:
                        if ledger.execute("SELECT count(*) FROM pq06_quantitative_atoms WHERE json_extract_string(atom_key,'$[2]')=?",[d]).fetchone()[0]:safe.add(d)
                    meta=calculate_product(data,catalog_only=True)
                    meta['departments']=[x for x in meta['departments'] if x[0] in safe]
                    if not safe:deny('PQ06_JOINT_PRIVACY_WITHHELD')
                    requested=dict(selection)
                    catalog=requested.pop('catalog_only',False)
                    chosen=requested.get('departments')
                    if chosen is not None and (type(chosen) not in (list,tuple) or any(d not in safe for d in chosen)):
                        deny('UNAUTHORIZED_SCOPE')
                    if catalog:
                        result=meta
                    else:
                        if chosen is None:requested['departments']=[k for k,_ in meta['departments']]
                        result=calculate_product(data,**requested)
                        result=authorize_product(data,result,ledger,data['employees'])
                        result['departments']=meta['departments']
                    if sha(self.authority.database)!=self.authority.receipt['database']:deny('REPORTING_ARTIFACT_CHANGED')
                    ledger.execute('COMMIT');anchor_ledger(parent,ledger)
                return dict(result,synthetic=False,status='ATTENDANCE_SCOPE_INTERNAL_REVIEW_GLOBAL_BLOCK',
                    global_quality=self.authority.report['reporting_quality']['counts'],global_gate=self.authority.report['reporting_quality']['gate'],
                    quality_scope='Attendance and leave source checks; each quantitative output independently authorized')
        except Denied:raise
        except Exception:
            deny('PQ06_COMPANY_REPORTING_UNAVAILABLE')


def rows_for_scope(con):
    from .reporting_remediation import rows
    return rows(con,'SELECT employee_key,employee_id,department_id,valid_from,valid_to,hire_date,exit_date FROM reporting.dim_employee')


class SyntheticAttendanceService:
    """Host-only, generated-data extension of the genuine PQ-04 full-quality gate."""
    def __init__(self, gate):
        if type(gate) is not ReportingService or gate._product.metric_id != 'M13':
            deny('SYNTHETIC_HOST_CAPABILITY_REQUIRED')
        self._gate=gate
        self._code=code_hash()
        with duckdb.connect(str(gate._database),read_only=True) as con:
            con.execute("SET TimeZone='UTC'")
            gate._approval(con,utc(gate._clock()))
            if con.execute("SELECT count(*) FROM dw.dim_employee WHERE NOT starts_with(full_name,'PQ05 Synthetic ') OR NOT starts_with(employee_id,'EMP-9')").fetchone()[0]:
                deny('SYNTHETIC_ONLY')
            data=read_inputs(con,'dw','metrics')
            prove_product(product_vectors(data))
        self._signature=gate._signature({'pq06_code':self._code,'source':gate._manifest['snapshot']})

    def authenticate(self, token):
        return self._gate.authenticate(token)

    def query(self, caller, **selection):
        principal=self._gate._authorize(caller,'M13')
        if not {'M13','M14'} <= principal.metrics or principal.partitions is not None:
            deny('UNAUTHORIZED_SCOPE')
        if (self._code!=code_hash() or not hmac.compare_digest(self._signature,
                self._gate._signature({'pq06_code':self._code,'source':self._gate._manifest['snapshot']}))):
            deny('PQ06_CODE_CHANGED')
        try:
            with duckdb.connect(str(self._gate._database),read_only=True) as con:
                con.execute("SET TimeZone='UTC'")
                con.execute('BEGIN TRANSACTION')
                self._gate._approval(con,utc(self._gate._clock()))
                data=read_inputs(con,'dw','metrics')
                prove_product(product_vectors(data))
                result=calculate_product(data,**selection)
            return dict(result,synthetic=True,status='SYNTHETIC_FULL_GATE_VALIDATED')
        except Denied:
            raise
        except Exception:
            deny('PQ06_SYNTHETIC_REPORTING_UNAVAILABLE')
