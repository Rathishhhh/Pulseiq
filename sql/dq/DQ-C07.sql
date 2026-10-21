-- Apply the explicit monetary tolerance to both illustrative inequalities.
SELECT invoice_id AS record_id,1::BIGINT AS affected_rows,
       amount_paid,total_amount,balance_due
FROM i_fact_invoice WHERE amount_paid-total_amount>0.01 OR balance_due < -0.01
