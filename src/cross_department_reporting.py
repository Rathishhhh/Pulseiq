"""Authenticated PQ-13 composition of existing payroll/attendance/count releases.

Private source rows never leave query(). Only immutable financial groups are
filterable; all tables, chart points and exports use the same masked monthly cube.
"""
from collections import Counter,defaultdict
from decimal import Decimal
import hashlib
import json
import duckdb
from .company_reporting import CompanyService,DisclosureLedger,LOCK,quality_checks_pass
from .payroll_reporting import CompanyPayrollService
from .attendance_reporting import CompanyAttendanceService
from .reporting_integrity import check_ledger,anchor_ledger,sha
from .reporting_remediation import rows,POLICY
from .metric_governance import deny,Denied
from .dq_privacy import minimum_group
from .cross_department_metrics import SQL,deploy,validate,complete_sum,ratio,summarize,findings


def code_hash():
    return hashlib.sha256(SQL.read_bytes()+b''.join(SQL.parents[2].joinpath('src',n).read_bytes()
      for n in ('cross_department_reporting.py','cross_department_metrics.py'))).hexdigest()


def release_count(guard,known,weights,tag,artifact):
    """Reuse identical public observations, otherwise use the existing solver."""
    canonical=tuple(sorted(weights.items()))
    if weights and len(weights)<5:return None
    if canonical in known:return known[canonical]
    metric={'headcount_start':'M01','headcount_end':'M01','hires':'M02','exits':'M03'}[tag[-1]]
    value=guard.release(json.dumps([POLICY,artifact,[metric,'PQ13',tag]],default=str),dict(weights),artifact)
    if value is not None:known[canonical]=value
    return value


def overtime_allowed(records):
    """M11 >=5 paid employees and >=5 positive contributors, or known zero.

    Two positive overtime amounts can exchange a cent while earned fixed pay
    offsets it within each record. Gross, net, employer/role sums and aggregate
    fixed-pay ledger totals remain fixed. Counts and attendance remain fixed.
    This uses independent recorded amounts, never hours times an inferred rate.
    """
    if not records or len({r['employee_id'] for r in records})<5:return False
    if any(r['overtime_pay'] is None or r['earned_fixed_pay'] is None or r['overtime_pay']<0 for r in records):return False
    positive=[r for r in records if r['overtime_pay']>0]
    return not positive or (len({r['employee_id'] for r in positive})>=5 and
        all(r['overtime_pay']>=Decimal('.02') and r['earned_fixed_pay']>=Decimal('.02') for r in positive))


class CompanyCrossDepartmentService:
    def __init__(self,authority):
        if type(authority) is not CompanyService:deny('HOST_COMPANY_AUTHORITY_REQUIRED')
        self.authority=authority;self._code=code_hash()

    def validate_cache(self,caller):
        self.authority._check(caller)
        if self._code!=code_hash():deny('PQ13_CODE_CHANGED')
        with LOCK,duckdb.connect(str(self.authority.parent/'privacy_ledger.duckdb'),read_only=True) as ledger:
            ledger.execute("SET TimeZone='UTC'");check_ledger(self.authority.parent,ledger)

    def query(self,caller,*,start=None,end=None,departments=None,catalog_only=False):
        self.validate_cache(caller)
        a=self.authority
        checks={r['check_id']:r['status'] for r in a.report['reporting_quality']['checks']}
        if not quality_checks_pass(a,checks,('DQ-C01','DQ-C03','DQ-C04','DQ-C05','DQ-C06','DQ-C10','DQ-C12','DQ-C13','DQ-C14')):
            deny('PQ13_DEPENDENCY_QUALITY_BLOCKED')
        pay_service=CompanyPayrollService(a)
        meta=pay_service.query(caller,catalog_only=True)
        months=meta['months'];start=months[-1] if start is None else start;end=months[-1] if end is None else end
        if type(start) is not type(months[0]) or type(end) is not type(months[0]) or start not in months or end not in months or start>end:
            deny('INVALID_PERIOD')
        chosen=[k for k,_ in meta['departments']] if departments is None else departments
        keys={k for k,_ in meta['departments']}
        if type(chosen) not in (list,tuple) or not chosen or len(set(chosen))!=len(chosen) or any(k not in keys for k in chosen):deny('UNAUTHORIZED_SCOPE')
        meta.update(start=start,end=end,selected=list(chosen),evaluated_at=a.report['evaluated_at'])
        if catalog_only:return meta
        try:
            pay=pay_service.query(caller,start=start,end=end,departments=chosen)
            attendance=CompanyAttendanceService(a).query(caller,start=start,end=end)
            att={(r['label'],r['month']):r for r in attendance['department_monthly']}
            paid={(r['key'],r['month']):r for r in pay['monthly_comparison']}
            with LOCK,duckdb.connect(str(a.database),read_only=True) as con:
                con.execute('BEGIN');deploy(con);audit=validate(con)
                for mid,n in [('M01',5),('M02',5),('M03',5),('M04',10),('M11',5)]:
                    if minimum_group(con,mid)[0]!=n:deny('PQ13_PRIVACY_METADATA_CHANGED')
                names=dict(con.execute('select department_id,department_name from reporting.dim_department').fetchall())
                groups={k:{d for d,n in names.items() if n in a._catalog[k]['keys']} for k in chosen}
                source=rows(con,'SELECT * FROM pq13_department_month ORDER BY month,department_id')
                members=rows(con,'''SELECT h.month,e.employee_id,e.department_id,
                  e.hire_date<h.month AND (e.exit_date IS NULL OR e.exit_date>=h.month)
                    AND h.month-INTERVAL '1 day' BETWEEN e.valid_from AND e.valid_to AS opening,
                  e.hire_date<=last_day(h.month) AND (e.exit_date IS NULL OR e.exit_date>last_day(h.month))
                    AND last_day(h.month) BETWEEN e.valid_from AND e.valid_to AS ending,
                  e.hire_date BETWEEN h.month AND last_day(h.month) AND e.hire_date BETWEEN e.valid_from AND e.valid_to AS hired,
                  e.exit_date BETWEEN h.month AND last_day(h.month) AND e.exit_date BETWEEN e.valid_from AND e.valid_to AS exited
                  FROM pq13_headcount h JOIN reporting.dim_employee e USING(department_id)
                  WHERE h.month BETWEEN ? AND ?''',[start,end])
                ot=rows(con,"SELECT employee_id,department_id,date_trunc('month',period_end_date)::DATE AS month,overtime_pay,earned_fixed_pay FROM reporting.fact_payroll")
                identities={r[0] for r in con.execute('SELECT DISTINCT employee_id FROM reporting.dim_employee').fetchall()}
                monthly=[]
                with duckdb.connect(str(a.parent/'privacy_ledger.duckdb')) as ledger:
                    ledger.execute("SET TimeZone='UTC'");ledger.execute('BEGIN');check_ledger(a.parent,ledger)
                    guard=DisclosureLedger(ledger,identities,5)
                    known={tuple(sorted(w.items())):v for w,v in guard.known.values()}
                    for key,label in meta['departments']:
                        if key not in groups:continue
                        ids=groups[key]
                        for m in months:
                            if not start<=m<=end:continue
                            cell=[r for r in source if r['department_id'] in ids and r['month']==m]
                            if len(cell)!=len(ids):deny('PQ13_INCOMPLETE_GROUP_SPINE')
                            people=[r for r in members if r['department_id'] in ids and r['month']==m]
                            p=paid[key,m];t=att.get((label,m),{})
                            result=dict(key=key,label=label,month=m,employer_cost=p['employer'],gross_pay=p['gross'],paid_employees=p['payroll_employees'])
                            status={f:'AVAILABLE' if result[f] is not None else p['rate_status'] for f in ('employer_cost','gross_pay','paid_employees')}
                            for field,flag in [('headcount_start','opening'),('headcount_end','ending'),('hires','hired'),('exits','exited')]:
                                weights=Counter(r['employee_id'] for r in people if r[flag])
                                expected=complete_sum(cell,field)
                                if sum(weights.values())!=expected:deny('PQ13_COUNT_HISTORY_ALIGNMENT')
                                value=release_count(guard,known,weights,[key,str(m),field],a.generation.name)
                                result[field]=value;status[field]='AVAILABLE' if value is not None else 'COUNT_PRIVACY_RESTRICTED'
                            result['average_headcount']=ratio(None if result['headcount_start'] is None or result['headcount_end'] is None else result['headcount_start']+result['headcount_end'],2)
                            for f in ('overtime_hours','leave_days','attendance_rate'):
                                result[f]=t.get(f);status[f]=t.get('calculation_status',{}).get(f,'NO_AUTHORIZED_SOURCE')
                            records=[r for r in ot if r['department_id'] in ids and r['month']==m]
                            allowed=overtime_allowed(records) and p['employer'] is not None
                            result['overtime_cost']=complete_sum(cell,'overtime_cost') if allowed else None
                            status['overtime_cost']='AVAILABLE' if allowed else 'OVERTIME_PAY_CONTRIBUTOR_PRIVACY'
                            # Preserve signed proof as an extension of existing money
                            # atoms; no new quantitative family or overlapping atom.
                            if allowed:
                                proof_key=json.dumps(['PQ13-M11',key,str(m)])
                                fingerprint=hashlib.sha256(json.dumps(records,default=str,sort_keys=True).encode()).hexdigest()
                                version='PQ13_OVERTIME_COMPONENT_V1'
                                old=ledger.execute('SELECT source_hash FROM pq06_quantitative_reproofs WHERE atom_key=? AND proof_code=?',[proof_key,version]).fetchone()
                                if old and old[0]!=fingerprint:deny('PQ13_OVERTIME_HISTORY_CHANGED')
                                if not old:ledger.execute('INSERT INTO pq06_quantitative_reproofs VALUES (?,?,?,?,?)',[proof_key,version,fingerprint,'[]',json.dumps(dict(minimum=5,method='M11 positive-contributor and offsetting cent-transfer proof',counts_held_fixed=True))])
                            result['overtime_cost_per_paid_employee']=ratio(result['overtime_cost'],result['paid_employees'])
                            result['overtime_hours_per_head']=ratio(result['overtime_hours'],result['headcount_end'])
                            result['leave_days_per_head']=ratio(result['leave_days'],result['headcount_end'])
                            result['attrition_pct']=ratio(result['exits'],result['headcount_start'],100) if result['headcount_start'] is not None and result['headcount_start']>=10 else None
                            status['attrition_pct']='AVAILABLE' if result['attrition_pct'] is not None else 'M04_MINIMUM_OR_COUNT_PRIVACY'
                            result['status']=status;monthly.append(result)
                    ledger.execute('COMMIT');anchor_ledger(a.parent,ledger)
                if sha(a.database)!=a.receipt['database']:deny('REPORTING_ARTIFACT_CHANGED')
            comparison=[]
            for key,label in meta['departments']:
                if key in chosen:comparison.append(dict(key=key,label=label,**summarize([r for r in monthly if r['key']==key])))
            totals=summarize(monthly)
            if totals['employer_cost']!=pay['totals']['employer']:deny('PQ13_PAYROLL_RECONCILIATION')
            return meta|dict(monthly=monthly,comparison=comparison,totals=totals,findings=findings(comparison),
                global_gate=meta['global_gate'],source_rows=audit['output_rows'],
                reconciliation=dict(payroll_difference=Decimal(0),pq09_status=pay['reconciliation']['status']),
                protected_cells=sum(v is None for r in monthly for k,v in r.items() if k in ('headcount_start','headcount_end','exits','overtime_cost','overtime_hours','leave_days','attrition_pct')))
        except Denied:raise
        except (duckdb.Error,ValueError,KeyError,OSError):deny('PQ13_SOURCE_OR_RELEASE_UNAVAILABLE')
