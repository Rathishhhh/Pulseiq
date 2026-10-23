-- Monthly rollup before division. Official numerator is NET profit.
WITH revenue AS (
    SELECT month_start_date,CASE WHEN count(*) FILTER(WHERE calculation_status<>'AVAILABLE')=0
           THEN sum(value) END AS amount,
           count(*) FILTER(WHERE calculation_status<>'AVAILABLE') AS unavailable
    FROM metrics.m16 GROUP BY month_start_date
), components AS (
    SELECT coalesce(p.month_start_date,r.month_start_date) AS month_start_date,
           p.value AS numerator,r.amount AS denominator,
           p.calculation_status AS profit_status,r.unavailable
    FROM metrics.m17 p FULL OUTER JOIN revenue r USING(month_start_date)
)
SELECT month_start_date,last_day(month_start_date) AS month_end,
       CASE WHEN profit_status='AVAILABLE' AND unavailable=0 AND denominator<>0
            THEN 100.0*numerator/denominator END AS value,
       CASE WHEN profit_status IS NULL OR unavailable IS NULL THEN 'MISSING_PERIOD'
            WHEN profit_status<>'AVAILABLE' OR unavailable>0 THEN 'MISSING_INPUT'
            WHEN denominator=0 THEN 'ZERO_DENOMINATOR' ELSE 'AVAILABLE' END AS calculation_status,
       numerator,denominator
FROM components
