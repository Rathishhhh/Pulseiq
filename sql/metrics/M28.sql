-- Internal evaluation scope: department headcount; separate model/training vintages.
-- Mean point errors over observed forecast months in a trailing 12-calendar-month window.
-- Every forecast in that window needs a valid out-of-sample actual; no missing-pair drop.
WITH forecasts AS (
    SELECT department_id,forecast_month AS month_start_date,model_version,trained_through,
        count(*)::BIGINT AS source_rows,min(forecast_value) AS forecast,
        count(*) FILTER(WHERE forecast_value IS NULL)::BIGINT AS missing_input_rows,
        count(*) FILTER(WHERE forecast_value<0)::BIGINT AS negative_forecasts
    FROM dw.fact_forecast WHERE metric='headcount_end' AND department_id<>'ALL'
    GROUP BY department_id,forecast_month,model_version,trained_through
), pairs AS (
    SELECT f.*,h.headcount_end AS actual,
        CASE WHEN h.month_start_date IS NULL OR h.headcount_end IS NULL THEN 1 ELSE 0 END::BIGINT AS missing_actual,
        CASE WHEN h.headcount_end=0 THEN 1 ELSE 0 END::BIGINT AS zero_actual,
        CASE WHEN source_rows>1 OR negative_forecasts>0 OR h.headcount_end<0
             OR NOT regexp_full_match(trained_through,'[0-9]{4}-(0[1-9]|1[0-2])')
             OR try_cast(trained_through||'-01' AS DATE) IS NULL
             OR try_cast(trained_through||'-01' AS DATE)>=f.month_start_date THEN 1 ELSE 0 END::BIGINT AS invalid_source,
        CASE WHEN source_rows=1 AND missing_input_rows=0 AND negative_forecasts=0 AND h.headcount_end>0
             THEN abs(h.headcount_end-forecast)/h.headcount_end END AS point_error
    FROM forecasts f LEFT JOIN dw.fact_headcount_monthly h USING(department_id,month_start_date)
), windows AS (
    SELECT *,sum(point_error) OVER w AS numerator,count(*) OVER w AS denominator,
        sum(missing_input_rows) OVER w AS missing_window_inputs,sum(invalid_source) OVER w AS invalid_window_rows,
        sum(missing_actual) OVER w AS missing_actual_months,sum(zero_actual) OVER w AS zero_actual_months
    FROM pairs WINDOW w AS (PARTITION BY department_id,model_version,trained_through ORDER BY month_start_date
        RANGE BETWEEN INTERVAL '11 months' PRECEDING AND CURRENT ROW)
)
SELECT department_id,month_start_date,model_version,trained_through,
    CASE WHEN missing_window_inputs=0 AND invalid_window_rows=0 AND missing_actual_months=0 AND zero_actual_months=0
         THEN 100.0*numerator/denominator END AS value,
    CASE WHEN invalid_window_rows>0 THEN 'INVALID_SOURCE' WHEN missing_window_inputs>0 THEN 'MISSING_INPUT'
         WHEN missing_actual_months>0 THEN 'MISSING_ACTUAL' WHEN zero_actual_months>0 THEN 'ZERO_DENOMINATOR'
         ELSE 'AVAILABLE_PROVISIONAL' END AS calculation_status,
    numerator,denominator,actual,forecast,100.0*point_error AS point_absolute_percentage_error,
    (month_start_date-INTERVAL '11 months')::DATE AS window_start,month_start_date AS window_end,
    denominator AS forecast_months,source_rows,missing_window_inputs::BIGINT AS missing_input_rows,
    invalid_window_rows::BIGINT AS invalid_source_rows,missing_actual_months::BIGINT AS missing_actual_months,
    zero_actual_months::BIGINT AS zero_actual_months,
    'OBSERVED_FORECAST_MONTHS_TRAILING_12M_SAME_MODEL_AND_TRAINING_VINTAGE_PENDING_APPROVAL'::VARCHAR AS evaluation_policy
FROM windows
