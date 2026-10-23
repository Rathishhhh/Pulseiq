-- Counts supplied scoring events only. No complete operational coverage is asserted.
WITH events AS (
    SELECT *,count(*) OVER(PARTITION BY source_dataset,record_id,date_trunc('month',period),model_version,scored_at) AS event_rows
    FROM dw.fact_anomaly
), components AS (
    SELECT source_dataset,date_trunc('month',period)::DATE AS month_start_date,count(*) FILTER(WHERE flagged='Y')::BIGINT AS numerator,
        count(*)::BIGINT AS denominator,count(*)::BIGINT AS source_rows,
        count(*) FILTER(WHERE flagged IS NULL OR model_version IS NULL OR model_version='' OR scored_at IS NULL)::BIGINT AS missing_input_rows,
        count(*) FILTER(WHERE flagged NOT IN ('Y','N') OR event_rows>1)::BIGINT AS invalid_source_rows,
        string_agg(DISTINCT model_version,',' ORDER BY model_version) AS model_versions,
        count(DISTINCT (model_version,scored_at))::BIGINT AS scoring_runs
    FROM events GROUP BY source_dataset,date_trunc('month',period)
)
SELECT source_dataset,month_start_date,
    CASE WHEN missing_input_rows=0 AND invalid_source_rows=0 THEN 100.0*numerator/denominator END AS value,
    CASE WHEN missing_input_rows>0 THEN 'MISSING_INPUT' WHEN invalid_source_rows>0 THEN 'INVALID_SOURCE'
         ELSE 'AVAILABLE_PROVISIONAL' END AS calculation_status,
    numerator,denominator,source_rows,missing_input_rows,invalid_source_rows,model_versions,scoring_runs,
    'SUPPLIED_SCORED_RESULTS_ONLY_COVERAGE_UNVERIFIED'::VARCHAR AS population_basis
FROM components
