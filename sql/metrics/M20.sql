-- Official M20: closing receivables / GST-inclusive credit sales in (date-90,date] * 90.
-- Credit sales are evidenced by the invoice's AR/revenue/GST journal, not payment status.
-- Aggregate journal lines per invoice before joining; never join payment rows.
WITH credit_journals AS (
    SELECT i.invoice_id,count(l.line_id) AS journal_rows,
           count(l.line_id) FILTER(WHERE l.source_type IS NULL OR l.source_id IS NULL
               OR l.entry_date IS NULL OR l.debit IS NULL OR l.credit IS NULL) AS missing_rows,
           count(l.line_id) FILTER(WHERE l.source_type<>'INVOICE' OR l.source_id<>i.invoice_id
               OR l.entry_date<>i.invoice_date OR l.account_code NOT IN ('1100','2200',i.service_line_account)
               OR l.debit<0 OR l.credit<0 OR (l.account_code='1100' AND l.credit<>0)
               OR (l.account_code<>'1100' AND l.debit<>0)) AS invalid_rows,
           sum(l.debit) FILTER(WHERE l.account_code='1100') AS receivable_debit,
           sum(l.credit) FILTER(WHERE l.account_code=i.service_line_account) AS revenue_credit,
           coalesce(sum(l.credit) FILTER(WHERE l.account_code='2200'),0) AS gst_credit
    FROM dw.fact_invoice i LEFT JOIN dw.fact_ledger l ON l.entry_id=i.ledger_entry_id
    CROSS JOIN metrics.receivables_context c
    WHERE (i.status IS NULL OR i.status NOT IN ('DRAFT','CANCELLED'))
      AND i.invoice_date>c.report_date-INTERVAL 90 DAY AND i.invoice_date<=c.report_date
    GROUP BY i.invoice_id
), scoped AS (
    SELECT i.invoice_id,i.client_id,i.invoice_date,i.due_date,i.status,i.balance_due,
           i.total_amount,i.subtotal,i.gst_amount,i.amount_paid,i.carried_in_from_prior_period,
           c.report_date,c.snapshot_date,
           (i.status IS NULL OR i.invoice_date IS NULL OR i.due_date IS NULL OR i.balance_due IS NULL
            OR i.total_amount IS NULL OR i.subtotal IS NULL OR i.gst_amount IS NULL OR i.amount_paid IS NULL
            OR (j.invoice_id IS NOT NULL AND (j.journal_rows=0 OR j.missing_rows>0))) AS missing,
           (i.status NOT IN ('PAID','PARTIALLY_PAID','SENT','OVERDUE') OR i.balance_due<0
            OR i.total_amount<0 OR i.subtotal<0 OR i.gst_amount<0 OR i.amount_paid<0
            OR i.balance_due<>i.total_amount-i.amount_paid OR i.total_amount<>i.subtotal+i.gst_amount
            OR (i.status='PAID' AND i.balance_due<>0)
            OR (j.invoice_id IS NOT NULL AND (j.invalid_rows>0 OR j.receivable_debit IS NULL
                OR j.revenue_credit IS NULL OR j.receivable_debit<>i.total_amount
                OR j.revenue_credit<>i.subtotal OR j.gst_credit<>i.gst_amount))) AS invalid
    FROM dw.fact_invoice i LEFT JOIN credit_journals j ON j.invoice_id=i.invoice_id
    CROSS JOIN metrics.receivables_context c
    WHERE (i.status IS NULL OR i.status NOT IN ('DRAFT','CANCELLED'))
      AND (c.report_date<>c.snapshot_date OR i.invoice_date IS NULL OR i.invoice_date<=c.report_date)
), totals AS (
    SELECT c.report_date,c.snapshot_date,count(s.invoice_id)::BIGINT AS source_rows,
           sum(s.balance_due) AS recorded_balance_sum,
           sum(s.total_amount) FILTER(WHERE s.invoice_date>c.report_date-INTERVAL 90 DAY AND s.invoice_date<=c.report_date) AS sales,
           count(s.invoice_id) FILTER(WHERE s.invoice_date>c.report_date-INTERVAL 90 DAY AND s.invoice_date<=c.report_date)::BIGINT AS sales_rows,
           count(s.invoice_id) FILTER(WHERE s.missing)::BIGINT AS missing_input_rows,
           count(s.invoice_id) FILTER(WHERE s.invalid)::BIGINT AS invalid_source_rows,
           count(s.invoice_id) FILTER(WHERE s.carried_in_from_prior_period='Y')::BIGINT AS carried_in_rows
    FROM metrics.receivables_context c LEFT JOIN scoped s ON TRUE GROUP BY c.report_date,c.snapshot_date
), evaluated AS (
    SELECT report_date,snapshot_date,source_rows,recorded_balance_sum,sales,sales_rows,
           missing_input_rows,invalid_source_rows,carried_in_rows,
           CASE WHEN report_date<>snapshot_date THEN 'UNSUPPORTED_REPORT_DATE'
                WHEN source_rows=0 THEN 'NO_DATA' WHEN missing_input_rows>0 THEN 'MISSING_INPUT'
                WHEN invalid_source_rows>0 THEN 'INVALID_SOURCE' WHEN sales_rows=0 THEN 'MISSING_CREDIT_SALES'
                WHEN sales=0 THEN 'ZERO_DENOMINATOR' ELSE 'AVAILABLE' END AS candidate_status
    FROM totals
)
SELECT report_date,snapshot_date,(report_date-INTERVAL 90 DAY)::DATE AS window_start_exclusive,
       report_date AS window_end_inclusive,
       CASE WHEN candidate_status='AVAILABLE' THEN 90.0*recorded_balance_sum/sales END AS value,
       candidate_status AS calculation_status,
       CASE WHEN candidate_status='AVAILABLE' THEN 90.0*recorded_balance_sum/sales END AS candidate_value,
       candidate_status,
       CASE WHEN report_date=snapshot_date THEN recorded_balance_sum END AS recorded_balance_sum,
       CASE WHEN report_date=snapshot_date THEN sales END AS candidate_credit_sales_including_gst,
       source_rows,sales_rows,missing_input_rows,invalid_source_rows,carried_in_rows,
       'DOCUMENTED_AR_INVOICE_JOURNAL_GST_INCLUSIVE'::VARCHAR AS credit_sales_policy
FROM evaluated
