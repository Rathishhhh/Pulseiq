# PQ-04: five manual calculation worksheets

**VERIFIED: all five owner checks were completed on 2026-10-23 using synthetic verification data.**

All displayed input records are explicitly synthetic fixtures. They are not official source data, business approvals or production outputs. The real official quality gate remains **BLOCK (1 PASS / 13 FAIL)**. Automated reconciliation and the SQL results below do not count as a human calculator check.

The completed [Excel workbook](../evidence/pq04_b6_manual_checks.xlsx), Owner_Checks, records all five owner results, SQL comparisons, explanations, reviewer RATHISH and completion date 2026-10-23. The recorded results are 5, 5, 0.5, 1000 and 62.5 for M01, M04, M13, M16 and M22 respectively. This completes these five synthetic arithmetic checks; source-quality and publication restrictions still apply.

All queries below are privileged audit queries against named synthetic disposable databases. They must not be connected directly to a dashboard. Paths are relative to the repository root. Retained evidence: `data/logs/pq04/b6_20261023/manual_cases.json`.

## M01: Headcount

**Status: VERIFIED on 2026-10-23 using synthetic data**

Count distinct people active at the September month end, using their effective department history.

Official formula: `COUNT(DISTINCT employee_id) with hire_date <= month_end AND (exit_date IS NULL OR exit_date > month_end)`. Unit: **count**.

Period: **2026-09-01**. Grain: **D02 x month**. Scenario: `valid_source_seed`.

Official source: `fact_headcount_monthly / dim_employee`. Physical table/columns are explicit in the source query below.

Fixture lineage: `tests/governance_fixtures.py: build_valid_project`. Disposable database: `data/test_tmp/pq04_b5_20261023T035538Z/synthetic/synthetic.duckdb`.

Source inputs:

| employee_id | department_id | hire_date | exit_date | valid_from | valid_to |
|---|---|---|---|---|---|
| EMP-1005 | D02 | 2020-01-01 | NULL | 2020-01-01 | 9999-12-31 |
| EMP-1006 | D02 | 2020-01-01 | NULL | 2020-01-01 | 9999-12-31 |
| EMP-1007 | D02 | 2020-01-01 | NULL | 2020-01-01 | 9999-12-31 |
| EMP-1008 | D02 | 2020-01-01 | NULL | 2020-01-01 | 9999-12-31 |
| EMP-1009 | D02 | 2020-01-01 | NULL | 2020-01-01 | 9999-12-31 |

No denominator. Write the eligible distinct-identity count yourself.

Use 30 September 2026. For each listed identity check hire_date <= month end, exit_date is NULL or after month end, and valid_from <= month end <= valid_to. Count each eligible identity once. The workbook explanation's reference to 20 September was corrected to 30 September after checking the reporting period, effective source rows and retained SQL month_end; the owner result remains 5.

```sql
SELECT employee_id,department_id,hire_date,exit_date,valid_from,valid_to FROM dw.dim_employee WHERE department_id='D02' ORDER BY employee_id;
```

**Owner calculator result:** 5 count

**Owner comparison / explanation:** Matches SQL (yes); explanation retained in Owner_Checks.

**Reviewer and date:** RATHISH, 2026-10-23.

Privacy/quality limitation: Five synthetic employees meet the M01 threshold. This input database is a synthetic source seed; the worksheet itself is not a signed reporting approval.

## M04: Attrition rate (monthly)

**Status: VERIFIED on 2026-10-23 using synthetic data**

What percentage of the starting workforce left during the month?

Official formula: `Exits / headcount_start x 100`. Unit: **percent**.

Period: **2024-01-01**. Grain: **A x month**. Scenario: `rolling_fixture`.

Official source: `fact_headcount_monthly`. Physical table/columns are explicit in the source query below.

Fixture lineage: `tests/test_metrics.py: rolling_db`. Disposable database: `data/test_tmp/pq04_b6_20261023T035825Z/rolling_fixture/rolling.duckdb`.

Source inputs:

| department_id | month_start_date | headcount_start | exits | headcount_end |
|---|---|---|---|---|
| A | 2024-01-01 | 20 | 1 | 20 |

Numerator: exits. Denominator: headcount_start. The supplied headcount_end is context only.

Use the exits field as numerator and headcount_start as denominator. Divide exits by starting headcount, then multiply by 100. Do not use headcount_end.

```sql
SELECT department_id,month_start_date,headcount_start,exits,headcount_end FROM dw.fact_headcount_monthly WHERE department_id='A' AND month_start_date='2024-01-01';
```

**Owner calculator result:** 5 percent

**Owner comparison / explanation:** Matches SQL (yes); explanation retained in Owner_Checks.

**Reviewer and date:** RATHISH, 2026-10-23.

Privacy/quality limitation: This is a controlled calculation fixture with a 20-person cohort, not full-quality-approved data. The attrition publication contributor policy is still pending; manual arithmetic does not authorize release.

## M13: Attendance rate

**Status: VERIFIED on 2026-10-23 using synthetic data**

Present-day equivalents divided by scheduled days, combining components before division.

Official formula: `(SUM(present_days) + 0.5 x SUM(half_days_unpaid)) / SUM(scheduled_days)`. Unit: **ratio**.

Period: **2024-01-01**. Grain: **A x month**. Scenario: `calculation_fixture`.

Official source: `fact_attendance_monthly`. Physical table/columns are explicit in the source query below.

Fixture lineage: `tests/test_metrics_b2.py: payroll_db`. Disposable database: `data/test_tmp/pq04_b6_20261023T035825Z/calculation_fixture/history.duckdb`.

Source inputs:

| attendance_fact_id | employee_id | department_id | period_end_date | present_days | half_days_unpaid | scheduled_days | _wh_reference_status |
|---|---|---|---|---|---|---|---|
| A1 | E1 | A | 2024-01-31 | 10.0 | 1.0 | 20.0 | RESOLVED_WITH_SOURCE_WARNING |
| A2 | E2 | A | 2024-01-31 | 2.0 | 0.0 | 5.0 | RESOLVED |

Numerator: SUM(present_days) + 0.5 * SUM(half_days_unpaid). Denominator: SUM(scheduled_days).

Add present_days across both input rows. Add half_days_unpaid, multiply that sum by 0.5, and add it to present days. Divide once by the sum of scheduled_days. Do not average the two employee ratios.

```sql
SELECT attendance_fact_id,employee_id,department_id,period_end_date,present_days,half_days_unpaid,scheduled_days,_wh_reference_status FROM dw.fact_attendance_monthly WHERE department_id='A' AND period_end_date='2024-01-31' ORDER BY attendance_fact_id;
```

**Owner calculator result:** 0.5 ratio

**Owner comparison / explanation:** Matches SQL (yes); explanation retained in Owner_Checks.

**Reviewer and date:** RATHISH, 2026-10-23.

Privacy/quality limitation: Only two invented employees are present, below the five-employee release threshold. One retained history warning is visible. B5 would withhold this cell; it is a deliberately small privileged arithmetic exercise, never certified reporting.

## M16: Revenue

**Status: VERIFIED on 2026-10-23 using synthetic data**

Booked income for a revenue account and month, excluding GST.

Official formula: `-SUM(signed_amount) for accounts 4001-4004`. Unit: **INR**.

Period: **2024-01-01**. Grain: **4001 x month**. Scenario: `calculation_fixture`.

Official source: `fact_ledger`. Physical table/columns are explicit in the source query below.

Fixture lineage: `tests/test_metrics_b3.py: finance_db`. Disposable database: `data/test_tmp/pq04_b6_20261023T035825Z/calculation_fixture/history.duckdb`.

Source inputs:

| line_id | account_code | posting_period | debit | credit | signed_amount_debit_positive |
|---|---|---|---|---|---|
| 0 | 4001 | 2024-01 | 0.0000 | 1000.0000 | -1000.0000 |

No denominator. Negate SUM(signed_amount_debit_positive) for account 4001 in January 2024.

For the listed ledger rows verify signed_amount_debit_positive = debit - credit. Sum signed amounts, then negate the sum. The official signed_amount name maps to signed_amount_debit_positive. Only accounts 4001-4004 qualify; account 2200 GST is excluded.

```sql
SELECT line_id,account_code,posting_period,debit,credit,signed_amount_debit_positive FROM dw.fact_ledger WHERE account_code='4001' AND posting_period='2024-01' ORDER BY line_id;
```

**Owner calculator result:** 1000 INR

**Owner comparison / explanation:** Matches SQL (yes); explanation retained in Owner_Checks.

**Reviewer and date:** RATHISH, 2026-10-23.

Privacy/quality limitation: Invented ledger values in an internal calculation fixture. Financial permission and a full matching quality approval are still required to report real data; n/a is not unrestricted access.

## M22: Task completion rate

**Status: VERIFIED on 2026-10-23 using synthetic data**

Done tasks as a share of all non-cancelled tasks planned for one team and sprint.

Official formula: `COUNT(status = Done) / COUNT(status != Cancelled)`. Unit: **percent**.

Period: **S1 (2024-01-01 to 2024-01-31)**. Grain: **T1 x S1**. Scenario: `calculation_fixture`.

Official source: `fact_task`. Physical table/columns are explicit in the source query below.

Fixture lineage: `tests/test_metrics_b4.py: productivity_db`. Disposable database: `data/test_tmp/pq04_b6_20261023T035825Z/calculation_fixture/history.duckdb`.

Source inputs:

| task_id | team_id | sprint_id | status |
|---|---|---|---|
| BL | T1 | S1 | Blocked |
| CA | T1 | S1 | Cancelled |
| D1 | T1 | S1 | Done |
| D2 | T1 | S1 | Done |
| D3 | T1 | S1 | Done |
| D4 | T1 | S1 | Done |
| D5 | T1 | S1 | Done |
| IP | T1 | S1 | In Progress |
| TD | T1 | S1 | To Do |

Numerator: distinct Done task IDs. Denominator: distinct task IDs whose status is not Cancelled.

Count Done tasks as numerator. Count every listed task except Cancelled as denominator. Divide once, then multiply by 100 because the official unit is percent.

```sql
SELECT task_id,team_id,sprint_id,status FROM dw.fact_task WHERE team_id='T1' AND sprint_id='S1' ORDER BY task_id;
```

**Owner calculator result:** 62.5 percent

**Owner comparison / explanation:** Matches SQL (yes); explanation retained in Owner_Checks.

**Reviewer and date:** RATHISH, 2026-10-23.

Privacy/quality limitation: Synthetic sample tasks, not organization-wide productivity. Five-task minimum uses non-Cancelled identities. Even eligible released task results are PROVISIONAL_NOT_CERTIFIED.

## SQL results recorded separately

These are the separately recorded SQL outputs against which the owner completed all five comparisons on 2026-10-23. SQL outputs alone do not establish human completion; the completed Owner_Checks records provide that evidence.

| metric | sql_result | unit | calculation_status | human_status |
|---|---|---|---|---|
| M01 | 5 | count | AVAILABLE | VERIFIED (2026-10-23) |
| M04 | 5.0 | percent | AVAILABLE | VERIFIED (2026-10-23) |
| M13 | 0.5 | ratio | AVAILABLE | VERIFIED (2026-10-23) |
| M16 | 1000.0000 | INR | AVAILABLE | VERIFIED (2026-10-23) |
| M22 | 62.5 | percent | AVAILABLE_PROVISIONAL | VERIFIED (2026-10-23) |

### M01 result lookup

```sql
SELECT value,calculation_status FROM metrics.m01 WHERE department_id='D02' AND month_start_date='2026-09-01';
```

### M04 result lookup

```sql
SELECT value,calculation_status FROM metrics.m04 WHERE department_id='A' AND month_start_date='2024-01-01';
```

### M13 result lookup

```sql
SELECT value,calculation_status FROM metrics.m13 WHERE department_id='A' AND month_start_date='2024-01-01';
```

### M16 result lookup

```sql
SELECT value,calculation_status FROM metrics.m16 WHERE account_code='4001' AND month_start_date='2024-01-01';
```

### M22 result lookup

```sql
SELECT value,calculation_status FROM metrics.m22 WHERE team_id='T1' AND sprint_id='S1';
```

## Owner acceptance record

- [x] M01 calculator check performed and compared by owner.
- [x] M04 calculator check performed and compared by owner.
- [x] M13 calculator check performed and compared by owner.
- [x] M16 calculator check performed and compared by owner.
- [x] M22 calculator check performed and compared by owner.

All five owner checks were completed on 2026-10-23 using synthetic verification data. This records manual arithmetic acceptance only. The official quality gate remains BLOCK (1 PASS / 13 FAIL), all documented source/privacy/publication limitations remain, and broader acceptance review and GitHub submission still require human action.
