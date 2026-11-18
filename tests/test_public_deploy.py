import ast
from datetime import date, datetime
from decimal import Decimal
import json
from pathlib import Path, PureWindowsPath
import re

import pyarrow.parquet as pq
import pytest
from streamlit.testing.v1 import AppTest

from src.public_data import (
    PUBLIC_PAGE_IDS,
    _PAGE_PARQUET_SCHEMA,
    _PARQUET_SCHEMA,
)


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DATA = ROOT / "public_data"
PUBLIC_APP = ROOT / "public_app"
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
                assert not module.startswith("src.") or module == "src.public_data", path.name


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
