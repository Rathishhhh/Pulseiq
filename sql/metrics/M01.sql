-- Official active-at-month-end predicate; supplied SCD boundaries are inclusive.
-- The headcount fact supplies the reporting scaffold, not employee contributors.
SELECT h.department_id, h.month_start_date, last_day(h.month_start_date) AS month_end,
       count(DISTINCT e.employee_id)::BIGINT AS value,
       'AVAILABLE'::VARCHAR AS calculation_status
FROM dw.fact_headcount_monthly h
LEFT JOIN dw.dim_employee e ON e.department_id=h.department_id
 AND last_day(h.month_start_date) BETWEEN e.valid_from AND e.valid_to
 AND e.hire_date<=last_day(h.month_start_date)
 AND (e.exit_date IS NULL OR e.exit_date>last_day(h.month_start_date))
GROUP BY h.department_id,h.month_start_date
