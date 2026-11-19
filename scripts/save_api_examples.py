"""I save response bodies from the local API for my review notes."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import METRICS, app


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "api" / "examples" / "responses.json"


def main() -> None:
    paths = ["/health", "/metrics", "/freshness"]
    for spec in METRICS.values():
        paths.extend((f"/metrics/{spec['slug']}", f"/metrics/{spec['slug']}/lineage"))
    paths.extend(("/lineage/impact?column=employer_cost", "/metrics/not-a-metric", "/metrics/headcount?month=2026-13", "/metrics/exits?month=2026-09"))
    records = []
    with TestClient(app) as client:
        for path in paths:
            response = client.get(path)
            records.append({"path": path, "status": response.status_code, "response": response.json()})
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps({"examples": records}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    named = {
        "/health": "health.json",
        "/metrics": "metrics.json",
        "/freshness": "freshness.json",
        "/metrics/headcount": "headcount.json",
    }
    for item in records:
        if item["path"] in named:
            (OUTPUT.parent / named[item["path"]]).write_text(json.dumps(item["response"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
