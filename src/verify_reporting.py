"""Independent Python/Decimal verification of remediated official formulas."""

from datetime import date
import math

from .metric_catalog import METRIC_IDS, IMPLEMENTED_IDS
from .metric_inputs import EMPLOYEE_METRICS
from .metric_finance import B3_GRAINS
from .metric_productivity import B4_GRAINS
from .verify_metrics import _independent_answers, _independent_b2_answers, _independent_b3_answers
from .verify_metric_productivity import independent_b4_answers


class ReportingInputs:
    """Bind source reads of existing independent Python oracles to reporting.

    These oracles calculate from facts, not from metric outputs. No answer key.
    """
    def __init__(self,con):
        self.con=con

    def execute(self,sql,args=()):
        sql=sql.replace('dw.fact_anomaly','reporting_history.fact_anomaly')
        return self.con.execute(sql.replace('dw.','reporting.').replace('metrics.','reporting_metrics.'),args)


def equal(actual,expected):
    if actual is None or expected is None:
        return actual is expected
    if isinstance(actual,float):
        return math.isclose(actual,float(expected),rel_tol=1e-12,abs_tol=1e-12)
    return actual==expected


def verify(con):
    adapter=ReportingInputs(con)
    expected=_independent_answers(adapter)
    b2,_,_=_independent_b2_answers(adapter)
    expected.update(b2)
    finance=_independent_b3_answers(adapter,date(2026,9,30))
    finance.update(independent_b4_answers(adapter))
    # Independently derive unresolved months from payroll/ledger source totals.
    payroll={m:v for m,v in con.execute("SELECT date_trunc('month',period_end_date)::DATE,sum(employer_cost) FROM reporting.fact_payroll GROUP BY 1").fetchall()}
    ledger={m:v for m,v in con.execute("SELECT CAST(posting_period||'-01' AS DATE),sum(debit-credit) FROM reporting.fact_ledger WHERE account_code IN ('5001','5002','5003','5004','5005') GROUP BY 1").fetchall()}
    unresolved={m for m in payroll.keys()|ledger.keys() if m not in payroll or m not in ledger or abs(payroll[m]-ledger[m])>.01}
    for mid in ('M17','M18','M19'):
        for key,r in finance[mid].items():
            if key[0] in unresolved:
                r['value']=None
                r['calculation_status']='UNRESOLVED_PAYROLL_LEDGER'
                if mid=='M18':
                    r['numerator']=None
    comparisons={}
    for mid in METRIC_IDS:
        cursor=con.execute(f'SELECT * FROM reporting_metrics.{mid.lower()}')
        names=[c[0] for c in cursor.description]
        observed=[dict(zip(names,r)) for r in cursor.fetchall()]
        if mid in finance:
            grain=(B3_GRAINS|B4_GRAINS)[mid]
            actual={tuple(r[f] for f in grain):r for r in observed}
            wanted=finance[mid]
            wrong=sum(key not in actual or key not in wanted or
                any(not equal(actual[key][field],value) for field,value in wanted.get(key,{}).items())
                for key in actual.keys()|wanted.keys())
        else:
            subject='employee_id' if mid in EMPLOYEE_METRICS else 'department_id'
            actual={(r[subject],r['month_start_date']):(r['value'],r['calculation_status']) for r in observed}
            wanted=expected[mid]
            wrong=sum(key not in actual or key not in wanted or actual[key][1]!=wanted[key][1]
                or not equal(actual[key][0],wanted[key][0]) for key in actual.keys()|wanted.keys())
        comparisons[mid]=dict(rows=len(observed),unique_grain=len(actual)==len(observed),mismatches=wrong)
    passed=all(r['mismatches']==0 and r['unique_grain'] for r in comparisons.values())
    return dict(passed=passed,comparisons=comparisons,total_comparisons=sum(r['rows'] for r in comparisons.values()))
