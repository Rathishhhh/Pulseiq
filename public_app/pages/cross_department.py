"""Public cross-department aggregate metrics with DQ-C01 disclosure."""

from __future__ import annotations

import sys
from pathlib import Path

_PUBLIC_APP_DIR = Path(__file__).resolve().parent
if _PUBLIC_APP_DIR.name != "public_app":
    _PUBLIC_APP_DIR = _PUBLIC_APP_DIR.parent
_REPO_ROOT = _PUBLIC_APP_DIR.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from public_app.shared import render_public_page

render_public_page(page="cross_department", title="Cross-department", dq_c01=True)
