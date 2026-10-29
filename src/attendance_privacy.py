"""Fixed-atom quantitative disclosure proofs, composed with immutable history.

Employment-count disclosures are held fixed while numeric measurements vary.
Every supported request is a union of disjoint employee-month atoms. Exact
integer witnesses protect each individual measurement inside an atom; ratios
share their component equations. No individual source value is changed.
"""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from datetime import date
from copy import deepcopy

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from .attendance_calendar import month_end
from .metric_governance import deny

VERSION='PQ06_QUANTITATIVE_V2'
MINIMUM=5


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,default=str,separators=(',',':')).encode()).hexdigest()


def validate_count_history(ledger):
    """Unknown numeric histories require explicit integration, never omission.

    Existing workforce releases contain employment/demographic counts, whose
    weights remain unchanged in every quantitative witness. Future workforce
    counts likewise cannot distinguish worlds with identical employment data.
    """
    known=ledger.execute('SELECT query_key,weights_json,released_value FROM disclosures ORDER BY query_key').fetchall()
    for key,text,value in known:
        try:
            parsed=json.loads(key);weights=json.loads(text)
            label=parsed[2]
            first=label[0] if isinstance(label,list) and label else None
            direct=isinstance(first,str) and first in ('catalog','default','M01','M02','M03','PQ09_PAYROLL_DISTINCT')
            mix=(isinstance(first,list) and len(label)==3 and label[1] in
                 ('department_name','location_tier','work_mode','employee_level') and len(first)==2
                 and (first[0]=='catalog' or date.fromisoformat(first[0]).day==1))
            valid=(parsed[0]=='company-remediation-owner-preview-v1' and (direct or mix))
            if not valid or any(type(w) is not int or w<0 for w in weights.values()) or sum(weights.values())!=value:
                deny('PQ06_UNSUPPORTED_DISCLOSURE_HISTORY')
            if first=='PQ09_PAYROLL_DISTINCT' and any(w!=1 for w in weights.values()):
                deny('PQ06_UNSUPPORTED_DISCLOSURE_HISTORY')
        except (TypeError,ValueError,KeyError,IndexError):
            deny('PQ06_UNSUPPORTED_DISCLOSURE_HISTORY')
    return digest(known)


@lru_cache(maxsize=4096)
def attendance_witnesses(maximums, a, s, p, late, measures):
    """Two exactly verified integer worlds per protected target/bound class.

    Four coordinates: present days, unpaid half-day counts, scheduled days,
    late arrivals. The other N-1 records have an exact constructive integer
    decomposition. Source employment dates bound schedules by calendar dates,
    not generic calendar working days. All target identities are checked by
    symmetry within their bound class. No equality of actual values is required.
    """
    n=len(maximums)
    if n<MINIMUM or min(maximums)<1:return False
    measures=set(measures)
    observed_late='late_arrivals' in measures or 'late_rate' in measures
    if observed_late and late<=0:return False
    if 'attendance_rate' in measures and (a<=0 or a>=2*s):return False
    for target_max in set(maximums):
        rest=list(maximums);rest.remove(target_max);rest_max=sum(rest)
        lo=np.array([0,0,1,0,0,0,n-1,0],dtype=np.int64)
        hi=np.array([target_max,2*target_max,target_max,max(late,1),rest_max,2*rest_max,rest_max,max(late,1)],dtype=np.int64)
        equations=[];answers=[]
        if 'attendance_rate' in measures:
            equations.extend([[2,1,0,0,2,1,0,0],[0,0,1,0,0,0,1,0]])
            answers.extend([a,s])
        if observed_late:
            equations.append([0,0,0,1,0,0,0,1]);answers.append(late)
            # Five positive-present contributors need not include EVERY target.
            # For N>5, keep five OTHER people positive and let the target vary.
            # Forcing a one-day target present previously fixed its entire
            # attendance record and falsely refused safe late-event sums.
            lo[0]=int(n==MINIMUM);lo[4]=min(n-1,MINIMUM)
        if 'late_rate' in measures:
            equations.append([1,0,0,0,1,0,0,0]);answers.append(p)
            # A subset of valid worlds suffices for a proof: at least the target
            # and four other people have positive present days in these worlds.
            lo[0]=int(n==MINIMUM);lo[4]=min(n-1,MINIMUM)
        inequalities=[[2,1,-2,0,0,0,0,0],[0,0,0,0,2,1,-2,0],[-1,0,0,1,0,0,0,0],[0,0,0,0,-1,0,0,1]]
        matrix=np.array(equations+inequalities,dtype=np.int64)
        lower=np.array(answers+[-np.inf]*len(inequalities),dtype=float)
        upper=np.array(answers+[0]*len(inequalities),dtype=float)
        constraints=LinearConstraint(matrix,lower,upper)
        def solve(objective):
            try:
                result=milp(np.array(objective,dtype=float),integrality=np.ones(8),bounds=Bounds(lo,hi),
                    constraints=constraints,options={'time_limit':.5,'mip_rel_gap':0})
                if result.x is None or not np.all(np.isfinite(result.x)):return None
                z=np.rint(result.x).astype(np.int64)
                if not np.all(z>=lo) or not np.all(z<=hi):return None
                exact=matrix@z
                if not np.array_equal(exact[:len(answers)],np.array(answers,dtype=np.int64)) or np.any(exact[len(answers):]>0):return None
                # Construct the remaining actual-size population, rather than
                # accepting a fractional or non-decomposable aggregate witness.
                schedules=[1]*len(rest);extra=int(z[6])-len(rest)
                for i,bound in enumerate(rest):
                    add=min(extra,bound-1);schedules[i]+=add;extra-=add
                if extra:return None
                present=[0]*len(rest);left=int(z[4])
                if observed_late:
                    for i in range(min(n-1,MINIMUM)):present[i]=1;left-=1
                if left<0:return None
                for i,bound in enumerate(schedules):
                    add=min(left,bound-present[i]);present[i]+=add;left-=add
                if left:return None
                half=[0]*len(rest);left=int(z[5])
                for i in range(len(rest)):
                    add=min(left,2*(schedules[i]-present[i]));half[i]=add;left-=add
                if left:return None
                if z[7]>sum(present) or z[3]>z[0]:return None
                return tuple(int(v) for v in z)
            except (ValueError,RuntimeError,OverflowError):return None
        protected={0,1,2} if 'attendance_rate' in measures else set()
        if observed_late:protected.add(3)
        if 'late_rate' in measures:protected.add(0)
        for field in protected:
            # A one-day employment interval structurally fixes its schedule
            # before any report; that is not a disclosure introduced by a sum.
            if field==2 and target_max==1:continue
            objective=[0]*8;objective[field]=1
            low=solve(objective);high=solve([-v for v in objective])
            if low is None or high is None or low[field]==high[field]:return False
        if 'attendance_rate' in measures:
            objective=[2*s,s,-a,0,0,0,0,0]
            first=solve(objective);second=solve([-v for v in objective])
            if first is None or second is None or Fraction(2*first[0]+first[1],2*first[2])==Fraction(2*second[0]+second[1],2*second[2]):return False
        if 'late_rate' in measures:
            objective=[-late,0,0,p,0,0,0,0]
            first=solve(objective);second=solve([-v for v in objective])
            if (first is None or second is None or not first[0] or not second[0]
                or Fraction(first[3],first[0])==Fraction(second[3],second[0])):return False
    return True


def scalar_witnesses(values, scale=1):
    """Positive recorded contributors; two integer allocations with the same sum."""
    units=[Decimal(v)*scale for v in values if v is not None and v>0]
    if len(units)<MINIMUM or any(v!=v.to_integral_value() for v in units):return False
    total=sum(int(v) for v in units)
    # With N positive integer contributions and T=N, each equals one. With
    # T>N, every identity can take 1 or T-(N-1) in valid full-population worlds.
    return total>len(units)


def ensure_tables(ledger):
    ledger.execute('''CREATE TABLE IF NOT EXISTS pq06_quantitative_atoms(
        atom_key VARCHAR PRIMARY KEY,family VARCHAR,period VARCHAR,subjects_json VARCHAR,
        source_hash VARCHAR,approved_json VARCHAR,proof_json VARCHAR)''')
    ledger.execute('''CREATE TABLE IF NOT EXISTS pq06_quantitative_reproofs(
        atom_key VARCHAR,proof_code VARCHAR,source_hash VARCHAR,
        approved_json VARCHAR,proof_json VARCHAR,PRIMARY KEY(atom_key,proof_code))''')
    ledger.execute('''CREATE TABLE IF NOT EXISTS pq06_leave_partitions(
        atom_key VARCHAR,proof_code VARCHAR,source_hash VARCHAR,
        approved_json VARCHAR,proof_json VARCHAR,PRIMARY KEY(atom_key,proof_code))''')


def leave_partition(ledger,key,records,employees,departments):
    """Refine a historical company total only into independently safe blocks.

    Keep a complementary remainder with five positive contributors and integer
    uncertainty. If needed, retain a safe department in that remainder. Every
    filter must be a UNION of whole blocks; partial complements stay withheld.
    Employees spanning departments in one type/month prevent that refinement.
    """
    grouped=defaultdict(lambda:defaultdict(Decimal))
    membership=defaultdict(set)
    for r in records:
        d=employees[r['employee_key']]['department_id']
        grouped[d][r['employee_id']]+=r['days'];membership[r['employee_id']].add(d)
    nonempty=set(grouped)
    safe={d for d,amounts in grouped.items() if scalar_witnesses(list(amounts.values()))}
    if any(len(v)>1 for v in membership.values()):safe=set()
    def remainder_safe(selected):
        amounts=defaultdict(Decimal)
        for d in nonempty-selected:
            for person,value in grouped[d].items():amounts[person]+=value
        return not amounts or scalar_witnesses(list(amounts.values()))
    for d in sorted(safe,key=lambda d:(len(grouped[d]),d)):
        if remainder_safe(safe):break
        safe.remove(d)
    if not remainder_safe(safe):safe=set()
    source=sorted((d,sorted(v.items())) for d,v in grouped.items())
    fingerprint=digest(source);code=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    prior=ledger.execute('SELECT source_hash,approved_json FROM pq06_leave_partitions WHERE atom_key=?',[key]).fetchall()
    if any(h!=fingerprint or not set(json.loads(a))<=safe for h,a in prior):return [set(departments)]
    if not ledger.execute('SELECT count(*) FROM pq06_leave_partitions WHERE atom_key=? AND proof_code=?',[key,code]).fetchone()[0]:
        ledger.execute('INSERT INTO pq06_leave_partitions VALUES (?,?,?,?,?)',
            [key,code,fingerprint,json.dumps(sorted(safe)),json.dumps(dict(method='disjoint_scalar_blocks_with_complement',minimum=MINIMUM))])
    blocks=[{d} for d in (set(departments)-nonempty)|safe]
    if nonempty-safe:blocks.append(nonempty-safe)
    return blocks


def reserve(ledger, key, family, period, subjects, source, approved, history):
    """Append-only; source corrections and changed overlapping partitions fail closed."""
    if not approved:return []
    fingerprint=digest(source)
    previous=ledger.execute('SELECT subjects_json,source_hash,approved_json,proof_json FROM pq06_quantitative_atoms WHERE atom_key=?',[key]).fetchone()
    if previous:
        if previous[0]!=json.dumps(sorted(subjects)) or previous[1]!=fingerprint:return []
        proof=json.loads(previous[3])
        if proof.get('version')!=VERSION:return []
        # History may gain employment counts, but numeric worlds keep every
        # employment attribute fixed; new unknown families were rejected above.
        recorded=json.loads(previous[2])
        # A changed proof implementation must revalidate ALL historical releases
        # jointly with proposed additions. Preserve original rows and append an
        # integrity-covered reproof; never discard history or keep stale masks.
        prior=ledger.execute('SELECT approved_json FROM pq06_quantitative_reproofs WHERE atom_key=?',[key]).fetchall()
        historical=set(recorded).union(*(set(json.loads(r[0])) for r in prior))
        if not historical<=set(approved):
            # A superseded extension may no longer pass a stronger joint audit.
            # Keep its history immutable. Replay ONLY already-public original
            # observations which still validate; add no new observations here.
            return recorded if set(recorded)<=set(approved) else []
        code=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        if proof.get('proof_code')==code:return recorded
        current=ledger.execute('SELECT approved_json FROM pq06_quantitative_reproofs WHERE atom_key=? AND proof_code=?',[key,code]).fetchone()
        if current:return json.loads(current[0]) if set(json.loads(current[0]))<=set(approved) else []
        evidence=dict(version=VERSION,proof_code=code,history_digest=history,
                      method='joint_reproof_preserving_original_atoms',minimum=MINIMUM)
        ledger.execute('INSERT INTO pq06_quantitative_reproofs VALUES (?,?,?,?,?)',
            [key,code,fingerprint,json.dumps(approved),json.dumps(evidence)])
        return approved
    for old_subjects, in ledger.execute('SELECT subjects_json FROM pq06_quantitative_atoms WHERE family=? AND period=?',[family,period]).fetchall():
        if set(json.loads(old_subjects)) & set(subjects):return []
    proof=dict(version=VERSION,method='exact_integer_measurement_witnesses_on_fixed_disjoint_atoms',
               history_digest=history,minimum=MINIMUM,employment_counts_held_fixed=True,
               proof_code=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    ledger.execute('INSERT INTO pq06_quantitative_atoms VALUES (?,?,?,?,?,?,?)',[key,family,period,json.dumps(sorted(subjects)),fingerprint,json.dumps(approved),json.dumps(proof)])
    return approved


def project_groups(data):
    """A fixed privacy partition; group components never become filter options."""
    data=deepcopy(data)
    populations=defaultdict(set)
    for r in data['attendance']:populations[r['department_id'],r['period_end_date']].add(r['employee_id'])
    minimum={d:min(len(v) for (dep,_),v in populations.items() if dep==d) for d,_ in populations}
    small={d for d,n in minimum.items() if n<MINIMUM}
    # Publish common request categories and a fixed pooled remainder. The raw
    # leave-type code and every recorded duration remain in the source database.
    other={r['leave_type_code'] for r in data['types']}-{'CL','SL'}
    if other:
        for r in data['leave']:
            if r['leave_type_code'] in other:
                r['_source_leave_type_code']=r['leave_type_code'];r['leave_type_code']='_OTHER_LEAVE_'
        data['types']=[r for r in data['types'] if r['leave_type_code'] not in other]+[dict(leave_type_code='_OTHER_LEAVE_',leave_type_name='Other leave types')]
    if not small:return data
    stable=sorted((n,d) for d,n in minimum.items() if d not in small)
    pooled=set(small)
    if stable:pooled.add(stable[0][1])
    group='_PQ06_OTHER_'
    for r in data['attendance']:
        if r['department_id'] in pooled:r['department_id']=group
    for r in data['employees']:
        if r['department_id'] in pooled:r['department_id']=group
    data['departments']=[r for r in data['departments'] if r['department_id'] not in pooled]+[dict(department_id=group,department_name='Other departments')]
    for name in ['m13','m14']:
        groups=defaultdict(list)
        for r in data[name]:
            if r['department_id'] in pooled:r['department_id']=group
            groups[r['department_id'],r['month_start_date']].append(r)
        output=[]
        for key,items in groups.items():
            r=dict(items[0])
            for field in ['numerator','denominator','source_rows','source_warning_rows','missing_input_rows']:
                r[field]=sum((x[field] for x in items if x[field] is not None),Decimal(0))
            r['contributor_count']=len({x['employee_id'] for x in data['attendance'] if x['department_id']==key[0] and x['period_end_date'].replace(day=1)==key[1]})
            r['calculation_status']='AVAILABLE' if all(x['calculation_status']=='AVAILABLE' for x in items) else 'UNAVAILABLE'
            r['value']=r['numerator']/r['denominator'] if r['calculation_status']=='AVAILABLE' and r['denominator'] else None
            output.append(r)
        data[name]=output
    return data


def authorize_product(data, product, ledger, employees):
    """Plan per atom and measure; no global whole-profile refusal.

    Department/month is the immutable measurement atom. Every filter or range is
    a union of these same atoms. Missing/unsafe atoms withhold only dependent
    totals. No total is assembled by silently excluding suppressed source cells.
    """
    history=validate_count_history(ledger);ensure_tables(ledger)
    approved={};attendance=defaultdict(list);leave=defaultdict(list)
    for r in data['attendance']:attendance[r['department_id'],r['period_end_date'].replace(day=1)].append(r)
    emp={r['employee_key']:r for r in employees}
    for r in data['leave']:
        if r['status']=='Approved' and r['start_date'] is not None:
            leave[emp[r['employee_key']]['department_id'],r['start_date'].replace(day=1),r['leave_type_code']].append(r)
    for (dept,month),records in attendance.items():
        subjects=sorted({r['employee_id'] for r in records})
        allowed=[]
        if len(subjects)>=MINIMUM and all(r['_wh_reference_status']=='RESOLVED' and all(r[f] is not None for f in ['present_days','half_days_unpaid','scheduled_days','late_arrivals']) for r in records):
            maxima=[]
            for r in records:
                e=emp[r['employee_key']];first=max(month,e.get('hire_date') or month);last=min(month_end(month),e.get('exit_date') or month_end(month))
                maxima.append((last-first).days+1)
            integral=all(Decimal(r[f])==Decimal(r[f]).to_integral_value() for r in records for f in ['present_days','half_days_unpaid','scheduled_days','late_arrivals'])
            valid=integral and all(1<=r['scheduled_days']<=bound and 2*r['present_days']+r['half_days_unpaid']<=2*r['scheduled_days'] for r,bound in zip(records,maxima))
            if valid:
                p=sum(int(r['present_days']) for r in records);h=sum(int(r['half_days_unpaid']) for r in records)
                s=sum(int(r['scheduled_days']) for r in records);l=sum(int(r['late_arrivals']) for r in records)
                for measure in ['attendance_rate','late_arrivals','late_rate']:
                    positive=sum((2*r['present_days']+r['half_days_unpaid']>0) if measure=='attendance_rate' else r['present_days']>0 for r in records)
                    arguments=(tuple(sorted(maxima)),2*p+h,s,p,l,tuple(allowed+[measure]))
                    if positive>=MINIMUM and attendance_witnesses(*arguments):
                        allowed.append(measure)
        source=[(r['employee_id'],r['employee_key'],r['present_days'],r['half_days_unpaid'],r['scheduled_days'],r['late_arrivals'],r['_wh_reference_status'],emp[r['employee_key']].get('hire_date'),emp[r['employee_key']].get('exit_date')) for r in records]
        key=json.dumps([VERSION,'attendance',dept,month.isoformat()])
        allowed=reserve(ledger,key,'attendance',month.isoformat(),subjects,source,allowed,history)
        allowed=set(allowed)
        ot=[r for r in records if r['overtime_hours'] is not None and r['overtime_hours']>0]
        ot_allowed=all(r['overtime_hours'] is not None and r['_wh_reference_status']=='RESOLVED' for r in records) and scalar_witnesses([r['overtime_hours'] for r in ot],10)
        ot_key=json.dumps([VERSION,'overtime',dept,month.isoformat()])
        if reserve(ledger,ot_key,'overtime',month.isoformat(),{r['employee_id'] for r in records},[(r['employee_id'],r['overtime_hours'],r['_wh_reference_status']) for r in records],['overtime_hours'] if ot_allowed else [],history):allowed.add('overtime_hours')
        approved[dept,month]=allowed
    leaf_allowed={};leaf_partitions={}
    all_departments={r['department_id'] for r in data['departments']}
    company_leave=defaultdict(list)
    for (_,month,code),records in leave.items():company_leave[month,code].extend(records)
    for (month,code),records in company_leave.items():
        dept='COMPANY'
        amounts=defaultdict(Decimal)
        valid=all(r['days'] is not None and r['_wh_reference_status']=='RESOLVED' for r in records)
        if valid:
            for r in records:amounts[r['employee_id']]+=r['days']
        family='leave:'+code;key=json.dumps([VERSION,family,dept,month.isoformat()])
        allowed=reserve(ledger,key,family,month.isoformat(),set(amounts),sorted(amounts.items()),['days'] if valid and scalar_witnesses(list(amounts.values())) else [],history)
        leaf_allowed[dept,month,code]=bool(allowed)
        if allowed:
            leaf_partitions[month,code]=leave_partition(ledger,key,records,emp,all_departments)
    def mask(row,depts,months):
        for field in ['attendance_rate','late_arrivals','late_rate','overtime_hours']:
            if row[field] is not None and not all(field in approved.get((d,m),set()) for d in depts for m in months):
                row[field]=None
                row['calculation_status'][field]=('PRIVACY_OVERTIME_CONTRIBUTORS_OR_ZERO_RESIDUAL' if field=='overtime_hours'
                    else 'PRIVACY_CROSS_METRIC_INFERENCE' if field=='late_rate' else 'QUANTITATIVE_PRIVACY_WITHHELD')
        safe_types=[];all_safe=True
        for item in row['leave_by_type']:
            safe=all(leaf_allowed.get(('COMPANY',m,item['code']),True) and
                all(not (block&set(depts)) or block<=set(depts)
                    for block in leaf_partitions.get((m,item['code']),[{d} for d in all_departments])) for m in months)
            if not safe:all_safe=False
            safe_types.append(dict(item,days=item['days'] if safe else None))
        row['leave_by_type']=safe_types
        if not all_safe and row['leave_days'] is not None:
            row['leave_days']=None;row['calculation_status']['leave_days']='QUANTITATIVE_PRIVACY_WITHHELD'
        # These extra counts/components are not approved public observations.
        for field in ['m13_numerator','m13_denominator','m14_denominator','calendar_comparison']:row[field]=None
    selected=set(product['selected_departments']);months=[r['month'] for r in product['monthly']]
    mask(product['totals'],selected,months)
    for r in product['monthly']:mask(r,selected,[r['month']])
    for r in product['departmental']:mask(r,{r['department_id']},months)
    for r in product.get('department_monthly',[]):mask(r,{r['department_id']},[r['month']])
    return product
