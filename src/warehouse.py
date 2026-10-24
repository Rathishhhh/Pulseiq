"""Build PQ-02 from the current PQ-01 snapshot: python -m src.warehouse."""

import argparse
import calendar
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
from uuid import uuid4

import duckdb
import pandas as pd

from .contracts import ANOMALY_REFERENCES, CONTRACTED_TABLES, FACT_TABLES, ColumnContract
from .database import quote, sql_type, write_frame
from .etl import ROOT
from .validation import is_blank, parse_value
from .warehouse_schema import DATE_KEY_RULES, RELATIONSHIPS, REPORTING_VIEWS, TABLES


class WarehouseError(ValueError):
    """An unsafe or unreconciled input must not replace a prior warehouse."""


def scalar(con, sql, parameters=None):
    return con.execute(sql, parameters or []).fetchone()[0]


def read_inputs(con):
    """Use accepted clean identities, never unfiltered contracted raw facts."""
    run = con.execute("""SELECT run_id FROM audit.pipeline_runs
        WHERE status IN ('SUCCESS', 'SUCCESS_WITH_WARNINGS') ORDER BY started_at DESC LIMIT 1""").fetchone()
    if not run:
        raise WarehouseError("No successful PQ-01 snapshot is available")
    run_id = run[0]
    dictionary = con.execute('SELECT sheet, "column", data_type FROM raw.data_dictionary').fetchall()
    definitions = defaultdict(dict)
    for table, column, kind in dictionary:
        if table in TABLES:
            if column in definitions[table]:
                raise WarehouseError(f"Duplicate dictionary field: {table}.{column}")
            definitions[table][column] = kind
    frames, counts = {}, []
    for table, spec in TABLES.items():
        columns = definitions[table]
        if not columns or not set(spec.primary_key) <= set(columns):
            raise WarehouseError(f"Missing dictionary/primary-key definition for {table}")
        audit = con.execute("""SELECT rows_in, rows_passed, rows_quarantined, discrepancy,
            validation_status FROM audit.table_counts WHERE run_id=? AND table_name=?""", [run_id, table]).fetchone()
        if not audit or audit[3] != 0 or audit[0] != audit[1] + audit[2] or audit[4] == 'SCHEMA_FAILED':
            raise WarehouseError(f"Missing or unreconciled PQ-01 audit: {table}")
        if scalar(con, f"SELECT count(*) FROM raw.{quote(table)}") != audit[0]:
            raise WarehouseError(f"PQ-01 raw row count differs from its audit: {table}")
        if scalar(con, f"SELECT count(*) FROM raw.{quote(table)} WHERE _pq_run_id IS DISTINCT FROM ?", [run_id]):
            raise WarehouseError(f"Mixed or stale PQ-01 snapshot: {table}")
        projection = ', '.join(f'r.{quote(c)}' for c in columns)
        if table in CONTRACTED_TABLES:
            if not audit[4].startswith('VALIDATED'):
                raise WarehouseError(f"Contracted feed is not validated: {table}")
            join = ' AND '.join(f'c.{quote(k)}=r.{quote(k)}' for k in spec.primary_key)
            query = f'SELECT {projection} FROM clean.{quote(table)} c JOIN raw.{quote(table)} r ON {join}'
            if scalar(con, f'SELECT count(*) FROM clean.{quote(table)}') != audit[1]:
                raise WarehouseError(f"PQ-01 accepted row count differs from its audit: {table}")
            # Detect a raw/clean divergence, rather than copying altered raw
            # payloads using an otherwise accepted identity.
            for name, kind, *_ in con.execute(f'DESCRIBE clean.{quote(table)}').fetchall():
                raw = f"NULLIF(trim(r.{quote(name)}), '')"
                bad = scalar(con, f'''SELECT count(*) FROM clean.{quote(table)} c
                    JOIN raw.{quote(table)} r ON {join}
                    WHERE TRY_CAST({raw} AS {kind}) IS DISTINCT FROM c.{quote(name)}''')
                if bad:
                    raise WarehouseError(f"PQ-01 raw/clean values differ: {table}.{name}")
            level = 'CONTRACT_ACCEPTED; extra raw fields are not contract-validated'
        else:
            query = f'''SELECT {projection} FROM raw.{quote(table)} r WHERE NOT EXISTS (
                SELECT 1 FROM quarantine.{quote(table)} q
                WHERE q._pq_record_number=r._pq_record_number)'''
            level = 'RAW_INGESTION_ONLY; warehouse checks do not certify business quality'
        frame = con.execute(query).fetchdf().astype(object)
        if len(frame) != audit[1]:
            raise WarehouseError(f"Accepted identity join lost or multiplied rows: {table}")
        frame = frame.where(pd.notna(frame), None)
        frames[table] = frame
        counts.append(dict(table=table, source=f"{'clean' if table in CONTRACTED_TABLES else 'raw'}.{table}",
                           source_rows=audit[0], pq01_eligible_rows=audit[1], pq01_quarantined_rows=audit[2],
                           validation_scope=level, primary_key=list(spec.primary_key), grain=spec.grain))
    return run_id, frames, definitions, counts


def validate_primary_keys(frames):
    for table, frame in frames.items():
        keys = list(TABLES[table].primary_key)
        if any(frame[k].map(is_blank).any() for k in keys):
            raise WarehouseError(f"Null primary key: {table} ({', '.join(keys)})")
        if frame.duplicated(keys, keep=False).any():
            raise WarehouseError(f"Duplicate primary key: {table} ({', '.join(keys)}); no deduplication performed")


def calendar_attributes(day):
    """Calendar arithmetic from the official dictionary; no company holiday guesses."""
    end = day.replace(day=calendar.monthrange(day.year, day.month)[1])
    fiscal_year = day.year if day.month >= 4 else day.year - 1
    fiscal_month = (day.month - 4) % 12 + 1
    return dict(date=day.isoformat(), date_key=day.strftime('%Y%m%d'), year=str(day.year),
                quarter=str((day.month - 1) // 3 + 1), month_number=str(day.month),
                month_name=calendar.month_name[day.month], year_month=day.strftime('%Y-%m'),
                week_of_year=str(day.isocalendar().week), day_of_week=calendar.day_name[day.weekday()],
                is_weekend='Y' if day.weekday() >= 5 else 'N',
                financial_year=f'FY{fiscal_year}-{str(fiscal_year + 1)[-2:]}',
                fiscal_quarter=f'Q{(fiscal_month - 1) // 3 + 1}', fiscal_month_number=str(fiscal_month),
                is_month_end='Y' if day == end else 'N', month_start_date=day.replace(day=1).isoformat(),
                month_end_date=end.isoformat())


def extend_forecast_calendar(frames, definitions):
    """Append genuine forecast-horizon dates to dw only; preserve every source value."""
    source = frames['dim_date'].copy()
    source['_wh_date_origin'] = 'SOURCE'
    source['_wh_date_derivation'] = None
    definitions['dim_date'].update(_wh_date_origin='text', _wh_date_derivation='text')
    months = [parse_value(v, 'date') for v in frames['fact_forecast']['forecast_month']]
    if any(day is None for day in months):
        raise WarehouseError('Missing forecast month; calendar horizon cannot be determined')
    report = dict(source_rows=len(source), derived_rows=0, source_end=None, warehouse_end=None,
                  policy='Append calendar dates through the latest accepted forecast month end; company holidays unknown')
    if source.empty:
        if months:
            raise WarehouseError('Cannot extend an absent source calendar for forecasts')
        frames['dim_date'] = source
        return report
    # Verify arithmetic against the supplied calendar before extending it.
    for row in source.to_dict('records'):
        for field, expected in calendar_attributes(parse_value(row['date'], 'date')).items():
            if row[field] != expected:
                raise WarehouseError(f'Source calendar disagrees with documented arithmetic: {row["date"]}.{field}')
    last = max(parse_value(v, 'date') for v in source['date'])
    horizon = max((day.replace(day=calendar.monthrange(day.year, day.month)[1]) for day in months), default=last)
    rows = []
    day = last + timedelta(days=1)
    while day <= horizon:
        rows.append(calendar_attributes(day) | dict(is_holiday=None,
                    is_working_day='N' if day.weekday() >= 5 else None,
                    _wh_date_origin='DERIVED_FORECAST_CALENDAR',
                    _wh_date_derivation='Official calendar arithmetic; forecast horizon; company holiday schedule not supplied'))
        day += timedelta(days=1)
    frames['dim_date'] = pd.concat([source, pd.DataFrame(rows)], ignore_index=True) if rows else source
    report.update(derived_rows=len(rows), source_end=last.isoformat(), warehouse_end=max(last, horizon).isoformat(),
                  unknown_holiday_rows=len(rows), unknown_working_day_rows=sum(r['is_working_day'] is None for r in rows))
    return report


def derive_keys(frames, definitions):
    """Derive only verified lookup keys; preserve all original source fields."""
    employees = frames['dim_employee']
    versions = defaultdict(list)
    for row in employees.to_dict('records'):
        if is_blank(row['employee_id']):
            raise WarehouseError('dim_employee.employee_id is missing')
        start, end = parse_value(row['valid_from'], 'date'), parse_value(row['valid_to'], 'date')
        if start is None or end is None or start > end:
            raise WarehouseError(f"Invalid employee effective interval: {row['employee_key']}")
        versions[row['employee_id']].append((start, end, row['employee_key']))
    # The join map verifies person identity, not an assignment-effective event.
    # Creation/start/due/completion dates cannot establish historical assignment.
    tasks = frames['fact_task']
    tasks['employee_key'] = pd.Series([None] * len(tasks), dtype=object)
    tasks['_wh_assignee_identity_status'] = tasks['assignee_employee_id'].map(
        lambda person: 'VERIFIED' if person in versions else 'MISSING_REFERENCE')
    tasks['_wh_history_attribution_status'] = 'UNRESOLVED_ASSIGNMENT_DATE'
    tasks['_wh_history_attribution_reason'] = 'No assignment-effective date or employee version is supplied; task dates are not assignment dates.'
    definitions['fact_task']['employee_key'] = 'integer'
    for field in ('_wh_assignee_identity_status', '_wh_history_attribution_status', '_wh_history_attribution_reason'):
        definitions['fact_task'][field] = 'text'

    anomaly_keys = []
    references = {dataset: {r[key]: r for r in frames[table].to_dict('records')}
                  for dataset, (table, key, _, _) in ANOMALY_REFERENCES.items()}
    for row in frames['fact_anomaly'].to_dict('records'):
        config = ANOMALY_REFERENCES.get(row['source_dataset'])
        if config is None:
            raise WarehouseError(f"Unsupported anomaly source: {row['source_dataset']}")
        _, _, before, after = config
        identifier = row['record_id']
        ref = references[row['source_dataset']].get(after + identifier[len(before):]) if identifier.startswith(before) else None
        if ref is None or row['employee_id'] != ref['employee_id']:
            raise WarehouseError(f"Anomaly reference/employee mismatch: {row['result_id']}")
        if parse_value(row['period'], 'date').strftime('%Y-%m') != parse_value(ref['period_end_date'], 'date').strftime('%Y-%m'):
            raise WarehouseError(f"Anomaly reference month mismatch: {row['result_id']}")
        anomaly_keys.append(ref['employee_key'])
    frames['fact_anomaly']['employee_key'] = pd.Series(anomaly_keys, dtype=object)
    definitions['fact_anomaly']['employee_key'] = 'integer'

    invoices = {row['invoice_id']: row for row in frames['fact_invoice'].to_dict('records')}
    for field in ('client_id', 'service_line_account'):
        frames['fact_invoice_payment'][field] = pd.Series([
            invoices.get(identifier, {}).get(field) for identifier in frames['fact_invoice_payment']['invoice_id']
        ], dtype=object)
        definitions['fact_invoice_payment'][field] = 'text'

    parents = []
    for parent in frames['dim_account']['parent_code']:
        if is_blank(parent):
            parents.append(None)
        elif re.fullmatch(r'[0-9]+(?:\.0+)?', parent):
            parents.append(parent.split('.')[0])
        else:
            raise WarehouseError(f"Unsupported account-parent representation: {parent!r}")
    frames['dim_account']['parent_account_code'] = pd.Series(parents, dtype=object)
    definitions['dim_account']['parent_account_code'] = 'text'


def publish_table(con, table, frame, definitions):
    types, normalized = {}, frame.copy()
    for column, kind in definitions.items():
        contract = ColumnContract(column, kind, True)
        parsed = []
        for value in frame[column]:
            try:
                parsed.append(parse_value(value, kind))
            except (ValueError, TypeError, ArithmeticError) as error:
                raise WarehouseError(f"Invalid warehouse type: {table}.{column}: {value!r}: {error}") from error
        types[column] = sql_type(contract, parsed)
        normalized[column] = frame[column].map(lambda v: None if is_blank(v) else v)
    write_frame(con, 'dw', table, normalized, types)
    keys = ', '.join(quote(k) for k in TABLES[table].primary_key)
    con.execute(f'ALTER TABLE dw.{quote(table)} ADD PRIMARY KEY ({keys})')
    if table == 'dim_date':
        # date_key and date must both identify a single calendar day.
        if scalar(con, 'SELECT count(*) FROM (SELECT date FROM dw.dim_date GROUP BY date HAVING count(*)>1)'):
            raise WarehouseError('Duplicate calendar dates would multiply role-playing date joins')
        if scalar(con, "SELECT count(*) FROM dw.dim_date WHERE date IS NULL OR date_key<>cast(strftime(date,'%Y%m%d') as bigint)"):
            raise WarehouseError('Calendar date/date_key mismatch')


def explain_reference(con, rel, identity, value):
    """Only independently investigated cases may publish with missing keys.

    A failed lookup alone does not establish whether source data or a warehouse
    join caused it. Unknown cases stay unexplained and block publication.
    """
    where = ' AND '.join(f'{quote(k)}=?' for k in identity)
    columns = [r[0] for r in con.execute(f'DESCRIBE dw.{quote(rel.table)}').fetchall()]
    row = dict(zip(columns, con.execute(f'SELECT * FROM dw.{quote(rel.table)} WHERE {where}', list(identity.values())).fetchone()))
    result = dict(issue_code='UNINVESTIGATED_REFERENCE', origin='UNDETERMINED', explained=False,
                  safe_to_publish=False, cause=f'No verified explanation for {rel.table}.{rel.column}={value!r}',
                  summary_reason='No independently verified explanation is available.',
                  source_evidence={}, expected_reference=f'{rel.target}.{rel.target_column}',
                  join_map_reference='PulseIQ_Dataset.xlsx / README / How the tables join (star schema)',
                  downstream_impact='Dimension-based reporting could omit or misattribute this row.',
                  correction='Publication blocked until this relationship is investigated.')
    if rel.table == 'fact_payroll' and rel.column == 'employee_key':
        identity_versions = scalar(con, 'SELECT count(*) FROM raw.dim_employee WHERE employee_id=?', [row['employee_id']])
        key_versions = scalar(con, 'SELECT count(*) FROM raw.dim_employee WHERE try_cast(employee_key AS bigint)=?', [value])
        result['source_evidence'] = dict(employee_id=row['employee_id'], supplied_employee_key=value,
                                         period_end_date=row['period_end_date'],
                                         raw_identity_versions=identity_versions, raw_key_matches=key_versions)
        if not identity_versions and not key_versions and value is not None:
            result.update(issue_code='SOURCE_EMPLOYEE_ABSENT', origin='SOURCE_MISSING_REFERENCE',
                          explained=True, safe_to_publish=True,
                          cause=f"No supplied dim_employee.employee_key={value} or employee_id={row['employee_id']!r} exists; the source already contains this missing reference.",
                          summary_reason='Both the supplied employee version key and person identity are absent from the source employee dimension.',
                          downstream_impact='Payroll remains in totals; employee/history joins cannot attribute it. Inner joins would omit it.',
                          correction='No verified employee version exists. Preserve the supplied key and mark the row unresolved.')
    elif rel.table == 'fact_forecast' and rel.column == 'forecast_month_key':
        month = row['forecast_month']
        expected = int(month.strftime('%Y%m')+str(calendar.monthrange(month.year, month.month)[1]))
        low, high = con.execute('SELECT min(cast(date_key AS bigint)),max(cast(date_key AS bigint)) FROM raw.dim_date').fetchone()
        source_matches = scalar(con, 'SELECT count(*) FROM raw.dim_date WHERE try_cast(date_key AS bigint)=?', [value])
        result['source_evidence'] = dict(forecast_month=month, supplied_month_end_key=value,
                                         expected_month_end_key=expected, raw_calendar_matches=source_matches,
                                         raw_calendar_first_key=low, raw_calendar_last_key=high)
        # Valid future month ends must now be covered by the explicit extension.
        # A remaining gap is not covered by the old source-coverage exception.
        result['correction'] = 'Publication blocked: forecast calendar coverage or key semantics need investigation.'
    return result


def check_relationships(con):
    summaries, orphans = [], []
    for rel in RELATIONSHIPS:
        column, target = quote(rel.column), quote(rel.target_column)
        key = f'f.{column}'
        blank = f"({key} IS NULL OR trim(cast({key} AS varchar))='')"
        scope = f"cast({key} AS varchar)='ALL'" if rel.all_scope else 'false'
        permitted = f'({scope} OR {blank})' if rel.nullable else f'({scope})'
        applicable = f'NOT coalesce({permitted}, false)'
        join = f'''FROM dw.{quote(rel.table)} f LEFT JOIN dw.{quote(rel.target)} d
            ON {key}=d.{target}'''
        rows, missing, nulls, excluded = con.execute(f'''SELECT count(*),
            count(*) FILTER(WHERE {applicable} AND d.{target} IS NULL),
            count(*) FILTER(WHERE {applicable} AND {blank}),
            count(*) FILTER(WHERE coalesce({permitted}, false)) {join}''').fetchone()
        expected = scalar(con, f'SELECT count(*) FROM dw.{quote(rel.table)}')
        if rows != expected:
            raise WarehouseError(f"Fan-out join: {rel.table}.{rel.column} -> {rel.target}.{rel.target_column}")
        summaries.append(asdict(rel) | dict(rows=expected, joined_rows=rows, missing_rows=missing,
                                           prohibited_null_rows=nulls, permitted_null_or_scope_rows=excluded,
                                           status='SOURCE_ISSUES' if missing else 'PASS'))
        pk = TABLES[rel.table].primary_key
        identity = ', '.join(f'f.{quote(k)}' for k in pk)
        for record in con.execute(f'SELECT {identity}, {key} {join} WHERE {applicable} AND d.{target} IS NULL ORDER BY {identity}').fetchall():
            ids, value = record[:-1], record[-1]
            identity = dict(zip(pk, ids))
            diagnosis = explain_reference(con, rel, identity, value)
            orphans.append(dict(table=rel.table, record_id=identity, key=rel.column,
                                value=value, target=f'{rel.target}.{rel.target_column}') | diagnosis)
    return summaries, orphans


def summarize_orphans(orphans):
    groups = {}
    for row in orphans:
        key = row['table'], row['key'], row['issue_code']
        if key not in groups:
            groups[key] = dict(table=row['table'], key=row['key'], affected_rows=0,
                               expected_reference=row['expected_reference'], issue_code=row['issue_code'],
                               origin=row['origin'], reason=row['summary_reason'],
                               downstream_impact=row['downstream_impact'], correction=row['correction'],
                               explained=row['explained'], safe_to_publish=row['safe_to_publish'])
        groups[key]['affected_rows'] += 1
    return [groups[key] for key in sorted(groups)]


def check_date_semantics(con):
    """Distinguish existing date-role contradictions from missing date keys."""
    checks, conflicts = [], []
    for table, key, day, month_end in DATE_KEY_RULES:
        expression = f'last_day({quote(day)})' if month_end else quote(day)
        expected = f"cast(strftime({expression},'%Y%m%d') AS bigint)"
        condition = f'{quote(key)} IS DISTINCT FROM {expected}'
        count, mismatches = con.execute(f'SELECT count(*),count(*) FILTER(WHERE {condition}) FROM dw.{quote(table)}').fetchone()
        checks.append(dict(table=table, key=key, source_date=day, expected_role='month_end' if month_end else 'exact_date',
                           rows=count, mismatched_rows=mismatches, status='DATE_ROLE_CONFLICT' if mismatches else 'PASS'))
        columns = [r[0] for r in con.execute(f'DESCRIBE dw.{quote(table)}').fetchall()]
        for values in con.execute(f'SELECT * FROM dw.{quote(table)} WHERE {condition} ORDER BY ALL').fetchall():
            row = dict(zip(columns, values))
            verified_swap = (table == 'fact_leave' and row['start_date'] is not None and row['end_date'] is not None
                             and row['start_date'] > row['end_date']
                             and row['start_date_key'] == int(row['end_date'].strftime('%Y%m%d'))
                             and row['end_date_key'] == int(row['start_date'].strftime('%Y%m%d')))
            evidence = {name: row[name] for name in ('start_date', 'start_date_key', 'end_date', 'end_date_key')} if table == 'fact_leave' else {day: row[day], key: row[key]}
            conflicts.append(dict(table=table, record_id={k:row[k] for k in TABLES[table].primary_key}, key=key,
                issue_code='SOURCE_LEAVE_DATE_ROLE_CONFLICT' if verified_swap else 'UNINVESTIGATED_DATE_ROLE_CONFLICT',
                origin='SOURCE_CONTRADICTORY_DATES' if verified_swap else 'UNDETERMINED',
                explained=verified_swap, safe_to_publish=verified_swap, source_evidence=evidence,
                cause=('Source leave date fields are reversed relative to their supplied start/end date keys. Both original representations are retained.'
                       if verified_swap else f'{table}.{key} does not represent the documented {day} date role.'),
                expected_reference=f'dim_date.date_key ({"month end" if month_end else day})',
                downstream_impact='Date-field filters and dimension-key filters disagree; duration/date attribution must expose this conflict.',
                correction='Retain both source representations and flag both roles. Documentation defines YYYYMMDD encoding but does not establish which contradictory source values are authoritative; no replacement date or key is chosen.' if verified_swap else 'Publication blocked pending investigation.'))
    return checks, conflicts


def source_task_identity_check(con):
    rows, missing = con.execute('''SELECT count(*),count(*) FILTER(WHERE NOT EXISTS (
        SELECT 1 FROM dw.dim_employee e WHERE e.employee_id=t.assignee_employee_id)) FROM dw.fact_task t''').fetchone()
    return dict(table='fact_task', key='assignee_employee_id', expected_reference='dim_employee.employee_id',
                official_join_map='team_id, sprint_id, assignee_employee_id', rows=rows, missing_identity_rows=missing,
                status='PASS' if missing == 0 else 'MISSING_SOURCE_IDENTITY',
                policy='Join through the distinct employee_identity projection; no history version or department is inferred.')


def publish_reporting_views(con):
    """Safe person-identity and payroll projections, without changing any fact."""
    con.execute('''CREATE OR REPLACE VIEW dw.dim_date_fiscal AS
        SELECT d.*,'FY'||(year(fiscal_day)-CASE WHEN month(fiscal_day)<4 THEN 1 ELSE 0 END)::VARCHAR
            ||'-'||right((year(fiscal_day)+CASE WHEN month(fiscal_day)>=4 THEN 1 ELSE 0 END)::VARCHAR,2)
            ||' Q'||(1+floor(((month(fiscal_day)+8)%12)/3))::INTEGER::VARCHAR AS fiscal_quarter_label
        FROM dw.dim_date d CROSS JOIN LATERAL
            (SELECT try_strptime(d.date_key::VARCHAR,'%Y%m%d')::DATE AS fiscal_day) f''')
    con.execute('''CREATE OR REPLACE VIEW dw.employee_identity AS
        SELECT DISTINCT employee_id FROM dw.dim_employee''')
    verified = '''e.employee_key IS NOT NULL AND f.employee_id=e.employee_id
        AND f.department_id=e.department_id AND f.role_id=e.role_id'''
    con.execute(f'''CREATE OR REPLACE VIEW dw.payroll_all_recorded AS
        SELECT f.*,
            CASE WHEN {verified} THEN 'VERIFIED_EMPLOYEE_REFERENCE'
                ELSE 'UNATTRIBUTED_REQUIRES_INVESTIGATION' END AS _wh_employee_attribution_status,
            CASE WHEN {verified} THEN e.employee_key END AS _wh_attributed_employee_key,
            CASE WHEN {verified} THEN e.employee_id END AS _wh_attributed_employee_id,
            CASE WHEN {verified} THEN e.department_id END AS _wh_attributed_department_id
        FROM dw.fact_payroll f LEFT JOIN dw.dim_employee e ON f.employee_key=e.employee_key''')
    con.execute('''CREATE OR REPLACE VIEW dw.payroll_employee_attributed AS
        SELECT * FROM dw.payroll_all_recorded
        WHERE _wh_employee_attribution_status='VERIFIED_EMPLOYEE_REFERENCE' ''')
    con.execute('''CREATE OR REPLACE VIEW dw.payroll_unattributed AS
        SELECT * FROM dw.payroll_all_recorded
        WHERE _wh_employee_attribution_status='UNATTRIBUTED_REQUIRES_INVESTIGATION' ''')


def check_reporting(con):
    """Require exact payroll partition, and no invented task history attribution."""
    task_rows, verified, assigned, wrong_status = con.execute('''SELECT count(*),
        count(*) FILTER(WHERE _wh_assignee_identity_status='VERIFIED'),
        count(*) FILTER(WHERE employee_key IS NOT NULL),
        count(*) FILTER(WHERE _wh_history_attribution_status IS DISTINCT FROM 'UNRESOLVED_ASSIGNMENT_DATE')
        FROM dw.fact_task''').fetchone()
    task = dict(rows=task_rows, verified_assignee_rows=verified,
                unresolved_historical_attribution_rows=task_rows,
                supplied_assignment_effective_date=False,
                unsafe_assigned_version_rows=assigned+wrong_status,
                policy='Verified assignee identity is separate from unknown assignment-effective history; no task is invalidated by its creation date.')
    amounts = ('gross_pay','total_deductions','net_pay','employer_cost')
    summaries, raw_totals = [], {}
    for view, label in [('payroll_all_recorded','ALL_RECORDED'),
                        ('payroll_employee_attributed','VERIFIED_EMPLOYEE_ATTRIBUTED'),
                        ('payroll_unattributed','UNATTRIBUTED_REQUIRES_INVESTIGATION')]:
        n, *totals = con.execute(f'SELECT count(*),'+','.join(f'coalesce(sum({quote(c)}),0)' for c in amounts)+f' FROM dw.{view}').fetchone()
        raw_totals[label] = (n, *totals)
        summaries.append(dict(view=f'dw.{view}',treatment=label,rows=n,
                              **{c:str(value) for c,value in zip(amounts,totals)}))
    all_rows = raw_totals['ALL_RECORDED']
    verified_rows = raw_totals['VERIFIED_EMPLOYEE_ATTRIBUTED']
    unattributed_rows = raw_totals['UNATTRIBUTED_REQUIRES_INVESTIGATION']
    partition = all(a == b+c for a,b,c in zip(all_rows,verified_rows,unattributed_rows))
    identity_groups = scalar(con, '''SELECT count(*) FROM (
        SELECT payroll_item_id FROM (SELECT payroll_item_id FROM dw.payroll_employee_attributed
            UNION ALL SELECT payroll_item_id FROM dw.payroll_unattributed)
        GROUP BY payroll_item_id HAVING count(*)<>1)''')
    unsafe_payroll = scalar(con, '''SELECT count(*) FROM dw.payroll_employee_attributed p
        LEFT JOIN dw.dim_employee e ON p._wh_attributed_employee_key=e.employee_key
        WHERE e.employee_key IS NULL OR p.employee_id IS DISTINCT FROM e.employee_id
        OR p._wh_attributed_department_id IS DISTINCT FROM e.department_id''')
    unsafe_unattributed = scalar(con, '''SELECT count(*) FROM dw.payroll_unattributed
        WHERE _wh_attributed_employee_key IS NOT NULL OR _wh_attributed_employee_id IS NOT NULL
        OR _wh_attributed_department_id IS NOT NULL''')
    identity_fanout = scalar(con, '''SELECT count(*) FROM (
        SELECT employee_id FROM dw.employee_identity GROUP BY employee_id HAVING count(*)<>1)''')
    counts_match = all_rows[0] == scalar(con,'SELECT count(*) FROM dw.fact_payroll')
    unsafe = assigned+wrong_status+unsafe_payroll+unsafe_unattributed
    if not partition or not counts_match or identity_groups or identity_fanout or unsafe:
        raise WarehouseError('Unsafe reporting attribution, payroll partition mismatch or identity fan-out')
    return dict(task_attribution=task,payroll_attribution=summaries,
                payroll_partition_reconciled=partition and counts_match and not identity_groups,
                unsafe_dimension_attribution_rows=unsafe,
                scope='Verified payroll references do not certify point-in-time employment; source period warnings remain visible.')


def mark_reference_status(con, orphans, date_conflicts, history):
    """Keep diagnosed rows visible to SQL consumers as well as JSON evidence."""
    annotations = defaultdict(list)
    unresolved = set()
    for category, records in [('REFERENCE', orphans), ('DATE_ROLE', date_conflicts),
                              ('HISTORY', [r for check in history for r in check.get('exceptions', [])])]:
        for row in records:
            identity = tuple(row['record_id'][k] for k in TABLES[row['table']].primary_key)
            record_key = row['table'], identity
            annotations[record_key].append(dict(category=category, **row))
            if category == 'REFERENCE':
                unresolved.add(record_key)
    for table in FACT_TABLES:
        con.execute(f"ALTER TABLE dw.{quote(table)} ADD COLUMN _wh_reference_status VARCHAR DEFAULT 'RESOLVED'")
        con.execute(f"ALTER TABLE dw.{quote(table)} ADD COLUMN _wh_reference_issues VARCHAR DEFAULT '[]'")
        where = ' AND '.join(f'{quote(k)}=?' for k in TABLES[table].primary_key)
        updates = [('UNRESOLVED_EXPLAINED' if (name, identity) in unresolved else 'RESOLVED_WITH_SOURCE_WARNING',
                    json.dumps(records, default=str, sort_keys=True), *identity)
                   for (name, identity), records in annotations.items() if name == table]
        if updates:
            con.executemany(f'UPDATE dw.{quote(table)} SET _wh_reference_status=?,_wh_reference_issues=? WHERE {where}', updates)


def check_employee_history(con):
    checks = []
    overlap = con.execute('''SELECT a.employee_id,a.employee_key,b.employee_key
        FROM dw.dim_employee a JOIN dw.dim_employee b ON a.employee_id=b.employee_id
        AND a.employee_key<b.employee_key AND a.valid_from<=b.valid_to AND b.valid_from<=a.valid_to
        ORDER BY 1,2,3''').fetchall()
    checks.append(dict(check='overlapping_employee_intervals', rows=len(overlap), examples=overlap,
                       origin='SOURCE_HISTORY_OVERLAP', explained=True, safe_to_publish=True,
                       downstream_impact='Supplied surrogate-key joins stay unique. Any ambiguous date-derived employee lookup blocks publication.'))
    for table, employee, day in [
        ('fact_payroll', 'employee_id', 'period_end_date'),
        ('fact_attendance_monthly', 'employee_id', 'period_end_date'),
        ('fact_leave', 'employee_id', 'start_date'),
        ('fact_attrition_risk', 'employee_id', 'as_of_date'),
        ('fact_anomaly', 'employee_id', None),
    ]:
        join = f'FROM dw.{table} f JOIN dw.dim_employee e USING(employee_key)'
        bad = scalar(con, f'SELECT count(*) {join} WHERE f.{employee} IS DISTINCT FROM e.employee_id')
        if bad:
            raise WarehouseError(f"Employee-key identity mismatch: {table} ({bad} rows)")
        for field in ('department_id', 'role_id'):
            if field in {r[0] for r in con.execute(f'DESCRIBE dw.{table}').fetchall()}:
                bad = scalar(con, f'SELECT count(*) {join} WHERE f.{field} IS DISTINCT FROM e.{field}')
                if bad:
                    raise WarehouseError(f"Employee historical {field} mismatch: {table} ({bad} rows)")
        if day:
            outside = scalar(con, f'SELECT count(*) {join} WHERE f.{day}<e.valid_from OR f.{day}>e.valid_to')
            termination_month = 0
            if table in ('fact_payroll', 'fact_attendance_monthly'):
                termination_month = scalar(con, f'''SELECT count(*) {join} WHERE f.{day}>e.valid_to
                    AND e.valid_to=e.exit_date AND date_trunc('month',f.{day})=date_trunc('month',e.exit_date)''')
            keys = ','.join(f'f.{quote(k)}' for k in TABLES[table].primary_key)
            exceptions = []
            for record in con.execute(f'''SELECT {keys},f.employee_key,f.{day},e.valid_from,e.valid_to,e.exit_date
                {join} WHERE f.{day}<e.valid_from OR f.{day}>e.valid_to ORDER BY {keys}''').fetchall():
                ids = record[:len(TABLES[table].primary_key)]
                employee_key, fact_date, start, end, exit_date = record[len(ids):]
                same_exit_month = (table in ('fact_payroll','fact_attendance_monthly') and exit_date == end
                                   and fact_date > end and (fact_date.year,fact_date.month)==(end.year,end.month))
                after_exit = exit_date == end and fact_date > end
                exceptions.append(dict(table=table,record_id=dict(zip(TABLES[table].primary_key,ids)),key='employee_key',
                    issue_code='TERMINATION_MONTH_PERIOD_END' if same_exit_month else 'SOURCE_HISTORY_DATE_CONFLICT',
                    origin='SOURCE_MONTHLY_GRAIN_LIMITATION' if same_exit_month else 'SOURCE_TEMPORAL_CONFLICT',
                    explained=same_exit_month or after_exit,safe_to_publish=same_exit_month or after_exit,
                    source_evidence=dict(employee_key=employee_key,fact_date=fact_date,valid_from=start,valid_to=end,exit_date=exit_date),
                    cause='Month-end follows termination in the same month; the supplied final employee version is retained.' if same_exit_month else 'Fact date is outside the supplied employee-version interval.',
                    downstream_impact='The key joins without fan-out, but employment/date attribution needs the documented warning.',
                    correction='No employee rekeying or source-date modification is performed.'))
            checks.append(dict(check=f'{table}_effective_date', rows=outside, exceptions=exceptions,
                               termination_month_rows=termination_month,
                               other_outside_interval_rows=outside-termination_month,
                               policy='Preserve supplied surrogate key; report date exceptions without rekeying'))
    return checks


def warehouse_snapshot(con):
    # TIMESTAMPTZ display depends on the connection timezone. Canonicalize it
    # here as well as in the builder, so independent readers get the same hash.
    con.execute("SET TimeZone='UTC'")
    result = {}
    for table in (*TABLES, *REPORTING_VIEWS):
        # Old preserved warehouses predate this optional Level-up. Include the
        # extension whenever present, so removing it from a NEW saved snapshot
        # still changes the fingerprint and fails lineage verification. Never
        # omit a missing original mandatory table/view.
        if table == 'dim_date_fiscal' and not con.execute('''SELECT count(*)
            FROM information_schema.tables WHERE table_schema='dw' AND table_name=?''', [table]).fetchone()[0]:
            continue
        columns = [(r[0], r[1]) for r in con.execute(f'DESCRIBE dw.{quote(table)}').fetchall()]
        rows = con.execute(f'SELECT * FROM dw.{quote(table)} ORDER BY ALL').fetchall()
        result[table] = dict(rows=len(rows), columns=columns, sha256=hashlib.sha256(
            json.dumps(rows, default=str, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest())
    return result


def build_warehouse(database=None, evidence_dir=None, *, strict=False):
    """Atomically replace dw only; never update PQ-01 tables or its evidence.

    Default publication retains only explained, safely represented reference
    gaps with an explicit source-issue status. Unknown or unsafe cases always
    roll back. Strict mode also rolls back for explained source issues.
    Structural errors, duplicates, ambiguous lookups, type failures and count
    mismatches always roll back, in both modes.
    """
    database = Path(database or ROOT/'data/pulseiq.duckdb')
    if not database.is_file():
        raise WarehouseError(f'PQ-01 database does not exist: {database}')
    evidence_dir = Path(evidence_dir or database.parent/'logs/pq02')
    evidence_dir.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'_'+uuid4().hex[:8]
    report = dict(run_id=run_id, status='FAILED', completion_criteria_met=False,
                  published=False,
                  database=str(database), tables=[], relationships=[], orphans=[], employee_history=[],
                  orphan_summary=[], source_join_map_checks=[], date_key_checks=[], date_key_conflicts=[],
                  unexplained_orphan_rows=None, unsafe_diagnostic_count=None,
                  warnings=['Uncontracted inputs are ingestion-only, not business-validated.',
                            'Contracted extra fields are recovered by accepted identity from raw; rejected rows stay excluded.',
                            'Task assignee identity is verified independently; assignment-effective history is unknown for all tasks.',
                            'Every published reference gap must have a verified explanation and SQL-visible status; unknown/unsafe cases block the transaction.',
                            'Foreign keys are checked by build SQL, not physical constraints; consumers must rebuild after PQ-01 refresh.',
                            'Only the warehouse builder should write dw tables.'], error=None)
    con = duckdb.connect(str(database))
    con.execute("SET TimeZone='UTC'")
    con.execute('CREATE SCHEMA IF NOT EXISTS audit')
    con.execute('''CREATE TABLE IF NOT EXISTS audit.warehouse_runs (
        run_id VARCHAR PRIMARY KEY, processed_at TIMESTAMPTZ, status VARCHAR,
        pq01_run_id VARCHAR, report_json VARCHAR)''')
    con.execute('BEGIN TRANSACTION')
    try:
        run, frames, definitions, report['tables'] = read_inputs(con)
        report['pq01_run_id'] = run
        validate_primary_keys(frames)
        report['calendar_extension'] = extend_forecast_calendar(frames, definitions)
        validate_primary_keys(frames)
        derive_keys(frames, definitions)
        con.execute('CREATE SCHEMA IF NOT EXISTS dw')
        for table, frame in frames.items():
            publish_table(con, table, frame, definitions[table])
        for row in report['tables']:
            actual = scalar(con, f'SELECT count(*) FROM dw.{quote(row["table"])}')
            derived = report['calendar_extension']['derived_rows'] if row['table'] == 'dim_date' else 0
            expected = row['pq01_eligible_rows'] + derived
            row.update(derived_rows=derived, warehouse_expected_rows=expected,
                       warehouse_rows=actual, difference=actual-expected, status='PASS')
            if row['difference']:
                raise WarehouseError(f"Warehouse count reconciliation failed: {row['table']}")
        publish_reporting_views(con)
        report['relationships'], report['orphans'] = check_relationships(con)
        report['orphan_summary'] = summarize_orphans(report['orphans'])
        report['source_join_map_checks'] = [source_task_identity_check(con)]
        report['date_key_checks'], report['date_key_conflicts'] = check_date_semantics(con)
        report['employee_history'] = check_employee_history(con)
        report['unexplained_orphan_rows'] = sum(not r['explained'] for r in report['orphans'])
        report['unresolved_source_reference_rows'] = sum(r['origin'].startswith('SOURCE_') for r in report['orphans'])
        diagnostics = (report['orphans'] + report['date_key_conflicts']
                       + [row for check in report['employee_history'] for row in check.get('exceptions', [])])
        report['unsafe_diagnostic_count'] = sum(not r['explained'] or not r['safe_to_publish'] for r in diagnostics)
        if report['unsafe_diagnostic_count']:
            raise WarehouseError(f"Publication blocked: {report['unsafe_diagnostic_count']} unexplained or unsafe relationship/date diagnostics; inspect build evidence")
        mark_reference_status(con, report['orphans'], report['date_key_conflicts'], report['employee_history'])
        report.update(check_reporting(con))
        report['unresolved_history_attribution_rows'] = report['task_attribution']['unresolved_historical_attribution_rows']
        source_issues = bool(report['orphans'] or report['date_key_conflicts']) or any(c['rows'] for c in report['employee_history'])
        # PQ-02 requires explained orphans and safe history, not a clean PQ-03
        # source-quality result. Unknown histories are explicit, never invented.
        report['acceptance_checks'] = dict(
            all_tables_reconciled=all(r['difference']==0 for r in report['tables']),
            all_joins_without_fanout=all(r['rows']==r['joined_rows'] for r in report['relationships']),
            zero_unexplained_orphans=report['unexplained_orphan_rows']==0,
            zero_unsafe_diagnostics=report['unsafe_diagnostic_count']==0,
            zero_unsafe_dimension_attribution=report['unsafe_dimension_attribution_rows']==0,
            payroll_reporting_reconciled=report['payroll_partition_reconciled'],
            task_assignee_identity_verified=report['source_join_map_checks'][0]['missing_identity_rows']==0)
        report['completion_criteria_met'] = all(report['acceptance_checks'].values())
        report['snapshot'] = warehouse_snapshot(con)
        if source_issues and strict:
            raise WarehouseError('Strict publication blocked: unresolved source references/history; inspect build evidence')
        report['status'] = 'BUILT_WITH_SOURCE_ISSUES' if source_issues else 'BUILT'
        report['published'] = True
        con.execute('INSERT INTO audit.warehouse_runs VALUES (?, ?, ?, ?, ?)', [
            run_id, datetime.now(timezone.utc), report['status'], run, json.dumps(report, default=str)])
        con.execute('COMMIT')
    except Exception as error:
        con.execute('ROLLBACK')
        if 'snapshot' in report:
            report['candidate_snapshot'] = report.pop('snapshot')
        report.update(status='FAILED', published=False, completion_criteria_met=False, error=str(error))
        con.execute('INSERT INTO audit.warehouse_runs VALUES (?, ?, ?, ?, ?)', [
            run_id, datetime.now(timezone.utc), report['status'], report.get('pq01_run_id'), json.dumps(report, default=str)])
    finally:
        con.close()
    path = evidence_dir/f'build_{run_id}.json'
    path.write_text(json.dumps(report, indent=2, default=str), encoding='utf-8')
    report['evidence_path'] = str(path)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=ROOT/'data/pulseiq.duckdb')
    parser.add_argument('--evidence-dir', type=Path)
    parser.add_argument('--strict', action='store_true', help='Roll back publication if any source reference/history issue remains')
    args = parser.parse_args()
    result = build_warehouse(args.database, args.evidence_dir, strict=args.strict)
    print(f"PQ-02 {result['status']}; completion criteria met: {result['completion_criteria_met']}")
    print(f"Unexplained orphan rows: {result['unexplained_orphan_rows']}; unsafe diagnostics: {result['unsafe_diagnostic_count']}")
    for row in result['tables']:
        print(f"{row['table']:28} SOURCE={row['source_rows']:6} ELIGIBLE={row['pq01_eligible_rows']:6} DW={row.get('warehouse_rows', '-'):>6} DELTA={row.get('difference', '-')}")
    for rel in result['relationships']:
        if rel['missing_rows']:
            print(f"UNRESOLVED {rel['table']}.{rel['column']} -> {rel['target']}: {rel['missing_rows']} rows ({rel['prohibited_null_rows']} prohibited nulls)")
    for check in result['employee_history']:
        if check['rows']:
            print(f"HISTORY {check['check']}: {check['rows']} rows; termination-month={check.get('termination_month_rows', 0)}")
    if result['error']:
        print(result['error'])
    print(f"Evidence: {result['evidence_path']}")
    return 1 if result['status'] == 'FAILED' else 0


if __name__ == '__main__':
    raise SystemExit(main())
