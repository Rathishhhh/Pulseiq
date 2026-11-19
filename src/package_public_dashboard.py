"""Package only the allowlisted public dashboard files."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys
import tempfile

from .public_data import (
    DEFAULT_DASHBOARD_OUTPUT,
    PUBLIC_PAGE_IDS,
    ROOT,
    is_public_snapshot_fresh,
    load_public_dashboard,
)

_PAGE_SOURCE_FILES = tuple(
    Path("public_app/pages") / f"{page}.py"
    for page in (
        "home", "breakdowns", "definitions", "attendance", "attrition",
        "productivity", "payroll", "budget", "profit_loss", "receivables",
        "cross_department", "ai_signals", "scorecard", "about", "lineage_api",
    )
)
_PAGE_DATA_FILES = tuple(
    Path("public_data") / (
        "public_workforce.parquet" if page == "workforce"
        else f"public_{page}.parquet"
    )
    for page in PUBLIC_PAGE_IDS
)

PACKAGE_FILES = (
    Path("public_app/app.py"),
    Path("public_app/__init__.py"),
    Path("public_app/shared.py"),
    Path("public_app/DEPLOYMENT.md"),
    Path("public_app/content/api_guide.md"),
    Path("public_app/content/deployment_steps.md"),
    *_PAGE_SOURCE_FILES,
    Path("public_app/requirements.txt"),
    Path("src/__init__.py"),
    Path("src/public_data.py"),
    Path("src/public_freshness.py"),
    Path("public_data/public_workforce.json"),
    *_PAGE_DATA_FILES,
)
PACKAGE_OUTPUT_FILES = {
    Path(".streamlit/config.toml"),
    Path("public_app/app.py"),
    Path("public_app/__init__.py"),
    Path("public_app/shared.py"),
    Path("public_app/DEPLOYMENT.md"),
    Path("public_app/content/api_guide.md"),
    Path("public_app/content/deployment_steps.md"),
    *_PAGE_SOURCE_FILES,
    Path("public_app/requirements.txt"),
    Path("src/__init__.py"),
    Path("src/public_data.py"),
    Path("src/public_freshness.py"),
    Path("public_data/public_workforce.json"),
    *_PAGE_DATA_FILES,
}


def package_public_dashboard(
    output: str | Path,
    *,
    repo_root: str | Path = ROOT,
    data_dir: str | Path | None = None,
) -> Path:
    """Create a fresh, minimal deployment tree without copying source data."""
    output = Path(output)
    if output.exists():
        raise FileExistsError(f"deployment package destination already exists: {output}")

    repo_root = Path(repo_root)
    data_dir = Path(data_dir) if data_dir is not None else repo_root / "public_data"
    snapshot_path = data_dir / DEFAULT_DASHBOARD_OUTPUT.name
    snapshot = load_public_dashboard(snapshot_path)
    if not is_public_snapshot_fresh(snapshot):
        raise ValueError("Public workforce snapshot is stale; refusing to package it")

    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output.name}.", dir=output.parent))
    try:
        for relative in PACKAGE_FILES:
            source = (
                data_dir / relative.name
                if relative.parts[0] == "data"
                else repo_root / relative
            )
            if not source.is_file():
                raise FileNotFoundError(f"required public package file is missing: {relative}")
            destination = staging / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)

        config_source = repo_root / "public_app" / ".streamlit" / "config.toml"
        config_destination = staging / ".streamlit" / "config.toml"
        config_destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(config_source, config_destination)

        actual_files = {
            path.relative_to(staging)
            for path in staging.rglob("*")
            if path.is_file()
        }
        if actual_files != PACKAGE_OUTPUT_FILES:
            raise RuntimeError("Deployment package contains an unexpected file layout")
        staging.rename(output)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        output = package_public_dashboard(
            args.output, repo_root=args.repo_root, data_dir=args.data_dir
        )
    except (FileNotFoundError, FileExistsError, ValueError, RuntimeError) as exc:
        print(f"Public dashboard packaging blocked: {exc}", file=sys.stderr)
        return 1
    print(f"Sanitized public deployment package created: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
