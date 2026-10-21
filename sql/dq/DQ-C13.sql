WITH successful AS (
    SELECT max(finished_at) AS last_success FROM audit.pipeline_runs
    WHERE status IN ('SUCCESS','SUCCESS_WITH_WARNINGS') AND finished_at IS NOT NULL
)
SELECT 'latest_successful_etl' AS record_id,1::BIGINT AS affected_rows,last_success,evaluation_at
FROM successful,i_context
WHERE last_success IS NULL OR last_success<evaluation_at-INTERVAL '24 hours'
   OR last_success>evaluation_at
