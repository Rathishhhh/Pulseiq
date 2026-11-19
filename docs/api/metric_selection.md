# Metrics selected

The API includes four requested measures and one safe substitute. The API reads only the approved company aggregates in `public_data/`, which is the same snapshot the public Streamlit app reads. It does not open the private DuckDB reporting generation.

| Metric | ID | Why I included it | Published grain and owner |
| --- | --- | --- | --- |
| Headcount | M01 | The API uses it as the basic workforce size measure. | Company x month end; HR Analytics |
| Exits | M03 | The API uses it as the safe substitute for attrition rate. The published company M04 rate only has nonzero observations with group size 5, below the Task 18 rate minimum of 10. | Company x month; HR Analytics |
| Attendance rate | M13 | The API uses it as a workforce behavior measure, with the governed half-day rule. | Company x month; HR Analytics |
| Employer payroll cost | M09 | The API uses the already-published company payroll aggregate to cover money without releasing employee rows. | Company x month; Finance |
| Operating margin | M18 | The API uses this as the safe substitute for budget variance. It is a published company-level finance measure and does not require rebuilding totals from department rows. | Company x month; Finance |

The requested budget variance could not be safely exposed at company level. The approved budget page contains department rows and no company row. Summing those rows here would recreate a total across a privacy-filtered publication, so I did not do it. I kept the requested sign rule, actual minus budget (positive means overspend), in the acceptance notes as an unserved candidate, not as an API metric.

The dictionary defines M01 as month-end active employees, M03 as exits by event month, M09 as employer cost, M13 as attendance ratio, and M18 as net profit divided by revenue. M09 employee-level rows are not returned. The hosted API returns only company aggregates from the approved publication. A missing period returns an error rather than zero.

M04 was not returned because the only nonzero company observations in the published snapshot have group size 5, while the Task 18 policy requires 10 for attrition rates. M03 was used instead. Company budget variance was not returned because the snapshot has no company variance row; I used M18 instead.
