"""PQ-07 authenticated internal review, composed with the existing signed ledger."""
from collections import Counter,defaultdict
from datetime import date,timedelta
import hashlib
import json
from pathlib import Path

import duckdb

from .attrition_metrics import inputs,select,components,fraction,TENURE,year_block,category_blocks
from .company_reporting import CompanyService,DisclosureLedger,LOCK
from .reporting_remediation import POLICY,rows
from .reporting_integrity import check_ledger,anchor_ledger,sha
from .attendance_privacy import reserve,validate_count_history
from .dq_privacy import minimum_group
from .metric_governance import Denied,deny
from .attrition_snapshot import historical_snapshot,risk_partition


def code_hash():
    root=Path(__file__).parent
    return hashlib.sha256(b''.join((root/n).read_bytes() for n in
        ('attrition_metrics.py','attrition_reporting.py','attrition_snapshot.py'))).hexdigest()


def complement(known,parent,parts,target,minimum=5):
    """Exact arithmetic on already-authorized vectors, not a new disclosure.

    Verify the per-employee equation, not just coincidentally equal totals.
    Every world satisfying the signed parent/parts necessarily has this value.
    """
    canonical=lambda w:tuple(sorted((p,n) for p,n in w.items() if n))
    keys=[canonical(parent)]+[canonical(p) for p in parts]
    if any(k not in known for k in keys):return None
    remaining=Counter(parent)
    for part in parts:remaining.subtract(part)
    if any(n<0 for n in remaining.values()) or canonical(remaining)!=canonical(target):return None
    value=known[keys[0]]-sum(known[k] for k in keys[1:])
    if value!=sum(target.values()):deny('PQ07_GOVERNED_RECONCILIATION_FAILED')
    if value and len([n for n in target.values() if n])<minimum:return None
    return value


def risk_groups(records,groups,selected,minimum=10):
    """Only aggregate risk bands cross this pure boundary; never scores or IDs.

    Disjoint groups must meet M27's population minimum. Five high and five
    non-high predictions leave each individual's band undetermined. Cohorts
    remain separate; source/model/freshness authorization occurs in the host.
    """
    output=[]
    seen=set()
    for r in records:
        key=(r['employee_id'],r['as_of_date'],r['model_version'])
        if key in seen or r['risk_band'] not in ('High','Medium','Low'):deny('PQ07_INVALID_RISK_COHORT')
        seen.add(key)
    for key,label,ids in groups:
        if key not in selected:continue
        chosen=[r for r in records if r['department_id'] in ids]
        n=len({r['employee_id'] for r in chosen});high=sum(r['risk_band']=='High' for r in chosen)
        allowed=n>=minimum and high>=5 and n-high>=5
        output.append(dict(group=key,label=label,value=fraction(high,n) if allowed else None,
            status='AVAILABLE' if allowed else 'PRIVACY_RESTRICTED'))
    return output


class CompanyAttritionService:
    def __init__(self,authority):
        if type(authority) is not CompanyService:deny('HOST_COMPANY_AUTHORITY_REQUIRED')
        self.authority=authority;self._code=code_hash()

    def query(self,caller,*,start=None,end=None,departments=None,catalog_only=False):
        self.authority._check(caller)
        if self._code!=code_hash():deny('PQ07_CODE_CHANGED')
        quality=self.authority.report['reporting_quality']
        checks={r['check_id']:r['status'] for r in quality['checks']}
        if any(checks.get(k)!='PASS' for k in ('DQ-C02','DQ-C04','DQ-C12','DQ-C13')):
            deny('PQ07_SOURCE_QUALITY_BLOCKED')
        meta=self.authority.query(caller,catalog_only=True)
        catalog=self.authority._catalog
        try:
            with LOCK,duckdb.connect(str(self.authority.database),read_only=True) as con:
                con.execute("SET TimeZone='UTC'");con.execute('BEGIN')
                thresholds={mid:minimum_group(con,mid)[0] for mid in ('M03','M04','M27')}
                for mid,n in thresholds.items():
                    if con.execute('SELECT try_cast(minimum_group_size AS INTEGER) FROM reporting_metrics.metric_catalog WHERE metric_id=?',[mid]).fetchall()!=[(n,)]:
                        deny('PQ07_PRIVACY_METADATA_CHANGED')
                data=inputs(con);months=data['months']
                groups=[(key,g['label'],{d for d,name in data['department_names'].items() if name in g['keys']}) for key,g in catalog.items()]
                chosen=[g[0] for g in groups] if departments is None else departments
                if type(chosen) not in (list,tuple) or any(type(k) is not str or k not in catalog for k in chosen):deny('UNAUTHORIZED_SCOPE')
                if len(set(chosen))!=len(chosen):deny('INVALID_FILTER')
                start=months[max(0,len(months)-12)] if start is None else start
                end=months[-1] if end is None else end
                ids=set().union(*(g[2] for g in groups if g[0] in chosen)) if chosen else set()
                scope=select(data,start,end,ids)
                metadata=dict(months=months,departments=[(k,label) for k,label,_ in groups],
                    default_start=months[max(0,len(months)-12)],default_end=months[-1],start=start,end=end,
                    selected_departments=list(chosen),minimum=thresholds,global_gate=quality['gate'],
                    status='ATTRITION_INTERNAL_REVIEW_NOT_PRODUCTION_CERTIFIED')
                if catalog_only:return metadata
                parent=self.authority.parent
                with duckdb.connect(str(parent/'privacy_ledger.duckdb')) as ledger:
                    ledger.execute("SET TimeZone='UTC'");ledger.execute('BEGIN')
                    check_ledger(parent,ledger)
                    guard=DisclosureLedger(ledger,data['identities'],thresholds['M03'])
                    known={tuple(sorted(weights.items())):value for weights,value in guard.known.values()}
                    def release(mid,label,weights):
                        vector=tuple(sorted((p,n) for p,n in weights.items() if n))
                        if vector and len(vector)<thresholds['M03']:return None
                        if vector in known:return known[vector]
                        key=json.dumps([POLICY,self.authority.generation.name,[mid,'PQ07',label]],default=str,sort_keys=True)
                        value=guard.release(key,dict(weights),self.authority.generation.name)
                        if value is not None:known[tuple(sorted(weights.items()))]=value
                        return value
                    def measures(part,label):
                        raw=components(part)
                        weights=Counter(r['employee_id'] for r in part['events'])
                        if sum(weights.values())!=raw['exits']:deny('PQ07_GOVERNED_RECONCILIATION_FAILED')
                        exits=release('M03',label,weights)
                        opening=Counter(r['employee_id'] for r in part['opening'])
                        denominator=None
                        if sum(opening.values())!=raw['denominator']:deny('PQ07_GOVERNED_RECONCILIATION_FAILED')
                        opening_months=defaultdict(Counter)
                        for r in part['opening']:opening_months[r['month']][r['employee_id']]+=1
                        native_months={r['month'] for r in part['native']}
                        minimum_met=native_months and all(len(opening_months[m])>=thresholds['M04'] for m in native_months)
                        if exits is not None and exits!=0 and minimum_met:
                            vectors=[tuple(sorted(opening_months[m].items())) for m in sorted(native_months)]
                            if all(v in known for v in vectors):
                                # This sum is already determined by published M01
                                # components. It adds no new disclosure constraint.
                                denominator=sum(known[v] for v in vectors)
                            else:denominator=release('M01',['opening',label],opening)
                        rate=fraction(exits,denominator) if exits is not None and denominator is not None else None
                        if exits==0 and minimum_met:rate=0  # M04 is exactly zero for every eligible positive denominator.
                        reason=('AVAILABLE' if rate is not None else 'ZERO_DENOMINATOR' if not raw['denominator']
                            else 'PRIVACY_RESTRICTED')
                        return dict(exits=exits,rate=rate,rate_status=reason)
                    tag=[start,end,sorted(ids)]
                    totals=measures(scope,['total',tag])
                    monthly=[dict(month=m,**measures(select(data,m,m,ids),['month',m,sorted(ids)]))
                        for m in months if start<=m<=end]
                    departmental=[];withheld=set();published_departments=[]
                    for key,label,dids in groups:
                        if key not in chosen:continue
                        values=measures(select(data,start,end,dids),['department',key,tag])
                        if values['exits'] is None:withheld.update(dids)
                        else:
                            departmental.append(dict(label=label,**values))
                            published_departments.append(Counter(r['employee_id'] for r in scope['events'] if r['department_id'] in dids))
                    if withheld:
                        parent_weights=Counter(r['employee_id'] for r in scope['events'])
                        target=Counter(r['employee_id'] for r in scope['events'] if r['department_id'] in withheld)
                        derived=complement(known,parent_weights,published_departments,target)
                        if derived is not None:known[tuple(sorted(target.items()))]=derived
                        pooled=measures(select(data,start,end,withheld),['pooled departments',tag,sorted(withheld)])
                        departmental.append(dict(label='Other selected departments',**pooled))
                    # Three stable, useful bands avoid asking for finer details
                    # that are unnecessary for the business question.
                    buckets=[(TENURE[0],[TENURE[0]]),('1–under 5 years',list(TENURE[1:3])),(TENURE[3],[TENURE[3]])]
                    vectors=[Counter(r['employee_id'] for r in scope['events'] if r['tenure'] in bands) for _,bands in buckets]
                    parent_weights=Counter(r['employee_id'] for r in scope['events'])
                    tenure=[];hidden=[];published_tenure=[]
                    for index in (0,2,1):
                        band,bands=buckets[index];weights=vectors[index]
                        derived=complement(known,parent_weights,[v for i,v in enumerate(vectors) if i!=index],weights)
                        if derived is not None:known[tuple(sorted(weights.items()))]=derived
                        value=release('M03',['tenure',tag,band],weights)
                        if value is None:hidden+=bands
                        else:
                            tenure.append(dict(label=band,value=value,bands=bands))
                            published_tenure.append(weights)
                    if hidden:
                        hidden.sort(key=TENURE.index)
                        weights=Counter(r['employee_id'] for r in scope['events'] if r['tenure'] in hidden)
                        derived=complement(known,Counter(r['employee_id'] for r in scope['events']),published_tenure,weights)
                        if derived is not None:known[tuple(sorted(weights.items()))]=derived
                        broad={tuple(TENURE[1:3]):'1–under 5 years (combined)',tuple(TENURE[:2]):'Under 3 years (combined)',
                            tuple(TENURE[2:]):'3 years or more (combined)',tuple(TENURE):'All tenure bands (restricted detail)'}
                        tenure.append(dict(label=broad.get(tuple(hidden),'Other tenure bands'),
                            value=release('M03',['tenure pooled',tag,hidden],weights),bands=hidden))
                    tenure.sort(key=lambda r:min(TENURE.index(b) for b in r['bands']))
                    history=validate_count_history(ledger)
                    categories=self._categories(data,scope,ids,start,end,ledger,history,totals['exits'])
                    totals['voluntary']=categories['voluntary']
                    risk=self._historical_risk(con,groups,chosen,thresholds['M27'],ledger,history)
                    if sha(self.authority.database)!=self.authority.receipt['database']:deny('REPORTING_ARTIFACT_CHANGED')
                    ledger.execute('COMMIT');anchor_ledger(parent,ledger)
                return dict(metadata,totals=totals,monthly=monthly,departmental=departmental,
                    tenure=tenure,categories=categories,risk=risk)
        except Denied:raise
        except Exception:deny('PQ07_REPORTING_UNAVAILABLE')

    def _categories(self,data,scope,ids,start,end,ledger,history,released_exits=None):
        if released_exits==0:
            # Nonnegative categories summing to an already-authorized zero
            # are both zero. No category membership or new constraint is exposed.
            if components(scope)['exits']!=0:deny('PQ07_GOVERNED_RECONCILIATION_FAILED')
            return dict(voluntary=0,other=0,windows=[dict(start=start,end=end,voluntary=0,other=0)],
                status='AVAILABLE',explanation='The authorized exit total is zero for this exact selection, so voluntary and other exits are both zero.')
        periods=sorted({year_block(m) for m in data['months'] if start<=m<=end})
        windows=[];complete=True
        all_ids=set(data['department_names'])
        for first,last in periods:
            if first<start or last>end or first not in data['months'] or last not in data['months']:
                complete=False;continue
            native=[r for r in data['native'] if first<=r['month']<=last]
            blocks,safe=category_blocks(native,all_ids)
            full_events=[r for r in data['events'] if first<=r['month']<=last]
            source=[(r['department_id'],r['month'],r['exits'],r['voluntary']) for r in native]
            key=json.dumps(['PQ07','exit_categories',first.isoformat()])
            subjects={r['employee_id'] for r in full_events}
            overlap=any(oldkey!=key and subjects&set(json.loads(text)) for oldkey,text in ledger.execute(
                "SELECT atom_key,subjects_json FROM pq06_quantitative_atoms WHERE family='pq07_exit_categories'").fetchall())
            approved=reserve(ledger,key,'pq07_exit_categories',first.isoformat(),subjects,
                [sorted(sorted(b) for b in blocks),source],['categories'] if safe and full_events and not overlap else [],history)
            allowed=approved and all(not (b&ids) or b<=ids for b in blocks)
            if not allowed:complete=False;continue
            part=components(select(data,first,last,ids))
            windows.append(dict(start=first,end=last,voluntary=part['voluntary'],other=part['exits']-part['voluntary']))
        return dict(voluntary=sum(w['voluntary'] for w in windows) if complete and windows else None,
            other=sum(w['other'] for w in windows) if complete and windows else None,windows=windows,
            status='AVAILABLE' if complete and windows else 'PRIVACY_RESTRICTED',
            explanation='Source-supplied categories have no employee reason links. Fixed October–September blocks protect small categories and complementary totals; partial blocks or split department remainders are withheld.')

    def _historical_risk(self,con,groups,chosen,minimum,ledger,history):
        result=dict(status='BLOCKED',snapshot_kind='HISTORICAL',observations=[],
            explanation='Historical prediction reporting requires valid source contracts, lineage and disclosure authorization.')
        try:
            records,native,proof=historical_snapshot(con)
        except Denied as exc:
            return dict(result,restriction=str(exc))
        blocks=risk_partition(records,groups,minimum)
        mapping={k:(label,ids) for k,label,ids in groups}
        if any(sum(r['department_id'] in ids for _,_,ids in groups)!=1 for r in records):
            return dict(result,restriction='PQ07_HISTORICAL_GROUP_COVERAGE')
        as_of=records[0]['as_of_date'];model=records[0]['model_version']
        source=[[(k,label,sorted(ids)) for k,label,ids in groups],sorted(sorted(b) for b in blocks),
            sorted((r['employee_id'],r['department_id'],r['risk_band']) for r in records)]
        permitted=reserve(ledger,json.dumps(['PQ07','risk',str(as_of),model]),'pq07_risk',str(as_of),
            {r['employee_id'] for r in records},source,['high_share'] if blocks else [],history)
        if not permitted:return dict(result,restriction='PQ07_HISTORICAL_DISCLOSURE_RESTRICTED')
        observations=[];partial=False
        for block in blocks:
            if not block&set(chosen):continue
            if not block<=set(chosen):partial=True;continue
            ids=set().union(*(mapping[k][1] for k in block))
            label=mapping[next(iter(block))][0] if len(block)==1 else 'Other authorized departments (combined)'
            values=risk_groups(records,[('snapshot-group',label,ids)],['snapshot-group'],minimum)
            observations.extend(values)
        return dict(status='AVAILABLE' if observations else 'PRIVACY_RESTRICTED',snapshot_kind='HISTORICAL',
            observations=observations,as_of=as_of,model=model,validation=proof,partial_groups_restricted=partial,
            explanation='Historical 12-month attrition-risk estimates as of 30 September 2026; not actual exits or newly generated predictions. Actual-exit date filters do not change this snapshot. Department filters show whole authorized groups only. Small High/non-High categories are combined into a protected remainder.')

    def _risk(self,con,data,groups,chosen,quality,minimum,ledger,history):
        accepted=con.execute('SELECT count(*) FROM reporting.fact_attrition_risk').fetchone()[0]
        historical=con.execute('SELECT count(*),max(as_of_date) FROM reporting_history.fact_attrition_risk').fetchone()
        result=dict(status='BLOCKED',observations=[],historical_count=historical[0],historical_as_of=historical[1],
            explanation='No accepted current attrition-risk predictions. Historical records are not substituted for a current authorized M27 feed.')
        if not accepted:return result
        checks={r['check_id']:r['status'] for r in quality['checks']}
        if quality['gate']!='ALLOW' or any(v!='PASS' for v in checks.values()) or len(checks)!=14:
            result['explanation']='The full prediction quality gate has not passed; current risk values remain blocked.';return result
        records=rows(con,'SELECT employee_id,department_id,as_of_date,risk_band,model_version FROM reporting.fact_attrition_risk')
        cohorts={(r['as_of_date'],r['model_version']) for r in records}
        if len(cohorts)!=1:
            result['explanation']='Multiple prediction dates or model cohorts require separate authorization; cohorts are not combined.';return result
        as_of,model=next(iter(cohorts))
        if not date.today()-timedelta(days=7)<=as_of<=date.today():
            result['explanation']='Prediction snapshot is expired or future-dated; its timestamp is preserved.';return result
        native=rows(con,'SELECT department_id,numerator,denominator,calculation_status FROM reporting_metrics.m27')
        if any(r['calculation_status']!='AVAILABLE' for r in native):deny('PQ07_INVALID_RISK_COHORT')
        for r in native:
            source=[x for x in records if x['department_id']==r['department_id']]
            if r['numerator']!=sum(x['risk_band']=='High' for x in source) or r['denominator']!=len(source):deny('PQ07_GOVERNED_RECONCILIATION_FAILED')
        observations=risk_groups(records,groups,chosen,minimum)
        # Reserve one fixed snapshot product. All fine groups must be independently
        # safe; otherwise only the all-department aggregate may be released.
        fine=risk_groups(records,groups,[g[0] for g in groups],minimum)
        if any(r['value'] is None for r in fine):
            ids=set().union(*(g[2] for g in groups))
            if set(chosen)!={g[0] for g in groups}:return dict(result,explanation='This selection splits a protected prediction remainder.')
            observations=risk_groups(records,[('company','Selected company groups',ids)],['company'],minimum)
        allowed=all(r['value'] is not None for r in observations)
        key=json.dumps(['PQ07','risk',str(as_of),model])
        permitted=reserve(ledger,key,'pq07_risk',str(as_of),{r['employee_id'] for r in records},
            [[(k,label,sorted(ids)) for k,label,ids in groups],sorted((r['employee_id'],r['department_id'],r['risk_band']) for r in records)],
            ['high_share'] if allowed else [],history)
        if not permitted:return dict(result,explanation='Contributor, complementary-remainder or signed-history protection restricts this risk snapshot.')
        return dict(status='AVAILABLE',observations=observations,as_of=as_of,model=model,
            explanation='M27 high-risk share of the accepted scored cohort; actual-exit date filters do not change this prediction snapshot. Department selection applies.')
