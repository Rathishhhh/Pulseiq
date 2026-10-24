"""Synthetic-only governed workforce product; never a production scope approval.

PQ-04's single-product service remains unchanged. This separate product reuses
its real, signed 14-check gate and validates an additional conservative privacy
proof over the ENTIRE published trajectory before releasing ANY filter options.
All supported queries are unions of equivalence classes of >=5 people. A small
class withholds the entire product, including its complementary cells.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
import hashlib
import hmac
import json
from pathlib import Path

import duckdb

from .etl import ROOT
from .dq_catalog import fingerprint
from .metric_governance import (
    Denied, ReportingService, _rows, deny, utc,
)

MINIMUM = 5
SQL = ROOT / 'sql/dashboard/workforce.sql'
OBJECTS = frozenset({'pq05_members', 'pq05_mix'})


@dataclass(frozen=True)
class _SyntheticBuild:
    """Host capability issued only by the fresh synthetic builder, never the UI."""
    gate: ReportingService
    source_hash: str


def _code_hash():
    return hashlib.sha256(Path(__file__).read_bytes() + SQL.read_bytes()).hexdigest()


def _extension_snapshot(con):
    # DuckDB can change CAST type quoting when a persistent view reconnects.
    # Canonicalize both sides through the parser, as PQ-04 does for its views.
    contents={}
    for name in sorted(OBJECTS):
        sql=con.execute('SELECT sql FROM duckdb_views() WHERE schema_name=? AND view_name=?',
                        ['metrics',name]).fetchone()
        if not sql:
            deny('WORKFORCE_PRODUCT_CHANGED')
        body=sql[0].split(' AS ',1)[1]
        for _ in range(3):
            con.execute('CREATE OR REPLACE TEMP VIEW __pq05_expected AS '+body)
            body=con.execute("SELECT sql FROM duckdb_views() WHERE view_name='__pq05_expected'").fetchone()[0].split(' AS ',1)[1]
        contents[name]=(body, con.execute(f'DESCRIBE metrics.{name}').fetchall(),
                        con.execute(f'SELECT * FROM metrics.{name} ORDER BY ALL').fetchall())
    return fingerprint(contents)


def _privacy_proof(con):
    rows = _rows(con, 'SELECT * FROM metrics.pq05_members ORDER BY ALL')
    if not rows:
        deny('WORKFORCE_UNAVAILABLE')
    trajectories = defaultdict(list)
    identities = set()
    for r in rows:
        if any(r[k] is None or r[k] == '' for k in r):
            deny('WORKFORCE_IDENTITY_UNAVAILABLE')
        key = (r['employee_id'], r['month_start_date'])
        # Even an event and active observation in different departments is
        # conservatively refused instead of assigning an ambiguous trajectory.
        if key in identities:
            deny('WORKFORCE_AMBIGUOUS_IDENTITY')
        identities.add(key)
        trajectories[r['employee_id']].append(tuple(v for k, v in r.items() if k != 'employee_id'))
    classes = defaultdict(int)
    for trajectory in trajectories.values():
        classes[tuple(trajectory)] += 1
    if min(classes.values()) < MINIMUM:
        deny('WORKFORCE_PRIVACY_WITHHELD')
    return {'minimum': MINIMUM, 'method': 'whole_product_trajectory_equivalence',
            'class_count': len(classes), 'smallest_class': min(classes.values())}


def _reconcile(con):
    for mid, column in (('m01', 'active'), ('m02', 'hired'), ('m03', 'exited')):
        mismatch = con.execute(f'''
            WITH actual AS (SELECT department_id,month_start_date,sum({column}) AS value
              FROM metrics.pq05_members GROUP BY ALL)
            SELECT count(*) FROM metrics.{mid} m FULL JOIN actual a
              USING(department_id,month_start_date)
            WHERE m.value IS NULL OR m.value<>coalesce(a.value,0)
        ''').fetchone()[0]
        if mismatch:
            deny('WORKFORCE_RECONCILIATION_FAILED')


class WorkforceService:
    """Trusted host provisions a separate, immutable synthetic aggregate product.

    No path, role, signing key, SQL, metric or dimension is accepted from a UI
    request. Python host execution remains a trusted boundary, as in PQ-04.
    """

    def __init__(self, capability):
        if type(capability) is not _SyntheticBuild or type(capability.gate) is not ReportingService:
            deny('SYNTHETIC_HOST_CAPABILITY_REQUIRED')
        self._gate = capability.gate
        self._database = self._gate._database
        with duckdb.connect(str(self._database)) as con:
            con.execute("SET TimeZone='UTC'")
            con.execute('BEGIN TRANSACTION')
            approval = self._gate._approval(con, utc(self._gate._clock()))
            if approval['upstream'] != capability.source_hash:
                deny('SYNTHETIC_BUILD_MISMATCH')
            # Defence against accidentally handing this factory official data.
            if con.execute("""SELECT count(*) FROM dw.dim_employee WHERE
                NOT starts_with(full_name,'PQ05 Synthetic ') OR
                NOT starts_with(employee_id,'EMP-9')""").fetchone()[0]:
                deny('SYNTHETIC_ONLY')
            con.execute(SQL.read_text(encoding='utf-8'))
            _reconcile(con)
            proof = _privacy_proof(con)
            self._manifest = dict(synthetic=True, proof=proof, code=_code_hash(),
                                  source=capability.source_hash,
                                  objects=_extension_snapshot(con))
            self._signature = self._sign(self._manifest)
            con.execute('COMMIT')

    def _sign(self, payload):
        return hmac.new(self._gate._key, json.dumps(payload, sort_keys=True).encode(),
                        hashlib.sha256).hexdigest()

    def authenticate(self, session_token):
        return self._gate.authenticate(session_token)

    def query(self, caller, *, start=None, end=None, departments=None):
        principal = self._gate._authorize(caller, 'M01')
        if not {'M01', 'M02', 'M03'} <= principal.metrics:
            deny('UNAUTHORIZED_SCOPE')
        try:
            with duckdb.connect(str(self._database), read_only=True) as con:
                con.execute("SET TimeZone='UTC'")
                con.execute('BEGIN TRANSACTION')
                approval = self._gate._approval(con, utc(self._gate._clock()))
                if (not hmac.compare_digest(self._signature, self._sign(self._manifest)) or
                    self._manifest['code'] != _code_hash() or
                    self._manifest['objects'] != _extension_snapshot(con)):
                    deny('WORKFORCE_PRODUCT_CHANGED')
                # Counts originate from the unchanged official governed views.
                counts = _rows(con, '''SELECT a.department_id,d.department_name,
                    a.month_start_date, a.value headcount,b.value hires,c.value exits
                    FROM metrics.m01 a JOIN metrics.m02 b USING(department_id,month_start_date)
                    JOIN metrics.m03 c USING(department_id,month_start_date)
                    JOIN (SELECT DISTINCT department_id,department_name FROM metrics.pq05_members) d
                    USING(department_id) ORDER BY a.month_start_date,a.department_id''')
                mix = _rows(con, 'SELECT * FROM metrics.pq05_mix ORDER BY ALL')
                if principal.partitions is not None:
                    counts = [r for r in counts if r['department_id'] in principal.partitions]
                    mix = [r for r in mix if r['department_id'] in principal.partitions]
                payload = dict(synthetic=True, status='SYNTHETIC_GOVERNED',
                               quality='14 PASS / 0 FAIL', minimum=MINIMUM,
                               provenance=approval['quality_run'], counts=counts, mix=mix)
                return select_product(payload, start=start, end=end, departments=departments)
        except Denied:
            raise
        except Exception:
            deny('WORKFORCE_GOVERNANCE_UNAVAILABLE')


def select_product(payload, *, start=None, end=None, departments=None):
    """Selections only within an already authorized, globally safe fixed product."""
    rows = payload['counts']
    periods = sorted({r['month_start_date'] for r in rows})
    options = sorted({(r['department_id'], r['department_name']) for r in rows})
    if len(periods) < 2:
        deny('WORKFORCE_UNAVAILABLE')
    # First month is an opening balance, not a selectable reporting period.
    months = periods[1:]
    start = months[0] if start is None else start
    end = months[-1] if end is None else end
    if type(start) is not date or type(end) is not date or start not in months or end not in months or start > end:
        deny('INVALID_PERIOD')
    allowed = {d for d, _ in options}
    if departments is None:
        selected = allowed
    elif type(departments) not in (list, tuple) or any(type(d) is not str for d in departments):
        deny('INVALID_FILTER')
    else:
        selected = set(departments)
        if not selected <= allowed:
            deny('UNAUTHORIZED_SCOPE')
    previous = periods[periods.index(start) - 1]
    scoped = [r for r in rows if r['department_id'] in selected]
    chosen = [r for r in scoped if start <= r['month_start_date'] <= end]
    mix = [r for r in payload['mix'] if r['department_id'] in selected and r['month_start_date'] == end]
    for r in chosen:
        if any(0 < r[k] < MINIMUM for k in ('headcount', 'hires', 'exits')):
            deny('WORKFORCE_PRIVACY_WITHHELD')
    if any(0 < r['value'] < MINIMUM for r in mix):
        deny('WORKFORCE_PRIVACY_WITHHELD')
    return {k:v for k,v in payload.items() if k not in ('counts', 'mix')} | dict(
        counts=chosen, mix=mix, months=months, departments=options, start=start, end=end,
        opening=sum(r['headcount'] for r in scoped if r['month_start_date'] == previous))
