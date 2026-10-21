SELECT a.attendance_fact_id AS record_id, 1::BIGINT AS affected_rows,
       a.employee_id,a.period_end_date,e.exit_date
FROM i_fact_attendance_monthly a JOIN i_dim_employee e USING(employee_id)
WHERE e.is_current='Y' AND e.exit_date IS NOT NULL
  AND a.period_end_date>last_day(e.exit_date)
