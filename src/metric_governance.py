"""B5 fixed-product reporting. Host configuration and keys are trusted, requests are not.

One immutable metric/time/partition product per database prevents parent/child,
cross-metric and temporal differencing through this boundary. No rollups, ranges,
demographics or employee filters exist. Calculation views remain privileged.
Keys, session validation and file ACLs belong to the trusted hosting process.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets

import duckdb

from . import metrics
from .database import quote
from .dq import data_fingerprint, lineage, run_quality, utc
from .dq_catalog import fingerprint, CHECK_IDS, DECISION_VERSION, load_catalog
from .etl import ROOT
from .metric_catalog import (METRIC_IDS, HEADER, B2_POLICY, B3_POLICY, B4_POLICY,
                             load_metric_dictionary, STAGE_METRICS)
from .metric_finance import RECEIVABLES_SNAPSHOT


VERSION = 'pq04-b5-fixed-product-v1'
MAX_AGE = timedelta(hours=24)


@dataclass(frozen=True)
class Policy:
    minimum: int | None
    unit: str
    partition: str
    period: str
    confidentiality: str
    eligibility: str


# Pending definitions are explicitly denied, rather than filled with inferred cohorts.
POLICIES = {}
for _i, _mid in enumerate(METRIC_IDS, 1):
    _minimum = None if _i in (16,17,18,19,20,21,24,26,28) else 10 if _i in (4,5,6,27) else 5
    _unit = 'not_applicable' if _minimum is None else 'tasks' if _i in (22,23,25) else 'employees'
    _partition, _period = ('team_id','sprint_id') if 22<=_i<=25 else ('source_dataset','month_start_date') if _i==26 else (
        'client_id','report_date') if _i==21 else ('','report_date') if _i==20 else ('account_code','month_start_date') if _i==16 else (
        'department_id','as_of_date') if _i==27 else ('department_id','month_start_date')
    if _i in (17,18,19,20):
        _partition = ''
    _conf = 'financial' if 7<=_i<=12 or 15<=_i<=21 else 'prediction' if _i>=26 else 'workforce' if _i<=14 else 'tasks'
    _elig = ('CONTRIBUTOR_POLICY_PENDING' if 2<=_i<=6 else
             'PAYROLL_POPULATION_APPROVAL_PENDING' if _i in (7,8,9,10,11,12,15) else
             'PREDICTION_POPULATION_APPROVAL_PENDING' if _i==27 else
             'FORECAST_SCOPE_APPROVAL_PENDING' if _i==28 else
             'PROVISIONAL_NOT_CERTIFIED' if 22<=_i<=26 else 'CERTIFIED')
    POLICIES[_mid] = Policy(_minimum, _unit, _partition, _period, _conf, _elig)


@dataclass(frozen=True)
class Product:
    """Server-owned immutable scope. One scalar period, no totals over partitions."""
    metric_id: str
    period: str
    partition: str | None = None


@dataclass(frozen=True)
class Principal:
    """Returned by the host's trusted session validator, never parsed from a request."""
    subject: str
    metrics: frozenset
    confidentiality: frozenset
    partitions: frozenset | None = None


class Denied(metrics.MetricReleaseBlocked):
    """Only a fixed reason code is exposed, never SQL exceptions or data values."""


def deny(code):
    raise Denied(code) from None


def _hash_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def current_bundle():
    """Same B4 definition bundle as deploy_metrics; checked without redeployment."""
    source = ROOT/'03_Data/csv'
    definitions = load_metric_dictionary()
    sqls = {mid:(metrics.SQL_DIR/f'{mid}.sql').read_text(encoding='utf-8') for mid in METRIC_IDS}
    sources = {p.name:_hash_file(p) for p in (source.parent/'PulseIQ_Dataset.xlsx',
                source/'metric_dictionary.csv',source/'data_dictionary.csv')}
    code = {name:_hash_file(ROOT/'src'/name) for name in (
        'metrics.py','metric_catalog.py','metric_inputs.py','metric_finance.py','metric_productivity.py')}
    return definitions, sqls, fingerprint([definitions,sqls,sources,code,'B4',str(RECEIVABLES_SNAPSHOT)])


def _rows(con, sql, args=()):
    cursor = con.execute(sql,args)
    return [dict(zip([c[0] for c in cursor.description],r)) for r in cursor.fetchall()]


def _snapshot(con, schema, names=None):
    """Content/schema/view SQL hash. Governance records exclude themselves."""
    tables = con.execute('''SELECT table_name FROM information_schema.tables
                            WHERE table_schema=? ORDER BY 1''',[schema]).fetchall()
    items = {}
    for (table,) in tables:
        if names is not None and table not in names:
            continue
        target = f'{quote(schema)}.{quote(table)}'
        items[table] = (con.execute(f'DESCRIBE {target}').fetchall(),
                        con.execute(f'SELECT * FROM {target} ORDER BY ALL').fetchall())
    views = con.execute('SELECT view_name,sql FROM duckdb_views() WHERE schema_name=? ORDER BY 1',[schema]).fetchall()
    return fingerprint([items,[(n,s) for n,s in views if names is None or n in names]])


METRIC_OBJECTS = frozenset({'metric_metadata','metric_catalog','metric_builds','receivables_context'} |
                           {mid.lower() for mid in METRIC_IDS})


def validate_definitions(con):
    definitions, sqls, bundle = current_bundle()
    rows = _rows(con,'SELECT * FROM metrics.metric_metadata ORDER BY metric_id')
    catalog_sql = con.execute("""SELECT sql FROM duckdb_views()
        WHERE schema_name='metrics' AND view_name='metric_catalog'""").fetchall()
    if len(catalog_sql)!=1 or catalog_sql[0][0].split(' AS ',1)[1]!='SELECT * FROM metrics.metric_metadata;':
        deny('DEFINITION_INTEGRITY')
    if len(rows)!=28 or [r['metric_id'] for r in rows]!=list(METRIC_IDS):
        deny('DEFINITION_INTEGRITY')
    keys = {r['deployment_key'] for r in rows}
    if len(keys)!=1:
        deny('DEFINITION_INTEGRITY')
    key = next(iter(keys))
    builds = _rows(con,'SELECT * FROM metrics.metric_builds WHERE deployment_key=?',[key])
    if len(builds)!=1 or builds[0]['stage']!='B4' or builds[0]['bundle_fingerprint']!=bundle:
        deny('DEFINITION_INTEGRITY')
    build = builds[0]
    if key!=fingerprint([bundle,build['upstream_fingerprint'],json.loads(build['governance_json'])]):
        deny('DEFINITION_INTEGRITY')
    for expected, actual in zip(definitions,rows):
        mid = expected['metric_id']
        p = POLICIES[mid]
        policy = (B2_POLICY|B3_POLICY|B4_POLICY).get(mid)
        total, available, provisional = con.execute(f'''SELECT count(*),count(*) FILTER(
            WHERE calculation_status IN ('AVAILABLE','AVAILABLE_PROVISIONAL')),
            count(*) FILTER(WHERE calculation_status='AVAILABLE_PROVISIONAL') FROM metrics.{mid.lower()}''').fetchone()
        availability = ('NO_DATA' if not total else 'UNAVAILABLE' if not available else
                        'PARTIAL_INTERNAL' if available<total else 'PROVISIONAL_INTERNAL' if provisional else 'AVAILABLE_INTERNAL')
        if policy is not None:
            policy = dict(policy)
            if mid=='M27' and not total:
                policy['availability_reason']='NO_ACCEPTED_PREDICTIONS'
        wanted = {k:expected[k] for k in HEADER}
        wanted.update(minimum_group_size_csv=expected['minimum_group_size_csv'],
            minimum_subjects=p.minimum,count_unit=p.unit,
            implementation_dependencies=json.dumps(expected['implementation_dependencies']),
            implementation_status='IMPLEMENTED',
            view_name=f'metrics.{mid.lower()}',availability_status=availability,release_status='BLOCKED_B4',
            upstream_fingerprint=build['upstream_fingerprint'],deployment_key=key,
            policy_json=json.dumps(policy,sort_keys=True) if policy is not None else None,
            implementation_stage=next(s for s,ids in STAGE_METRICS.items() if mid in ids))
        if any(actual[k]!=v for k,v in wanted.items()):
            deny('DEFINITION_INTEGRITY')
        # Compare DuckDB's canonical serialized SQL, including real view definitions.
        con.execute('CREATE OR REPLACE TEMP VIEW __b5_expected AS '+sqls[mid])
        expected_sql = con.execute("SELECT sql FROM duckdb_views() WHERE view_name='__b5_expected'").fetchone()[0].split(' AS ',1)[1]
        actual_sql = con.execute("SELECT sql FROM duckdb_views() WHERE schema_name='metrics' AND view_name=?",[mid.lower()]).fetchone()
        if not actual_sql:
            deny('DEFINITION_INTEGRITY')
        # Persistent view serialization can quote type names differently after
        # reconnect. Reparse both bodies before comparing their canonical form.
        actual_body = actual_sql[0].split(' AS ',1)[1]
        for _ in range(3):
            con.execute('CREATE OR REPLACE TEMP VIEW __b5_expected AS '+expected_sql)
            expected_sql = con.execute("SELECT sql FROM duckdb_views() WHERE view_name='__b5_expected'").fetchone()[0].split(' AS ',1)[1]
            con.execute('CREATE OR REPLACE TEMP VIEW __b5_actual AS '+actual_body)
            actual_body = con.execute("SELECT sql FROM duckdb_views() WHERE view_name='__b5_actual'").fetchone()[0].split(' AS ',1)[1]
        # DuckDB alternates CROSS JOIN and comma notation on successive view
        # round trips. They have identical semantics in these fixed SELECTs.
        if actual_body.replace(' CROSS JOIN ', ' , ')!=expected_sql.replace(' CROSS JOIN ', ' , '):
            deny('DEFINITION_INTEGRITY')
    con.execute('DROP VIEW __b5_expected')
    con.execute('DROP VIEW __b5_actual')
    context = con.execute('SELECT report_date,snapshot_date FROM metrics.receivables_context').fetchall()
    if context!=[(RECEIVABLES_SNAPSHOT, RECEIVABLES_SNAPSHOT)]:
        deny('DEFINITION_INTEGRITY')
    return key, bundle, build['upstream_fingerprint']


def _valid_population(identities, minimum):
    """No duplicate/null identities can increase an authorized cohort."""
    if not identities or any(not isinstance(i,str) or not i.strip() for i in identities):
        return False
    if len(set(identities))!=len(identities):
        return False
    return minimum is None or len(set(identities))>=minimum


def validate_quality_evidence(con, report):
    """Compare persisted checks and versions with the real, current runner outputs."""
    if (report['mode'] not in ('load','daily') or report['policy']!='all' or
        report['gate_decision']!='ALLOW' or report['engineering']['status']!='PASS' or
        report['execution_status']!='COMPLETED' or report['quality_outcome']!='PASS' or
        report['selected_count']!=14 or [c['check_id'] for c in report['checks']]!=list(CHECK_IDS)):
        deny('FULL_QUALITY_APPROVAL_REQUIRED')
    code = {name:_hash_file(ROOT/'src'/name) for name in (
        'dq.py','dq_catalog.py','dq_privacy.py','dq_storage.py','pipeline.py',
        'contracts.py','validation.py','database.py','warehouse.py','verify_warehouse.py')}
    if report['code_fingerprints']!=code:
        deny('QUALITY_VERSION_MISMATCH')
    persisted = _rows(con,'SELECT * FROM dq.dq_results WHERE dq_run_id=? ORDER BY check_id',
                      [report['dq_run_id']])
    if len(persisted)!=14:
        deny('FULL_QUALITY_APPROVAL_REQUIRED')
    for metadata,result,actual in zip(load_catalog(),report['checks'],persisted):
        mid = metadata['check_id']
        sql = (ROOT/'sql/dq'/f'{mid}.sql').read_text(encoding='utf-8')
        sql_hash = hashlib.sha256(sql.encode()).hexdigest()
        version = fingerprint([metadata,sql_hash,DECISION_VERSION,code])
        expected = (version,mid,json.dumps(metadata,sort_keys=True),sql_hash,sql,DECISION_VERSION)
        saved = con.execute('SELECT * FROM dq.dq_check_versions WHERE check_version=?',[version]).fetchall()
        scope = 'operational' if mid=='DQ-C13' else 'registered_queries' if mid=='DQ-C14' else 'source'
        if (saved!=[expected] or result['check_version']!=version or result['status']!='PASS' or
            any(result[k]!=v for k,v in metadata.items()) or result['violation_count'] or result['affected_row_count'] or
            actual['check_id']!=mid or actual['check_version']!=version or actual['result_status']!='PASS' or
            actual['evaluation_scope']!=scope or actual['severity']!=metadata['severity'] or
            actual['source_fingerprint']!=report['source_fingerprint'] or
            actual['tolerance']!=metadata['tolerance'] or actual['tolerance_unit']!=metadata['tolerance_unit'] or
            any(actual[k]!=result[k] for k in ('violation_count','affected_row_count','evaluated_count','quarantine_count','error_description'))):
            deny('QUALITY_EVIDENCE_INTEGRITY')
    if con.execute('SELECT count(*) FROM dq.dq_violations WHERE dq_run_id=?',[report['dq_run_id']]).fetchone()[0]:
        deny('QUALITY_EVIDENCE_INTEGRITY')


class ReportingService:
    """Construct only inside trusted hosting code; never deserialize this from clients.

    session_validator(token) must authenticate and return a Principal or None.
    A random >=32-byte persistent signing key must live outside the database.
    No caller may choose a clock, product, validator, key or database path.
    """

    def __init__(self, database, product, *, signing_key, session_validator,
                 clock=lambda: datetime.now(timezone.utc)):
        self._database = Path(database).resolve()
        if self._database==metrics.MAIN_DATABASE.resolve() or not self._database.is_file():
            deny('DISPOSABLE_DATABASE_REQUIRED')
        if type(product) is not Product or product.metric_id not in POLICIES or type(product.period) is not str:
            deny('INVALID_PRODUCT')
        if type(signing_key) is not bytes or len(signing_key)<32 or not callable(session_validator):
            deny('TRUSTED_HOST_CONFIGURATION_REQUIRED')
        self._product = product
        self._policy = POLICIES[product.metric_id]
        if not self._policy.partition and product.partition is not None:
            deny('INVALID_PRODUCT')
        if product.partition is not None and (type(product.partition) is not str or
            not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',product.partition)):
            deny('INVALID_PRODUCT')
        if product.metric_id=='M24' and product.partition is None:
            deny('SINGLE_TEAM_REQUIRED')
        if self._policy.period=='sprint_id':
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',product.period):
                deny('INVALID_PRODUCT')
        else:
            try:
                point = date.fromisoformat(product.period)
            except (ValueError,TypeError):
                deny('INVALID_PRODUCT')
            if point.isoformat()!=product.period or (self._policy.period=='month_start_date' and point.day!=1):
                deny('INVALID_PRODUCT')
            if product.metric_id in ('M20','M21') and point!=RECEIVABLES_SNAPSHOT:
                deny('UNSUPPORTED_SNAPSHOT')
        self._key, self._validator, self._clock = signing_key,session_validator,clock
        self._callers = {}
        self._manifest = dict(version=VERSION,metric_id=product.metric_id,period=product.period,partition=product.partition,
                              policy=vars(self._policy))
        self._manifest['governance_code'] = _hash_file(__file__)
        with duckdb.connect(str(self._database),read_only=True) as con:
            self._manifest['snapshot'] = data_fingerprint(con)

    def authenticate(self, session_token):
        try:
            principal = self._validator(session_token)
        except Exception:
            deny('UNAUTHENTICATED')
        if type(principal) is not Principal or not principal.subject:
            deny('UNAUTHENTICATED')
        if (type(principal.metrics) is not frozenset or type(principal.confidentiality) is not frozenset
            or principal.partitions is not None and type(principal.partitions) is not frozenset):
            deny('UNAUTHENTICATED')
        handle = object()
        self._callers[handle] = principal
        return handle

    def _authorize(self, caller, metric_id):
        try:
            principal = self._callers.get(caller)
        except TypeError:
            principal = None
        if principal is None:
            deny('UNAUTHENTICATED')
        if (type(metric_id) is not str or metric_id!=self._product.metric_id or
            metric_id not in principal.metrics or self._policy.confidentiality not in principal.confidentiality):
            deny('UNAUTHORIZED_SCOPE')
        if not self._policy.partition and principal.partitions is not None:
            # A restricted department/account scope never authorizes a native
            # company total. There is no approved financial rollup adapter.
            deny('UNAUTHORIZED_SCOPE')
        return principal

    def _signature(self, payload):
        return hmac.new(self._key,json.dumps(payload,sort_keys=True,default=str).encode(),hashlib.sha256).hexdigest()

    def _manifest_check(self, con):
        if _hash_file(__file__)!=self._manifest['governance_code']:
            deny('APPROVAL_VERSION_MISMATCH')
        rows = con.execute('SELECT manifest_json,signature FROM metrics.reporting_product').fetchall()
        if len(rows)!=1:
            deny('PRODUCT_INTEGRITY')
        payload = json.loads(rows[0][0])
        if payload!=self._manifest or not hmac.compare_digest(rows[0][1],self._signature(payload)):
            deny('PRODUCT_INTEGRITY')

    def prepare_release(self, *, evidence_dir=None):
        """Trusted administration only. Execute real full PQ-03; never accept approval flags.

        Existing product is immutable even across service instances/restarts. New
        data/time/product requires a separate controlled publication domain and
        an external disclosure review, not a query parameter or an overwrite.
        """
        now = utc(self._clock())
        with duckdb.connect(str(self._database)) as con:
            con.execute('BEGIN TRANSACTION')
            try:
                key,bundle,upstream = validate_definitions(con)
                if data_fingerprint(con)!=upstream:
                    deny('SNAPSHOT_MISMATCH')
                con.execute('CREATE TABLE IF NOT EXISTS metrics.reporting_product(manifest_json VARCHAR,signature VARCHAR)')
                if con.execute('SELECT count(*) FROM metrics.reporting_product').fetchone()[0]:
                    self._manifest_check(con)
                else:
                    con.execute('INSERT INTO metrics.reporting_product VALUES (?,?)',
                                [json.dumps(self._manifest,sort_keys=True),self._signature(self._manifest)])
                con.execute('''CREATE TABLE IF NOT EXISTS metrics.release_approvals(
                    approval_id VARCHAR PRIMARY KEY,payload_json VARCHAR,signature VARCHAR)''')
                con.execute('COMMIT')
            except Exception:
                con.execute('ROLLBACK')
                raise
        # No caller-controlled versions, policy, SQL, clock or evidence overrides.
        report = run_quality(self._database,evidence_dir=evidence_dir,mode='daily',policy='all',
                             batch_date=now.date(),evaluation_at=now)
        if (report['gate_decision']!='ALLOW' or report['quality_outcome']!='PASS' or
            report['counts']!={'PASS':14,'FAIL':0,'ERROR':0,'NOT_EVALUATED':0}):
            deny('FULL_QUALITY_BLOCKED')
        with duckdb.connect(str(self._database)) as con:
            con.execute('BEGIN TRANSACTION')
            try:
                self._manifest_check(con)
                if data_fingerprint(con)!=report['source_fingerprint'] or upstream!=report['source_fingerprint']:
                    deny('SNAPSHOT_MISMATCH')
                etl,wh,error,engineering = lineage(con)
                if error or engineering['status']!='PASS' or etl[0]!=report['etl_run_id'] or wh[0]!=report['warehouse_run_id']:
                    deny('LINEAGE_BLOCKED')
                self._fresh(report,etl,now)
                validate_quality_evidence(con,report)
                if validate_definitions(con)!=(key,bundle,upstream):
                    deny('DEFINITION_INTEGRITY')
                payload = dict(version=VERSION,manifest=self._manifest,quality_run=report['dq_run_id'],
                    quality_snapshot=_snapshot(con,'dq'),metric_snapshot=_snapshot(con,'metrics',METRIC_OBJECTS),
                    upstream=upstream,deployment_key=key,bundle=bundle,issued_at=now.isoformat(),
                    quality_code=self._quality_code())
                approval_id = secrets.token_hex(16)
                con.execute('INSERT INTO metrics.release_approvals VALUES (?,?,?)',
                            [approval_id,json.dumps(payload,sort_keys=True),self._signature(payload)])
                con.execute('COMMIT')
                return dict(status='QUALITY_APPROVED_SCOPE_STILL_REQUIRED',approval_id=approval_id,
                            quality_run=report['dq_run_id'])
            except Exception:
                con.execute('ROLLBACK')
                raise

    @staticmethod
    def _quality_code():
        # Includes catalog files, implementations and every official check SQL.
        names = ('dq.py','dq_catalog.py','dq_privacy.py','dq_storage.py','pipeline.py',
                 'contracts.py','validation.py','database.py','warehouse.py','verify_warehouse.py')
        paths = [ROOT/'src'/n for n in names]+[ROOT/'sql/dq'/f'{c}.sql' for c in CHECK_IDS]
        paths += [ROOT/'03_Data/csv/dq_checks_catalog.csv',ROOT/'03_Data/PulseIQ_Dataset.xlsx']
        return fingerprint({str(p.relative_to(ROOT)):_hash_file(p) for p in paths})

    @staticmethod
    def _fresh(report, etl, now):
        for instant in (utc(report['evaluation_at']),utc(report['load_at']),utc(etl[2])):
            if now<instant or now-instant>MAX_AGE:
                deny('STALE_QUALITY_OR_LOAD')

    def _approval(self, con, now):
        self._manifest_check(con)
        approvals = con.execute('SELECT payload_json,signature FROM metrics.release_approvals').fetchall()
        if not approvals:
            deny('FULL_QUALITY_APPROVAL_REQUIRED')
        valid = []
        for raw,signature in approvals:
            payload = json.loads(raw)
            if not hmac.compare_digest(signature,self._signature(payload)):
                deny('APPROVAL_INTEGRITY')
            valid.append(payload)
        payload = max(valid,key=lambda p:p['issued_at'])
        if payload['manifest']!=self._manifest or payload['quality_code']!=self._quality_code():
            deny('APPROVAL_VERSION_MISMATCH')
        key,bundle,upstream = validate_definitions(con)
        if (key,bundle,upstream)!=(payload['deployment_key'],payload['bundle'],payload['upstream']):
            deny('APPROVAL_VERSION_MISMATCH')
        if _snapshot(con,'metrics',METRIC_OBJECTS)!=payload['metric_snapshot']:
            deny('DEFINITION_INTEGRITY')
        if data_fingerprint(con)!=upstream:
            deny('SNAPSHOT_MISMATCH')
        etl,warehouse,error,engineering = lineage(con)
        if error or engineering['status']!='PASS':
            deny('LINEAGE_BLOCKED')
        if _snapshot(con,'dq')!=payload['quality_snapshot']:
            deny('QUALITY_EVIDENCE_CHANGED')
        reports = _rows(con,'SELECT * FROM dq.dq_runs WHERE dq_run_id=?',[payload['quality_run']])
        if len(reports)!=1:
            deny('FULL_QUALITY_APPROVAL_REQUIRED')
        run = reports[0]
        report = json.loads(run['report_json'])
        validate_quality_evidence(con,report)
        latest = con.execute("""SELECT dq_run_id FROM dq.dq_runs WHERE mode IN ('load','daily')
            ORDER BY started_at DESC,dq_run_id DESC LIMIT 1""").fetchone()
        if latest!=(payload['quality_run'],):
            deny('FULL_QUALITY_APPROVAL_REQUIRED')
        if (run['mode'] not in ('load','daily') or run['policy']!='all' or run['gate_decision']!='ALLOW' or
            report['counts']!={'PASS':14,'FAIL':0,'ERROR':0,'NOT_EVALUATED':0} or
            report['source_fingerprint']!=upstream or report['etl_run_id']!=etl[0] or report['warehouse_run_id']!=warehouse[0]):
            deny('FULL_QUALITY_APPROVAL_REQUIRED')
        self._fresh(report,etl,now)
        return payload

    def query(self, database, caller, metric_id, group_by=(), filters=None):
        principal = self._authorize(caller,metric_id)
        if Path(database).resolve()!=self._database:
            deny('UNAUTHORIZED_SCOPE')
        try:
            with duckdb.connect(str(self._database),read_only=True) as con:
                con.execute("SET TimeZone='UTC'")
                con.execute('BEGIN TRANSACTION')
                approval = self._approval(con,utc(self._clock()))
                if self._policy.eligibility.endswith('PENDING'):
                    deny(self._policy.eligibility)
                # Only selections of already disjoint fixed cells; never ranges/rollups.
                p = self._policy.partition
                if type(group_by) not in (tuple,list) or tuple(group_by)!=((p,) if p else ()):
                    deny('UNSAFE_REPORTING_PATTERN')
                if filters is None:
                    filters = {}
                if type(filters) is not dict or not set(filters)<=({p} if p else set()):
                    deny('UNSAFE_REPORTING_PATTERN')
                if any(type(v) is not str or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',v) for v in filters.values()):
                    deny('INVALID_FILTER')
                if p in filters and principal.partitions is not None and filters[p] not in principal.partitions:
                    deny('UNAUTHORIZED_SCOPE')
                if p in filters and self._product.partition is not None and filters[p]!=self._product.partition:
                    deny('UNAUTHORIZED_SCOPE')
                rows = self._cells(con,principal,filters)
                status = self._policy.eligibility if rows else 'WITHHELD'
                return dict(metric_id=metric_id,status=status,period=self._product.period,
                    population=('SAMPLE_TASK_FEED' if metric_id in ('M22','M23','M24','M25') else
                        'SUPPLIED_SCORING_ONLY_COVERAGE_UNVERIFIED' if metric_id=='M26' else 'OFFICIAL_DEFINITION'),
                    rows=rows,provenance=fingerprint([approval['quality_run'],approval['deployment_key'],self._manifest]))
        except Denied:
            raise
        except Exception:
            deny('GOVERNANCE_UNAVAILABLE')

    def _cells(self, con, principal, filters):
        mid, spec = self._product.metric_id,self._policy
        p,period = spec.partition,spec.period
        predicates = [f'{quote(period)}=?']
        params = [self._product.period]
        if self._product.partition is not None:
            predicates.append(f'{quote(p)}=?');params.append(self._product.partition)
        if filters:
            predicates.append(f'{quote(p)}=?');params.append(filters[p])
        # Apply identity authorization and user filter before any contributor count.
        if p and principal.partitions is not None:
            if not principal.partitions:
                return []
            if any(type(v) is not str for v in principal.partitions):
                deny('UNAUTHORIZED_SCOPE')
            predicates.append(f'{quote(p)} IN ({",".join("?" for _ in principal.partitions)})')
            params.extend(sorted(principal.partitions))
        ordering = f' ORDER BY {quote(p)}' if p else ''
        candidates = _rows(con,f'SELECT * FROM metrics.{mid.lower()} WHERE '+ ' AND '.join(predicates)+ordering,params)
        safe = []
        for row in candidates:
            if row['calculation_status'] not in ('AVAILABLE','AVAILABLE_PROVISIONAL') or row['value'] is None:
                continue
            if mid in ('M13','M14') and row['source_warning_rows']:
                # Retaining a source-history exception in the warehouse does
                # not approve its department attribution for certification.
                continue
            if spec.minimum is not None:
                ids = self._contributors(con,row)
                if not _valid_population(ids,spec.minimum):
                    continue
            cell = {p:row[p]} if p else {}
            cell.update(value=row['value'],status=spec.eligibility)
            safe.append(cell)
        return safe

    def _contributors(self, con, row):
        mid = self._product.metric_id
        if mid=='M01':
            # DISTINCT SCD employee identities at exactly the supported month end.
            return [r[0] for r in con.execute('''SELECT DISTINCT employee_id FROM dw.dim_employee
                WHERE department_id=? AND ? BETWEEN valid_from AND valid_to AND hire_date<=?
                AND (exit_date IS NULL OR exit_date>?)''',
                [row['department_id'],row['month_end'],row['month_end'],row['month_end']]).fetchall()]
        if mid in ('M13','M14'):
            eligible = ('scheduled_days>0 AND present_days>=0 AND half_days_unpaid>=0' if mid=='M13'
                        else 'present_days>0 AND late_arrivals>=0')
            return [r[0] for r in con.execute(f'''SELECT CASE WHEN {eligible} THEN employee_id END
                FROM dw.fact_attendance_monthly
                WHERE department_id=? AND date_trunc('month',period_end_date)=?''',
                [row['department_id'],self._product.period]).fetchall()]
        if mid in ('M22','M23','M25'):
            predicate = "status<>'Cancelled'" if mid=='M22' else "status='Done'"
            return [r[0] for r in con.execute(f'''SELECT task_id FROM dw.fact_task
                WHERE team_id=? AND sprint_id=? AND {predicate}''',
                [row['team_id'],self._product.period]).fetchall()]
        deny('CONTRIBUTOR_POLICY_PENDING')
