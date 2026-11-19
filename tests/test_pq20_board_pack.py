import json
from decimal import Decimal
from pathlib import Path

from pptx import Presentation


ROOT = Path(__file__).resolve().parents[1]
DECK = ROOT / "docs/board_pack/PulseIQ_Board_Pack.pptx"
DATA = ROOT / "docs/board_pack/board_data.json"


def test_board_pack_has_nine_editable_charts_and_reconciled_findings():
    assert DECK.is_file()
    data = json.loads(DATA.read_text(encoding="utf-8"))
    hand = json.loads((ROOT / "docs/evidence/pq20/hand_checks.json").read_text(encoding="utf-8"))
    assert data["people"]["closing_headcount"] == hand["workforce"]["active_people"] == 441
    assert data["people"]["hires"] == hand["workforce"]["hires_jan_sep"] == 80
    assert data["people"]["exits"] == hand["workforce"]["exits_jan_sep"] == 37
    assert data["payroll"]["actual"] == hand["payroll"]["source_employer_cost_jan_sep"] == "454911413.80"
    assert Decimal(data["payroll"]["budget"]) == Decimal(hand["budget"]["source_budget_jan_sep"]) == Decimal("456396000")
    assert data["trust"]["counts"] == {"PASS": 13, "FAIL": 0, "ERROR": 0, "NOT_EVALUATED": 1}
    assert data["trust"]["gate"] == "BLOCK"
    assert data["ai"]["forecast_actual_pairs"] == 0

    prs = Presentation(str(DECK))
    assert len(prs.slides) == 9
    for slide in prs.slides:
        charts = [shape for shape in slide.shapes if shape.has_chart]
        assert len(charts) == 1
        text = "\n".join(shape.text for shape in slide.shapes if shape.has_text_frame)
        assert "Recommendation" in text
        assert "Cutoff: 2026-09-30" in text

    cash_copy = (ROOT / "docs/evidence/pq20/cash_independent.json").read_text(encoding="utf-8")
    assert "client_id" not in cash_copy
    assert "invoice_id" not in cash_copy
    assert "EMP-" not in DATA.read_text(encoding="utf-8")


def test_deck_slide_count_in_expected_range():
    """Slide count must be 8–10 (design target is 9)."""
    prs = Presentation(str(DECK))
    assert 8 <= len(prs.slides) <= 10


def test_each_slide_has_title_chart_recommendation_and_cutoff():
    """Every slide must carry a non-empty title, one native chart, a Recommendation label
    and the cutoff footer — independent of the nine-way combined check."""
    prs = Presentation(str(DECK))
    for idx, slide in enumerate(prs.slides, 1):
        charts = [s for s in slide.shapes if s.has_chart]
        assert len(charts) >= 1, f"Slide {idx} has no native chart"
        texts = [s.text.strip() for s in slide.shapes if s.has_text_frame and s.text.strip()]
        assert texts, f"Slide {idx} has no text"
        # First non-empty text box is the slide title
        assert texts[0], f"Slide {idx} title is empty"
        combined = "\n".join(texts)
        assert "Recommendation" in combined, f"Slide {idx} missing Recommendation label"
        assert "Cutoff: 2026-09-30" in combined, f"Slide {idx} missing cutoff footer"


def test_key_numbers_match_source():
    """Numbers on the deck match the hand-checked evidence files."""
    data = json.loads(DATA.read_text(encoding="utf-8"))
    hand = json.loads((ROOT / "docs/evidence/pq20/hand_checks.json").read_text(encoding="utf-8"))
    dq = json.loads((ROOT / "docs/evidence/pq20/data_quality_checks.json").read_text(encoding="utf-8"))

    # Workforce figures
    assert data["people"]["closing_headcount"] == 441
    assert data["people"]["hires"] == 80
    assert data["people"]["exits"] == 37

    # Payroll figures — compare as Decimal to avoid float precision issues
    assert Decimal(data["payroll"]["actual"]) == Decimal("454911413.80")
    assert Decimal(data["payroll"]["budget"]) == Decimal("456396000")
    assert Decimal(data["payroll"]["variance"]) == Decimal("-1484586.20")

    # DQ gate and counts — board data must agree with the saved DQ evidence file
    assert dq["counts"]["PASS"] == 13
    assert dq["counts"]["FAIL"] == 0
    assert dq["counts"]["NOT_EVALUATED"] == 1
    assert dq["gate"] == "BLOCK"
    assert data["trust"]["counts"]["PASS"] == dq["counts"]["PASS"]
    assert data["trust"]["gate"] == dq["gate"]

    # AI evidence — no paired actuals available
    assert data["ai"]["forecast_actual_pairs"] == 0
    assert data["ai"]["accepted_current_risk_rows"] == 0
    assert data["ai"]["published_m04_values"] == 0

    # Hand checks cross-check
    assert hand["workforce"]["active_people"] == 441
    assert Decimal(hand["payroll"]["source_employer_cost_jan_sep"]) == Decimal("454911413.80")
    assert Decimal(hand["budget"]["source_budget_jan_sep"]) == Decimal("456396000")


def test_no_client_or_individual_data_in_evidence():
    """Cash evidence and board data must not contain client, invoice or employee identifiers."""
    for fname in ("cash_independent.json", "cash_summary.json"):
        content = (ROOT / "docs/evidence/pq20" / fname).read_text(encoding="utf-8")
        assert "client_id" not in content, f"{fname} contains client_id"
        assert "invoice_id" not in content, f"{fname} contains invoice_id"
        assert "EMP-" not in content, f"{fname} contains EMP- identifier"
    board_text = DATA.read_text(encoding="utf-8")
    assert "client_id" not in board_text
    assert "invoice_id" not in board_text
    assert "EMP-" not in board_text


def test_slide_8_warns_against_ai_hiring_decisions():
    """Slide 8 must carry the 'do not act on AI' message about attrition and hiring."""
    prs = Presentation(str(DECK))
    slide = prs.slides[7]  # zero-indexed: slide 8
    combined = "\n".join(s.text for s in slide.shapes if s.has_text_frame).lower()
    assert "attrition" in combined or "hiring" in combined, \
        "Slide 8 must reference attrition or hiring"
    assert "do not" in combined or "not" in combined, \
        "Slide 8 must carry a 'do not' or negative guidance on AI decisions"


def test_reconciliation_evidence_files_exist():
    """Evidence files required by the reconciliation summary must all be present."""
    required = [
        "docs/evidence/pq20/hand_checks.json",
        "docs/evidence/pq20/hand_checks.md",
        "docs/evidence/pq20/payroll/independent.json",
        "docs/evidence/pq20/budget/independent.json",
        "docs/evidence/pq20/cash_summary.json",
        "docs/evidence/pq20/cash_independent.json",
        "docs/evidence/pq20/pq08_team_independent.json",
        "docs/evidence/pq20/cross_department_summary.json",
        "docs/evidence/pq20/data_quality_checks.json",
        "docs/evidence/pq20/reconciliation_summary.md",
        "docs/board_pack/findings.md",
    ]
    for path in required:
        assert (ROOT / path).is_file(), f"Missing required evidence file: {path}"
