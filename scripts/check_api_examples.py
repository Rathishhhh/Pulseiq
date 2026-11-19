"""I check every saved API request against a running service."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "docs" / "api" / "examples" / "responses.json"
METRIC_FIELDS = {"metric_id", "value", "definition", "source", "last_refresh", "freshness_statement", "privacy_note"}


def _request(base_url: str, path: str) -> tuple[int, object]:
    request = Request(base_url.rstrip("/") + path, headers={"Accept": "application/json"})
    try:
        with urlopen(request, timeout=20) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def check(base_url: str) -> int:
    saved = json.loads(EXAMPLES.read_text(encoding="utf-8"))["examples"]
    for example in saved:
        status, actual = _request(base_url, example["path"])
        if status != example["status"]:
            raise RuntimeError(f"I expected {example['status']} from {example['path']}, and received {status}.")
        expected = example["response"]
        if isinstance(expected, dict) and isinstance(actual, dict):
            if not set(expected).issubset(actual):
                raise RuntimeError(f"I found missing response fields for {example['path']}.")
            if example["path"].startswith("/metrics/") and "/lineage" not in example["path"] and status == 200:
                if not METRIC_FIELDS.issubset(actual):
                    raise RuntimeError(f"I found missing metric fields for {example['path']}.")
        elif isinstance(expected, list) and isinstance(actual, list):
            if len(actual) != 5:
                raise RuntimeError("I expected the API to list five metrics.")
        elif type(expected) is not type(actual):
            raise RuntimeError(f"I found a response type mismatch for {example['path']}.")
    return len(saved)


def main() -> None:
    parser = argparse.ArgumentParser(description="I check the saved API examples against a running service.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    try:
        count = check(args.base_url)
    except (OSError, URLError, ValueError, RuntimeError, KeyError) as exc:
        parser.error(str(exc))
    print(f"I checked {count} API examples at {args.base_url}.")


if __name__ == "__main__":
    main()
