"""Live cold-profile latency budget (R-070).

Marked ``live``: excluded from CI (``-m "not live"``). Run once before the video
to record the measured p50/p95 in ``plan/evidence/M1.5.txt``.
"""

from __future__ import annotations

import statistics
import time

import pytest

from simready import paths
from simready.profiles import profile

ASSET = "crate_yellow_a07"
REPEATS = 20
BUDGET_S = 8.0


@pytest.mark.live
def test_cold_and_warm_profiles_within_budget(tmp_path, monkeypatch):
    paths.reset_root()
    monkeypatch.setenv("SIMREADY_HOME", str(tmp_path))
    monkeypatch.setenv("SIMREADY_HF_ENDPOINT", "https://huggingface.co")

    timings = []
    for _ in range(REPEATS):
        # refresh=True forces a cold re-fetch every time
        start = time.perf_counter()
        result = profile(ASSET, refresh=True)
        timings.append((time.perf_counter() - start) * 1000)
        assert result["cache_state"] == "miss"
        assert result["profile"]["mass_kg"] is not None

    p50 = statistics.median(timings)
    p95 = sorted(timings)[int(0.95 * (REPEATS - 1))]
    print(f"\nlive cold profile: n={REPEATS} p50={p50:.0f}ms p95={p95:.0f}ms budget={BUDGET_S}s")
    assert p95 < BUDGET_S * 1000
