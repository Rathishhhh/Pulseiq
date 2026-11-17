"""Authorized, uncertified company workforce review with durable inference guard.

All business values come from reporting_metrics views. Each count must satisfy
the dictionary minimum and leave integer uncertainty around small intersections
given all previous totals, across sessions and rebuilds. Local review only.
"""

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
import hmac
import json
from pathlib import Path
import threading

import duckdb

from .metric_governance import Denied, deny
from .reporting_integrity import verify, sha, check_ledger, anchor_ledger
from .reporting_remediation import POLICY, rows
from .workforce_privacy import count_witnesses
from .custom_metrics import select_ratio, authorized_ratio

LOCK=threading.RLock()
MINIMUM=5


def quality_checks_pass(authority,checks,required):
    """Keep normal service gates strict; allow only an explicitly scoped public DQ-C01 exception."""
    return all(
        checks.get(check_id)=='PASS'
        or authority.accepts_public_quality_exception(check_id,checks.get(check_id))
        for check_id in required
    )


class DisclosureLedger:
    """Trusted host database, shared by ALL sessions/generations of this project."""
    def __init__(self,con,identities,minimum=MINIMUM):
        self.con=con
        self.minimum=minimum
        con.execute('''CREATE TABLE IF NOT EXISTS disclosures(
            query_key VARCHAR PRIMARY KEY, weights_json VARCHAR, released_value BIGINT,
            artifact VARCHAR, released_at TIMESTAMPTZ)''')
        previous=con.execute('SELECT query_key,weights_json,released_value FROM disclosures ORDER BY query_key').fetchall()
        self.known={key:(json.loads(text),value) for key,text,value in previous}
        self.universe=set(identities)
        for weights,_ in self.known.values():
            self.universe.update(weights)
        self.classes=[self.universe]
        for weights,_ in self.known.values():
            self.classes=self.refine(self.classes,weights)

    @staticmethod
    def refine(classes,weights):
        result=[]
        for group in classes:
            buckets=defaultdict(set)
            for identity in group:
                buckets[weights.get(identity,0)].add(identity)
            result.extend(buckets.values())
        return result

    def release(self,key,weights,artifact):
        if not set(weights)<=self.universe or any(type(v) is not int or v<0 for v in weights.values()):
            deny('INVALID_CONTRIBUTOR_IDENTITY')
        weights={str(k):int(v) for k,v in weights.items() if v}
        value=sum(weights.values())
        if key in self.known:
            old,result=self.known[key]
            if old!=weights:
                deny('DISCLOSURE_IDENTITY_CHANGED')
            return result
        refined=self.refine(self.classes,weights)
        repeated=any(old==weights for old,_ in self.known.values())
        # Every nonzero weighted cohort must also have >=5 distinct identities.
        if weights and len(weights)<self.minimum:
            return None
        if not repeated and any(len(group)<self.minimum for group in refined if group):
            if not count_witnesses(self.universe,[w for w,_ in self.known.values()]+[weights],self.minimum):
                return None
        self.classes=refined
        self.known[key]=(weights,value)
        self.con.execute('INSERT INTO disclosures VALUES (?,?,?,?,?)',
            [key,json.dumps(weights,sort_keys=True),value,artifact,datetime.now(timezone.utc)])
        return value


class CompanyService:
    def __init__(self,parent,generation,*,owner_token,public_export_exceptions=()):
        self.parent=Path(parent).resolve()
        if not isinstance(generation,str) or len(generation)!=32 or any(c not in '0123456789abcdef' for c in generation):
            deny('INVALID_REPORTING_ARTIFACT')
        self.generation=self.parent/generation
        self.database=self.generation/'company.duckdb'
        self.receipt=verify(self.parent,self.generation)
        self.report=json.loads((self.generation/'report.json').read_text())
        if self.report['policy']!=POLICY or any(r['status']!='PASS' for r in self.report['reporting_quality']['workforce_scope']):
            deny('WORKFORCE_VERIFICATION_REQUIRED')
        checks={r['check_id']:r['status'] for r in self.report['reporting_quality']['checks']}
        exceptions=frozenset(public_export_exceptions)
        if exceptions and (exceptions!={'DQ-C01'} or checks.get('DQ-C01')!='FAIL'):
            deny('INVALID_PUBLIC_QUALITY_EXCEPTION')
        self._public_export_exceptions=exceptions
        issued=(self.parent/'owner_token.txt').read_text(encoding='utf-8').strip()
        if type(owner_token) is not str or len(owner_token)<32 or not hmac.compare_digest(owner_token,issued):
            deny('HOST_OWNER_AUTHENTICATION_REQUIRED')
        self._token=owner_token
        self._callers=set()
        self._catalog=None

    def accepts_public_quality_exception(self,check_id,status):
        return check_id in self._public_export_exceptions and status=='FAIL'

    def authenticate(self,token):
        if type(token) is not str or not hmac.compare_digest(token,self._token):
            deny('UNAUTHENTICATED')
        caller=object()
        self._callers.add(caller)
        return caller

    def _check(self,caller):
        try:
            authorized=caller in self._callers
        except TypeError:
            authorized=False
        if not authorized:
            deny('UNAUTHENTICATED')
        if not hmac.compare_digest(self._token,(self.parent/'owner_token.txt').read_text(encoding='utf-8').strip()):
            deny('OWNER_CREDENTIAL_ROTATED')
        stamp=datetime.fromisoformat(self.report['evaluated_at'])
        now=datetime.now(timezone.utc)
        if now<stamp or now-stamp>timedelta(hours=24):
            deny('STALE_REPORTING_VERIFICATION')
        verify(self.parent,self.generation)

    def query(self,caller,*,start=None,end=None,departments=None,catalog_only=False):
        self._check(caller)
        try:
            with LOCK,duckdb.connect(str(self.database),read_only=True) as con,duckdb.connect(str(self.parent/'privacy_ledger.duckdb')) as ledger:
                ledger.execute("SET TimeZone='UTC'")
                con.execute('BEGIN TRANSACTION')
                ledger.execute('BEGIN TRANSACTION')
                members=rows(con,'SELECT * FROM reporting_metrics.pq05_members ORDER BY ALL')
                identities={r[0] for r in con.execute('SELECT DISTINCT employee_id FROM reporting.dim_employee').fetchall()}
                minimum=max(r[0] for r in con.execute("SELECT try_cast(minimum_group_size AS INTEGER) FROM reporting_metrics.metric_catalog WHERE metric_id IN ('M01','M02','M03')").fetchall())
                guard=DisclosureLedger(ledger,identities,minimum)
                check_ledger(self.parent,ledger)
                periods=sorted({r['month_start_date'] for r in members})
                # Same source scaffold as official M01, including legitimate zero months.
                periods=[r[0] for r in con.execute('SELECT DISTINCT month_start_date FROM reporting_metrics.m01 ORDER BY 1').fetchall()]
                months=periods[1:]
                if not months:
                    deny('WORKFORCE_UNAVAILABLE')
                default_start=max(months[0],date(months[-1].year,1,1))
                start=default_start if start is None else start
                end=months[-1] if end is None else end
                if type(start) is not date or type(end) is not date or start not in months or end not in months or start>end:
                    deny('INVALID_PERIOD')
                artifact=self.generation.name
                def release(label,weights):
                    key=json.dumps([POLICY,artifact,label],sort_keys=True,default=str)
                    return guard.release(key,weights,artifact)
                def weights(selected,flag):
                    return dict(Counter(r['employee_id'] for r in selected if r[flag]))
                def partition(selected,dimension,prefix):
                    # Plan one disjoint partition. Refused categories are combined
                    # without publishing their labels, cardinality or membership.
                    groups=defaultdict(set)
                    for r in selected:
                        if r['active']:
                            groups[r[dimension]].add(r['employee_id'])
                    result=[]
                    combined=set()
                    hidden=[]
                    for label,people in sorted(groups.items(),key=lambda item:(-len(item[1]),str(item[0]))):
                        value=release([prefix,dimension,label],{p:1 for p in people})
                        if value is None:
                            combined.update(people)
                            hidden.append(label)
                        else:
                            result.append(dict(label=str(label),value=value,keys=[label]))
                    if combined:
                        value=release([prefix,dimension,'COMBINED'],{p:1 for p in combined})
                        if value is None:
                            return []
                        result.append(dict(label='Other departments' if dimension=='department_name' else 'Other groups',value=value,keys=hidden))
                    return result
                # Filter options are a stable, privacy-approved department
                # partition at the latest source month, not raw dimension labels.
                catalog=self._catalog
                if catalog is None:
                    latest=[r for r in members if r['month_start_date']==months[-1]]
                    total=release(['catalog',months[-1],'M01'],weights(latest,'active'))
                    if total is None:
                        deny('WORKFORCE_PRIVACY_WITHHELD')
                    opening_month=periods[periods.index(default_start)-1]
                    release(['default','opening'],weights([r for r in members if r['month_start_date']==opening_month],'active'))
                    default_rows=[r for r in members if default_start<=r['month_start_date']<=months[-1]]
                    release(['default','hires'],weights(default_rows,'hired'))
                    release(['default','exits'],weights(default_rows,'exited'))
                    groups=partition(latest,'department_name',['catalog',months[-1]])
                    represented={name for g in groups for name in g['keys']}
                    missing={r['department_name'] for r in members}-represented
                    if missing:
                        combined=next((g for g in groups if g['label']=='Other departments'),None)
                        if combined is None:
                            groups.append(dict(label='Other departments',value=0,keys=sorted(missing)))
                        else:
                            combined['keys']+=sorted(missing)
                    catalog={f'group-{i}':g for i,g in enumerate(groups)}
                if catalog_only:
                    ledger.execute('COMMIT')
                    anchor_ledger(self.parent,ledger)
                    self._catalog=catalog
                    return dict(months=months,departments=[(k,g['label']) for k,g in catalog.items()],
                                default_start=default_start,default_end=months[-1])
                chosen=list(catalog) if departments is None else departments
                if type(chosen) not in (list,tuple) or any(type(k) is not str or k not in catalog for k in chosen):
                    deny('UNAUTHORIZED_SCOPE')
                selected_names={name for key in chosen for name in catalog[key]['keys']}
                scoped=[r for r in members if r['department_name'] in selected_names]
                # Read the actual official metric results. Contributor weights
                # authorize and reconcile them; they do not redefine the values.
                mapping={r['department_id']:r['department_name'] for r in members}
                native={}
                for mid in ('M01','M02','M03'):
                    for r in rows(con,f'SELECT department_id,month_start_date,value,calculation_status FROM reporting_metrics.{mid.lower()}'):
                        if mapping.get(r['department_id']) in selected_names:
                            if r['calculation_status']!='AVAILABLE':
                                deny('WORKFORCE_DEPENDENCY_UNAVAILABLE')
                            key=(mid,r['month_start_date'])
                            native[key]=native.get(key,0)+r['value']
                def count(mid,first,last,profile):
                    actual=sum(value for (metric,month),value in native.items() if metric==mid and first<=month<=last)
                    if actual!=sum(profile.values()):
                        deny('WORKFORCE_RECONCILIATION_FAILED')
                    return release([mid,first,last,sorted(chosen)],profile)
                current=[r for r in scoped if r['month_start_date']==end]
                previous=periods[periods.index(start)-1]
                closing=count('M01',end,end,weights(current,'active'))
                opening=count('M01',previous,previous,weights([r for r in scoped if r['month_start_date']==previous],'active'))
                interval=[r for r in scoped if start<=r['month_start_date']<=end]
                hires=count('M02',start,end,weights(interval,'hired'))
                exits=count('M03',start,end,weights(interval,'exited'))
                selected_ids=sorted({r['department_id'] for r in scoped})
                hiring_exit_ratio=authorized_ratio(select_ratio(con,start,end,selected_ids),hires,exits)
                distributions={}
                if closing is not None:
                    for dimension in ('department_name','location_tier','work_mode','employee_level'):
                        values=partition(current,dimension,[end,sorted(chosen)])
                        if values and sum(r['value'] for r in values)!=closing:
                            deny('WORKFORCE_RECONCILIATION_FAILED')
                        distributions[dimension]=[{k:v for k,v in r.items() if k!='keys'} for r in values]
                monthly=[]
                for month in months:
                    if start<=month<=end:
                        selected=[r for r in scoped if r['month_start_date']==month]
                        # The executive chart requests monthly stock, not extra
                        # event cells. Period M02/M03 totals are already guarded.
                        monthly.append(dict(month=month,headcount=count('M01',month,month,weights(selected,'active')),
                                            hires=None,exits=None))
                if sha(self.database)!=self.receipt['database']:
                    deny('REPORTING_ARTIFACT_CHANGED')
                ledger.execute('COMMIT')
                anchor_ledger(self.parent,ledger)
                self._catalog=catalog
                return dict(synthetic=False,status='VALIDATED_OWNER_PREVIEW_NOT_CERTIFIED',
                    quality=self.report['reporting_quality']['counts'],minimum=minimum,
                    headcount=closing,opening=opening,hires=hires,exits=exits,
                    hiring_exit_ratio=hiring_exit_ratio,
                    change=closing-opening if closing is not None and opening is not None else None,
                    monthly=monthly,distributions=distributions,
                    months=months,departments=[(k,g['label']) for k,g in catalog.items()],
                    start=start,end=end,provenance=artifact)
        except Denied:
            raise
        except Exception:
            deny('COMPANY_REPORTING_UNAVAILABLE')
