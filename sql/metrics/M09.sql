-- Privileged employee x month. All recorded items remain, including orphans
-- and business duplicates; components explicitly reconcile attribution cohorts.
WITH items AS (
    SELECT employee_id,period_end_date,employer_cost,_wh_employee_attribution_status,
           _wh_attributed_employee_id,_wh_reference_status,
           count(*) OVER (PARTITION BY employee_id,run_id) AS business_rows
    FROM dw.payroll_all_recorded
)
SELECT employee_id,date_trunc('month',period_end_date)::DATE AS month_start_date,
       last_day(period_end_date) AS month_end,
       CASE WHEN count(employer_cost)<>count(*) THEN NULL ELSE sum(employer_cost) END AS value,
       CASE WHEN count(employer_cost)<>count(*) THEN 'MISSING_INPUT' ELSE 'AVAILABLE' END AS calculation_status,
       CASE WHEN count(*) FILTER(WHERE _wh_employee_attribution_status='VERIFIED_EMPLOYEE_REFERENCE'
                                      AND employer_cost IS NULL)>0 THEN NULL
            ELSE sum(CASE WHEN _wh_employee_attribution_status='VERIFIED_EMPLOYEE_REFERENCE'
                          THEN employer_cost ELSE 0 END) END AS attributed_value,
       CASE WHEN count(*) FILTER(WHERE _wh_employee_attribution_status<>'VERIFIED_EMPLOYEE_REFERENCE'
                                      AND employer_cost IS NULL)>0 THEN NULL
            ELSE sum(CASE WHEN _wh_employee_attribution_status<>'VERIFIED_EMPLOYEE_REFERENCE'
                          THEN employer_cost ELSE 0 END) END AS unattributed_value,
       count(DISTINCT _wh_attributed_employee_id)::BIGINT AS contributor_count,
       count(*)::BIGINT AS source_rows,
       count(*) FILTER(WHERE business_rows>1)::BIGINT AS business_duplicate_rows,
       count(*) FILTER(WHERE _wh_reference_status IS DISTINCT FROM 'RESOLVED')::BIGINT AS source_warning_rows,
       count(*) FILTER(WHERE _wh_employee_attribution_status<>'VERIFIED_EMPLOYEE_REFERENCE')::BIGINT AS unattributed_rows,
       'ALL_RECORDED'::VARCHAR AS population_basis
FROM items
GROUP BY employee_id,date_trunc('month',period_end_date),last_day(period_end_date)
