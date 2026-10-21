SELECT to_json(list_value(employee_id,run_id)) AS record_id,
       count(*)::BIGINT AS affected_rows
FROM i_fact_payroll GROUP BY employee_id,run_id HAVING count(*)>1
