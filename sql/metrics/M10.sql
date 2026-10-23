-- Privileged department x month; verified historical payroll attribution.
-- Full eligible employer cost/gross denominator; no overtime/positive-pay filter.
WITH items AS (
    SELECT _wh_attributed_department_id AS department_id,_wh_attributed_employee_id,
           _wh_employee_attribution_status,period_end_date,employer_cost,gross_pay,_wh_reference_status,
           count(*) OVER (PARTITION BY employee_id,run_id) AS business_rows
    FROM dw.payroll_all_recorded
), components AS (
    SELECT department_id,date_trunc('month',period_end_date)::DATE AS month_start_date,
           last_day(period_end_date) AS month_end,sum(employer_cost) AS numerator,
           count(DISTINCT _wh_attributed_employee_id) AS denominator,
           count(DISTINCT _wh_attributed_employee_id)::BIGINT AS contributor_count,
           count(*)::BIGINT AS source_rows,
           count(*) FILTER(WHERE business_rows>1)::BIGINT AS business_duplicate_rows,
           count(*) FILTER(WHERE _wh_reference_status IS DISTINCT FROM 'RESOLVED')::BIGINT AS source_warning_rows,
           count(*) FILTER(WHERE employer_cost IS NULL)::BIGINT AS missing_input_rows,
           count(DISTINCT _wh_attributed_employee_id) FILTER(WHERE gross_pay=0)::BIGINT AS zero_gross_pay_contributors
    FROM items WHERE _wh_employee_attribution_status='VERIFIED_EMPLOYEE_REFERENCE' GROUP BY department_id,date_trunc('month',period_end_date),last_day(period_end_date)
)
SELECT department_id,month_start_date,month_end,
       CASE WHEN missing_input_rows>0 OR denominator=0 THEN NULL
            ELSE 1.0*numerator/denominator END AS value,
       CASE WHEN missing_input_rows>0 THEN 'MISSING_INPUT'
            WHEN denominator=0 THEN 'ZERO_DENOMINATOR' ELSE 'AVAILABLE' END AS calculation_status,
       numerator,denominator,contributor_count,source_rows,business_duplicate_rows,source_warning_rows,
       missing_input_rows,zero_gross_pay_contributors,
       'LITERAL_PAYROLL_IDENTITIES_INCLUDING_ZERO_PAY_UNAPPROVED'::VARCHAR AS cohort_policy
FROM components
