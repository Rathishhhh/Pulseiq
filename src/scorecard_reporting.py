"""Authenticated reusable company rollup of governed metrics, never page SQL.

Temporary views leave the signed source database unchanged. Ratios aggregate
official components; existing disclosure services authorize the exact output.
"""
from datetime import date, timedelta
from pathlib import Path
import hashlib

import duckdb

from .etl import ROOT
from .company_reporting import CompanyService, LOCK, quality_checks_pass
from .attendance_reporting import CompanyAttendanceService
from .budget_reporting import CompanyBudgetService
from .budget_warehouse import check as check_targets
from .metric_governance import Denied, deny
from .reporting_integrity import check_ledger
from .reporting_remediation import rows
from .scorecard_metrics import (SPECS, TARGETS, decimal, shift_month, trend, movements,
                               covered_rate_benchmark, classify, performance_summary)


# This extension changes aggregation grain, never the official definitions.
# Every branch propagates unavailable constituents instead of dropping them.
COMPANY_SQL = """
CREATE OR REPLACE TEMP VIEW pq15_company_metrics AS
SELECT 'M01' AS metric, month_start_date AS month,
 CASE WHEN count(*)=(SELECT count(*) FROM reporting.dim_department)
 AND count(value)=count(*) AND bool_and(coalesce(calculation_status='AVAILABLE',false))
 THEN sum(value) END::DECIMAL(38,12) AS value
 FROM reporting_metrics.m01 GROUP BY 2
UNION ALL
SELECT 'M05', month_start_date,
 CASE WHEN count(*)=(SELECT count(*) FROM reporting.dim_department)
 AND count(numerator)=count(*) AND count(denominator_total)=count(*)
 AND bool_and(coalesce(calculation_status='AVAILABLE' AND window_months=12,false))
 THEN 1200.0*sum(numerator)/nullif(sum(denominator_total),0) END::DECIMAL(38,12)
 FROM reporting_metrics.m05 GROUP BY 2
UNION ALL
SELECT 'M09', month_start_date,
 CASE WHEN count(value)=count(*) AND bool_and(coalesce(calculation_status='AVAILABLE' AND unattributed_rows=0 AND business_duplicate_rows=0,false))
 THEN sum(value) END::DECIMAL(38,12) FROM reporting_metrics.m09 GROUP BY 2
UNION ALL
SELECT 'M13', month_start_date,
 CASE WHEN count(*)=(SELECT count(*) FROM reporting.dim_department)
 AND count(numerator)=count(*) AND count(denominator)=count(*)
 AND bool_and(coalesce(calculation_status='AVAILABLE' AND source_warning_rows=0,false))
 THEN 100.0*sum(numerator)/nullif(sum(denominator),0) END::DECIMAL(38,12)
 FROM reporting_metrics.m13 GROUP BY 2
UNION ALL
SELECT 'M17', month_start_date, CASE WHEN calculation_status='AVAILABLE' THEN value END::DECIMAL(38,12)
 FROM reporting_metrics.m17
UNION ALL
SELECT 'M18', month_start_date, CASE WHEN calculation_status='AVAILABLE' THEN value END::DECIMAL(38,12)
 FROM reporting_metrics.m18
UNION ALL
SELECT 'M21', date_trunc('month',report_date)::DATE,
 CASE WHEN count(value)=count(*) AND bool_and(coalesce(calculation_status='AVAILABLE' AND report_date=snapshot_date,false)) THEN sum(value) END::DECIMAL(38,12)
 FROM reporting_metrics.m21 GROUP BY 2
UNION ALL
SELECT 'M22', date_trunc('month',sprint_end)::DATE,
 CASE WHEN count(numerator)=count(*) AND count(denominator)=count(*)
 AND bool_and(coalesce(calculation_status='AVAILABLE_PROVISIONAL' AND denominator>=5,false))
 THEN 100.0*sum(numerator)/nullif(sum(denominator),0) END::DECIMAL(38,12)
 FROM reporting_metrics.m22 GROUP BY 2;
"""


def code_hash():
    return hashlib.sha256(b''.join((Path(__file__).parent / n).read_bytes() for n in
        ('scorecard_metrics.py', 'scorecard_reporting.py'))).hexdigest()


def reconcile(actual, authorized):
    """Never return a governed value when its existing release was withheld."""
    actual, authorized = map(decimal, (actual, authorized))
    if actual is None or authorized is None:
        return None
    if abs(actual - authorized) > decimal('0.00000001'):
        deny('PQ15_GOVERNED_RECONCILIATION_FAILED')
    return actual


class CompanyScorecardService:
    def __init__(self, authority, warehouse=ROOT / 'data/pq10.duckdb'):
        if type(authority) is not CompanyService:
            deny('HOST_COMPANY_AUTHORITY_REQUIRED')
        self.authority = authority
        self.warehouse = Path(warehouse)
        self._code = code_hash()

    def validate(self, caller):
        self.authority._check(caller)
        if self._code != code_hash():
            deny('PQ15_CODE_CHANGED')
        check_targets(self.authority, self.warehouse)
        quality = self.authority.report['reporting_quality']
        checks = {r['check_id']: r['status'] for r in quality['checks']}
        required = ('DQ-C01','DQ-C02','DQ-C03','DQ-C04','DQ-C05','DQ-C06',
                    'DQ-C08','DQ-C09','DQ-C10','DQ-C12','DQ-C13','DQ-C14')
        if not quality_checks_pass(self.authority,checks,required):
            deny('PQ15_SCOPED_QUALITY_BLOCKED')
        with LOCK, duckdb.connect(str(self.authority.parent / 'privacy_ledger.duckdb'), read_only=True) as ledger:
            ledger.execute("SET TimeZone='UTC'")
            check_ledger(self.authority.parent, ledger)

    def query(self, caller, *, month=None, catalog_only=False):
        self.validate(caller)
        try:
            with LOCK, duckdb.connect(str(self.authority.database), read_only=True) as con:
                con.execute(COMPANY_SQL)
                source = rows(con, 'SELECT * FROM pq15_company_metrics ORDER BY month,metric')
                if con.execute('SELECT count(*) FROM (SELECT metric,month FROM pq15_company_metrics GROUP BY ALL HAVING count(*)<>1)').fetchone()[0]:
                    deny('PQ15_DUPLICATE_GRAIN')
                periods = {mid: {r['month'] for r in source if r['metric'] == mid} for mid in SPECS}
                # M21 deliberately has snapshot coverage, not monthly history.
                months = sorted(set.intersection(*(periods[mid] for mid in SPECS if mid != 'M21')))
                if not months:
                    deny('PQ15_NO_COMPARABLE_PERIODS')
                definitions = {r['metric_id']: r for r in rows(con,
                    'SELECT * FROM reporting_metrics.metric_catalog')}
                if not set(SPECS) <= definitions.keys():
                    deny('PQ15_DICTIONARY_INCOMPLETE')
                departments = con.execute('SELECT count(*) FROM reporting.dim_department').fetchone()[0]
                department_ids = {name:did for did,name in con.execute(
                    'SELECT department_id,department_name FROM reporting.dim_department').fetchall()}
                if departments < 1:
                    deny('PQ15_COMPANY_POPULATION_MISSING')
                snapshot = con.execute('SELECT DISTINCT report_date FROM reporting_metrics.m21').fetchall()
                if len(snapshot) != 1:
                    deny('PQ15_AMBIGUOUS_RECEIVABLES_SNAPSHOT')
                snapshot = snapshot[0][0]
            meta = dict(months=months, latest=months[-1], snapshot=snapshot,
                        generation=self.authority.generation.name,
                        evaluated_at=self.authority.report['evaluated_at'],
                        global_gate=self.authority.report['reporting_quality']['gate'])
            if catalog_only:
                return meta
            month = months[-1] if month is None else month
            if type(month) is not date or month not in months:
                deny('PQ15_INVALID_MONTH')
            previous = shift_month(month, -1)
            first = previous if previous in months else month
            # Native target comparisons retain PQ-10's authorization, pooling,
            # and department grain. Zero disables its discretionary amber band.
            budget = CompanyBudgetService(self.authority, self.warehouse).query(
                caller, start=first, end=month, kpis=['attendance','tasks','attrition'], amber_scale=decimal(0))
            workforce_first = previous if previous in periods['M01'] else month
            workforce = self.authority.query(caller, start=workforce_first, end=month)
            attendance = CompanyAttendanceService(self.authority).query(caller, start=first, end=month)
            approved = {}
            for r in workforce['monthly']:
                approved['M01', r['month']] = r['headcount']
            for r in attendance['monthly']:
                approved['M13', r['month']] = None if r['attendance_rate'] is None else decimal(r['attendance_rate']) * 100
            for r in budget['trend']:
                approved['M09', r['month']] = r['actual']
            # M05 is authorized as a function of already released twelve-month
            # exits and month-end headcounts, using M05's governed components.
            retention_reasons = {}
            for m in (previous, month):
                start = shift_month(m, -11)
                history = self.authority.query(caller, catalog_only=True)
                if start not in history['months']:
                    retention_reasons[m] = 'Incomplete authorized twelve-month history'
                    continue
                annual = self.authority.query(caller, start=start, end=m)
                heads = [r['headcount'] for r in annual['monthly']]
                exits = annual['exits']
                retention_reasons[m] = ('Exit count is privacy protected' if exits is None else
                                        'Month-end population is protected or insufficient')
                if len(heads) == 12 and all(v is not None and v >= 10 for v in heads) and exits is not None:
                    approved['M05', m] = decimal(1200) * decimal(exits) / decimal(sum(heads)) if sum(heads) else None
                    retention_reasons[m] = 'Authorized governed actual'
            with LOCK, duckdb.connect(str(self.authority.database), read_only=True) as con, duckdb.connect(
                    str(self.authority.parent / 'privacy_ledger.duckdb'), read_only=True) as ledger:
                ledger.execute("SET TimeZone='UTC'")
                check_ledger(self.authority.parent, ledger)
                # BudgetService reserved the exact PQ-08 native cells. No unsafe
                # cell may be hidden inside an otherwise large company total.
                native = rows(con, '''SELECT m.team_id,m.sprint_id,m.sprint_end,m.denominator,t.department_id
                    FROM reporting_metrics.m22 m LEFT JOIN reporting.dim_team t USING(team_id)''')
                import json
                for m in (first, month):
                    cells = [r for r in native if r['sprint_end'].replace(day=1) == m]
                    safe = bool(cells)
                    for r in cells:
                        key = json.dumps(['PQ08', r['team_id'], r['sprint_id']])
                        proof = ledger.execute('SELECT approved_json FROM pq06_quantitative_atoms WHERE atom_key=?', [key]).fetchone()
                        safe = safe and bool(proof) and {'done','eligible'} <= set(json.loads(proof[0]))
                    if safe:
                        approved['M22', m] = next((r['value'] for r in source if r['metric']=='M22' and r['month']==m), None)
            values = {(r['metric'],r['month']): r['value'] for r in source}
            cards = []
            for mid, spec in SPECS.items():
                definition = definitions[mid]
                def released(m):
                    actual = values.get((mid, m))
                    return (reconcile(actual, approved.get((mid,m))) if mid in ('M01','M05','M09','M13','M22')
                            else decimal(actual))
                actual = released(month)
                prior = released(previous)
                target_field = TARGETS.get(mid, {}).get('field')
                configured = [r for r in budget['configured_targets'] if r['month']==month and target_field and r[target_field] is not None]
                comparisons = [r for r in budget['scorecard'] if r['month']==month and r['metric']==mid]
                card = dict(spec, value=actual, previous=prior, month=month,
                            source_view=f'reporting_metrics.{mid.lower()}', definition=definition['business_definition'],
                            formula=definition['formula'], official_grain=definition['grain'],
                            official_unit=definition['unit'], minimum=definition['minimum_group_size'],
                            caveat=definition['caveat'], target=None, status='NO_TARGET',
                            target_view='metrics.kpi_targets', target_field=target_field,
                            target_records=configured, department_comparisons=comparisons,
                            status_rule='No source company target; company traffic light not evaluated. No official amber band.',
                            source_start=shift_month(month,-11) if mid=='M05' else month,
                            source_end=snapshot if mid=='M21' else shift_month(month,1)-timedelta(days=1),
                            trend=trend(actual,prior,spec['unit'],spec['higher']))
                if actual is None:
                    card['availability'] = ('Only the 30 Sep 2026 snapshot is supplied; historical balances cannot be reconstructed.'
                        if mid=='M21' else 'Governed input unavailable or existing disclosure authorization withheld.')
                else:
                    card['availability'] = 'Authorized governed actual'
                if mid == 'M21':
                    card['source_start'] = snapshot
                    card['trend']['text'] = 'MoM unavailable: no historical receivables snapshots'
                if mid == 'M05':
                    if actual is None:
                        card['availability'] = retention_reasons.get(month, 'Governed retention input unavailable')
                    if prior is None and previous in periods['M05']:
                        card['trend']['text'] = 'MoM unavailable: ' + retention_reasons.get(previous, 'prior governed input unavailable').lower()
                if mid == 'M09':
                    baseline = next(r for r in budget['trend'] if r['month']==month)
                    card['budget'] = {k: baseline[k] for k in ('budget','variance','variance_pct')}
                if mid == 'M22':
                    # Same disjoint eligible-task denominators as the headline;
                    # never extend D01-D09's policy to unrepresented departments.
                    benchmark = covered_rate_benchmark(
                        [(r['department_id'],r['denominator']) for r in native
                         if r['sprint_end'].replace(day=1)==month],
                        {r['department_id']:r['task_completion_target_pct'] for r in configured})
                    card['benchmark'] = dict(target=benchmark,
                        status=classify(actual,benchmark,higher=True),
                        scope='Supplied sample task feed only',
                        rule='SUM(eligible tasks * department target percent) / SUM(eligible tasks); '
                             'requires complete positive-denominator target coverage; no official amber band.')
                support_metric = {'M05':'M04','M13':'M13','M22':'M22'}.get(mid)
                if support_metric:
                    items = [dict(id=r.get('source_department') or department_ids[r['label']],
                                  label=r['label'], month=r['month'], actual=r['actual'], target=r['target'],
                                  status=r['status'], reason=r['reason'], target_reason=r['target_reason'])
                             for r in budget['scorecard'] if r['month']==month and r['metric']==support_metric]
                    card['department_performance'] = performance_summary(items,
                        title='Monthly attrition target checks (M04)' if mid=='M05' else 'Department target performance',
                        metric=support_metric, kind='target',
                        scope='Monthly exits / opening headcount; not an M05 target. Protected counts stay unevaluated.' if mid=='M05' else
                              'Supplied sample task feed only; D10 has no applicable target or task team.' if mid=='M22' else
                              'Native department targets; D00 has no target. Protected actuals stay unevaluated.')
                if mid == 'M09':
                    # Financial reporting pools stay intact, including D00+D10.
                    items = [dict(id=r['key'],label=r['label'],month=r['month'],actual=r['actual'],target=r['budget'],
                                  variance=r['variance'],reason=r['classification'],
                                  status='GREEN' if r['classification'] in ('UNDERSPEND','ON_BUDGET') else
                                         'RED' if r['classification']=='OVERSPEND' else 'NOT_EVALUATED')
                             for r in budget['monthly'] if r['month']==month]
                    card['department_performance'] = performance_summary(items,
                        title='Department budget performance', metric='M09', kind='budget',
                        scope='10 authorized reporting groups; Other departments pools D00 + D10. Budget baseline, not kpi_targets.')
                cards.append(card)
            return meta | dict(month=month, previous_month=previous, cards=cards,
                               detail_sprints=sorted({r['sprint_id'] for r in native if r['sprint_end'].replace(day=1)==month}),
                               changes=movements(cards), observed=sum(c['value'] is not None for c in cards),
                               evaluated=0, target_limitation='No official company targets or amber thresholds are supplied.',
                               department_comparisons=[r for r in budget['scorecard'] if r['month']==month],
                               target_records=[r for r in budget['configured_targets'] if r['month']==month])
        except Denied:
            raise
        except (duckdb.Error, OSError, ValueError, KeyError, TypeError, StopIteration):
            deny('PQ15_SOURCE_OR_METRIC_UNAVAILABLE')
