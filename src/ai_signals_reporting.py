"""Authenticated PQ-14 composition; no employee data crosses this boundary."""
from datetime import date
import hashlib
from pathlib import Path
import duckdb

from .company_reporting import CompanyService, LOCK, quality_checks_pass
from .metric_governance import Denied, deny
from .reporting_integrity import check_ledger
from .reporting_remediation import rows
from .ai_signals_metrics import anomaly_groups, forecasts, comparison


def code_hash():
    return hashlib.sha256(b''.join((Path(__file__).parent/n).read_bytes() for n in
        ('ai_signals_metrics.py','ai_signals_reporting.py'))).hexdigest()


class CompanyAISignalsService:
    def __init__(self, authority):
        if type(authority) is not CompanyService:
            deny('HOST_COMPANY_AUTHORITY_REQUIRED')
        self.authority = authority
        self._code = code_hash()

    def query(self, caller, *, metric='headcount_end', scope='ALL', version=None,
              start=None, end=None, categories=None, catalog_only=False):
        self.authority._check(caller)
        if code_hash() != self._code:
            deny('PQ14_CODE_CHANGED')
        quality = self.authority.report['reporting_quality']
        checks = {r['check_id']: r['status'] for r in quality['checks']}
        if not quality_checks_pass(self.authority,checks,('DQ-C01','DQ-C03','DQ-C04','DQ-C12','DQ-C13','DQ-C14')):
            deny('PQ14_SCOPED_QUALITY_BLOCKED')
        catalog = self.authority.query(caller, catalog_only=True)
        try:
            with LOCK, duckdb.connect(str(self.authority.database), read_only=True) as con:
                con.execute("SET TimeZone='UTC'")
                with duckdb.connect(str(self.authority.parent/'privacy_ledger.duckdb'), read_only=True) as ledger:
                    ledger.execute("SET TimeZone='UTC'")
                    check_ledger(self.authority.parent, ledger)
                data = forecasts(con)
                # Use the retained validated history, never expired current inputs
                # or raw records. No retrospective re-dating or rescoring.
                historical = rows(con, '''SELECT result_id,source_dataset,record_id,employee_id,
                    date_trunc('month',period)::DATE AS period,flagged,reason_code,money_at_risk,
                    model_version,scored_at FROM reporting_history.fact_anomaly''')
                groups, audit = anomaly_groups(historical)
                names = dict(con.execute('SELECT department_id,department_name FROM reporting.dim_department').fetchall())
                scopes = {'ALL': ('Whole company', None)}
                # Only single departments already admitted by workforce privacy.
                # Never sum model bounds or substitute a protected department.
                for key, label in catalog['departments']:
                    original = self.authority._catalog[key]['keys']
                    ids = [d for d, name in names.items() if name in original]
                    if len(ids) == 1:
                        scopes[ids[0]] = (label, key)
                allowed = [r for r in data if r['department_id'] in scopes]
                choices = sorted({r['metric'] for r in allowed})
                if metric not in choices:
                    deny('PQ14_INVALID_METRIC')
                scope_options = sorted({r['department_id'] for r in allowed if r['metric'] == metric})
                if scope not in scope_options:
                    deny('PQ14_INVALID_SCOPE')
                scoped = [r for r in allowed if r['metric'] == metric and r['department_id'] == scope]
                versions = sorted({(r['model_version'],r['trained_through']) for r in scoped}, key=lambda v: (v[1],v[0]))
                if not versions:
                    deny('PQ14_NO_FORECASTS')
                version = versions[-1] if version is None else version
                if version not in versions:
                    deny('PQ14_INVALID_VERSION')
                selected = [r for r in scoped if (r['model_version'],r['trained_through']) == version]
                future = sorted({r['forecast_month'] for r in selected})
                cutoff = catalog['months'][-1]
                months = sorted(set(catalog['months']) | set(future))
                default_start = date(cutoff.year,1,1)
                default_start = next((m for m in months if m >= default_start), months[0])
                meta = dict(metrics=choices,scopes=[(k,scopes[k][0]) for k in scope_options],versions=versions,
                            months=months,default_start=default_start,default_end=months[-1],
                            categories=[(r['key'],r['label']) for r in groups],cutoff=cutoff,
                            anomaly_start=min((r['period'] for r in historical),default=None),
                            anomaly_end=max((r['period'] for r in historical),default=None),
                            scored_at=max((r['scored_at'] for r in historical),default=None),
                            anomaly_models=sorted({r['model_version'] for r in historical}),
                            current_anomalies=con.execute('SELECT count(*) FROM reporting.fact_anomaly').fetchone()[0],
                            current_risk=con.execute('SELECT count(*) FROM reporting.fact_attrition_risk').fetchone()[0],
                            evaluated_at=self.authority.report['evaluated_at'],global_gate=quality['gate'],audit=audit)
                if catalog_only:
                    return meta
                start = default_start if start is None else start
                end = months[-1] if end is None else end
                if start not in months or end not in months or start > end:
                    deny('PQ14_INVALID_PERIOD')
                keys = {r['key'] for r in groups}
                if categories is not None and (type(categories) not in (list,tuple) or
                        any(type(k) is not str or k not in keys for k in categories) or len(set(categories)) != len(categories)):
                    deny('PQ14_INVALID_CATEGORY')
                groups = groups if categories is None else [r for r in groups if r['key'] in categories]
                selected = [r for r in selected if start <= r['forecast_month'] <= end]
            # Obtain actuals from the existing governed release services. Their
            # signed history and complementary suppression apply unchanged.
            actuals = {}
            past = [m for m in catalog['months'] if start <= m <= min(end,cutoff)]
            if past:
                department = None if scope == 'ALL' else [scopes[scope][1]]
                if metric == 'headcount_end':
                    observed = self.authority.query(caller,start=past[0],end=past[-1],departments=department)
                    actuals = {r['month']: r['headcount'] for r in observed['monthly']}
                else:
                    from .attrition_reporting import CompanyAttritionService
                    observed = CompanyAttritionService(self.authority).query(caller,start=past[0],end=past[-1],departments=department)
                    actuals = {r['month']: r['rate'] for r in observed['monthly']}
            table, performance = comparison(selected,actuals,cutoff)
            return meta | dict(metric=metric,scope=scopes[scope][0],version=version,start=start,end=end,
                               anomalies=groups,exposure=sum((r['exposure'] for r in groups if r['exposure'] is not None),0),
                               flagged=sum(r['count'] for r in groups),unpriced=sum(r['count'] for r in groups if r['exposure'] is None),
                               actuals=[dict(month=m,value=v) for m,v in sorted(actuals.items())],
                               errors=table,performance=performance,method=next((r['method'] for r in selected),'No forecasts in selected range'))
        except Denied:
            raise
        except (duckdb.Error,OSError,ValueError,KeyError,TypeError):
            deny('PQ14_SOURCE_UNAVAILABLE')
