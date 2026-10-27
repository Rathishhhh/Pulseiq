import streamlit as st

st.title('Data & definitions')
st.markdown('''
**Production certification is blocked.** The preserved original PQ-03 snapshot
is BLOCK (1 PASS / 13 FAIL). A separate remediated layer supports authenticated
local owner review of verified company workforce aggregates, with explicit
unavailable results and persistent privacy controls. This is not production
certification. Synthetic verification data remains a separate option.

**Headcount (M01):** distinct employees active at month end, with the department
and demographic attributes effective on that date. Exit dates are exclusive
for active headcount. **Hires (M02)** and **exits (M03)** use the department
effective at each event. Historical employee versions are not extra people.

The date selection uses month-end headcount and mix at its ending month. Hires
and exits sum the selected months. Change compares closing headcount with the
month end before the selected period. A zero opening balance has no percentage
change. Department movement can make change differ from hires less exits.

**Mix extension:** location tier, work mode and employee level are not dimensions
of the official 28 definitions. PQ-05 adds two privileged projection views and
reconciles their contributors to unchanged M01–M03. Only authorized aggregate
outputs reach the dashboard. These extra dimensions have no production approval.

**Synthetic privacy:** minimum five distinct people after filtering. Before any values or
filter options are released, the entire synthetic history must be composed of
groups of at least five people with identical published trajectories. A smaller
group withholds the entire product, including complementary totals. Repeated
supported selections cannot split those groups. Arbitrary employee, demographic,
daily and cross-product requests are unavailable. This proof does not claim
protection from external information or authorize real workforce reporting.

**Actual-company privacy:** the dictionary minimum for M01–M03 and workforce mix
is five distinct people. A persistent ledger retains all previous counts across
metrics, months, filters, categories, sessions and rebuilds. Large marginal totals
are allowed when exactly verified integer populations leave small intersections
uncertain: each small observed profile can be empty or contain at least five
people while preserving every released total. Complementary/filter differences
revealing a small count are withheld. Solver errors or timeouts fail closed.
Unsafe categories are combined without their component names; unavailable time
points stay gaps. This protects count disclosure, not arbitrary external knowledge.

**Access:** the dedicated local launcher binds only 127.0.0.1, rotates its private
credential and provides automatic local access. Non-loopback Host/Origin and
forwarded/proxy headers cannot receive automatic access. Never publish or proxy
this local-owner launcher. Externally accessible deployments require explicit
authentication; production SSO remains outstanding.

**Reporting quality:** quality belongs to the selected immutable generation.
The corrected reporting generation resolves the corroborated June posting error;
historical generations retain their original discrepancy and timestamps.
C14 passes suppression enforcement at the authenticated
workforce interface; small candidates remain in the restricted audit, separate
from actual disclosure violations. C11 cannot evaluate empty current AI feeds. C04 runs against
accepted facts despite the empty AI table and finds no employee orphans. These
results do not rewrite the historical original-data BLOCK or certify production.

**Synthetic authorization and quality:** the trusted local host supplies an opaque viewer
session, database and signing key. Every release rechecks the existing signed
full 14-check quality evidence, freshness, source lineage and all 28 metric
definitions, plus the extension integrity. The local synthetic viewer is shared
by demo users; production SSO, roles and scoped approvals remain future work.

**Preserved limits:** original M20 is unavailable on the uncorrected snapshot.
The reporting-layer invoice repair uses payment evidence; all formulas remain
unchanged. Payroll-ledger discrepancies still withhold affected financial
results. Expired AI scores are not refreshed artificially; M27 lacks accepted
predictions and M28 lacks matching actuals. No values are invented.
The five PQ-04 owner checks were completed on 2026-10-23 using synthetic data.
''')

from src.attendance_calendar import REGIONAL_LIMITATION

st.subheader('Attendance & leave methodology')
st.markdown('''
**M13 attendance rate** retains employee scheduled days as its denominator.
Calendar working-day counts describe the supplied company calendar and never
replace employee schedules. **M14** is late check-ins divided by present days.
Recorded overtime hours come from attendance, independently of payroll pay.

**Approved leave days by request start month** uses recorded duration and the
supplied historical employee key. Cross-month requests remain in the start month;
approved requests are not evidence of leave taken. Duration discrepancies and
unsupported attribution remain explicit limitations. The seven reviewed maternity
requests retain their recorded 130 weekday-equivalent days across 26 weeks;
no verified policy requires company-holiday deductions. The nine reviewed version
crossings have contiguous history in the same department, without splitting or
duplicating recorded days.

Company-calendar holidays and long weekends provide context for monthly
attendance, not daily attendance observations or causes of a change. Long
weekends require at least three consecutive verified non-working days with a
source-flagged holiday. Unknown calendar flags are unavailable. Corrected company
PQ-06 review requires fresh intact evidence, explicit attendance/leave source
checks and quantitative disclosure proofs for each displayed output. The global
quality status remains visible; this is not full-company approval. Workforce-only
review approval alone does not authorize these measures. Fixed department-month
groups prevent filter differencing; leave-type groups are restricted to company
level. Unsafe values remain unavailable. Legacy and synthetic generations retain
the full gate and conservative whole-profile proof.
''')
st.info(REGIONAL_LIMITATION)
