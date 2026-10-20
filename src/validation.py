"""Lossless CSV reading and explicit, conservative contract interpretation."""

import calendar
import csv
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Context, Decimal, InvalidOperation
import json
from pathlib import Path
import re

import pandas as pd

from .contracts import (
    ANOMALY_REFERENCES, APPROVED_ANOMALY_REASON_CODES, APPROVED_MODEL_LABELS,
    ColumnContract,
)


@dataclass
class Source:
    frame: pd.DataFrame
    values: list[list[str]]
    line_ends: list[int]
    row_errors: dict[int, list[str]] = field(default_factory=dict)


def read_csv(path: Path) -> Source:
    """Keep blanks, NA literals, leading zeros and malformed-width row values."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, strict=True)
        header = next(reader, None)
        if not header:
            raise ValueError(f"{path.name}: missing CSV header")
        if (any(not c or c.startswith("_pq_") for c in header)
                or len({c.casefold() for c in header}) != len(header)):
            raise ValueError(f"{path.name}: empty, duplicate, or reserved column name")
        values, lines, records, errors = [], [], [], {}
        for i, row in enumerate(reader):
            values.append(row)
            lines.append(reader.line_num)
            records.append((row + [""] * len(header))[:len(header)])
            if len(row) != len(header):
                errors[i] = [f"ROW_WIDTH: expected {len(header)} fields, received {len(row)}"]
    return Source(pd.DataFrame(records, columns=header, dtype=str), values, lines, errors)


def is_blank(value):
    return value is None or str(value).strip() == ""


def parse_value(value: str, kind: str):
    if is_blank(value):
        return None
    if kind in {"string", "text"}:
        return value
    if kind == "char(1)":
        if len(value) != 1:
            raise ValueError("expected one character")
        return value
    if kind in {"int", "integer"}:
        if not re.fullmatch(r"[+-]?\d+", value):
            raise ValueError("expected an integer literal")
        number = int(value)
        if not -(2**63) <= number < 2**63:
            raise ValueError("integer exceeds DuckDB BIGINT range")
        return number
    if kind == "date":
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("expected YYYY-MM-DD")
        return date.fromisoformat(value)
    if kind == "timestamp":
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})?", value):
            raise ValueError("expected ISO timestamp with seconds")
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.utcoffset() not in {None, timezone.utc.utcoffset(None)}:
            raise ValueError("expected UTC timestamp")
        return parsed.replace(tzinfo=timezone.utc)
    match = re.fullmatch(r"decimal(?:\((\d+),(\d+)\))?", kind)
    if match:
        # Decimal arithmetic avoids float coercion and silently rounded values.
        if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", value):
            raise ValueError("expected a finite decimal literal")
        number = Decimal(value)
        if not number.is_finite():
            raise ValueError("expected a finite decimal")
        normalized = number.normalize(context=Context(prec=max(len(number.as_tuple().digits), 38)))
        digits = max(normalized.adjusted() + 1, 0) if number else 0
        scale = max(-normalized.as_tuple().exponent, 0)
        if match.group(1):
            precision, allowed_scale = map(int, match.groups())
            if digits > precision - allowed_scale or scale > allowed_scale:
                raise ValueError(f"value does not fit {kind} without rounding")
        elif digits + scale > 38:
            raise ValueError("decimal exceeds DuckDB precision 38")
        return number
    raise ValueError(f"Unsupported data type: {kind}")


@dataclass
class Validation:
    reasons: list[list[str]]
    typed: dict[str, list]
    warnings: list[str]
    schema_errors: list[str]

    @property
    def accepted(self):
        return [i for i, reasons in enumerate(self.reasons) if not reasons]

    @property
    def rejected(self):
        return [i for i, reasons in enumerate(self.reasons) if reasons]


# Actual SemVer grammar, plus two explicitly owner-approved source labels.
SEMVER = re.compile(
    r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)(?:\.(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*))*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)


def validate(source: Source, contracts: list[ColumnContract],
             context: dict[str, pd.DataFrame] | None = None) -> Validation:
    context = context or {}
    frame = source.frame
    row_records = frame.to_dict("records")
    columns = {c.name for c in contracts}
    missing = sorted(columns - set(frame.columns))
    extra = sorted(set(frame.columns) - columns)
    schema_errors = [f"SCHEMA_MISSING_COLUMN: {c}" for c in missing]
    reasons = [list(source.row_errors.get(i, [])) + schema_errors for i in range(len(frame))]
    warnings = [f"UNEXPECTED_COLUMNS: preserved in raw, excluded from clean: {', '.join(extra)}"] if extra else []
    typed = {}
    for contract in contracts:
        if contract.name not in frame:
            continue
        parsed = []
        for i, value in enumerate(frame[contract.name]):
            try:
                value_typed = parse_value(value, contract.data_type)
            except (ValueError, InvalidOperation, OverflowError) as error:
                value_typed = None
                reasons[i].append(f"TYPE: {contract.name}: {error}")
            if is_blank(value) and not contract.nullable:
                reasons[i].append(f"NULL: {contract.name} is not nullable")
            parsed.append(value_typed)
        typed[contract.name] = parsed

    def warn(message):
        if message not in warnings:
            warnings.append(message)

    def require(table, fields):
        if table not in context or not set(fields) <= set(context[table].columns):
            raise ValueError(f"Contract reference missing: {table} ({', '.join(fields)})")
        return context[table]

    # Precompute lookups, without constructing the PQ-02 warehouse or its joins.
    lookups = {}
    for contract in contracts:
        rule = contract.rule
        if rule.startswith("exists in dim_"):
            table = rule.split()[2]
            key = "employee_id" if contract.name == "assignee_employee_id" else contract.name
            reference = require(table, [key])
            lookups[contract.name] = set(reference[key])
        elif rule == "dept id or ALL":
            lookups[contract.name] = set(require("dim_department", ["department_id"]).department_id) | {"ALL"}
        elif rule == "sprint end date":
            reference = require("dim_sprint", ["sprint_id", "end_date"])
            if reference.sprint_id.duplicated().any():
                raise ValueError("Contract reference dim_sprint has ambiguous sprint IDs")
            lookups["sprint_end"] = dict(zip(reference.sprint_id, reference.end_date))
    active = None
    if any(c.rule == "exists in dim_employee and active" for c in contracts):
        employees = require("dim_employee", ["employee_id", "hire_date", "exit_date"])
        # Employment dates determine active as of prediction, not is_current today.
        active = {}
        for employee_id, hire, exit_date in employees[["employee_id", "hire_date", "exit_date"]].itertuples(index=False, name=None):
            active.setdefault(employee_id, set()).add((date.fromisoformat(hire), None if is_blank(exit_date) else date.fromisoformat(exit_date)))

    anomaly_references = {}
    if any(c.rule == "exists in source dataset" for c in contracts):
        for dataset, (table, key, _, _) in ANOMALY_REFERENCES.items():
            reference = require(table, [key, "employee_id", "period_end_date"])
            lookup = {}
            for identifier, employee, period in reference[[key, "employee_id", "period_end_date"]].itertuples(index=False, name=None):
                if not is_blank(identifier):
                    # Keep every occurrence, including identical duplicates.
                    # Employee/month matches must never disambiguate an ID.
                    lookup.setdefault(identifier, []).append((employee, period))
            anomaly_references[dataset] = lookup

    for contract in contracts:
        name, rule = contract.name, contract.rule
        if name not in typed:
            continue
        raw_values = list(frame[name])
        duplicates = frame[name].duplicated(keep=False).tolist() if rule.startswith("unique") else []
        batch_dates = {v for v in typed[name] if v is not None} if rule == "same for the whole batch" else set()
        if rule == "exists in source dataset":
            warn("VERIFIED_MAPPING: anomaly references use supplied attendance facts (AF- to FA-) and payroll facts (PI- unchanged); original record_id preserved.")
        if rule == "one of the published codes":
            warn("APPROVED_ASSUMPTION: anomaly reason_code uses the fixed 11 supplied codes approved for this project (2026-10-20), not a published company-wide list.")
        if rule == "semantic version text":
            warn("APPROVED_EXCEPTION: anomaly model_version also accepts iforest-attendance-0.1 and iforest-payroll-0.1 (project owner approval, 2026-10-19).")
        for i, value in enumerate(typed[name]):
            row = row_records[i]
            def fail(message):
                reasons[i].append(f"RULE: {name}: {message}")
            def other(column):
                values = typed.get(column)
                return None if values is None else values[i]
            if value is None:
                if rule == "blank only when To Do" and is_blank(raw_values[i]) and row.get("status") != "To Do":
                    fail("blank only when status = To Do")
                if rule == "required when status = Done; >= started_date" and is_blank(raw_values[i]) and row.get("status") == "Done":
                    fail("required when status = Done")
                continue
            if rule.startswith("unique"):
                if duplicates[i]:
                    fail("duplicate identifier (all occurrences quarantined)")
                patterns = {"unique, format AN-nnnn": r"AN-\d{4}", "unique AR-nnnn": r"AR-\d{4}", "unique FC-nnnn": r"FC-\d{4}", "unique TASK-nnnnn": r"TASK-\d{5}"}
                if rule not in patterns:
                    raise ValueError(f"Unsupported unique rule: {rule}")
                if not re.fullmatch(patterns[rule], str(value)):
                    fail(f"expected {patterns[rule]}")
            elif " | " in rule:
                if value not in rule.split(" | "):
                    fail(f"allowed values: {rule}")
            elif rule == "Y or N":
                if value not in {"Y", "N"}:
                    fail("allowed values: Y, N")
            elif rule == "P1..P4":
                if value not in {"P1", "P2", "P3", "P4"}:
                    fail("allowed values: P1..P4")
            elif rule == "1,2,3,5,8,13":
                if value not in {1, 2, 3, 5, 8, 13}:
                    fail("allowed values: 1,2,3,5,8,13")
            elif rule in {"0 to 1", "0 to 1, higher is more unusual"}:
                if not 0 <= value <= 1:
                    fail("must be between 0 and 1 inclusive")
            elif rule == ">= 0":
                if value < 0:
                    fail("must be >= 0")
            elif rule.startswith("exists in dim_") or rule == "dept id or ALL":
                if value not in lookups[name]:
                    fail(f"{value!r} does not satisfy {rule}")
                elif rule == "exists in dim_employee and active" and other("as_of_date") is not None:
                    as_of = other("as_of_date")
                    if not any(hire <= as_of and (exit_date is None or exit_date >= as_of) for hire, exit_date in active.get(value, [])):
                        fail("employee is not active on as_of_date")
            elif rule == "same for the whole batch":
                if len(batch_dates) > 1:
                    fail("as_of_date differs within batch (all non-null dates quarantined)")
            elif rule == "month end or start date":
                if value.day not in {1, calendar.monthrange(value.year, value.month)[1]}:
                    fail("must be month start or month end")
            elif rule == "first day of month":
                if value.day != 1:
                    fail("must be first day of month")
            elif rule == "YYYY-MM":
                if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value) or value.startswith("0000-"):
                    fail("must be valid YYYY-MM")
            elif rule in {"<= forecast_value", ">= forecast_value", "<= started_date"}:
                target = other("forecast_value" if "forecast_value" in rule else "started_date")
                if target is not None and ((rule.startswith("<=") and value > target) or (rule.startswith(">=") and value < target)):
                    fail(f"must be {rule}")
            elif rule == "required when status = Done; >= started_date":
                if other("started_date") is not None and value < other("started_date"):
                    fail("must be >= started_date")
            elif rule == "sprint end date":
                end = lookups["sprint_end"].get(row.get("sprint_id"))
                if end is not None and value != date.fromisoformat(end):
                    fail(f"must equal referenced sprint end date {end}")
            elif rule == "blank for attendance rows":
                if row.get("source_dataset") == "attendance_monthly_features":
                    fail("must be blank for attendance rows")
            elif rule == "semantic version text":
                if value not in APPROVED_MODEL_LABELS and not SEMVER.fullmatch(value):
                    fail("expected semantic version or explicitly approved model label")
            elif rule == "exists in source dataset":
                dataset = row.get("source_dataset")
                config = ANOMALY_REFERENCES.get(dataset)
                if config is None:
                    fail(f"unsupported source_dataset {dataset!r}; no reference mapping")
                    continue
                table, key, input_prefix, output_prefix = config
                if not value.startswith(input_prefix) or len(value) == len(input_prefix):
                    fail(f"expected {input_prefix} identifier for {dataset}")
                    continue
                identifier = output_prefix + value[len(input_prefix):]
                matches = anomaly_references[dataset].get(identifier, [])
                target = f"{table}.{key}={identifier!r}"
                if not matches:
                    fail(f"reference not found: {target}")
                    continue
                if len(matches) != 1:
                    fail(f"ambiguous reference: {target} has {len(matches)} rows; duplicate IDs are not resolved")
                    continue
                employee, period = matches[0]
                if is_blank(employee):
                    fail(f"referenced {table}.employee_id is missing")
                elif other("employee_id") is not None and employee != other("employee_id"):
                    fail(f"employee_id mismatch: anomaly {other('employee_id')!r}, referenced {employee!r} ({target})")
                try:
                    reference_period = parse_value(period, "date")
                except (ValueError, TypeError):
                    reference_period = None
                if reference_period is None:
                    fail(f"referenced {table}.period_end_date is missing or invalid: {period!r}")
                elif other("period") is not None:
                    anomaly_period = other("period")
                    if (anomaly_period.year, anomaly_period.month) != (reference_period.year, reference_period.month):
                        fail(f"period month mismatch: anomaly {anomaly_period:%Y-%m}, referenced {reference_period:%Y-%m} ({target})")
            elif rule == "one of the published codes":
                if value not in APPROVED_ANOMALY_REASON_CODES:
                    fail(f"unknown reason_code {value!r}; project-approved values: {', '.join(sorted(APPROVED_ANOMALY_REASON_CODES))}")
            elif rule in {"", "plain English", "text", "UTC", "blank only when To Do"}:
                pass  # Prose has no language classifier; UTC is enforced during parsing.
            else:
                raise ValueError(f"Unsupported contract rule: {name}: {rule}")
    return Validation(reasons, typed, warnings, schema_errors)


def original_values(source: Source, index: int) -> str:
    return json.dumps({"columns": list(source.frame.columns), "values": source.values[index]}, ensure_ascii=False)
