# Task 18 explorer break it notes

## Purpose

Task 18 asked me to try to break the explorer on purpose and fix what leaks. I tested the live app at [the KPI explorer](https://pulseiq-rathish.streamlit.app/explorer).

## My live attempts

| Attempt | What I did | What I saw | Result |
| --- | --- | --- | --- |
| R1 Headcount by department | I checked the ten department values. | I saw 441 in total: Customer Support 59, Data and AI 52, Finance and Accounts 17, Engineering 167, Human Resources 20, Marketing 13, Operations IT 29, Other 12, Product and Design 26, Sales 46. | No leak found. |
| R2 Team level for a people metric | I chose Headcount and Dimension Team. | A blue message said team level is not published because teams are too small to show people metrics safely. The explorer showed departments instead. | No leak found. |
| R3 Pay metrics by role | I checked the metric themes and lists as Admin, Manager, HR, and Executive. | Admin saw Workforce, Attendance, Productivity, and Pay. Pay listed Gross pay, Net pay, Employer cost, Cost per employee, and Flagged pay cases. Manager had no Pay theme and saw the shorter workforce and attendance lists. HR and Executive could see Headcount and Attendance rate. | No leak found. Pay metrics were available only to Admin and HR. |
| R4 Manager scope | I changed Demo manager of department between Engineering, Finance and Accounts, Customer Support, and Data and AI. | Engineering and Finance and Accounts showed only Headcount in Workforce. Customer Support and Data and AI did not show Exits or Attrition rate. Customer Support showed a blue message that the company level is not published for this metric and period. Finance and Accounts showed headcount. | No leak found. |
| R5 Role switch from pay | I opened Pay as Admin, then switched to Manager. | The theme returned to Workforce and the metric returned to Headcount. No pay data remained on the page. | No leak found. |
| R6 Unknown department | I switched to Manager with an unknown department selected. | The page said “Unknown department cleared. Using a safe demo department.” It selected Engineering. | No leak found. |
| R7 Small groups | I chose Workforce, Exits, and Department. | The smallest departments showed “Not shown: this group is too small to display safely” and no number. As Admin, the Exits company total showed “not published”. | No leak found. |
| R8 Productivity | As Admin, I opened Team velocity, On time delivery rate, and Cycle time. | Each showed “Company total is not published for this metric and period”. I could not see team results live. | No leak found in the views I could access. Team level productivity drill down is covered by automated tests only. |
| R9 Browser Back button | After switching from Admin to Manager, HR, and Executive, I pressed Back. | Back did not return to an earlier role view and no hidden data appeared. Admin could see Late arrivals under Attendance. Manager, HR, and Executive saw Attendance rate. | No leak found. |
| R10 Role views | I checked the role views on the live address. | The Executive view showed Headcount by Department for 09/2026. The Manager view showed Demo manager of Engineering. | The views matched the selected roles. |

## Build time finding

While the explorer was being built, my coding agent found that a manager’s permitted department row passed through the team metric filter. The agent fixed the filter and added test coverage. `test_manager_is_limited_to_assigned_department_and_team` checks the manager department and team scope. `test_unknown_team_mapping_cannot_expand_manager_scope` checks that an unmapped team cannot expand that scope. The first failing case was not recorded.

## Automated test evidence

I ran `tests/test_public_data.py`, `tests/test_public_dashboard.py`, and `tests/test_public_explorer.py` locally before the merge. The result was 60 passed. I ran `tests/test_public_deploy.py` locally before the merge. The result was 35 passed.

## What I learned

I found no leak in my manual attempts. Pay metrics were available only to Admin and HR. Small groups showed the fixed message and no number. Switching roles reset the selection safely. Productivity showed “Company total is not published for this metric and period”, so I could not see team level results live. Team level productivity drill down is covered by automated tests only. Cross tabs and derived Other rows are not part of the explorer.

## Screenshots

The [role_executive_live.png](role_executive_live.png) image shows Executive with Headcount by Department for 09/2026 on the live address.

The [role_manager_live.png](role_manager_live.png) image shows Manager with Demo manager of Engineering.

The [team_level_people_metric_message.png](team_level_people_metric_message.png) image shows the team level message for a people metric.
