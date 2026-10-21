-- NOT EXISTS is immune to SCD version fan-out.
SELECT f.table_name || ':' || f.record_id AS record_id, 1::BIGINT AS affected_rows,
       f.table_name, f.employee_id
FROM i_employee_facts f
WHERE NOT EXISTS (SELECT 1 FROM i_dim_employee e WHERE e.employee_id=f.employee_id)
