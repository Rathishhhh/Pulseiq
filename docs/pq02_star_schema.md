# PQ-02 Star-Schema Warehouse

The diagram shows 23 physical tables and the `employee_identity` projection
view in DuckDB `dw`. Physical table primary keys are enforced. The warehouse checks the foreign-key edges
and join cardinality in SQL before publishing a transaction; foreign keys are
logical build checks rather than physical DuckDB constraints.

The diagram includes diagnosed source and attribution issues. An edge does not
imply every supplied key matched. The current build retains two genuine payroll
employee orphans with full row-level explanations. All 72 forecast rows join
the extended calendar. All 28,848 task assignee identities are verified;
historical assignment attribution is separately unknown for all tasks.
Creation before hire does not invalidate a task. Unexplained or unsafe cases
block publication; disclosed source exceptions do not alone fail PQ-02.

```mermaid
erDiagram
    direction LR

    dim_date {
        bigint date_key PK
        date date "checked unique"
        string financial_year
        string fiscal_quarter
        string _wh_date_origin "SOURCE or DERIVED_FORECAST_CALENDAR"
        string _wh_date_derivation "explicit derivation provenance"
    }
    dim_department {
        string department_id PK
        string department_name
    }
    dim_location {
        string work_location PK
        string state
    }
    dim_role {
        string role_id PK
        string department_id FK
    }
    dim_employee {
        bigint employee_key PK "supplied SCD Type 2 version key"
        string employee_id "person identity; intentionally nonunique"
        string department_id FK
        string role_id FK
        string work_location FK
        date valid_from "inclusive"
        date valid_to "inclusive"
        string is_current
    }
    dim_team {
        string team_id PK
        string department_id FK
        string team_lead_employee_id "source identity attribute"
    }
    employee_identity {
        string employee_id "VIEW: distinct supplied identities; unique"
    }
    dim_sprint {
        string sprint_id PK
        date start_date
        date end_date
    }
    dim_leave_type {
        string leave_type_code PK
    }
    dim_account {
        string account_code PK
        string parent_code "original source representation"
        string parent_account_code FK "verified integral lookup representation"
    }
    dim_client {
        string client_id PK
        string primary_service_line FK
    }
    dim_vendor {
        string vendor_id PK
        string primary_expense_account FK
    }
    fact_payroll {
        string payroll_item_id PK
        string employee_id
        bigint employee_key FK
        bigint date_key FK
        string department_id FK
        string role_id FK
        date period_end_date
    }
    fact_attendance_monthly {
        string attendance_fact_id PK
        string employee_id
        bigint employee_key FK
        bigint date_key FK
        string department_id FK
        date period_end_date
    }
    fact_leave {
        string leave_request_id PK
        string employee_id
        bigint employee_key FK
        string leave_type_code FK
        bigint start_date_key FK
        bigint end_date_key FK
    }
    fact_headcount_monthly {
        bigint date_key PK, FK
        string department_id PK, FK
    }
    fact_ledger {
        string line_id PK
        string entry_id "journal identity; multiple lines"
        bigint date_key FK
        string account_code FK
        string cost_center_department_id FK "nullable unallocated amount"
    }
    fact_invoice {
        string invoice_id PK
        string client_id FK
        string service_line_account FK
        bigint invoice_date_key FK
    }
    fact_invoice_payment {
        string payment_id PK
        string invoice_id FK
        string client_id FK "from the unique referenced invoice"
        string service_line_account FK "from the unique referenced invoice"
        bigint payment_date_key FK
    }
    fact_expense {
        string expense_id PK
        string vendor_id FK
        string category_account FK
        string department_id FK
        bigint expense_date_key FK
    }
    fact_task {
        string task_id PK
        string assignee_employee_id FK "verified through employee_identity view"
        bigint employee_key "NULL: no assignment-effective history supplied"
        string _wh_assignee_identity_status
        string _wh_history_attribution_status
        string team_id FK
        string sprint_id FK
        date created_date
    }
    fact_anomaly {
        string result_id PK
        string source_dataset
        string record_id "original AF or PI identifier retained"
        bigint employee_key FK "from verified referenced attendance or payroll item"
        bigint period_key FK
    }
    fact_attrition_risk {
        string prediction_id PK
        bigint employee_key FK
        string department_id FK
        bigint as_of_date_key FK
    }
    fact_forecast {
        string forecast_id PK
        string department_id FK "ALL is aggregate scope; conditional check"
        bigint forecast_month_key FK
    }

    dim_department ||..o{ dim_employee : department_id
    dim_role ||..o{ dim_employee : role_id
    dim_location ||..o{ dim_employee : work_location
    dim_department ||..o{ dim_role : department_id
    dim_department ||..o{ dim_team : department_id
    dim_account o|..o{ dim_account : parent_account_code
    dim_account ||..o{ dim_client : primary_service_line
    dim_account ||..o{ dim_vendor : primary_expense_account
    dim_employee o|..o{ fact_payroll : employee_key
    dim_date ||..o{ fact_payroll : date_key
    dim_department ||..o{ fact_payroll : department_id
    dim_role ||..o{ fact_payroll : role_id
    dim_employee ||..o{ fact_attendance_monthly : employee_key
    dim_date ||..o{ fact_attendance_monthly : date_key
    dim_department ||..o{ fact_attendance_monthly : department_id
    dim_employee ||..o{ fact_leave : employee_key
    dim_leave_type ||..o{ fact_leave : leave_type_code
    dim_date ||..o{ fact_leave : start_date_key
    dim_date ||..o{ fact_leave : end_date_key
    dim_date ||..o{ fact_headcount_monthly : date_key
    dim_department ||..o{ fact_headcount_monthly : department_id
    dim_account ||..o{ fact_ledger : account_code
    dim_department o|..o{ fact_ledger : cost_center_department_id
    dim_date ||..o{ fact_ledger : date_key
    dim_client ||..o{ fact_invoice : client_id
    dim_account ||..o{ fact_invoice : service_line_account
    dim_date ||..o{ fact_invoice : invoice_date_key
    fact_invoice ||..o{ fact_invoice_payment : invoice_id
    dim_client ||..o{ fact_invoice_payment : client_id
    dim_account ||..o{ fact_invoice_payment : service_line_account
    dim_date ||..o{ fact_invoice_payment : payment_date_key
    dim_vendor ||..o{ fact_expense : vendor_id
    dim_account ||..o{ fact_expense : category_account
    dim_department ||..o{ fact_expense : department_id
    dim_date ||..o{ fact_expense : expense_date_key
    dim_team ||..o{ fact_task : team_id
    dim_sprint ||..o{ fact_task : sprint_id
    employee_identity ||..o{ fact_task : assignee_employee_id
    dim_employee ||..o{ fact_anomaly : employee_key
    dim_date ||..o{ fact_anomaly : period_key
    dim_employee ||..o{ fact_attrition_risk : employee_key
    dim_department ||..o{ fact_attrition_risk : department_id
    dim_date ||..o{ fact_attrition_risk : as_of_date_key
    dim_department o|..o{ fact_forecast : department_id
    dim_date ||..o{ fact_forecast : forecast_month_key
```

The complete grains, primary keys, and relationship definitions are in
`src/warehouse_schema.py`. The diagram shows key fields; warehouse tables also
retain the source's descriptive fields and measures.

The 1,606 supplied employee versions remain intact. Payroll, attendance, leave,
and accepted risk rows retain their supplied employee keys. Anomalies inherit
the key from their verified scored fact reference. Task identity joins the
distinct employee identity projection; it never joins directly to multiple SCD
versions. No creation/start/due/completion date is treated as an assignment date.

The official join map names `assignee_employee_id` for tasks but does not supply
an assignment-effective date. The previous creation-date policy is removed.
All 28,848 tasks keep a null employee version, VERIFIED assignee identity and
UNRESOLVED_ASSIGNMENT_DATE history status. The 313 creation-before-hire cases
remain informational comparisons, not invalid source records or orphans.
The identity view contains only real supplied employee IDs and no historical
department attributes; the original 1,606 history versions remain intact.

Employee identities such as manager IDs and team-lead IDs remain descriptive
source attributes. They are not joined directly to the nonunique SCD
`employee_id`. No current-version shortcut or guessed assignment date is used.

Forecast `ALL` is an approved aggregate scope, not a missing department or a
manufactured dimension member. Blank ledger cost centres are optional. The
source calendar remains unchanged at 2020-2026. The warehouse appends 90
contiguous dates through 2027-03-31 using documented calendar arithmetic and
the accepted forecast horizon. The 2,557 original dates retain every source
attribute. Derived dates have explicit provenance; company holidays remain
unknown (NULL), as do weekday working-day flags. Weekend working-day flags
are N. Reconciliation separates the 90 derived rows from source rows; there
are 2,647 warehouse dates and zero missing forecast calendar references.

The account parent lookup removes only an integral `.0` representation from
numeric account codes and validates the resulting reference. The original
`parent_code` is retained. Payment client/account keys come from a verified
many-to-one invoice lookup. No fact joins aggregate or multiply source rows.

Each fact also exposes `_wh_reference_status` and `_wh_reference_issues`. These
metadata fields distinguish resolved references, explained unresolved references,
and source warnings. Detailed JSON includes origin, expected reference, source
evidence, exact reason, reporting impact, and handling. Physical keys and source
columns are unchanged.

Three additional reporting views separate payroll treatments without adding
or dropping any fact rows: `payroll_all_recorded` (7,344),
`payroll_employee_attributed` (7,342), and `payroll_unattributed` (2).
The latter retains EMP-9001/EMP-9002 and their original amounts but has null
`_wh_attributed_employee_key`, `_wh_attributed_employee_id` and
`_wh_attributed_department_id`. Use only the employee-attributed view for
verified employee/department totals. Its departments come from the matched
employee version; source period warnings remain visible and do not certify
point-in-time employment. The views are checked as an exact, disjoint partition
with reconciled monetary totals. They are PQ-02 reporting treatments, not the
PQ-04 metric layer.

Twelve date-role checks distinguish valid month-start/month-end representations
from contradictions. Two leave records have reversed date fields relative to
their existing start/end keys. All four conflicting fields and keys remain with
explicit row warnings; their date-based reporting is not certified. No source
dates are silently repaired. The diagram's leave edges use the official keys.
YYYYMMDD encoding is documented, but the documentation does not establish
precedence between contradictory source keys and dates; no derived replacement
keys are asserted as authoritative. Source-quality resolution and the 14 formal
checks belong to PQ-03. No validation vault or answer key is used.
