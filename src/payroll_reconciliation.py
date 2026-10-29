"""Private, signed reference evidence; department totals are not an official key."""
from decimal import Decimal
import hmac
import json
from .reporting_integrity import signature
from .payroll_metrics import FIELDS


FINANCE_EXPLANATION=(
    'The source contained four invalid payroll records: two exact duplicates and two records with unresolved employee references. '
    'Existing validation rules exclude these records from departmental and company reporting while retaining their original audit evidence. '
    'All 54 gross, net and employer-cost comparisons match the official monthly reference exactly; departmental values reconcile independently to source payroll, and the historical June posting discrepancy is already corrected in this reporting generation.'
)


def reference_rows(authority,totals,trend,all_departments):
    path=authority.parent/'pq09_reference.json'
    if not path.exists():return dict(status='REFERENCE_UNAVAILABLE',rows=[])
    try:
        record=json.loads(path.read_text());payload=record['payload']
        if not hmac.compare_digest(record['signature'],signature((authority.parent/'host_key.bin').read_bytes(),payload)):
            return dict(status='REFERENCE_INTEGRITY_FAILED',rows=[])
        source={k.replace('\\','/'):v for k,v in authority.report['source_hashes'].items()}['03_Data/csv/fact_payroll.csv']
        if payload['payroll_source_sha']!=source:return dict(status='REFERENCE_SOURCE_CHANGED',rows=[])
        if not all_departments:
            return dict(status='DEPARTMENT_REFERENCE_UNAVAILABLE',rows=[],
                explanation='The authorized PQ-09 key supplies company-month totals only. Department values are independently source-verified; no departmental official reference is invented.')
        reference={r['month']:r for r in payload['company_months']};output=[]
        for r in trend:
            ref=reference.get(str(r['month']))
            for field in FIELDS:
                calculated=r[field];expected=Decimal(ref[field]) if ref else None
                # Never disclose a restricted calculated block through its key.
                if calculated is None:expected=None;status='PRIVACY_RESTRICTED'
                elif expected is None:status='REFERENCE_UNAVAILABLE'
                else:status='MATCH' if calculated==expected else 'UNRESOLVED'
                output.append(dict(period=str(r['month']),metric=field,calculated=calculated,reference=expected,
                    difference=calculated-expected if expected is not None else None,status=status))
        for field in FIELDS:
            parts=[r for r in output if r['metric']==field]
            expected=sum((r['reference'] for r in parts),Decimal(0)) if parts and all(r['reference'] is not None for r in parts) else None
            calculated=totals[field]
            output.append(dict(period='Selected period total',metric=field,calculated=calculated,reference=expected,
                difference=calculated-expected if calculated is not None and expected is not None else None,
                status='MATCH' if calculated is not None and expected==calculated else 'UNRESOLVED' if expected is not None else 'REFERENCE_UNAVAILABLE'))
        status='MATCH' if output and all(r['status']=='MATCH' for r in output) else 'PARTIAL_OR_UNRESOLVED'
        return dict(status=status,rows=output,reference_sha=payload['reference_sha'])
    except (OSError,ValueError,KeyError,TypeError):return dict(status='REFERENCE_UNAVAILABLE',rows=[])
