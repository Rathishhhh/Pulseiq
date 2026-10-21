-- LOP includes unpaid absence/leave and half-days; compare employee-month totals.
-- Duplicate monthly input is a violation, not an excuse to sum duplicate payroll.
WITH a AS (
    SELECT employee_id,date_trunc('month',period_end_date) AS month,
           sum(unpaid_absence_days+0.5*half_days_unpaid) AS expected_lop,
           count(*) AS attendance_rows
    FROM i_fact_attendance_monthly GROUP BY 1,2
), p AS (
    SELECT employee_id,date_trunc('month',period_end_date) AS month,
           sum(lop_days) AS actual_lop,count(*) AS payroll_rows
    FROM i_fact_payroll GROUP BY 1,2
)
SELECT to_json(list_value(a.employee_id,cast(a.month AS VARCHAR))) AS record_id,
       (attendance_rows+coalesce(payroll_rows,0))::BIGINT AS affected_rows,
       expected_lop,actual_lop,attendance_rows,payroll_rows,
       CASE WHEN payroll_rows IS NULL THEN 'MISSING_PAYROLL'
            WHEN payroll_rows<>1 OR attendance_rows<>1 THEN 'AMBIGUOUS_MONTH'
            ELSE 'LOP_MISMATCH' END AS reason
FROM a LEFT JOIN p USING(employee_id,month)
WHERE expected_lop>0 AND (payroll_rows IS NULL OR payroll_rows<>1 OR attendance_rows<>1
                         OR abs(expected_lop-actual_lop)>0.5)
