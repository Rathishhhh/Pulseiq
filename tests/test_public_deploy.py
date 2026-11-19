import ast
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path, PureWindowsPath
import re

import plotly.graph_objects as go
import pyarrow.parquet as pq
import pytest
from streamlit.testing.v1 import AppTest

from public_app import shared

from src.public_data import (
    PUBLIC_PAGE_IDS,
    _PAGE_PARQUET_SCHEMA,
    _PARQUET_SCHEMA,
)


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DATA = ROOT / "public_data"
PUBLIC_APP = ROOT / "public_app"
PUBLIC_GUIDE_FILES = (
    PUBLIC_APP / "content" / "api_guide.md",
    PUBLIC_APP / "content" / "deployment_steps.md",
)
APP_FILES = (
    ROOT / "public_app" / "app.py",
    *sorted((ROOT / "public_app" / "pages").glob("*.py")),
)
PERSON_LEVEL_COLUMN_PATTERNS = (
    re.compile(r"employee[_-]?id", re.IGNORECASE),
    re.compile(r"full[_-]?name", re.IGNORECASE),
    re.compile(r"email", re.IGNORECASE),
    re.compile(r"date[_-]?of[_-]?birth|\bdob\b", re.IGNORECASE),
    re.compile(r"manager[_-]?id", re.IGNORECASE),
    re.compile(r"team[_-]?lead", re.IGNORECASE),
    re.compile(r"(?:per[_-]?person|individual|person)[_-]?salary|salary[_-]?(?:per[_-]?person|individual|person)", re.IGNORECASE),
)
LOCAL_ADDRESS_PATTERN = re.compile(
    r"(?i)(?:\b[A-Z]:[\\/]|localhost|127\.0\.0\.1)"
)
PRIVATE_SERVICE_MODULES = {
    "company_reporting",
    "attendance_reporting",
    "attrition_reporting",
    "budget_reporting",
    "cross_department_reporting",
    "payroll_reporting",
    "productivity_reporting",
    "profit_loss_reporting",
    "receivables_reporting",
    "scorecard_reporting",
}


def _parquet_files() -> list[Path]:
    return sorted(PUBLIC_DATA.glob("*.parquet"))


def _public_python_files() -> list[Path]:
    return sorted(PUBLIC_APP.rglob("*.py"))


def _is_absolute_path_literal(value: str) -> bool:
    if "://" in value:
        return False
    return Path(value).is_absolute() or PureWindowsPath(value).is_absolute()


def _module_names(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom) and node.module:
        if node.module == "src":
            return [f"src.{alias.name}" for alias in node.names]
        return [node.module]
    return []


def _group_size_is_allowed(row: dict[str, object]) -> bool:
    if row.get("_suppressed") is True:
        return True
    group_size = row.get("group_size")
    required_minimum = row.get("required_minimum")
    if group_size is None or required_minimum is None:
        return True
    if group_size >= required_minimum:
        return True
    if group_size != 0:
        return False
    value = row.get("value")
    if isinstance(value, bool) or not isinstance(value, (Decimal, float, int)):
        return False
    # Zero contributors means no person is exposed; accepted residual disclosure
    # is that zero reveals nobody in the group had the event.
    return (
        value == 0
        and row.get("section") in {"exits", "hires", "attrition_rate"}
        and row.get("unit") in {"employees", "%"}
    )


def test_public_parquet_schemas_match_loader_contract() -> None:
    parquet_files = _parquet_files()
    assert parquet_files
    expected_names = {f"public_{page}" for page in PUBLIC_PAGE_IDS}
    assert {path.stem for path in parquet_files} == expected_names

    for path in parquet_files:
        table = pq.ParquetFile(path).read()
        expected_schema = (
            _PARQUET_SCHEMA if path.stem == "public_workforce" else _PAGE_PARQUET_SCHEMA
        )
        assert table.schema.names == expected_schema.names, path.name
        assert table.schema.remove_metadata() == expected_schema.remove_metadata(), path.name


def test_published_columns_have_no_person_level_names() -> None:
    for path in _parquet_files():
        for column_name in pq.ParquetFile(path).schema_arrow.names:
            assert not any(
                pattern.search(column_name)
                for pattern in PERSON_LEVEL_COLUMN_PATTERNS
            ), path.name


def test_published_group_sizes_meet_minimum_or_are_loader_suppressed() -> None:
    for path in _parquet_files():
        schema = pq.ParquetFile(path).schema_arrow
        if not {"group_size", "required_minimum"}.issubset(schema.names):
            continue
        table = pq.ParquetFile(path).read(
            columns=[
                "label",
                "section",
                "unit",
                "value",
                "group_size",
                "required_minimum",
            ]
        )
        for row in table.to_pylist():
            if not _group_size_is_allowed(row):
                group_size = row["group_size"]
                reason = (
                    "disallowed zero-size group "
                    f"(section={row['section']!r}, unit={row['unit']!r}, "
                    f"value_is_zero={row['value'] == 0})"
                    if group_size == 0
                    else "positive group below its required minimum"
                )
                pytest.fail(f"{path.name}: {reason}")


@pytest.mark.parametrize(
    ("row", "case"),
    [
        (
            {
                "label": "Engineering",
                "section": "exits",
                "unit": "employees",
                "value": 0,
                "group_size": 3,
                "required_minimum": 5,
            },
            "positive-small-group",
        ),
        (
            {
                "label": "Engineering",
                "section": "exits",
                "unit": "employees",
                "value": 5,
                "group_size": 0,
                "required_minimum": 5,
            },
            "zero-with-nonzero-value",
        ),
        (
            {
                "label": "Engineering",
                "section": "exits",
                "unit": "employees",
                "value": None,
                "group_size": 0,
                "required_minimum": 5,
            },
            "zero-with-null-value",
        ),
        (
            {
                "label": "Engineering",
                "section": "payroll_cost",
                "unit": "employees",
                "value": 0,
                "group_size": 0,
                "required_minimum": 5,
            },
            "zero-in-unapproved-section",
        ),
    ],
    ids=lambda value: value if isinstance(value, str) else None,
)
def test_group_size_policy_rejects_small_synthetic_rows(
    row: dict[str, object],
    case: str,
) -> None:
    if _group_size_is_allowed(row):
        pytest.fail(f"checker accepted {case}")


@pytest.mark.parametrize(
    "value",
    [0, 0.0, Decimal("0")],
    ids=["int-zero", "float-zero", "decimal-zero"],
)
def test_group_size_policy_allows_zero_event_for_a_group(
    value: int | float | Decimal,
) -> None:
    assert _group_size_is_allowed(
        {
            "label": "Engineering",
            "section": "exits",
            "unit": "employees",
            "value": value,
            "group_size": 0,
            "required_minimum": 5,
        }
    )


def test_group_size_policy_allows_explicit_loader_suppression() -> None:
    assert _group_size_is_allowed(
        {"_suppressed": True, "group_size": 3, "required_minimum": 5}
    )


def test_public_app_source_has_no_private_imports_or_local_addresses() -> None:
    assert _public_python_files()
    for path in _public_python_files():
        source = path.read_text(encoding="utf-8")
        assert not LOCAL_ADDRESS_PATTERN.search(source), path.name

        tree = ast.parse(source, filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert not _is_absolute_path_literal(node.value), path.name
            for module in _module_names(node):
                top_level = module.split(".", 1)[0]
                leaf = module.rsplit(".", 1)[-1]
                assert top_level != "duckdb", path.name
                assert leaf not in PRIVATE_SERVICE_MODULES, path.name
                assert not module.startswith("src.") or module in {
                    "src.public_data",
                    "src.public_freshness",
                }, path.name


def test_public_api_guides_have_no_local_addresses_or_secret_markers() -> None:
    assert all(path.is_file() for path in PUBLIC_GUIDE_FILES)
    markers = ("ghp_", "github_pat_", "akia", "password =", "secret =")
    for path in PUBLIC_GUIDE_FILES:
        contents = path.read_text(encoding="utf-8")
        assert not LOCAL_ADDRESS_PATTERN.search(contents), path.name
        assert not any(marker in contents.casefold() for marker in markers), path.name


def test_home_page_links_point_to_existing_pages() -> None:
    home = PUBLIC_APP / "pages" / "home.py"
    tree = ast.parse(home.read_text(encoding="utf-8"), filename=str(home))
    direct_targets = [
        node.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_page_link"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
    ]
    assert set(direct_targets) == {"pages/definitions.py", "pages/about.py"}
    cards_node = next(
        node.value
        for node in ast.parse(home.read_text(encoding="utf-8")).body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "CARDS" for target in node.targets)
    )
    assert isinstance(cards_node, ast.Tuple) and len(cards_node.elts) <= 8
    card_targets = [
        page.value
        for card in cards_node.elts
        for link in card.elts[2].elts
        for page in link.elts[1:2]
    ]
    assert "pages/breakdowns.py" in card_targets
    targets = [*direct_targets, *card_targets]
    assert all((PUBLIC_APP / target).is_file() for target in targets)


def test_navigation_groups_and_page_titles_match_existing_set() -> None:
    expected = {
        "Home": ("Home",),
        "People": ("Workforce breakdowns", "Attendance and leave", "Attrition"),
        "Teams": ("Team productivity", "Cross-department"),
        "Finance": (
            "Payroll",
            "Budget vs actual",
            "Profit and loss",
            "Receivables and cash flow",
        ),
        "AI signals": ("AI signals",),
        "Scorecard": ("Executive scorecard",),
        "About": (
            "Data and definitions",
            "About this data",
            "Lineage and Metrics API",
        ),
    }
    tree = ast.parse((PUBLIC_APP / "app.py").read_text(encoding="utf-8"))
    pages_node = next(
        statement.value
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "main"
        for statement in node.body
        if isinstance(statement, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "pages" for target in statement.targets)
    )
    actual = {}
    for group in pages_node.keys:
        actual[group.value] = tuple(
            next(
                keyword.value.value
                for keyword in page.keywords
                if keyword.arg == "title"
            )
            for page in pages_node.values[list(pages_node.keys).index(group)].elts
        )
    assert actual == expected


def test_home_cutoff_and_workforce_headcount_are_visible(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(ROOT)
    app = AppTest.from_file(str(PUBLIC_APP / "app.py")).run()
    assert not app.exception
    assert any("2026-09-30" in item.value for item in app.caption)
    assert not any("headcount" in metric.label.casefold() for metric in app.metric)
    assert {metric.label for metric in app.metric} == {
        "Payroll gross",
        "Company profit",
        "Cash received",
    }
    assert any(
        item.value == "aggregated data only"
        or "aggregated data only" in item.value
        for item in app.caption
    )

    app.switch_page("pages/breakdowns.py").run()
    assert not app.exception
    assert app.metric and app.metric[0].label == "Headcount · September 2026"
    assert any("2026-09-30" in item.value for item in app.caption)


def test_all_public_charts_use_shared_zoom_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for path in _public_python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "plotly_chart"
            ):
                continue
            assert path == PUBLIC_APP / "shared.py"
            assert any(
                isinstance(parent, ast.FunctionDef)
                and parent.name == "render_plotly_chart"
                for parent in ast.walk(tree)
                if node in ast.walk(parent)
            )

    captured = {}
    monkeypatch.setattr(
        shared.st,
        "plotly_chart",
        lambda figure, **kwargs: captured.update(figure=figure, kwargs=kwargs),
    )
    figure = go.Figure(go.Scatter(x=[1, 2], y=[3, 4]))
    shared.render_plotly_chart(figure, width="stretch")
    assert figure.layout.dragmode is False
    assert figure.layout.xaxis.fixedrange is True
    assert figure.layout.yaxis.fixedrange is True
    assert figure.layout.hovermode == "closest"
    config = captured["kwargs"]["config"]
    assert config == {
        "scrollZoom": False,
        "doubleClick": False,
        "displayModeBar": False,
        "showTips": False,
        "displaylogo": False,
    }
    assert config.get("staticPlot") is not True
    assert figure.layout.legend.itemclick is not False


def test_dq_c01_note_uses_exact_reconciled_wording_on_six_pages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(ROOT)
    expected = (
        "Data note: June 2026 payroll and ledger records differed by INR 18,450. "
        "The difference was reconciled using a documented rule. Finance "
        "confirmation is still recommended. Details are on the About this data page."
    )
    app = AppTest.from_file(str(PUBLIC_APP / "app.py")).run()
    for route in (
        "pages/payroll.py",
        "pages/budget.py",
        "pages/profit_loss.py",
        "pages/cross_department.py",
        "pages/scorecard.py",
        "pages/about.py",
    ):
        app.switch_page(route).run()
        assert not app.exception, route
        assert any(item.value == expected for item in app.info), route
    assert any(
        "Payroll and ledger reconciliation (DQ-C01)" in item.value
        for item in app.subheader
    )
    assert any(
        "PAYROLL_RUN_COMPONENT_CORROBORATION" in item.value
        for item in app.markdown
    )

    for route in (
        "pages/home.py",
        "pages/breakdowns.py",
        "pages/definitions.py",
        "pages/attendance.py",
        "pages/attrition.py",
        "pages/productivity.py",
        "pages/receivables.py",
        "pages/ai_signals.py",
    ):
        app.switch_page(route).run()
        assert not any(item.value == expected for item in app.info), route


def test_public_requirements_are_exact_pins_without_private_dependencies() -> None:
    requirements = ROOT / "public_app" / "requirements.txt"
    active_lines = [
        line.strip()
        for line in requirements.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    assert active_lines
    assert all("==" in line for line in active_lines)
    assert not any(
        re.match(r"(?i)^(duckdb|pytest)(?:[<=>!~;\s]|$)", line)
        for line in active_lines
    )


def test_public_snapshot_cutoff_and_refresh_timestamp_parse() -> None:
    metadata = json.loads(
        (PUBLIC_DATA / "public_workforce.json").read_text(encoding="utf-8")
    )
    assert date.fromisoformat(metadata["data_cutoff"])
    refreshed_at = datetime.fromisoformat(
        metadata["refreshed_at_utc"].replace("Z", "+00:00")
    )
    assert refreshed_at.tzinfo is not None


@pytest.mark.parametrize(
    "app_path",
    APP_FILES,
    ids=lambda path: path.stem,
)
def test_public_app_and_pages_run_without_streamlit_exceptions(
    app_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(ROOT)
    app_test = AppTest.from_file(str(app_path)).run()
    if app_test.exception:
        pytest.fail(f"{app_path.name}: Streamlit reported an exception")


@pytest.mark.parametrize(("age_hours", "stale"), [(30, False), (50, True)])
def test_freshness_banner_uses_48_hour_threshold(
    monkeypatch: pytest.MonkeyPatch, age_hours: int, stale: bool
) -> None:
    class FreshnessUI:
        def __init__(self) -> None:
            self.warnings: list[str] = []
            self.captions: list[str] = []

        def warning(self, message: str) -> None:
            self.warnings.append(message)

        def caption(self, message: str) -> None:
            self.captions.append(message)

    ui = FreshnessUI()
    monkeypatch.setattr(shared, "st", ui)
    snapshot = {
        "data_cutoff": "2026-09-30",
        "refreshed_at_utc": (
            datetime.now(timezone.utc) - timedelta(hours=age_hours)
        ).isoformat(),
    }

    shared.show_data_freshness(snapshot)

    assert any("Data cutoff:" in message and "Last refreshed:" in message for message in ui.captions)
    assert any("Stale data:" in message for message in ui.warnings) is stale
