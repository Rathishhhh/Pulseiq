SELECT 'prediction:' || prediction_id AS record_id,1::BIGINT AS affected_rows,
       'PREDICTION_DATE' AS reason,cast(as_of_date AS VARCHAR) AS observed
FROM i_fact_attrition_risk,i_context
WHERE as_of_date<batch_date-7 OR as_of_date>batch_date
UNION ALL
SELECT 'anomaly:' || result_id,1::BIGINT,'SCORING_TIME',cast(scored_at AS VARCHAR)
FROM i_fact_anomaly,i_context
WHERE scored_at<load_at-INTERVAL '24 hours' OR scored_at>load_at
