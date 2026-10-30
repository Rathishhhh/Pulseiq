"""Authenticated PQ-10 integration. Only authorized aggregates leave this service."""
from collections import defaultdict,Counter
from decimal import Decimal
import hashlib,json
from pathlib import Path
import duckdb
from .etl import ROOT
from .company_reporting import CompanyService,DisclosureLedger,LOCK
from .metric_governance import deny
from .reporting_remediation import rows
from .reporting_integrity import sha,check_ledger,anchor_ledger
from .budget_warehouse import check
from .budget_metrics import KPIS,variance,rollup,light,summarize,recommendations,overtime_rate
from .payroll_reporting import CompanyPayrollService
from .attendance_reporting import CompanyAttendanceService
from .attrition_metrics import inputs as attrition_inputs
from .productivity_metrics import load as load_tasks,permissions
from .productivity_reporting import reserve_cell
from .attendance_privacy import validate_count_history
from .dq_privacy import minimum_group
from .budget_privacy import attendance_refinement


def code_hash():
    return hashlib.sha256(b''.join((Path(__file__).parent/n).read_bytes() for n in
        ('budget_reporting.py','budget_metrics.py','budget_warehouse.py','budget_privacy.py'))).hexdigest()


def release_attrition(data,groups,months,ledger,artifact):
    """PQ-07 count policy at just the needed monthly grain, without risk/tenure queries.

    A released M04 rate and known opening headcount recover the exit count.
    M04's official minimum is ten opening employees, not five exits. Protecting
    a reconstructable M03 count is a derived cross-metric safeguard; the source
    documents do not explicitly prescribe this algorithm or history solver.
    Zero is permitted only with a qualifying opening population (M04 >=10).
    """
    guard=DisclosureLedger(ledger,data['identities'],5)
    known={tuple(sorted(w.items())):v for w,v in guard.known.values()}
    def release(weights,tag):
        canonical=tuple(sorted(weights.items()))
        if weights and len(weights)<5:return None
        if canonical in known:return known[canonical]
        value=guard.release(json.dumps(['PQ10-M04',artifact,tag],default=str),dict(weights),artifact)
        if value is not None:known[canonical]=value
        return value
    result={}
    for key,ids in groups.items():
        for m in months:
            opening=Counter(r['employee_id'] for r in data['opening'] if r['month']==m and r['department_id'] in ids)
            if len(opening)<10:continue
            events=Counter(r['employee_id'] for r in data['events'] if r['month']==m and r['department_id'] in ids)
            exits=release(events,['exits',key,str(m)])
            if exits==0:result[key,m]=Decimal(0)
            elif exits is not None:
                denominator=release(opening,['opening',key,str(m)])
                if denominator:result[key,m]=Decimal(100)*exits/denominator
    return result


def native_attendance(con,ledger,ids,native,month):
    """Refine only the requested rate, keeping all historical pool measures."""
    records=con.execute("""select a.department_id,
        least(last_day(a.period_end_date),coalesce(e.exit_date,last_day(a.period_end_date)))-
        greatest(date_trunc('month',a.period_end_date)::DATE,e.hire_date)+1,
        a.present_days,a.half_days_unpaid,a.scheduled_days,a.late_arrivals
        from reporting.fact_attendance_monthly a join reporting.dim_employee e using(employee_key)
        where a.department_id in(select unnest(?)) and date_trunc('month',a.period_end_date)=?
        order by a.department_id,a.employee_id""",[sorted(ids),month]).fetchall()
    if any(v is None or Decimal(v)!=int(v) for r in records for v in r[1:]):return None,'ATTENDANCE_SOURCE_GAP'
    records=tuple((r[0],*(int(v) for v in r[1:])) for r in records)
    # Exact parent membership, not a coincidentally matching pooled label.
    subjects={r[0] for r in con.execute("select employee_id from reporting.fact_attendance_monthly where department_id in(select unnest(?)) and date_trunc('month',period_end_date)=?",[sorted(ids),month]).fetchall()}
    parents=ledger.execute("select atom_key,subjects_json,source_hash,approved_json from pq06_quantitative_atoms where family='attendance' and period=?",[str(month)]).fetchall()
    parent=next((r for r in parents if set(json.loads(r[1]))==subjects),None)
    if parent is None:return None,'ATTENDANCE_HISTORY_NOT_MATCHED'
    measures=tuple(json.loads(parent[3]))
    allowed,reason=attendance_refinement(records,(native,),measures)
    if not allowed:return None,reason
    selected=[r for r in records if r[0]==native];den=sum(r[4] for r in selected)
    value=Decimal(100)*sum(Decimal(r[2])+Decimal(r[3])/2 for r in selected)/den
    # Append a signed proof. Original PQ-06 atoms and authorizations stay intact.
    # The refinement holds every old observable component fixed, so any future
    # union/filter of those immutable atoms is covered by these same witnesses.
    proof_code='PQ10_NATIVE_ATTENDANCE_V1:'+native
    proof=json.dumps(dict(version=proof_code,department=native,rate=str(value),
        method=reason,old_measures=measures,employment_and_other_families_held_fixed=True,
        implementation=sha(Path(__file__).with_name('budget_privacy.py'))),sort_keys=True)
    old=ledger.execute('select source_hash,approved_json,proof_json from pq06_quantitative_reproofs where atom_key=? and proof_code=?',[parent[0],proof_code]).fetchone()
    if old and old!=(parent[2],'[]',proof):deny('PQ10_ATTENDANCE_REFINEMENT_CHANGED')
    if not old:ledger.execute('insert into pq06_quantitative_reproofs values (?,?,?,?,?)',[parent[0],proof_code,parent[2],'[]',proof])
    return value,reason


class CompanyBudgetService:
    def __init__(self,authority,warehouse=ROOT/'data/pq10.duckdb'):
        if type(authority) is not CompanyService:deny('HOST_COMPANY_AUTHORITY_REQUIRED')
        self.authority=authority;self.warehouse=Path(warehouse);self._code=code_hash()

    def validate_cache(self,caller):
        """Host-only validation before reusing a session's authorized aggregates."""
        self.authority._check(caller)
        if self._code!=code_hash():deny('PQ10_CODE_CHANGED')
        check(self.authority,self.warehouse)
        with LOCK,duckdb.connect(str(self.authority.parent/'privacy_ledger.duckdb'),read_only=True) as ledger:
            ledger.execute("SET TimeZone='UTC'");check_ledger(self.authority.parent,ledger)

    def query(self,caller,*,start=None,end=None,departments=None,kpis=None,amber_scale=Decimal(1),catalog_only=False):
        self.authority._check(caller)
        if self._code!=code_hash():deny('PQ10_CODE_CHANGED')
        audit=check(self.authority,self.warehouse)
        if not isinstance(amber_scale,Decimal) or not amber_scale.is_finite() or not 0<=amber_scale<=5:deny('INVALID_TOLERANCE')
        chosen_kpis=list(KPIS) if kpis is None else kpis
        if not isinstance(chosen_kpis,(list,tuple)) or len(set(chosen_kpis))!=len(chosen_kpis) or any(k not in KPIS for k in chosen_kpis):deny('INVALID_KPI')
        payroll=CompanyPayrollService(self.authority)
        meta=payroll.query(caller,start=start,end=end,departments=departments,catalog_only=True)
        if catalog_only:return meta|dict(audit=audit['audit'])
        pay=payroll.query(caller,start=meta['start'],end=meta['end'],departments=meta['selected'])
        months=[m for m in meta['months'] if meta['start']<=m<=meta['end']]
        with LOCK,duckdb.connect(str(self.authority.database),read_only=True) as con,duckdb.connect(str(self.warehouse),read_only=True) as wh:
            dep_names=dict(con.execute('select department_id,department_name from reporting.dim_department').fetchall())
            groups={k:{d for d,n in dep_names.items() if n in self.authority._catalog[k]['keys']} for k in meta['selected']}
            budgets={(r['department_id'],r['month']):r['budget_payroll_cost'] for r in rows(wh,'select * from metrics.budget_payroll_dept_month')}
            targets={(r['department_id'],r['month']):r for r in rows(wh,'select * from metrics.kpi_targets')}
            from .budget_metrics import sum_complete
            monthly=[dict(key=r['key'],label=r['label'],month=r['month'],**variance(r['employer'],
                sum_complete(budgets.get((d,r['month'])) for d in groups[r['key']]))) for r in pay['monthly_comparison']]
            comparison=[dict(key=k,label=label,**rollup(r for r in monthly if r['key']==k)) for k,label in meta['departments'] if k in groups]
            trend=[dict(month=m,**rollup(r for r in monthly if r['month']==m)) for m in months]
            totals=rollup(monthly)
            if totals['actual']!=pay['totals']['employer']:deny('PQ10_PAYROLL_RECONCILIATION_FAILED')
            # Attendance is exactly the existing PQ-06 authorized monthly product.
            attendance=CompanyAttendanceService(self.authority).query(caller,start=meta['start'],end=meta['end'])
            attendance_values={(r['label'],r['month']):r['attendance_rate'] for r in attendance['department_monthly']}
            # Load/reconcile exactly the PQ-07 governed numerator and denominator.
            attrition_data=attrition_inputs(con)
            for mid,n in [('M03',5),('M04',10),('M11',5),('M13',5),('M22',5)]:
                if minimum_group(con,mid)[0]!=n:deny('PQ10_PRIVACY_METADATA_CHANGED')
            ot=rows(con,'select * from reporting_metrics.M11')
            overtime=defaultdict(list)
            for r in ot:overtime[r['department_id'],r['month_start_date']].append(r)
            overtime_people=defaultdict(set);positive_ot=defaultdict(set)
            for d,m,p,v in con.execute("select department_id,date_trunc('month',period_end_date)::DATE,employee_id,overtime_pay from reporting.fact_payroll").fetchall():
                overtime_people[d,m].add(p)
                if v and v>0:positive_ot[d,m].add(p)
            teams,periods,native=load_tasks(con)
            team_deps=dict(con.execute('select team_id,department_id from reporting.dim_team').fetchall())
            tasks=defaultdict(list);task_safe={}
            # Financial salary pools need not replace a source KPI's population.
            # Keep pooled actuals, and compare each configured native department
            # only to its own targets after a measure-specific disclosure proof.
            native_groups={k:next(iter(configured)) for k,ids in groups.items() if len(ids)>1
                and len(configured:={d for d in ids if any((d,m) in targets for m in months)})==1}
            attrition_groups=groups|{'native:'+d:{d} for d in native_groups.values()}
            refined_attendance={}
            with duckdb.connect(str(self.authority.parent/'privacy_ledger.duckdb')) as ledger:
                ledger.execute("SET TimeZone='UTC'")
                ledger.execute('BEGIN');check_ledger(self.authority.parent,ledger);history=validate_count_history(ledger)
                attrition_values=release_attrition(attrition_data,attrition_groups,months,ledger,self.authority.generation.name)
                for key,d in native_groups.items():
                    for m in months:refined_attendance[d,m]=native_attendance(con,ledger,groups[key],d,m)
                for t in teams:
                    for s in periods:
                        m=s['end_date'].replace(day=1)
                        if m not in months:continue
                        cell=native.get((t['team_id'],s['sprint_id']),[])
                        allowed=reserve_cell(ledger,t['team_id'],s['sprint_id'],cell,permissions(cell),history)
                        key=(team_deps[t['team_id']],m)
                        tasks[key].extend(cell);task_safe[key]=task_safe.get(key,True) and 'eligible' in allowed and 'done' in allowed
                ledger.execute('COMMIT');anchor_ledger(self.authority.parent,ledger)
            score=[];pooled_actuals=[]
            for key,label in meta['departments']:
                if key not in groups:continue
                ids=groups[key]
                for m in months:
                    for k in chosen_kpis:
                        definition=KPIS[k];field=definition['field']
                        configured=[targets.get((d,m),{}).get(field) for d in ids]
                        # No implicit target for D00; a mixed pool is not D10.
                        target=configured[0] if configured and all(v is not None and v==configured[0] for v in configured) else None
                        if k=='attendance' and target is not None:target*=100
                        actual=None;reason='NO_SOURCE_DATA'
                        if k=='attendance':
                            value=attendance_values.get((label,m));actual=Decimal(str(value))*100 if value is not None else None
                            reason='AVAILABLE' if actual is not None else 'PQ06_QUANTITATIVE_PRIVACY'
                        elif k=='attrition':
                            value=attrition_values.get((key,m));actual=Decimal(str(value)) if value is not None else None
                            opening=sum(r['month']==m and r['department_id'] in ids for r in attrition_data['opening'])
                            events=sum(r['month']==m and r['department_id'] in ids for r in attrition_data['events'])
                            reason='AVAILABLE' if actual is not None else 'M04_POPULATION_BELOW_TEN' if opening<10 else 'M03_COUNT_RECONSTRUCTION' if 0<events<5 else 'COUNT_HISTORY_INFERENCE'
                        elif k=='overtime':
                            cells=[r for d in ids for r in overtime.get((d,m),[])]
                            people=set().union(*(overtime_people[d,m] for d in ids));positive=set().union(*(positive_ot[d,m] for d in ids))
                            actual=overtime_rate(cells,people,positive,len(ids))
                            reason='AVAILABLE' if actual is not None else 'OVERTIME_SMALL_PAYING_COHORT_OR_SOURCE_GAP'
                        else:
                            cells=[r for d in ids for r in tasks.get((d,m),[])]
                            eligible=[r for r in cells if r['status']!='Cancelled']
                            if eligible and all(task_safe.get((d,m),True) for d in ids):actual=Decimal(100)*sum(r['status']=='Done' for r in cells)/len(eligible)
                            reason='AVAILABLE_SAMPLE_FEED' if actual is not None else 'NO_APPLICABLE_TEAM_OR_SPRINT' if not cells else 'PQ08_NATIVE_CELL_MINIMUM'
                        target_reason='CONFIGURED' if target is not None else 'PARTIAL_POOLED_TARGET_COVERAGE' if len(ids)>1 else 'SOURCE_TARGET_NOT_CONFIGURED'
                        status=light(actual,target,higher=definition['higher'],amber=definition['amber']*amber_scale)
                        score.append(dict(key=key,label=label,month=m,kpi=k,metric=definition['metric'],actual=actual,target=target,
                            status=status,reason=reason,target_reason=target_reason,amber_pp=definition['amber']*amber_scale))
                        if key in native_groups:
                            pooled_actuals.append(score.pop())
                            d=native_groups[key];target=targets.get((d,m),{}).get(field)
                            if k=='attendance' and target is not None:target*=100
                            if k=='attendance':actual,reason=refined_attendance[d,m]
                            elif k=='overtime':
                                native_cells=overtime.get((d,m),[])
                                value=overtime_rate(native_cells,overtime_people[d,m],positive_ot[d,m],1)
                                # A zero pooled sum of nonnegative overtime already
                                # fixes every member's overtime to zero. No new
                                # salary denominator or positive amount is released.
                                pooled=pooled_actuals[-1]['actual']
                                actual=value if value==0 and pooled==0 else None
                                reason='POOLED_ZERO_OVERTIME_NO_NEW_DISCLOSURE' if actual is not None else 'OVERTIME_COMPLEMENT_PRIVACY'
                            elif k=='attrition':
                                actual=attrition_values.get(('native:'+d,m))
                                reason='AVAILABLE' if actual is not None else 'M04_POPULATION_BELOW_TEN' if sum(r['department_id']==d and r['month']==m for r in attrition_data['opening'])<10 else 'M03_COUNT_RECONSTRUCTION_OR_HISTORY'
                            # D00 has no source teams: native task membership is
                            # checked rather than assigning the pooled ratio.
                            else:
                                cells=tasks.get((d,m),[]);eligible=[r for r in cells if r['status']!='Cancelled']
                                actual=Decimal(100)*sum(r['status']=='Done' for r in cells)/len(eligible) if eligible and task_safe.get((d,m),False) else None
                                reason='AVAILABLE_SAMPLE_FEED' if actual is not None else 'NO_APPLICABLE_TEAM_OR_SPRINT' if not cells else 'PQ08_NATIVE_CELL_MINIMUM'
                            score.append(dict(key=key,label=dep_names[d],financial_label=label,source_department=d,month=m,kpi=k,metric=definition['metric'],
                                actual=actual,target=target,status=light(actual,target,higher=definition['higher'],amber=definition['amber']*amber_scale),
                                reason=reason,target_reason='CONFIGURED' if target is not None else 'SOURCE_TARGET_NOT_CONFIGURED',amber_pp=definition['amber']*amber_scale))
            if sha(self.authority.database)!=self.authority.receipt['database']:deny('REPORTING_ARTIFACT_CHANGED')
        ranking=sorted(comparison,key=lambda r:(r['variance'] is not None,r['variance'] or Decimal(0)),reverse=True)
        return meta|dict(monthly=monthly,comparison=comparison,trend=trend,totals=totals,ranking=ranking,scorecard=score,pooled_actuals=pooled_actuals,
            kpi_summary=summarize(score),recommendations=recommendations(ranking,monthly,score),audit=audit['audit'],
            departments_over=sum(r['classification']=='OVERSPEND' for r in comparison),
            reconciliation=dict(status='EXACT',difference=totals['actual']-pay['totals']['employer'],pq09=pay['reconciliation']['status']),
            configured_targets=[r for r in targets.values() if r['month'] in months and any(r['department_id'] in v for v in groups.values())])
