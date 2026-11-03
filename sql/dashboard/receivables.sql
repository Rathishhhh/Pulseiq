-- PQ-12: temporary, read-only reporting views. Snapshot comes from the verified dictionary.
CREATE OR REPLACE TEMP VIEW pq12_payment_invoice AS
SELECT invoice_id, count(*) AS payment_count, sum(amount) AS paid,
       max(payment_date) AS settled_on, min(payment_date) AS first_payment
FROM reporting.fact_invoice_payment WHERE payment_date <= DATE '2026-09-30' GROUP BY 1;

CREATE OR REPLACE TEMP VIEW pq12_invoice AS
SELECT i.invoice_id,i.client_id,c.client_name,c.payment_terms_days,c.payment_behaviour,
       i.invoice_date,i.due_date,i.status,i.total_amount,i.amount_paid,i.balance_due,
       i.days_to_pay AS source_days_to_pay,i.days_past_due_at_cutoff,i.ageing_bucket_at_cutoff,
       coalesce(p.payment_count,0) AS payment_count,coalesce(p.paid,0) AS event_paid,p.settled_on,
       date_diff('day',i.invoice_date,i.due_date) AS contractual_days,
       date_diff('day',i.due_date,DATE '2026-09-30') AS days_past_due,
       i.status IN ('SENT','OVERDUE','PARTIALLY_PAID') AS is_open,
       CASE WHEN i.due_date > DATE '2026-09-30' THEN 'Not yet due / Current'
            WHEN date_diff('day',i.due_date,DATE '2026-09-30')<=30 THEN '0–30 days'
            WHEN date_diff('day',i.due_date,DATE '2026-09-30')<=60 THEN '31–60 days'
            WHEN date_diff('day',i.due_date,DATE '2026-09-30')<=90 THEN '61–90 days'
            ELSE '>90 days' END AS bucket,
       CASE WHEN i.status='PAID' AND i.balance_due=0 AND i.total_amount>0
                 AND p.paid=i.total_amount AND p.settled_on=i.last_payment_date
                 AND p.first_payment>=i.invoice_date AND p.settled_on>=i.invoice_date
            THEN date_diff('day',i.invoice_date,p.settled_on) END AS actual_days_to_pay
FROM reporting.fact_invoice i JOIN reporting.dim_client c USING(client_id)
LEFT JOIN pq12_payment_invoice p USING(invoice_id)
WHERE i.invoice_date<=DATE '2026-09-30';

-- Journal-grain signed cash movement aggregates all mapped cash legs first.
-- Equal and opposite internal bank/cash transfers therefore have zero external movement.
CREATE OR REPLACE TEMP VIEW pq12_cash_journal AS
SELECT entry_id,min(entry_date) AS entry_date,min(source_type) AS source_type,
       sum(debit-credit) FILTER(WHERE account_code IN ('1001','1002')) AS movement,
       count(*) FILTER(WHERE account_code IN ('1001','1002')) AS cash_legs
FROM reporting.fact_ledger WHERE entry_date<=DATE '2026-09-30'
GROUP BY 1 HAVING count(*) FILTER(WHERE account_code IN ('1001','1002'))>0;

CREATE OR REPLACE TEMP VIEW pq12_cash_month AS
WITH months AS (
 SELECT DISTINCT date_trunc('month',entry_date)::DATE AS month FROM reporting.fact_ledger
 WHERE entry_date<=DATE '2026-09-30'
), flows AS (
 SELECT date_trunc('month',entry_date)::DATE AS month,
 sum(CASE WHEN movement<0 THEN -movement ELSE 0 END) AS cash_out,
 sum(CASE WHEN source_type='INTEREST' THEN movement ELSE 0 END) AS interest,
 sum(movement) AS bank_movement
 FROM pq12_cash_journal WHERE source_type<>'OPENING' GROUP BY 1
)
SELECT m.month,coalesce(f.cash_out,0)::DECIMAL(38,2) AS cash_out,
 coalesce(f.interest,0)::DECIMAL(38,2) AS interest,
 coalesce(f.bank_movement,0)::DECIMAL(38,2) AS bank_movement
FROM months m LEFT JOIN flows f USING(month);

CREATE OR REPLACE TEMP VIEW pq12_receipt_month AS
SELECT date_trunc('month',p.payment_date)::DATE AS month,i.client_id,sum(p.amount) AS cash_in
FROM reporting.fact_invoice_payment p JOIN reporting.fact_invoice i USING(invoice_id)
WHERE p.payment_date<=DATE '2026-09-30' GROUP BY 1,2;
