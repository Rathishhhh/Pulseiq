"""PQ-11 governed-source validation, presentation aggregates and financial context."""
from decimal import Decimal
from pathlib import Path

from .etl import ROOT
from .metric_governance import deny
from .reporting_remediation import rows

SQL = ROOT/'sql/dashboard/profit_loss.sql'
ZERO = Decimal(0)


def validate(con):
    """Reject unsafe identities/financial inputs; never repair or discard money."""
    required = {
        'dim_account': ('account_code','account_name','account_type','normal_balance','is_group','parent_account_code'),
        'dim_vendor': ('vendor_id','vendor_name'),
        'fact_ledger': ('line_id','entry_id','entry_date','date_key','posting_period','account_code','debit','credit','signed_amount_debit_positive','source_type','source_id'),
        'fact_expense': ('expense_id','expense_date','expense_date_key','category_account','vendor_id','amount_excl_gst','ledger_entry_id'),
    }
    for table, fields in required.items():
        try:
            actual = dict((r[0],r[1]) for r in con.execute('DESCRIBE reporting.'+table).fetchall())
        except Exception:
            deny('PQ11_MISSING_SOURCE_'+table.upper())
        if not set(fields)<=actual.keys():deny('PQ11_INCOMPATIBLE_SOURCE_'+table.upper())
        key=fields[0]
        if con.execute(f"SELECT count(*) FROM (SELECT {key} FROM reporting.{table} GROUP BY 1 HAVING count(*)<>1 OR {key} IS NULL OR {key}='')").fetchone()[0]:
            deny('PQ11_DUPLICATE_OR_MISSING_ID_'+table.upper())
    accounts={r['account_code']:r for r in rows(con,'SELECT * FROM reporting.dim_account')}
    for code,a in accounts.items():
        if a['is_group'] not in ('Y','N') or a['account_type'] not in ('INCOME','EXPENSE','ASSET','LIABILITY','EQUITY'):
            deny('PQ11_UNREVIEWED_CLASSIFICATION')
        if (code.startswith('4') and a['account_type']!='INCOME') or (code.startswith('5') and a['account_type']!='EXPENSE'):
            deny('PQ11_UNREVIEWED_CLASSIFICATION')
        if a['account_type'] in ('INCOME','EXPENSE') and (len(code)!=4 or not code.isdigit() or code[0] not in '45'):
            deny('PQ11_UNREVIEWED_CLASSIFICATION')
        seen={code};parent=a['parent_account_code']
        while parent is not None:
            if parent in seen or parent not in accounts:deny('PQ11_INVALID_ACCOUNT_HIERARCHY')
            seen.add(parent);p=accounts[parent]
            if p['is_group']!='Y' or p['account_type']!=a['account_type']:deny('PQ11_INVALID_ACCOUNT_HIERARCHY')
            parent=p['parent_account_code']
    invalid=con.execute("""SELECT count(*) FROM reporting.fact_ledger l LEFT JOIN reporting.dim_account a USING(account_code)
        WHERE a.account_code IS NULL OR l.entry_date IS NULL OR l.posting_period IS DISTINCT FROM strftime(l.entry_date,'%Y-%m')
        OR l.date_key IS DISTINCT FROM cast(strftime(l.entry_date,'%Y%m%d') AS BIGINT)
        OR l.debit IS NULL OR l.credit IS NULL OR l.signed_amount_debit_positive IS DISTINCT FROM l.debit-l.credit""").fetchone()[0]
    if invalid:deny('PQ11_INVALID_LEDGER_MAPPING_PERIOD_OR_AMOUNT')
    if con.execute("""SELECT count(*) FROM reporting.fact_expense WHERE expense_date IS NULL OR amount_excl_gst IS NULL
        OR expense_date_key IS DISTINCT FROM cast(strftime(expense_date,'%Y%m%d') AS BIGINT)""").fetchone()[0]:
        deny('PQ11_INVALID_BILL_DATE_OR_AMOUNT')
    audit={t:con.execute('SELECT count(*) FROM reporting.'+t).fetchone()[0] for t in required}
    audit['heading_ledger_rows_excluded']=con.execute("SELECT count(*) FROM reporting.fact_ledger l JOIN reporting.dim_account a USING(account_code) WHERE a.is_group='Y'").fetchone()[0]
    audit['pnl_ledger_rows_used']=con.execute("SELECT count(*) FROM reporting.fact_ledger l JOIN reporting.dim_account a USING(account_code) WHERE a.is_group='N' AND a.account_type IN ('INCOME','EXPENSE')").fetchone()[0]
    audit['balance_sheet_rows_outside_pnl']=audit['fact_ledger']-audit['heading_ledger_rows_excluded']-audit['pnl_ledger_rows_used']
    audit['unmapped_vendor_bills']=con.execute('SELECT count(*) FROM reporting.fact_expense e LEFT JOIN reporting.dim_vendor v USING(vendor_id) WHERE v.vendor_id IS NULL').fetchone()[0]
    audit['unmapped_category_bills']=con.execute('SELECT count(*) FROM reporting.fact_expense e LEFT JOIN reporting.dim_account a ON a.account_code=e.category_account WHERE a.account_code IS NULL').fetchone()[0]
    return audit


def deploy(con):
    con.execute(SQL.read_text(encoding='utf-8'))


def ratio(numerator,denominator):
    return None if numerator is None or denominator in (None,0) else Decimal(100)*numerator/denominator


def financial_total(items):
    items=list(items)
    result={k:sum((r[k] for r in items),ZERO) if items and all(r[k] is not None for r in items) else None
            for k in ('revenue','other_income','expenses','profit')}
    result['margin_pct']=ratio(result['profit'],result['revenue'])
    return result


def ranked(items,key,label):
    """Aggregate before ranking, with a stable ID tie-break; shares use ALL rows."""
    groups={}
    for r in items:
        if r['amount'] is None:deny('PQ11_MISSING_EXPENDITURE')
        cell=groups.setdefault(r[key],{key:r[key],label:r[label],'amount':ZERO,'source_rows':0})
        cell['amount']+=r['amount'];cell['source_rows']+=r['source_rows']
    ordered=sorted(groups.values(),key=lambda r:(-r['amount'],r[key] or ''))
    total=sum((r['amount'] for r in ordered),ZERO)
    return [r|dict(rank=i,share_pct=ratio(r['amount'],total)) for i,r in enumerate(ordered,1)]


def pnl_lines(total):
    return [dict(line=label,value=total[k],unit='%' if k=='margin_pct' else 'INR') for label,k in (
        ('Service revenue · M16','revenue'),('Other income · interest','other_income'),
        ('Total expenses · ledger','expenses'),('Net profit · M17','profit'),('Net profit / service revenue · M18','margin_pct'))]


def category_changes(current,previous):
    """A complete ledger period with no category postings contributes zero."""
    now={r['account_code']:r for r in current};old={r['account_code']:r for r in previous}
    result=[]
    for code in now.keys()|old.keys():
        a=now.get(code,{});b=old.get(code,{})
        result.append(dict(account_code=code,account_name=(a or b)['account_name'],
                           current=a.get('amount',ZERO),previous=b.get('amount',ZERO),
                           change=a.get('amount',ZERO)-b.get('amount',ZERO)))
    return sorted(result,key=lambda r:(-r['change'],r['account_code']))


HYPOTHESES = [
    dict(cause='Delivery costs outpace sales',why='Higher staffing cost or purchased services can absorb extra revenue.',
         data='Employee/run costs, contractor hours and rates, project-level revenue, billable hours and utilization.',
         method='Compare month-over-month cost growth with revenue; separate headcount, pay-rate and utilization effects.',
         support='Partial: monthly ledger cost and service revenue are available; project utilization and contractor hours are absent.'),
    dict(cause='Sales shift toward lower-margin work',why='More low-price or expensive-to-deliver work can dilute the overall profit ratio.',
         data='Invoice service line, quantities, price/discount history, and matched project/client delivery costs.',
         method='Bridge revenue mix, price and unit cost using consistent project attribution; test within each service line.',
         support='Partial: M16 separates four service lines; matched project costs, quantities and discount history are absent.'),
    dict(cause='Overheads rise or prior-period credits reverse',why='Cloud, rent, professional fees or a one-off reversal can offset sales growth.',
         data='Account-month ledger, vendor bills, accrual/reversal links, usage quantities, contract rates and period-allocation schedules.',
         method='Bridge account-level expense changes; inspect negative adjustments and compare normalized recurring costs.',
         support='Partial: account changes, vendor bills and manual reversals are visible; usage, contract rates and allocation evidence are absent.'),
]


def findings(p):
    """Exactly three observations computed for the selected financial scope."""
    t=p['totals'];trend=p['selected'];scope=p['scope'];v=p['vendors'];cats=p['categories']
    if p.get('previous'):trend=[p['previous']]+trend
    fmt=lambda x:f'INR {x:,.2f}'
    if len(trend)>1 and trend[0]['margin_pct'] is not None and trend[-1]['margin_pct'] is not None:
        a,b=trend[0],trend[-1]
        first=(f"{a['month']:%b %Y} → {b['month']:%b %Y}: service revenue changed by {fmt(b['revenue']-a['revenue'])}; "
               f"net profit / service revenue moved from {a['margin_pct']:.2f}% to {b['margin_pct']:.2f}% "
               f"({b['margin_pct']-a['margin_pct']:+.2f} pp). Compare cost growth before attributing the change to pricing or efficiency.")
    else:
        pct='undefined because revenue is zero' if t['margin_pct'] is None else f"{t['margin_pct']:.2f}%"
        first=f"{scope}: net profit is {fmt(t['profit'])} on service revenue {fmt(t['revenue'])}; the profit ratio is {pct}. This includes interest {fmt(t['other_income'])}; it is not a gross-margin measure."
    if v:
        top=v[0];share='undefined' if top['share_pct'] is None else f"{top['share_pct']:.2f}%"
        second=f"{scope}: {top['vendor_name']} leads vendor-bill spending at {fmt(top['amount'])}, {share} of all selected bills before GST. This concentration identifies a contract to review; it does not prove overpricing."
    else:second=f'{scope}: no vendor bills are recorded. No vendor concentration is inferred from ledger-only expenses.'
    bill_total=p['bill_total'];top_total=sum((r['amount'] for r in v[:10]),ZERO)
    share=ratio(top_total,bill_total)
    topcat=cats[0] if cats else None
    third=(f"{scope}: top {min(10,len(v))} vendors total {fmt(top_total)}"
           + (f" ({share:.2f}% of bill spending)" if share is not None else ' (share undefined)')
           + f" versus total ledger expenses {fmt(t['expenses'])}. "
           + (f"Largest ledger category: {topcat['account_name']} at {fmt(topcat['amount'])}. " if topcat else '')
           + 'Vendor bills cover only part of expenses; payroll, depreciation and adjustments require separate cost review.')
    return [first,second,third]
