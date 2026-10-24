"""One independently calculated, numeric controlled-fixture test per official ID."""
import math
from datetime import date

import duckdb
import pytest

from test_metrics_b4 import productivity_db
from test_metrics_b3 import finance_db
from test_metrics_b2 import payroll_db
from test_metrics import history_db,rolling_db
from src.metrics import deploy_metrics
from src.metric_catalog import METRIC_IDS
from src.verify_metrics import _independent_answers,_independent_b2_answers,_independent_b3_answers
from src.verify_metric_productivity import independent_b4_answers
from src.metric_finance import B3_GRAINS
from src.metric_productivity import B4_GRAINS
from src.metric_inputs import EMPLOYEE_METRICS


@pytest.mark.parametrize('metric_id',METRIC_IDS,ids=METRIC_IDS)
def test_official_metric_numeric_calculation(request,metric_id):
    rolling=metric_id in ('M05','M06')
    database=request.getfixturevalue('rolling_db' if rolling else 'productivity_db')
    deploy_metrics(database,stage='B1' if rolling else 'B4')
    with duckdb.connect(str(database),read_only=True) as con:
        expected=_independent_answers(con)
        if not rolling:
            expected.update(_independent_b2_answers(con)[0])
            expected.update(_independent_b3_answers(con,date(2026,9,30)))
            expected.update(independent_b4_answers(con))
        cursor=con.execute(f'SELECT * FROM metrics.{metric_id.lower()}')
        names=[c[0] for c in cursor.description]
        rows=[dict(zip(names,r)) for r in cursor.fetchall()]
        grain=(B3_GRAINS|B4_GRAINS).get(metric_id)
        if grain is None:
            grain=('employee_id' if metric_id in EMPLOYEE_METRICS else 'department_id','month_start_date')
        numeric=0
        for actual in rows:
            wanted=expected[metric_id][tuple(actual[f] for f in grain)]
            value,status=(wanted['value'],wanted['calculation_status']) if isinstance(wanted,dict) else wanted
            assert actual['calculation_status']==status
            if value is None: assert actual['value'] is None
            else:
                assert math.isclose(float(actual['value']),float(value),rel_tol=1e-12,abs_tol=1e-12)
                numeric+=1
        assert numeric>0,'A status-only fixture does not verify a business calculation'
