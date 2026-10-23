"""Closed reporting adapters: filter, count the correct unit, suppress, release.

No caller-provided SQL, source, expression, or employee/detail projection is
accepted. Direct warehouse access is privileged and outside this boundary.
"""

from dataclasses import dataclass
import re

from .database import quote
from .etl import ROOT


class PrivacyError(ValueError):
    pass


@dataclass(frozen=True)
class Surface:
    source: str
    identity: str
    unit: str
    dimensions: tuple[str, ...]
    expression: str
    predicate: str = 'true'


# Integration examples only; not a replacement for the PQ-04 metric layer.
SURFACES = {
    'M09': Surface('dw.payroll_employee_attributed', '_wh_attributed_employee_id',
                   'employees', ('_wh_attributed_department_id', 'period_end_date'),
                   'sum(employer_cost)'),
    'M22': Surface('dw.fact_task', 'task_id', 'tasks', ('team_id', 'sprint_id'),
                   "100.0*count(*) FILTER(WHERE status='Done')/nullif(count(*),0)",
                   "status<>'Cancelled'"),
}


def minimum_group(con, metric_id):
    rows = con.execute('''SELECT minimum_group_size FROM raw.metric_dictionary
                          WHERE metric_id=?''', [metric_id]).fetchall()
    if len(rows) != 1:
        raise PrivacyError('Missing or duplicate privacy metadata')
    # raw metadata is an ingestion snapshot, not independent authorization to
    # lower an official threshold. Read only this allowlisted governance sheet.
    from openpyxl import load_workbook
    book = load_workbook(ROOT/'03_Data/PulseIQ_Dataset.xlsx',read_only=True,data_only=True)
    try:
        iterator = iter(book['metric_dictionary'].values)
        header = next(iterator)
        official = [dict(zip(header,row)) for row in iterator if row[0]==metric_id]
    finally:
        book.close()
    if len(official)!=1 or str(official[0]['minimum_group_size'])!=str(rows[0][0]):
        raise PrivacyError('Privacy metadata disagrees with the official metric definition')
    match = re.fullmatch(r'([1-9][0-9]*)( tasks)?', str(rows[0][0]))
    if not match:
        raise PrivacyError('Invalid or unavailable minimum group size')
    return int(match[1]), 'tasks' if match[2] else 'employees'


def prepare_groups(con, metric_id, group_by=(), filters=None):
    """Internal privileged operation. Never expose candidate rows to consumers."""
    if metric_id not in SURFACES:
        raise PrivacyError('Metric has no registered guarded reporting adapter')
    spec = SURFACES[metric_id]
    threshold, unit = minimum_group(con, metric_id)
    if unit != spec.unit:
        raise PrivacyError('Privacy counting unit disagrees with reporting adapter')
    group_by = tuple(group_by)
    filters = dict(filters or {})
    if len(set(group_by)) != len(group_by) or not set(group_by) <= set(spec.dimensions):
        raise PrivacyError('Unsupported grouping')
    if not set(filters) <= set(spec.dimensions):
        raise PrivacyError('Unsupported filter')
    if any(value is None or isinstance(value, (dict, list, tuple, set)) for value in filters.values()):
        raise PrivacyError('Filters require non-null scalar values')
    predicates = [spec.predicate] + [f'{quote(key)}=?' for key in filters]
    dimensions = ','.join(quote(key) for key in group_by)
    prefix = dimensions + ',' if dimensions else ''
    group_sql = f' GROUP BY {dimensions}' if dimensions else ''
    # A missing subject identity must not contribute to an approved result.
    if con.execute(f'SELECT count(*) FROM {spec.source} WHERE ({" AND ".join(predicates)}) '
                   f'AND ({quote(spec.identity)} IS NULL OR cast({quote(spec.identity)} AS VARCHAR)=\'\')',
                   list(filters.values())).fetchone()[0]:
        raise PrivacyError('Reporting source contains an unattributable subject')
    query = (f'SELECT {prefix}count(DISTINCT {quote(spec.identity)}) AS group_size,'
             f'{spec.expression} AS value FROM {spec.source} '
             f'WHERE {" AND ".join(predicates)}{group_sql}')
    cursor = con.execute(query, list(filters.values()))
    columns = [r[0] for r in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()], threshold, unit


def private_metric(con, metric_id, group_by=(), filters=None):
    """The consumer interface: only approved aggregate rows leave this function.

    Empty response deliberately does not disclose suppressed keys or counts.
    Callers must not expose raw DuckDB connections to report consumers.
    """
    rows, threshold, _ = prepare_groups(con, metric_id, group_by, filters)
    return [{k: v for k, v in row.items() if k != 'group_size'}
            for row in rows if row['group_size'] >= threshold]


def audit_groups(con, requests=None):
    """Build an internal C14 audit relation from the same guarded query path."""
    import json
    requests = requests if requests is not None else [
        dict(metric_id='M09', group_by=('_wh_attributed_department_id', 'period_end_date')),
        dict(metric_id='M22', group_by=('team_id', 'sprint_id')),
    ]
    if not requests:
        raise PrivacyError('No registered reporting requests to evaluate')
    records = []
    for request in requests:
        rows, threshold, unit = prepare_groups(con, **request)
        for row in rows:
            records.append((request['metric_id'], json.dumps(
                {k: v for k, v in row.items() if k not in {'value', 'group_size'}},
                sort_keys=True, default=str), row['group_size'], threshold, unit))
    return records


def query_private(database, metric_id, group_by=(), filters=None, *, request_id=None,
                  evaluation_at=None, evidence_dir=None):
    """Audited application boundary. Fail closed before returning any values.

    A read transaction pins the same content signature used in the persisted
    privacy decision. A changed source requires a fresh decision, not a retry.
    """
    import duckdb
    from .dq import data_fingerprint, run_quality
    # PQ-03's legacy integration example cannot substitute for PQ-04's full
    # authorization boundary. Keep its standalone PQ-03 behavior and checks.
    with duckdb.connect(str(database),read_only=True) as con:
        installed = con.execute("""SELECT count(*) FROM information_schema.tables
            WHERE table_schema='metrics' AND table_name='metric_metadata'""").fetchone()[0]
        if installed:
            raise PrivacyError('PQ-04 reporting requires the trusted B5 boundary')
    request = dict(metric_id=metric_id,group_by=tuple(group_by),filters=dict(filters or {}))
    report = run_quality(database,evidence_dir,mode='query',request_id=request_id,
                         evaluation_at=evaluation_at,privacy_requests=[request])
    if report['gate_decision']!='ALLOW':
        return []
    with duckdb.connect(str(database),read_only=True) as con:
        con.execute('BEGIN TRANSACTION')
        if data_fingerprint(con)!=report['source_fingerprint']:
            raise PrivacyError('Source changed after the privacy decision; rerun the query')
        return private_metric(con,metric_id,group_by,filters)
