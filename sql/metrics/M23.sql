-- Supplied flags are evidence; compare them to the actual sprint-end condition.
WITH components AS (
    SELECT t.team_id,t.sprint_id,s.end_date AS sprint_end,
        count(DISTINCT task_id) FILTER(WHERE status='Done' AND completed_date<=s.end_date)::BIGINT AS numerator,
        count(DISTINCT task_id) FILTER(WHERE status='Done')::BIGINT AS denominator,
        count(*)::BIGINT AS source_rows,
        count(*) FILTER(WHERE status IS NULL OR due_date IS NULL OR
            (status='Done' AND (completed_date IS NULL OR started_date IS NULL OR created_date IS NULL
                OR completed_on_time IS NULL)))::BIGINT AS missing_input_rows,
        count(*) FILTER(WHERE status NOT IN ('Done','In Progress','Blocked','To Do','Cancelled') OR due_date<>s.end_date OR
            (status='Done' AND (completed_on_time NOT IN ('Y','N') OR
                (completed_date IS NOT NULL AND completed_on_time<>CASE WHEN completed_date<=s.end_date THEN 'Y' ELSE 'N' END) OR
                completed_date<started_date OR started_date<created_date OR completed_date<created_date)))::BIGINT AS invalid_source_rows
    FROM dw.fact_task t JOIN dw.dim_sprint s USING(sprint_id) GROUP BY t.team_id,t.sprint_id,s.end_date
)
SELECT team_id,sprint_id,sprint_end,
    CASE WHEN missing_input_rows=0 AND invalid_source_rows=0 AND denominator>0 THEN 100.0*numerator/denominator END AS value,
    CASE WHEN missing_input_rows>0 THEN 'MISSING_INPUT' WHEN invalid_source_rows>0 THEN 'INVALID_SOURCE'
         WHEN denominator=0 THEN 'ZERO_DENOMINATOR' ELSE 'AVAILABLE_PROVISIONAL' END AS calculation_status,
    numerator,denominator,denominator AS contributor_count,source_rows,missing_input_rows,invalid_source_rows,
    CASE WHEN denominator<5 THEN 'BELOW_MINIMUM' ELSE 'MINIMUM_MET_PENDING_B5' END::VARCHAR AS privacy_status,
    'SAMPLE_TASK_FEED'::VARCHAR AS population_basis
FROM components
