-- Accepted warehouse predictions only. Separate date/model cohorts; no named people.
-- Conflicting/repeated employee predictions block all affected cohorts; no latest-row repair.
WITH predictions AS (
    SELECT *,count(*) OVER(PARTITION BY employee_id,as_of_date,model_version) AS employee_predictions
    FROM dw.fact_attrition_risk
), components AS (
    SELECT department_id,as_of_date,model_version,
        count(DISTINCT employee_id) FILTER(WHERE risk_band='High')::BIGINT AS numerator,
        count(DISTINCT employee_id)::BIGINT AS denominator,count(*)::BIGINT AS source_rows,
        count(*) FILTER(WHERE risk_band IS NULL)::BIGINT AS missing_input_rows,
        count(*) FILTER(WHERE risk_band NOT IN ('High','Medium','Low') OR employee_predictions>1)::BIGINT AS invalid_source_rows
    FROM predictions GROUP BY department_id,as_of_date,model_version
)
SELECT department_id,as_of_date,model_version,
    CASE WHEN missing_input_rows=0 AND invalid_source_rows=0 AND denominator>0 THEN 100.0*numerator/denominator END AS value,
    CASE WHEN missing_input_rows>0 THEN 'MISSING_INPUT' WHEN invalid_source_rows>0 THEN 'INVALID_SOURCE'
         WHEN denominator=0 THEN 'ZERO_DENOMINATOR' ELSE 'AVAILABLE' END AS calculation_status,
    numerator,denominator,denominator AS contributor_count,source_rows,missing_input_rows,invalid_source_rows,
    CASE WHEN denominator<10 THEN 'BELOW_MINIMUM' ELSE 'MINIMUM_MET_PENDING_B5' END::VARCHAR AS privacy_status,
    'ACCEPTED_PREDICTIONS_ONLY'::VARCHAR AS population_basis
FROM components
