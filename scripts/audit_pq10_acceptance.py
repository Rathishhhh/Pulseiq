"""Reproduce the PQ-10 acceptance questions without publishing restricted values."""
import argparse,csv,json,sys
from collections import Counter
from datetime import date
from decimal import Decimal as D
from fractions import Fraction as F
import calendar
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import duckdb
from openpyxl import load_workbook
from src.reporting_integrity import check_ledger,sha,ledger_state


def audit(output):
    product=json.loads((output/'numerical/independent.json').read_text())['selections']['default']
    before=json.loads((output/'before.json').read_text())
    parent=ROOT/'data/remediation';generation=json.loads((parent/'latest.json').read_text())['generation']
    with (ROOT/'03_Data/csv/kpi_targets.csv').open(newline='') as f:targets={(r['department_id'],r['month']):r for r in csv.DictReader(f)}
    fields={'attendance':'attendance_rate_target','overtime':'overtime_share_target_pct','attrition':'attrition_monthly_target_pct','tasks':'task_completion_target_pct'}
    book=load_workbook(ROOT/'03_Data/PulseIQ_Dataset.xlsx',read_only=True,data_only=True)
    source=list(book['kpi_targets'].values);header=source.pop(0);source=[dict(zip(header,r)) for r in source];book.close()
    selected=[r for r in source if '2026-01-01'<=str(r['month'])[:10]<='2026-09-01']
    assert len(selected)==90
    blanks=[(r['department_id'],str(r['month'])[:10],field) for r in selected for field in fields.values() if r[field] is None]
    assert len(blanks)==9 and all(d=='D10' and f==fields['tasks'] for d,m,f in blanks)
    current={(r['key'],r['month'],r['kpi']):r for r in product['scorecard']}
    observations=[]
    for old in before['scorecard']:
        if old['status']!='NO_TARGET':continue
        new=current[old['key'],old['month'],old['kpi']];raw=targets['D10',old['month']][fields[old['kpi']]]
        category='1. Missing source target' if not raw else '6. Implementation problem (corrected)' if new['actual'] is not None else '5. Privacy restriction'
        requirement=('kpi_targets: D10 task target blank; dim_team has no D00/D10 team' if not raw else
            'M04 minimum_group_size=10; DQ-C14' if new['reason']=='M04_POPULATION_BELOW_TEN' else
            'Joint integer proof of individual attendance protection; additional safeguard' if new['actual'] is None else
            'Native target population; official M11/M13/M04 formula and applicable minimum')
        observations.append(dict(department='Other departments (D00 + D10)',month=old['month'],kpi=old['kpi'],metric=old['metric'],
            source_target=f'D00: no row; D10: {raw or "blank"}',source_unit='fraction' if old['kpi']=='attendance' else 'percent',
            available_pooled_actual=old['actual'] if old['actual'] is not None else 'No applicable task feed',
            original_reason='No complete-pool target: D00 absent' if raw else 'D10 task target blank; D00 absent',
            final_target_department='D10 Legal & Compliance',final_target_percent=new['target'],final_actual_percent=new['actual'],
            classification=category,secondary_classification='2. Genuinely inapplicable KPI (no team/sprint)' if not raw else '',
            final_reason=new['reason'],final_status=new['status'],controlling_requirement=requirement))
    assert len(observations)==36
    with (output/'noncomparable_36.csv').open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(observations[0]));writer.writeheader();writer.writerows(observations)
    privacy=[];mapping=[];attendance_reconstruction=[]
    with duckdb.connect(str(parent/generation/'company.duckdb'),read_only=True) as c,duckdb.connect(str(parent/'privacy_ledger.duckdb'),read_only=True) as ledger:
        ledger.execute("SET TimeZone='UTC'");check_ledger(parent,ledger)
        known={tuple(sorted(json.loads(w).items())):v for w,v in ledger.execute('select weights_json,released_value from disclosures').fetchall()}
        names=dict(c.execute('select department_id,department_name from reporting.dim_department').fetchall())
        # Independently audit the seven refused attendance splits using only
        # ratios, a calendar bound and the already-released pool population.
        # Do NOT assume that pooled scheduled/present totals were published.
        for row in product['scorecard']:
            if row.get('source_department')!='D10' or row['kpi']!='attendance' or row['actual'] is not None:continue
            m=date.fromisoformat(row['month']);days=calendar.monthrange(m.year,m.month)[1]
            native_n,native_s=c.execute('select numerator,denominator from reporting_metrics.M13 where department_id=\'D10\' and month_start_date=?',[m]).fetchone()
            pool_n,pool_s=c.execute("select sum(numerator),sum(denominator) from reporting_metrics.M13 where department_id in ('D00','D10') and month_start_date=?",[m]).fetchone()
            payroll={r[0] for r in c.execute("select distinct employee_id from reporting.fact_payroll where department_id in ('D00','D10') and date_trunc('month',period_end_date)=?",[m]).fetchall()}
            assert tuple(sorted((i,1) for i in payroll)) in known
            displayed=(100*D(native_n)/D(native_s)).quantize(D('.0001'));pool=F(pool_n)/F(pool_s);possible=set()
            for schedule in range(5,(len(payroll)-1)*days+1):
                near=int(2*schedule*displayed/100)
                for weighted in range(max(0,near-1),min(2*schedule,near+2)+1):
                    if (D(100)*weighted/(2*schedule)).quantize(D('.0001'))!=displayed:continue
                    for complement_schedule in range(1,days+1):
                        complement_weighted=2*pool*(schedule+complement_schedule)-weighted
                        if complement_weighted.denominator==1 and 0<=complement_weighted<=2*complement_schedule:
                            possible.add((complement_schedule,int(complement_weighted)))
            assert possible
            fixed_schedule=len({s for s,a in possible})==1
            fixed_weighted=len({a for s,a in possible})==1
            fixed_rate=len({F(a,2*s) for s,a in possible})==1
            assert fixed_schedule or fixed_weighted or fixed_rate
            attendance_reconstruction.append(dict(month=str(m),classification='5. Privacy restriction',
                feasible_complement_pairs=len(possible),individual_component_fixed=fixed_schedule or fixed_weighted,
                individual_rate_fixed=fixed_rate,native_display_precision='4 decimal percentage places',
                public_inputs='Existing pooled attendance ratio; released pool payroll count; calendar-day bounds; native rate'))
        for old in before['scorecard']:
            if old['status']!='NOT_EVALUATED':continue
            d=next(d for d,n in names.items() if n==old['label']);m=old['month']
            n,den=c.execute('select exits,headcount_start from reporting.fact_headcount_monthly where department_id=? and month_start_date=?',[d,m]).fetchone()
            assert den>=10 and 0<n<5
            ids=[r[0] for r in c.execute("select e.employee_id from reporting.dim_employee e where e.department_id=? and e.hire_date<cast(? as date) and (e.exit_date is null or e.exit_date>=cast(? as date)) and cast(? as date)-interval '1 day' between e.valid_from and e.valid_to",[d,m,m,m]).fetchall()]
            opening=Counter(ids);direct=tuple(sorted(opening.items())) in known
            pay_ids={r[0] for r in c.execute("select distinct employee_id from reporting.fact_payroll where department_id=? and period_end_date between '2026-01-01' and '2026-09-30'",[d]).fetchall()}
            assert set(ids)<=pay_ids and tuple(sorted((i,1) for i in pay_ids)) in known
            rounded=(D(100)*n/den).quantize(D('.0001'));bound=len(pay_ids)
            candidates={(x,y) for y in ([den] if direct else range(10,bound+1)) for x in range(y+1) if (D(100)*x/y).quantize(D('.0001'))==rounded}
            assert candidates=={(n,den)}
            privacy.append(dict(department=old['label'],month=m,metric='M04',m04_population_pass=True,
                source_target_percent=old['target'],classification='5. Privacy restriction',
                explicit_source_rule='M03 >=5; M04 opening >=10; DQ-C14 and PQ-04/PQ-07/PQ-18 small-group protection',
                rate_guard='Derived cross-metric safeguard; not an explicit five-exit M04 source rule',
                reconstruction='Already released opening count' if direct else 'Unique integer exit count from rounded rate and released payroll-population bound',
                rounded_4dp_reconstruction_unique=True,protected_count_below_five=True,
                historical_solver_only_restriction=False,remaining_status=current[old['key'],m,old['kpi']]['status']))
        budgets=list(csv.DictReader((ROOT/'03_Data/csv/budget_payroll_dept_month.csv').open()))
        for d,name in sorted(names.items()):
            label='Other departments' if d in ('D00','D10') else name
            budget=sum(D(r['budget_payroll_cost']) for r in budgets if r['department_id']==d and '2026-01-01'<=r['month']<='2026-09-01')
            mapping.append(dict(source_department=d,name=name,financial_group=label,budget=str(budget)))
        assert len(mapping)==11 and len({r['financial_group'] for r in mapping})==10
        assert sum(D(r['budget']) for r in mapping)==D(product['totals']['budget'])
        rows=c.execute("select department_id,employee_id,run_id,employer_cost from reporting.fact_payroll where period_end_date between '2026-01-01' and '2026-09-30'").fetchall()
        assert len({(r[1],r[2]) for r in rows})==len(rows)
        assert {r[0] for r in rows}==set(names)
        assert sum(r[3] for r in rows)==D(product['totals']['actual'])
        assert sum(D(r['actual']) for r in product['comparison'])==sum(r[3] for r in rows)
        assert D(product['totals']['actual'])==D(before['totals']['actual'])
        assert D(product['totals']['budget'])==D(before['totals']['budget'])
        state=ledger_state(ledger)
    result=dict(passed=True,original_noncomparable=observations,original_27_protected=privacy,
        original_36_classification=dict(Counter(r['classification'] for r in observations)),
        final_coverage=product['kpi_summary'],actual_coverage={k:sum(r['actual'] is not None for r in product['scorecard'] if r['kpi']==k) for k in fields},
        retained_pooled_actuals=sum(r['actual'] is not None for r in product['pooled_actuals']),financial_mapping=mapping,
        attendance_reconstruction=attendance_reconstruction,
        financial_coverage=dict(original_departments=11,groups=10,budget_department_months=99,mapped_budget_department_months=99,
            validated_period_payroll_rows=len(rows),unique_employee_run_pairs=len(rows),no_omission=True,no_double_count=True),
        source_target_blank_cells=blanks,totals=product['totals'],reconciliation=product['reconciliation'],ledger_state=state)
    (output/'audit.json').write_text(json.dumps(result,indent=2,default=str))
    print(json.dumps({k:v for k,v in result.items() if k not in ('original_noncomparable','original_27_protected','financial_mapping')},indent=2,default=str))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,default=ROOT/'data/logs/pq10_acceptance');args=parser.parse_args();audit(args.output)
