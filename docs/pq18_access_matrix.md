# Task 18 KPI explorer access matrix

The explorer selects values already present in the approved public snapshot. It does not query source systems, calculate totals, or authenticate users. The role switch is a demo control; every person with the public dashboard can already see the snapshot's published aggregates. Small-group filtering reduces disclosure risk within this interface but cannot remove information published elsewhere.

## Metric allowlist

| Explorer ID | Published measure | Snapshot source | Minimum | Dimensions | Pay | ADMIN | HR | MANAGER | EXECUTIVE |
| --- | --- | --- | ---: | --- | --- | --- | --- | --- | --- |
| HEADCOUNT | Headcount | `public_workforce.parquet` / workforce / headcount_history; `public_cross_department.parquet` / cross_department / headcount_end | 5 | Company, Department | No | Yes | Yes | Yes | Yes |
| HIRES | Hires | `public_cross_department.parquet` / cross_department / hires | 5 | Department | No | Yes | Yes | Yes | Yes |
| EXITS | Exits | `public_attrition.parquet` / attrition / exits | 5 | Company, Department | No | Yes | Yes | Yes | Yes |
| ATTRITION_RATE | Attrition rate | `public_attrition.parquet` / attrition / attrition_rate; `public_cross_department.parquet` / cross_department / attrition_pct | 10 | Company, Department | No | Yes | Yes | Yes | Yes |
| ATTENDANCE_RATE | Attendance rate | `public_attendance.parquet` / attendance / attendance_rate | 5 | Company, Department | No | Yes | Yes | Yes | Yes |
| LATE_ARRIVALS | Late arrivals | `public_attendance.parquet` / attendance / late_arrivals | 5 | Company, Department | No | Yes | Yes | Yes | Yes |
| TEAM_VELOCITY | Team velocity | `public_productivity.parquet` / productivity / velocity | 5 | Department, Team | No | Yes | Yes | Yes | Yes |
| ON_TIME_DELIVERY | On time delivery rate | `public_productivity.parquet` / productivity / on_time | 5 | Department, Team | No | Yes | Yes | Yes | Yes |
| CYCLE_TIME | Cycle time | `public_productivity.parquet` / productivity / cycle | 5 | Department, Team | No | Yes | Yes | Yes | Yes |
| GROSS_PAY | Gross pay aggregate | `public_payroll.parquet` / payroll / gross | 5 | Company, Department | Yes | Yes | Yes | No | No |
| NET_PAY | Net pay aggregate | `public_payroll.parquet` / payroll / net | 5 | Company, Department | Yes | Yes | Yes | No | No |
| EMPLOYER_COST | Employer cost aggregate | `public_payroll.parquet` / payroll / employer | 5 | Company, Department | Yes | Yes | Yes | No | No |
| COST_PER_EMPLOYEE | Cost per employee aggregate | `public_payroll.parquet` / payroll / cost_per_employee | 5 | Company, Department | Yes | Yes | Yes | No | No |
| FLAGGED_PAY_CASES | Published payroll anomaly count | `public_ai_signals.parquet` / ai_signals / anomaly_count (Payroll labels only) | 5 | Flag type | Yes | Yes | Yes | No | No |

Role access is enforced before rendering. ADMIN and HR can select all allowlisted metrics; MANAGER and EXECUTIVE cannot select pay metrics. A demo manager sees only the assigned department and its teams. The default demo department is Engineering. Managers and executives can see company and department level people aggregates that pass the relevant row threshold.

## Disclosure and drill rules

- A row with zero, missing, or below-minimum `group_size` is removed before chart and table construction. The displayed message for hidden rows is: “Not shown: this group is too small to display safely.”
- Row-specific `required_minimum` wins over the metric fallback. Attrition rates use minimum 10; exits use minimum 5. A team with three people is not shown for exits: one exit would be one third of that team. A department aggregate is shown only when its published row passes its threshold.
- Company totals for additive counts are hidden if the published groups leave a positive residual below the largest applicable group minimum. Values are never recomputed to fill a gap.
- The drill path is Company → Department → Team. Productivity department totals are not published by this explorer; it lists the already-published teams instead. Team-level people metrics are suppressed, with the explanation that teams are too small to show people metrics safely.
- Team names map to departments through a static allowlist checked against public `dim_team.csv` and `dim_department.csv`; no employee or team-lead fields are involved. Unmapped labels are excluded from manager scope.
- The explorer uses only the approved public snapshot. It does not display employee identifiers, names, email addresses, individual compensation, or employee-keyed M07/M08/M09/M15 measures. Overtime hours are excluded because the published rows lack group-size evidence and a company row.
- Previously suppressed source groups are absent from the snapshot. The explorer cannot count or restore them, and does not infer what they contained.

The public snapshot remains subject to its existing refresh freshness and quality gates. Demo roles are not access controls and are not a substitute for authentication or restricted-data authorization.

## Excluded metrics and dimensions

- M07, M08, M09, and M15 are not in the explorer allowlist; the existing notes identify these as employee-keyed measures.
- `OVERTIME_HOURS` is not in the allowlist because the published rows lack group-size evidence and a company row.
- Team-level people metrics are not shown. Team-level published rows are productivity measures; for those metrics, the explorer shows published teams rather than a department total.
- Each metric exposes only the dimensions in its policy entry. Cross-tab dimensions and derived “Other” rows are not part of the explorer.

## Think for yourself: a manager with a team of 3

Attrition for the team is not shown: the exits minimum is 5, and the attrition-rate minimum is 10, both above a team size of 3. Showing one exit would also reveal one third of the team. The manager sees the department-level value instead only if that published row passes its threshold; otherwise the explorer shows its hidden-group message.
