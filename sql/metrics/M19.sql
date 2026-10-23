-- Dictionary caveat selects LEDGER payroll accounts, retaining M09 comparison.
-- Three independent monthly aggregates prevent payroll/ledger line fan-out.
WITH revenue AS (
    SELECT month_start_date,CASE WHEN count(*) FILTER(WHERE calculation_status<>'AVAILABLE')=0
           THEN sum(value) END AS amount,
           count(*) FILTER(WHERE calculation_status<>'AVAILABLE') AS unavailable
    FROM metrics.m16 GROUP BY month_start_date
), ledger_payroll AS (
    SELECT CAST(posting_period||'-01' AS DATE) AS month_start_date,
           CASE WHEN count(signed_amount_debit_positive)=count(*)
                THEN sum(signed_amount_debit_positive) END AS amount,
           count(*)-count(signed_amount_debit_positive) AS missing
    FROM dw.fact_ledger WHERE account_code IN ('5001','5002','5003','5004','5005') GROUP BY 1
), recorded_payroll AS (
    SELECT month_start_date,CASE WHEN count(*) FILTER(WHERE calculation_status<>'AVAILABLE')=0
           THEN sum(value) END AS amount,
           count(*) FILTER(WHERE calculation_status<>'AVAILABLE') AS unavailable,
           sum(business_duplicate_rows)::BIGINT AS business_duplicate_rows,
           sum(unattributed_rows)::BIGINT AS unattributed_rows
    FROM metrics.m09 GROUP BY month_start_date
), components AS (
    SELECT coalesce(l.month_start_date,r.month_start_date,p.month_start_date) AS month_start_date,
           l.amount AS numerator,r.amount AS denominator,p.amount AS recorded_payroll_numerator,
           l.missing,r.unavailable AS revenue_unavailable,p.unavailable AS payroll_unavailable,
           p.business_duplicate_rows,p.unattributed_rows
    FROM ledger_payroll l FULL OUTER JOIN revenue r USING(month_start_date)
    FULL OUTER JOIN recorded_payroll p USING(month_start_date)
)
SELECT month_start_date,last_day(month_start_date) AS month_end,
       CASE WHEN missing=0 AND revenue_unavailable=0 AND denominator<>0
            THEN 100.0*numerator/denominator END AS value,
       CASE WHEN missing IS NULL OR revenue_unavailable IS NULL THEN 'MISSING_PERIOD'
            WHEN missing>0 OR revenue_unavailable>0 THEN 'MISSING_INPUT'
            WHEN denominator=0 THEN 'ZERO_DENOMINATOR' ELSE 'AVAILABLE' END AS calculation_status,
       numerator,denominator,recorded_payroll_numerator,
       CASE WHEN payroll_unavailable=0 AND revenue_unavailable=0 AND denominator<>0
            THEN 100.0*recorded_payroll_numerator/denominator END AS recorded_payroll_candidate,
       CASE WHEN payroll_unavailable IS NULL OR revenue_unavailable IS NULL THEN 'MISSING_PERIOD'
            WHEN payroll_unavailable>0 OR revenue_unavailable>0 THEN 'MISSING_INPUT'
            WHEN denominator=0 THEN 'ZERO_DENOMINATOR' ELSE 'AVAILABLE_INTERNAL_CANDIDATE' END AS candidate_status,
       CASE WHEN payroll_unavailable=0 AND missing=0 THEN recorded_payroll_numerator-numerator END AS payroll_minus_ledger,
       business_duplicate_rows,unattributed_rows,
       'LEDGER_5001_5005_PER_DICTIONARY_CAVEAT'::VARCHAR AS numerator_basis
FROM components
