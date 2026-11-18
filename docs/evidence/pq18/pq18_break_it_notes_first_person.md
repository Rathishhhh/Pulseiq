Task 18 Explorer Break It Notes

Purpose

Task 18 asks me to try to break the explorer on purpose and fix what leaks. I tested the live app at https://pulseiq-rathish.streamlit.app/explorer.

Build Time Finding

While building the explorer, a leak turned up where a manager's permitted department row could pass through the team metric filter. I reviewed the code, kept the fix, and made sure it is covered by tests in tests/test_public_explorer.py. The test test_manager_is_limited_to_assigned_department_and_team checks the manager department and team scope, and test_unknown_team_mapping_cannot_expand_manager_scope checks that an unmapped team cannot widen that scope. Before the merge, 60 tests passed across tests/test_public_data.py, tests/test_public_dashboard.py and tests/test_public_explorer.py, and 35 tests passed in tests/test_public_deploy.py.

My Attempts After Breaking It and Fixing It

Headcount by department
I opened Headcount by Department and added up the ten values myself. They came to 441 (Customer Support 59, Data and AI 52, Finance and Accounts 17, Engineering 167, Human Resources 20, Marketing 13, Operations IT 29, Other 12, Product and Design 26, Sales 46), which matches my Phase 1 headcount. No leak found.

Team level for a people metric
I chose Headcount and then Dimension Team for Sales. A blue message said team level is not published for people metrics because teams are too small, and the explorer showed the Sales department instead. No leak found. Screenshot: team_level_people_metric_message.png.

Pay metrics by role
I opened the Metric theme list as Admin, Manager, HR and Executive. Admin had Workforce, Attendance, Productivity and Pay, and Pay listed Gross pay, Net pay, Employer cost, Cost per employee and Flagged pay cases. Manager had no Pay theme, and HR and Executive only showed Headcount and Attendance rate. I saw the Pay theme only as Admin, and Manager and Executive had none. No leak found.

Manager scope
I changed Demo manager of department to Engineering, Finance and Accounts, Customer Support and Data and AI. In Engineering and Finance and Accounts I only saw Headcount in Workforce. In Customer Support and Data and AI I could not see Exits or Attrition rate, and Customer Support showed a blue message that the company level is not published for this metric and period. No leak found.

Role switch from pay
I opened the Pay theme as Admin and then switched to Manager. The theme went back to Workforce and the metric went back to Headcount, so no pay data stayed on the page. No leak found.

Unknown department
When I switched the role to Manager, the page showed "Unknown department cleared. Using a safe demo department." and selected Engineering. No leak found. Screenshot: role_manager_live.png.

Small groups
I chose Workforce, Exits and Department. The smallest departments showed "Not shown: this group is too small to display safely" and no number, and as Admin the Exits company total showed "not published". No leak found.

Productivity
As Admin I opened Team velocity, On time delivery rate and Cycle time. Each one showed "Company total is not published for this metric and period", so I could not test the Team drill down by hand on the live app. The automated tests cover it.

Browser Back button
I switched from Admin to Manager, HR and Executive and pressed Back each time. Back did not return to an earlier role view and no hidden data appeared. No leak found.

Role views
I checked the Executive and Manager views on the live address. Executive showed Headcount by Department for 09/2026, and Manager showed Demo manager of Engineering. The views matched the selected roles. Screenshot: role_executive_live.png.

What I Learned

I found no leak in my attempts on the live app. I saw pay metrics only as Admin, small groups showed a fixed message and no number, and switching roles reset the selection safely. The Back button did not bring back any hidden data. One limit I hit is that the productivity metrics showed "not published" even for Admin, so the Team drill down is covered by automated tests only. Cross tabs and derived Other rows are not part of the explorer.