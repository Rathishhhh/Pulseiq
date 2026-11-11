# PQ-09 — Payroll Cost & Reconciliation

This authenticated **Cleaned Company Data** page reports April 2025–September 2026 payroll, defaulting to January–September 2026. It implements PQ-09 only, including historically attributed, privacy-protected role payroll analysis. Salary details, employee identities, budgets and new financial corrections are not added. Production certification and population-owner approval remain separate from this internal review.

## Current M10 policy alignment — 29 October 2026

**This section supersedes the earlier count-based M10 restrictions described in the historical acceptance notes below.** The official sources require aggregate reporting, at least five distinct employees, correct grain, and protection of salary detail. They do not explicitly require uncertainty about all small employment-count intersections. The earlier report conflated that additional engineering objective with the official payroll rules.

### Official sources and additional engineering safeguards

| Rule | Source / status | Current treatment |
| --- | --- | --- |
| Employer cost divided by distinct payroll employees, department × month, minimum five | `03_Data/csv/metric_dictionary.csv`, M10 (line 11); corroborated by the workbook `metric_dictionary` sheet | Retained unchanged |
| Every released aggregate covers at least `min_group_size`; otherwise suppress or combine | `03_Data/csv/dq_checks_catalog.csv`, DQ-C14 (line 15) | Retained unchanged |
| Respect metric grain and minimum group size | Original `E:\fobes skill 2\02_Task_Playbook.html`, PQ-04; `01_Project_Overview.html`, metric-layer task | Retained unchanged |
| Protect salary detail, reconcile totals, add cost per employee; show aggregates only | Original `02_Task_Playbook.html`, PQ-09; final deployment overview also protects salary-level data and hides small groups | Retained unchanged; no individual salary route |
| Every small employment-history intersection must admit integer populations of zero and at least five | `src/company_reporting.py:DisclosureLedger.release` and `src/workforce_privacy.py:count_witnesses`; **additional engineering policy**, not an explicit official M10/DQ-C14 rule | Removed as an M10 veto; unrelated workforce implementation is unchanged |
| Fixed monetary blocks, role pools, protected complements, and joint cent-transfer proofs | Additional engineering implementation of salary-detail protection | Retained: every disclosed salary block still has at least five contributors |
| Authentication, signed history, identity/source checks | Additional integrity/access safeguards | Retained; old signed history is not removed or rewritten |

The three original HTML files were read directly, without opening the Validation Vault. Their hashes and extracted text are retained in ignored `data/logs/pq09_m10_policy/official_source_extract.json`. No official file or workbook was modified. No source passage specifying historical subtraction, multi-equation count uncertainty, or the integer-witness solver was found in those official instructions or the two governing dictionary/catalog entries.

### Individual investigation of the seven refusals

All seven pass the official threshold **after** excluding the four invalid payroll records. The same `DisclosureLedger.release` / `count_witnesses` condition caused the refusals, but their arithmetic demonstrations differ:

| Department | Minimum monthly verified employees | Earlier count-only inference | Is it an individual payroll disclosure? |
| --- | ---: | --- | --- |
| Customer Support | 53 | Period payroll employee count minus a retained September headcount isolates a sub-five employment cohort | No; an exact alternative salary allocation preserves all released totals and ratios |
| Data & AI | 47 | Period payroll employee count minus a retained September headcount isolates a sub-five employment cohort | No; alternative allocation verified |
| Sales | 42 | The proposed count plus three signed workforce/attrition count equations isolates a sub-five historical employment cohort | No; alternative historical payroll allocation verified |
| Operations & IT | 24 | Period payroll employee count minus a retained September headcount isolates a sub-five employment cohort | No; alternative allocation verified |
| Product & Design | 24 | Period payroll employee count minus a retained September headcount isolates a sub-five employment cohort | No; alternative allocation verified |
| Human Resources | 17 | Period payroll employee count minus a retained September headcount isolates a sub-five employment cohort | No; alternative allocation verified |
| Finance & Accounts | 15 | Period payroll employee count minus a retained September headcount isolates a sub-five employment cohort | No; alternative allocation verified |

The old guard checks the proposed count against all signed count equations. If a refined employment intersection is below five and the solver cannot produce the required zero/at-least-five witnesses, it refuses the count; the old payroll adapter consequently erased M10 even though the employer-cost block itself was authorized. This is a stronger count-uncertainty objective than the official minimum for the displayed payroll aggregate. Solver uncertainty also failed closed under that added objective.

### Narrower financial safeguard and reproducible reasoning

An inferred employee-count difference is not the employer-cost numerator for that difference. For example, nine payroll employees and five closing employees determine a count difference of four. They do not supply those four employees' salaries. The controlled regression `test_m10_large_group_is_available_despite_small_employment_count_difference` reproduces the old refusal, then verifies the official-minimum release. It changes a cohort member's gross/net/employer amounts by one cent and offsets a colleague outside the cohort. All released group totals, employee counts and M10 ratios remain identical, while the four-person cohort's payroll changes.

The actual-data audit repeats this exact ambiguity proof for **each of the seven** historical inferences, including the Sales multi-equation case. Its signed query equations, cohort identities and alternative source allocations remain private in ignored `data/logs/pq09_m10_policy/salary_witnesses_private.json`; the safe department summary is in `department_audit.json`. No source amount is changed: these are counterfactual proofs checked in memory.

The audit additionally constructs both directions of the cent-transfer witness for **every one of the 7,340 accepted payroll records** across all 18 source months. Every alternative passes the same salary-block eligibility check and preserves block totals, distinct counts and rates. This per-record evidence is separate from pytest counts and from the numerical reconciliation comparison count; its safe summary is `individual_salary_witness_summary.json`.

The implementation now requires the official minimum and a complete, disjoint refinement into approved five-person-or-larger salary blocks. For **every** individual in such a block, a joint cent transfer to another contributor preserves gross, net, employer cost, deductions, contributions, all role/month/department totals, every denominator, and every supported M10 ratio. A cohort with fewer than five employees cannot fill a whole block, so its payroll can likewise vary by transferring to a contributor outside that cohort. All employment counts are held fixed in this argument. Repeated filters select unions of the same blocks; a small monetary block or unsafe complementary remainder remains suppressed.

The newly implied large-group counts are recorded in the existing signed disclosure ledger, with payroll-specific financial-proof records. This does not bypass the official five-person threshold, delete old releases, or alter the unrelated workforce guard. Small employment remainders may now be inferred, which is an explicit consequence of publishing the authorized M10 ratios. No promise of uncertainty about every derived employment count is made. Other services can account for the newly known counts and retain their own additional checks for future count requests.

### Current values and metric grain

**10 of 10 existing department groups display actual values by default.** These are the January–September 2026 **selected-period extension**, independently verified against accepted source records and SQL:

| Department group | Employer cost numerator | Distinct payroll employees | Selected-period cost per employee |
| --- | ---: | ---: | ---: |
| Engineering | INR 182,454,254.11 | 183 | INR 997,017.78 |
| Customer Support | INR 25,663,642.50 | 62 | INR 413,929.72 |
| Data & AI | INR 55,544,937.04 | 55 | INR 1,009,907.95 |
| Sales | INR 68,989,618.01 | 51 | INR 1,352,737.61 |
| Operations & IT | INR 20,132,673.83 | 33 | INR 610,081.03 |
| Product & Design | INR 37,303,128.26 | 28 | INR 1,332,254.58 |
| Human Resources | INR 14,069,468.13 | 23 | INR 611,716.01 |
| Finance & Accounts | INR 21,577,293.64 | 20 | INR 1,078,864.68 |
| Marketing | INR 12,476,647.80 | 13 | INR 959,742.14 |
| Other departments | INR 16,699,750.48 | 12 | INR 1,391,645.87 |

Official **M10 is department × month**. The exact-values expander now includes all 90 default department-group/month observations, with numerator, distinct denominator and monthly ratio. The existing Other departments group remains an explicitly pooled extension. The selected-period chart is labelled as an extension when multiple months are selected. Both use `SUM(employer_cost) / COUNT(DISTINCT employee_id)` on the relevant verified population; neither averages monthly or departmental ratios. Company distinct employees need not equal a sum of departmental distinct counts when employees transfer departments.

The displayed department-period denominators sum to **480**, while the company denominator is the distinct union of **478** people. The company figure correctly counts overlapping historical departmental populations once; it does not sum departmental counts.

### Files changed for M10 policy alignment

| File | Change |
| --- | --- |
| `src/payroll_reporting.py` | Replace the count-uncertainty veto with official-minimum and financial-block checks; append implied counts and financial proofs; return monthly M10 observations |
| `src/payroll_charts.py` | Distinguish selected-period extension from single-month M10 in chart/axis labels |
| `pages/6_Payroll.py` | Show exact eligible denominators, monthly M10 table, selected-period values and accurate privacy explanations |
| `tests/test_payroll.py` | Reproduce count-only over-suppression; test retained minimum/complement protection, salary ambiguity and exact monthly/period components |
| `scripts/verify_pq09.py` | Independently check monthly and selected-period numerators, denominators and ratios |
| `scripts/capture_pq09.py` | Assert ten rates at desktop/phone widths, metric-basis labels and the monthly M10 values table |
| `README.md` | Change only the PQ-09 description to reflect the official grain and narrowed added safeguard |
| `phase-2/docs/task-documentation/pq09_payroll_cost.md` | Correct policy provenance, document seven financial counterexamples and current acceptance |
| `docs/evidence/pq09/m10_policy/payroll_desktop.png` | New actual 1440px dashboard screenshot |
| `docs/evidence/pq09/m10_policy/payroll_mobile.png` | New actual 390px dashboard screenshot |
| `docs/evidence/pq09/m10_policy/payroll_department_month.png` | New filtered view with monthly M10 and exact values |
| `docs/evidence/pq09/m10_policy/payroll_roles_desktop.png` | Retained role-functionality screenshot at desktop width |
| `docs/evidence/pq09/m10_policy/payroll_roles_mobile.png` | Retained role-functionality screenshot at phone width |
| `docs/evidence/pq09/m10_policy/verification.json` | Compact final alignment evidence and deliverable hashes |

Original evidence files are retained. Investigation scripts, alternative-world proofs, source excerpts, full numerical results, JUnit XML and runtime ledger additions remain under ignored `data/logs/pq09_m10_policy/` and `data/remediation/` paths. No official source, metric SQL/dictionary, original database, earlier PQ implementation, credential, reference receipt or Git index is changed.

## Historical corrections review — before M10 policy alignment

The sections below retain the original PQ-09 acceptance evidence. This corrections review adds role analysis and more precise availability explanations; original evidence files and the signed official reference remain unchanged. Current rerun evidence and limitations are recorded at the end of this document.

### Department cost-per-employee investigation

All seven named departments pass their selected-period monetary checks: each underlying authorized payroll month block has at least five distinct verified employees and passes the joint money proof. None is missing its numerator, denominator, employee-key relationship or historical attribution. The unchanged dictionary formula is `SUM(employer_cost) / COUNT(DISTINCT employee_id)`. Repeated payroll months do not multiply its denominator.

| Department | Actual cause of unavailable January–September 2026 M10 | Disposition |
| --- | --- | --- |
| Customer Support | Proposed distinct payroll count and an already released September department headcount isolate a cohort below five | Preserve restriction |
| Data & AI | Proposed distinct payroll count and an already released September department headcount isolate a cohort below five | Preserve restriction |
| Sales | Proposed count combined with three prior workforce/attrition count equations isolates a cohort below five; a single headcount subtraction does not establish this case | Preserve restriction |
| Operations & IT | Proposed distinct payroll count and an already released September department headcount isolate a cohort below five | Preserve restriction |
| Product & Design | Proposed distinct payroll count and an already released September department headcount isolate a cohort below five | Preserve restriction |
| Human Resources | Proposed distinct payroll count and an already released September department headcount isolate a cohort below five | Preserve restriction |
| Finance & Accounts | Proposed distinct payroll count and an already released September department headcount isolate a cohort below five | Preserve restriction |

These were refusals under the **additional historical count-uncertainty implementation**, rather than an inaccurate M10 calculation. They were not demonstrated requirements of the official M10/DQ-C14 sources. The current policy-alignment section above supersedes the earlier decision to retain them. Employer cost and cost per employee determine a payroll denominator, but that fact does not alone reconstruct a small cohort's payroll. Historical contributor identities and signed query equations remain in ignored private audit evidence at `data/logs/pq09_corrections/`.

A proposed pooled rate for restricted departments must also pass the existing `DisclosureLedger`; it never overrides a refusal. The tested default restricted-department pool is refused. The authorized company rate and Engineering, Marketing and Other departments rates remain available. The page now explains the difference between available payroll sums and restricted denominators, identifies unavailability without showing zero, and adds a precise reason to the authorized department table.

The six rerun scenarios preserve every financial total and all three numerical findings from the prior evidence. In the **full April 2025–September 2026 window**, Engineering and Customer Support rates previously marked unavailable are now authorized. A separate replay against the **starting** signed history also approves both using the unchanged, exactly checked integer-witness routine. Thus these two earlier refusals were conservative availability outcomes, not a financial or M10-definition discrepancy. Their successful releases are now retained in signed history. The earlier solver's detailed termination reason was not recorded, so it is not retrospectively asserted. The seven January–September restrictions above remain independently proved and unchanged.

### Role payroll logic and privacy

`load_roles` joins accepted payroll to `dim_employee` using its supplied `employee_key`, then to `dim_role.role_id`. The actual title column is `role_title`. It verifies matching employee, department and role, effective dates (including termination-month payroll), complete population coverage, and one result per payroll item. It rejects missing role references, null titles and join fan-out. The validated source contains historical employee role/department changes, so current employee-ID joins would be incorrect.

Gross, net and employer amounts come from the existing reconciled M07–M09 adapter. Each accepted payroll item contributes once. Role blocks retain their payroll month and authorized department group; the selected From month, Through month and department controls select unions of complete blocks. Optional role cost per employee is deliberately withheld because no new distinct-person denominator is authorized for roles.

Role pools are fixed over **all 18 source months**, before user filtering. A role with any unsafe nonempty month enters its department group's pool. If that pool has a month below five, another role is retained in the pool until every nonempty complementary block is safe. Member titles are not exposed and cannot become filter options. A group whose parent money block is unsafe remains restricted. The presentation sorts authorized role groups by employer cost and shows gross, net and employer cost in the existing colors, with exact authorized values in an expander immediately below the chart.

Each safe department-month refinement is appended to the existing integrity-covered reproof table, preserving the historical money atom. Changed source, membership or partition fails closed. The constructive proof moves a cent jointly in gross, net and employer cost between contributors inside each five-person-or-larger role block: every existing department/company total, every new role total, deductions, contributions and all historical employment counts stay fixed. The same fixed blocks apply across all filter selections, protecting small complements and month comparisons. No individual salary or restricted residual is returned.

Independent verification compares all historical item/key/role assignments to source CSV, reconciles native department-role-month amounts in SQL, and checks every displayed role aggregate against separate source arithmetic. This internal complete-population reconciliation does not require the UI to publish a restricted residual.

## Requirements and evidence

| Requirement | Implementation / evidence | Status |
| --- | --- | --- |
| Gross, net and employer payroll | Governed M07, M08 and M09; four KPI cards | Pass |
| Department and monthly analysis | Monthly three-series trend and horizontal department comparison | Pass |
| Cost per employee | Governed M10 components; exact distinct people across the entire selection | Pass, with legitimate count-disclosure gaps |
| Independent calculation before key | Private `initial_independent.json`, `pre_unlock_checkpoint.json`; initial 23-test run completed before unlock | Pass |
| Authorized PQ-09 key reconciliation | 54/54 company-month monetary comparisons exactly match; 18/18 paid-population comparisons match privately | Pass |
| Four invalid rows explained | Source records 7341–7344, rules and treatment below | Pass |
| Department reference comparison | 198 department-month populations independently checked against source CSV and SQL; PQ-09 key has no departmental reference | Source checks pass; official departmental reference unavailable |
| Monthly trend and numerical labels | Three rendered charts; exact aggregate hover text and supporting tables | Pass |
| Department, month, multiple and empty filters | Fixed authorized groups; scoped findings; no substituted data | Pass |
| Authentication and financial privacy | Existing CompanyService; five-person minimum for each of M07–M10; signed money/count histories | Pass |
| Existing dashboards and regression | Four earlier dashboards browser-checked; complete 1,101-test regression passes | Pass |
| Desktop/mobile evidence | 1440px and 390px; screenshots in `docs/evidence/pq09/` | Pass |
| Finance-head communication | Exactly three sentences below | Pass |

## Metrics, grain and rounding

| Metric | Governed definition | Aggregation |
| --- | --- | --- |
| M07 Gross Payroll | `SUM(gross_pay)` | Earnings before employee deductions, including recorded overtime and variable pay |
| M08 Net Payroll | `SUM(net_pay)` | Recorded take-home pay; verified against gross minus total deductions |
| M09 Employer Cost | `SUM(employer_cost)` | Gross plus employer PF and employer ESI; verified against ledger accounts 5001–5005 |
| M10 Cost Per Employee | `SUM(employer_cost) / COUNT(DISTINCT employee_id)` | Official department × month; distinct verified payroll identities in that month |
| Selected-period extension | Same formula over the selected rows | Multi-month employer cost divided by distinct verified people over the whole selection; not a separate official metric ID |

The original M07–M09 views use employee × month, and M10 uses department × month. The reporting generation applies established source-quality exclusions before deploying the unchanged SQL into `reporting_metrics`. The adapter obtains M07–M09 values from those views, reconciles every native value to its accepted facts, and checks M10 numerator and denominator. All grouping follows supplied `employee_key` history and the verified historical department; no employee-ID-only historical join is used.

Money uses Python Decimal and DuckDB decimal sums; display rounding is **ROUND_HALF_UP to INR 0.01**. Reference MATCH requires exact equality, with no reconciliation tolerance. Charts use numeric coordinates for rendering, with exact monetary strings in aggregate-only hover text and tables. Multi-month employee counts are distinct people, not employee-months; no average of rates or department averages is used. Zero-pay identities would remain in the literal governed denominator; the current accepted feed contains no zero-gross rows. Missing data is not replaced by zero.

The earlier adapter labelled M10's paid-employee cohort unapproved as an additional internal review classification. That marker was not an official source requirement to suppress M10: the dictionary supplies its formula, grain and minimum. The current page follows the verified literal payroll population without inventing a positive-pay rule or an average-headcount denominator. General production certification remains separate from this internal dashboard.

## Verified figures and reconciliation

Default scope: all ten authorized department groups, January–September 2026, source cutoff 30 September 2026.

| Measure | Calculated | Official reference, summed over selected months | Difference | Result |
| --- | ---: | ---: | ---: | --- |
| Gross | INR 448,695,299.91 | INR 448,695,299.91 | INR 0.00 | MATCH |
| Net | INR 395,522,854.46 | INR 395,522,854.46 | INR 0.00 | MATCH |
| Employer | INR 454,911,413.80 | INR 454,911,413.80 | INR 0.00 | MATCH |
| Cost per employee | INR 951,697.52 | Not supplied as a reference metric | Not applicable | Source/governed components independently verified |

| Scope | Measure | Calculated | Reference | Difference | Result |
| --- | --- | ---: | ---: | ---: | --- |
| Company, Apr 2025 | Gross | INR 52,740,110.43 | INR 52,740,110.43 | INR 0.00 | MATCH |
| Company, Apr 2025 | Net | INR 46,035,111.16 | INR 46,035,111.16 | INR 0.00 | MATCH |
| Company, Apr 2025 | Employer | INR 53,363,392.08 | INR 53,363,392.08 | INR 0.00 | MATCH |
| Company, Jun 2026 | Employer | INR 54,664,233.35 | INR 54,664,233.35 | INR 0.00 | MATCH |
| Company, Sep 2026 | Gross | INR 54,788,660.03 | INR 54,788,660.03 | INR 0.00 | MATCH |
| Company, Sep 2026 | Net | INR 48,089,678.30 | INR 48,089,678.30 | INR 0.00 | MATCH |
| Company, Sep 2026 | Employer | INR 55,519,621.87 | INR 55,519,621.87 | INR 0.00 | MATCH |
| Engineering, Jan–Sep 2026 | Employer | INR 182,454,254.11 | Independent accepted-source sum: INR 182,454,254.11 | INR 0.00 | SOURCE MATCH; official departmental reference unavailable |
| Customer Support, Apr 2025 | Gross | INR 2,995,773.40 | Independent accepted-source sum: INR 2,995,773.40 | INR 0.00 | SOURCE MATCH; official departmental reference unavailable |
| Customer Support, Apr 2025 | Net | INR 2,868,591.55 | Independent accepted-source sum: INR 2,868,591.55 | INR 0.00 | SOURCE MATCH; official departmental reference unavailable |
| Customer Support, Apr 2025 | Employer | INR 3,070,909.23 | Independent accepted-source sum: INR 3,070,909.23 | INR 0.00 | SOURCE MATCH; official departmental reference unavailable |

All 18 company months reconcile for all three financial measures. Full-window April 2025–September 2026 totals are gross **INR 849,626,960.27**, net **INR 751,018,306.69**, employer **INR 861,586,392.42** and cumulative cost per employee **INR 1,631,792.41**. No official departmental reference is invented or copied from a future task unlock. Original workbook/working-kit copies do not contain the departmental reference worksheet; the authorized PQ-09 CSV contains company-month totals only.

The host stores a signed, private reference receipt tied to the payroll source SHA and original key SHA. The dashboard only returns reference amounts where the corresponding calculated company-month value is authorized. A department selection shows the actual reference limitation rather than a misleading PASS. Missing or invalid receipts fail closed for reference reporting while preserving independently authorized payroll metrics.

## Invalid records

Record numbers below are one-based CSV **data records**, excluding the header. No salaries or employee identifiers are included.

| Safe source reference | Period | Rule / evidence | Existing treatment |
| --- | --- | --- | --- |
| `fact_payroll.csv`, record 7341 | Feb 2026 | DQ-C03; exact duplicate of an employee/run business payload, excluding the physical item ID | Original retained; duplicate already excluded by reporting remediation |
| `fact_payroll.csv`, record 7342 | May 2025 | DQ-C03; second exact business-key duplicate | Original retained; duplicate already excluded by reporting remediation |
| `fact_payroll.csv`, record 7343 | Apr 2026 | DQ-C04; employee identity and version reference absent from the source dimension | Original retained; excluded from attributed reporting and retained as an unattributed financial exception |
| `fact_payroll.csv`, record 7344 | Dec 2025 | DQ-C04; second unresolved employee identity/version | Same exception treatment; no fabricated employee or department |

Independent CSV rules reproduce the exact accepted/excluded partition: **7,344 original = 7,340 accepted + 4 excluded**. These rows passed original ingestion; business duplicates and missing identities were already identified by subsequent warehouse/quality/reporting procedures. No new arbitrary four-row filter was introduced. The original all-recorded financial population, the valid attributed reporting population, and the two unresolved original financial exceptions remain distinct. Private audit evidence retains detailed row lineage; excluded amounts are not published, because even their small-group remainder could disclose salary information.

## Historical finance discrepancy

The original June 2026 ledger contained an **INR 18,450** excess in the earned-fixed-pay debit and corresponding net-pay credit. The current, pre-existing `PAYROLL_RUN_COMPONENT_CORROBORATION` correction verifies the linked payroll run, original balanced journal, all payroll component identities, department cost-centre evidence and every other posting component before correcting those two reporting lines. It creates no balancing entry and changes no original payroll, ledger CSV or historical database.

The current corrected reporting generation has **zero exact payroll-versus-ledger differences across all 18 months**, and DQ-C01 passes. Other original month differences arise from the four invalid payroll rows above; their reporting exclusions are independently reproduced. No PQ-09 financial value or correction rule was changed to match the reference. The global gate is still **BLOCK**, with **13 PASS / 0 FAIL / 0 ERROR / 1 NOT_EVALUATED**: the separate current AI feed remains unavailable. This does not authorize publication or certification of unrelated metrics.

## Privacy and authorization

- Each official M07–M10 minimum is independently validated as **five employees**, using the official workbook and ingested metric metadata.
- CompanyService authenticates the caller and validates the sealed reporting generation, source integrity and 24-hour verification age. Payroll additionally requires passing DQ-C01/C03/C04/C06/C12/C13/C14 and exact governed reconciliation.
- The page reuses the established authorized department partition. The small department and its necessary complement are held in **Other departments**, a stable pooled block. There is no separate small-department, employee, role, salary-component or arbitrary-SQL filter.
- Monetary observations use fixed, non-overlapping group × month blocks, persisted in the existing signed quantitative-atom store. Joint cent transfers leave each released gross/net/employer sum unchanged while allowing every individual's salary to differ; employment counts, deductions, employer contributions and prior non-salary measurements stay fixed. Unknown money families, changed inputs and overlapping replacement partitions are refused. Totals containing an unsafe block are withheld, preventing complementary subtraction.
- M10 can disclose its denominator through employer cost ÷ cost per employee. Every proposed distinct-person denominator therefore passes the **existing retained count-disclosure guard**, and approved counts enter the existing signed disclosure history. The shared PQ-06 history reader now recognizes this explicitly typed 0/1 payroll-count family; it still rejects unknown or weighted quantitative count histories. Subsequent workforce/attendance releases compose with these counts.
- September company cost per employee is legitimately restricted: its payroll count, combined with previously disclosed month-end headcount, would disclose a protected small exit remainder. Authorized narrower September rates remain visible. In the default nine-month selection, Engineering, Marketing and Other departments have authorized cost-per-employee bars; other rates retain explicit restrictions.
- The private restriction audit examined 24 withheld rate observations across six scenarios. Thirteen have a direct two-count subtraction proof involving a one-to-four-person remainder. The others fail the inherited guard's joint integer-population proof; failure to prove safety is not described as a proven direct subtraction attack. No guard was weakened to populate rates.
- The browser receives aggregates only, including hover text and tables. Employee names/IDs, payroll rows, salary-level data and private reference artifacts are never part of the page product. Plotly download controls are disabled; tables contain only authorized aggregates.

The existing local-owner launcher gains an explicit `--reuse-credential` option for verification, requiring a valid existing credential. Its default rotation remains unchanged, its loopback bind remains mandatory, and no authentication bypass or public reporting route is added.

## Dashboard inventory

| Element | Source / business question | Verification |
| --- | --- | --- |
| Four KPI cards | M07–M10, selected whole groups and months | Source-verified; M10 withheld when its derived count is unsafe |
| Monthly payroll trend | M07–M09 sums per month | Chronological gross/net/employer series; exact aggregate hover/table values |
| Department payroll comparison | M07–M09, historically attributed department groups | Three horizontal series, numerical labels and readable names |
| Employer cost per employee | Governed M10 numerator and distinct-person population | Safe department comparisons only; restricted observations explained separately |
| Reconciliation | Signed authorized PQ-09 company-month key | Exact differences and statuses; departmental reference absence explicit |
| Three findings | Recomputed from authorized selected product | No static insight contradicts filter selection |

## Three verified default-scope findings

1. Employer cost increased from **INR 43,356,745.90** in January to **INR 55,519,621.87** in September 2026, **28.05%**. This describes payroll movement, not overspending or a budget variance.
2. Engineering accounts for **INR 182,454,254.11**, **40.11%** of January–September employer cost. Cost concentration provides context, not evidence of poor departmental performance.
3. Employer contributions add **INR 6,216,113.89**, **1.39%** above gross payroll in the selected period; take-home pay totals **INR 395,522,854.46**. Gross earnings, employee take-home pay and employer cost are distinct measures.

## Three-sentence explanation for the finance head

The source contained four invalid payroll records: two exact duplicates and two records with unresolved employee references. Existing validation rules exclude these records from departmental and company reporting while retaining their original audit evidence. All 54 gross, net and employer-cost comparisons match the official monthly reference exactly; departmental values reconcile independently to source payroll, and the historical June posting discrepancy is already corrected in this reporting generation.

## Verification and preservation

Independent numerical verification: **23,551 comparisons, zero mismatches**, comprising 22,020 employee-month governed money values, 396 department M10 components, 792 department-month source/SQL values, 18 ledger comparisons, 18 official paid-population comparisons, 54 official monetary comparisons, 18 selected-scope sums, 16 authorized cost-per-employee values, 117 monthly displayed values and 102 displayed departmental amounts.

Initial pre-unlock tests: **23 passed**, exit 0. A subsequent run overlapped the independent writer and encountered a DuckDB file lock (**17 passed, 12 setup errors**, exit 1); this was an execution-order problem, not a passing run. After serializing access, **29 passed**, exit 0. The affected batch collected and passed **80 tests**, with zero failures/errors/skips, exit 0, in 174.72 seconds. After the final restricted-panel adjustment, **2 presentation tests passed**, with zero failures/errors/skips, exit 0, in 80.87 seconds; these are reruns within the affected set, not two additional unique tests. Full regression collected and passed **1,101 tests**, with **zero failures, errors or skips**, **exit 0**, in **2,410.46 seconds (JUnit)**. All 1,071 prior tests remain present; 30 PQ-09 tests were added, and no original tests were modified.

Actual Edge/Playwright acceptance passed on the final source at **1440px desktop** and **390px mobile**: four verified KPI cards; three charts with checked trace values, exact hover text and labels; department/month and empty filters; exactly three findings; exact reference status; accessible supporting tables; stacked mobile KPI cards; no clipped KPI values, numerical-label collisions or horizontal page overflow; **zero browser console errors or JavaScript exceptions**. Earlier dashboards also rendered successfully: workforce **6 charts**, attendance **8**, attrition **7** and productivity **6**. No screenshots from earlier tasks were overwritten.

- [Desktop overview](../../../docs/evidence/pq09/payroll_desktop.png)
- [Mobile overview](../../../docs/evidence/pq09/payroll_mobile.png)
- [Customer Support, April 2025, with exact values and explicit restrictions](../../../docs/evidence/pq09/payroll_department_month.png)

The browser checks use the real application navigation, including the mobile sidebar. Forced direct subpage reloads in this installed Streamlit version first probe nonexistent page-prefixed health/config URLs, producing nonfatal 404 console diagnostics before falling back to the root. That framework behavior was diagnosed rather than filtered out; the normal launcher/navigation workflow passes with error capture enabled. Mobile label collisions discovered during acceptance were corrected by labelling first/peak/latest trend observations while retaining all exact values in hover text and tables. A wholly restricted cost-per-employee panel hides its empty numeric axes.

Preservation checks confirm no missing baseline files and no changes to protected documents, original CSV/Excel inputs, original SQL, original tests, historical databases/generations, `.env`/`.env.example`, owner credential, host key or Git index. All original signed rows remain exact: 771 disclosures, 916 quantitative atoms, 888 quantitative reproofs and 162 leave partitions. After legitimate new releases and retained-history revalidation, counts are 834, 1,096, 1,181 and 216 respectively. A fresh reporting generation and its signed receipt/pointer are private runtime artifacts; no historical file was replaced.

Reproduce in the existing authorized workspace:

```powershell
.venv\Scripts\python.exe -m src.reporting_remediation --pq06-corrections
.venv\Scripts\python.exe scripts/verify_pq09.py --reference 'E:\fobes skill 2\04_Validation_Vault\unlock_PQ-09_reconciliation_answer_key.csv'
.venv\Scripts\python.exe -m src.local_dashboard --port 8529 --reuse-credential
# In a separate terminal, after verification finishes:
.venv\Scripts\python.exe scripts/capture_pq09.py
.venv\Scripts\python.exe -m pytest -q
```

Refresh creates a new generation and retains original sources, previous generations, credentials and signed history. Do not run ledger-writing verification or browser requests concurrently with tests that clone that ledger. The pre-unlock checkpoint and detailed financial audit outputs are private, ignored runtime evidence; they must not be staged. The signed reference receipt is also private. Tests are not production certification.

The initial checkpoint records the original task chronology; later verification does not depend on that temporary file. The reusable verifier can write to a fresh output folder. It always computes accepted source and governed values before reading reference values.

The final fresh-folder rerun completed with **23,551 comparisons, zero mismatches, exit 0**. All six selected financial products and their findings matched the first completed verification exactly; the official key's original SHA was unchanged. Detailed final output is private at `data/logs/pq09/final_numerical/`. Final preservation was repeated after the full regression and this rerun, with no unexpected baseline changes and all original signed rows retained.

## Historical limits and manual Git review — before M10 alignment

Official departmental reference totals are unavailable in the authorized PQ-09 key; source/SQL reconciliation is reported separately. Some M10 denominators remain protected by retained disclosure history. The global current-AI gate and formal production population approval remain unresolved and were not bypassed. No salary data, credentials, generated DuckDB files, private exports, logs or caches belong in the commit.

No Git writes are authorized. The two protected files, `.env`/`.env.example`, originals and earlier task implementations must retain their starting state; only the essential shared history-reader extension and credential-preserving launcher option are included with the new PQ-09 page, reporting, charts, tests, scripts and evidence.

## Acceptance and source deliverables

| Gate | Verdict | Basis |
| --- | --- | --- |
| Business requirements | Pass for authorized internal review | Four KPIs, monthly/department analysis, useful cost-per-employee comparisons, references, exclusions and finance communication |
| Numerical correctness | Pass | Governed/source/SQL checks and exact company-month reference matches; no monetary discrepancy remains in supported scopes |
| Dashboard completeness | Pass within authorization | All three required charts work; legitimate denominator restrictions and departmental-reference absence are explicit |
| Professional presentation | Pass | Actual desktop/mobile screenshots, readable numerical labels, functioning controls and no browser errors in the launcher/navigation workflow |
| Engineering quality | Pass | 80 affected tests, two post-correction presentation reruns, 1,101 full regression tests, source preservation and signed history checks |

Recommended source-only staging scope, after manual review:

| File | Change / purpose |
| --- | --- |
| `README.md` | Modified: link, current finance clarification and credential-preserving launch command |
| `app.py` | Modified: add payroll navigation only |
| `src/attendance_privacy.py` | Modified: recognize strictly typed, signed payroll distinct-count releases in retained history |
| `src/local_dashboard.py` | Modified: explicit reuse of a valid existing credential, retaining default rotation and loopback authentication |
| `pages/6_Payroll.py` | New: authenticated payroll page, filters, KPIs, findings and reference status |
| `src/payroll_metrics.py` | New: governed component reconciliation, source validation, exact aggregation and joint salary proof |
| `src/payroll_reporting.py` | New: existing authority/ledger integration, fixed money blocks and count-safe M10 releases |
| `src/payroll_charts.py` | New: aggregate-only charts, formatting and scoped findings |
| `src/payroll_reconciliation.py` | New: signed private reference receipt reader and three-sentence explanation |
| `tests/test_payroll.py` | New: 30 calculation, privacy, source, authentication, launcher and UI tests |
| `scripts/verify_pq09.py` | New: reproducible independent CSV/SQL/governed/reference verification |
| `scripts/capture_pq09.py` | New: actual browser/filter/mobile/previous-page acceptance and screenshots |
| `phase-2/docs/task-documentation/pq09_payroll_cost.md` | New: methodology, financial evidence, coverage and limitations |
| `docs/evidence/pq09/payroll_desktop.png` | New: actual 1440px dashboard |
| `docs/evidence/pq09/payroll_mobile.png` | New: actual 390px dashboard |
| `docs/evidence/pq09/payroll_department_month.png` | New: scoped exact-value and restriction evidence |
| `docs/evidence/pq09/verification.json` | New: compact aggregate acceptance results and deliverable hashes |

These 17 files are source/evidence deliverables. Runtime generations, signed reference receipts, baseline scripts, detailed audit outputs, JUnit XML, temporary verification helpers, logs, caches and credentials remain ignored local artifacts. Pre-existing changes to the two protected documents and `.env.example` are outside PQ-09 and must not be included in its staging list. No stage, commit, push, merge, reset, branch switch or pull-request operation was performed.

## Files changed in the final corrections run

The earlier staging list describes the original PQ-09 implementation. This corrections run changes only the following deliverables:

| File | Reason |
| --- | --- |
| `src/payroll_metrics.py` | Validate historical role joins and compute fixed complementary role pools using governed payroll components |
| `src/payroll_reporting.py` | Append signed role-refinement proofs, release filtered role aggregates, explain M10 refusals and check larger pooled alternatives |
| `src/payroll_charts.py` | Add the grouped role chart, wrapped titles, currency hover values and a separate mobile legend |
| `pages/6_Payroll.py` | Show the role section and exact table, precise department rate reasons and authorized larger-aggregate guidance |
| `tests/test_payroll.py` | Add controlled history, pooling, complement, replay, reconciliation and rendering regression coverage; update four-chart acceptance |
| `scripts/verify_pq09.py` | Independently reconcile role history and money; reuse the existing signed reference without reopening or rewriting the answer key |
| `scripts/capture_pq09.py` | Check four charts, role values/tables, filters, phone layout and legend/bar overlap |
| `phase-2/docs/task-documentation/pq09_payroll_cost.md` | Record individual root causes, implementation, changed availability, evidence and limits |
| `docs/evidence/pq09/corrections/payroll_desktop.png` | New actual 1440px dashboard capture |
| `docs/evidence/pq09/corrections/payroll_mobile.png` | New actual 390px dashboard capture |
| `docs/evidence/pq09/corrections/payroll_department_month.png` | New filtered dashboard and exact role/department table capture |
| `docs/evidence/pq09/corrections/payroll_roles_desktop.png` | New desktop role-chart detail |
| `docs/evidence/pq09/corrections/payroll_roles_mobile.png` | New phone role-chart detail |
| `docs/evidence/pq09/corrections/verification.json` | Compact final correction verification and deliverable hashes |

Private evidence, JUnit XML, scripts used for investigation, the new reporting generation and signed runtime ledger additions remain under ignored `data/` paths. The original PQ-09 screenshots and verification JSON are retained. Pre-existing changes to `README.md`, `app.py`, `src/attendance_privacy.py`, `src/local_dashboard.py`, `docs/company_data_remediation.md`, `.env.example` and the PQ-04 evidence are preserved from the starting workspace. No earlier PQ implementation, original source, official metric SQL/dictionary, protected test, original database, credential, reference receipt or Git index is changed by this corrections run.

## Historical correction acceptance — before M10 policy alignment

**Ready for manual internal review.** The current dashboard has four charts, including **Payroll Cost by Role**, with **31 authorized role groups: 21 named roles and 10 fixed pools** in the default period. No default role-money group is unavailable. Individual pool members and role cost-per-employee denominators remain unreleased. Historical role attribution and the existing month/department controls apply throughout.

### Financial before/after

| Default January–September 2026 measure | Before corrections | After corrections |
| --- | ---: | ---: |
| Gross Payroll | INR 448,695,299.91 | INR 448,695,299.91 |
| Net Payroll | INR 395,522,854.46 | INR 395,522,854.46 |
| Employer Cost | INR 454,911,413.80 | INR 454,911,413.80 |
| Company Cost Per Employee | INR 951,697.52 | INR 951,697.52 |

The authorized company denominator is **478 distinct verified payroll employees** over the selected nine months. No monthly or departmental rates are averaged. All 54 company-month monetary reference comparisons remain exact, and selected company totals remain **MATCH**, with INR 0.00 differences across gross, net and employer cost. Department values retain independent source/SQL reconciliation; no official departmental reference exists in the retained receipt. The four exclusions remain two exact duplicates and two unresolved employee references; all **7,340 accepted payroll items** remain represented exactly once in the role attribution.

Every monetary total and all three numerical findings match the prior evidence in all six checked filter scenarios. Only two full-window rate availabilities change, as explained above; the seven default-period restrictions remain genuine.

### Completed verification

| Check | Final result | Evidence |
| --- | --- | --- |
| Targeted affected tests | **90 passed**, 0 failures/errors/skips, exit 0 | `data/logs/pq09_corrections/targeted_final.xml` |
| Complete repository regression | **1,111 passed**, 0 failures/errors/skips, exit 0; 2,156.129 seconds in JUnit | `data/logs/pq09_corrections/full.xml`, `full_result.json` |
| Independent source/governed/SQL/reference verification | **26,968 exact comparisons, 0 mismatches**, exit 0 | `data/logs/pq09_corrections/numerical/independent.json` |
| Actual-company browser | **Pass**, exit 0; 1440px and 390px; four payroll charts; filter, empty selection, exact table and reference checks | `data/logs/pq09_corrections/browser_final/checks.json` |
| Browser presentation and prior dashboards | **0 browser errors**, no chart-label collisions, no role-legend/bar overlap, no page overflow or KPI clipping; all four earlier dashboards pass | Same browser evidence and five new screenshots |
| Post-regression preservation | **Pass**; no missing baseline files or unexpected changes; every original signed row retained; credentials, reference and Git index unchanged | `data/logs/pq09_corrections/preservation.json` |
| Whitespace | `git diff --check`: exit 0 | Existing CRLF warning concerns the untouched pre-existing company-remediation document |

Final test commands (PowerShell, project directory):

```powershell
.venv\Scripts\python.exe -u -m pytest tests/test_payroll.py tests/test_attendance_privacy.py tests/test_workforce_dashboard.py tests/test_workforce_app.py -q --junitxml=data/logs/pq09_corrections/targeted_final.xml
.venv\Scripts\python.exe -u -m pytest -q --junitxml="E:\Fobes skill\Data Analyst\data\logs\pq09_corrections\full.xml"
```

The complete suite was launched through the ignored `run_full.py` evidence wrapper, which records that exact pytest argument list, start/finish times, exit code and parsed JUnit counts in `full_result.json`. Targeted counts are a subset of the full suite, not additional unique coverage.

Other completed verification commands:

```powershell
.venv\Scripts\python.exe -m src.reporting_remediation --pq06-corrections
.venv\Scripts\python.exe -u scripts/verify_pq09.py --output data/logs/pq09_corrections/numerical
.venv\Scripts\python.exe -m src.local_dashboard --port 8529 --reuse-credential
.venv\Scripts\python.exe -u scripts/capture_pq09.py --evidence data/logs/pq09_corrections/numerical/independent.json --output data/logs/pq09_corrections/browser_final --screenshots docs/evidence/pq09/corrections
```

The independent verifier reused the existing signed reference; the answer key and reference receipt were not changed. Browser and ledger-writing verification completed before the full regression. Interim rendering issues were corrected and the final verdict uses fresh, completed targeted and browser reruns. Original failed-run diagnostics remain in ignored evidence.

### Remaining limits and status

The seven named default-period M10 rates remain withheld for the individually verified historical count reasons above. Their pooled alternative also fails the retained-history guard; the authorized company and other available group rates remain useful larger aggregates. Small role members are available only through their fixed pools. Role cost per employee is not released. Official departmental reference values remain unavailable; internal source/SQL reconciliation is exact.

No regressions were detected in the completed checks. This remains **authenticated internal review, not production certification**: the inherited formal M10 population approval is still pending and the current-AI dependency remains `NOT_EVALUATED`, with the global gate `BLOCK` (13 PASS / 0 FAIL / 0 ERROR / 1 NOT_EVALUATED). These existing business limitations were not bypassed. The local dashboard remains available at `http://127.0.0.1:8529`.

The compact current acceptance record is `docs/evidence/pq09/corrections/verification.json`. No commit, stage, push, PR, merge, branch switch or project-file deletion was performed. All Git publication decisions remain with the user.

## Current M10 policy alignment acceptance — 29 October 2026

**Ready for manual internal review: 10/10 default department groups show actual cost-per-employee values.** The monthly M10 table contains all 90 default group/month observations; multi-month selected-period values are labelled as an extension. The official formula, five-employee minimum, validated population and historical employee-key attribution are unchanged. No default department-specific M10 restriction remains.

### Financial reconciliation

| January–September 2026 measure | Before policy correction | After policy correction |
| --- | ---: | ---: |
| Gross Payroll | INR 448,695,299.91 | INR 448,695,299.91 |
| Net Payroll | INR 395,522,854.46 | INR 395,522,854.46 |
| Employer Cost | INR 454,911,413.80 | INR 454,911,413.80 |
| Company Cost Per Employee | INR 951,697.52 | INR 951,697.52 |

All **54** company-month monetary comparisons against the unchanged signed reference remain exact. Selected company reconciliation remains **MATCH**, with **INR 0.00** differences in gross, net and employer cost. The company denominator remains 478 distinct verified people. All six independent filter scenarios preserve monetary totals, all three numerical findings and role-level results from the earlier correction evidence. The four exclusions remain two exact duplicates and two unresolved employee references; all 7,340 accepted records remain represented exactly once.

### Completed checks

| Check | Completed result | Evidence |
| --- | --- | --- |
| Controlled M10 unit checks | 6 passed, exit 0; subset of targeted/full coverage | `data/logs/pq09_m10_policy/m10_units_final.xml` |
| Affected payroll/privacy/app tests | **97 passed**, 0 failures/errors/skips, exit 0 | `data/logs/pq09_m10_policy/targeted.xml` |
| Complete pytest suite | **1,118 passed**, 0 failures/errors/skips, exit 0; JUnit duration 1,946.957 seconds | `data/logs/pq09_m10_policy/full.xml`, `full_result.json` |
| Independent source/governed/SQL/reference verification | **28,008 exact comparisons, 0 mismatches**, exit 0; includes 300 monthly numerator, 300 monthly denominator and 300 monthly ratio checks across six scenarios | `data/logs/pq09_m10_policy/numerical/independent.json` |
| Actual payroll ambiguity proofs | Two eligible alternative allocations for **each of 7,340 payroll records**, plus exact small-cohort payroll counterexamples for all seven old refusals | `individual_salary_witness_summary.json`, `salary_witnesses_private.json` in the private evidence folder |
| Actual-company browser | **Pass**, exit 0; ten rates at both 1440px and 390px, exact values, monthly M10 table, date/department/empty selections, reference MATCH and all four earlier dashboards | `data/logs/pq09_m10_policy/browser/checks.json` |
| Browser presentation | **0 browser errors**; no page overflow, KPI clipping, chart-label collisions or role-legend/bar overlap; screenshots visually inspected | Five new screenshots under `docs/evidence/pq09/m10_policy/` |

Earlier dashboard default metrics are unchanged from the prior browser evidence. Targeted tests are a subset of the complete suite; the counterfactual allocation checks and numerical comparisons are separate evidence, not additional pytest test counts.

Commands used (PowerShell from the project directory):

```powershell
.venv\Scripts\python.exe -u -m pytest tests/test_payroll.py tests/test_attendance_privacy.py tests/test_workforce_dashboard.py tests/test_workforce_app.py -q --junitxml=data/logs/pq09_m10_policy/targeted.xml
.venv\Scripts\python.exe -u -m pytest -q --junitxml="E:\Fobes skill\Data Analyst\data\logs\pq09_m10_policy\full.xml"
.venv\Scripts\python.exe -u scripts/verify_pq09.py --output data/logs/pq09_m10_policy/numerical
.venv\Scripts\python.exe -m src.local_dashboard --port 8529 --reuse-credential
.venv\Scripts\python.exe -u scripts/capture_pq09.py --evidence data/logs/pq09_m10_policy/numerical/independent.json --output data/logs/pq09_m10_policy/browser --screenshots docs/evidence/pq09/m10_policy
```

The complete pytest command ran through the ignored `run_full.py` wrapper, which records its exact argument list, exit code, start/finish times and parsed JUnit counts. Browser/ledger-writing verification finished before the full regression. The answer key was not reopened; the existing signed reference was validated and reused without modification.

### Remaining limits and preservation

There are **no remaining default M10 department restrictions**. Genuine under-five monetary blocks and unsafe financial complements remain withheld. The existing Other departments and small-role pools remain fixed; individual pool members cannot be selected. Role cost per employee remains outside the released view. Small employment-count remainders may be inferred from the newly authorized ratios; uncertainty about every such count was the additional engineering requirement that was removed, and is not claimed as an official M10 guarantee. No individual payroll route is added.

Post-regression preservation is recorded in `data/logs/pq09_m10_policy/preservation.json`. It checks every baseline source file and old database, all original signed history rows, official instruction HTML hashes, credentials, reference receipt and Git index. Only the eight PQ-09 source/documentation/test files listed above change; prior evidence remains exact. Fresh screenshots and compact acceptance evidence are added separately under `docs/evidence/pq09/m10_policy/`.

No regressions were detected in the completed checks. This remains authenticated internal review; unrelated global AI-feed and production-certification limits are unchanged. The dashboard remains running at `http://127.0.0.1:8529`. No commit, stage, push, PR, merge, branch switch or project-file deletion was performed. Git operations remain with the user.
