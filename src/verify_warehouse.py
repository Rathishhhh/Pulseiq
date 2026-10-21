"""Verify two PQ-02 builds without replacing any PQ-01 evidence."""

import argparse
import calendar
from collections import Counter, defaultdict
from contextlib import nullcontext, redirect_stdout
import csv
from datetime import date
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
from openpyxl import load_workbook

from .etl import ROOT, run_pipeline, sha256, source_hashes
from .contracts import SOURCE_TABLES
from .database import quote
from .validation import read_csv
from .verify import equivalent, snapshot
from .warehouse import build_warehouse
from .warehouse_schema import RELATIONSHIPS, REPORTING_VIEWS, TABLES


def inspect_reference_sources(database):
    """Independent workbook/CSV investigation, never a validation-vault read."""
    names = ('dim_employee', 'dim_date', 'fact_payroll', 'fact_forecast', 'fact_task', 'fact_leave')
    exports = {name:read_csv(ROOT/'03_Data/csv'/f'{name}.csv') for name in names}
    comparison, join_map = {}, {}
    book = load_workbook(ROOT/'03_Data/PulseIQ_Dataset.xlsx', read_only=True, data_only=True)
    try:
        for row in book['README'].iter_rows(values_only=True):
            if len(row)>5 and str(row[1]).startswith('fact_') and str(row[3]).startswith('dim_'):
                join_map[row[1]] = dict(dimensions=row[3], keys=row[5])
        for name, source in exports.items():
            iterator = book[name].iter_rows(values_only=True)
            header, count, differences = list(next(iterator)), 0, 0
            for i, row in enumerate(iterator):
                count += 1
                if i >= len(source.values):
                    differences += 1
                else:
                    differences += abs(len(row)-len(source.values[i]))
                    differences += sum(not equivalent(excel, exported) for excel, exported in zip(row,source.values[i]))
            comparison[name] = dict(workbook_rows=count,csv_rows=len(source.values),
                                    header_matches=header==list(source.frame.columns),value_differences=differences,
                                    csv_row_width_errors=len(source.row_errors))
        dictionary = list(book['data_dictionary'].iter_rows(values_only=True))
        descriptions = {f'{r[0]}.{r[1]}':r[3] for r in dictionary[1:]
                        if r[0] in names and r[1] in ('employee_key','assignee_employee_id','created_date','forecast_month_key','start_date_key','end_date_key')}
    finally:
        book.close()
    employees = defaultdict(list)
    employee_keys = set()
    for row in exports['dim_employee'].frame.to_dict('records'):
        employee_keys.add(row['employee_key'])
        employees[row['employee_id']].append((date.fromisoformat(row['valid_from']),date.fromisoformat(row['valid_to']),row['employee_key']))
    calendar_keys = set(exports['dim_date'].frame.date_key)
    cases, calendar_cases, creation_diagnostics = [], [], []
    for row in exports['fact_payroll'].frame.to_dict('records'):
        if row['employee_key'] not in employee_keys:
            cases.append(dict(table='fact_payroll',key='employee_key',record_id=dict(payroll_item_id=row['payroll_item_id']),
                              employee_id=row['employee_id'],supplied_key=row['employee_key'],
                              identity_version_count=len(employees[row['employee_id']]),
                              origin='SOURCE_MISSING_REFERENCE'))
    for row in exports['fact_forecast'].frame.to_dict('records'):
        if row['forecast_month_key'] not in calendar_keys:
            month=date.fromisoformat(row['forecast_month'])
            expected=f'{month.year:04d}{month.month:02d}{calendar.monthrange(month.year,month.month)[1]:02d}'
            calendar_cases.append(dict(table='fact_forecast',key='forecast_month_key',record_id=dict(forecast_id=row['forecast_id']),
                              forecast_month=row['forecast_month'],supplied_key=row['forecast_month_key'],expected_month_end_key=expected,
                              origin='SOURCE_COVERAGE_LIMITATION'))
    with duckdb.connect(str(database),read_only=True) as con:
        accepted={r[0] for r in con.execute('SELECT task_id FROM clean.fact_task').fetchall()}
    identity_missing = 0
    version_counts, alternate_matches = Counter(), Counter()
    for row in exports['fact_task'].frame.to_dict('records'):
        if row['task_id'] not in accepted:
            continue
        history=employees[row['assignee_employee_id']]
        identity_missing += not history
        created=date.fromisoformat(row['created_date'])
        matches=[key for start,end,key in history if start<=created<=end]
        if not matches:
            events={}
            for field in ('started_date','due_date','completed_date'):
                day=date.fromisoformat(row[field]) if row[field] else None
                candidates=[key for start,end,key in history if day is not None and start<=day<=end]
                events[field]=dict(date=row[field],candidate_employee_keys=candidates)
                alternate_matches[field] += bool(candidates)
            version_counts[len(history)] += 1
            creation_diagnostics.append(dict(table='fact_task',key='created_date',record_id=dict(task_id=row['task_id']),
                              assignee_employee_id=row['assignee_employee_id'],created_date=row['created_date'],
                              identity_version_count=len(history),event_candidates=events,
                              first_version_date=min(start for start,_,_ in history).isoformat() if history else None,
                              creation_precedes_first_version=bool(history and created < min(start for start,_,_ in history)),
                              origin='NON_VALIDATING_CREATION_DATE_COMPARISON'))
        if not history:
            cases.append(dict(table='fact_task',key='assignee_employee_id',record_id=dict(task_id=row['task_id']),
                              origin='SOURCE_MISSING_REFERENCE'))
    employee_search = []
    for name in SOURCE_TABLES:
        for row in read_csv(ROOT/'03_Data/csv'/f'{name}.csv').frame.to_dict('records'):
            for employee in ('EMP-9001','EMP-9002'):
                columns=[key for key,value in row.items() if value==employee]
                if columns:
                    employee_search.append(dict(table=name,employee_id=employee,columns=columns,
                                                record_id=row.get('payroll_item_id')))
    leave_conflicts = []
    for row in exports['fact_leave'].frame.to_dict('records'):
        for role in ('start','end'):
            if row[f'{role}_date_key'] != row[f'{role}_date'].replace('-',''):
                leave_conflicts.append(dict(table='fact_leave',key=f'{role}_date_key',
                    record_id=dict(leave_request_id=row['leave_request_id']),source_date=row[f'{role}_date'],
                    source_key=row[f'{role}_date_key']))
    structure_ok = all(r['workbook_rows']==r['csv_rows'] and r['header_matches'] and not r['value_differences']
                       and not r['csv_row_width_errors'] for r in comparison.values())
    return dict(workbook_csv_agreement=structure_ok,workbook_csv_comparison=comparison,official_join_map=join_map,
                key_descriptions=descriptions,unresolved_cases=cases,source_calendar_gaps=calendar_cases,
                missing_employee_search=employee_search,source_leave_date_conflicts=leave_conflicts,
                accepted_task_identity_orphans=identity_missing,
                task_creation_date_diagnostics=creation_diagnostics,
                task_historical_attribution_rows=len(accepted),
                task_creation_gap_version_counts=dict(sorted(version_counts.items())),
                task_gap_alternative_date_match_counts=dict(alternate_matches),
                attribution_policy='All task identities are checked independently. No supplied assignment-effective date exists; creation/start/due/completion dates do not establish employee history. Creation-date comparisons are informational, not invalid task records or orphans.')


def write_summary_csv(path, rows, fields):
    with path.open('w',encoding='utf-8',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=fields,extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


def check_source_payloads(database, *, connection=None):
    """Compare every original field of every retained source row, including dates."""
    result = []
    with (nullcontext(connection) if connection is not None else duckdb.connect(str(database), read_only=True)) as con:
        # PQ-01 interprets naive source timestamps as UTC. DuckDB otherwise
        # uses the machine/session zone when casting them to TIMESTAMPTZ.
        con.execute("SET TimeZone='UTC'")
        for table, spec in TABLES.items():
            kinds = {r[0]:r[1] for r in con.execute(f'DESCRIBE dw.{quote(table)}').fetchall()}
            columns = [r[0] for r in con.execute('SELECT "column" FROM raw.data_dictionary WHERE sheet=?',[table]).fetchall()]
            join = ' AND '.join(f'd.{quote(k)}=r.{quote(k)}' for k in spec.primary_key)
            differences = ' OR '.join(f'TRY_CAST(NULLIF(trim(r.{quote(c)}), \'\') AS {kinds[c]}) IS DISTINCT FROM d.{quote(c)}' for c in columns)
            matched, changed = con.execute(f'SELECT count(*),count(*) FILTER(WHERE {differences}) FROM dw.{quote(table)} d JOIN raw.{quote(table)} r ON {join}').fetchone()
            run = con.execute("SELECT run_id FROM audit.pipeline_runs WHERE status IN ('SUCCESS','SUCCESS_WITH_WARNINGS') ORDER BY started_at DESC LIMIT 1").fetchone()[0]
            expected = con.execute('SELECT rows_passed FROM audit.table_counts WHERE run_id=? AND table_name=?',[run,table]).fetchone()[0]
            result.append(dict(table=table,changed_source_rows=changed,source_columns_checked=len(columns),
                               matched_source_identities=matched,expected_eligible_rows=expected,
                               all_eligible_identities_preserved=matched==expected))
    return result


def verify_warehouse(database=None, evidence_dir=None):
    database = Path(database or ROOT/'data/pulseiq.duckdb')
    evidence_dir = Path(evidence_dir or database.parent/'logs/pq02')
    evidence_dir.mkdir(parents=True, exist_ok=True)
    source_dir = ROOT/'03_Data/csv'
    before = source_hashes(source_dir)
    pq01_before = snapshot(database)
    paths = [ROOT/'data/logs/pq01_verification.json', ROOT/'data/logs/row_count_summary.csv']
    protected = {str(p): sha256(p) for p in paths if p.is_file()}
    first = build_warehouse(database, evidence_dir)
    second = build_warehouse(database, evidence_dir)
    investigation = inspect_reference_sources(database)
    def identity_signature(row):
        return row['table'],row['key'],tuple(sorted(row['record_id'].items()))
    investigated_rows={identity_signature(row) for row in investigation['unresolved_cases']}
    reported_rows={identity_signature(row) for row in second['orphans']}
    independently_matched = investigated_rows == reported_rows
    independently_matched = independently_matched and (
        {identity_signature(r) for r in investigation['source_leave_date_conflicts']} ==
        {identity_signature(r) for r in second['date_key_conflicts']})
    payloads = check_source_payloads(database)
    with duckdb.connect(str(database),read_only=True) as con:
        covered_forecasts = con.execute('''SELECT count(*) FROM dw.fact_forecast f
            JOIN dw.dim_date d ON f.forecast_month_key=d.date_key''').fetchone()[0]
        forecast_rows = con.execute('SELECT count(*) FROM dw.fact_forecast').fetchone()[0]
    calendar_covered = covered_forecasts == forecast_rows
    diagram = (ROOT/'docs/pq02_star_schema.md').read_text(encoding='utf-8')
    import re
    diagram_entities = set(re.findall(r'^    (\w+) \{',diagram,re.M))
    diagram_edges = set(re.findall(r'^    (\w+) [|o{}.:-]+ (\w+) : (\w+)',diagram,re.M))
    diagram_matches = (diagram_entities == set(TABLES)|{'employee_identity'} and
                       diagram_edges == {(r.target,r.table,r.column) for r in RELATIONSHIPS})
    after = source_hashes(source_dir)
    pq01_after = snapshot(database)
    protected_after = {path: sha256(path) for path in protected}
    repeatable = first.get('snapshot') is not None and first.get('snapshot') == second.get('snapshot')
    reconciled = bool(second['tables']) and all(r.get('difference') == 0 for r in second['tables'])
    no_fanout = bool(second['relationships']) and all(r['rows'] == r['joined_rows'] for r in second['relationships'])
    # Exercise PQ-01 against official sources using a disposable database only.
    with TemporaryDirectory(prefix='pulseiq-pq02-etl-check-') as name:
        temporary = Path(name)
        with redirect_stdout(io.StringIO()):
            etl = run_pipeline(database=temporary/'pq01-check.duckdb', log_dir=temporary/'logs')
        etl_counts = {field: sum(r[field] for r in etl['tables'])
                      for field in ('rows_in', 'rows_passed', 'rows_quarantined', 'discrepancy')}
    source_unchanged = before == after == source_hashes(source_dir)
    verified = (first['published'] and second['published'] and repeatable and reconciled and no_fanout
                and source_unchanged and pq01_before == pq01_after and protected == protected_after
                and investigation['workbook_csv_agreement'] and independently_matched
                and calendar_covered and all(r['changed_source_rows']==0 and r['all_eligible_identities_preserved'] for r in payloads)
                and diagram_matches and second['unsafe_dimension_attribution_rows']==0
                and second['payroll_partition_reconciled']
                and investigation['task_historical_attribution_rows']==second['unresolved_history_attribution_rows']
                and second['unexplained_orphan_rows']==0 and second['unsafe_diagnostic_count']==0
                and etl['status'] != 'FAILED' and etl_counts['discrepancy'] == 0)
    result = dict(engineering_verification_passed=verified,
                  completion_criteria_met=verified and second['completion_criteria_met'],
                  status=second['status'], runs=[first['run_id'], second['run_id']],
                  source_files_unchanged=source_unchanged, source_hashes_before=before, source_hashes_after=after,
                  pq01_current_tables_unchanged=pq01_before == pq01_after,
                  pq01_evidence_unchanged=protected == protected_after,
                  pq01_evidence_hashes=protected_after,
                  repeatability_passed=repeatable, reconciliation_passed=reconciled, no_fanout=no_fanout,
                  calendar_extension=second['calendar_extension'],forecast_calendar_coverage_passed=calendar_covered,
                  er_diagram_matches_implementation=diagram_matches,
                  acceptance_checks=second['acceptance_checks'],
                  task_attribution=second['task_attribution'],payroll_attribution=second['payroll_attribution'],
                  payroll_partition_reconciled=second['payroll_partition_reconciled'],
                  unsafe_dimension_attribution_rows=second['unsafe_dimension_attribution_rows'],
                  forecast_rows_with_calendar=covered_forecasts,source_payload_checks=payloads,
                  first_snapshot=first.get('snapshot'), second_snapshot=second.get('snapshot'),
                  pq01_etl=dict(status=etl['status'], counts=etl_counts, error=etl['error']),
                  tables=second['tables'], relationships=second['relationships'],
                  unresolved_reference_rows=len(second['orphans']), orphans=second['orphans'],
                  unresolved_source_reference_rows=second.get('unresolved_source_reference_rows'),
                  unresolved_history_attribution_rows=second.get('unresolved_history_attribution_rows'),
                  unexplained_orphan_rows=second['unexplained_orphan_rows'],unsafe_diagnostic_count=second['unsafe_diagnostic_count'],
                  orphan_summary=second['orphan_summary'],source_join_map_checks=second['source_join_map_checks'],
                  date_key_checks=second['date_key_checks'],date_key_conflicts=second['date_key_conflicts'],
                  source_reference_investigation=investigation,independent_reference_investigation_matches=independently_matched,
                  employee_history=second['employee_history'],
                  scope='PQ-02 warehouse acceptance permits explained source exceptions and explicit attribution uncertainty. This does not certify source business quality or implement PQ-03 checks.')
    path = evidence_dir/'verification.json'
    path.write_text(json.dumps(result, indent=2, default=str), encoding='utf-8')
    write_summary_csv(evidence_dir/'orphan_check_summary.csv',second['orphan_summary'],[
        'table','key','affected_rows','expected_reference','issue_code','origin','reason','downstream_impact','correction','explained','safe_to_publish'])
    write_summary_csv(evidence_dir/'reconciliation_summary.csv',second['tables'],[
        'table','source','source_rows','pq01_eligible_rows','pq01_quarantined_rows','derived_rows',
        'warehouse_expected_rows','warehouse_rows','difference','status','validation_scope','grain'])
    write_summary_csv(evidence_dir/'payroll_attribution_summary.csv',second['payroll_attribution'],[
        'view','treatment','rows','gross_pay','total_deductions','net_pay','employer_cost'])
    write_summary_csv(evidence_dir/'task_attribution_summary.csv',[second['task_attribution']],[
        'rows','verified_assignee_rows','unresolved_historical_attribution_rows','supplied_assignment_effective_date',
        'unsafe_assigned_version_rows','policy'])
    return result | dict(evidence_path=str(path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=ROOT/'data/pulseiq.duckdb')
    parser.add_argument('--evidence-dir', type=Path)
    args = parser.parse_args()
    result = verify_warehouse(args.database, args.evidence_dir)
    for key in ('engineering_verification_passed', 'completion_criteria_met', 'repeatability_passed',
                'reconciliation_passed', 'no_fanout', 'source_files_unchanged',
                'pq01_current_tables_unchanged', 'pq01_evidence_unchanged'):
        print(f'{key}: {result[key]}')
    print(f"Status: {result['status']}; unresolved reference rows: {result['unresolved_reference_rows']}")
    print(f"Unexplained orphans: {result['unexplained_orphan_rows']}; unsafe diagnostics: {result['unsafe_diagnostic_count']}")
    print(f"PQ-01 temporary ETL: {result['pq01_etl']}")
    print(f"Evidence: {result['evidence_path']}")
    return 0 if result['engineering_verification_passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
