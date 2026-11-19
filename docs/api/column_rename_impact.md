# Raw column rename impact

The lineage traces each API metric from the tracked CSV headings through the ETL, DuckDB metric SQL, published aggregate and Streamlit page. A renamed source column first invalidates the ETL/schema load or changes a required dependency. The later warehouse metric and its dashboard output then cannot be treated as current.

| Raw feed column | First affected step | Warehouse table | API metric | Dashboard page |
| --- | --- | --- | --- | --- |
| `fact_headcount_monthly.csv:month_start_date` | ETL field validation and month scaffold | `dw.fact_headcount_monthly` | M01, M03 | Workforce, attrition |
| `fact_headcount_monthly.csv:department_id` | ETL field validation and joins | `dw.fact_headcount_monthly` | M01, M03 | Workforce, attrition |
| `dim_employee.csv:employee_id` | ETL field validation and distinct employee join | `dw.dim_employee` | M01, M03 | Workforce, attrition |
| `dim_employee.csv:hire_date` | ETL field validation and active population predicate | `dw.dim_employee` | M01 | Workforce |
| `dim_employee.csv:exit_date` | ETL field validation and active/event-month predicates | `dw.dim_employee` | M01, M03 | Workforce, attrition |
| `dim_employee.csv:valid_from` or `valid_to` | ETL field validation and SCD effective-date join | `dw.dim_employee` | M01, M03 | Workforce, attrition |
| `fact_payroll.csv:period_end_date` | ETL field validation and monthly partition | `dw.payroll_all_recorded` | M09 | Payroll |
| `fact_payroll.csv:employer_cost` | ETL field validation, payroll view and approved export | `dw.payroll_all_recorded` | M09 | Payroll |
| `fact_payroll.csv:gross_pay`, `pf_employer`, or `esi_employer` | ETL field validation and cost reconciliation | `dw.payroll_all_recorded` | M09 | Payroll |
| `fact_attendance_monthly.csv:period_end_date` | ETL field validation and month grouping | `dw.fact_attendance_monthly` | M13 | Attendance |
| `fact_attendance_monthly.csv:present_days`, `half_days_unpaid`, or `scheduled_days` | ETL field validation and M13 numerator/denominator | `dw.fact_attendance_monthly` | M13 | Attendance |
| `fact_ledger.csv:account_code`, `posting_period`, or `signed_amount_debit_positive` | ETL field validation and revenue/net-profit calculation | `dw.fact_ledger` -> `metrics.m16` / `metrics.m17` | M18 | Profit and loss |
| `dim_account.csv:account_code` or `is_group` | ETL validation and account classification | `dw.dim_account` -> `metrics.m16` / `metrics.m17` | M18 | Profit and loss |

The company budget variance API metric also depends on `fact_payroll.csv:period_end_date` and `employer_cost`, plus `budget_payroll_dept_month.csv:department_id`, `month` and `budget_payroll_cost`. Its published total uses the authorized M09 payroll and PQ-10 budget service. The company aggregate does not add department rows to the API.
