-- All recorded payroll, including unattributed rows; never an employee inner join.
WITH p AS (
    SELECT strftime(period_end_date, '%Y-%m') AS month,
           sum(employer_cost) AS payroll_cost, count(*) AS payroll_rows
    FROM i_fact_payroll GROUP BY 1
), l AS (
    SELECT posting_period AS month, sum(debit-credit) AS ledger_expense,
           count(*) AS ledger_rows
    FROM i_fact_ledger WHERE account_code IN ('5001','5002','5003','5004','5005')
    GROUP BY 1
)
SELECT coalesce(p.month,l.month) AS record_id,
       (coalesce(payroll_rows,0)+coalesce(ledger_rows,0))::BIGINT AS affected_rows,
       payroll_cost, ledger_expense, payroll_cost-ledger_expense AS difference,
       payroll_rows, ledger_rows
FROM p FULL OUTER JOIN l USING(month)
WHERE p.month IS NULL OR l.month IS NULL OR abs(payroll_cost-ledger_expense)>0.01
