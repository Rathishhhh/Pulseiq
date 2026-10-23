-- Attribute exits at their event date; later/current versions cannot move them.
SELECT h.department_id,h.month_start_date,last_day(h.month_start_date) AS month_end,
       count(DISTINCT e.employee_id)::BIGINT AS value,
       'AVAILABLE'::VARCHAR AS calculation_status
FROM dw.fact_headcount_monthly h
LEFT JOIN dw.dim_employee e ON e.department_id=h.department_id
 AND e.exit_date BETWEEN h.month_start_date AND last_day(h.month_start_date)
 AND e.exit_date BETWEEN e.valid_from AND e.valid_to
GROUP BY h.department_id,h.month_start_date
