"""Authenticated payroll releases composed with signed disclosure history."""
from collections import defaultdict
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import duckdb
from .company_reporting import CompanyService, LOCK, quality_checks_pass
from .reporting_integrity import check_ledger, anchor_ledger, sha
from .reporting_remediation import POLICY
from .attendance_privacy import digest,validate_count_history
from .dq_privacy import minimum_group
from .metric_governance import Denied,deny
from .payroll_metrics import load,load_roles,role_partition,role_cells,ROLE_POOL,aggregate,permissions,components
from .payroll_reconciliation import reference_rows


def code_hash():
    return hashlib.sha256(b''.join((Path(__file__).parent/n).read_bytes() for n in
        ('payroll_reporting.py','payroll_metrics.py','payroll_reconciliation.py'))).hexdigest()


def reserve_cell(ledger,key,records,history):
    subjects=json.dumps(sorted(f"{r['employee_id']}:{r['month']}" for r in records))
    fingerprint=digest(records);approved=permissions(records)
    old=ledger.execute('SELECT subjects_json,source_hash,approved_json,proof_json FROM pq06_quantitative_atoms WHERE atom_key=?',[key]).fetchone()
    if old:
        if old[:3]!=(subjects,fingerprint,json.dumps(approved)) or json.loads(old[3]).get('version')!='PQ09_JOINT_MONEY_V1':
            deny('PQ09_DISCLOSURE_PARTITION_CHANGED')
        return approved
    for other, in ledger.execute("SELECT subjects_json FROM pq06_quantitative_atoms WHERE family='pq09_payroll'").fetchall():
        if set(json.loads(other))&set(json.loads(subjects)):deny('PQ09_OVERLAPPING_MONEY_PARTITION')
    proof=json.dumps(dict(version='PQ09_JOINT_MONEY_V1',minimum=5,history_digest=history,
        method='joint cent transfers preserve gross/net/employer sums, deductions and contributions',
        counts_held_fixed=True,filters='unions of complete authorized group-month blocks'))
    ledger.execute('INSERT INTO pq06_quantitative_atoms VALUES (?,?,?,?,?,?,?)',
        [key,'pq09_payroll',str(records[0]['month']) if records else '',subjects,fingerprint,json.dumps(approved),proof])
    return approved


def reserve_roles(ledger,key,records,partition,history):
    """Append a signed refinement proof without replacing historical money atoms.

    All old department/month totals are sums of the new disjoint blocks. A
    joint cent transfer inside ANY block preserves every old/new monetary
    observation and all employment/count history. Every nonempty block needs
    five distinct people, including the complementary pooled remainder.
    """
    parent=ledger.execute('SELECT subjects_json,approved_json FROM pq06_quantitative_atoms WHERE atom_key=? AND family=?',
        [key,'pq09_payroll']).fetchone()
    subjects=sorted(f"{r['employee_id']}:{r['month']}" for r in records)
    if not parent or json.loads(parent[0])!=subjects:deny('PQ09_ROLE_PARENT_CHANGED')
    cells=role_cells(records,partition)
    allowed=json.loads(parent[1]) and all(permissions(v) for v in cells.values())
    payload=json.dumps(sorted(partition.items()))
    fingerprint=digest(records);code='PQ09_ROLE_PARTITION_V1'
    old=ledger.execute('SELECT source_hash,approved_json FROM pq06_quantitative_reproofs WHERE atom_key=? AND proof_code=?',[key,code]).fetchone()
    if old:
        if old!=(fingerprint,payload):deny('PQ09_ROLE_PARTITION_CHANGED')
        if not allowed:deny('PQ09_ROLE_PROOF_FAILED')
    elif allowed:
        proof=json.dumps(dict(version=code,minimum=5,history_digest=history,
            method='disjoint role refinement with protected complement; joint cent transfers',counts_held_fixed=True))
        ledger.execute('INSERT INTO pq06_quantitative_reproofs VALUES (?,?,?,?,?)',[key,code,fingerprint,payload,proof])
    return bool(allowed)


def release_m10_denominator(ledger,key,records,salary_blocks,artifact):
    """Official >=5 group rule, with an exact individual-payroll safety proof.

    Count differences are not payroll sums. The earlier workforce-count guard
    also required uncertainty about every small employment intersection; the
    official M10/DQ-C14 sources do not specify that extra requirement.

    Require a complete disjoint refinement into five-person salary blocks.
    Moving a cent jointly in gross/net/employer within any block preserves
    every payroll/role/month total, every denominator and every M10 ratio.
    Thus each person's payroll stays non-identifiable even if all employment
    counts are known. Persist the implied count so other reporting services
    can still account for it; never remove or rewrite their disclosure history.
    """
    people={r['employee_id'] for r in records}
    if len(people)<5:return None
    item_ids=[r['payroll_item_id'] for r in records]
    block_ids=[r['payroll_item_id'] for block in salary_blocks for r in block]
    if (len(set(item_ids))!=len(item_ids) or sorted(item_ids)!=sorted(block_ids)
        or any(not permissions(block) for block in salary_blocks)):
        return None
    # Equal coverage must refer to the same source values, not substituted rows.
    source={r['payroll_item_id']:r for r in records}
    if any(source[r['payroll_item_id']]!=r for block in salary_blocks for r in block):return None
    weights={p:1 for p in people};value=len(people)
    old=ledger.execute('SELECT weights_json,released_value FROM disclosures WHERE query_key=?',[key]).fetchone()
    if old and (json.loads(old[0])!=weights or old[1]!=value):deny('PQ09_M10_IDENTITY_CHANGED')
    fingerprint=digest(sorted(records,key=lambda r:r['payroll_item_id']))
    partition=digest(sorted(sorted(r['payroll_item_id'] for r in block) for block in salary_blocks))
    approved=json.dumps(dict(denominator=value,salary_partition=partition),sort_keys=True)
    version='PQ09_M10_FINANCIAL_PRIVACY_V2'
    proof=ledger.execute('SELECT source_hash,approved_json FROM pq06_quantitative_reproofs WHERE atom_key=? AND proof_code=?',[key,version]).fetchone()
    if proof and proof!=(fingerprint,approved):deny('PQ09_M10_PROOF_CHANGED')
    if not proof:
        evidence=json.dumps(dict(version=version,minimum=5,
            official_sources=['metric_dictionary:M10','dq_checks_catalog:DQ-C14','02_Task_Playbook.html:PQ-09'],
            engineering_safeguard='fixed monetary blocks with protected complements and joint cent-transfer witnesses',
            all_employment_counts_held_fixed=True,small_derived_employment_counts_may_be_inferred=True,
            numerator=str(components(records)['employer'])))
        ledger.execute('INSERT INTO pq06_quantitative_reproofs VALUES (?,?,?,?,?)',[key,version,fingerprint,approved,evidence])
    if not old:
        ledger.execute('INSERT INTO disclosures VALUES (?,?,?,?,?)',
            [key,json.dumps(weights,sort_keys=True),value,artifact,datetime.now(timezone.utc)])
    return value


class CompanyPayrollService:
    def __init__(self,authority):
        if type(authority) is not CompanyService:deny('HOST_COMPANY_AUTHORITY_REQUIRED')
        self.authority=authority;self._code=code_hash()

    def query(self,caller,*,start=None,end=None,departments=None,catalog_only=False):
        self.authority._check(caller)
        if self._code!=code_hash():deny('PQ09_CODE_CHANGED')
        quality=self.authority.report['reporting_quality'];checks={r['check_id']:r['status'] for r in quality['checks']}
        if not quality_checks_pass(self.authority,checks,('DQ-C01','DQ-C03','DQ-C04','DQ-C06','DQ-C12','DQ-C13','DQ-C14')):
            deny('PQ09_SCOPED_QUALITY_BLOCKED')
        catalog=self.authority.query(caller,catalog_only=True)
        try:
            with LOCK,duckdb.connect(str(self.authority.database),read_only=True) as con:
                con.execute("SET TimeZone='UTC'");con.execute('BEGIN')
                for mid in ('M07','M08','M09','M10'):
                    if minimum_group(con,mid)!=(5,'employees') or con.execute(
                        'SELECT minimum_group_size FROM reporting_metrics.metric_catalog WHERE metric_id=?',[mid]).fetchall()!=[('5',)]:deny('PQ09_PRIVACY_METADATA_CHANGED')
                records=load(con);months=sorted({r['month'] for r in records})
                options=catalog['departments'];keys={k for k,_ in options}
                start=max(months[0],months[-1].replace(month=1)) if start is None else start
                end=months[-1] if end is None else end
                chosen=list(keys) if departments is None else departments
                if start not in months or end not in months or start>end:deny('INVALID_PERIOD')
                if type(chosen) not in (list,tuple) or not chosen or len(set(chosen))!=len(chosen) or any(type(k) is not str or k not in keys for k in chosen):deny('UNAUTHORIZED_SCOPE')
                meta=dict(months=months,departments=options,start=start,end=end,selected=list(chosen),
                    global_gate=quality['gate'],cutoff=months[-1],status='PAYROLL_INTERNAL_REVIEW_NOT_PRODUCTION_CERTIFIED')
                if catalog_only:return meta
                dept_names={r[0]:r[1] for r in con.execute('SELECT department_id,department_name FROM reporting.dim_department').fetchall()}
                groups={k:set(self.authority._catalog[k]['keys']) for k,_ in options}
                grouped=defaultdict(list)
                for r in records:
                    matches=[k for k,names in groups.items() if dept_names[r['department_id']] in names]
                    if len(matches)!=1:deny('PQ09_INVALID_GROUP_PARTITION')
                    grouped[matches[0],r['month']].append(r)
                role_records=load_roles(con,records)
                row_groups={r['payroll_item_id']:k for (k,m),items in grouped.items() for r in items}
                role_groups=defaultdict(list)
                for r in role_records:role_groups[row_groups[r['payroll_item_id']]].append(r)
                partitions={k:role_partition(items) for k,items in role_groups.items()}
                parent=self.authority.parent
                with duckdb.connect(str(parent/'privacy_ledger.duckdb')) as ledger:
                    ledger.execute("SET TimeZone='UTC'");ledger.execute('BEGIN');check_ledger(parent,ledger)
                    history=validate_count_history(ledger)
                    known={'attendance','overtime','pq07_risk','pq07_exit_categories','pq08_task_metrics','pq09_payroll'}
                    if any(not(f in known or f.startswith('leave:')) for f, in ledger.execute('SELECT DISTINCT family FROM pq06_quantitative_atoms').fetchall()):deny('PQ09_UNKNOWN_QUANTITATIVE_HISTORY')
                    masks={}
                    for (key,month),items in sorted(grouped.items()):
                        masks[key,month]=reserve_cell(ledger,json.dumps(['PQ09',key,str(month)]),items,history)
                    role_masks={};role_blocks={}
                    for key,items in role_groups.items():
                        cells=role_cells(items,partitions[key]);role_blocks[key]=cells
                        for month in months:
                            monthly=[r for r in items if r['month']==month]
                            if monthly:
                                role_masks[key,month]=reserve_roles(ledger,json.dumps(['PQ09',key,str(month)]),monthly,partitions[key],history)
                    selected_months=[m for m in months if start<=m<=end]
                    def value(ids,periods,rate=False):
                        cells=[(k,m) for k in ids for m in periods]
                        c=aggregate([grouped.get(cell,[]) for cell in cells],[masks.get(cell,False) for cell in cells])
                        c.pop('people');state=c.pop('status')
                        rate_status=state
                        if rate and state=='AVAILABLE':
                            label=['PQ09_PAYROLL_DISTINCT',sorted(ids),str(min(periods)),str(max(periods))]
                            key=json.dumps([POLICY,self.authority.generation.name,label],sort_keys=True)
                            blocks=[v for k in ids for (block,m),v in role_blocks[k].items() if m in periods]
                            items=[r for block in blocks for r in block]
                            allowed_count=release_m10_denominator(ledger,key,items,blocks,self.authority.generation.name) if all(
                                role_masks.get(cell,False) for cell in cells if grouped.get(cell)) else None
                            c['payroll_employees']=allowed_count
                            if allowed_count is None:
                                c['cost_per_employee']=None;rate_status='PAYROLL_DISCLOSURE_RESTRICTED'
                        elif rate:c['payroll_employees']=None
                        else:c.pop('cost_per_employee',None)
                        reasons={'AVAILABLE':'Five-person minimum and individual-payroll protection passed.' if rate else 'Authorized payroll sums.',
                            'PAYROLL_DISCLOSURE_RESTRICTED':'The five-person salary-block or complementary financial disclosure proof did not pass.',
                            'PRIVACY_RESTRICTED':'At least one underlying payroll month block fails the five-person or joint monetary disclosure check.',
                            'NO_SOURCE_DATA':'No verified payroll records in this selection.'}
                        return dict(c,status=state,rate_status=rate_status,rate_reason=reasons[rate_status])
                    totals=value(chosen,selected_months,True)
                    trend=[dict(month=m,**value(chosen,[m],True)) for m in selected_months]
                    comparison=[dict(key=k,label=label,**value([k],selected_months,True)) for k,label in options if k in chosen]
                    monthly_comparison=[dict(key=k,label=label,month=m,**value([k],[m],True))
                        for k,label in options if k in chosen for m in selected_months]
                    roles=[]
                    for k,label in options:
                        if k not in chosen:continue
                        cells=role_blocks[k]
                        for block in sorted(set(partitions[k].values())):
                            parts=[cells.get((block,m),[]) for m in selected_months]
                            if not any(parts):continue
                            c=aggregate(parts,[role_masks.get((k,m),False) if cells.get((block,m)) else True for m in selected_months])
                            c.pop('people');c.pop('cost_per_employee')
                            title='Other roles (fixed pool)' if block==ROLE_POOL else next(r['role_title'] for r in role_groups[k] if r['role_id']==block)
                            roles.append(dict(label=f'{title} · {label}',role=title,department=label,pooled=block==ROLE_POOL,**c))
                    if sha(self.authority.database)!=self.authority.receipt['database']:deny('REPORTING_ARTIFACT_CHANGED')
                    ledger.execute('COMMIT');anchor_ledger(parent,ledger)
                return dict(meta,totals=totals,trend=trend,comparison=comparison,monthly_comparison=monthly_comparison,roles=roles,
                    reconciliation=reference_rows(self.authority,totals,trend,set(chosen)==keys))
        except Denied:raise
        except Exception:deny('PQ09_REPORTING_UNAVAILABLE')
