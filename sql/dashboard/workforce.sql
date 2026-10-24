-- PQ-05 synthetic-only projection. Official M01-M03 definitions are unchanged.
-- Keep their month-end and event-effective SCD predicates exactly aligned.
CREATE VIEW metrics.pq05_members AS
WITH observations AS (
 SELECT h.month_start_date, e.*, 1 AS active, 0 AS hired, 0 AS exited
 FROM dw.fact_headcount_monthly h JOIN dw.dim_employee e
 ON e.department_id=h.department_id
 AND last_day(h.month_start_date) BETWEEN e.valid_from AND e.valid_to
 AND e.hire_date<=last_day(h.month_start_date)
 AND (e.exit_date IS NULL OR e.exit_date>last_day(h.month_start_date))
 UNION ALL
 SELECT h.month_start_date, e.*, 0, 1, 0
 FROM dw.fact_headcount_monthly h JOIN dw.dim_employee e
 ON e.department_id=h.department_id
 AND e.hire_date BETWEEN h.month_start_date AND last_day(h.month_start_date)
 AND e.hire_date BETWEEN e.valid_from AND e.valid_to
 UNION ALL
 SELECT h.month_start_date, e.*, 0, 0, 1
 FROM dw.fact_headcount_monthly h JOIN dw.dim_employee e
 ON e.department_id=h.department_id
 AND e.exit_date BETWEEN h.month_start_date AND last_day(h.month_start_date)
 AND e.exit_date BETWEEN e.valid_from AND e.valid_to
)
SELECT o.employee_id, o.month_start_date, o.department_id,
 d.department_name, l.city_tier AS location_tier, o.work_mode,
 'Level ' || o.job_level::VARCHAR AS employee_level,
 max(o.active)::BIGINT AS active, max(o.hired)::BIGINT AS hired,
 max(o.exited)::BIGINT AS exited
FROM observations o
LEFT JOIN dw.dim_department d USING(department_id)
LEFT JOIN dw.dim_location l USING(work_location)
GROUP BY ALL;

CREATE VIEW metrics.pq05_mix AS
SELECT month_start_date, department_id, department_name, location_tier,
 work_mode, employee_level, sum(active)::BIGINT AS value
FROM metrics.pq05_members GROUP BY ALL;
