-- Privileged department x month. Ratio of components, never an average
-- of supplied employee rates. Retain source-quality warnings without repair.
WITH components AS (
    SELECT department_id,date_trunc('month',period_end_date)::DATE AS month_start_date,
           last_day(period_end_date) AS month_end,sum(present_days)+0.5*sum(half_days_unpaid) AS numerator,
           sum(scheduled_days) AS denominator,count(DISTINCT employee_id)::BIGINT AS contributor_count,
           count(*)::BIGINT AS source_rows,
           count(*) FILTER(WHERE _wh_reference_status IS DISTINCT FROM 'RESOLVED')::BIGINT AS source_warning_rows,
           count(*) FILTER(WHERE present_days IS NULL OR half_days_unpaid IS NULL OR scheduled_days IS NULL)::BIGINT AS missing_input_rows
    FROM dw.fact_attendance_monthly
    GROUP BY department_id,date_trunc('month',period_end_date),last_day(period_end_date)
)
SELECT department_id,month_start_date,month_end,
       CASE WHEN missing_input_rows>0 OR denominator=0 THEN NULL ELSE numerator/denominator END AS value,
       CASE WHEN missing_input_rows>0 THEN 'MISSING_INPUT'
            WHEN denominator=0 THEN 'ZERO_DENOMINATOR' ELSE 'AVAILABLE' END AS calculation_status,
       numerator,denominator,contributor_count,source_rows,source_warning_rows,missing_input_rows
FROM components
