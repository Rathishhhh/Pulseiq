"""I keep the public dashboard and API freshness wording together."""

from datetime import datetime, timezone
from typing import Mapping, Any


REFRESH_SCHEDULE = "daily at 03:29 UTC / 08:59 IST after source checks and owner-reviewed pull request"


def freshness_statement(snapshot: Mapping[str, Any]) -> str:
    refreshed = datetime.fromisoformat(snapshot["refreshed_at_utc"]).astimezone(timezone.utc)
    return f"Data cutoff: {snapshot['data_cutoff']}. Last refreshed: {refreshed:%Y-%m-%d %H:%M UTC}. Refreshes: {REFRESH_SCHEDULE}."
