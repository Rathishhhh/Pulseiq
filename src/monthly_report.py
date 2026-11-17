"""Build a governed monthly management workbook from existing services."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone, timedelta
import json
import logging
import os
from pathlib import Path
import pickle
import re
import sys

from .etl import ROOT
from .report_adapter import adapt_service_outputs
from .report_builder import build_monthly_workbook

LOG = logging.getLogger("pulseiq.monthly_report")
DEFAULT_FIXTURE = ROOT / "data" / "logs" / "pq16_candidate" / "service_outputs_2026-09.pkl"
FIXTURE_GENERATION = "508b105518df49aa837a0bf9d593ee1c"


def parse_month(value: str) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value):
        raise argparse.ArgumentTypeError("month must use YYYY-MM and be a valid calendar month")
    return date.fromisoformat(value + "-01")


def _validate_outputs(outputs, month: date, generation: str | None = None) -> None:
    required = {"Workforce", "Payroll", "Budget", "Profit and Loss", "Receivables"}
    if not isinstance(outputs, dict) or set(outputs) != required:
        raise ValueError("service output bundle must contain exactly the five report sections")
    for name in required:
        if not isinstance(outputs[name], dict):
            raise ValueError(f"{name} service output must be a mapping")
    workforce = outputs["Workforce"]
    workforce_required = ("start", "end", "headcount", "opening", "change", "hires", "exits", "status", "quality", "distributions", "provenance")
    missing = [key for key in workforce_required if key not in workforce]
    if missing:
        raise ValueError(f"Workforce output is missing required fields: {', '.join(missing)}")
    for name, fields in {
        "Payroll": ("start", "end", "status", "global_gate", "totals", "comparison", "reconciliation"),
        "Budget": ("start", "end", "status", "global_gate", "comparison", "scorecard", "recommendations"),
        "Profit and Loss": ("selected_month", "global_gate", "totals", "reference"),
        "Receivables": ("start", "end", "cutoff", "global_gate", "totals", "ageing", "priority"),
    }.items():
        missing = [key for key in fields if key not in outputs[name]]
        if missing:
            raise ValueError(f"{name} output is missing required fields: {', '.join(missing)}")
    for name in ("Payroll", "Budget", "Profit and Loss", "Receivables"):
        if not isinstance(outputs[name].get("global_gate"), str) or not outputs[name]["global_gate"].strip():
            raise ValueError(f"{name} output global_gate must be a non-empty status")
    for name in ("Payroll", "Profit and Loss", "Receivables"):
        if not isinstance(outputs[name].get("totals"), dict):
            raise ValueError(f"{name} output totals must be a mapping")
    if not isinstance(workforce.get("quality"), dict):
        raise ValueError("Workforce output quality must be a mapping")
    if not isinstance(workforce.get("quality_checks"), list) or not workforce["quality_checks"]:
        raise ValueError("Workforce output is missing governed quality check details")
    if not isinstance(workforce.get("distributions"), dict):
        raise ValueError("Workforce output distributions must be a mapping")
    if workforce.get("start") != month or workforce.get("end") != month:
        raise ValueError("Workforce output period does not match the requested month")
    actual_generation = workforce.get("provenance")
    if isinstance(actual_generation, dict):
        actual_generation = actual_generation.get("generation")
    if generation and actual_generation != generation:
        raise ValueError("Workforce output generation does not match the selected generation")
    for key in ("Payroll", "Budget", "Receivables"):
        if outputs[key].get("start") != month or outputs[key].get("end") != month:
            raise ValueError(f"{key} output period does not match the requested month")
    if outputs["Profit and Loss"].get("selected_month") != month:
        raise ValueError("Profit and Loss output period does not match the requested month")


def _coverage_error(month: date, catalogs: dict) -> str:
    unavailable = [name for name, months in catalogs.items() if month not in months]
    if not unavailable:
        return ""
    details = "; ".join(
        f"{name} covers {len(months)} months ({min(months):%Y-%m} through {max(months):%Y-%m})"
        if months else f"{name} has no available months"
        for name, months in catalogs.items() if month not in months
    )
    return f"{month:%Y-%m} is unavailable in {', '.join(unavailable)}. {details}"


def _load_september_fixture(month: date, fixture_path: Path = DEFAULT_FIXTURE):
    if month != date(2026, 9, 1):
        raise ValueError("the saved service fixture is valid only for 2026-09")
    if not fixture_path.is_file():
        raise FileNotFoundError(f"saved September service fixture not found: {fixture_path}")
    generation_dir = ROOT / "data" / "remediation" / FIXTURE_GENERATION
    from .reporting_integrity import verify

    integrity = verify(generation_dir.parent, generation_dir)
    report = json.loads((generation_dir / "report.json").read_text(encoding="utf-8"))
    evaluated = datetime.fromisoformat(report["evaluated_at"])
    age = datetime.now(timezone.utc) - evaluated
    if age < timedelta(0) or age > timedelta(hours=24):
        raise ValueError("saved September generation is outside the 24-hour freshness window")
    if integrity.get("database") is None:
        raise ValueError("saved September generation failed integrity validation")
    try:
        with fixture_path.open("rb") as stream:
            outputs = pickle.load(stream)
    except Exception as exc:
        raise ValueError("saved September service fixture is unreadable or invalid") from exc
    _attach_quality_checks(outputs, report)
    _validate_outputs(outputs, month, FIXTURE_GENERATION)
    return outputs


def _attach_quality_checks(outputs, report) -> None:
    """Attach check-level results from the integrity-verified governed report."""
    if not isinstance(outputs, dict) or not isinstance(outputs.get("Workforce"), dict):
        raise ValueError("service outputs cannot receive governed quality evidence")
    quality = report.get("reporting_quality") if isinstance(report, dict) else None
    if not isinstance(quality, dict) or not isinstance(quality.get("checks"), list):
        raise ValueError("governed reporting-quality check details are missing")
    checks = quality["checks"]
    counts = {status: 0 for status in ("PASS", "FAIL", "ERROR", "NOT_EVALUATED")}
    for index, check in enumerate(checks, start=1):
        if not isinstance(check, dict) or check.get("status") not in counts:
            raise ValueError(f"governed quality check {index} has an invalid schema or status")
        counts[check["status"]] += 1
    if counts != quality.get("counts"):
        raise ValueError("governed quality check details do not reconcile to their status counts")
    if outputs["Workforce"].get("quality") != counts:
        raise ValueError("Workforce quality counts do not match the governed reporting-quality results")
    outputs["Workforce"]["quality_checks"] = checks


def _prepare_privacy_ledger(parent: Path, ledger) -> None:
    from .attendance_privacy import ensure_tables
    from .company_reporting import DisclosureLedger
    from .reporting_integrity import anchor_ledger, check_ledger

    table_names = {
        row[0]
        for row in ledger.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
        ).fetchall()
    }
    if "disclosures" not in table_names:
        if table_names or (parent / "privacy_receipt.json").exists():
            raise RuntimeError(
                "privacy ledger is incomplete: disclosures table is missing from an existing ledger"
            )
        ledger.execute("BEGIN TRANSACTION")
        DisclosureLedger(ledger, set())
        ledger.execute("COMMIT")
        anchor_ledger(parent, ledger)

    check_ledger(parent, ledger)
    table_names = {
        row[0]
        for row in ledger.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
        ).fetchall()
    }
    required_history = {
        "pq06_quantitative_atoms",
        "pq06_quantitative_reproofs",
        "pq06_leave_partitions",
    }
    if not required_history <= table_names:
        ledger.execute("BEGIN TRANSACTION")
        ensure_tables(ledger)
        ledger.execute("COMMIT")
        anchor_ledger(parent, ledger)


def _latest_generation_context(selected_generation: str) -> dict[str, str]:
    parent = ROOT / "data" / "remediation"
    try:
        latest_generation = json.loads(
            (parent / "latest.json").read_text(encoding="utf-8")
        )["generation"]
        latest_dir = parent / latest_generation
        from .reporting_integrity import verify

        verified = verify(parent, latest_dir)
        if not verified.get("database"):
            raise ValueError("latest reporting generation failed integrity verification")
        report = json.loads((latest_dir / "report.json").read_text(encoding="utf-8"))
        if not isinstance(report, dict):
            raise ValueError("latest reporting report is not a mapping")
        if report.get("generation") != latest_generation:
            raise ValueError("latest reporting report does not match latest.json")
        quality = report["reporting_quality"]
        if not isinstance(quality, dict):
            raise ValueError("latest reporting-quality result is not a mapping")
        counts = quality["counts"]
        expected = {"PASS", "FAIL", "ERROR", "NOT_EVALUATED"}
        if not isinstance(counts, dict) or set(counts) != expected or any(
            type(value) is not int or value < 0 for value in counts.values()
        ):
            raise ValueError("latest reporting quality counts are invalid")
        gate = quality.get("gate")
        if not isinstance(gate, str) or not gate.strip():
            raise ValueError("latest reporting quality gate is missing")
        checks = quality.get("checks")
        if not isinstance(checks, list) or any(not isinstance(check, dict) for check in checks):
            raise ValueError("latest reporting quality check details are invalid")
        count_text = (
            f"{counts['PASS']} PASS / {counts['FAIL']} FAIL / "
            f"{counts['ERROR']} ERROR / {counts['NOT_EVALUATED']} NOT_EVALUATED"
        )
        c01 = next(
            (check for check in checks if check.get("check_id") == "DQ-C01"),
            None,
        )
        c01_evidence = c01.get("evidence", []) if isinstance(c01, dict) else []
        c01_summary = ""
        if isinstance(c01, dict) and c01.get("status") in {"FAIL", "ERROR"}:
            details = []
            for item in c01_evidence:
                if not isinstance(item, dict):
                    continue
                details.append(
                    f"{item.get('record_id', 'period unknown')}: "
                    f"{item.get('difference', 'difference unavailable')} difference, "
                    f"{item.get('affected_rows', 'row count unavailable')} affected rows"
                )
            c01_summary = "DQ-C01 " + str(c01.get("status")) + (
                ": " + "; ".join(details) if details else ""
            )
        relation = "is the current latest" if selected_generation == latest_generation else "is historical"
        context = (
            f"Generation used {selected_generation} {relation}; current latest generation "
            f"is {latest_generation} with gate {gate} ({count_text})."
        )
        if c01_summary:
            context += " " + c01_summary + "."
        return {
            "latest_generation": latest_generation,
            "latest_quality_gate": gate,
            "latest_quality_counts": count_text,
            "latest_quality_exception": c01_summary or "No DQ-C01 failure reported by the latest generation.",
            "generation_context": context,
        }
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"could not verify current latest generation context: {exc}") from exc


def _query_services(month: date, generation: str | None = None):
    """Query all governed services for one month after checking common coverage."""
    from .company_reporting import CompanyService
    from .payroll_reporting import CompanyPayrollService
    from .budget_reporting import CompanyBudgetService
    from .profit_loss_reporting import CompanyProfitLossService
    from .receivables_reporting import CompanyReceivablesService

    parent = ROOT / "data" / "remediation"
    if generation is None:
        latest = json.loads((parent / "latest.json").read_text(encoding="utf-8"))
        generation = latest["generation"]
    token = os.environ.get("PULSEIQ_OWNER_TOKEN")
    if not token:
        token_path = parent / "owner_token.txt"
        if not token_path.is_file():
            raise RuntimeError("owner authentication is unavailable; set PULSEIQ_OWNER_TOKEN")
        token = token_path.read_text(encoding="utf-8").strip()
    authority = CompanyService(parent, generation, owner_token=token)
    caller = authority.authenticate(token)

    # A new clean installation may not yet have visited the PQ-06/07 pages
    # that create quantitative history tables. Payroll and budget require the
    # schema even when it contains no prior observations. Preserve existing
    # history and seal only the structural initialization.
    import duckdb
    from .company_reporting import LOCK

    ledger_path = parent / "privacy_ledger.duckdb"
    with LOCK, duckdb.connect(str(ledger_path)) as ledger:
        ledger.execute("SET TimeZone='UTC'")
        _prepare_privacy_ledger(parent, ledger)

    workforce_service = authority
    payroll_service = CompanyPayrollService(authority)
    budget_path = ROOT / "data" / "pq10.duckdb"
    try:
        installed_budget_generation = json.loads(
            budget_path.with_suffix(".json").read_text(encoding="utf-8")
        )["payload"]["source_generation"]
    except (OSError, ValueError, KeyError, TypeError):
        installed_budget_generation = None
    if installed_budget_generation != generation:
        # Keep generation-specific PQ-10 artifacts isolated. Never replace the
        # user's current warehouse just to query an explicitly selected release.
        budget_path = ROOT / "data" / "logs" / "pq16_candidate" / f"pq10_{generation}.duckdb"
        budget_path.parent.mkdir(parents=True, exist_ok=True)
        if not budget_path.exists():
            from .budget_warehouse import build as build_budget_warehouse

            build_budget_warehouse(parent=parent, output=budget_path, generation_id=generation)
    budget_service = CompanyBudgetService(authority, warehouse=budget_path)
    pnl_service = CompanyProfitLossService(authority)
    receivables_service = CompanyReceivablesService(authority)

    catalogs = {
        "Workforce": workforce_service.query(caller, catalog_only=True)["months"],
        "Payroll": payroll_service.query(caller, catalog_only=True)["months"],
        "Budget": budget_service.query(caller, catalog_only=True)["months"],
        "Profit and Loss": pnl_service.query(caller, catalog_only=True)["months"],
        "Receivables": receivables_service.query(caller, catalog_only=True)["months"],
    }
    coverage_error = _coverage_error(month, catalogs)
    if coverage_error:
        raise ValueError(coverage_error)

    outputs = {
        "Workforce": workforce_service.query(caller, start=month, end=month),
        "Payroll": payroll_service.query(caller, start=month, end=month),
        "Budget": budget_service.query(caller, start=month, end=month),
        "Profit and Loss": pnl_service.query(caller, month=month),
        "Receivables": receivables_service.query(caller, start=month, end=month),
    }
    _attach_quality_checks(outputs, authority.report)
    _validate_outputs(outputs, month, generation)
    return outputs


def generate(month: date, output: Path, *, generation=None, fixture_path=DEFAULT_FIXTURE, overwrite=False):
    if not isinstance(month, date) or isinstance(month, datetime) or month.day != 1:
        raise ValueError("month must be a date representing the first day of the requested month")
    output = Path(output)
    if output.suffix.lower() != ".xlsx":
        raise ValueError("output path must use the .xlsx extension")
    if output.exists() and not overwrite:
        raise FileExistsError(f"output already exists; choose another path or use --overwrite: {output}")
    fixture_matches_generation = generation is None or generation == FIXTURE_GENERATION
    if (
        month == date(2026, 9, 1)
        and fixture_path is not None
        and fixture_path.is_file()
        and fixture_matches_generation
    ):
        outputs = _load_september_fixture(month, fixture_path)
        LOG.info("Using saved September 2026 service outputs")
    else:
        outputs = _query_services(month, generation)
        LOG.info("Queried governed services for %s", month.strftime("%Y-%m"))
    sections, metadata = adapt_service_outputs(outputs, reporting_month=month)
    selected_generation = metadata.get("generation", "Not supplied")
    if not isinstance(selected_generation, str) or not selected_generation.strip():
        raise ValueError("report outputs are missing the selected generation identifier")
    latest_context = _latest_generation_context(selected_generation)
    metadata.update(latest_context)
    metadata["limitations"] = (
        str(metadata.get("limitations", "")) + " " + latest_context["generation_context"]
    ).strip()
    result = build_monthly_workbook(
        output, reporting_month=month, sections=sections, metadata=metadata, overwrite=overwrite
    )
    LOG.info("Workbook created: %s", result.resolve())
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Build a governed PulseIQ monthly Excel report")
    parser.add_argument("--month", required=True, type=parse_month, help="reporting month in YYYY-MM format")
    parser.add_argument("--output", type=Path, help="output .xlsx path (default: data/logs/pq16_candidate)")
    parser.add_argument("--generation", help="explicit verified reporting generation for live service queries")
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE, help="September service-output fixture path")
    parser.add_argument("--no-fixture", action="store_true", help="query governed services even when the September fixture exists")
    parser.add_argument("--overwrite", action="store_true", help="replace an existing workbook at the output path")
    args = parser.parse_args(argv)
    output = args.output or ROOT / "data" / "logs" / "pq16_candidate" / f"PulseIQ_Monthly_Report_{args.month:%Y-%m}.xlsx"
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        generate(
            args.month,
            output,
            generation=args.generation,
            fixture_path=None if args.no_fixture else args.fixture,
            overwrite=args.overwrite,
        )
    except Exception as exc:
        LOG.error("Report generation failed: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
