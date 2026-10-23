-- Preserve exact components. Ending headcount is not this denominator.
SELECT department_id,month_start_date,last_day(month_start_date) AS month_end,
       CASE WHEN exits IS NULL OR headcount_start IS NULL OR headcount_start=0 THEN NULL
            ELSE 100.0*exits/headcount_start END AS value,
       CASE WHEN exits IS NULL OR headcount_start IS NULL THEN 'MISSING_INPUT'
            WHEN headcount_start=0 THEN 'ZERO_DENOMINATOR'
            ELSE 'AVAILABLE' END AS calculation_status,
       exits AS numerator,headcount_start AS denominator
FROM dw.fact_headcount_monthly
