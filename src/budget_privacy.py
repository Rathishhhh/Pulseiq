"""Narrow PQ-10 attendance refinements composed with the existing pooled release.

All old pooled observations and employment/count history remain fixed. A native
department rate is released only with exactly checked integer witnesses in which
every person's attendance coordinates and rates can vary. No source is changed.
"""
from fractions import Fraction
from functools import lru_cache
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp


@lru_cache(maxsize=128)
def attendance_refinement(records, native_ids, measures):
    """records: (department, employment-day bound, present, half, schedule, late).

    The prior pool publishes A/S, L and sometimes L/P. Hold A,S,L (and P
    when needed) exactly; add the native A/S equation. Membership and every
    other numerical family are unchanged. Symmetric department/bound classes
    cover every identity, including the one-person complementary department.
    """
    native=[i for i,r in enumerate(records) if r[0] in native_ids]
    n=len(records)
    if any(not 1<=r[4]<=r[1] or min(r[2],r[3],r[5])<0 or 2*r[2]+r[3]>2*r[4] for r in records):
        return False,'INVALID_ATTENDANCE_COMPONENTS'
    if len(native)<5:return False,'M13_POPULATION_BELOW_FIVE'
    p=sum(r[2] for r in records);h=sum(r[3] for r in records)
    s=sum(r[4] for r in records);late=sum(r[5] for r in records)
    ns=sum(records[i][4] for i in native)
    if not ns or not s:return False,'ZERO_DENOMINATOR'
    rate=Fraction(sum(2*records[i][2]+records[i][3] for i in native),2*ns)
    if 'attendance_rate' not in measures:return False,'UNSUPPORTED_ATTENDANCE_HISTORY'
    equations=[];answers=[];inequalities=[]
    def total(coeff,value):
        equations.append(np.tile(coeff,n));answers.append(value)
    total([2,1,0,0],2*p+h);total([0,0,1,0],s)
    if 'late_arrivals' in measures or 'late_rate' in measures:total([0,0,0,1],late)
    if 'late_rate' in measures:total([1,0,0,0],p)
    equation=np.zeros(4*n,dtype=np.int64)
    for i in native:equation[4*i:4*i+3]=[2*rate.denominator,rate.denominator,-2*rate.numerator]
    equations.append(equation);answers.append(0)
    for i in range(n):
        row=np.zeros(4*n,dtype=np.int64);row[4*i:4*i+3]=[2,1,-2];inequalities.append(row)
        row=np.zeros(4*n,dtype=np.int64);row[4*i]=-1;row[4*i+3]=1;inequalities.append(row)
    matrix=np.array(equations+inequalities,dtype=np.int64);answers=np.array(answers,dtype=np.int64)
    lower=np.tile([0,0,1,0],n)
    upper=np.array([v for r in records for v in (r[1],2*r[1],r[1],max(late,1))],dtype=np.int64)
    constraints=LinearConstraint(matrix,np.r_[answers,np.full(len(inequalities),-np.inf)],np.r_[answers,np.zeros(len(inequalities))])
    def solve(objective):
        try:
            result=milp(np.array(objective,dtype=float),integrality=np.ones(4*n),bounds=Bounds(lower,upper),constraints=constraints,
                        options={'time_limit':1.0,'mip_rel_gap':0})
            if result.x is None or not np.all(np.isfinite(result.x)):return None
            candidate=np.rint(result.x).astype(np.int64);values=matrix@candidate
            if (np.any(candidate<lower) or np.any(candidate>upper) or
                not np.array_equal(values[:len(answers)],answers) or np.any(values[len(answers):]>0)):return None
            return candidate
        except (ValueError,RuntimeError,OverflowError):return None
    # Identical department and employment bound means identical constraints.
    classes={}
    for i,r in enumerate(records):classes.setdefault((r[0] in native_ids,r[1]),i)
    for (inside,bound),i in classes.items():
        scope='NATIVE' if inside else 'COMPLEMENT'
        fields=[0,1,2]+([3] if {'late_arrivals','late_rate'}&set(measures) else [])
        for field in fields:
            if field==2 and bound==1:continue
            objective=np.zeros(4*n,dtype=np.int64);objective[4*i+field]=1
            lo=solve(objective);hi=solve(-objective)
            if lo is None or hi is None:return False,'INTEGER_WITNESS_NOT_PROVEN'
            if lo[4*i+field]==hi[4*i+field]:return False,scope+'_ATTENDANCE_COORDINATE_FIXED'
        objective=np.zeros(4*n,dtype=np.int64);objective[4*i:4*i+3]=[2*s,s,-(2*p+h)]
        lo=solve(objective);hi=solve(-objective)
        if lo is None or hi is None:return False,'INTEGER_WITNESS_NOT_PROVEN'
        if Fraction(2*lo[4*i]+lo[4*i+1],2*lo[4*i+2])==Fraction(2*hi[4*i]+hi[4*i+1],2*hi[4*i+2]):
            return False,scope+'_ATTENDANCE_RATE_FIXED'
        if 'late_rate' in measures:
            objective=np.zeros(4*n,dtype=np.int64);objective[4*i]=-late;objective[4*i+3]=p
            lo=solve(objective);hi=solve(-objective)
            if lo is None or hi is None:return False,'INTEGER_WITNESS_NOT_PROVEN'
            if not lo[4*i] or not hi[4*i] or Fraction(lo[4*i+3],lo[4*i])==Fraction(hi[4*i+3],hi[4*i]):
                return False,scope+'_LATE_RATE_FIXED'
    return True,'JOINT_INTEGER_ATTENDANCE_WITNESSES'
