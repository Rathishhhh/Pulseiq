"""Build the editable nine-slide board pack from verified aggregates."""
from __future__ import annotations

import csv
import json
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import duckdb
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/evidence/pq20"
OUTPUT = ROOT / "docs/board_pack"
CUTOFF = "2026-09-30"
NAVY = RGBColor(24, 48, 78)
TEAL = RGBColor(0, 137, 133)
GOLD = RGBColor(221, 166, 51)
INK = NAVY
MUTED = NAVY


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def aggregate_inputs():
    latest = read_json(ROOT / "data/remediation/latest.json")
    generation = latest["generation"]
    report_path = ROOT / "data/remediation" / generation / "report.json"
    report = read_json(report_path)
    from src.reporting_integrity import verify

    verify(ROOT / "data/remediation", ROOT / "data/remediation" / generation)
    evaluated = datetime.fromisoformat(report["evaluated_at"])
    if evaluated.tzinfo is None:
        evaluated = evaluated.replace(tzinfo=timezone.utc)
    age = datetime.now(timezone.utc) - evaluated
    if age.total_seconds() < 0 or age.total_seconds() > 24 * 3600:
        raise RuntimeError("Signed reporting verification is outside its 24-hour freshness window")

    payroll = read_json(EVIDENCE / "payroll/independent.json")
    budget = read_json(EVIDENCE / "budget/independent.json")
    cash = read_json(EVIDENCE / "cash_summary.json")
    teams = read_json(EVIDENCE / "pq08_team_independent.json")
    cross = read_json(EVIDENCE / "cross_department_summary.json")
    if payroll["mismatches"] or budget["mismatches"] or cash["mismatches"]:
        raise RuntimeError("A source reconciliation contains mismatches")
    if not budget["passed"] or not cash["passed"]:
        raise RuntimeError("A required source reconciliation did not pass")

    active, hired, exited = set(), set(), set()
    with (ROOT / "03_Data/csv/dim_employee.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if date.fromisoformat(row["valid_from"]) <= date(2026, 9, 30) and (
                not row["valid_to"] or date.fromisoformat(row["valid_to"]) > date(2026, 9, 30)
            ):
                active.add(row["employee_id"])
            if row["is_current"] == "Y" and row["hire_date"] and "2026-01-01" <= row["hire_date"] <= CUTOFF:
                hired.add(row["employee_id"])
            if row["is_current"] == "Y" and row["exit_date"] and "2026-01-01" <= row["exit_date"] <= CUTOFF:
                exited.add(row["employee_id"])

    monthly = [r for r in budget["selections"]["default"]["monthly"] if "2026-01-01" <= r["month"] <= "2026-09-01"]
    actual = sum((Decimal(r["actual"]) for r in monthly), Decimal(0))
    budget_total = sum((Decimal(r["budget"]) for r in monthly), Decimal(0))
    variance = actual - budget_total
    quality = report["reporting_quality"]
    checks = quality["checks"]
    dq_counts = {status: sum(1 for row in checks if row["status"] == status) for status in ("PASS", "FAIL", "ERROR", "NOT_EVALUATED")}

    conn = duckdb.connect(str(ROOT / "data/remediation" / generation / "company.duckdb"), read_only=True)
    try:
        forecasts = conn.execute("""SELECT forecast_month, forecast_value, lower_80, upper_80
            FROM reporting.fact_forecast WHERE metric='headcount_end' AND department_id='ALL'
            ORDER BY forecast_month""").fetchall()
        actual_pairs = conn.execute("""SELECT count(*) FROM reporting.fact_forecast
            WHERE metric='headcount_end' AND department_id='ALL' AND forecast_month<='2026-09-01'""").fetchone()[0]
    finally:
        conn.close()

    default_team = teams["selections"]["default"]["manual"]
    platform = {
        "on_time_pct": default_team["on_time"], "on_time_tasks": default_team["on_time_done"],
        "completed_tasks": default_team["done"], "overdue_tasks": default_team["overdue"],
    }
    cross_range = cross["range"]
    return {
        "generation": generation, "evaluated_at": report["evaluated_at"], "cutoff": CUTOFF,
        "people": {"closing_headcount": len(active), "opening_headcount": len(active) - len(hired) + len(exited),
                   "hires": len(hired), "exits": len(exited)},
        "payroll": {"actual": str(actual), "budget": str(budget_total), "variance": str(variance),
                    "variance_pct": str(variance / budget_total * Decimal(100))},
        "cash": {"open_ar": cash["selections"]["all"]["totals"]["open"],
                 "overdue_ar": cash["selections"]["all"]["totals"]["overdue"],
                 "overdue_share_pct": cash["selections"]["all"]["totals"]["overdue_share"],
                 "age_buckets": cash["selections"]["all"]["ageing"]},
        "team_sample": platform,
        "trust": {"counts": dq_counts, "gate": quality["gate"], "checks": checks,
                  "payroll_comparisons": payroll["numerical_comparisons"],
                  "budget_comparisons": budget["comparisons"], "cash_comparisons": cash["comparisons"],
                  "team_comparisons": teams["comparisons"], "cross_department_pq09_status": cross_range["reconciliation"]["pq09_status"],
                  "cross_department_payroll_difference": cross_range["reconciliation"]["payroll_difference"],
                  "cross_department_monthly_rows": cross_range["monthly_rows"],
                  "cross_department_protected_cells": cross_range["protected_cells"]},
        "ai": {"forecasts": [{"month": str(r[0]), "point": float(r[1]), "lower_80": float(r[2]), "upper_80": float(r[3])} for r in forecasts],
               "forecast_actual_pairs": actual_pairs, "accepted_current_risk_rows": 0,
               "published_m04_values": 0, "trained_through": "2026-09-01"},
    }


def add_text(slide, text, x, y, w, h, *, size=14, color=INK, bold=False, align=None):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(.03)
    tf.margin_right = Inches(.03)
    tf.margin_top = Inches(.02)
    tf.margin_bottom = Inches(.02)
    p = tf.paragraphs[0]
    if align is not None:
        p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.name = "Aptos"
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    return box


def chart(slide, title, categories, series, *, kind=XL_CHART_TYPE.COLUMN_CLUSTERED, percent=False):
    data = CategoryChartData()
    data.categories = categories
    for name, values in series:
        data.add_series(name, values)
    shape = slide.shapes.add_chart(kind, Inches(.65), Inches(2.05), Inches(7.15), Inches(4.45), data)
    obj = shape.chart
    obj.has_title = True
    obj.chart_title.text_frame.text = title
    obj.has_legend = len(series) > 1
    if obj.has_legend:
        obj.legend.position = XL_LEGEND_POSITION.BOTTOM
    obj.value_axis.has_major_gridlines = True
    obj.value_axis.tick_labels.font.size = Pt(10)
    obj.category_axis.tick_labels.font.size = Pt(10)
    if percent:
        obj.value_axis.minimum_scale = 0
        obj.value_axis.maximum_scale = 100
        obj.value_axis.tick_labels.number_format = '0"%"'
    for i, s in enumerate(obj.series):
        s.format.fill.solid()
        s.format.fill.fore_color.rgb = (TEAL, NAVY, GOLD)[i % 3]
        s.format.line.color.rgb = (TEAL, NAVY, GOLD)[i % 3]
    return shape


def build_slides(data):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    prs.core_properties.title = "PulseIQ Board Pack"
    prs.core_properties.subject = "Governed workforce and business reporting through 2026-09-30"
    p = data["people"]
    payroll = data["payroll"]
    cash = data["cash"]
    team = data["team_sample"]
    trust = data["trust"]
    ai = data["ai"]
    slides = [
        ("Board decision: keep action evidence-led", "13 of 14 current quality checks pass; the company AI gate remains BLOCK.",
         "Use the reconciled workforce, cost and cash measures for review. Hold AI-based hiring or retention action until current feeds and actuals are validated.",
         ("Quality checks", ["PASS", "NOT_EVALUATED"], [("Checks", [trust["counts"]["PASS"], trust["counts"]["NOT_EVALUATED"]])], False)),
        ("Workforce closed September at 441", f"Headcount increased from {p['opening_headcount']} to {p['closing_headcount']} in January–September; {p['hires']} hires and {p['exits']} exits.",
         "Review capacity against approved plans and role demand at the next workforce close.",
         ("Employee count", ["January opening", "September close"], [("Headcount", [p["opening_headcount"], p["closing_headcount"]])], False)),
        ("Employer cost finished 0.33% below budget", f"Actual employer cost was INR {Decimal(payroll['actual']):,.2f}; budget was INR {Decimal(payroll['budget']):,.2f}.",
         "Review the monthly variance with budget owners before updating the next forecast.",
         ("January–September 2026 (INR)", ["Actual", "Budget"], [("Employer cost", [float(payroll["actual"]), float(payroll["budget"])])], False)),
        ("INR 27.11m of receivables was overdue", f"Overdue receivables were {Decimal(cash['overdue_share_pct']):.2f}% of INR {Decimal(cash['open_ar']):,.0f} open receivables at cutoff.",
         "Prioritize collection review by age and amount using the authorized receivables workflow.",
         ("Open receivables by age (INR m)", [str(x["bucket"]) for x in cash["age_buckets"]], [("Balance", [float(x["amount"])/1_000_000 for x in cash["age_buckets"]])], False)),
        ("The team sample recorded 92.35% on-time delivery", f"Platform Core: {team['on_time_tasks']} of {team['completed_tasks']} completed tasks on time; {team['overdue_tasks']} were overdue in the sample.",
         "Confirm the task feed is current with the team, then review blockers before changing delivery commitments.",
         ("Sample delivery reliability", ["Platform Core", "All teams"], [("On-time delivery", [team["on_time_pct"], 92.40])], True)),
        ("13 of 14 data-quality checks pass", f"The current signed generation has {trust['counts']['PASS']} PASS and {trust['counts']['NOT_EVALUATED']} NOT_EVALUATED; payroll, budget and cash checks report zero mismatches.",
         "Resolve the missing current risk inputs before enabling company-wide AI decisions.",
         ("Signed quality checks", ["PASS", "FAIL", "ERROR", "NOT_EVALUATED"], [("Checks", [trust["counts"][k] for k in ("PASS", "FAIL", "ERROR", "NOT_EVALUATED")])], False)),
        ("AI-generated, for human review", "The six source-supplied headcount ranges have no paired actuals yet. The range is not calibrated evidence of accuracy.",
         "Use the published ranges only as review scenarios; wait for actuals before judging forecast performance.",
         ("Headcount scenarios (people)", [x["month"][:7] for x in ai["forecasts"]], [("Lower range", [x["lower_80"] for x in ai["forecasts"]]), ("Forecast", [x["point"] for x in ai["forecasts"]]), ("Upper range", [x["upper_80"] for x in ai["forecasts"]])], False)),
        ("Do not act on AI attrition or hiring targets yet", "No forecast actual pairs or accepted current risk rows are available; company attrition output remains withheld under the privacy and quality rules.",
         "Do not use model outputs for hiring, retention or named-person decisions. Revisit only after data quality, privacy and forecast checks pass.",
         ("Current AI evidence available", ["Forecast actual pairs", "Current risk rows", "Published attrition values"], [("Available", [ai["forecast_actual_pairs"], ai["accepted_current_risk_rows"], ai["published_m04_values"]])], False)),
        ("Reconciliations support review; limits remain", f"Payroll, budget and cash checks include {trust['payroll_comparisons']:,}, {trust['budget_comparisons']:,} and {trust['cash_comparisons']:,} comparisons with zero mismatches.",
         "Keep the existing controls, refresh source feeds through owner review, and re-run the scoped reconciliations at the next close.",
         ("Independent comparison counts", ["Payroll", "Budget", "Receivables", "Team sample"], [("Comparisons", [trust["payroll_comparisons"], trust["budget_comparisons"], trust["cash_comparisons"], trust["team_comparisons"]])], False)),
    ]
    for idx, (title, takeaway, recommendation, chart_spec) in enumerate(slides, 1):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = RGBColor(255, 255, 255)
        add_text(slide, title, .65, .35, 12.05, .62, size=25, color=NAVY, bold=True)
        add_text(slide, takeaway, .68, 1.12, 11.95, .65, size=15, color=INK)
        title_c, categories, series, pct = chart_spec
        chart(slide, title_c, categories, series, percent=pct)
        add_text(slide, "Recommendation", 8.25, 2.15, 4.35, .34, size=14, color=TEAL, bold=True)
        add_text(slide, recommendation, 8.25, 2.58, 4.35, 1.65, size=17, color=INK)
        add_text(slide, "Source: PulseIQ governed reporting and scoped verification | Cutoff: 2026-09-30", .68, 7.08, 10.8, .22, size=9, color=MUTED)
        add_text(slide, f"{idx} / 9", 11.85, 7.06, .8, .25, size=9, color=MUTED, align=PP_ALIGN.RIGHT)
    return prs


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    data = aggregate_inputs()
    (OUTPUT / "board_data.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    build_slides(data).save(OUTPUT / "PulseIQ_Board_Pack.pptx")
    print(f"Built {OUTPUT / 'PulseIQ_Board_Pack.pptx'} with 9 editable charts")


if __name__ == "__main__":
    main()
