-- Official account x posting month. Credits are negative in the source.
SELECT l.account_code,CAST(l.posting_period||'-01' AS DATE) AS month_start_date,
       last_day(CAST(l.posting_period||'-01' AS DATE)) AS month_end,
       CASE WHEN count(l.signed_amount_debit_positive)<>count(*) THEN NULL
            ELSE -sum(l.signed_amount_debit_positive) END AS value,
       CASE WHEN count(l.signed_amount_debit_positive)<>count(*) THEN 'MISSING_INPUT' ELSE 'AVAILABLE' END AS calculation_status,
       count(*)::BIGINT AS source_rows
FROM dw.fact_ledger l JOIN dw.dim_account a ON a.account_code=l.account_code
WHERE l.account_code IN ('4001','4002','4003','4004') AND a.is_group='N'
GROUP BY l.account_code,l.posting_period
