"""Post-independent reference comparison. Never used by transformation or UI."""
import argparse
import csv
from collections import Counter
from datetime import datetime,timezone,date
from decimal import Decimal as D
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.reporting_integrity import sha

OUT=Path('data/logs/pq13');PUBLIC=Path('docs/evidence/pq13')
FIELDS={
 'employer_cost':('employer_cost',D('.005')),'gross_pay':('gross_pay',D('.005')),
 'overtime_pay':('overtime_cost',D('.005')),'employees_paid':('paid_employees',D(0)),
 'overtime_hours':('overtime_hours',D('.000000001')),'attendance_rate':('attendance_rate',D('.00005')),
 'headcount_end':('headcount_end',D(0)),'hires':('hires',D(0)),'exits':('exits',D(0)),
 'attrition_rate_monthly_pct':('attrition_pct',D('.005000001')),
 'cost_per_head':('cost_per_paid_employee',D('.005000001')),
 'overtime_share_pct':('overtime_share_pct',D('.005000001')),
}


def reconcile(reference):
    seal=json.loads((OUT/'pre_reference_seal.json').read_text())
    assert seal['reference_accessed'] is False
    # Verify immutable initial calculations, not just a self-reported status.
    for p,h in seal['files'].items():
        if p.startswith('data/logs/'):assert sha(p)==h,p
    PUBLIC.mkdir(parents=True,exist_ok=True)
    if not reference.is_file():
        result=dict(status='BLOCKED',reason='REFERENCE_UNAVAILABLE',reference=str(reference))
        (PUBLIC/'reconciliation.json').write_text(json.dumps(result,indent=2));return result
    def read(p):
        with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
    actual=read(OUT/'private_department_month.csv');refs=read(reference)
    def index(items):
        keys=[(r['department_id'],r['month']) for r in items];assert len(keys)==len(set(keys)),'Duplicate reference/output keys'
        return dict(zip(keys,items))
    a=index(actual);b=index(refs);comparisons=[]
    for k in sorted(a.keys()|b.keys()):
        if k not in a or k not in b:continue
        for field,(target,tol) in FIELDS.items():
            av=D(a[k][target]) if target in a[k] and a[k][target] else None
            if field=='overtime_share_pct':av=D(100)*D(a[k]['overtime_cost'])/D(a[k]['employer_cost']) if a[k]['employer_cost'] and D(a[k]['employer_cost']) else None
            bv=D(b[k][field]) if b[k].get(field) else None
            diff=av-bv if av is not None and bv is not None else None
            status='MATCH' if (abs(diff)<=tol if diff is not None else av==bv) else 'MISMATCH'
            explanation='Within documented precision tolerance' if status=='MATCH' else 'Unresolved: inspect source corrections and reference scope'
            if status=='MISMATCH' and field in ('employer_cost','gross_pay','overtime_pay','overtime_hours','attendance_rate','employees_paid','cost_per_head','overtime_share_pct'):
                explanation='Unresolved: source exclusion, correction, period or reference-scope differences require investigation. No cause is asserted without evidence.'
            comparisons.append(dict(department_id=k[0],month=k[1],metric=field,actual=av,reference=bv,
                signed_difference=diff,absolute_difference=abs(diff) if diff is not None else None,
                percentage_difference=diff/abs(bv)*100 if diff is not None and bv else None,
                tolerance=tol,status=status,explanation=explanation))
    for name,items in [('reference_comparisons.csv',comparisons),('reference_discrepancies.csv',[r for r in comparisons if r['status']=='MISMATCH'])]:
        with (OUT/name).open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(comparisons[0]));w.writeheader();w.writerows(items)
    by={f:dict(Counter(r['status'] for r in comparisons if r['metric']==f)) for f in FIELDS}
    output_only=sorted(a.keys()-b.keys());ref_only=sorted(b.keys()-a.keys())
    result=dict(status='MATCH' if all(r['status']=='MATCH' for r in comparisons) and not ref_only else 'DIFFERENCES_DOCUMENTED',
       checked_at=datetime.now(timezone.utc).isoformat(),independent_seal_sha256=sha(OUT/'pre_reference_seal.json'),
       reference_path=str(reference),reference_sha256=sha(reference),reference_rows=len(refs),output_rows=len(actual),
       matched_keys=len(a.keys()&b.keys()),reference_only_keys=ref_only,output_only_keys=output_only,
       output_only_explanation='693 legitimate headcount-only keys before April 2025; reference covers only the 18 combined-feed months.',
       comparisons=len(comparisons),matches=sum(r['status']=='MATCH' for r in comparisons),mismatches=sum(r['status']=='MISMATCH' for r in comparisons),
       by_field=by,leave_reference='NOT_IN_REFERENCE: no leave days or leave-per-head fields supplied',
       reference_fields_outside_pq13=['late_arrivals (not included in combined output)','tasks','tasks_done','story_points_done','task_completion_rate_pct'],
       tolerances={k:str(t) for k,(_,t) in FIELDS.items()},private_detail='data/logs/pq13/reference_discrepancies.csv')
    (PUBLIC/'reconciliation.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('output_only_keys','reference_only_keys')},indent=2))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--reference',type=Path,default=Path('E:/fobes skill 2/04_Validation_Vault/unlock_PQ-13_reference_summary_dept_month.csv'));args=p.parse_args();reconcile(args.reference)
