"""Regression cases for actual release equations, history and safe chart gaps."""
from datetime import date
from decimal import Decimal
from fractions import Fraction
import json

import duckdb
import pytest

from src.attendance_privacy import (attendance_witnesses,
    ensure_tables,reserve,leave_partition)
from src.attendance_charts import charts,fallback_observations,number,reason_text
from src.reporting_integrity import ledger_state,anchor_ledger,check_ledger
from src.metric_governance import Denied
from tests.test_attendance import facts, native
from src.attendance_metrics import calculate_product


def test_one_day_employee_does_not_force_every_person_present():
    assert attendance_witnesses((1,30,30,30,30,30),182,100,90,10,
        ('attendance_rate','late_arrivals','late_rate'))
    assert not attendance_witnesses((1,30,30,30),182,100,90,10,('attendance_rate',))


def test_all_present_days_late_still_fails_closed_without_dividing_by_zero():
    assert not attendance_witnesses((30,)*6,182,100,90,90,
        ('attendance_rate','late_arrivals','late_rate'))


def test_native_ratio_scaling_is_unsafe_for_weighted_cross_filter_rollups():
    args=((4,)*5,18,10,9,2,('attendance_rate','late_arrivals','late_rate'))
    assert not attendance_witnesses(*args)
    # Independent worlds can preserve a native ratio and yet change a displayed
    # company rollup. Such scaling cannot authorize the cross-filter product.
    world=[(1,3,4,0),(1,2,2,1),(2,2,3,0),(2,2,3,1),(3,0,3,0)]
    assert sum(p for p,h,s,l in world)==9 and sum(l for p,h,s,l in world)==2
    assert Fraction(sum(2*p+h for p,h,s,l in world),sum(s for p,h,s,l in world))==Fraction(18,10)
    assert all(2*p+h<=2*s and l<=p and s<=4 for p,h,s,l in world)
    assert all(len({r[i] for r in world})>1 for i in range(4))
    assert len({Fraction(2*p+h,2*s) for p,h,s,l in world})>1
    assert len({Fraction(l,p) for p,h,s,l in world})>1
    assert Fraction(18+16,2*(10+10))!=Fraction(27+16,2*(15+10))


def test_unique_integer_ratio_boundary_still_restricted():
    assert not attendance_witnesses((31,)*17,610,323,305,21,
        ('attendance_rate','late_arrivals','late_rate'))


def test_reproof_is_append_only_and_joint_with_prior_releases():
    with duckdb.connect() as c:
        c.execute('CREATE TABLE disclosures(query_key VARCHAR,weights_json VARCHAR,released_value BIGINT)')
        ensure_tables(c)
        subjects={str(i) for i in range(6)}
        assert reserve(c,'atom','attendance','2026-01',subjects,['source'],['attendance_rate'],'h')
        c.execute("UPDATE pq06_quantitative_atoms SET proof_json=json_merge_patch(proof_json,'{\"proof_code\":\"old\"}')")
        original=c.execute('SELECT * FROM pq06_quantitative_atoms').fetchall();before=ledger_state(c)
        assert reserve(c,'atom','attendance','2026-01',subjects,['source'],['attendance_rate','late_arrivals'],'h')==['attendance_rate','late_arrivals']
        assert c.execute('SELECT * FROM pq06_quantitative_atoms').fetchall()==original
        assert ledger_state(c)!=before
        assert reserve(c,'atom','attendance','2026-01',subjects,['source'],['attendance_rate'],'h')==['attendance_rate']
        assert c.execute('SELECT * FROM pq06_quantitative_atoms').fetchall()==original
        assert reserve(c,'atom','attendance','2026-01',subjects,['changed'],['attendance_rate','late_arrivals'],'h')==[]


def test_leave_refinement_protects_the_complement_and_cannot_split_it():
    employees={};records=[]
    for d,n in [('A',8),('B',6),('C',2)]:
        for i in range(n):
            key=f'{d}{i}';employees[key]=dict(department_id=d)
            records.append(dict(employee_key=key,employee_id=key,days=Decimal(2)))
    with duckdb.connect() as c:
        ensure_tables(c)
        blocks=leave_partition(c,'parent',records,employees,{'A','B','C'})
        assert {frozenset(b) for b in blocks}=={frozenset({'A'}),frozenset({'B','C'})}
        assert not all(not (b&{'C'}) or b<={'C'} for b in blocks)
        assert all(not (b&{'B','C'}) or b<={'B','C'} for b in blocks)
        assert leave_partition(c,'parent',records,employees,{'A','B','C'})==blocks


def test_all_leave_filter_combinations_keep_a_protected_remainder_with_history():
    from src.company_reporting import DisclosureLedger
    from src.attendance_privacy import validate_count_history
    employees={};records=[]
    for d,n in [('A',8),('B',6),('C',2)]:
        for i in range(n):
            key=f'{d}{i}';employees[key]=dict(department_id=d)
            records.append(dict(employee_key=key,employee_id=key,days=Decimal(2)))
    with duckdb.connect() as c:
        guard=DisclosureLedger(c,set(employees))
        key=json.dumps(['company-remediation-owner-preview-v1','historical',['catalog']])
        assert guard.release(key,{p:1 for p in employees},'historical')==16
        history=c.execute('SELECT * FROM disclosures').fetchall()
        assert validate_count_history(c)
        ensure_tables(c)
        blocks=leave_partition(c,'parent',records,employees,{'A','B','C'})
        released=[]
        for bits in range(8):
            selected={d for i,d in enumerate('ABC') if bits&(1<<i)}
            allowed=all(not (b&selected) or b<=selected for b in blocks)
            assert allowed==(selected in [set(),{'A'},{'B','C'},{'A','B','C'}])
            if allowed:released.append(selected)
        # Subtraction of ANY two authorized selections retains the entire B+C
        # block. Its two C contributors cannot be isolated through filter order.
        for left in released:
            for right in released:
                assert len({int(d in left)-int(d in right) for d in ('B','C')})==1
        # Alternative positive integer allocations change each protected C
        # measurement while preserving all released block and company totals.
        for target in ['C0','C1']:
            other=[p for p in employees if p[0] in 'BC' and p!=target]
            for value in [1,9]:
                allocation={p:1 for p in other};allocation[other[0]]+=16-value-len(other)
                allocation[target]=value
                assert all(v>=1 for v in allocation.values()) and sum(allocation.values())==16
        assert c.execute('SELECT * FROM disclosures').fetchall()==history
        assert leave_partition(c,'parent',records,employees,{'A','B','C'})==blocks


def test_changed_leave_source_cannot_use_an_old_company_or_department_release(facts):
    from src.attendance_privacy import authorize_product
    from src.company_reporting import DisclosureLedger
    # Start with safe non-boundary totals; the first fixture month otherwise
    # consists entirely of one-day contributions and is correctly withheld.
    for row in facts['leave']:
        if row['status']=='Approved':row['days']+=1
    with duckdb.connect() as c:
        DisclosureLedger(c,{r['employee_id'] for r in facts['employees']})
        original=authorize_product(facts,calculate_product(facts),c,facts['employees'])
        assert original['totals']['leave_days'] is not None
        atom_rows=c.execute('SELECT * FROM pq06_quantitative_atoms ORDER BY atom_key').fetchall()
        facts['leave'][0]['days']+=1
        changed=authorize_product(facts,calculate_product(facts),c,facts['employees'])
        assert changed['totals']['leave_days'] is None
        assert changed['monthly'][0]['leave_days'] is None
        assert changed['department_monthly'][0]['leave_days'] is None
        assert changed['monthly'][1]['leave_days'] is not None
        assert c.execute('SELECT * FROM pq06_quantitative_atoms ORDER BY atom_key').fetchall()==atom_rows


@pytest.mark.parametrize('table',['pq06_quantitative_reproofs','pq06_leave_partitions'])
def test_new_history_tables_cannot_be_tampered_with(table,tmp_path):
    (tmp_path/'host_key.bin').write_bytes(b'x'*32)
    with duckdb.connect() as c:
        c.execute('CREATE TABLE disclosures(query_key VARCHAR,weights_json VARCHAR,released_value BIGINT)')
        ensure_tables(c)
        c.execute(f'INSERT INTO {table} VALUES (?,?,?,?,?)',['key','code','source','["attendance_rate"]','{}'])
        anchor_ledger(tmp_path,c);check_ledger(tmp_path,c)
        c.execute(f"UPDATE {table} SET approved_json='[]'")
        with pytest.raises(Denied,match='DISCLOSURE_HISTORY_INTEGRITY'):check_ledger(tmp_path,c)


def test_missing_data_reason_survives_privacy_mask(facts):
    from src.attendance_privacy import authorize_product
    from src.company_reporting import DisclosureLedger
    facts['attendance'][0]['overtime_hours']=None
    result=calculate_product(facts)
    with duckdb.connect() as c:
        DisclosureLedger(c,{r['employee_id'] for r in facts['employees']})
        result=authorize_product(facts,result,c,facts['employees'])
    assert result['totals']['calculation_status']['overtime_hours']=='MISSING_INPUT'
    assert 'not a privacy restriction' in reason_text('MISSING_INPUT')


def test_all_eight_charts_label_only_available_values_and_keep_order(facts):
    result=calculate_product(facts);result['monthly'][1]['late_rate']=None
    result['monthly'][1]['calculation_status']['late_rate']='PRIVACY_CROSS_METRIC_INFERENCE'
    result['monthly'][2]['late_rate']=None
    result['monthly'][2]['calculation_status']['late_rate']='MISSING_INPUT'
    figures=charts(result)
    assert len(figures)==8
    assert all(any(getattr(t,'text',None) is not None for t in fig.data) for _,_,fig in figures)
    rate=figures[3][2]
    assert rate.data[0].connectgaps is False
    assert rate.data[0].y[1:3]==(None,None)
    assert rate.layout.yaxis.tickformat=='.2%'
    assert rate.data[1].name=='Privacy restricted' and list(rate.data[1].x)==[result['monthly'][1]['month']]
    assert rate.data[2].name=='Source / calculation unavailable' and list(rate.data[2].x)==[result['monthly'][2]['month']]
    late=figures[4][2].data[0]
    assert late.orientation=='h' and list(late.y)==[r['label'] for r in result['departmental']]
    assert figures[3][2].data[0].y[1] is None and figures[3][2].data[0].text[1]==''
    assert 'Privacy restricted' in figures[3][1]
    assert figures[0][2].layout.yaxis.tickformat=='.2%'
    assert figures[1][2].layout.xaxis.tickformat=='.2%'
    assert number(Decimal('0.9520123839009288'),'ratio')=='95.2012%'
    assert number(Decimal('0.0553745928338762'),'ratio')=='5.5375%'


def test_kpi_fallbacks_choose_latest_available_scoped_observations(facts):
    result=calculate_product(facts)
    for row in result['monthly']:
        row['late_rate']=None
        row['calculation_status']['late_rate']='PRIVACY_CROSS_METRIC_INFERENCE'
    result['monthly'][0]['late_rate']=Decimal('0.031')
    result['monthly'][0]['calculation_status']['late_rate']='AVAILABLE'
    result['monthly'][-1]['late_rate']=Decimal('0.044')
    result['monthly'][-1]['calculation_status']['late_rate']='AVAILABLE'
    for row in result['department_monthly']:
        row['overtime_hours']=None
        row['calculation_status']['overtime_hours']='PRIVACY_OVERTIME_CONTRIBUTORS_OR_ZERO_RESIDUAL'
    earlier,later=result['department_monthly'][0],result['department_monthly'][-1]
    earlier['overtime_hours']=Decimal('12.5')
    earlier['calculation_status']['overtime_hours']='AVAILABLE'
    later['overtime_hours']=Decimal('19.5')
    later['calculation_status']['overtime_hours']='AVAILABLE'
    chosen=fallback_observations(result)
    assert chosen['late_rate'] is result['monthly'][-1]
    assert chosen['overtime_hours'] is later
    later['overtime_hours']=None
    assert fallback_observations(result)['overtime_hours'] is earlier
    for row in result['monthly']:
        row['late_rate']=None
        row['calculation_status']['late_rate']='MISSING_INPUT'
    assert fallback_observations(result)['late_rate'] is None


def test_restricted_company_overtime_keeps_safe_department_observations(facts):
    result=calculate_product(facts)
    for row in result['monthly']:
        row['overtime_hours']=None
        row['calculation_status']['overtime_hours']='PRIVACY_OVERTIME_CONTRIBUTORS_OR_ZERO_RESIDUAL'
    detail=result['department_monthly'];detail[0]['overtime_hours']=None
    fig=charts(result)[5]
    assert 'not a company total' in fig[1]
    assert len(fig[2].data)==2 and fig[2].data[0].y[0] is None
    assert fig[2].data[0].text[0]==''
