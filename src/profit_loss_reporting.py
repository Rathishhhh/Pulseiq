"""Authenticated PQ-11 read-only reporting over the existing signed generation."""
from datetime import date
from decimal import Decimal
import hashlib

import duckdb
from openpyxl import load_workbook

from .company_reporting import CompanyService,LOCK,quality_checks_pass
from .etl import ROOT
from .metric_governance import deny,Denied
from .reporting_integrity import check_ledger
from .reporting_remediation import rows
from .profit_loss_metrics import (validate,deploy,ranked,financial_total,ratio,pnl_lines,
                                  findings,category_changes,HYPOTHESES,SQL,ZERO)


def code_hash():
    paths=[ROOT/'src'/n for n in ('profit_loss_metrics.py','profit_loss_reporting.py')]+[SQL]
    return hashlib.sha256(b''.join(p.read_bytes() for p in paths)).hexdigest()


def read_reference(workbook=ROOT/'03_Data/PulseIQ_Dataset.xlsx'):
    """Read the permitted README only. Never substitute a payroll answer key."""
    book=load_workbook(workbook,read_only=True,data_only=True)
    try:
        if 'README' not in book.sheetnames:return dict(status='BLOCKED',reason='README_SHEET_MISSING',financial_headlines=[],headline_rows=[])
        sheet=book['README'];all_rows=list(sheet.values)
        start=next((i for i,r in enumerate(all_rows) if 'Headline numbers' in r),None)
        stop=next((i for i,r in enumerate(all_rows) if 'How the tables join (star schema)' in r),None)
        if start is None or stop is None or stop<=start:
            return dict(status='BLOCKED',reason='README_HEADLINE_STRUCTURE_UNRECOGNIZED',financial_headlines=[],headline_rows=[])
        headlines=[dict(row=i+1,item=str(r[1]),value=r[3]) for i,r in enumerate(all_rows) if start<i<stop and len(r)>3 and r[1] and r[1]!='Item']
        financial=[r for r in headlines if any(w in r['item'].lower() for w in ('revenue','profit','margin','expense amount','total expenses'))]
        return dict(status='BLOCKED',reason='README_FINANCIAL_REFERENCE_UNMAPPED' if financial else 'README_HAS_NO_FINANCIAL_HEADLINES',
                    financial_headlines=financial,headline_rows=headlines,worksheet='README',
                    reference_period=None,reference_currency=None,
                    note='No comparable financial amount, reporting period and definition are supplied. Finance reference required. No locked validation material was accessed.')
    finally:book.close()


def tie_out(items,reference,period):
    t=financial_total(items)
    return [dict(metric=label,period=period,calculated=t[key],reference=None,absolute_difference=None,
                 status='BLOCKED',reason=reference['reason'],tolerance=Decimal('.01'))
            for label,key in [('Service revenue (M16)','revenue'),('Other income (4900)','other_income'),
                              ('Total expenses','expenses'),('Net profit (M17)','profit')]]


class CompanyProfitLossService:
    def __init__(self,authority):
        if type(authority) is not CompanyService:deny('HOST_COMPANY_AUTHORITY_REQUIRED')
        self.authority=authority;self._code=code_hash()

    def query(self,caller,*,month=None,catalog_only=False):
        self.authority._check(caller)
        if self._code!=code_hash():deny('PQ11_CODE_CHANGED')
        checks={r['check_id']:r['status'] for r in self.authority.report['reporting_quality']['checks']}
        if not quality_checks_pass(self.authority,checks,('DQ-C01','DQ-C02','DQ-C03','DQ-C04','DQ-C08','DQ-C12','DQ-C13','DQ-C14')):
            deny('PQ11_SCOPED_FINANCIAL_QUALITY_BLOCKED')
        try:
            with LOCK,duckdb.connect(str(self.authority.database),read_only=True) as con,duckdb.connect(str(self.authority.parent/'privacy_ledger.duckdb'),read_only=True) as ledger:
                ledger.execute("SET TimeZone='UTC'");check_ledger(self.authority.parent,ledger)
                con.execute('BEGIN');audit=validate(con);deploy(con)
                monthly=rows(con,'SELECT * FROM pq11_financial_month ORDER BY month')
                months=[r['month'] for r in monthly]
                if not months:deny('PQ11_NO_FINANCIAL_PERIODS')
                if month is not None and (type(month) is not date or month not in months):deny('PQ11_INVALID_MONTH')
                meta=dict(months=months,latest=months[-1],audit=audit)
                if catalog_only:return meta
                # A missing governed input remains unavailable. No invented zero
                # period or fallback calculation can bypass M17/M18 restrictions.
                for r in monthly:
                    if r['profit_status']!='AVAILABLE' or any(r[k] is None for k in ('revenue','other_income','expenses','profit')):
                        deny('PQ11_UNAVAILABLE_FINANCIAL_INPUT')
                    if r['revenue']+r['other_income']-r['expenses']!=r['profit']:deny('PQ11_OFFICIAL_PROFIT_BRIDGE_MISMATCH')
                    expected=ratio(r['profit'],r['revenue'])
                    if (expected is None)!=(r['margin_pct'] is None) or (expected is not None and abs(expected-Decimal(str(r['margin_pct'])))>Decimal('1e-12')):
                        deny('PQ11_OFFICIAL_MARGIN_MISMATCH')
                selected=monthly if month is None else [r for r in monthly if r['month']==month]
                # Parameterized month filtering; full history is explicitly labelled.
                params=[month,month]
                categories=ranked(rows(con,'SELECT * FROM pq11_expense_category_month WHERE (?::DATE IS NULL OR month=?)',params),'account_code','account_name')
                bills=ranked(rows(con,'SELECT * FROM pq11_bill_category_month WHERE (?::DATE IS NULL OR month=?)',params),'account_code','account_name')
                vendors=ranked(rows(con,'SELECT * FROM pq11_vendor_month WHERE (?::DATE IS NULL OR month=?)',params),'vendor_id','vendor_name')
                totals=financial_total(selected)
                previous=None;changes=[]
                if month is not None and months.index(month)>0:
                    prior=months[months.index(month)-1]
                    if month.year*12+month.month-(prior.year*12+prior.month)==1:
                        previous=next(r for r in monthly if r['month']==prior)
                        prior_categories=rows(con,'SELECT * FROM pq11_expense_category_month WHERE month=?',[prior])
                        changes=category_changes(categories,prior_categories)
                if sum((r['amount'] for r in categories),ZERO)!=totals['expenses']:deny('PQ11_CATEGORY_RECONCILIATION_FAILED')
                bill_total=sum((r['amount'] for r in bills),ZERO)
                if bill_total!=sum((r['amount'] for r in vendors),ZERO):deny('PQ11_VENDOR_RECONCILIATION_FAILED')
                # Reconcile each bill category against the matching ledger
                # population without joining every journal leg to the bill.
                bridge=rows(con,"""SELECT date_trunc('month',e.expense_date)::DATE AS month,e.category_account,
                    sum(e.amount_excl_gst) AS bills,sum(l.debit-l.credit) AS ledger,count(*) AS bill_rows,
                    count(l.line_id) AS matched_rows
                    FROM reporting.fact_expense e LEFT JOIN reporting.fact_ledger l
                    ON l.entry_id=e.ledger_entry_id AND l.account_code=e.category_account
                    AND l.source_id=e.expense_id AND l.source_type='EXPENSE'
                    WHERE (?::DATE IS NULL OR date_trunc('month',e.expense_date)=?) GROUP BY 1,2 ORDER BY 1,2""",params)
                # Per-bill cardinality/date/amount checks distinguish missing or
                # duplicated matches from an accidental aggregate cancellation.
                bad=con.execute("""SELECT count(*) FROM (
                    SELECT e.expense_id FROM reporting.fact_expense e LEFT JOIN reporting.fact_ledger l
                    ON l.entry_id=e.ledger_entry_id AND l.account_code=e.category_account
                    AND l.source_id=e.expense_id AND l.source_type='EXPENSE'
                    GROUP BY e.expense_id,e.expense_date,e.amount_excl_gst
                    HAVING count(l.line_id)<>1 OR min(l.entry_date) IS DISTINCT FROM e.expense_date
                    OR sum(l.debit-l.credit) IS DISTINCT FROM e.amount_excl_gst)""").fetchone()[0]
                audit['bill_ledger_exceptions']=bad
                for b in bridge:
                    b['difference']=b['bills']-b['ledger'] if b['ledger'] is not None else None
                    b['status']='PASS' if b['difference']==0 and b['bill_rows']==b['matched_rows'] else 'FAIL'
                reference=read_reference()
                scope=month.strftime('%b %Y') if month else f"{months[0]:%b %Y} – {months[-1]:%b %Y}"
                p=meta|dict(selected_month=month,scope=scope,totals=totals,trend=monthly,selected=selected,
                    previous=previous,category_changes=changes,
                    categories=categories,bill_categories=bills,vendors=vendors,top_vendors=vendors[:10],
                    bill_total=bill_total,ledger_outside_bills=totals['expenses']-bill_total,
                    bill_ledger_bridge=bridge,bill_ledger_status='PASS' if bad==0 else 'FAIL',reference=reference,
                    tie_out=tie_out(selected,reference,scope),pnl=pnl_lines(totals),hypotheses=HYPOTHESES,
                    global_gate=self.authority.report['reporting_quality']['gate'],generation=self.authority.generation.name)
                p['findings']=findings(p)
                return p
        except Denied:raise
        except (duckdb.Error,OSError,ValueError,KeyError):deny('PQ11_SOURCE_OR_METRIC_UNAVAILABLE')
