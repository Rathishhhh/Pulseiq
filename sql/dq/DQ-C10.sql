SELECT leave_request_id AS record_id,1::BIGINT AS affected_rows,start_date,end_date
FROM i_fact_leave WHERE end_date<start_date
