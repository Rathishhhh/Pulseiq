-- Privileged client x explicit snapshot date. Strict due_date < report_date.
-- Negative/missing/inconsistent source balances remain visible and block the cell.
WITH scoped AS (
    SELECT i.invoice_id,i.client_id,i.invoice_date,i.due_date,i.status,i.balance_due,
           i.total_amount,i.subtotal,i.gst_amount,i.amount_paid,i.carried_in_from_prior_period,
           c.report_date,c.snapshot_date,
           (i.status IS NULL OR i.invoice_date IS NULL OR i.due_date IS NULL OR i.balance_due IS NULL
            OR i.total_amount IS NULL OR i.subtotal IS NULL OR i.gst_amount IS NULL OR i.amount_paid IS NULL) AS missing,
           (i.status NOT IN ('PAID','PARTIALLY_PAID','SENT','OVERDUE') OR i.balance_due<0
            OR i.total_amount<0 OR i.subtotal<0 OR i.gst_amount<0 OR i.amount_paid<0
            OR i.balance_due<>i.total_amount-i.amount_paid OR i.total_amount<>i.subtotal+i.gst_amount
            OR (i.status='PAID' AND i.balance_due<>0)) AS invalid
    FROM dw.fact_invoice i CROSS JOIN metrics.receivables_context c
    WHERE (i.status IS NULL OR i.status NOT IN ('DRAFT','CANCELLED'))
      AND (c.report_date<>c.snapshot_date OR i.invoice_date IS NULL OR i.invoice_date<=c.report_date)
), totals AS (
    SELECT client_id,report_date,snapshot_date,count(*)::BIGINT AS source_rows,
           CASE WHEN count(*) FILTER(WHERE due_date<report_date)=0 THEN 0 ELSE sum(balance_due) FILTER(WHERE due_date<report_date) END AS recorded_overdue_balance,
           count(*) FILTER(WHERE due_date<report_date AND balance_due>0)::BIGINT AS overdue_invoice_rows,
           count(*) FILTER(WHERE missing)::BIGINT AS missing_input_rows,
           count(*) FILTER(WHERE invalid)::BIGINT AS invalid_source_rows,
           count(*) FILTER(WHERE carried_in_from_prior_period='Y')::BIGINT AS carried_in_rows
    FROM scoped GROUP BY client_id,report_date,snapshot_date
)
SELECT client_id,report_date,snapshot_date,
       CASE WHEN report_date=snapshot_date AND missing_input_rows=0 AND invalid_source_rows=0
            THEN recorded_overdue_balance END AS value,
       CASE WHEN report_date<>snapshot_date THEN 'UNSUPPORTED_REPORT_DATE'
            WHEN missing_input_rows>0 THEN 'MISSING_INPUT'
            WHEN invalid_source_rows>0 THEN 'INVALID_SOURCE' ELSE 'AVAILABLE' END AS calculation_status,
       CASE WHEN report_date=snapshot_date THEN recorded_overdue_balance END AS recorded_overdue_balance,
       overdue_invoice_rows,source_rows,missing_input_rows,invalid_source_rows,carried_in_rows
FROM totals
