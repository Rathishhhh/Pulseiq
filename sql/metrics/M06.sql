-- Voluntary exits are supplied source counts; no employee exit reason is inferred.
WITH windows AS (
    SELECT department_id,month_start_date,
           count(*) OVER w AS window_months,
           count(voluntary_exits) OVER w AS numerator_months,
           count(headcount_end) OVER w AS denominator_months,
           sum(voluntary_exits) OVER w AS numerator,
           sum(headcount_end) OVER w AS denominator_total
    FROM dw.fact_headcount_monthly
    WINDOW w AS (PARTITION BY department_id ORDER BY month_start_date
                 RANGE BETWEEN INTERVAL '11 months' PRECEDING AND CURRENT ROW)
)
SELECT department_id,month_start_date,last_day(month_start_date) AS month_end,
       CASE WHEN window_months<>12 OR numerator_months<>12 OR denominator_months<>12
                 OR denominator_total=0 THEN NULL
            ELSE 1200.0*numerator/denominator_total END AS value,
       CASE WHEN window_months<>12 THEN 'INCOMPLETE_WINDOW'
            WHEN numerator_months<>12 OR denominator_months<>12 THEN 'MISSING_INPUT'
            WHEN denominator_total=0 THEN 'ZERO_DENOMINATOR'
            ELSE 'AVAILABLE' END AS calculation_status,
       numerator,denominator_total,12::BIGINT AS denominator_periods,window_months
FROM windows
