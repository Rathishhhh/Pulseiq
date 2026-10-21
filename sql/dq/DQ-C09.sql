SELECT task_id AS record_id,1::BIGINT AS affected_rows,status,started_date,completed_date
FROM i_fact_task WHERE completed_date<started_date OR (status='Done' AND completed_date IS NULL)
