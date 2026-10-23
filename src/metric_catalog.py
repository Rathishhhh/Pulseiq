"""PQ-04 official dictionary validation; no answer-key or runtime data repair."""

import csv
from pathlib import Path

from openpyxl import load_workbook

from .etl import ROOT


METRIC_IDS = tuple(f'M{i:02}' for i in range(1, 29))
IMPLEMENTED_IDS = METRIC_IDS[:6]
# Retain the B1 Python contract for existing callers/tests. B2 is an explicit
# upgrade in the same deployment system; CLI deployment defaults to B4.
STAGE_METRICS = {'B1': IMPLEMENTED_IDS, 'B2': METRIC_IDS[:15], 'B3': METRIC_IDS[:21], 'B4': METRIC_IDS}
B4_IDS = METRIC_IDS[21:]
B4_FORMULAS = {
    'M22': 'COUNT(status = Done) / COUNT(status != Cancelled)',
    'M23': 'COUNT(completed_on_time = Y) / COUNT(status = Done)',
    'M24': 'SUM(story_points) where status = Done',
    'M25': 'AVG(completed_date - started_date)',
    'M26': 'COUNT(flagged = Y) / COUNT(*)',
    'M27': 'COUNT(risk_band = High) / COUNT(*)',
    'M28': 'AVG(ABS(actual - forecast) / actual) x 100',
}
B4_CAVEATS = dict(zip(B4_IDS, ('Sample feed until the live board is ready', '', 'Do not compare across teams',
    'Negative values are data errors', 'Flags are leads, not proof',
    'Show by group only; never rank named people', 'Needs actuals for the forecast months')))
B4_DEPENDENCIES = {mid: () for mid in B4_IDS}
# Explicit contributors are development evidence, never publication approval.
B4_POLICY = {mid: {
    'minimum_subjects': 5 if mid in ('M22','M23','M25') else 10 if mid=='M27' else None,
    'count_unit': 'tasks' if mid in ('M22','M23','M25') else 'employees' if mid=='M27' else 'not_applicable',
    'public_release': 'UNAVAILABLE_PENDING_B5',
    'percentage_representation': 'PERCENTAGE_POINTS' if mid in ('M22','M23','M26','M27','M28') else 'NOT_APPLICABLE',
    'population': 'SAMPLE_TASK_FEED' if mid in ('M22','M23','M24','M25') else
        'SUPPLIED_SCORED_RESULTS_ONLY_COVERAGE_UNVERIFIED' if mid=='M26' else
        'ACCEPTED_PREDICTIONS_SEPARATE_SNAPSHOT_AND_MODEL' if mid=='M27' else
        'DEPARTMENT_HEADCOUNT_OBSERVED_FORECAST_MONTHS_TRAILING_12M_SAME_MODEL_AND_TRAINING_VINTAGE',
    'scope_approval': 'PENDING_B5',
    'confidentiality': 'PRIVILEGED_AGGREGATE_NO_EMPLOYEE_RISK_DETAILS',
} for mid in B4_IDS}
B2_IDS = METRIC_IDS[6:15]
B3_IDS = METRIC_IDS[15:21]
B3_FORMULAS = {
    'M16': '-SUM(signed_amount) for accounts 4001-4004',
    'M17': '-SUM(signed_amount) for accounts 4xxx and 5xxx',
    'M18': 'Net profit / Revenue x 100',
    'M19': 'Payroll cost / Revenue x 100',
    'M20': 'Closing receivables / revenue incl GST (last 90 days) x 90',
    'M21': 'SUM(balance_due) where due_date < report date and status not DRAFT/CANCELLED',
}
B3_DEPENDENCIES = {'M16': (), 'M17': (), 'M18': ('M16', 'M17'),
                   'M19': ('M16', 'M09'), 'M20': (), 'M21': ()}
B3_POLICY = {mid: {'minimum_subjects': None, 'count_unit': 'not_applicable',
    'public_release': 'UNAVAILABLE_PENDING_B5',
    'confidentiality': 'PRIVILEGED_FINANCIAL_AND_CLIENT_DATA',
    'definition_basis': ('LEDGER_5001_5005_PER_DICTIONARY_CAVEAT' if mid == 'M19' else
                         'DOCUMENTED_AR_INVOICE_JOURNAL_GST_INCLUSIVE' if mid == 'M20' else
                         'DOCUMENTED_SNAPSHOT_ONLY' if mid == 'M21' else 'OFFICIAL_DICTIONARY')}
    for mid in B3_IDS}
HEADER = (
    'metric_id', 'metric_name', 'business_definition', 'formula', 'source_table',
    'grain', 'time_period', 'owner_team', 'unit', 'good_direction', 'caveat',
    'minimum_group_size',
)
NA_IDS = frozenset(('M16', 'M17', 'M18', 'M19', 'M20', 'M21', 'M24', 'M26', 'M28'))
TASK_IDS = frozenset(('M22', 'M23', 'M25'))
TEN_IDS = frozenset(('M04', 'M05', 'M06', 'M27'))
# Reviewed implementation contracts. A changed official formula needs a reviewed
# SQL mapping, rather than silently inheriting an old IMPLEMENTED label.
B1_FORMULAS = {
    'M01': 'COUNT(DISTINCT employee_id) with hire_date <= month_end AND (exit_date IS NULL OR exit_date > month_end)',
    'M02': 'COUNT(employee_id) where hire_date in month',
    'M03': 'COUNT(employee_id) where exit_date in month',
    'M04': 'Exits / headcount_start x 100',
    'M05': 'SUM(exits, 12m) / AVG(headcount_end, 12m) x 100',
    'M06': 'SUM(voluntary_exits, 12m) / AVG(headcount_end, 12m) x 100',
}
# These are implementation dependencies, not an invented dictionary column.
B1_DEPENDENCIES = {'M01': (), 'M02': (), 'M03': (), 'M04': ('M03',),
                   'M05': ('M01', 'M03'), 'M06': ('M01',)}
B2_FORMULAS = {
    'M07': 'SUM(gross_pay)', 'M08': 'SUM(net_pay)', 'M09': 'SUM(employer_cost)',
    'M10': 'SUM(employer_cost) / COUNT(DISTINCT employee_id)',
    'M11': 'SUM(overtime_pay) / SUM(employer_cost) x 100',
    'M12': 'SUM(variable_pay) / SUM(gross_pay) x 100',
    'M13': '(SUM(present_days) + 0.5 x SUM(half_days_unpaid)) / SUM(scheduled_days)',
    'M14': 'SUM(late_arrivals) / SUM(present_days)',
    'M15': 'SUM(lop_days) in fact_payroll',
}
B2_DEPENDENCIES = {mid: () for mid in B2_IDS} | {
    'M10': ('M09',), 'M11': ('M09',), 'M12': ('M07',),
}
B2_POLICY = {
    mid: {'subject_unit': 'employees', 'minimum_subjects': 5,
          'public_release': 'UNAVAILABLE_PENDING_B5',
          'population': ('ALL_RECORDED_WITH_ATTRIBUTED_AND_UNATTRIBUTED_COMPONENTS'
                         if mid in ('M07', 'M08', 'M09', 'M15') else
                         'VERIFIED_ATTENDANCE_RECORDED' if mid in ('M13', 'M14') else
                         'VERIFIED_EMPLOYEE_ATTRIBUTED_PAYROLL'),
          'cohort_approval': 'PAID_EMPLOYEE_DEFINITION_PENDING' if mid == 'M10' else 'PENDING_B5',
          'complementary_totals': 'PUBLIC_INTERFACE_BLOCKED_PENDING_B5'}
    for mid in B2_IDS
}


class MetricDefinitionError(ValueError):
    """Official metadata is incomplete, inconsistent or unreviewed."""


def _index(rows, label):
    ids = [r['metric_id'] for r in rows]
    if len(ids) != 28 or len(set(ids)) != 28 or set(ids) != set(METRIC_IDS):
        raise MetricDefinitionError(f'{label} must contain exactly 28 unique IDs M01-M28')
    return {r['metric_id']: r for r in rows}


def load_metric_dictionary(source_dir=None, workbook=None):
    """Return exact official text plus separately named implementation metadata.

    Only nine specific workbook n/a / CSV blank pairs are permitted. Neither
    source is rewritten, and an arbitrary missing threshold never authorizes use.
    """
    source_dir = Path(source_dir or ROOT / '03_Data/csv')
    workbook = Path(workbook or source_dir.parent / 'PulseIQ_Dataset.xlsx')
    with (source_dir / 'metric_dictionary.csv').open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != HEADER:
            raise MetricDefinitionError('CSV metric dictionary headers disagree with the official contract')
        exported = list(reader)
    if any(set(r) != set(HEADER) or any(v is None for v in r.values()) for r in exported):
        raise MetricDefinitionError('Malformed metric dictionary CSV row')
    book = load_workbook(workbook, read_only=True, data_only=True)
    try:
        if 'metric_dictionary' not in book.sheetnames:
            raise MetricDefinitionError('Missing official metric_dictionary worksheet')
        iterator = iter(book['metric_dictionary'].values)
        if tuple(next(iterator, ())) != HEADER:
            raise MetricDefinitionError('Workbook metric dictionary headers disagree with the official contract')
        official = [dict(zip(HEADER, ('' if x is None else str(x) for x in row)))
                    for row in iterator if any(x is not None for x in row)]
    finally:
        book.close()
    official, exported = _index(official, 'Workbook'), _index(exported, 'CSV')
    result = []
    for metric_id in METRIC_IDS:
        row, other = official[metric_id], exported[metric_id]
        for field in HEADER:
            permitted = (metric_id in NA_IDS and field == 'minimum_group_size'
                         and row[field] == 'n/a' and other[field] == '')
            if row[field] != other[field] and not permitted:
                raise MetricDefinitionError(f'Workbook/CSV disagreement: {metric_id}.{field}')
            if field != 'caveat' and not row[field].strip():
                raise MetricDefinitionError(f'Missing official metadata: {metric_id}.{field}')
        expected = ('n/a' if metric_id in NA_IDS else '5 tasks' if metric_id in TASK_IDS
                    else '10' if metric_id in TEN_IDS else '5')
        if row['minimum_group_size'] != expected:
            raise MetricDefinitionError(f'Unreviewed privacy threshold: {metric_id}')
        if metric_id in IMPLEMENTED_IDS:
            expected_source = ('fact_headcount_monthly / dim_employee' if metric_id == 'M01'
                               else 'fact_headcount_monthly')
            expected_unit = 'count' if metric_id in IMPLEMENTED_IDS[:3] else 'percent'
            expected_period = ('Month end' if metric_id == 'M01' else '12 months'
                               if metric_id in ('M05', 'M06') else 'Month')
            if (row['formula'] != B1_FORMULAS[metric_id] or row['grain'] != 'Department x month'
                    or row['source_table'] != expected_source or row['unit'] != expected_unit
                    or row['time_period'] != expected_period):
                raise MetricDefinitionError(f'Unreviewed B1 calculation definition: {metric_id}')
        if metric_id in B2_IDS:
            employee_grain = metric_id in ('M07', 'M08', 'M09', 'M15')
            expected_grain = 'Employee x month' if employee_grain else 'Department x month'
            expected_source = 'fact_attendance_monthly' if metric_id in ('M13', 'M14') else 'fact_payroll'
            expected_unit = ('ratio' if metric_id in ('M13', 'M14') else 'days' if metric_id == 'M15'
                             else 'percent' if metric_id in ('M11', 'M12') else 'INR')
            if (row['formula'] != B2_FORMULAS[metric_id] or row['grain'] != expected_grain
                    or row['source_table'] != expected_source or row['unit'] != expected_unit
                    or row['time_period'] != 'Month'):
                raise MetricDefinitionError(f'Unreviewed B2 calculation definition: {metric_id}')
        if metric_id in B3_IDS:
            expected_source = ('fact_invoice, fact_ledger' if metric_id == 'M20' else
                               'fact_invoice' if metric_id == 'M21' else
                               'fact_payroll + fact_ledger' if metric_id == 'M19' else 'fact_ledger')
            expected_grain = 'Account x month' if metric_id == 'M16' else 'Client x date' if metric_id == 'M21' else 'Month'
            expected_period = '90 days' if metric_id == 'M20' else 'Point in time' if metric_id == 'M21' else 'Month'
            expected_unit = 'percent' if metric_id in ('M18','M19') else 'days' if metric_id == 'M20' else 'INR'
            if (row['formula'] != B3_FORMULAS[metric_id] or row['source_table'] != expected_source
                    or row['grain'] != expected_grain or row['time_period'] != expected_period
                    or row['unit'] != expected_unit
                    or (metric_id == 'M19' and row['caveat'] != 'Use ledger payroll accounts to avoid mismatch')
                    or (metric_id == 'M20' and row['caveat'] != 'Carried-in invoices included')):
                raise MetricDefinitionError(f'Unreviewed B3 calculation definition: {metric_id}')
        if metric_id in B4_IDS:
            source = ('fact_task' if metric_id in B4_IDS[:4] else 'fact_anomaly' if metric_id=='M26'
                      else 'fact_attrition_risk' if metric_id=='M27' else 'fact_forecast vs fact_headcount')
            grain = 'Team x sprint' if metric_id in B4_IDS[:4] else 'Source x month' if metric_id=='M26' else 'Department' if metric_id=='M27' else 'Department x month'
            period = 'Sprint' if metric_id in B4_IDS[:4] else 'Month' if metric_id=='M26' else 'Point in time' if metric_id=='M27' else 'Rolling'
            unit = 'points' if metric_id=='M24' else 'days' if metric_id=='M25' else 'percent'
            if (row['formula']!=B4_FORMULAS[metric_id] or row['source_table']!=source or row['grain']!=grain
                    or row['time_period']!=period or row['unit']!=unit or row['caveat']!=B4_CAVEATS[metric_id]):
                raise MetricDefinitionError(f'Unreviewed B4 calculation definition: {metric_id}')
        result.append(row | {
            'minimum_group_size_csv': other['minimum_group_size'],
            'minimum_subjects': None if expected == 'n/a' else int(expected.split()[0]),
            'count_unit': 'not_applicable' if expected == 'n/a' else
                          'tasks' if metric_id in TASK_IDS else 'employees',
            'implementation_dependencies': (B1_DEPENDENCIES | B2_DEPENDENCIES | B3_DEPENDENCIES | B4_DEPENDENCIES).get(metric_id),
        })
    return result
