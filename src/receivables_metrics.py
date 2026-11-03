"""PQ-12 financial contracts over validated reporting sources; no source mutations."""
from decimal import Decimal
from .etl import ROOT
from .metric_finance import RECEIVABLES_SNAPSHOT, validate_snapshot_dictionary
from .metric_governance import deny
from .reporting_remediation import rows

SQL = ROOT/'sql/dashboard/receivables.sql'
BUCKETS = ('Not yet due / Current','0–30 days','31–60 days','61–90 days','>90 days')
OPEN_STATUSES = ('SENT','OVERDUE','PARTIALLY_PAID')
ZERO = Decimal(0)


def deploy(con):
    validate_snapshot_dictionary(ROOT/'03_Data/csv/data_dictionary.csv')
    con.execute(SQL.read_text(encoding='utf-8'))


def validate(con):
    """Fail closed on ambiguous identities, money, temporal or cash journal evidence."""
    audit={}
    for table,key in [('fact_invoice','invoice_id'),('fact_invoice_payment','payment_id'),
                      ('dim_client','client_id'),('fact_ledger','line_id'),('dim_account','account_code')]:
        audit[table]=con.execute('SELECT count(*) FROM reporting.'+table).fetchone()[0]
        bad=con.execute(f"SELECT count(*) FROM (SELECT {key} FROM reporting.{table} GROUP BY 1 HAVING count(*)<>1 OR {key} IS NULL OR {key}='')").fetchone()[0]
        if bad:deny('PQ12_DUPLICATE_OR_MISSING_'+key.upper())
    checks={
      'INVALID_INVOICE': """SELECT count(*) FROM reporting.fact_invoice i LEFT JOIN reporting.dim_client c USING(client_id)
        WHERE c.client_id IS NULL OR i.status IS NULL OR i.status NOT IN ('SENT','OVERDUE','PARTIALLY_PAID','PAID','DRAFT','CANCELLED')
        OR i.invoice_date IS NULL OR i.due_date IS NULL OR i.due_date<i.invoice_date OR i.invoice_date>DATE '2026-09-30'
        OR i.total_amount IS NULL OR i.amount_paid IS NULL OR i.balance_due IS NULL
        OR i.total_amount<0 OR i.amount_paid<0 OR i.balance_due<0
        OR (i.status<>'CANCELLED' AND i.total_amount-i.amount_paid<>i.balance_due)
        OR i.amount_paid>i.total_amount OR (i.status='PAID' AND i.balance_due<>0)""",
      'INVALID_PAYMENT': """SELECT count(*) FROM reporting.fact_invoice_payment p LEFT JOIN reporting.fact_invoice i USING(invoice_id)
        WHERE i.invoice_id IS NULL OR p.payment_date IS NULL OR p.payment_date<i.invoice_date
        OR p.payment_date>DATE '2026-09-30' OR p.amount IS NULL OR p.amount<=0 OR i.status IN ('DRAFT','CANCELLED')""",
      'DUPLICATE_PAYMENT_REFERENCE': """SELECT count(*) FROM (SELECT reference_no FROM reporting.fact_invoice_payment
        GROUP BY 1 HAVING count(*)>1 OR reference_no IS NULL OR reference_no='')""",
      'PAYMENT_RECONCILIATION': """SELECT count(*) FROM reporting.fact_invoice i LEFT JOIN pq12_payment_invoice p USING(invoice_id)
        WHERE i.amount_paid<>coalesce(p.paid,0) OR (i.status='PAID' AND (p.settled_on IS DISTINCT FROM i.last_payment_date
        OR p.settled_on<i.invoice_date OR p.paid IS DISTINCT FROM i.total_amount))""",
      'INVALID_LEDGER': """SELECT count(*) FROM reporting.fact_ledger l LEFT JOIN reporting.dim_account a USING(account_code)
        WHERE a.account_code IS NULL OR a.is_group<>'N' OR l.entry_date IS NULL OR l.entry_date>DATE '2026-09-30'
        OR l.posting_period IS DISTINCT FROM strftime(l.entry_date,'%Y-%m') OR l.debit IS NULL OR l.credit IS NULL
        OR l.debit<0 OR l.credit<0 OR l.signed_amount_debit_positive IS DISTINCT FROM l.debit-l.credit""",
      'CASH_ACCOUNT_MAPPING': """SELECT 2-count(*) FROM reporting.dim_account WHERE
        (account_code='1001' AND account_name='Bank - Operating Account' OR account_code='1002' AND account_name='Petty Cash')
        AND account_type='ASSET' AND normal_balance='DEBIT' AND is_group='N'""",
      'UNBALANCED_OR_MIXED_JOURNAL': """SELECT count(*) FROM (SELECT entry_id FROM reporting.fact_ledger GROUP BY 1
        HAVING abs(sum(debit-credit))>0.005 OR count(DISTINCT entry_date)<>1 OR count(DISTINCT source_type)<>1
        OR count(DISTINCT source_id)<>1 OR count(source_type)<>count(*) OR count(source_id)<>count(*))""",
      'UNREVIEWED_CASH_CLASS': """SELECT count(*) FROM pq12_cash_journal WHERE source_type NOT IN
        ('OPENING','INVOICE_PAYMENT','INTEREST','EXPENSE_PAYMENT','SALARY_PAYMENT','GST_SETTLEMENT','STATUTORY_REMITTANCE','BANK_CHARGES')
        AND movement<>0""",
      'CASH_DIRECTION': """SELECT count(*) FROM pq12_cash_journal WHERE
        (source_type IN ('INVOICE_PAYMENT','INTEREST') AND movement<=0)
        OR (source_type IN ('EXPENSE_PAYMENT','SALARY_PAYMENT','GST_SETTLEMENT','STATUTORY_REMITTANCE','BANK_CHARGES') AND movement>=0)""",
      'DUPLICATE_CASH_SOURCE': """WITH signatures AS (SELECT entry_id,min(entry_date) AS day,min(source_type) AS kind,
        min(source_id) AS ref,list(struct_pack(account:=account_code,debit:=debit,credit:=credit)
        ORDER BY account_code,debit,credit) AS legs FROM reporting.fact_ledger
        WHERE entry_id IN (SELECT entry_id FROM pq12_cash_journal) GROUP BY 1)
        SELECT count(*) FROM (SELECT day,kind,ref,legs FROM signatures GROUP BY ALL HAVING count(*)>1)""",
      'PAYMENT_BANK_LINK': """SELECT count(*) FROM (SELECT p.payment_id FROM reporting.fact_invoice_payment p
        LEFT JOIN reporting.fact_ledger l ON p.ledger_entry_id=l.entry_id
        GROUP BY p.payment_id,p.payment_date,p.amount HAVING count(l.line_id)<>2
        OR count(*) FILTER(WHERE l.source_type='INVOICE_PAYMENT' AND l.source_id=p.payment_id)=0
        OR min(l.entry_date) IS DISTINCT FROM p.payment_date
        OR sum(l.debit-l.credit) FILTER(WHERE l.account_code IN ('1001','1002')) IS DISTINCT FROM p.amount
        OR sum(l.credit-l.debit) FILTER(WHERE l.account_code='1100') IS DISTINCT FROM p.amount)""",
      'UNLINKED_BANK_RECEIPT': """SELECT count(*) FROM pq12_cash_journal j LEFT JOIN reporting.fact_invoice_payment p
        ON p.ledger_entry_id=j.entry_id WHERE j.source_type='INVOICE_PAYMENT' AND p.payment_id IS NULL""",
      'PAID_EXPENSE_BANK_LINK': """SELECT count(*) FROM reporting.fact_expense e LEFT JOIN pq12_cash_journal j
        ON e.payment_ledger_entry_id=j.entry_id WHERE (e.status='PAID' AND (j.entry_id IS NULL
        OR j.source_type<>'EXPENSE_PAYMENT' OR j.entry_date IS DISTINCT FROM e.paid_date OR -j.movement IS DISTINCT FROM e.total_amount))
        OR (e.status='UNPAID' AND (e.paid_date IS NOT NULL OR e.payment_ledger_entry_id IS NOT NULL))""",
      'UNLINKED_EXPENSE_PAYMENT': """SELECT count(*) FROM pq12_cash_journal j LEFT JOIN reporting.fact_expense e
        ON e.payment_ledger_entry_id=j.entry_id WHERE j.source_type='EXPENSE_PAYMENT' AND e.expense_id IS NULL""",
    }
    for label,sql in checks.items():
        audit[label]=con.execute(sql).fetchone()[0]
        if audit[label]:deny('PQ12_'+label)
    audit['days_to_pay_disagreements']=con.execute('SELECT count(*) FROM pq12_invoice WHERE actual_days_to_pay IS NOT NULL AND source_days_to_pay IS DISTINCT FROM actual_days_to_pay').fetchone()[0]
    audit['ageing_disagreements']=con.execute("""SELECT count(*) FROM pq12_invoice WHERE is_open AND
        (days_past_due_at_cutoff IS DISTINCT FROM greatest(days_past_due,0) OR ageing_bucket_at_cutoff IS DISTINCT FROM
        CASE WHEN days_past_due<0 THEN 'Not yet due' WHEN days_past_due<=30 THEN '1-30 days'
             WHEN days_past_due<=60 THEN '31-60 days' WHEN days_past_due<=90 THEN '61-90 days' ELSE '90+ days' END)""").fetchone()[0]
    audit['cash_classes']=rows(con,"""SELECT source_type,count(*) AS journals,sum(movement) AS movement
        FROM pq12_cash_journal GROUP BY 1 ORDER BY 1""")
    return audit


def divide(n,d):
    return n/Decimal(d) if d else None


QUESTIONS = [
    'A major client consistently pays in 75 days: are agreed terms 30, 60 or 90 days? Check observed reliability, overdue balance, concentration, near-term cash requirements and unresolved disputes before choosing collection action.',
    'Do concentrated overdue balances reflect disputes, missing purchase orders or slow approval? Finance should inspect invoice acceptance, promised payment dates and credit-limit history before changing terms.',
    'Will customer collections cover upcoming bank payments? Confirm salary, tax and vendor schedules and opening liquidity; the displayed net excludes interest and is not a complete cash-flow statement.',
]


def findings(p):
    fmt=lambda n:f'INR {n:,.2f}'
    t=p['totals'];c=p['priority'];b=p['behaviour']
    first=f"At {RECEIVABLES_SNAPSHOT:%d %b %Y}, {fmt(t['overdue'])} is past due out of {fmt(t['open'])} open; overdue share is {t['overdue_share']:.2f}%. Prioritize unpaid balances by exposure and lateness." if t['open'] else 'Open receivables are INR 0.00; 0 invoices require collection in this client scope.'
    if c:
        r=c[0];second=f"{r['client_name']} leads the selected collections queue: {fmt(r['overdue_balance'])}, {r['overdue_share']:.2f}% of selected overdue exposure, {r['overdue_count']} overdue invoices and oldest {r['oldest_days']} days. Verify disputes and the next payment commitment."
    else:second='Overdue exposure is INR 0.00 with 0 overdue invoices in this client scope; monitor contractual due dates.'
    eligible=[r for r in b if r['settled_count']]
    if eligible:
        r=max(eligible,key=lambda r:(r['beyond_terms'],r['client_id']))
        description='average delay beyond invoice terms' if r['beyond_terms']>0 else 'average difference from invoice terms'
        action='Review terms before escalation.' if r['beyond_terms']>0 else 'The observed mean is within terms; monitor consistency before collection action.'
        third=f"{r['client_name']} has the largest {description}: {r['beyond_terms']:.2f} days; observed payment cycle {r['average_days']:.2f} days versus average terms {r['average_terms']:.2f}, across {r['settled_count']} settled invoices. {action}"
    else:third='There are 0 verified settled invoices in this scope; no observed payment-speed conclusion is supported.'
    return [first,second,third]
