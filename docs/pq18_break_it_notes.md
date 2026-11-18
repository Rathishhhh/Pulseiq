# Task 18 KPI explorer break-it notes

## Automated adversarial checks

The test names below are from `pytest --collect-only` for `tests/test_public_explorer.py`. The available record does not contain the first failing run or a code-change history for the build. Historical first failures and fixes are therefore marked NOT VERIFIED rather than reconstructed.

| Attempt | What I tried | What happened first | Fix | Test name | Result |
| --- | --- | --- | --- | --- | --- |
| Group sizes 0, 1, 2, and missing | Pass each size to the row privacy gate | No leak found in the current test; first build result: NOT VERIFIED | `row_is_hidden` hides missing and below-minimum sizes; no change made in this documentation task | `test_small_and_missing_groups_are_hidden[0]`, `[1]`, `[2]`, `[None]` | PASS |
| Large value on a tiny group | Split one below-minimum row and one safe row | No leak found in the current test; first build result: NOT VERIFIED | `split_safe_rows` keeps the tiny row out of visible rows; no change made in this documentation task | `test_hidden_values_never_enter_visible_rows` | PASS |
| Manager department row through a team-metric policy | Apply the MANAGER filter for `TEAM_VELOCITY` to department and team rows from more than one department | The current test expects the assigned Engineering department row and its mapped team to pass, while Sales rows are excluded. The initial leak trace is NOT VERIFIED. | The current display path selects metric source rows with `metric_rows`; `TEAM_VELOCITY` is sourced at Team dimension, and the productivity department view does not render a department total. The historical fix is NOT VERIFIED; the policy unit test itself permits the assigned department row. | `test_manager_is_limited_to_assigned_department_and_team`, `test_all_metric_sources_resolve_without_reaggregation` | PASS |
| Role change during a drill | Change role after selecting a drill level | No test covers this sequence: NOT VERIFIED | NOT VERIFIED | No test: NOT VERIFIED | NOT VERIFIED |
| Tampered role or forced pay metric | Pass an unknown role and force `GROSS_PAY` through the policy | No leak found in the current policy tests; first build result: NOT VERIFIED. These tests do not exercise Streamlit session-state tampering. | `allowed_metric_ids` and `role_filter_rows` fail closed for an unknown role or disallowed metric; no change made in this documentation task | `test_invalid_role_and_forced_pay_metric_fail_closed`, `test_role_metric_allowlists[ADMIN]`, `[HR]`, `[MANAGER]`, `[EXECUTIVE]` | PASS |
| Another department for MANAGER | Filter department and team rows for the assigned department | No leak found in the current policy test; first build result: NOT VERIFIED. Session-state tampering is not tested. | `manager_row_allowed` requires the assigned department or a team mapped to it; unknown mappings are rejected | `test_manager_is_limited_to_assigned_department_and_team`, `test_unknown_team_mapping_cannot_expand_manager_scope` | PASS |
| Dimension not allowed for a metric, including a cross-tab | Try to apply an undeclared dimension to a metric | No test covers a cross-tab attempt: NOT VERIFIED | NOT VERIFIED | No test: NOT VERIFIED | NOT VERIFIED |
| Pay for MANAGER and EXECUTIVE | Filter pay rows under both roles | No leak found in the current test; first build result: NOT VERIFIED | Pay metrics are excluded from those roles' allowlists; no change made in this documentation task | `test_pay_rows_are_removed_before_rendering[MANAGER]`, `[EXECUTIVE]` | PASS |
| Company total minus visible groups | Compare the additive company total with visible department rows | No leak found in the current test; first build result: NOT VERIFIED | `company_total_is_unsafe` hides a total when its residual is positive and below the applicable minimum; no change made in this documentation task | `test_additive_company_total_hides_small_complementary_gap` | PASS |
| Published zero-size or subminimum rows | Pass zero-size and below-minimum rows to the display split | No leak found in the current test; first build result: NOT VERIFIED | `row_is_hidden` keeps zero-size and subminimum rows out of visible rows; no change made in this documentation task | `test_zero_and_subminimum_published_rows_are_never_exposed` | PASS |
| Derived rows such as “Other” | Try to expose a derived catch-all row | No test covers this attempt: NOT VERIFIED | NOT VERIFIED | No test: NOT VERIFIED | NOT VERIFIED |
| Month-by-month differencing | Compare successive months to infer a small change | No explorer test covers this sequence: NOT VERIFIED | NOT VERIFIED | No test: NOT VERIFIED | NOT VERIFIED |
| Unapproved metrics and overtime | Check the metric allowlist for M07/M08/M09/M15 and `OVERTIME_HOURS` | No leak found in the current allowlist test; first build result: NOT VERIFIED | Those IDs are absent from the explorer allowlist; no change made in this documentation task | `test_every_metric_is_a_public_source_allowlist` | PASS |
| Unknown team mapping | Pass an unmapped team label through the manager filter | No leak found in the current test; first build result: NOT VERIFIED | The static team-to-department map rejects unknown labels; no change made in this documentation task | `test_team_map_contains_only_known_public_team_labels`, `test_unknown_team_mapping_cannot_expand_manager_scope` | PASS |
| Explorer page load | Open the explorer through app navigation | No leak found in the current test; first build result: NOT VERIFIED | No code change made in this documentation task | `test_explorer_page_smoke` | PASS |

Findings about already published pages: **54 additive partitions — NOT VERIFIED**; no supporting test result or check record is available here.

The requested focused run completed with **60 passed in 13.23s**. The full page AppTest smoke previously loaded **16 files (app.py plus 15 pages, including explorer.py) with no exceptions**. The sanitized deployment package still uses its existing explicit page list, which does not include the new explorer files; the app omits the explorer navigation entry when those files are absent. This package-list limitation is outside the Task 18 edit boundary.

## Live retest record

The automated checks do not replace a live visual review. Complete these after the deployed app is available; no live screenshots or role behavior are represented as verified by repository tests.

| Retest | Result | Evidence |
| --- | --- | --- |
| Open live KPI explorer and confirm its displayed cutoff | OWNER TO FILL | OWNER TO FILL |
| Open the smallest published department and confirm hidden-group message | OWNER TO FILL | OWNER TO FILL |
| Switch between Executive, Manager, HR, and Admin demo roles | OWNER TO FILL | OWNER TO FILL |
| Capture Executive and Manager/HR views | OWNER TO FILL | OWNER TO FILL |
| Check selector, chart, table, and back navigation on a phone-sized viewport | OWNER TO FILL | OWNER TO FILL |
