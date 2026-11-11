"""Process clock — freezable in tests (SD-08, R-073)."""

from __future__ import annotations

import time


def now() -> float:
    """Current monotonic-ish epoch seconds. Tests monkeypatch this to freeze time."""
    return time.time()
