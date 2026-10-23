-- Select the department effective on the hire event, not the current version.
-- Distinct identity prevents historical versions from becoming extra hires.
SELECT h.department_id,h.month_start_date,last_day(h.month_start_date) AS month_end,
       count(DISTINCT e.employee_id)::BIGINT AS value,
       'AVAILABLE'::VARCHAR AS calculation_status
FROM dw.fact_headcount_monthly h
LEFT JOIN dw.dim_employee e ON e.department_id=h.department_id
 AND e.hire_date BETWEEN h.month_start_date AND last_day(h.month_start_date)
 AND e.hire_date BETWEEN e.valid_from AND e.valid_to
GROUP BY h.department_id,h.month_start_date
