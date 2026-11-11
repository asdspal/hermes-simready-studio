"""Cache report: honest bytes, hit/miss, TTL sweep (R-014, R-017, R-070)."""

from __future__ import annotations

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from simready import clock, paths, store
from simready.profiles import profile

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "hf" / "crate_yellow_a07"
DATASET = "nvidia/simready-assets"
ASSET = "crate_yellow_a07"
PROFILE_PATHS = [
    "com.nvidia.simready.packaging.json",
    ".metadata/com.nvidia.simready.packaging.bom.json",
    ".metadata/com.nvidia.simready.root_usds.json",
    "simready_usd/payloads/base.usda",
    "simready_usd/payloads/Physics/physics.usda",
]


class _Handler(BaseHTTPRequestHandler):
    server: _Fixture

    def do_GET(self):
        prefix = f"/datasets/{DATASET}/resolve/main/"
        if not self.path.startswith(prefix):
            self.send_response(404)
            self.end_headers()
            return
        rest = self.path[len(prefix) :]
        asset, _, rel = rest.partition("/")
        self.server.calls.append((asset, rel))
        body = self.server.files.get((asset, rel))
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class _Fixture:
    def __init__(self, root, monkeypatch):
        self.calls = []
        self.files = {}
        for rel in PROFILE_PATHS:
            self.files[(ASSET, rel)] = (FIXTURES / rel).read_bytes()
        total = sum(len(b) for b in self.files.values())
        assert total == 21_108, total
        paths.reset_root()
        monkeypatch.setenv("SIMREADY_HOME", str(root))
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._httpd.files = self.files
        self._httpd.calls = []
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        host, port = self._httpd.server_address
        self.endpoint = f"http://{host}:{port}"
        monkeypatch.setenv("SIMREADY_HF_ENDPOINT", self.endpoint)

    def close(self):
        self._httpd.shutdown()
        self._httpd.server_close()


@pytest.fixture
def cache_server(tmp_path, monkeypatch):
    srv = _Fixture(tmp_path, monkeypatch)
    yield srv
    srv.close()


def test_miss_then_hit_report(cache_server):
    # cold call: miss, five files, 21 108 bytes, positive elapsed
    cold = profile(ASSET)
    assert cold["cache_state"] == "miss"
    assert cold["files_fetched"] == 5
    assert cold["bytes_fetched"] == 21_108
    assert cold["elapsed_ms"] > 0
    assert abs(cold["profile"]["mass_kg"] - 2.1654) < 1e-4

    # warm call: hit, same reported counts, no additional network fetch
    calls_before = len(cache_server.calls)
    warm = profile(ASSET)
    assert warm["cache_state"] == "hit"
    assert warm["files_fetched"] == 5
    assert warm["bytes_fetched"] == 21_108  # reported from the stored row
    assert len(cache_server.calls) == calls_before  # no new fetch


def test_aged_row_swept_and_refetched(cache_server, tmp_path, monkeypatch):
    # pre-seed an aged row (fetched 40 days ago)
    conn = store.connect()
    try:
        store.upsert_profile(
            conn,
            {
                "asset_id": ASSET,
                "package_hash": "a" * 64,
                "package_id": "x",
                "license": "CC-BY-4.0",
                "mass_kg": 9.9,
                "mass_measure": "ascii_payload",
                "fetched_at": "2026-09-20T00:00:00Z",
                "bytes_fetched": 50,
                "files_fetched": 5,
            },
        )
    finally:
        conn.close()

    old_ts = 1_789_852_800  # 2026-10-20T00:00:00Z, 40 days after the seed
    monkeypatch.setattr(clock, "now", lambda: old_ts)

    # sweep on first access removes the aged row (40 days > 30 day TTL)
    deleted = store.sweep(conn := store.connect(), cutoff_ts="2026-10-21T00:00:00Z")
    conn.close()
    assert deleted == 1

    # the refetch after the sweep is a miss again
    result = profile(ASSET)
    assert result["cache_state"] == "miss"
    assert result["bytes_fetched"] == 21_108


def test_warm_call_under_read_budget(cache_server):
    profile(ASSET)  # prime
    start = time.perf_counter()
    for _ in range(100):
        profile(ASSET)
    elapsed_ms = (time.perf_counter() - start) * 1000 / 100
    assert elapsed_ms < 50, elapsed_ms  # internal read budget, well under R-070
