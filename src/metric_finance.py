"""B3 finance source contracts and explicit historical receivables context."""

import csv
from datetime import date

from .dq import exists
from .metric_inputs import MetricInputError


# Documented by data_dictionary's two invoice cutoff descriptions, never today.
RECEIVABLES_SNAPSHOT = date(2026, 9, 30)
B3_GRAINS = {'M16': ('account_code','month_start_date'),
             **{m: ('month_start_date',) for m in ('M17','M18','M19')},
             'M20': ('report_date',), 'M21': ('client_id','report_date')}
B3_COLUMNS = {
    'M16': ('account_code','month_start_date','month_end','value','calculation_status','source_rows'),
    'M17': ('month_start_date','month_end','value','calculation_status','source_rows'),
    'M18': ('month_start_date','month_end','value','calculation_status','numerator','denominator'),
    'M19': ('month_start_date','month_end','value','calculation_status','numerator','denominator',
            'recorded_payroll_numerator','recorded_payroll_candidate','candidate_status','payroll_minus_ledger',
            'business_duplicate_rows','unattributed_rows','numerator_basis'),
    'M20': ('report_date','snapshot_date','window_start_exclusive','window_end_inclusive','value',
            'calculation_status','candidate_value','candidate_status','recorded_balance_sum',
            'candidate_credit_sales_including_gst','source_rows','sales_rows','missing_input_rows',
            'invalid_source_rows','carried_in_rows','credit_sales_policy'),
    'M21': ('client_id','report_date','snapshot_date','value','calculation_status','recorded_overdue_balance',
            'overdue_invoice_rows','source_rows','missing_input_rows','invalid_source_rows','carried_in_rows'),
}


def validate_snapshot_dictionary(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        rows = {(r['sheet'], r['column']): r['description'] for r in csv.DictReader(handle)}
    for field in ('days_past_due_at_cutoff','ageing_bucket_at_cutoff'):
        if '30 Sep 2026' not in rows.get(('fact_invoice', field), ''):
            raise MetricInputError('Receivables snapshot mapping requires review')


def validate_finance_sources(con):
    required = {
        'fact_ledger': dict(line_id='VARCHAR',entry_id='VARCHAR',entry_date='DATE',posting_period='VARCHAR',
                            source_type='VARCHAR',source_id='VARCHAR',
                            account_code='VARCHAR',debit='DECIMAL',credit='DECIMAL',signed_amount_debit_positive='DECIMAL'),
        'dim_account': dict(account_code='VARCHAR',account_type='VARCHAR',is_group='VARCHAR'),
        'dim_client': dict(client_id='VARCHAR'),
        'fact_invoice': dict(invoice_id='VARCHAR',client_id='VARCHAR',invoice_date='DATE',due_date='DATE',ledger_entry_id='VARCHAR',
            status='VARCHAR',carried_in_from_prior_period='VARCHAR',service_line_account='VARCHAR',
            **{f:'DECIMAL' for f in ('subtotal','gst_amount','total_amount','amount_paid','balance_due')}),
        'fact_invoice_payment': dict(payment_id='VARCHAR',invoice_id='VARCHAR',payment_date='DATE',amount='DECIMAL'),
    }
    for table, fields in required.items():
        if not exists(con,'dw.'+table):
            raise MetricInputError(f'Missing B3 source: dw.{table}')
        actual = {r[0]:r[1] for r in con.execute(f'DESCRIBE dw.{table}').fetchall()}
        if any(f not in actual or (not actual[f].startswith('DECIMAL(') if kind=='DECIMAL'
                                   else actual[f]!=kind) for f,kind in fields.items()):
            raise MetricInputError(f'Incompatible B3 source contract: dw.{table}')
    for table,key in [('fact_ledger','line_id'),('fact_invoice','invoice_id'),
                       ('fact_invoice_payment','payment_id'),('dim_account','account_code'),('dim_client','client_id')]:
        if con.execute(f'''SELECT count(*) FROM (SELECT {key} FROM dw.{table} GROUP BY 1
            HAVING count(*)>1 OR {key} IS NULL OR {key}='')''').fetchone()[0]:
            raise MetricInputError(f'Invalid B3 physical identity: dw.{table}')
    checks = [
        ('''SELECT count(*) FROM dw.fact_ledger l LEFT JOIN dw.dim_account a USING(account_code)
            WHERE a.account_code IS NULL OR a.is_group IS DISTINCT FROM 'N'
               OR l.entry_date IS NULL OR l.posting_period IS DISTINCT FROM strftime(l.entry_date,'%Y-%m')
               OR (l.debit IS NOT NULL AND l.credit IS NOT NULL AND l.signed_amount_debit_positive IS NOT NULL
                   AND l.signed_amount_debit_positive<>l.debit-l.credit)''', 'Unsafe ledger identity, period or signed-amount mapping'),
        ('''SELECT count(*) FROM dw.dim_account WHERE (regexp_full_match(account_code,'4[0-9]{3}') AND account_type IS DISTINCT FROM 'INCOME')
            OR (regexp_full_match(account_code,'5[0-9]{3}') AND account_type IS DISTINCT FROM 'EXPENSE')
            OR (account_code='1100' AND account_type IS DISTINCT FROM 'ASSET')
            OR (account_code='2200' AND account_type IS DISTINCT FROM 'LIABILITY')''', 'Unreviewed financial account classification'),
        ('''SELECT count(*) FROM dw.fact_invoice i LEFT JOIN dw.dim_client c USING(client_id)
            LEFT JOIN dw.dim_account a ON i.service_line_account=a.account_code
            WHERE c.client_id IS NULL OR a.account_code IS NULL''', 'Unsafe invoice client/account relationship'),
        ('''SELECT count(*) FROM dw.fact_invoice_payment p LEFT JOIN dw.fact_invoice i USING(invoice_id)
            WHERE i.invoice_id IS NULL''', 'Unsafe payment invoice relationship'),
    ]
    for sql,message in checks:
        if con.execute(sql).fetchone()[0]:
            raise MetricInputError(message)


def set_receivables_context(con, report_date):
    if report_date is None:
        report_date = RECEIVABLES_SNAPSHOT
    elif isinstance(report_date,str):
        report_date = date.fromisoformat(report_date)
    if type(report_date) is not date:
        raise MetricInputError('Report date must be an ISO calendar date')
    con.execute('''CREATE TABLE IF NOT EXISTS metrics.receivables_context (
        report_date DATE NOT NULL,snapshot_date DATE NOT NULL)''')
    con.execute('DELETE FROM metrics.receivables_context')
    con.execute('INSERT INTO metrics.receivables_context VALUES (?,?)',[report_date,RECEIVABLES_SNAPSHOT])
    return report_date
