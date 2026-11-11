# PQ-06 Attendance & Leave Trends

The application adds **Attendance & leave trends** to the existing Streamlit
navigation. Company and synthetic modes remain separate. The page reads only
authenticated aggregate services, never warehouse tables or user-supplied SQL.
The 28 official definitions and Phase 1 services are unchanged.

## Measures and grain

All attendance inputs originate at supplied employee-month grain. Published
comparisons use department-month cells and component-based period rollups.

| Output | Definition and source | Denominator / contributor policy |
| --- | --- | --- |
| Attendance rate | Official M13: `(SUM(present_days)+0.5*SUM(half_days_unpaid))/SUM(scheduled_days)` | Employee scheduled days; five distinct contributors minimum |
| Late-arrival rate | Official M14: `SUM(late_arrivals)/SUM(present_days)` | Present days; five distinct contributors minimum |
| Late-arrival events | M14 numerator, `SUM(late_arrivals)` | Event count, not a rate; joint minimum/inference checks |
| Recorded overtime hours | `SUM(fact_attendance_monthly.overtime_hours)` | Exact DECIMAL; attendance hours, not payroll-paid hours or overtime pay |
| Approved leave days by request start month | `SUM(fact_leave.days)` for exact status `Approved`, grouped by start month, source-key department, and leave type | Recorded duration; five distinct contributors minimum and quantitative disclosure checks |
| Calendar context | Count each supplied calendar date once by month | Calendar days, independent of employee counts and department selection |

Work-from-home is already included in present days. Paid leave is not present.
Ratios use summed numerators and denominators; employee percentages and
department rates are never averaged. No M11/M15 substitution is used and no
new official metric ID is registered.

Attendance joins use the supplied `employee_key`, `department_id`, and month-end
`date_key`. Leave joins to the unique employee version by `employee_key`, then
to `dim_department`; `leave_type_code` joins to `dim_leave_type`. Facts are
aggregated independently; attendance is never joined to multiple leave requests.
Duplicate employee-month attendance, conflicting identities, duplicate dimension
keys, invalid periods, negative inputs, or unsupported precision fail closed.

## Leave semantics and exceptions

The entire recorded duration is assigned to the **request start month**, including
cross-month requests. Pending, Rejected, and Cancelled requests are excluded.
These are approved requests, **not leave taken**. Future end dates do not prove
future attendance or historical leave consumption.

The source employee key supplies request-start department attribution. An end
date crossing the version boundary does not establish a department for each day
of leave. Invalid start attribution, conflicting endpoint keys, and unresolved
source warnings withhold affected leave aggregates. The implementation does not
allocate days across months or silently repair durations.
An approved request without a start date refuses the product because its filter
scope cannot be established; missing recorded duration remains unavailable.

The correction review found seven maternity requests with recorded durations of
130 days across 182 calendar days (26 weeks). All contain exactly 130 weekdays;
company-calendar working days range from 121 to 129. Their 34-day total difference
reflects flagged company holidays. The leave policy specifies 26 weeks but does
not establish a holiday-deduction rule. Recorded durations remain unchanged;
`remediation.leave_duration_review` retains the independent comparators and dates.

Nine requests cross employee-version ends. Every affected interval has contiguous
history in the same department. `reporting_history.leave_department_segments`
records exact version/date coverage; `leave_department_allocation` retains one
recorded duration per request and department, without calendar-proportional splits.
The two previously corrected reversed endpoint pairs have their obsolete warning
status resolved only after checking their correction audit and matching date keys.

## Working days, holidays and long weekends

The company observation window is **April 2025 through September 2026**. Counts
and verification focus on this window. `dim_date.is_working_day`, `is_weekend`,
and `is_holiday` supply the classifications. Their consistency is checked against
the dictionary's Saturday/Sunday weekend rule and Monday-Friday/non-holiday
working-day rule. Weekend holidays are counted as flagged holidays but are not
subtracted twice from working days.

A long weekend is **at least three consecutive verified non-working calendar
days containing at least one source-flagged holiday**. Complete working-day
boundaries on both sides are required. Filtering uses surrounding calendar
records so a run crossing a month boundary is retained. Monthly indicators count
runs **overlapping** a month; their sum is not a distinct-run count.

Missing dates, NULL/unrecognised/contradictory flags, and derived forecast dates
are unavailable. They cannot bridge a run or certify a holiday. A month with
unknown dates has unavailable working-day/holiday/weekend/run counts. Individual
verified holidays can still be identified without claiming complete coverage.
The forecast extension has 90 unknown holiday flags and 64 unknown weekday
working-day flags; these are never treated as verified future schedules.

Regional holiday applicability is not available in the supplied dataset. The
calendar contains company-level holiday indicators but does not specify which
holidays apply to individual states, offices, or employees. Therefore, holiday
and working-day analysis uses the supplied company calendar. Region-specific
holiday calculations cannot be independently verified.

The allowlisted CSV and workbook source headers were inspected. Holiday
indicators occur only in `dim_date`. Employee work locations and location/state
mappings do not supply holiday applicability. No regional records or holiday
names are invented. Positive holiday flags do not establish complete regional
coverage, even though source indicators are populated through December 2026.

Regional support requires an employer-approved relationship between holiday dates
and applicable offices, states or employee schedules, with effective dates and
source provenance. An optional reference table could store that relationship after
verification. A government calendar alone cannot establish this company's policy.

The read-only comparison independently confirms that 7,115 of 7,339 reporting
employee-month schedules equal full-month calendar working days, 224 are lower,
and none are higher. Calendar counts describe a full company month; recorded
schedules describe individual exposure and may reflect partial months or other
unspecified scheduling rules. The difference alone does not prove its cause.
**M13 always retains recorded employee scheduled days.**

## Corrections and lineage

Corrections are opt-in (`--pq06-corrections`) in a new immutable remediation
generation. Original CSV/workbook inputs, warehouse schemas and prior generations
remain unchanged. `remediation.events` records field-level before/after values,
rules and corroborating evidence. Runtime rules do not read validation keys.

| Issue | Treatment |
| --- | --- |
| June payroll posting | Independently mapped payroll components identify one earned-pay debit and its paired net-pay credit overstated by INR 18,450. Existing fields are corrected only when all other components, payroll arithmetic, period/run linkage and journal balance corroborate the pair. No balancing entry is inserted. |
| AI feed | Original 430-row mixed-feed quarantine is retained. Per-date contract validation recovers 425 original September records into a historical-only table; five off-cohort records retain full evidence and reasons why correction is unsupported. 430 = 425 historical + 5 quarantined at the recovery stage. Historical anomaly scores remain separate. No deployable model or fresh eligible predictions were established. The final completion study below adds a separate, unapproved research baseline. |
| Attendance warnings | 81 exit-month records retain identical quantities. Only termination-period-label warnings with matching identity, historical department, exit-month bounds and exact scheduled working days through exit are resolved. Four genuinely post-exit-month facts remain excluded and preserved. Other warning categories are not cleared. |

June employer cost and corrected salary expense both equal INR 54,664,233.35.
The original expense is INR 54,682,683.35. The two corrected journal fields are
JL-005614 debit INR 19,891,524.18 to INR 19,873,074.18 and JL-005643 credit
INR 47,061,928.45 to INR 47,043,478.45. The generic component rule contains no such
identifiers or expected amounts. All 18 reporting months reconcile.

Current attrition eligibility requires an as-of date within seven days of evaluation;
anomaly scoring must be within 24 hours of load/evaluation. Future timestamps are
ineligible. Recovered historical records keep their original dates and cannot
satisfy either current-feed requirement merely because verification is refreshed.

The five March rows have internally consistent date keys and pass the contracts
when validated as a separate date cohort. They remain the identified stale
contamination of the supplied single-snapshot feed. No source batch identifier or
scoring-run provenance establishes a separate verified March run, and their correct
replacement dates or scores cannot be inferred. Their original values remain in
the restricted cohort review and original quarantine; they are not labelled as
contract-invalid individual predictions or promoted into a verified scoring batch.
The recovered September cohort is source-supplied history, not model certification.

## Reviewed leave records

All seven recorded durations remain 130 days: each span is 182 calendar days and
130 weekdays. The comparison below uses independently counted company working days;
the difference does not establish an incorrect entitlement.

| Request | Recorded days | Company working days | Difference | Treatment |
| --- | ---: | ---: | ---: | --- |
| LR-000364 | 130 | 126 | 4 | Retain recorded; holiday deduction policy unavailable |
| LR-000752 | 130 | 129 | 1 | Retain recorded; holiday deduction policy unavailable |
| LR-001275 | 130 | 122 | 8 | Retain recorded; holiday deduction policy unavailable |
| LR-001343 | 130 | 121 | 9 | Retain recorded; holiday deduction policy unavailable |
| LR-001494 | 130 | 129 | 1 | Retain recorded; holiday deduction policy unavailable |
| LR-002445 | 130 | 124 | 6 | Retain recorded; holiday deduction policy unavailable |
| LR-002447 | 130 | 125 | 5 | Retain recorded; holiday deduction policy unavailable |

The nine version crossings are contiguous and remain in the same department.
Their recorded days before and after review are identical:

| Request | Department | Before to after days |
| --- | --- | ---: |
| LR-000364 | D08 | 130 to 130 |
| LR-000606 | D01 | 6 to 6 |
| LR-000650 | D03 | 2 to 2 |
| LR-001056 | D06 | 3 to 3 |
| LR-001405 | D04 | 3 to 3 |
| LR-001756 | D01 | 8 to 8 |
| LR-002445 | D07 | 130 to 130 |
| LR-002621 | D01 | 5 to 5 |
| LR-003259 | D01 | 3 to 3 |

## Authorization, privacy and quality

`CompanyAttendanceService` composes existing owner authentication, 24-hour
freshness, source lineage and signed artifact checks. PQ-05 authorization alone
does not authorize attendance. Legacy generations retain their original full
gate; generated demonstration data still requires all 14 checks to pass.

Corrected generations require explicit checks C04, C05, C06, C10, C12 and C13,
plus the authenticated quantitative privacy boundary. These cover references,
post-exit attendance, unpaid-leave consistency, SCD validity, attendance-period
consistency and genuine verification freshness. The source dependency scope is
compatible with the playbook's optional whole-pipeline critical-stop policy.
The original B5 full-quality gate is unchanged. A visible global status prevents
scoped attendance review being mistaken for full-company approval. Corrected
reporting has 13 PASS / 0 FAIL / 1 NOT_EVALUATED, with global BLOCK: C01 passes;
C11 remains NOT_EVALUATED because current AI feeds are unavailable.

The company policy uses a fixed, server-controlled partition rather than requiring
identical complete individual profiles. Small departments are combined into an
opaque stable group. Every supported month range or department selection is a
union of the same disjoint employee-month atoms. Counts from multiple records
never substitute for five distinct employees.

For each attendance atom, exact integer witness worlds preserve component
equations sufficient for every supported weighted roll-up while varying each protected individual's present,
unpaid-half-day, scheduled and late values and applicable rates. Employment dates
bound possible schedules by calendar dates; employee schedules are not assumed to
equal company working days. Solver candidates are independently checked as integers
and constructively decomposed into the actual population. Boundary rates and
cross-metric combinations that fix individual values are withheld. In particular,
M14 can remain unavailable alongside a safe M13 when their joint components would
force every unpaid-half-day count to zero. Timeouts and unsupported values fail closed.

Overtime uses exact tenths of an hour and leave uses integer recorded-day totals.
At least five positive contributors and multiple feasible individual allocations
are required; a five-person all-minimum sum is unsafe. Company-level leave uses
fixed Casual Leave, Sick Leave and Other leave types groups. Department-filtered
leave uses a fixed refinement whose independently safe blocks and complementary
remainder all retain the contributor minimum and integer uncertainty. A filter
splitting the protected remainder is withheld. Values
are never totalled from only the safe subset of a suppressed selection.

All prior workforce count disclosures remain in the same persistent ledger.
Their employment/demographic attributes are held fixed in every numeric witness;
unknown disclosure families fail closed. New quantitative constraints are appended
in `pq06_quantitative_atoms` and covered by the combined signed receipt. Overlapping
changed partitions or changed source values cannot reuse an old authorization.
Changed proof code requires joint revalidation and an append-only signed reproof;
original atom rows are never replaced. An extension which fails final revalidation
cannot add observations: only original observations that still validate may be
replayed. Source corrections therefore cannot silently enable temporal
differencing across rebuilds. Repeated selections reuse the same reserved atoms.

The guarantee concerns reconstruction of individual measurements from supported
aggregate outputs and recorded historical disclosures. It does not claim anonymity,
differential privacy, or protection against arbitrary external knowledge. Source
request dates, employee records, contributor membership and private proof components
are never returned to the browser. Unapproved components and schedule-comparison
counts are masked. Warning, missing-input, missing-period and zero-denominator
restrictions continue to apply independently of the privacy proof.

## Dashboard and insights

Five KPI cards, monthly and department attendance, monthly/department late events
and rates, recorded overtime, approved leave by type/month, and a company-calendar
chart/table all follow the established navy/blue/orange design. Holiday diamonds
and long-weekend shading are calendar markers, not daily attendance points.
Calendar context is unchanged by a department filter; personal measures and
their numerical insights follow both date and department selections.

Three unusual months are selected by largest absolute consecutive month-over-month
attendance percentage-point change; chronological order breaks ties. Same-month
prior-year comparisons are added only when both authorized selected observations
exist. Fewer than three valid comparisons are explained. Missing observations
cannot be bridged. Calendar context is descriptive and does not establish causes.
No daily heatmap is constructed from monthly observations.

When a selected-period KPI is withheld but a finer output is independently
authorized, the card displays only that observation: the latest authorized
monthly late-arrival rate is labelled with its month and selected department
scope; overtime is labelled with its authorized department and month. Each card
states that the observation is not the selected-period company total. These
fallbacks are selected from the service-authorized monthly and department-month
payloads, and only from cells whose calculation status is `AVAILABLE`. No partial
total, zero substitution, or new privacy exception is introduced. If no such cell
exists, the card remains unavailable with the calculation/privacy explanation.

Rate-axis labels use two decimal places in percentage units so close observations
do not repeat rounded whole-percent ticks. The monthly late-rate chart keeps
`connectgaps=False`; a separate status strip marks privacy-restricted months with
an X and source/calculation-unavailable months with an open circle. Both markers
are categorical status indicators, not rate values. Their hover text retains the
specific status explanation. Missing periods are therefore not presented as
privacy suppression, and the line never bridges a restricted or unavailable
month.

## Final dashboard correction audit, 26 October 2026

The official working kit's `02_Task_Playbook.html`, PQ-04, requires the dictionary
minimum group size; M13 and M14 both specify five. PQ-06 requires visible monthly
and department attendance, late-arrival, overtime and leave trends, holiday context,
a department filter and three numerical insights. It does not prescribe whole-chart
suppression, identical individual profiles, positive-contributor scalar witnesses,
or the exact historical partition scheme. Those are implementation decisions.
Authentication, source checks, the five-person minimum, historical protection and
necessary differencing safeguards remain enforced under the owner's instructions.

The actual late-event defect forced **every target employee** to have positive
present days in a witness, rather than maintaining five positive contributors.
One-day employment intervals then falsely fixed every attendance field and denied
otherwise safe Engineering cells. For populations above five, the corrected proof
keeps five other contributors positive and allows the target to vary. Populations
of exactly five still require all five positive. Source quantities and formulas
are unchanged.

A candidate relaxation which scaled only one department's hidden attendance
components was rejected: it preserved that native ratio but changed weighted
company ratios. The final implementation retains fixed components so every
supported date/department union preserves the same release equations. Candidate
reproof history remains intact; failed extensions cannot authorize new outputs.
The corresponding cross-filter counterexample is a regression test.

The old proof-code binding also prevented safe approvals from expanding after a
correction. Signed `pq06_quantitative_reproofs` now record joint revalidation without
rewriting original atoms. Signed `pq06_leave_partitions` retain safe department
blocks and a complementary remainder. Unknown count histories, changed source
fingerprints, overlapping source partitions and receipt tampering still fail closed.

| Authenticated scope | Attendance | Late events | Late rate | Recorded overtime | Approved days |
| --- | ---: | ---: | ---: | ---: | ---: |
| Customer Support, April 2025 | 95.2012% | 51 | 5.5375% | 239.0 hours | 42 |
| All authorized groups, January-September 2026 | 93.9104% | 4,918 | Privacy restricted | Privacy restricted | 3,855 |

The displayed values reconcile independently to the recorded source components;
hidden components are not published as additional observations. M13 retains
scheduled employee-days, M14 retains present days, and approved leave retains
recorded durations attributed through the supplied employee key and request
start month.

The company late rate remains restricted because its denominator, combined with
existing attendance and late disclosures, can fix individual unpaid-half-day
values in zero-half-day atoms. July and September 2026 company monthly rates are
safe after the one-day contributor defect is corrected. September 2026 is the
latest authorized month; its 7.1404% late-arrival rate is a month-scoped
observation, not a January-September company rate. Other monthly gaps remain
explicit. Full-period company overtime would expose an all-zero residual after
subtracting already-authorized department observations. These are valid recorded
inputs, not missing data or calculation failures. Selecting Customer Support,
Human Resources, Finance & Accounts and Operations & IT safely reports their
combined recorded overtime; the dashboard never presents it as an all-company total.
For the default January-September 2026 view, the late-rate card shows the latest
authorized company-scope monthly observation: September 2026, 7.1404%. The overtime
card shows one independently authorized department-month observation: Operations
& IT, September 2026, 174.0 recorded hours. Both cards identify their month and
scope, and explicitly state that the observation is not the selected-period
company total. They are not added together or substituted for the restricted totals.

All eight charts have numerical labels, preserved hover details and safe gaps.
Department late events use horizontal bars with the original order and full names.
When combined overtime is restricted, independently authorized department lines
appear in separate panels within the same chart. Leave labels show safe segments
and authorized totals. Calendar counts and flagged dates remain independent of
personal measures. On narrow screens, monthly charts show spaced data labels;
all observations remain available through hover/tap and the calendar table.
Department charts retain all labels. There is no page-level horizontal overflow.

### Official PQ-06 checklist

| Requirement | Assessment and evidence |
| --- | --- |
| Monthly attendance rate | Present; M13 component-based numerator over scheduled employee-days. Monthly unavailable values remain gaps. |
| Departmental attendance comparisons | Present; selected-period rates use summed components, not averages of rates. |
| Late-arrival counts and rates | Present as separate M14 event counts and late check-ins / present days; rate chart distinguishes restricted and source/calculation-unavailable periods. |
| Overtime reporting | Present as recorded attendance hours, not payroll-paid hours or pay; unsafe company totals use labelled authorized department-month observations only. |
| Approved leave by type | Present by request-start month and safe type groups; approved requests are not represented as leave taken. |
| Denominators and aggregation grain | M13 uses scheduled days; M14 rate uses present days. Employee-month inputs roll up from additive components; department and period rates are recomputed from sums. |
| Holiday and long-weekend context | Present from verified company-calendar flags, with cross-month runs and incomplete-boundary checks; regional applicability remains unavailable. |
| Three unusual months | Ranked by largest absolute consecutive monthly M13 percentage-point changes. The default company evidence is April 2026 (93.35%, -1.09 pp), September 2026 (95.19%, +0.94 pp), and February 2026 (94.12%, +0.83 pp). |
| Three numerical business insights | Each includes the observed rate and change, prior month, calendar working-day/flagged-holiday context where complete, and a reasonable attendance-record-review interpretation. Calendar context is explicitly a possible factor to investigate, not a causal finding. |
| Date and department filters | Present; both feed every personal measure, chart, insight and authorized fallback. Calendar scope is explicitly company-wide and independent of department selection. |
| Definitions and source reconciliation | Definitions retain M13/M14 and source-grain semantics; independent SQL reconciliation covers all released measures, leave groups and calendar counts across seven authenticated selections. |
| Privacy and authorization | Authentication, source checks, minimum five distinct contributors, fixed complementary groups, signed historical disclosure checks and source-change protections remain enforced. No suppressed company value is replaced by a partial total or zero. |
| Numerical chart labels | Present; percentage axes now use two-decimal percentage ticks. Unavailable monthly late-rate points have explicit status symbols and are not connected across. |
| Professional and responsive presentation | Eight-chart structure retained; KPI cards reflow to two columns on narrow screens, chart labels are spaced for phones, and the page remains stacked without horizontal overflow. |

`scripts/verify_pq06_final.py` reconciles every released measure, leave-type value
and calendar count in seven authenticated selections against independent SQL,
including Engineering January-August 2026.
`scripts/capture_pq06_final.py` checks invalid-token refusal, both requested selections,
Engineering's authorized leave total, desktop/mobile
labels, phone stacking, long date selections, horizontal department bars and browser
errors. Current release verification evidence is under
`data/logs/pq06_release_20261026/`; earlier correction evidence remains under
`data/logs/pq06_final/`.

The original test
`test_actual_company_adapter_authorizes_only_safe_values_and_filters` assumed
Engineering leave must always be unavailable. The failure was reproduced before
editing it. Official PQ-04 requires a minimum group size of five; PQ-06 requires
working leave reporting, not blanket department suppression. Engineering's
January-August 2026 total is independently reconciled to **1,131 days**, from 149
distinct contributors across 24 month/type cells. The smallest Engineering cell
has seven contributors; every associated protected remainder has at least nine.
The release audit validates all 162 historical leave partitions and exhaustively
checks 55,296 department-filter cases. Permitted selections are unions of fixed
blocks, so combinations and subtraction cannot split protected remainders.
Integer contributor witnesses preserve multiple possible per-person allocations.

The existing test identity is preserved. Its obsolete `None` assertion is replaced
with independent SQL, contributor-threshold, authorization-status and leave-type
sum assertions. New tests retain actual small-group and complementary-filter
restrictions, enumerate synthetic filter combinations against historical counts,
and refuse changed-source disclosures against an existing ledger. The privacy
implementation is unchanged by this test correction. This is a documented
expectation correction after disclosure-risk review, not a relaxed privacy rule.

Earlier correction verification: **192 passed / 1 failed / 0 errors / 0 skipped** across the
193-test focused reporting, privacy, source-remediation, workforce and dashboard
regression (`acceptance.xml`, exit 1). The one failure is the unchanged blanket
Engineering leave assertion above. The final calculation/privacy unit run has
**85 passed**, exit 0. The earlier repository-wide run had **1,012 passed / 1 failed**;
it predates the final privacy tightening and presentation refinements and is not
claimed as a final-source full-suite pass. An intermediate run interrupted by
code changes triggered the expected artifact-integrity refusals; it is retained
as historical evidence, not acceptance.

Earlier independent verification has **2,049 comparisons / zero mismatches** over
six authenticated selections (`independent_verified.json`). The final browser
run verified five cards and eight charts at 1440px and 390px, both requested
selections and an 18-month phone selection, with zero detected data-label
collisions, zero page overflow and zero browser errors (`visual_final/checks.json`).
That earlier preservation check verified all 624 prior workforce disclosures and all 306 original
quantitative atom rows unchanged, intact signed history, unchanged original
sources/database/SQL/existing tests at that stage/prior generations, both protected documents
and the Git index (`preservation_final.json`). The authenticated local dashboard
is running on `127.0.0.1:8501` with the refreshed immutable generation.

### Release verification, 26-27 October 2026

Evidence for the test-expectation correction is retained separately under
`data/logs/pq06_release_20261026/`. The original one-test run reproduced the
obsolete assertion (1 collected, 1 failed, exit 1). After the documented correction,
the same test passed first (1 collected, 1 passed, no failures/errors/skips,
exit 0), before the affected and full-regression runs.

Independent authenticated SQL verification passes **2,191 comparisons with zero
mismatches** across seven selections (`independent.json`). The additional selection
is Engineering January-August 2026. It returns 94.5358% attendance, 1,646 late events,
6.7848% late rate and 1,131 approved leave days; overtime remains legitimately
restricted. Customer Support April 2025 returns 95.2012%, 51, 5.5375%, 239.0 hours
and 42 days. The company January-September 2026 selection returns 93.9104%, 4,918
late events and 3,855 days; the two company restrictions explained above remain.

The fresh authenticated browser run passes at desktop 1440px and mobile 390px,
including all five cards, all eight charts, numerical labels, horizontal department
bars, department/date filters, three numerical insights, source holiday calendar,
safe department overtime panels and an 18-month phone selection. The invalid-token
check returns no KPI values. Engineering's displayed 1,131 days and all four known
Customer Support figures are explicitly asserted. There are zero detected label
collisions, page overflows or browser errors (`browser/checks.json`). Screenshots
remain private verification artifacts. Minimum-group, authentication, source
validation, historical-disclosure and complementary-remainder safeguards remain
in force; unsafe observations are gaps rather than zeros.

The affected attendance, reporting, privacy, source-remediation, workforce and
dashboard run collected **196 tests: 196 passed, zero failures/errors/skips,
exit 0** (`affected.xml`, `affected_exit.json`). The complete repository regression
completed on 27 October against the frozen final runtime and test sources:
**1,019 collected / 1,019 passed / zero failures, errors or skips / exit 0**,
in 1,926.94 seconds (`full_regression_resumed.xml`,
`full_regression_resumed_exit.json`). Historical counts below are retained only
as earlier-stage evidence.

The first full regression was stopped at the owner's pause request, before a
completed JUnit report or exit receipt existed. Its log is retained as interrupted
evidence, not a passing regression. On 27 October the frozen runtime and test
sources, original data, prior generations, protected files, Git index and signed
history were rechecked unchanged before starting a fresh full run.

Fresh authenticated SQL verification again passes all **2,191 comparisons** with
zero mismatches (`independent_resumed.json`, exit 0). Fresh desktop/mobile browser
acceptance also passes (`browser_resumed_host_configured/checks.json`, exit 0).
The first resumed browser attempt found an unconfigured host credential and the
correct fail-closed page; restoring the existing host configuration resolved that
launch error without source changes, credential rotation or a new approval.
The restored loopback local-owner host on `http://127.0.0.1:8501` separately passes
five-card/eight-chart browser verification with the expected company values and
zero browser errors (`owner_host_resumed.json`, exit 0). The token-authenticated
QA host on port 8526 is separate from this existing local-owner presentation.

Final preservation verifies all 251 baseline files, allowing only the five
documented correction/verification source edits; all other baseline files are
unchanged. All 624 original workforce disclosures, 306 quantitative atoms,
888 reproofs and 162 leave partition rows are unchanged, with valid signed history.
Original datasets, SQL, the original database, prior generations, credentials,
both protected documents and the Git index retain their baseline hashes.
`git diff --check` and `git diff --cached --check` pass. Machine-readable final
results are in `release_summary.json` and `preservation_final.json` in this
release's ignored evidence directory.

PQ-06 core source is ready for final Git review and manual staging/commit of the
24-file recommendation below. The index still holds the original 21-file snapshot;
it has not been updated to include the final working-tree corrections or the three
new verification sources. No Git write operations were performed. The unchanged
global quality BLOCK/AI-feed limitation remains separate from this internal PQ-06
source acceptance and does not constitute production approval.

### Final dashboard correction verification, 27 October 2026

The final default January-September 2026 cards show 93.9104% attendance, 4,918
late-arrival events, the authorized September company-scope late rate of 7.1404%,
the authorized Operations & IT September department-month overtime observation
of 174.0 recorded hours, and 3,855 approved leave days. The two narrower
observations are labelled with month and scope and explicitly are not selected-
period company totals. The underlying company late-rate and overtime totals
remain restricted; no partial sum or zero is substituted.

The rate chart uses two-decimal percentage ticks, separately marks privacy-
restricted and source/calculation-unavailable months, and does not connect across
null observations. The eight-chart structure, three numerical monthly insights,
calendar context, and department/date filters remain. The overall company gate is
still **BLOCK — 13 PASS / 0 FAIL / 1 NOT_EVALUATED**, separate from the passing
PQ-06 attendance/leave source checks.

The updated focused attendance suite passes **77 tests**. The complete repository
suite passes **1,020 tests**, with zero failures, errors or skips, in 2,111.64
seconds. Independent authenticated SQL reconciliation passes **2,191 comparisons
with zero mismatches**; signed-ledger validation passes. Customer Support April
2025 reconciles to 95.2012%, 51 late events, 5.5375%, 239.0 overtime hours and
42 approved days. Engineering January-August 2026 reconciles to 94.5358%, 1,646
late events, 6.7848% and 1,131 days; restricted overtime remains unavailable.

Authenticated browser acceptance passes at 1440px and 390px. It verifies all
five cards and eight charts, Customer Support and Engineering selections, a
long-period phone selection, invalid-token refusal with no KPI values, zero
detected data-label collisions, zero horizontal overflow and zero browser errors.
The host on port 8526 failed closed for the authorized request; acceptance was
repeated on a temporary loopback host using the existing owner credential and
normal token authentication, then that host was stopped. No credential was
rotated and no authentication or privacy control was bypassed. Private screenshots
and checks are under `data/logs/pq06_final/browser-final/`; independent results
are under `data/logs/pq06_final/independent-final.json`.

## Launch and verification

Use the existing launcher only for its intended local-owner deployment:

```powershell
.\.venv\Scripts\python.exe -m src.local_dashboard
```

The existing launcher rotates the owner credential. The page can also be reached
from an already-running authenticated app. Company results remain unavailable
when quality, freshness, history warnings or privacy checks block release.

Synthetic Demonstration builds a separate, clearly generated product under the
existing ignored `data/pq05_demo/` directory, using unchanged PQ-01..04 builders
and a genuine signed full 14-check gate. It creates no company approval and does
not reuse real employee facts. Isolated automated fixtures use temporary roots.

```powershell
.\.venv\Scripts\python.exe -B -m pytest tests/test_attendance.py tests/test_attendance_app.py -q
.\.venv\Scripts\python.exe -B scripts/verify_pq06.py
.\.venv\Scripts\python.exe -B -m pytest -q
```

`verify_pq06.py` opens the existing company database read-only, independently
checks source calendar counts, long-weekend runs, scheduled-day comparisons and
M13/M14 values, and writes only new PQ-06 evidence under `data/logs/pq06/`.
Privileged numerical audit outputs are not manager disclosure approvals.

## Verification refresh (historical)

```powershell
.\.venv\Scripts\python.exe -B -m src.reporting_remediation --pq06-corrections
```

The command builds a unique generation from preserved sources, runs ETL, warehouse,
original and corrected quality checks, and independent checks of all 28 metrics.
It writes a new database, reports and signed manifest using genuine execution time.
A token/key is created only when absent. After successful verification it acquires
an exclusive publication lock, compares the original pointer and atomically switches
`latest.json`. A failed build, concurrent publisher or changed pointer leaves the
previous pointer intact and retains the candidate for inspection. `--no-activate`
builds evidence without changing the active pointer. Rebuilding does not clear
disclosure history, refresh AI predictions or grant full-company approval.

New release activity appends quantitative authorization rows and updates the current
signed ledger receipt. Before the first corrected release, preserve a snapshot of
the existing ledger/receipt; original disclosure rows remain unchanged. Old generation
reports and timestamps must never be rewritten. Rollback to an old generation can
still be refused by freshness/integrity or quantitative-history constraints.

Correction evidence is stored under `data/logs/pq06_corrections/`; prior PQ-06 evidence
under `data/logs/pq06/` remains historical and untouched. The final consolidated
JUnit report, exit record, independent source audit, browser checks and preservation
comparison establish the actual verification outcome. Development/interrupted runs
must not be reported as final passing evidence.

## Final correction verification (historical)

The consolidated regression collected and passed **987 unique tests**, with zero
failures, errors or skips, in 2,597.68 seconds (exit 0). The run finished on
2026-10-26 at 09:02:24 UTC. All 125 frozen code, SQL and test files retained their
hashes throughout the execution. Earlier interrupted/development runs are excluded.

Independent verification matched all 28 metrics in 38,378 comparisons. Additional
SQL/source checks reconciled all 18 payroll months, 990 expense components and
108 liability components; all 13 recovered attrition columns matched the original
425 source records. The calendar audit confirmed 374 working days, 19 flagged
holidays and nine long weekends across April 2025 through September 2026.

Authenticated company and signed synthetic browser checks passed at 1440px and
390px: five KPI cards, eight charts, navigation, invalid authentication, department
and month filters, changing numeric insights, factual holiday markers, responsive
stacking and no page overflow or browser errors. Unavailable KPI text was also
checked for clipping. Dependency integrity and selected-file whitespace checks passed.

Company review authorized 180 department-month attendance-rate cells, 173 late-count
cells, 140 late-rate cells, 72 overtime cells, and 54 company month/leave-type-group
cells. Every company month supports attendance and recorded leave totals. Period
totals depending on unsafe atoms remain unavailable. For example, Customer Support
in April 2025 supports 95.2012% attendance, 51 late events, 5.5375% late rate and
239.0 recorded overtime hours; department leave remains withheld.

For January through September 2026, actual company review shows 93.9104% attendance
and 3,855 approved recorded leave days. Three independently verified findings are
April 93.35% (-1.09 percentage points from March), September 95.19% (+0.94 from
August), and February 94.12% (+0.83 from January). Calendar annotations describe
source flags and do not establish causes.

The active generation is `30bf79cd65f745e6a38d7436fd31e730`, genuinely verified on
2026-10-26 at 08:12:43.464712 UTC (13:42:43.464712 IST). Its 24-hour verification
expires on 2026-10-27 at the same time. Reporting quality remains **13 PASS /
0 FAIL / 1 NOT_EVALUATED / BLOCK**. Scoped attendance review is operational;
full-company certification and current AI reporting remain unavailable.

The two protected files, all 30 supplied source files, original database,
148 historical generation files, prior PQ-06 evidence and all 576 original
disclosure rows were preserved. New quantitative authorizations were appended to
the existing ledger, with the previous ledger/receipt retained separately. No
existing test was edited and no Git publication operation was performed.

Final evidence: `data/logs/pq06_corrections/regression.xml`, `regression_exit.json`,
`independent_active.json`, `independent_corrections.json`,
`company_isolated_verification.json`, `browser_acceptance/browser_checks.json`,
`preservation.json` and `file_inventory.json`. The official Day 6 core requirements
are satisfied for supported source data under the disclosed privacy restrictions.
An attendance heatmap by weekday is not derived from monthly attendance records.

## Nine-issue disposition

| Issue | Cause and planted classification | Correction and verification | Main files | Status |
| --- | --- | --- | --- | --- |
| 1. Payroll-ledger difference | Confirmed planted paired posting error (PQ-03 DQ-04); not a balancing or join defect | Two corroborated fields corrected; all 18 months and 1,098 account components independently reconcile; reporting C01 PASS | `src/reporting_corrections.py`, correction tests | RESOLVED |
| 2. AI predictions | Five planted stale records (DQ-09), expired remaining feeds, no verified trained model | 425 source-supplied historical risk rows recovered, five retained for restricted review, 405 historical anomaly rows preserved; both current feeds empty; all recovered fields match source | `src/reporting_corrections.py`, correction tests | HANDLED; current AI UNRESOLVED |
| 3. Seven leave durations | Not identified as planted; 26-week maternity spans with unspecified holiday deductions | Recorded 130 days retained; seven complete 182-date comparisons explain the 34-day difference without inventing entitlement rules | `src/reporting_corrections.py`, dashboard methodology | HANDLED |
| 4. Nine history crossings | Not identified as planted; contiguous employee versions in the same department | Exact coverage segments and one request-level allocation; 290 recorded days remain 290, no duplicates or monthly splits | `src/reporting_corrections.py`, correction tests | HANDLED |
| 5. Attendance warnings | 81 implementation false positives; four separate genuinely invalid post-exit facts were planted (DQ-01) | 81 proven warnings resolved, 58 affected cells reduced to zero, quantities unchanged; four bad facts remain excluded and preserved | `src/reporting_corrections.py`, correction tests | RESOLVED false warnings; invalid facts HANDLED |
| 6. Quantitative privacy | Implementation rule required equality of complete profiles and rejected all company requests | Fixed groups and exact combined-disclosure witnesses authorize useful outputs; unsafe combinations remain withheld; historical count rows preserved and new atoms signed | `src/attendance_privacy.py`, `src/attendance_reporting.py`, `src/reporting_integrity.py`, privacy tests | RESOLVED for the defined report domain |
| 7. Verification expiry | Operational expiry and non-atomic publication risk, not planted | Genuine new generation; failed-candidate and no-activation tests preserve the pointer; stale and future evidence rejected | `src/reporting_remediation.py`, correction tests | RESOLVED |
| 8. Consolidated tests | Previous passing evidence covered different runs, not planted | One final frozen-code run: 987 unique passed, zero failures/errors/skips, exit 0; browser/dependency checks also passed | New tests and verification scripts | RESOLVED |
| 9. Regional holidays | Missing applicability mapping, not identified as planted | Company-calendar calculations and annotations independently verified; source limitations disclosed, no regional records invented | Existing calendar module preserved; methodology and source audit updated | Company calendar PASS; regional applicability UNRESOLVED |

## File changes and handoff (historical correction stage)

Four files were created during the correction task:

- `src/reporting_corrections.py`
- `src/attendance_privacy.py`
- `tests/test_pq06_corrections.py`
- `tests/test_attendance_privacy.py`

Ten existing PQ-06/project files were updated:

- `src/reporting_remediation.py`
- `src/reporting_integrity.py`
- `src/attendance_reporting.py`
- `src/attendance_metrics.py`
- `src/attendance_charts.py`
- `pages/2_Data_and_definitions.py`
- `pages/3_Attendance_and_leave.py`
- `scripts/verify_pq06.py`
- `scripts/capture_pq06.py`
- `phase-2/docs/task-documentation/pq06_attendance_leave.md`

Generated changes comprise the new reporting generation, active pointer, appended
quantitative ledger state/current receipt, isolated verification builds, generated
browser demonstration data and correction evidence. `file_inventory.json` lists
their paths. Pre-existing changes to `app.py` and the two protected files were
preserved. Original calendar/demo modules and existing tests were not changed.

The implementation is ready for manual review and a scoped PQ-06 commit/PR.
It does not authorize an unrestricted company reporting release. Priority actions
are to review the scoped quality/privacy boundary, use the documented correction
refresh command before evidence expires, obtain an authoritative fresh AI feed or
verified model and inputs, and obtain employer-approved regional holiday mappings.
Any entitlement recalculation additionally needs a verified leave policy. These
source requirements must not be replaced by fabricated dates, scores or calendars.

## Earlier completion: prediction feasibility and dashboard acceptance

The previous five corrections were verified against the unchanged active reporting
generation. All 18 payroll months still reconcile and reporting DQ-C01 passes;
ledger row counts match the original warehouse, with no balancing entry added.
The seven maternity requests retain **130 recorded days across 182 calendar days**,
not 182 recorded working days. Their holiday comparisons remain unchanged. The
nine employee-history cases retain 290 days, correct departments and one allocation
per request. All 81 resolved attendance quantities match the original database;
zero warning cells remain and the four invalid post-exit exclusions retain reasons.
All 23 reporting table count partitions reconcile. No completed correction was rewritten.

### Attrition model investigation

No original trained-model artifact, notebook or scoring implementation was found.
The supplied model-version strings do not provide weights, training data, evaluation
or a reproducible scoring process. Employee SCD history nevertheless supports a
legitimate retrospective experiment: annual September rosters from 2020 through
2026 reconcile to the supplied headcount values (170, 197, 258, 321, 374, 394, 441).

`src/prediction_research.py` trains an L2-regularized logistic baseline using the
existing NumPy/SciPy libraries. The target is **any recorded company exit within
12 calendar months after the prediction date**, not voluntary resignation alone.
Only employees active at each cutoff enter a cohort; an outcome window ending
after the verified source cutoff is censored and cannot become a negative label.

| Split | Feature dates | Rows / distinct employees | Observed exits | Latest outcome date |
| --- | --- | ---: | ---: | --- |
| Training | September 2020 and September 2021 | 367 / 221 | 54 | 2022-09-30 |
| Validation | 2023-09-30 | 321 / 321 | 45 | 2024-09-30 |
| Test | 2025-09-30 | 394 / 394 | 50 | 2026-09-30 |

Every training outcome is available before validation, and every validation outcome
before the test prediction date. Features use the historical version effective on
that date: tenure, job level, employment type, department and work mode. No employee
identifier, future exit/status, current flag, validity end, demographic field or
supplied risk score enters the design matrix. Attendance/payroll begin April 2025
and therefore cannot provide earlier training features without future leakage.

Nine prespecified candidates combine three feature sets and three ridge penalties.
Scaling and categorical levels are learned on training data only; validation Brier
loss selects the model. Test outcomes do not select or refit it. The selected
candidate uses all listed features with penalty 1. The model, encoder, coefficients,
protocol, source database/code hashes, runtime versions and restricted holdout
predictions are saved together. The test cohort includes 122 employees observed in
training; identifiers are not features. This measures later outcomes in the supplied
company, not independent-company generalization. Historical effective dates are
available, but original transaction-time ingestion history is not supplied.

| Test measure | Research baseline | Training-prevalence constant baseline |
| --- | ---: | ---: |
| ROC AUC | 0.572733 | 0.500000 |
| Average precision | 0.179918 | 0.126904 |
| Brier loss | 0.110646 | 0.111209 |
| Log loss | 0.378820 | 0.382156 |

One thousand employee-bootstrap resamples give ROC AUC 95% bounds of
**0.491174 to 0.655171** and Brier-improvement bounds of **-0.002321 to 0.003654**.
The prespecified improvement gate is not met. A model can be trained, but this
experiment does not establish reliable predictive improvement or justify deployment.
It does not prove that no alternative model could work. The limited event counts,
restricted historical predictors and lack of prospective validation remain material.
No follow-up tuning against this holdout was performed.

The completed research run began **2026-10-26 13:08:57.019670 UTC**
(18:38:57.019670 IST), using the actual source cutoff **2026-09-30**. Its 394 holdout
estimates refer to September 2025 and are labelled retrospective research. They are
not newly eligible current feed records. No October employee population or feature
observations are supplied. Dating an old population with today's execution time
would misstate the prediction as-of date.

None of the 430 original supplied probabilities has a fully observed 12-month
outcome window at this source cutoff: the five March 2026 windows end March 2027,
and the 425 September 2026 windows end September 2027. They cannot supply complete
outcome-based validation or negative training labels. The new experiment instead
uses older, fully observed employee cohorts with actual exit-date labels.

The source contract specifies a common as-of date, a 12-month probability, employee
eligibility and model provenance; no independently supplied-only requirement was
found. Locally trained outputs still require scientific justification, a supported
population, valid schema and existing freshness checks. This candidate does not
qualify for promotion. Historical source risk remains 425 accepted rows plus five
restricted off-cohort rows; historical source anomalies remain 405. Both official
current feeds remain empty, with **zero newly integrated current records**.

The unchanged DQ-C11 SQL was executed against read-only current reporting inputs.
It returns no violation rows because those inputs are empty; the unchanged empty-
dependency guard correctly retains **NOT_EVALUATED**, rather than PASS. Risk as-of
dates must be within seven days of evaluation; anomalies must be scored within
24 hours. The September risk cohort and October 1 anomaly execution do not qualify.
Reporting remains **13 PASS / 0 FAIL / 1 NOT_EVALUATED / BLOCK**.

### Separate statistical attendance screen

The same research command implements department-specific upper **Q3 + 3 x IQR**
screening for absence share, late rate and recorded overtime. Reference observations
end March 2026; monitoring covers April through September 2026. At least 25 valid
reference measurements and five distinct employees are required; zero-IQR groups
abstain. Missing denominators remain unavailable. All 7,339 accepted attendance
records are accounted for: 4,792 reference records and 2,547 monitored records,
with zero unresolved-reference exclusions. There are 24 usable reference groups,
5,768 evaluated measurements and 1,873 explicit abstentions.

The method flags **132 actual records**, using unchanged observed values. Its
52-record overlap with source AI flags is descriptive agreement, not precision or
recall: no verified anomaly ground truth is supplied. Distances in IQR units are
not probabilities, financial exposure or the existing Isolation Forest feed. These
private research results do not replace `fact_anomaly` or create a DQ-C11 approval.
All 405 original anomaly rows are flagged Y; they provide neither adjudicated
outcomes nor a complete labelled set of normal records for model evaluation.

```powershell
.\.venv\Scripts\python.exe -B -m src.prediction_research
```

The command creates a unique ignored research directory and opens source/reporting
artifacts read-only. It does not change reporting generations, active pointers,
approvals, disclosure history or source CSV/workbook files. Models and employee-level
research exports must remain outside Git and dashboard publication. Research for
PQ-07 is available with explicit labels; no PQ-07 dashboard was implemented.

### Earlier acceptance evidence and final staging recommendation

The 125 files frozen for the earlier complete regression remain identical; its
**987 collected / 987 unique passed / zero failures, errors or skips / exit 0**
evidence remains applicable to unchanged reporting. A new combined focused run
passed **57 tests**, comprising 18 new research tests and 39 existing privacy/
contract tests, with zero failures/errors/skips and exit 0. No existing test was
edited. No second full regression was run: the research command is separate from
the app and shared pipeline, and no previously tested implementation changed.
Collection-only verification found **1,005 current tests**: all 987 original node
identifiers plus 18 new research tests. The reused and new evidence covers that
set; this is not a claim that 1,005 tests ran together in a new consolidated run.

Actual-company browser acceptance was repeated at 1440px and 390px. Authentication,
navigation, five KPI cards, eight charts, date/department filters, calendar context,
privacy gaps, three verified findings and mobile stacking passed with no overflow
or browser errors. Customer Support April 2025 again shows 95.2012% attendance,
51 late events, 5.5375% late rate and 239.0 overtime hours; department leave remains
withheld. The three company attendance findings remain April 93.35% (-1.09 points),
September 95.19% (+0.94) and February 94.12% (+0.83). Both fresh screenshots are in
`data/logs/pq06_completion/browser_acceptance/`.

This completion task created `src/prediction_research.py` and
`tests/test_prediction_research.py`, and updated only this existing document.
Evidence and restricted model exports are under `data/logs/pq06_completion/`;
the final research directory is `research/064ddff3382649a09404bd1050a99693/`.
Source/reference files do not need editing before a scoped PQ-06 commit.

The final recommended source-file staging set contains the original 21 files
plus three reusable verification deliverables (24 files). The final capture and
SQL verification scripts extend the earlier checks; `test_attendance_final.py`
permanently covers the numerical and disclosure regressions. These are source
deliverables, not generated verification artifacts or runtime dependencies.
Historical completion results above predate the final correction and are
superseded by the current release verification section.

```text
app.py
pages/2_Data_and_definitions.py
pages/3_Attendance_and_leave.py
src/attendance_calendar.py
src/attendance_charts.py
src/attendance_demo.py
src/attendance_metrics.py
src/attendance_privacy.py
src/attendance_reporting.py
src/reporting_corrections.py
src/reporting_integrity.py
src/reporting_remediation.py
src/prediction_research.py
scripts/capture_pq06.py
scripts/capture_pq06_final.py
scripts/verify_pq06.py
scripts/verify_pq06_final.py
tests/test_attendance.py
tests/test_attendance_app.py
tests/test_attendance_privacy.py
tests/test_attendance_final.py
tests/test_pq06_corrections.py
tests/test_prediction_research.py
docs/pq06_attendance_leave.md
```

Exclude `docs/company_data_remediation.md`, `docs/evidence/pq04_b6_summary.json`,
generated databases/models, employee-level research exports, logs, credentials,
caches and unrelated files. The protected files remain unchanged. No staging,
commit, push, merge, reset or pull-request operation was performed.

PQ-06 core acceptance remains satisfied for authenticated internal review. The
current AI-feed requirement remains **UNRESOLVED**; full-company production approval
is unavailable. The research provides evidence and a reproducible baseline, not
an artificial correction. Regional applicability and any entitlement recalculation
still require the verified source policies described above.

Method references: [training-only preprocessing and leakage prevention](https://scikit-learn.org/stable/common_pitfalls),
[classification metrics and baseline comparisons](https://scikit-learn.org/stable/modules/model_evaluation.html).
