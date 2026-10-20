import csv
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from openpyxl import Workbook

from src.contracts import CONTRACT_HEADER, CONTRACTED_TABLES, SOURCE_TABLES


def pytest_configure(config):
    """Use a private session directory instead of a shared, stale temp root."""
    if config.option.basetemp is None:
        session_temp = TemporaryDirectory(prefix="pulseiq-pytest-")
        config.option.basetemp = str(Path(session_temp.name) / "tests")
        config.add_cleanup(session_temp.cleanup)


@pytest.fixture
def fixture_project(tmp_path):
    """Small synthetic files; never edits the official dataset."""
    source = tmp_path / "03_Data" / "csv"
    source.mkdir(parents=True)
    contracts = []
    for table in CONTRACTED_TABLES:
        contracts.append([f"Fixture ({table})", "id", "int", "no", ">= 0", "Fixture identifier"])
    for table in SOURCE_TABLES:
        path = source / f"{table}.csv"
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(CONTRACT_HEADER if table == "data_contracts" else ["id"])
            writer.writerows(contracts if table == "data_contracts" else [["1"], ["-1"], ["bad"]] if table in CONTRACTED_TABLES else [["1"]])
    book = Workbook()
    sheet = book.active
    sheet.title = "data_contracts"
    sheet.append(list(CONTRACT_HEADER))
    for row in contracts:
        sheet.append(row)
    workbook = source.parent / "PulseIQ_Dataset.xlsx"
    book.save(workbook)
    book.close()
    return dict(source_dir=source, workbook=workbook, database=tmp_path / "data" / "test.duckdb", log_dir=tmp_path / "logs")


@pytest.fixture
def make_csv(tmp_path):
    def create(header, rows):
        path = tmp_path / "input.csv"
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return path
    return create
