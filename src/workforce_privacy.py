"""Conservative integer witnesses for count disclosure, not identity anonymity.

Small intersections of contributor sets are not automatically disclosed by their
marginal totals. Require two integer populations consistent with EVERY released
total: each small observed cell can be empty and can contain at least k people.
Considering only observed profiles restricts the feasible populations and can
over-suppress; it cannot create a false witness. External knowledge is outside
this local aggregate-count policy. Solver failure always withholds the query.
"""

from collections import Counter
from functools import lru_cache

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp


def count_witnesses(universe, queries, minimum):
    """Return True only with exactly checked, nonnegative integer witnesses."""
    unique={tuple(sorted((p,w) for p,w in weights.items() if w)) for weights in queries}
    return _count_witnesses(tuple(sorted(universe)),tuple(sorted(unique)),minimum)


@lru_cache(maxsize=256)
def _count_witnesses(universe,unique,minimum):
    weights=[dict(q) for q in unique]
    profiles=Counter(tuple(q.get(person,0) for q in weights) for person in universe)
    cells=sorted(profiles)
    small=[i for i,p in enumerate(cells) if 0<profiles[p]<minimum]
    if not small:
        return True
    total=len(universe)
    matrix=np.array([[1]*len(cells)]+[[p[j] for p in cells] for j in range(len(weights))],dtype=np.int64)
    actual=np.array([profiles[p] for p in cells],dtype=np.int64)
    answers=matrix@actual
    constraints=LinearConstraint(matrix,answers,answers)
    empty_proven=set()
    large_proven=set()
    def witness(index,empty):
        lower=np.zeros(len(cells)); upper=np.full(len(cells),total,dtype=float)
        if empty:
            upper[index]=0
        else:
            lower[index]=minimum
        result=milp(np.zeros(len(cells)),integrality=np.ones(len(cells)),
                    bounds=Bounds(lower,upper),constraints=constraints,
                    options={'time_limit':1.0,'mip_rel_gap':0.0})
        if result.x is None or not np.all(np.isfinite(result.x)):
            return False
        candidate=np.rint(result.x).astype(np.int64)
        # Never trust solver tolerances, rounding, status or a relaxed solution.
        valid=bool(np.all(candidate>=lower) and np.all(candidate<=upper)
                   and np.array_equal(matrix@candidate,answers))
        if valid:
            empty_proven.update(i for i in small if candidate[i]==0)
            large_proven.update(i for i in small if candidate[i]>=minimum)
        return valid
    try:
        for i in small:
            if i not in empty_proven and not witness(i,True):
                return False
            if i not in large_proven and not witness(i,False):
                return False
        return True
    except (ValueError,RuntimeError,OverflowError):
        return False
