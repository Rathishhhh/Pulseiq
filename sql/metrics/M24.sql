-- Team estimation units; never an individual performance or cross-team ranking.
WITH components AS (
    SELECT t.team_id,t.sprint_id,s.end_date AS sprint_end,
        coalesce(sum(story_points) FILTER(WHERE status='Done'),0) AS numerator,
        count(DISTINCT task_id) FILTER(WHERE status='Done')::BIGINT AS denominator,
        count(*)::BIGINT AS source_rows,
        count(*) FILTER(WHERE status IS NULL OR (status='Done' AND story_points IS NULL))::BIGINT AS missing_input_rows,
        count(*) FILTER(WHERE status NOT IN ('Done','In Progress','Blocked','To Do','Cancelled')
            OR (status='Done' AND story_points<0))::BIGINT AS invalid_source_rows
    FROM dw.fact_task t JOIN dw.dim_sprint s USING(sprint_id) GROUP BY t.team_id,t.sprint_id,s.end_date
)
SELECT team_id,sprint_id,sprint_end,
    CASE WHEN missing_input_rows=0 AND invalid_source_rows=0 THEN numerator END AS value,
    CASE WHEN missing_input_rows>0 THEN 'MISSING_INPUT' WHEN invalid_source_rows>0 THEN 'INVALID_SOURCE'
         ELSE 'AVAILABLE_PROVISIONAL' END AS calculation_status,
    numerator,denominator,denominator AS contributor_count,source_rows,missing_input_rows,invalid_source_rows,
    'NOT_APPLICABLE_RESTRICTED_INTERNAL'::VARCHAR AS privacy_status,'SAMPLE_TASK_FEED'::VARCHAR AS population_basis
FROM components
