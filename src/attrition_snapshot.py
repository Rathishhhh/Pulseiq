"""Validated historical M27 projection; never promotes rows into the current feed."""
from collections import Counter
from datetime import date
from pathlib import Path

from .contracts import read_contracts
from .validation import Source,validate
from .reporting_remediation import rows
from .metric_governance import deny

ROOT=Path(__file__).resolve().parents[1]
SNAPSHOT=date(2026,9,30)


def historical_snapshot(con):
    """Revalidate the explicit source-date cohort and its immutable recovery.

    The caller supplies the authenticated, signature-checked reporting database.
    Original quarantine, current views and global quality results stay untouched.
    Only temporary views bind the original governed M27 SQL to this snapshot.
    """
    metadata=rows(con,'SELECT feed,column_name,data_type,nullable,rule_or_allowed_values,description FROM raw.data_contracts')
    contracts=read_contracts(ROOT/'03_Data/PulseIQ_Dataset.xlsx',[list(r.values()) for r in metadata])['fact_attrition_risk']
    original=con.execute('SELECT * FROM raw.fact_attrition_risk ORDER BY _pq_record_number').df()
    frame=original[original.as_of_date==SNAPSHOT.isoformat()].reset_index(drop=True)
    if frame.empty:deny('PQ07_HISTORICAL_SNAPSHOT_MISSING')
    columns=[c.name for c in contracts]
    source=Source(frame[columns],frame[columns].values.tolist(),frame['_pq_line_end'].tolist())
    context={name:con.execute(f'SELECT * FROM raw.{name}').df() for name in ('dim_employee','dim_department')}
    validation=validate(source,contracts,context)
    if validation.schema_errors or validation.rejected:deny('PQ07_HISTORICAL_CONTRACT_INVALID')
    if frame.employee_id.duplicated().any() or frame.prediction_id.duplicated().any():
        deny('PQ07_INVALID_RISK_COHORT')
    expected=Counter(tuple(validation.typed[c][i] for c in columns) for i in validation.accepted)
    projection=','.join('"'+c+'"' for c in columns)
    retained=Counter(con.execute(f'SELECT {projection} FROM reporting_history.fact_attrition_risk WHERE as_of_date=?',[SNAPSHOT]).fetchall())
    if expected!=retained:deny('PQ07_HISTORICAL_SOURCE_CHANGED')
    # Recovery is lineage, not permission to skip today's authorization checks.
    decisions=con.execute('''SELECT count(*) FROM remediation.risk_cohort_review
        WHERE as_of_date=? AND decision='ACCEPTED_HISTORICAL_COHORT_NOT_CURRENT'
        AND validation_rule='ORIGINAL_CONTRACTS_PER_DATE_COHORT' ''',[SNAPSHOT]).fetchone()[0]
    if decisions!=len(frame):deny('PQ07_HISTORICAL_LINEAGE_INVALID')
    con.execute("CREATE OR REPLACE TEMP VIEW pq07_historical_risk AS SELECT * FROM reporting_history.fact_attrition_risk WHERE as_of_date=DATE '2026-09-30'")
    invalid=con.execute('''SELECT count(*) FROM (
        SELECT r.prediction_id,count(e.employee_key) matches FROM pq07_historical_risk r
        LEFT JOIN reporting.dim_employee e ON e.employee_id=r.employee_id
        AND r.as_of_date BETWEEN e.valid_from AND e.valid_to AND e.department_id=r.department_id
        AND e.hire_date<=r.as_of_date AND (e.exit_date IS NULL OR e.exit_date>=r.as_of_date)
        GROUP BY r.prediction_id HAVING matches<>1)''').fetchone()[0]
    if invalid:deny('PQ07_HISTORICAL_REFERENCE_INVALID')
    records=rows(con,'SELECT employee_id,department_id,as_of_date,risk_band,model_version FROM pq07_historical_risk')
    if len({(r['as_of_date'],r['model_version']) for r in records})!=1:deny('PQ07_INVALID_RISK_COHORT')
    # Apply only C11's prediction-date clause to the declared historical cohort.
    # This is not today's current-feed C11 outcome, nor an anomaly-feed approval.
    date_rule=(ROOT/'sql/dq/DQ-C11.sql').read_text(encoding='utf-8').split('UNION ALL',1)[0]
    date_rule=date_rule.replace('i_fact_attrition_risk','pq07_historical_risk').replace(
        'i_context',"(SELECT DATE '2026-09-30' AS batch_date) snapshot_context")
    if rows(con,date_rule):deny('PQ07_HISTORICAL_DATE_WINDOW_INVALID')
    sql=(ROOT/'sql/metrics/M27.sql').read_text(encoding='utf-8').replace('dw.fact_attrition_risk','pq07_historical_risk')
    native=rows(con,sql)
    for r in native:
        selected=[x for x in records if x['department_id']==r['department_id']]
        if (r['calculation_status']!='AVAILABLE' or r['numerator']!=sum(x['risk_band']=='High' for x in selected)
                or r['denominator']!=len(selected)):
            deny('PQ07_GOVERNED_RECONCILIATION_FAILED')
    proof=dict(scope='VALIDATED_HISTORICAL_SNAPSHOT_NOT_CURRENT',source_rows=len(records),
        contract_rejections=0,historical_reference_violations=0,historical_date_window_violations=0,governed_m27_cells=len(native),
        snapshot_date=SNAPSHOT,current_feed_promoted=False)
    return records,native,proof


def risk_partition(records,groups,minimum):
    """Fixed disjoint groups with safe High/non-High complementary populations.

    Keep the existing five-positive/five-complement protection. Pool unsafe
    departments instead of withholding every department when one is unsafe.
    """
    totals={key:[0,0] for key,_,_ in groups}
    for key,_,ids in groups:
        selected=[r for r in records if r['department_id'] in ids]
        totals[key]=[sum(r['risk_band']=='High' for r in selected),len(selected)]
    def safe(keys):
        high=sum(totals[k][0] for k in keys);n=sum(totals[k][1] for k in keys)
        return n>=minimum and high>=5 and n-high>=5
    nonempty={k for k in totals if totals[k][1]}
    approved={k for k in nonempty if safe({k})}
    for key in sorted(approved,key=lambda k:(totals[k][1],k)):
        if not nonempty-approved or safe(nonempty-approved):break
        approved.remove(key)
    remainder=nonempty-approved
    if remainder and not safe(remainder):return []
    blocks=[{k} for k,_,_ in groups if k in approved]
    if remainder:blocks.append(remainder)
    return blocks
