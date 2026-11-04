-- PQ-13 privileged analytical product. TEMP views preserve the signed database.
-- Aggregate all four feeds BEFORE joining. Key: (department_id, month).
CREATE OR REPLACE TEMP VIEW pq13_headcount AS
SELECT department_id, month_start_date AS month, headcount_start, headcount_end,
       (headcount_start+headcount_end)/2.0 AS average_headcount,
       hires, exits, transfers_in, transfers_out
FROM reporting.fact_headcount_monthly;

CREATE OR REPLACE TEMP VIEW pq13_payroll AS
SELECT department_id,date_trunc('month',period_end_date)::DATE AS month,
       count(*) AS payroll_rows,count(DISTINCT employee_id) AS paid_employees,
       CASE WHEN count(gross_pay)=count(*) THEN sum(gross_pay) END AS gross_pay,
       CASE WHEN count(employer_cost)=count(*) THEN sum(employer_cost) END AS employer_cost,
       CASE WHEN count(overtime_pay)=count(*) THEN sum(overtime_pay) END AS overtime_cost,
       CASE WHEN count(overtime_hours_paid)=count(*) THEN sum(overtime_hours_paid) END AS paid_overtime_hours,
       count(DISTINCT employee_id) FILTER(WHERE overtime_pay>0) AS overtime_contributors
FROM reporting.fact_payroll GROUP BY 1,2;

CREATE OR REPLACE TEMP VIEW pq13_attendance AS
SELECT department_id,date_trunc('month',period_end_date)::DATE AS month,
       count(*) AS attendance_rows,
       CASE WHEN count(overtime_hours)=count(*) THEN sum(overtime_hours) END AS overtime_hours,
       CASE WHEN count(scheduled_days)=count(*) THEN sum(scheduled_days) END AS scheduled_days,
       CASE WHEN count(present_days)=count(*) AND count(half_days_unpaid)=count(*)
            THEN sum(present_days)+0.5*sum(half_days_unpaid) END AS attendance_numerator
FROM reporting.fact_attendance_monthly GROUP BY 1,2;

-- Approved PQ-06 request-start attribution, including cross-month requests.
-- Do not add attendance.paid_leave_days: it overlaps this request population.
CREATE OR REPLACE TEMP VIEW pq13_leave AS
SELECT e.department_id,date_trunc('month',l.start_date)::DATE AS month,
       count(*) AS leave_requests,
       count(*) FILTER(WHERE l.status='Approved') AS approved_requests,
       count(*) FILTER(WHERE l.status='Approved' AND date_trunc('month',l.start_date)<>date_trunc('month',l.end_date)) AS cross_month_requests,
       CASE WHEN count(*) FILTER(WHERE l.status='Approved' AND l.days IS NULL)=0
            THEN coalesce(sum(l.days) FILTER(WHERE l.status='Approved'),0) END AS leave_days
FROM reporting.fact_leave l JOIN reporting.dim_employee e USING(employee_key)
GROUP BY 1,2;

CREATE OR REPLACE TEMP VIEW pq13_spine AS
SELECT department_id,month FROM pq13_headcount UNION
SELECT department_id,month FROM pq13_payroll UNION
SELECT department_id,month FROM pq13_attendance UNION
SELECT department_id,month FROM pq13_leave;

CREATE OR REPLACE TEMP VIEW pq13_department_month AS
WITH joined AS (
 SELECT s.*,d.department_name,h.* EXCLUDE(department_id,month),
        p.* EXCLUDE(department_id,month),a.* EXCLUDE(department_id,month),
        l.leave_requests,l.approved_requests,l.cross_month_requests,
        -- No request is zero only where the validated attendance feed establishes
        -- department-month coverage. Older headcount-only periods stay unknown.
        CASE WHEN l.department_id IS NOT NULL THEN l.leave_days
             WHEN a.department_id IS NOT NULL THEN 0 END AS leave_days,
        h.department_id IS NOT NULL AS has_headcount,
        p.department_id IS NOT NULL AS has_payroll,
        a.department_id IS NOT NULL AS has_attendance,
        l.department_id IS NOT NULL AS has_leave_requests
 FROM pq13_spine s LEFT JOIN reporting.dim_department d USING(department_id)
 LEFT JOIN pq13_headcount h USING(department_id,month)
 LEFT JOIN pq13_payroll p USING(department_id,month)
 LEFT JOIN pq13_attendance a USING(department_id,month)
 LEFT JOIN pq13_leave l USING(department_id,month)
)
SELECT *,employer_cost/nullif(paid_employees,0) AS cost_per_paid_employee,
       overtime_cost/nullif(paid_employees,0) AS overtime_cost_per_paid_employee,
       overtime_hours/nullif(headcount_end,0) AS overtime_hours_per_head,
       leave_days/nullif(headcount_end,0) AS leave_days_per_head,
       100.0*exits/nullif(headcount_start,0) AS attrition_pct,
       attendance_numerator/nullif(scheduled_days,0) AS attendance_rate
FROM joined;
