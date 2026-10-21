-- Inclusive intervals; surrogate-key ordering removes symmetric pairs only.
SELECT to_json(list_value(cast(a.employee_key AS VARCHAR),cast(b.employee_key AS VARCHAR))) AS record_id,
       2::BIGINT AS affected_rows,a.employee_id,a.valid_from,a.valid_to,
       b.valid_from AS other_from,b.valid_to AS other_to
FROM i_dim_employee a JOIN i_dim_employee b ON a.employee_id=b.employee_id
 AND a.employee_key<b.employee_key
 AND a.valid_from<=b.valid_to AND b.valid_from<=a.valid_to
