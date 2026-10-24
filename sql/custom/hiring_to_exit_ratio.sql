-- Custom Phase 1 mini-challenge metric; not one of the 28 official metrics.
-- Department/month inputs come exclusively from governed M02/M03. M01 supplies
-- the expected scope so missing movement rows cannot silently become zero.
-- For wider scopes divide SUM(total_hires) by SUM(total_exits), never AVG(value).
WITH scope AS (
    SELECT department_id,month_start_date FROM reporting_metrics.m01
    UNION SELECT department_id,month_start_date FROM reporting_metrics.m02
    UNION SELECT department_id,month_start_date FROM reporting_metrics.m03
), inputs AS (
    SELECT s.department_id,s.month_start_date,
           h.value AS total_hires,e.value AS total_exits,
           CASE WHEN h.value IS NULL OR e.value IS NULL OR h.value<0 OR e.value<0
                  OR h.calculation_status IS DISTINCT FROM 'AVAILABLE'
                  OR e.calculation_status IS DISTINCT FROM 'AVAILABLE'
                THEN 'MISSING_INPUT'
                WHEN e.value=0 THEN 'ZERO_EXITS' ELSE 'AVAILABLE' END AS calculation_status
    FROM scope s
    LEFT JOIN reporting_metrics.m02 h USING(department_id,month_start_date)
    LEFT JOIN reporting_metrics.m03 e USING(department_id,month_start_date)
)
SELECT *,CASE WHEN calculation_status='AVAILABLE'
              THEN total_hires::DOUBLE/nullif(total_exits,0) END AS value
FROM inputs
