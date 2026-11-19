"""Build and validate the fixed, public-safe workforce aggregate package."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, localcontext
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any, Mapping

import pyarrow as pa
import pyarrow.parquet as pq


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PARENT = ROOT / "data" / "remediation"
DEFAULT_OUTPUT = ROOT / "data" / "public_workforce.json"
DEFAULT_PARQUET_OUTPUT = ROOT / "data" / "public_workforce.parquet"
DEFAULT_DASHBOARD_OUTPUT = ROOT / "public_data" / "public_workforce.json"
MAX_PUBLIC_DATA_BYTES = 50_000_000
SCHEMA_VERSION = 2
PUBLIC_PAGE_SCHEMA_VERSION = 1
HEADCOUNT_SECTION = "headcount_history"
HEADCOUNT_LABEL = "Company headcount"
_PUBLIC_VALUE_QUANTUM = Decimal("0.000000000000000001")
WORKFORCE_DIMENSIONS = (
    "department_name",
    "location_tier",
    "work_mode",
    "employee_level",
)
_PARQUET_SCHEMA = pa.schema(
    [
        pa.field("section", pa.string(), nullable=False),
        pa.field("label", pa.string(), nullable=False),
        pa.field("month", pa.date32(), nullable=False),
        pa.field("value", pa.int64()),
    ]
)
_PAGE_PARQUET_SCHEMA = pa.schema(
    [
        pa.field("section", pa.string(), nullable=False),
        pa.field("label", pa.string(), nullable=False),
        pa.field("month", pa.date32()),
        pa.field("value", pa.decimal128(38, 18)),
        pa.field("unit", pa.string(), nullable=False),
        pa.field("status", pa.string()),
        pa.field("text_value", pa.string()),
        pa.field("group_size", pa.int64()),
        pa.field("required_minimum", pa.int64()),
    ]
)
PUBLIC_PAGE_IDS = (
    "workforce",
    "breakdowns",
    "definitions",
    "attendance",
    "attrition",
    "productivity",
    "payroll",
    "budget",
    "profit_loss",
    "receivables",
    "cross_department",
    "ai_signals",
    "scorecard",
)
_METADATA_FIELDS = {
    "schema_version",
    "data_cutoff",
    "refreshed_at_utc",
    "reporting_verified_at_utc",
    "overall_quality_gate",
    "public_export_gate",
    "accepted_quality_exceptions",
    "certification",
    "minimum_group_size",
    "latest_month",
    "parquet_sha256",
}
_DASHBOARD_METADATA_FIELDS = {
    "public_page_tables",
    "ai_quality_gate",
    "forecast_error_status",
    "attrition_risk_status",
}
PUBLIC_EXPORT_ACCEPTED_EXCEPTIONS = {
    "DQ-C01": (
        "The prior June 2026 source-posting difference of INR 18,450 was "
        "reconciled by the source-supported payroll-run component rule. "
        "Finance confirmation is still recommended."
    ),
    "DQ-C11": (
        "DQ-C11 is NOT_EVALUATED because the attrition-risk feed failed "
        "validation; 430 rows were quarantined because as_of_date differs "
        "within the batch. Forecast error is unavailable until actuals exist. "
        "Person-level risk and unvalidated feeds are excluded."
    ),
}
_ACCEPTED_EXCEPTION_STATUSES = frozenset({"FAIL", "NOT_EVALUATED"})
_REQUIRED_WORKFORCE_METRICS = frozenset({"M01", "M02", "M03"})


class PublicDataBlocked(RuntimeError):
    """The source is not eligible for public release."""


def _validate_reporting_quality(quality: Mapping[str, Any]) -> list[dict[str, str]]:
    gate = quality.get("gate")
    if not isinstance(gate, str) or gate not in {"ALLOW", "BLOCK"}:
        raise PublicDataBlocked(f"Reporting quality gate is invalid: {gate!r}")

    checks = quality.get("checks")
    if not isinstance(checks, (list, tuple)) or not checks:
        raise PublicDataBlocked("Reporting DQ checks are unavailable")

    statuses: dict[str, str] = {}
    accepted_exceptions: list[dict[str, str]] = []
    for check in checks:
        if not isinstance(check, Mapping):
            raise PublicDataBlocked("A reporting DQ check record is invalid")
        check_id = check.get("check_id")
        status = check.get("status")
        if not isinstance(check_id, str) or not check_id or not isinstance(status, str):
            raise PublicDataBlocked("A reporting DQ check is missing its ID or status")
        if check_id in statuses:
            raise PublicDataBlocked(f"Duplicate reporting DQ check: {check_id}")
        statuses[check_id] = status

        if status == "PASS":
            continue
        reason = PUBLIC_EXPORT_ACCEPTED_EXCEPTIONS.get(check_id)
        if reason is None or status not in _ACCEPTED_EXCEPTION_STATUSES:
            raise PublicDataBlocked(
                f"Reporting DQ check {check_id} has blocking status {status}"
            )
        accepted_exceptions.append(
            {"check_id": check_id, "status": status, "reason": reason}
        )

    for check_id in PUBLIC_EXPORT_ACCEPTED_EXCEPTIONS:
        if check_id not in statuses:
            raise PublicDataBlocked(f"Reporting DQ check {check_id} is missing")

    expected_gate = "BLOCK" if accepted_exceptions else "ALLOW"
    if gate != expected_gate:
        raise PublicDataBlocked(
            "The reporting gate does not agree with its reporting DQ check statuses"
        )
    return accepted_exceptions


def _validate_workforce_scope(quality: Mapping[str, Any]) -> None:
    scope = quality.get("workforce_scope")
    if not isinstance(scope, (list, tuple)) or not scope:
        raise PublicDataBlocked("The workforce verification scope is unavailable")

    metrics: dict[str, Mapping[str, Any]] = {}
    for item in scope:
        if not isinstance(item, Mapping):
            raise PublicDataBlocked("A workforce verification result is invalid")
        metric = item.get("metric")
        if not isinstance(metric, str) or not metric or metric in metrics:
            raise PublicDataBlocked("A workforce verification metric is missing or duplicated")
        metrics[metric] = item
        if item.get("status") != "PASS":
            raise PublicDataBlocked("The workforce verification scope did not pass")

    for metric in _REQUIRED_WORKFORCE_METRICS:
        result = metrics.get(metric)
        if result is None or type(result.get("mismatches")) is not int or result["mismatches"] != 0:
            raise PublicDataBlocked(
                f"Workforce verification for {metric} must pass with 0 mismatches"
            )


def _validate_exception_metadata(payload: Mapping[str, Any]) -> None:
    exceptions = payload.get("accepted_quality_exceptions")
    if not isinstance(exceptions, list):
        raise ValueError("Public workforce quality exceptions are invalid")

    seen: set[str] = set()
    for exception in exceptions:
        if not isinstance(exception, dict) or set(exception) != {
            "check_id",
            "status",
            "reason",
        }:
            raise ValueError("Public workforce quality exception has an invalid structure")
        check_id = exception["check_id"]
        if (
            not isinstance(check_id, str)
            or not isinstance(exception["status"], str)
            or not isinstance(exception["reason"], str)
            or check_id in seen
            or check_id not in PUBLIC_EXPORT_ACCEPTED_EXCEPTIONS
            or exception["status"] not in _ACCEPTED_EXCEPTION_STATUSES
            or exception["reason"] != PUBLIC_EXPORT_ACCEPTED_EXCEPTIONS[check_id]
        ):
            raise ValueError("Public workforce quality exception is not authorized")
        seen.add(check_id)

    expected_gate = "BLOCK" if exceptions else "ALLOW"
    if payload.get("overall_quality_gate") != expected_gate:
        raise ValueError("Public workforce quality gate does not match its exceptions")


def _read_count(value: Any, label: str, minimum: int, *, nullable: bool = False) -> int | None:
    if value is None and nullable:
        return None
    if type(value) is not int or value < 0:
        raise ValueError(f"{label} must be a non-negative integer")
    if 0 < value < minimum:
        raise PublicDataBlocked(f"{label} is below the minimum group size")
    return value


def build_public_workforce_payload(
    product: Mapping[str, Any],
    report: Mapping[str, Any],
    *,
    refreshed_at: datetime | None = None,
) -> dict[str, Any]:
    """Project an already-authorized company-service result to public fields."""
    quality = report.get("reporting_quality")
    if not isinstance(quality, Mapping):
        raise ValueError("Reporting quality metadata is missing")
    accepted_exceptions = _validate_reporting_quality(quality)
    _validate_workforce_scope(quality)
    if quality.get("status") != "NOT_CERTIFIED":
        raise ValueError("Unexpected certification status in reporting metadata")

    minimum = product.get("minimum")
    if type(minimum) is not int or minimum < 5:
        raise ValueError("The workforce minimum group size is invalid")

    latest = product.get("end")
    months = product.get("monthly")
    distributions = product.get("distributions")
    if not isinstance(latest, date) or isinstance(latest, datetime):
        raise ValueError("The latest workforce month is invalid")
    if not isinstance(months, (list, tuple)) or not months:
        raise ValueError("The workforce month series is unavailable")
    if not isinstance(distributions, Mapping):
        raise ValueError("The workforce distributions are unavailable")

    public_months: list[dict[str, Any]] = []
    previous_month: date | None = None
    for index, row in enumerate(months, start=1):
        if not isinstance(row, Mapping):
            raise ValueError(f"Workforce month {index} is invalid")
        month = row.get("month")
        if not isinstance(month, date) or isinstance(month, datetime):
            raise ValueError(f"Workforce month {index} has an invalid date")
        if previous_month is not None and month <= previous_month:
            raise ValueError("Workforce months must be strictly increasing")
        count = _read_count(row.get("headcount"), f"Headcount for {month}", minimum, nullable=True)
        public_months.append({"month": month.isoformat(), "headcount": count})
        previous_month = month

    if previous_month != latest:
        raise ValueError("The workforce series does not end at its latest month")
    latest_headcount = _read_count(product.get("headcount"), "Latest headcount", minimum)
    if public_months[-1]["headcount"] != latest_headcount:
        raise ValueError("Latest headcount does not reconcile to the monthly series")

    public_distributions: dict[str, list[dict[str, Any]]] = {}
    for dimension in WORKFORCE_DIMENSIONS:
        rows = distributions.get(dimension)
        if not isinstance(rows, (list, tuple)):
            raise ValueError(f"The {dimension} distribution is unavailable")
        clean_rows = []
        for index, row in enumerate(rows, start=1):
            if not isinstance(row, Mapping):
                raise ValueError(f"The {dimension} group {index} is invalid")
            label = row.get("label")
            if not isinstance(label, str) or not label.strip():
                raise ValueError(f"The {dimension} group {index} has an invalid label")
            value = _read_count(row.get("value"), f"{dimension} group {label!r}", minimum)
            if value < minimum:
                raise PublicDataBlocked(f"{dimension} group {label!r} is below the minimum group size")
            clean_rows.append({"label": label.strip(), "value": value})
        if len({row["label"] for row in clean_rows}) != len(clean_rows):
            raise ValueError(f"The {dimension} distribution contains duplicate labels")
        if clean_rows and sum(row["value"] for row in clean_rows) != latest_headcount:
            raise ValueError(f"The {dimension} distribution does not reconcile to headcount")
        public_distributions[dimension] = clean_rows

    if not all(public_distributions.values()):
        raise PublicDataBlocked("At least one required workforce distribution is unavailable")

    next_month = date(latest.year + (latest.month == 12), 1 if latest.month == 12 else latest.month + 1, 1)
    cutoff = next_month - timedelta(days=1)
    evaluated_at = report.get("evaluated_at")
    if not isinstance(evaluated_at, str):
        raise ValueError("The reporting verification timestamp is missing")
    verified = datetime.fromisoformat(evaluated_at)
    if verified.tzinfo is None:
        raise ValueError("The reporting verification timestamp must include a timezone")
    refreshed_at = refreshed_at or datetime.now(timezone.utc)
    if refreshed_at.tzinfo is None:
        raise ValueError("The refresh timestamp must include a timezone")

    return {
        "schema_version": SCHEMA_VERSION,
        "data_cutoff": cutoff.isoformat(),
        "refreshed_at_utc": refreshed_at.astimezone(timezone.utc).isoformat(),
        "reporting_verified_at_utc": verified.astimezone(timezone.utc).isoformat(),
        "overall_quality_gate": quality["gate"],
        "public_export_gate": "ALLOW",
        "accepted_quality_exceptions": accepted_exceptions,
        "certification": quality["status"],
        "workforce": {
            "minimum_group_size": minimum,
            "latest_month": latest.isoformat(),
            "latest_headcount": latest_headcount,
            "months": public_months,
            "distributions": public_distributions,
        },
    }


def validate_public_workforce_payload(payload: Any) -> dict[str, Any]:
    """Validate the repository-managed public snapshot before dashboard use."""
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported public workforce data schema")
    required = {
        "schema_version",
        "data_cutoff",
        "refreshed_at_utc",
        "reporting_verified_at_utc",
        "overall_quality_gate",
        "public_export_gate",
        "accepted_quality_exceptions",
        "certification",
        "workforce",
    }
    if set(payload) != required:
        raise ValueError("Public workforce data has an unexpected field layout")
    if payload["public_export_gate"] != "ALLOW":
        raise PublicDataBlocked("The published workforce snapshot did not pass its export gate")
    _validate_exception_metadata(payload)
    if payload["certification"] != "NOT_CERTIFIED":
        raise ValueError("Unexpected public snapshot certification status")
    try:
        date.fromisoformat(payload["data_cutoff"])
        timestamps = {}
        for key in ("refreshed_at_utc", "reporting_verified_at_utc"):
            parsed = datetime.fromisoformat(payload[key])
            if parsed.tzinfo is None:
                raise ValueError
            timestamps[key] = parsed
    except (TypeError, ValueError):
        raise ValueError("Public workforce metadata has an invalid date or timestamp") from None
    if timestamps["refreshed_at_utc"] < timestamps["reporting_verified_at_utc"]:
        raise ValueError("Public refresh timestamp predates reporting verification")

    workforce = payload["workforce"]
    if not isinstance(workforce, dict) or set(workforce) != {
        "minimum_group_size",
        "latest_month",
        "latest_headcount",
        "months",
        "distributions",
    }:
        raise ValueError("Public workforce data has an invalid structure")
    minimum = workforce["minimum_group_size"]
    if type(minimum) is not int or minimum < 5:
        raise ValueError("Public workforce minimum group size is invalid")
    if not isinstance(workforce["latest_month"], str):
        raise ValueError("Public workforce latest month is invalid")
    try:
        latest_month = date.fromisoformat(workforce["latest_month"])
    except ValueError:
        raise ValueError("Public workforce latest month is invalid") from None
    next_month = date(
        latest_month.year + (latest_month.month == 12),
        1 if latest_month.month == 12 else latest_month.month + 1,
        1,
    )
    expected_cutoff = (next_month - timedelta(days=1)).isoformat()
    if payload["data_cutoff"] != expected_cutoff:
        raise ValueError("Public workforce data cutoff does not match the latest month")
    latest_count = _read_count(workforce["latest_headcount"], "Latest headcount", minimum)
    months = workforce["months"]
    if not isinstance(months, list) or not months:
        raise ValueError("Public workforce month series is unavailable")
    previous: date | None = None
    for row in months:
        if not isinstance(row, dict) or set(row) != {"month", "headcount"}:
            raise ValueError("Public workforce month row has an invalid structure")
        try:
            month = date.fromisoformat(row["month"])
        except (TypeError, ValueError):
            raise ValueError("Public workforce month has an invalid date") from None
        if previous is not None and month <= previous:
            raise ValueError("Public workforce months are not strictly increasing")
        _read_count(row["headcount"], f"Headcount for {month}", minimum, nullable=True)
        previous = month
    if previous != latest_month or months[-1]["headcount"] != latest_count:
        raise ValueError("Public workforce latest month does not reconcile")

    distributions = workforce["distributions"]
    dimensions = {"department_name", "location_tier", "work_mode", "employee_level"}
    if not isinstance(distributions, dict) or set(distributions) != dimensions:
        raise ValueError("Public workforce distributions are invalid")
    for dimension, rows in distributions.items():
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"Public workforce {dimension} distribution is unavailable")
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"label", "value"}:
                raise ValueError(f"Public workforce {dimension} group is invalid")
            if not isinstance(row["label"], str) or not row["label"].strip():
                raise ValueError(f"Public workforce {dimension} label is invalid")
            value = _read_count(row["value"], f"{dimension} group {row['label']!r}", minimum)
            if value < minimum:
                raise PublicDataBlocked(f"{dimension} group {row['label']!r} is below the minimum group size")
        if len({row["label"] for row in rows}) != len(rows):
            raise ValueError(f"Public workforce {dimension} distribution has duplicate labels")
        if sum(row["value"] for row in rows) != latest_count:
            raise ValueError(f"Public workforce {dimension} distribution does not reconcile")
    return payload


def load_public_workforce(path: str | Path) -> dict[str, Any]:
    metadata_path = Path(path)
    with metadata_path.open("r", encoding="utf-8") as handle:
        metadata = json.load(handle)
    if not isinstance(metadata, dict) or set(metadata) not in (
        _METADATA_FIELDS,
        _METADATA_FIELDS | _DASHBOARD_METADATA_FIELDS,
    ):
        raise ValueError("Public workforce metadata has an invalid structure")
    if metadata["schema_version"] != SCHEMA_VERSION:
        raise ValueError("Unsupported public workforce data schema")

    parquet_path = metadata_path.with_suffix(".parquet")
    if metadata_path.stat().st_size + parquet_path.stat().st_size > MAX_PUBLIC_DATA_BYTES:
        raise ValueError("Public dashboard export exceeds the 50 MB project safety limit")
    parquet_bytes = parquet_path.read_bytes()
    if hashlib.sha256(parquet_bytes).hexdigest() != metadata["parquet_sha256"]:
        raise ValueError("Public workforce Parquet checksum does not match metadata")
    try:
        table = pq.ParquetFile(pa.BufferReader(parquet_bytes)).read()
    except (pa.ArrowException, OSError) as exc:
        raise ValueError("Public workforce Parquet data is invalid") from exc
    if table.schema.names != _PARQUET_SCHEMA.names or any(
        table.schema.field(name).type != _PARQUET_SCHEMA.field(name).type
        for name in _PARQUET_SCHEMA.names
    ):
        raise ValueError("Public workforce Parquet schema is invalid")

    try:
        latest_month = date.fromisoformat(metadata["latest_month"])
    except (TypeError, ValueError):
        raise ValueError("Public workforce metadata has an invalid latest month") from None
    months: list[dict[str, Any]] = []
    distributions: dict[str, list[dict[str, Any]]] = {
        dimension: [] for dimension in WORKFORCE_DIMENSIONS
    }
    for row in table.to_pylist():
        section = row["section"]
        if section == HEADCOUNT_SECTION:
            if row["label"] != HEADCOUNT_LABEL:
                raise ValueError("Public workforce headcount row has an invalid label")
            months.append({"month": row["month"], "headcount": row["value"]})
        elif section in distributions:
            if row["month"] != latest_month:
                raise ValueError("Public workforce breakdown month does not match metadata")
            distributions[section].append({"label": row["label"], "value": row["value"]})
        else:
            raise ValueError(f"Unexpected public workforce Parquet section: {section!r}")

    months.sort(key=lambda row: row["month"] or date.min)
    latest_rows = [row for row in months if row["month"] == latest_month]
    if len(latest_rows) != 1:
        raise ValueError("Public workforce Parquet data has no unique latest month")
    payload = {
        key: metadata[key]
        for key in (
            "schema_version",
            "data_cutoff",
            "refreshed_at_utc",
            "reporting_verified_at_utc",
            "overall_quality_gate",
            "public_export_gate",
            "accepted_quality_exceptions",
            "certification",
        )
    }
    payload["workforce"] = {
        "minimum_group_size": metadata["minimum_group_size"],
        "latest_month": metadata["latest_month"],
        "latest_headcount": latest_rows[0]["headcount"],
        "months": [
            {"month": row["month"].isoformat(), "headcount": row["headcount"]}
            if isinstance(row["month"], date)
            else {"month": row["month"], "headcount": row["headcount"]}
            for row in months
        ],
        "distributions": distributions,
    }
    return validate_public_workforce_payload(payload)


def is_public_snapshot_fresh(
    payload: Mapping[str, Any],
    *,
    now: datetime | None = None,
    max_age: timedelta = timedelta(hours=24),
) -> bool:
    refreshed = datetime.fromisoformat(payload["refreshed_at_utc"])
    if refreshed.tzinfo is None:
        return False
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("Current time must include a timezone")
    age = now.astimezone(timezone.utc) - refreshed.astimezone(timezone.utc)
    return timedelta(0) <= age <= max_age


def _parquet_table(payload: Mapping[str, Any]) -> pa.Table:
    workforce = payload["workforce"]
    latest_month = date.fromisoformat(workforce["latest_month"])
    rows = [
        {
            "section": HEADCOUNT_SECTION,
            "label": HEADCOUNT_LABEL,
            "month": date.fromisoformat(row["month"]),
            "value": row["headcount"],
        }
        for row in workforce["months"]
    ]
    for dimension in WORKFORCE_DIMENSIONS:
        rows.extend(
            {
                "section": dimension,
                "label": row["label"],
                "month": latest_month,
                "value": row["value"],
            }
            for row in workforce["distributions"][dimension]
        )
    return pa.Table.from_pylist(rows, schema=_PARQUET_SCHEMA)


def _stage_bytes(directory: Path, prefix: str, content: bytes) -> Path:
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=prefix,
        suffix=".tmp",
        dir=directory,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError:
        if temporary.exists():
            temporary.unlink()
        raise
    return temporary


def _write_snapshot(
    output: Path,
    payload: Mapping[str, Any],
    *,
    parquet_output: Path | None = None,
) -> Path:
    validated = validate_public_workforce_payload(dict(payload))
    parquet_output = parquet_output or output.with_suffix(".parquet")
    if output.parent.resolve() != parquet_output.parent.resolve() or output == parquet_output:
        raise ValueError("Public workforce Parquet and metadata files must be siblings")

    parquet_buffer = pa.BufferOutputStream()
    pq.write_table(_parquet_table(validated), parquet_buffer, compression="zstd")
    parquet_bytes = parquet_buffer.getvalue().to_pybytes()
    workforce = validated["workforce"]
    metadata = {
        key: validated[key]
        for key in (
            "schema_version",
            "data_cutoff",
            "refreshed_at_utc",
            "reporting_verified_at_utc",
            "overall_quality_gate",
            "public_export_gate",
            "accepted_quality_exceptions",
            "certification",
        )
    }
    metadata.update(
        minimum_group_size=workforce["minimum_group_size"],
        latest_month=workforce["latest_month"],
        parquet_sha256=hashlib.sha256(parquet_bytes).hexdigest(),
    )
    metadata_bytes = (
        json.dumps(metadata, ensure_ascii=True, indent=2, allow_nan=False) + "\n"
    ).encode("utf-8")
    if len(metadata_bytes) + len(parquet_bytes) > MAX_PUBLIC_DATA_BYTES:
        raise ValueError("Public workforce export exceeds the 50 MB project safety limit")
    output.parent.mkdir(parents=True, exist_ok=True)
    staged_parquet = _stage_bytes(
        parquet_output.parent,
        f".{parquet_output.stem}.",
        parquet_bytes,
    )
    staged_metadata: Path | None = None
    try:
        staged_metadata = _stage_bytes(output.parent, f".{output.stem}.", metadata_bytes)
        previous_parquet = parquet_output.read_bytes() if parquet_output.exists() else None
    except OSError:
        for temporary in (staged_parquet, staged_metadata):
            if temporary is not None and temporary.exists():
                temporary.unlink()
        raise
    parquet_replaced = False
    try:
        os.replace(staged_parquet, parquet_output)
        parquet_replaced = True
        os.replace(staged_metadata, output)
    except OSError:
        if parquet_replaced:
            if previous_parquet is None:
                parquet_output.unlink()
            else:
                restore = _stage_bytes(
                    parquet_output.parent,
                    f".{parquet_output.stem}.restore.",
                    previous_parquet,
                )
                os.replace(restore, parquet_output)
        raise
    finally:
        for temporary in (staged_parquet, staged_metadata):
            if temporary is not None and temporary.exists():
                temporary.unlink()
    return output


def export_public_workforce(
    *,
    parent: str | Path = DEFAULT_PARENT,
    output: str | Path = DEFAULT_OUTPUT,
    parquet_output: str | Path | None = None,
) -> Path:
    """Export workforce data only after the scoped export checks pass."""
    parent = Path(parent)
    try:
        latest = json.loads((parent / "latest.json").read_text(encoding="utf-8"))
        generation = latest["generation"]
    except (OSError, ValueError, KeyError, TypeError):
        raise PublicDataBlocked("The current reporting generation is unavailable") from None
    if not isinstance(generation, str) or not re.fullmatch(r"[0-9a-f]{32}", generation):
        raise PublicDataBlocked("The current reporting generation identifier is invalid")

    generation_dir = parent / generation
    try:
        report = json.loads((generation_dir / "report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise PublicDataBlocked("The current reporting quality report is unavailable") from None
    quality = report.get("reporting_quality")
    if not isinstance(quality, Mapping):
        raise PublicDataBlocked("The current reporting quality metadata is unavailable")
    _validate_reporting_quality(quality)
    _validate_workforce_scope(quality)

    try:
        token = (parent / "owner_token.txt").read_text(encoding="utf-8").strip()
    except OSError:
        raise PublicDataBlocked("The local reporting owner credential is unavailable") from None

    from .company_reporting import CompanyService

    authority = CompanyService(parent, generation, owner_token=token)
    caller = authority.authenticate(token)
    catalog = authority.query(caller, catalog_only=True)
    product = authority.query(
        caller,
        start=catalog["default_start"],
        end=catalog["default_end"],
        departments=[key for key, _ in catalog["departments"]],
    )
    payload = build_public_workforce_payload(product, report)
    return _write_snapshot(
        Path(output),
        payload,
        parquet_output=(
            Path(parquet_output)
            if parquet_output is not None
            else Path(output).with_suffix(".parquet")
        ),
    )


def _public_row(
    section: str,
    label: str,
    *,
    month: date | None = None,
    value: Any = None,
    unit: str = "number",
    status: str | None = None,
    text_value: str | None = None,
    group_size: int | None = None,
    required_minimum: int | None = None,
    suppression_group: str | None = None,
    suppressed: bool = False,
) -> dict[str, Any]:
    if not isinstance(section, str) or not section or not isinstance(label, str) or not label:
        raise ValueError("A public page row is missing its section or label")
    if month is not None and (not isinstance(month, date) or isinstance(month, datetime)):
        raise ValueError("A public page row has an invalid month")
    if group_size is not None and (type(group_size) is not int or group_size < 0):
        raise ValueError("A public page row has an invalid group size")
    if required_minimum is not None and (
        type(required_minimum) is not int or required_minimum < 5
    ):
        raise ValueError("A public page row has an invalid minimum group size")
    if value is not None:
        if isinstance(value, bool):
            raise ValueError("A public page value cannot be boolean")
        try:
            value = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError("A public page value is not numeric") from exc
        if not value.is_finite():
            raise ValueError("A public page value is non-finite or exceeds stored precision")
        if value.as_tuple().exponent < -18:
            try:
                with localcontext() as context:
                    context.prec = 38
                    value = value.quantize(_PUBLIC_VALUE_QUANTUM)
            except InvalidOperation as exc:
                raise ValueError(
                    "A public page value is non-finite or exceeds stored precision"
                ) from exc
    if text_value is not None and not isinstance(text_value, str):
        raise ValueError("A public page text value is invalid")
    return {
        "section": section,
        "label": label,
        "month": month,
        "value": value,
        "unit": unit,
        "status": status,
        "text_value": text_value,
        "group_size": group_size,
        "required_minimum": required_minimum,
        "_suppression_group": suppression_group,
        "_suppressed": suppressed,
    }


def suppress_complementary_groups(
    tables: Mapping[str, list[dict[str, Any]]],
    *,
    minimum_group_size: int = 5,
) -> dict[str, list[dict[str, Any]]]:
    """Withhold a whole linked partition if any small/suppressed cell is present."""
    blocked: set[str] = set()
    for rows in tables.values():
        for row in rows:
            group = row.get("_suppression_group")
            size = row.get("group_size")
            required = row.get("required_minimum") or minimum_group_size
            small = size is not None and 0 < size < required
            if row.get("_suppressed") or small:
                if not isinstance(group, str) or not group:
                    raise PublicDataBlocked(
                        "A suppressed public cell has no complementary-suppression group"
                    )
                blocked.add(group)

    result: dict[str, list[dict[str, Any]]] = {}
    for page, rows in tables.items():
        result[page] = [
            row for row in rows
            if not row.get("_suppressed")
            and row.get("_suppression_group") not in blocked
            and not (
                row.get("group_size") is not None
                and 0 < row["group_size"] < (row.get("required_minimum") or minimum_group_size)
            )
        ]
    return result


_DEFINITIONS = (
    ("Metric definitions", "Published values retain the existing governed metric definitions; no metric is recomputed from raw records in the public app."),
    ("Reporting coverage", "Each page shows the source data cutoff and the snapshot refresh time. Historical periods with unavailable source data remain unavailable, not zero."),
    ("Privacy", "Only fixed aggregate outputs are published. Small groups are withheld or combined, and linked partitions use complementary suppression."),
    ("AI use", "AI-generated outputs are estimates for human review, not proof of wrongdoing, loss, or a future outcome."),
)


def project_public_page_rows(
    workforce: Mapping[str, Any],
    products: Mapping[str, Any],
    *,
    minimum_group_size: int = 5,
) -> dict[str, list[dict[str, Any]]]:
    """Select public columns from already-authorized reporting service products."""
    if minimum_group_size < 5:
        raise ValueError("The public minimum group size cannot be below five")
    tables: dict[str, list[dict[str, Any]]] = {page: [] for page in PUBLIC_PAGE_IDS}
    workforce_data = workforce["workforce"]
    for item in workforce_data["months"]:
        month = date.fromisoformat(item["month"])
        count = item["headcount"]
        if count is not None:
            group = f"workforce-count:{month.isoformat()}"
            tables["workforce"].append(_public_row(
                "headcount", "Company", month=month, value=count, unit="employees",
                group_size=count, required_minimum=minimum_group_size,
                suppression_group=group,
            ))
    for dimension, groups in workforce_data["distributions"].items():
        for item in groups:
            tables["breakdowns"].append(_public_row(
                dimension, item["label"], month=date.fromisoformat(workforce_data["latest_month"]),
                value=item["value"], unit="employees", group_size=item["value"],
                required_minimum=minimum_group_size,
                suppression_group=f"workforce-count:{workforce_data['latest_month']}",
            ))
    for title, text in _DEFINITIONS:
        tables["definitions"].append(
            _public_row("definition", title, unit="text", text_value=text)
        )

    attendance = products["attendance"]
    attendance_units = {
        "attendance_rate": "%",
        "late_arrivals": "events",
        "late_rate": "%",
        "overtime_hours": "hours",
        "leave_days": "days",
    }
    for field, unit in attendance_units.items():
        value = attendance["totals"].get(field)
        if value is not None:
            tables["attendance"].append(_public_row(
                field, "Selected period", value=value, unit=unit,
                status=attendance["totals"].get("calculation_status", {}).get(field),
            ))
    for leave in attendance["totals"].get("leave_by_type", []):
        if leave.get("days") is not None:
            tables["attendance"].append(_public_row(
                "leave_by_type", leave["label"], value=leave["days"], unit="days",
            ))
    for item in attendance.get("monthly", []):
        for field, unit in attendance_units.items():
            value = item.get(field)
            if value is not None:
                tables["attendance"].append(_public_row(
                    field, "Company", month=item["month"], value=value, unit=unit,
                    status=item.get("calculation_status", {}).get(field),
                ))
        for leave in item.get("leave_by_type", []):
            if leave.get("days") is not None:
                tables["attendance"].append(_public_row(
                    "leave_by_type", leave["label"], month=item["month"],
                    value=leave["days"], unit="days",
                ))
    for item in attendance.get("department_monthly", []):
        for field, unit in attendance_units.items():
            value = item.get(field)
            if value is not None:
                tables["attendance"].append(_public_row(
                    field, item["label"], month=item["month"], value=value,
                    unit=unit,
                    status=item.get("calculation_status", {}).get(field),
                ))
        for leave in item.get("leave_by_type", []):
            if leave.get("days") is not None:
                tables["attendance"].append(_public_row(
                    "leave_by_type", f"{item['label']} · {leave['label']}",
                    month=item["month"], value=leave["days"], unit="days",
                ))
    for item in attendance.get("calendar", {}).get("monthly", []):
        for field, unit in (
            ("working_days", "days"), ("holiday_count", "days"),
            ("weekend_days", "days"), ("long_weekends", "periods"),
        ):
            if item.get(field) is not None:
                tables["attendance"].append(_public_row(
                    f"calendar_{field}", "Company", month=item["month"],
                    value=item[field], unit=unit,
                ))

    attrition = products["attrition"]
    for item in attrition.get("monthly", []):
        suppression_group = "attrition-protected-counts"
        if item.get("exits") is not None:
            tables["attrition"].append(_public_row(
                "exits", "Company", month=item["month"], value=item["exits"],
                unit="employees", group_size=item["exits"],
                required_minimum=minimum_group_size,
                suppression_group=suppression_group,
            ))
        if item.get("rate") is not None:
            if item.get("exits") is None:
                tables["attrition"].append(_public_row(
                    "attrition_rate", "Company", month=item["month"],
                    unit="%", required_minimum=minimum_group_size,
                    suppression_group=suppression_group, suppressed=True,
                ))
                continue
            tables["attrition"].append(_public_row(
                "attrition_rate", "Company", month=item["month"], value=item["rate"],
                unit="%", group_size=item["exits"],
                required_minimum=minimum_group_size,
                suppression_group=suppression_group,
            ))
    for item in attrition.get("departmental", []):
        for field, unit, threshold in (
            ("exits", "employees", minimum_group_size), ("rate", "%", 10),
        ):
            value = item.get(field)
            if value is not None:
                tables["attrition"].append(_public_row(
                    field, item["label"], month=attrition["end"], value=value, unit=unit,
            group_size=(
                int(value) if field == "exits"
                else item.get("exits")
            ),
                    required_minimum=threshold,
            suppression_group="attrition-protected-counts",
                ))
    for item in attrition.get("tenure", []):
        if item.get("value") is not None:
            tables["attrition"].append(_public_row(
                "tenure_exits", item["label"], month=attrition["end"],
                value=item["value"], unit="employees", group_size=item["value"],
                required_minimum=minimum_group_size,
                suppression_group="attrition-protected-counts",
            ))
    tables["attrition"].append(_public_row(
        "risk_disclosure", "Not published", unit="text",
        text_value=(
            "Predicted-risk data is not published because the attrition-risk "
            "feed failed validation (DQ-C11 NOT_EVALUATED)."
        ),
    ))

    productivity_items = products["productivity"]
    if isinstance(productivity_items, Mapping):
        productivity_items = [productivity_items]
    for product_index, product in enumerate(productivity_items):
        team = product["teams"]
        selected_team = next(
            item for item in team if item["team_id"] == product["selected_team"]
        )
        team_label = selected_team["team_name"]
        for item in product.get("trend", []):
            for field, unit in (
                ("velocity", "points"), ("cycle", "days"), ("on_time", "%"),
                ("blocked", "tasks"), ("reopened", "tasks"), ("overdue", "tasks"),
                ("assigned", "tasks"), ("done", "tasks"),
            ):
                value = item.get(field)
                if value is not None:
                    tables["productivity"].append(_public_row(
                        field,
                        f"{team_label} · {item.get('sprint_name') or item['sprint_id']}",
                        month=item["end_date"].replace(day=1),
                        value=value, unit=unit, group_size=item.get("assigned", 5),
                        required_minimum=minimum_group_size,
                        suppression_group="productivity-task-partition",
                    ))
        if product_index == 0 and product.get("comparison"):
            for item in product["comparison"]:
                for field, unit in (
                    ("cycle", "days"), ("on_time", "%"), ("blocked", "tasks"),
                    ("reopened", "tasks"), ("overdue", "tasks"), ("assigned", "tasks"),
                    ("done", "tasks"),
                ):
                    value = item.get(field)
                    if value is not None:
                        tables["productivity"].append(_public_row(
                            field, item["team_name"], value=value, unit=unit,
                            group_size=item.get("assigned", 5),
                            required_minimum=minimum_group_size,
                            suppression_group="productivity-task-partition",
                        ))

    payroll = products["payroll"]
    for item in payroll.get("trend", []):
        for field, unit in (
            ("gross", "INR"), ("net", "INR"), ("employer", "INR"),
            ("payroll_employees", "employees"), ("cost_per_employee", "INR/person"),
        ):
            value = item.get(field)
            if value is not None and item.get("status") == "AVAILABLE":
                tables["payroll"].append(_public_row(
                    field, "Company", month=item["month"], value=value, unit=unit,
                    group_size=item.get("payroll_employees"),
                    required_minimum=minimum_group_size,
                    suppression_group=f"payroll-count:{item['month'].isoformat()}",
                ))
    for item in payroll.get("monthly_comparison", []):
        if item.get("status") != "AVAILABLE":
            continue
        for field, unit in (
            ("gross", "INR"), ("net", "INR"), ("employer", "INR"),
            ("payroll_employees", "employees"), ("cost_per_employee", "INR/person"),
        ):
            value = item.get(field)
            if value is not None:
                tables["payroll"].append(_public_row(
                    field, item["label"], month=item["month"], value=value, unit=unit,
                    group_size=item.get("payroll_employees"),
                    required_minimum=minimum_group_size,
                    suppression_group=f"payroll-count:{item['month'].isoformat()}",
                ))
    for item in payroll.get("roles", []):
        if item.get("status") != "AVAILABLE":
            continue
        for field, unit in (("gross", "INR"), ("net", "INR"), ("employer", "INR")):
            if item.get(field) is not None:
                tables["payroll"].append(_public_row(
                    f"role_{field}", item["label"], value=item[field], unit=unit,
                    group_size=minimum_group_size, required_minimum=minimum_group_size,
                    suppression_group="payroll-roles",
                ))

    budget = products["budget"]
    for item in budget.get("monthly", []):
        for field, unit in (
            ("budget", "INR"), ("actual", "INR"), ("variance", "INR"),
            ("variance_pct", "%"),
        ):
            if item.get(field) is not None:
                tables["budget"].append(_public_row(
                    field, item["label"], month=item["month"], value=item[field], unit=unit,
                    group_size=minimum_group_size, required_minimum=minimum_group_size,
                    suppression_group=f"budget:{item['month'].isoformat()}",
                ))
    company_variance = budget.get("company_budget_variance")
    if company_variance is not None:
        for field, section, unit in (
            ("actual", "company_budget_actual", "INR"),
            ("budget", "company_budget_budget", "INR"),
            ("variance", "company_budget_variance", "INR"),
            ("variance_pct", "company_budget_variance_pct", "%"),
        ):
            tables["budget"].append(_public_row(
                section, "Company", month=company_variance["end_month"],
                value=company_variance[field], unit=unit,
            ))
    for item in budget.get("scorecard", []):
        for field, unit in (("actual", "%"), ("target", "%")):
            if item.get(field) is not None:
                tables["budget"].append(_public_row(
                    f"kpi_{field}_{item['kpi']}", item["label"], month=item["month"],
                    value=item[field], unit=unit, status=item.get("status"),
                    group_size=minimum_group_size, required_minimum=minimum_group_size,
                    suppression_group=f"budget-kpi:{item['kpi']}:{item['month'].isoformat()}",
                ))

    for product in products["profit_loss"]:
        month = product["selected_month"]
        totals = product["totals"]
        for field, unit in (
            ("revenue", "INR"), ("expenses", "INR"), ("profit", "INR"),
            ("margin_pct", "%"),
        ):
            if totals.get(field) is not None:
                tables["profit_loss"].append(_public_row(
                    field, "Company", month=month, value=totals[field], unit=unit,
                ))
        for item in product.get("categories", []):
            if item.get("amount") is not None:
                tables["profit_loss"].append(_public_row(
                    "expense_category", item["account_name"], month=month,
                    value=item["amount"], unit="INR",
                    group_size=item.get("source_rows"),
                    required_minimum=minimum_group_size,
                    suppression_group=f"pnl-categories:{month.isoformat()}",
                ))
        vendors = product.get("top_vendors", [])
        vendor_group = f"vendor-top10:{month.isoformat()}"
        if any(0 < item.get("source_rows", 0) < minimum_group_size for item in vendors):
            tables["profit_loss"].append(_public_row(
                "top_vendor_total", "Protected vendor partition", month=month,
                unit="INR", suppressed=True, suppression_group=vendor_group,
            ))
        for item in vendors:
            if item.get("amount") is not None:
                tables["profit_loss"].append(_public_row(
                    "top_vendor_total", item["vendor_name"], month=month,
                    value=item["amount"], unit="INR",
                    group_size=item.get("source_rows"),
                    required_minimum=minimum_group_size,
                    suppression_group=vendor_group,
                ))

    receivables = products["receivables"]
    for item in receivables.get("ageing", []):
        if item.get("amount") is not None:
            tables["receivables"].append(_public_row(
                "ageing", item["bucket"], value=item["amount"], unit="INR",
                group_size=item.get("invoices"),
                required_minimum=minimum_group_size,
                suppression_group="receivables-client-partitions",
            ))
    for item in receivables.get("cash", []):
        for field in ("cash_in", "cash_out"):
            if item.get(field) is not None:
                tables["receivables"].append(_public_row(
                    field, "Company", month=item["month"], value=item[field], unit="INR",
                ))
    priority = {item["client_id"]: item for item in receivables.get("priority", [])}
    client_rows = []
    for item in receivables.get("behaviour", []):
        overdue = priority.get(item["client_id"])
        overdue_count = overdue["overdue_count"] if overdue else 0
        settled_count = item["settled_count"]
        if (0 < overdue_count < minimum_group_size
                or 0 < settled_count < minimum_group_size):
            client_rows.append(_public_row(
                "client_total", "Protected client partition", unit="INR",
                suppressed=True, suppression_group="receivables-client-partitions",
            ))
            continue
        if overdue_count >= minimum_group_size and overdue:
            client_rows.append(_public_row(
                "client_overdue", item["client_name"],
                value=overdue["overdue_balance"], unit="INR",
                group_size=overdue_count, required_minimum=minimum_group_size,
                suppression_group="receivables-client-partitions",
            ))
        if settled_count >= minimum_group_size and item.get("average_days") is not None:
            client_rows.append(_public_row(
                "client_average_days_to_pay", item["client_name"],
                value=item["average_days"], unit="days",
                group_size=settled_count, required_minimum=minimum_group_size,
                suppression_group="receivables-client-partitions",
            ))
    tables["receivables"].extend(client_rows)

    cross = products["cross_department"]
    for item in cross.get("monthly", []):
        for field, unit, threshold in (
            ("headcount_start", "employees", minimum_group_size),
            ("headcount_end", "employees", minimum_group_size),
            ("hires", "employees", minimum_group_size),
            ("exits", "employees", minimum_group_size),
            ("employer_cost", "INR", minimum_group_size),
            ("gross_pay", "INR", minimum_group_size),
            ("overtime_hours", "hours", minimum_group_size),
            ("overtime_cost", "INR", minimum_group_size),
            ("leave_days", "days", minimum_group_size),
            ("attendance_rate", "%", minimum_group_size),
            ("attrition_pct", "%", 10),
        ):
            value = item.get(field)
            if value is not None:
                group_size = (
                    int(value) if field in {"headcount_start", "headcount_end", "hires", "exits"}
                    else item.get("paid_employees") if field in {"employer_cost", "gross_pay", "overtime_cost", "overtime_hours"}
                    else None
                )
                tables["cross_department"].append(_public_row(
                    field, item["label"], month=item["month"], value=value, unit=unit,
                    group_size=group_size, required_minimum=threshold,
                    suppression_group=f"cross-department:{item['month'].isoformat()}",
                ))

    ai = products["ai_signals"]
    for item in ai.get("anomalies", []):
        tables["ai_signals"].append(_public_row(
            "anomaly_count", f"{item['source']} · {item['label']}",
            value=item["count"], unit="flagged cases",
            group_size=item["count"], required_minimum=minimum_group_size,
            suppression_group=f"ai-anomalies:{item['source']}",
        ))
        if item.get("exposure") is not None:
            tables["ai_signals"].append(_public_row(
                "money_at_risk", f"{item['source']} · {item['label']}",
                value=item["exposure"], unit="INR",
                group_size=item["count"], required_minimum=minimum_group_size,
                suppression_group=f"ai-anomalies:{item['source']}",
            ))
    for product in ai.get("forecasts", []):
        for item in product.get("errors", []):
            group = f"ai-forecast:{item['metric']}:{product['scope']}"
            for field, section in (
                ("forecast", "forecast"), ("lower", "lower_80"), ("upper", "upper_80"),
            ):
                if item.get(field) is not None:
                    tables["ai_signals"].append(_public_row(
                        f"{section}_{item['metric']}", product["scope"],
                        month=item["month"], value=item[field], unit=item["unit"],
                        group_size=minimum_group_size, required_minimum=minimum_group_size,
                        suppression_group=group,
                    ))
    tables["ai_signals"].append(_public_row(
        "quality_disclosure", "AI quality gate", unit="text",
        text_value=(
            "The AI quality gate (DQ-C11) is NOT_EVALUATED because the "
            "attrition-risk feed failed validation (430 rows were quarantined "
            "because as_of_date differs within the batch). Forecast error is "
            "unavailable until actuals exist."
        ),
    ))

    scorecard = products["scorecard"]
    for product in scorecard:
        for card in product.get("cards", []):
            if card.get("value") is not None:
                tables["scorecard"].append(_public_row(
                    f"metric_{card['metric']}", card["label"], month=card["month"],
                    value=card["value"], unit=card["unit"],
                    group_size=minimum_group_size if card["minimum"] else None,
                    required_minimum=minimum_group_size if card["minimum"] else None,
                    suppression_group=f"scorecard:{card['metric']}:{card['month'].isoformat()}",
                ))
        for item in product.get("department_comparisons", []):
            for field, unit in (("actual", "%"), ("target", "%")):
                if item.get(field) is not None:
                    tables["scorecard"].append(_public_row(
                        f"department_{field}_{item['metric']}", item["label"],
                        month=item["month"], value=item[field], unit=unit,
                        status=item.get("status"), group_size=minimum_group_size,
                        required_minimum=minimum_group_size,
                        suppression_group=f"scorecard-department:{item['metric']}:{item['month'].isoformat()}",
                    ))

    return suppress_complementary_groups(
        tables, minimum_group_size=minimum_group_size
    )


def _validate_public_page_rows(
    tables: Mapping[str, list[dict[str, Any]]],
    *,
    minimum_group_size: int,
) -> dict[str, list[dict[str, Any]]]:
    if set(tables) != set(PUBLIC_PAGE_IDS):
        raise ValueError("Public dashboard page inventory is incomplete or unexpected")
    cleaned: dict[str, list[dict[str, Any]]] = {}
    for page in PUBLIC_PAGE_IDS:
        rows = tables[page]
        if not isinstance(rows, list) or not rows:
            raise PublicDataBlocked(f"Public page {page} has no approved aggregate data")
        cleaned_rows = []
        for row in rows:
            if set(row) != {
                "section", "label", "month", "value", "unit", "status",
                "text_value", "group_size", "required_minimum",
                "_suppression_group", "_suppressed",
            }:
                raise ValueError(f"Public page {page} has an unexpected row layout")
            if row["_suppressed"]:
                continue
            size = row["group_size"]
            minimum = row["required_minimum"] or minimum_group_size
            if size is not None and 0 < size < minimum:
                raise PublicDataBlocked(f"Public page {page} contains a below-minimum group")
            if row["value"] is None and row["text_value"] is None:
                continue
            cleaned_rows.append({key: row[key] for key in _PAGE_PARQUET_SCHEMA.names})
        if not cleaned_rows:
            raise PublicDataBlocked(f"Public page {page} has no releasable rows")
        cleaned[page] = cleaned_rows
    return cleaned


def build_public_dashboard_payload(
    workforce_product: Mapping[str, Any],
    products: Mapping[str, Any],
    report: Mapping[str, Any],
    *,
    refreshed_at: datetime | None = None,
) -> dict[str, Any]:
    """Build the public contract from authorized service outputs, not source rows."""
    quality = report.get("reporting_quality")
    if not isinstance(quality, Mapping):
        raise ValueError("Reporting quality metadata is missing")
    accepted = _validate_reporting_quality(quality)
    _validate_workforce_scope(quality)
    if quality.get("status") != "NOT_CERTIFIED":
        raise ValueError("Unexpected certification status in reporting metadata")
    minimum = workforce_product.get("minimum")
    if type(minimum) is not int or minimum < 5:
        raise ValueError("The workforce minimum group size is invalid")
    required_products = {
        "attendance", "attrition", "productivity", "payroll", "budget",
        "profit_loss", "receivables", "cross_department", "ai_signals", "scorecard",
    }
    if not isinstance(products, Mapping) or set(products) != required_products:
        raise ValueError("Public reporting products are incomplete or unexpected")

    workforce_payload = build_public_workforce_payload(
        workforce_product, report, refreshed_at=refreshed_at
    )
    page_rows = project_public_page_rows(
        workforce_payload, products, minimum_group_size=minimum
    )
    refreshed = datetime.fromisoformat(workforce_payload["refreshed_at_utc"])
    return {
        "workforce_payload": workforce_payload,
        "page_rows": page_rows,
        "minimum_group_size": minimum,
        "data_cutoff": workforce_payload["data_cutoff"],
        "refreshed_at_utc": refreshed.astimezone(timezone.utc).isoformat(),
        "overall_quality_gate": quality["gate"],
        "public_export_gate": "ALLOW",
        "accepted_quality_exceptions": accepted,
        "ai_quality_gate": "BLOCK",
        "forecast_error_status": "AWAITING_ACTUAL",
        "attrition_risk_status": "NOT_PUBLISHED_FEED_FAILED_VALIDATION",
    }


def validate_public_dashboard_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict) or set(payload) != {
        "workforce_payload", "page_rows", "minimum_group_size", "data_cutoff",
        "refreshed_at_utc", "overall_quality_gate", "public_export_gate",
        "accepted_quality_exceptions", "ai_quality_gate",
        "forecast_error_status", "attrition_risk_status",
    }:
        raise ValueError("Public dashboard payload has an invalid structure")
    workforce = validate_public_workforce_payload(payload["workforce_payload"])
    minimum = payload["minimum_group_size"]
    if type(minimum) is not int or minimum < 5:
        raise ValueError("Public dashboard minimum group size is invalid")
    if payload["data_cutoff"] != workforce["data_cutoff"]:
        raise ValueError("Public dashboard cutoff does not match the workforce snapshot")
    if payload["refreshed_at_utc"] != workforce["refreshed_at_utc"]:
        raise ValueError("Public dashboard refresh timestamp does not match its snapshot")
    if payload["overall_quality_gate"] != workforce["overall_quality_gate"]:
        raise ValueError("Public dashboard quality gate does not match its snapshot")
    if payload["public_export_gate"] != "ALLOW":
        raise PublicDataBlocked("The public dashboard export gate did not pass")
    if payload["accepted_quality_exceptions"] != workforce["accepted_quality_exceptions"]:
        raise ValueError("Public dashboard DQ exceptions do not match its snapshot")
    if payload["ai_quality_gate"] != "BLOCK":
        raise ValueError("AI quality gate must remain visible as BLOCK")
    if payload["forecast_error_status"] != "AWAITING_ACTUAL":
        raise ValueError("Forecast error status must remain AWAITING_ACTUAL")
    if payload["attrition_risk_status"] != "NOT_PUBLISHED_FEED_FAILED_VALIDATION":
        raise ValueError("Attrition risk must remain excluded")
    payload["page_rows"] = _validate_public_page_rows(
        payload["page_rows"], minimum_group_size=minimum
    )
    return payload


def _dashboard_page_path(metadata_path: Path, page: str) -> Path:
    filename = "public_workforce.parquet" if page == "workforce" else f"public_{page}.parquet"
    return metadata_path.parent / filename


def _dashboard_page_table(page: str, rows: list[dict[str, Any]]) -> pa.Table:
    if page == "workforce":
        raise ValueError("The workforce page uses its governed compatibility schema")
    return pa.Table.from_pylist(rows, schema=_PAGE_PARQUET_SCHEMA)


def _write_public_dashboard_snapshot(
    metadata_path: Path,
    payload: Mapping[str, Any],
) -> Path:
    validated = validate_public_dashboard_payload(dict(payload))
    workforce = validated["workforce_payload"]
    output_files: dict[Path, bytes] = {}
    for page in PUBLIC_PAGE_IDS:
        if page == "workforce":
            buffer = pa.BufferOutputStream()
            pq.write_table(_parquet_table(workforce), buffer, compression="zstd")
            data = buffer.getvalue().to_pybytes()
        else:
            buffer = pa.BufferOutputStream()
            pq.write_table(
                _dashboard_page_table(page, validated["page_rows"][page]),
                buffer,
                compression="zstd",
            )
            data = buffer.getvalue().to_pybytes()
        output_files[_dashboard_page_path(metadata_path, page)] = data

    base_metadata = {
        key: workforce[key]
        for key in (
            "schema_version", "data_cutoff", "refreshed_at_utc",
            "reporting_verified_at_utc", "overall_quality_gate",
            "public_export_gate", "accepted_quality_exceptions", "certification",
        )
    }
    base_metadata.update(
        minimum_group_size=validated["minimum_group_size"],
        latest_month=workforce["workforce"]["latest_month"],
        parquet_sha256=hashlib.sha256(
            output_files[_dashboard_page_path(metadata_path, "workforce")]
        ).hexdigest(),
        ai_quality_gate=validated["ai_quality_gate"],
        forecast_error_status=validated["forecast_error_status"],
        attrition_risk_status=validated["attrition_risk_status"],
        public_page_tables={
            page: {
                "file": _dashboard_page_path(metadata_path, page).name,
                "row_count": (
                    len(workforce["workforce"]["months"])
                    + sum(len(rows) for rows in workforce["workforce"]["distributions"].values())
                    if page == "workforce"
                    else len(validated["page_rows"][page])
                ),
                "sha256": hashlib.sha256(
                    output_files[_dashboard_page_path(metadata_path, page)]
                ).hexdigest(),
                "schema_version": PUBLIC_PAGE_SCHEMA_VERSION,
            }
            for page in PUBLIC_PAGE_IDS
        },
    )
    metadata_bytes = (
        json.dumps(base_metadata, ensure_ascii=True, indent=2, allow_nan=False) + "\n"
    ).encode("utf-8")
    output_files[metadata_path] = metadata_bytes
    if sum(len(data) for data in output_files.values()) > MAX_PUBLIC_DATA_BYTES:
        raise ValueError("Public dashboard export exceeds the 50 MB project safety limit")

    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    staged: dict[Path, Path] = {}
    previous: dict[Path, bytes | None] = {}
    try:
        for destination, content in output_files.items():
            staged[destination] = _stage_bytes(
                destination.parent, f".{destination.stem}.", content
            )
            previous[destination] = destination.read_bytes() if destination.exists() else None
    except OSError:
        for temporary in staged.values():
            if temporary.exists():
                temporary.unlink()
        raise

    replaced: list[Path] = []
    try:
        ordered = [path for path in output_files if path != metadata_path] + [metadata_path]
        for destination in ordered:
            os.replace(staged[destination], destination)
            replaced.append(destination)
    except OSError:
        for destination in reversed(replaced):
            old = previous[destination]
            if old is None:
                if destination.exists():
                    destination.unlink()
            else:
                restore = _stage_bytes(destination.parent, f".{destination.stem}.restore.", old)
                os.replace(restore, destination)
        raise
    finally:
        for temporary in staged.values():
            if temporary.exists():
                temporary.unlink()
    return metadata_path


def _load_public_page_tables(metadata_path: Path, metadata: Mapping[str, Any]) -> dict[str, list[dict[str, Any]]]:
    page_info = metadata.get("public_page_tables")
    if not isinstance(page_info, dict) or set(page_info) != set(PUBLIC_PAGE_IDS):
        raise ValueError("Public dashboard table inventory is invalid")
    all_files = [metadata_path, *(_dashboard_page_path(metadata_path, page) for page in PUBLIC_PAGE_IDS)]
    if sum(path.stat().st_size for path in all_files) > MAX_PUBLIC_DATA_BYTES:
        raise ValueError("Public dashboard export exceeds the 50 MB project safety limit")

    loaded: dict[str, list[dict[str, Any]]] = {}
    for page in PUBLIC_PAGE_IDS:
        info = page_info[page]
        path = _dashboard_page_path(metadata_path, page)
        if not isinstance(info, dict) or set(info) != {"file", "row_count", "sha256", "schema_version"}:
            raise ValueError(f"Public {page} table metadata is invalid")
        if (
            info["file"] != path.name
            or type(info["row_count"]) is not int
            or info["row_count"] < 1
            or info["schema_version"] != PUBLIC_PAGE_SCHEMA_VERSION
        ):
            raise ValueError(f"Public {page} table metadata is inconsistent")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != info["sha256"]:
            raise ValueError(f"Public {page} Parquet checksum does not match metadata")
        try:
            table = pq.ParquetFile(pa.BufferReader(data)).read()
        except (pa.ArrowException, OSError) as exc:
            raise ValueError(f"Public {page} Parquet data is invalid") from exc
        if page == "workforce":
            if table.schema.names != _PARQUET_SCHEMA.names or any(
                table.schema.field(name).type != _PARQUET_SCHEMA.field(name).type
                for name in _PARQUET_SCHEMA.names
            ):
                raise ValueError("Public workforce Parquet schema is invalid")
            expected_rows = info["row_count"]
            if table.num_rows != expected_rows:
                raise ValueError("Public workforce row count does not match metadata")
            loaded[page] = []
            continue
        if table.schema.names != _PAGE_PARQUET_SCHEMA.names or any(
            table.schema.field(name).type != _PAGE_PARQUET_SCHEMA.field(name).type
            for name in _PAGE_PARQUET_SCHEMA.names
        ):
            raise ValueError(f"Public {page} Parquet schema is invalid")
        rows = table.to_pylist()
        if len(rows) != info["row_count"]:
            raise ValueError(f"Public {page} row count does not match metadata")
        for row in rows:
            required = row["required_minimum"]
            if (
                not isinstance(row["section"], str) or not row["section"]
                or not isinstance(row["label"], str) or not row["label"]
                or not isinstance(row["unit"], str) or not row["unit"]
                or row["group_size"] is not None
                and (type(required) is not int or required < 5)
                or row["group_size"] is not None
                and 0 < row["group_size"] < required
            ):
                raise PublicDataBlocked(f"Public {page} contains an invalid or small group")
            if row["month"] is not None and (
                not isinstance(row["month"], date) or isinstance(row["month"], datetime)
            ):
                raise ValueError(f"Public {page} has an invalid period")
        loaded[page] = rows
    return loaded


def load_public_dashboard(
    path: str | Path,
    *,
    allow_legacy_workforce: bool = False,
) -> dict[str, Any]:
    metadata_path = Path(path)
    workforce = load_public_workforce(metadata_path)
    with metadata_path.open("r", encoding="utf-8") as handle:
        metadata = json.load(handle)
    if "public_page_tables" not in metadata:
        if not allow_legacy_workforce:
            raise PublicDataBlocked("A complete public dashboard snapshot is not available")
        return workforce | {"pages": {}, "page_table_metadata": {}}
    if set(metadata) != _METADATA_FIELDS | _DASHBOARD_METADATA_FIELDS:
        raise ValueError("Public dashboard metadata has an invalid structure")
    if metadata["ai_quality_gate"] != "BLOCK":
        raise ValueError("Public AI quality gate disclosure is invalid")
    if metadata["forecast_error_status"] != "AWAITING_ACTUAL":
        raise ValueError("Public forecast error disclosure is invalid")
    if metadata["attrition_risk_status"] != "NOT_PUBLISHED_FEED_FAILED_VALIDATION":
        raise ValueError("Public attrition risk disclosure is invalid")
    pages = _load_public_page_tables(metadata_path, metadata)
    workforce_months = workforce["workforce"]["months"]
    if not workforce_months or any(
        row["headcount"] is not None and row["headcount"] < 5
        for row in workforce_months
    ):
        raise PublicDataBlocked("Public workforce table contains a below-minimum group")
    return workforce | {
        "pages": pages,
        "page_table_metadata": metadata["public_page_tables"],
        "ai_quality_gate": metadata["ai_quality_gate"],
        "forecast_error_status": metadata["forecast_error_status"],
        "attrition_risk_status": metadata["attrition_risk_status"],
    }


def _collect_public_products(parent: Path, generation: str, report: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Call existing reporting services and keep their authorized aggregate products."""
    token = (parent / "owner_token.txt").read_text(encoding="utf-8").strip()
    from .company_reporting import CompanyService

    active_exceptions = {
        item["check_id"] for item in _validate_reporting_quality(report["reporting_quality"])
    }
    authority = CompanyService(
        parent,
        generation,
        owner_token=token,
        public_export_exceptions=active_exceptions & {"DQ-C01"},
    )
    caller = authority.authenticate(token)

    from .attendance_reporting import CompanyAttendanceService
    from .attrition_reporting import CompanyAttritionService
    from .productivity_reporting import CompanyProductivityService
    from .payroll_reporting import CompanyPayrollService
    from .budget_reporting import CompanyBudgetService
    from .budget_metrics import KPIS
    from .profit_loss_reporting import CompanyProfitLossService
    from .receivables_reporting import CompanyReceivablesService
    from .cross_department_reporting import CompanyCrossDepartmentService
    from .ai_signals_reporting import CompanyAISignalsService
    from .scorecard_reporting import CompanyScorecardService

    workforce_catalog = authority.query(caller, catalog_only=True)
    workforce_product = authority.query(
        caller,
        start=workforce_catalog["months"][0],
        end=workforce_catalog["months"][-1],
        departments=[key for key, _ in workforce_catalog["departments"]],
    )

    attendance_service = CompanyAttendanceService(authority)
    attendance_catalog = attendance_service.query(caller, catalog_only=True)
    attendance = attendance_service.query(
        caller,
        start=attendance_catalog["months"][0],
        end=attendance_catalog["months"][-1],
        departments=[key for key, _ in attendance_catalog["departments"]],
    )

    attrition_service = CompanyAttritionService(authority)
    attrition_catalog = attrition_service.query(caller, catalog_only=True)
    attrition = attrition_service.query(
        caller,
        start=attrition_catalog["months"][0],
        end=attrition_catalog["months"][-1],
        departments=[key for key, _ in attrition_catalog["departments"]],
    )

    productivity_service = CompanyProductivityService(authority)
    productivity_catalog = productivity_service.query(caller, catalog_only=True)
    sprint_ids = [item["sprint_id"] for item in productivity_catalog["sprints"]]
    productivity = [
        productivity_service.query(
            caller, team=team["team_id"], sprints=sprint_ids
        )
        for team in productivity_catalog["teams"]
    ]

    payroll_service = CompanyPayrollService(authority)
    payroll_catalog = payroll_service.query(caller, catalog_only=True)
    payroll = payroll_service.query(
        caller,
        start=payroll_catalog["months"][0],
        end=payroll_catalog["months"][-1],
        departments=[key for key, _ in payroll_catalog["departments"]],
    )

    budget_service = CompanyBudgetService(authority)
    budget_catalog = budget_service.query(caller, catalog_only=True)
    budget = budget_service.query(
        caller,
        start=budget_catalog["months"][0],
        end=budget_catalog["months"][-1],
        departments=[key for key, _ in budget_catalog["departments"]],
        kpis=list(KPIS),
    )
    if budget.get("reconciliation", {}).get("status") != "EXACT":
        raise PublicDataBlocked("Company payroll and budget totals did not reconcile")
    from .company_budget_variance import company_budget_variance
    budget["company_budget_variance"] = company_budget_variance(budget["trend"])

    pnl_service = CompanyProfitLossService(authority)
    pnl_catalog = pnl_service.query(caller, catalog_only=True)
    profit_loss = [
        pnl_service.query(caller, month=month) for month in pnl_catalog["months"]
    ]

    receivables_service = CompanyReceivablesService(authority)
    receivables_catalog = receivables_service.query(caller, catalog_only=True)
    receivables = receivables_service.query(
        caller,
        start=receivables_catalog["months"][0],
        end=receivables_catalog["months"][-1],
    )

    cross_service = CompanyCrossDepartmentService(authority)
    cross_catalog = cross_service.query(caller, catalog_only=True)
    cross_department = cross_service.query(
        caller,
        start=cross_catalog["months"][0],
        end=cross_catalog["months"][-1],
        departments=[key for key, _ in cross_catalog["departments"]],
    )

    ai_service = CompanyAISignalsService(authority)
    ai_catalog = ai_service.query(caller, catalog_only=True)
    categories = [key for key, _ in ai_catalog["categories"]]
    forecasts = []
    anomalies = None
    for metric in ai_catalog["metrics"]:
        metric_catalog = ai_service.query(
            caller, metric=metric, scope="ALL", catalog_only=True
        )
        versions = metric_catalog["versions"]
        if not versions:
            continue
        result = ai_service.query(
            caller,
            metric=metric,
            scope="ALL",
            version=versions[-1],
            start=metric_catalog["default_start"],
            end=metric_catalog["default_end"],
            categories=categories,
        )
        forecasts.append(result)
        if anomalies is None:
            anomalies = result["anomalies"]
    if not forecasts:
        raise PublicDataBlocked("No validated company-level forecasts are available")

    scorecard_service = CompanyScorecardService(authority)
    scorecard_catalog = scorecard_service.query(caller, catalog_only=True)
    scorecard = [
        scorecard_service.query(caller, month=month)
        for month in scorecard_catalog["months"]
    ]

    products = {
        "attendance": attendance,
        "attrition": attrition,
        "productivity": productivity,
        "payroll": payroll,
        "budget": budget,
        "profit_loss": profit_loss,
        "receivables": receivables,
        "cross_department": cross_department,
        "ai_signals": {"anomalies": anomalies or [], "forecasts": forecasts},
        "scorecard": scorecard,
    }
    return workforce_product, products


def export_public_dashboard(
    *,
    parent: str | Path = DEFAULT_PARENT,
    output: str | Path = DEFAULT_DASHBOARD_OUTPUT,
) -> Path:
    """Build the complete public snapshot from current authorized service releases."""
    parent = Path(parent)
    try:
        latest = json.loads((parent / "latest.json").read_text(encoding="utf-8"))
        generation = latest["generation"]
    except (OSError, ValueError, KeyError, TypeError):
        raise PublicDataBlocked("The current reporting generation is unavailable") from None
    if not isinstance(generation, str) or not re.fullmatch(r"[0-9a-f]{32}", generation):
        raise PublicDataBlocked("The current reporting generation identifier is invalid")
    generation_dir = parent / generation
    try:
        report = json.loads((generation_dir / "report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise PublicDataBlocked("The current reporting quality report is unavailable") from None
    quality = report.get("reporting_quality")
    if not isinstance(quality, Mapping):
        raise PublicDataBlocked("The current reporting quality metadata is unavailable")
    _validate_reporting_quality(quality)
    _validate_workforce_scope(quality)
    workforce_product, products = _collect_public_products(parent, generation, report)
    payload = build_public_dashboard_payload(workforce_product, products, report)
    return _write_public_dashboard_snapshot(Path(output), payload)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", type=Path, default=DEFAULT_PARENT)
    parser.add_argument("--output", type=Path, default=DEFAULT_DASHBOARD_OUTPUT)
    parser.add_argument(
        "--workforce-only",
        action="store_true",
        help="Create the legacy workforce-only snapshot instead of the full dashboard.",
    )
    args = parser.parse_args(argv)
    try:
        if args.workforce_only:
            output = export_public_workforce(parent=args.parent, output=args.output)
        else:
            output = export_public_dashboard(parent=args.parent, output=args.output)
    except PublicDataBlocked as exc:
        print(f"Public dashboard export blocked: {exc}", file=sys.stderr)
        return 1
    print(f"Validated public dashboard candidate: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
