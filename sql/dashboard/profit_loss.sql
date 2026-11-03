-- PQ-11 extensions to the existing governed metric layer. Connection-local
-- views leave the signed reporting database immutable. All amounts are INR.
CREATE OR REPLACE TEMP VIEW pq11_account_month AS
SELECT CAST(l.posting_period || '-01' AS DATE) AS month,
       a.account_code,a.account_name,a.account_type,a.parent_account_code,
       CASE WHEN count(l.signed_amount_debit_positive)=count(*)
            THEN sum(l.signed_amount_debit_positive) END AS debit_positive,
       count(*) AS source_rows
FROM reporting.fact_ledger l JOIN reporting.dim_account a USING(account_code)
WHERE a.is_group='N' AND a.account_type IN ('INCOME','EXPENSE')
GROUP BY ALL;

CREATE OR REPLACE TEMP VIEW pq11_expense_category_month AS
SELECT month,account_code,account_name,debit_positive AS amount,source_rows
FROM pq11_account_month WHERE account_type='EXPENSE';

-- LEFT joins retain bills with an unknown vendor/category. Identity validation
-- runs before deployment, so duplicate dimension keys cannot multiply bills.
CREATE OR REPLACE TEMP VIEW pq11_bill_category_month AS
SELECT date_trunc('month',e.expense_date)::DATE AS month,e.category_account AS account_code,
       coalesce(a.account_name,'Unmapped category ['||coalesce(e.category_account,'missing')||']') AS account_name,
       CASE WHEN count(e.amount_excl_gst)=count(*) THEN sum(e.amount_excl_gst) END AS amount,
       count(*) AS source_rows
FROM reporting.fact_expense e LEFT JOIN reporting.dim_account a ON e.category_account=a.account_code
GROUP BY ALL;

CREATE OR REPLACE TEMP VIEW pq11_vendor_month AS
SELECT date_trunc('month',e.expense_date)::DATE AS month,e.vendor_id,
       coalesce(v.vendor_name,'Unmapped vendor ['||coalesce(e.vendor_id,'missing')||']') AS vendor_name,
       v.vendor_id IS NULL AS unmapped,
       CASE WHEN count(e.amount_excl_gst)=count(*) THEN sum(e.amount_excl_gst) END AS amount,
       count(*) AS source_rows
FROM reporting.fact_expense e LEFT JOIN reporting.dim_vendor v USING(vendor_id)
GROUP BY ALL;

CREATE OR REPLACE TEMP VIEW pq11_financial_month AS
WITH revenue AS (
    SELECT month_start_date AS month,
        CASE WHEN count(*) FILTER(WHERE calculation_status<>'AVAILABLE')=0 THEN sum(value) END AS revenue
    FROM reporting_metrics.m16 GROUP BY 1
), components AS (
    SELECT month,
        CASE WHEN count(debit_positive) FILTER(WHERE account_type='EXPENSE')=
                       count(*) FILTER(WHERE account_type='EXPENSE')
             THEN sum(CASE WHEN account_type='EXPENSE' THEN debit_positive ELSE 0 END) END AS expenses,
        CASE WHEN count(debit_positive) FILTER(WHERE account_code='4900')=
                       count(*) FILTER(WHERE account_code='4900')
             THEN -sum(CASE WHEN account_code='4900' THEN debit_positive ELSE 0 END) END AS other_income
    FROM pq11_account_month GROUP BY 1
)
SELECT coalesce(r.month,c.month,p.month_start_date) AS month,r.revenue,c.other_income,c.expenses,
       p.value AS profit,m.value AS margin_pct,p.calculation_status AS profit_status,
       m.calculation_status AS margin_status
FROM revenue r FULL JOIN components c USING(month)
FULL JOIN reporting_metrics.m17 p ON p.month_start_date=coalesce(r.month,c.month)
LEFT JOIN reporting_metrics.m18 m ON m.month_start_date=coalesce(r.month,c.month,p.month_start_date);
