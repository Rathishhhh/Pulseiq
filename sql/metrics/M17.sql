-- Official net profit includes interest (4900); headings have no transactions.
SELECT CAST(l.posting_period||'-01' AS DATE) AS month_start_date,
       last_day(CAST(l.posting_period||'-01' AS DATE)) AS month_end,
       CASE WHEN count(l.signed_amount_debit_positive)<>count(*) THEN NULL
            ELSE -sum(l.signed_amount_debit_positive) END AS value,
       CASE WHEN count(l.signed_amount_debit_positive)<>count(*) THEN 'MISSING_INPUT' ELSE 'AVAILABLE' END AS calculation_status,
       count(*)::BIGINT AS source_rows
FROM dw.fact_ledger l JOIN dw.dim_account a ON a.account_code=l.account_code
WHERE regexp_full_match(l.account_code,'[45][0-9]{3}') AND a.is_group='N'
GROUP BY l.posting_period
