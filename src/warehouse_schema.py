"""PQ-02 grains and verified relationships from the workbook README join map.

Keys are source identifiers, never generated employee-version identifiers.
Foreign keys are checked before transactional publication (including permitted
null/scope cases); physical primary keys protect every published table.
"""

from dataclasses import dataclass

from .contracts import DIM_TABLES, FACT_TABLES


@dataclass(frozen=True)
class Table:
    primary_key: tuple[str, ...]
    grain: str


TABLES = {
    "dim_account": Table(("account_code",), "one account"),
    "dim_client": Table(("client_id",), "one client"),
    "dim_date": Table(("date_key",), "one calendar day"),
    "dim_department": Table(("department_id",), "one department"),
    "dim_employee": Table(("employee_key",), "one effective-dated employee version"),
    "dim_leave_type": Table(("leave_type_code",), "one leave type"),
    "dim_location": Table(("work_location",), "one work location"),
    "dim_role": Table(("role_id",), "one role"),
    "dim_sprint": Table(("sprint_id",), "one sprint"),
    "dim_team": Table(("team_id",), "one team"),
    "dim_vendor": Table(("vendor_id",), "one vendor"),
    "fact_anomaly": Table(("result_id",), "one scored anomaly result"),
    "fact_attendance_monthly": Table(("attendance_fact_id",), "one supplied employee-month record"),
    "fact_attrition_risk": Table(("prediction_id",), "one accepted employee risk prediction"),
    "fact_expense": Table(("expense_id",), "one expense bill"),
    "fact_forecast": Table(("forecast_id",), "one metric/scope/month forecast"),
    "fact_headcount_monthly": Table(("date_key", "department_id"), "one department-month"),
    "fact_invoice": Table(("invoice_id",), "one invoice"),
    "fact_invoice_payment": Table(("payment_id",), "one received payment"),
    "fact_leave": Table(("leave_request_id",), "one leave request"),
    "fact_ledger": Table(("line_id",), "one journal line"),
    "fact_payroll": Table(("payroll_item_id",), "one supplied employee-payroll-month item"),
    "fact_task": Table(("task_id",), "one accepted task"),
}
assert set(TABLES) == set(DIM_TABLES + FACT_TABLES)

# Projections/reporting treatments only; no invented employee members or metrics.
REPORTING_VIEWS = ('employee_identity', 'payroll_all_recorded',
                   'payroll_employee_attributed', 'payroll_unattributed', 'dim_date_fiscal')

# These date roles follow the README join map and data_dictionary meanings.
# A monthly anomaly/forecast/headcount key denotes month end, even when the
# accompanying period field denotes month start.
DATE_KEY_RULES = (
    ('fact_payroll', 'date_key', 'period_end_date', False),
    ('fact_attendance_monthly', 'date_key', 'period_end_date', False),
    ('fact_leave', 'start_date_key', 'start_date', False),
    ('fact_leave', 'end_date_key', 'end_date', False),
    ('fact_headcount_monthly', 'date_key', 'month_start_date', True),
    ('fact_ledger', 'date_key', 'entry_date', False),
    ('fact_invoice', 'invoice_date_key', 'invoice_date', False),
    ('fact_invoice_payment', 'payment_date_key', 'payment_date', False),
    ('fact_expense', 'expense_date_key', 'expense_date', False),
    ('fact_anomaly', 'period_key', 'period', True),
    ('fact_attrition_risk', 'as_of_date_key', 'as_of_date', False),
    ('fact_forecast', 'forecast_month_key', 'forecast_month', True),
)


@dataclass(frozen=True)
class Relationship:
    table: str
    column: str
    target: str
    target_column: str
    nullable: bool = False
    all_scope: bool = False


RELATIONSHIPS = (
    Relationship("dim_account", "parent_account_code", "dim_account", "account_code", nullable=True),
    Relationship("dim_client", "primary_service_line", "dim_account", "account_code"),
    Relationship("dim_employee", "department_id", "dim_department", "department_id"),
    Relationship("dim_employee", "role_id", "dim_role", "role_id"),
    Relationship("dim_employee", "work_location", "dim_location", "work_location"),
    Relationship("dim_role", "department_id", "dim_department", "department_id"),
    Relationship("dim_team", "department_id", "dim_department", "department_id"),
    Relationship("dim_vendor", "primary_expense_account", "dim_account", "account_code"),
    Relationship("fact_payroll", "employee_key", "dim_employee", "employee_key"),
    Relationship("fact_payroll", "date_key", "dim_date", "date_key"),
    Relationship("fact_payroll", "department_id", "dim_department", "department_id"),
    Relationship("fact_payroll", "role_id", "dim_role", "role_id"),
    Relationship("fact_attendance_monthly", "employee_key", "dim_employee", "employee_key"),
    Relationship("fact_attendance_monthly", "date_key", "dim_date", "date_key"),
    Relationship("fact_attendance_monthly", "department_id", "dim_department", "department_id"),
    Relationship("fact_leave", "employee_key", "dim_employee", "employee_key"),
    Relationship("fact_leave", "leave_type_code", "dim_leave_type", "leave_type_code"),
    Relationship("fact_leave", "start_date_key", "dim_date", "date_key"),
    Relationship("fact_leave", "end_date_key", "dim_date", "date_key"),
    Relationship("fact_headcount_monthly", "date_key", "dim_date", "date_key"),
    Relationship("fact_headcount_monthly", "department_id", "dim_department", "department_id"),
    Relationship("fact_ledger", "account_code", "dim_account", "account_code"),
    Relationship("fact_ledger", "date_key", "dim_date", "date_key"),
    Relationship("fact_ledger", "cost_center_department_id", "dim_department", "department_id", nullable=True),
    Relationship("fact_invoice", "client_id", "dim_client", "client_id"),
    Relationship("fact_invoice", "service_line_account", "dim_account", "account_code"),
    Relationship("fact_invoice", "invoice_date_key", "dim_date", "date_key"),
    Relationship("fact_invoice_payment", "invoice_id", "fact_invoice", "invoice_id"),
    Relationship("fact_invoice_payment", "client_id", "dim_client", "client_id"),
    Relationship("fact_invoice_payment", "service_line_account", "dim_account", "account_code"),
    Relationship("fact_invoice_payment", "payment_date_key", "dim_date", "date_key"),
    Relationship("fact_expense", "vendor_id", "dim_vendor", "vendor_id"),
    Relationship("fact_expense", "category_account", "dim_account", "account_code"),
    Relationship("fact_expense", "department_id", "dim_department", "department_id"),
    Relationship("fact_expense", "expense_date_key", "dim_date", "date_key"),
    Relationship("fact_task", "team_id", "dim_team", "team_id"),
    Relationship("fact_task", "sprint_id", "dim_sprint", "sprint_id"),
    Relationship("fact_task", "assignee_employee_id", "employee_identity", "employee_id"),
    Relationship("fact_anomaly", "employee_key", "dim_employee", "employee_key"),
    Relationship("fact_anomaly", "period_key", "dim_date", "date_key"),
    Relationship("fact_attrition_risk", "employee_key", "dim_employee", "employee_key"),
    Relationship("fact_attrition_risk", "department_id", "dim_department", "department_id"),
    Relationship("fact_attrition_risk", "as_of_date_key", "dim_date", "date_key"),
    Relationship("fact_forecast", "department_id", "dim_department", "department_id", all_scope=True),
    Relationship("fact_forecast", "forecast_month_key", "dim_date", "date_key"),
)
