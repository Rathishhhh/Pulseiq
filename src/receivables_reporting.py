"""Authenticated PQ-12 service; temporary SQL over immutable signed reporting data."""
from datetime import date
from decimal import Decimal
import hashlib
import duckdb
from .company_reporting import CompanyService,LOCK,quality_checks_pass
from .metric_governance import deny,Denied
from .reporting_integrity import check_ledger
from .reporting_remediation import rows
from .receivables_metrics import SQL,BUCKETS,ZERO,deploy,validate,divide,findings,QUESTIONS,RECEIVABLES_SNAPSHOT


def code_hash():
    return hashlib.sha256(b''.join(p.read_bytes() for p in [SQL,SQL.parents[2]/'src/receivables_metrics.py',SQL.parents[2]/'src/receivables_reporting.py'])).hexdigest()


class CompanyReceivablesService:
    def __init__(self,authority):
        if type(authority) is not CompanyService:deny('HOST_COMPANY_AUTHORITY_REQUIRED')
        self.authority=authority;self._code=code_hash()

    def query(self,caller,*,client=None,start=None,end=None,catalog_only=False):
        self.authority._check(caller)
        if self._code!=code_hash():deny('PQ12_CODE_CHANGED')
        checks={r['check_id']:r['status'] for r in self.authority.report['reporting_quality']['checks']}
        if not quality_checks_pass(self.authority,checks,('DQ-C01','DQ-C02','DQ-C03','DQ-C04','DQ-C08','DQ-C12','DQ-C13','DQ-C14')):deny('PQ12_SCOPED_FINANCIAL_QUALITY_BLOCKED')
        try:
            with LOCK,duckdb.connect(str(self.authority.database),read_only=True) as con,duckdb.connect(str(self.authority.parent/'privacy_ledger.duckdb'),read_only=True) as ledger:
                ledger.execute("SET TimeZone='UTC'");check_ledger(self.authority.parent,ledger)
                con.execute('BEGIN');deploy(con);audit=validate(con)
                clients=rows(con,'SELECT client_id,client_name FROM reporting.dim_client ORDER BY client_name')
                months=[r[0] for r in con.execute('SELECT month FROM pq12_cash_month ORDER BY 1').fetchall()]
                if not months:deny('PQ12_NO_CASH_PERIODS')
                meta=dict(clients=clients,months=months,cutoff=RECEIVABLES_SNAPSHOT,evaluated_at=self.authority.report['evaluated_at'])
                if catalog_only:return meta
                if client is not None and (type(client) is not str or client not in {r['client_id'] for r in clients}):deny('PQ12_INVALID_CLIENT')
                start=months[0] if start is None else start;end=months[-1] if end is None else end
                if type(start) is not date or type(end) is not date or start not in months or end not in months or start>end:deny('PQ12_INVALID_PERIOD')
                params=[client,client]
                ageing=rows(con,"SELECT bucket,sum(balance_due) AS amount,count(*) AS invoices FROM pq12_invoice WHERE is_open AND (?::VARCHAR IS NULL OR client_id=?) GROUP BY 1",params)
                grouped={r['bucket']:r for r in ageing}
                ageing=[grouped.get(b,dict(bucket=b,amount=ZERO,invoices=0)) for b in BUCKETS]
                t=rows(con,"""SELECT coalesce(sum(balance_due) FILTER(WHERE is_open),0) AS open,
                    coalesce(sum(balance_due) FILTER(WHERE is_open AND days_past_due>0),0) AS overdue,
                    count(*) FILTER(WHERE actual_days_to_pay IS NOT NULL) AS settled_count,
                    sum(actual_days_to_pay) AS days_sum FROM pq12_invoice WHERE (?::VARCHAR IS NULL OR client_id=?)""",params)[0]
                t['average_days']=divide(t['days_sum'],t['settled_count']);t['overdue_share']=divide(Decimal(100)*t['overdue'],t['open'])
                diff=t['open']-sum((r['amount'] for r in ageing),ZERO)
                if diff:deny('PQ12_AGEING_RECONCILIATION_FAILED')
                for r in ageing:r['share_pct']=divide(Decimal(100)*r['amount'],t['open'])
                behaviour=rows(con,"""SELECT c.client_id,c.client_name,c.payment_terms_days,c.payment_behaviour,
                    count(i.actual_days_to_pay) AS settled_count,sum(i.actual_days_to_pay) AS days_sum,
                    median(i.actual_days_to_pay)::DECIMAL(18,2) AS median_days,
                    sum(i.contractual_days) FILTER(WHERE i.actual_days_to_pay IS NOT NULL) AS terms_sum
                    FROM reporting.dim_client c LEFT JOIN pq12_invoice i USING(client_id)
                    WHERE (?::VARCHAR IS NULL OR c.client_id=?) GROUP BY 1,2,3,4 ORDER BY 2""",params)
                for r in behaviour:
                    r['average_days']=divide(r.pop('days_sum'),r['settled_count']);r['average_terms']=divide(r.pop('terms_sum'),r['settled_count'])
                    r['beyond_terms']=None if not r['settled_count'] else r['average_days']-r['average_terms']
                priority=rows(con,"""SELECT client_id,client_name,sum(balance_due) AS overdue_balance,
                    count(*) AS overdue_count,max(days_past_due) AS oldest_days FROM pq12_invoice
                    WHERE is_open AND days_past_due>0 AND balance_due>0 AND (?::VARCHAR IS NULL OR client_id=?)
                    GROUP BY 1,2 ORDER BY overdue_balance DESC,oldest_days DESC,client_id""",params)
                for n,r in enumerate(priority,1):r.update(rank=n,overdue_share=divide(Decimal(100)*r['overdue_balance'],t['overdue']))
                cash=rows(con,"""SELECT m.*,coalesce(r.cash_in,0)::DECIMAL(38,2) AS cash_in
                    FROM pq12_cash_month m LEFT JOIN (SELECT month,sum(cash_in) cash_in FROM pq12_receipt_month
                    WHERE (?::VARCHAR IS NULL OR client_id=?) GROUP BY 1) r USING(month)
                    WHERE m.month BETWEEN ? AND ? ORDER BY 1""",params+[start,end])
                for r in cash:
                    # Company outflows are not allocated to clients. Never compute a misleading client profit/net.
                    r['net']=r['cash_in']-r['cash_out'] if client is None else None
                for k in ('cash_in','cash_out','interest','bank_movement'):t[k]=sum((r[k] for r in cash),ZERO)
                t['net']=t['cash_in']-t['cash_out'] if client is None else None
                if client is None and t['net']+t['interest']!=t['bank_movement']:deny('PQ12_BANK_BRIDGE_FAILED')
                m21=rows(con,'SELECT client_id,value,calculation_status FROM reporting_metrics.m21 WHERE (?::VARCHAR IS NULL OR client_id=?)',params)
                if any(r['calculation_status']!='AVAILABLE' for r in m21) or sum((r['value'] for r in m21),ZERO)!=t['overdue']:deny('PQ12_M21_RECONCILIATION_FAILED')
                p=meta|dict(client=client,start=start,end=end,totals=t,ageing=ageing,behaviour=behaviour,priority=priority,cash=cash,
                    reconciliation_difference=diff,audit=audit,questions=QUESTIONS,global_gate=self.authority.report['reporting_quality']['gate'])
                p['findings']=findings(p);return p
        except Denied:raise
        except (duckdb.Error,OSError,ValueError,KeyError):deny('PQ12_SOURCE_OR_METRIC_UNAVAILABLE')
