"""Exact quantitative witnesses and cross-filter/cross-metric refusal cases."""
from datetime import date
from decimal import Decimal
from fractions import Fraction
from itertools import product
import json

import duckdb
import pytest

from src.attendance_privacy import attendance_witnesses,scalar_witnesses,ensure_tables,reserve,validate_count_history,VERSION
from src.metric_governance import Denied
from src.reporting_integrity import ledger_state


@pytest.mark.parametrize('n',[1,4])
def test_repeated_records_never_make_five_contributors(n):
    assert not attendance_witnesses((30,)*n,180,100,90,10,('attendance_rate',))
    assert not scalar_witnesses([Decimal('4.5')]*n,10)


def test_unequal_individual_values_do_not_require_full_profile_equality():
    assert attendance_witnesses((30,)*5,182,100,90,10,('attendance_rate','late_arrivals','late_rate'))
    assert scalar_witnesses([Decimal(v) for v in ['.1','.3','1.5','2.7','5.3']],10)


def test_cross_metric_combination_cannot_reconstruct_every_half_day_count():
    assert attendance_witnesses((30,)*5,180,100,90,10,('attendance_rate','late_arrivals'))
    assert not attendance_witnesses((30,)*5,180,100,90,10,('attendance_rate','late_arrivals','late_rate'))


@pytest.mark.parametrize('a,s',[(0,100),(200,100)])
def test_boundary_rate_never_identifies_every_individual_rate(a,s):
    assert not attendance_witnesses((30,)*5,a,s,90,10,('attendance_rate',))


def test_five_people_alone_does_not_prove_scalar_privacy():
    assert not scalar_witnesses([Decimal('.1')]*5,10)
    assert not scalar_witnesses([Decimal(1)]*5)
    assert scalar_witnesses([Decimal(1)]*4+[Decimal(2)])


def test_integer_witnesses_match_independent_exhaustive_small_population():
    # Enumerate full valid worlds independently of the solver/production model.
    # Five people, at most three schedule days, all five positive present days.
    target=(6,2,10,5)
    states=[(p,h,s,l) for s in range(1,4) for p in range(1,s+1) for h in range(2*(s-p)+1) for l in range(p+1)]
    reachable={(0,0,0,0)}
    for _ in range(4):
        reachable={tuple(a+b for a,b in zip(prior,state)) for prior in reachable for state in states
                   if all(a+b<=bound for a,b,bound in zip(prior,state,target))}
    possible=[r for r in states if tuple(a-b for a,b in zip(target,r)) in reachable]
    assert all(len({r[i] for r in possible})>1 for i in range(4))
    assert len({Fraction(2*r[0]+r[1],2*r[2]) for r in possible})>1
    assert len({Fraction(r[3],r[0]) for r in possible})>1
    assert attendance_witnesses((3,)*5,14,10,6,5,('attendance_rate','late_arrivals','late_rate'))


def test_solver_failure_and_fractional_solutions_fail_closed(monkeypatch):
    attendance_witnesses.cache_clear()
    class Failed:x=None
    monkeypatch.setattr('src.attendance_privacy.milp',lambda *a,**k:Failed())
    assert not attendance_witnesses((29,)*5,182,100,90,10,('attendance_rate',))
    attendance_witnesses.cache_clear()


def test_unknown_history_cannot_be_ignored():
    with duckdb.connect() as c:
        c.execute('CREATE TABLE disclosures(query_key VARCHAR,weights_json VARCHAR,released_value BIGINT)')
        c.execute('INSERT INTO disclosures VALUES (?,?,?)',[json.dumps(['unknown-product','artifact',['salary']]),'{"person":100}',100])
        with pytest.raises(Denied,match='UNSUPPORTED_DISCLOSURE_HISTORY'):validate_count_history(c)


def test_quantitative_history_is_append_only_and_overlap_is_rejected():
    with duckdb.connect() as c:
        c.execute('CREATE TABLE disclosures(query_key VARCHAR,weights_json VARCHAR,released_value BIGINT)')
        old=ledger_state(c);ensure_tables(c)
        subjects={str(i) for i in range(5)}
        assert reserve(c,'first','attendance','2026-01',subjects,['original'],['attendance_rate'],'history')==['attendance_rate']
        assert ledger_state(c)!=old
        assert reserve(c,'first','attendance','2026-01',subjects,['corrected'],['attendance_rate'],'history')==[]
        assert reserve(c,'overlap','attendance','2026-01',{'0','5','6','7','8'},['new'],['late_rate'],'history')==[]
        assert c.execute('SELECT count(*) FROM pq06_quantitative_atoms').fetchone()[0]==1
        assert reserve(c,'later_month','attendance','2026-02',subjects,['later'],['attendance_rate'],'history')
        assert c.execute('SELECT count(*) FROM pq06_quantitative_atoms').fetchone()[0]==2
