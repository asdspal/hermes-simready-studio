"""Bounded retry and the stale cache path (R-072, R-073)."""

from __future__ import annotations

import datetime
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import pytest

from simready import clock, paths
from simready import hf_client as hf_client_mod
from simready.hf_client import FetchError
from simready.profiles import _TTL_SECONDS, ProfileError, profile

DATASET = "nvidia/simready-assets"
ASSET = "crate_yellow_a07"

PROFILE_PATHS = [
    "com.nvidia.simready.packaging.json",
    ".metadata/com.nvidia.simready.packaging.bom.json",
    ".metadata/com.nvidia.simready.root_usds.json",
    "simready_usd/payloads/base.usda",
    "simready_usd/payloads/Physics/physics.usda",
]


class _Scripted(BaseHTTPRequestHandler):
    server: _Fixture

    def do_GET(self):
        fix = self.server.fixture
        fix.calls.append(self.path)
        resp = fix.next_response()
        self.send_response(resp.status)
        if resp.retry_after is not None:
            self.send_header("Retry-After", str(resp.retry_after))
        body = resp.body
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def log_message(self, *args):
        pass


class _Response:
    def __init__(self, status, body=b"", retry_after=None):
        self.status = status
        self.body = body
        self.retry_after = retry_after


class _Fixture:
    def __init__(self, root, monkeypatch):
        self.responses = []
        paths.reset_root()
        monkeypatch.setenv("SIMREADY_HOME", str(root))
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Scripted)
        self._httpd.fixture = self
        self._httpd.calls = []
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        host, port = self._httpd.server_address
        self.endpoint = f"http://{host}:{port}"
        self.calls = self._httpd.calls
        monkeypatch.setenv("SIMREADY_HF_ENDPOINT", self.endpoint)

    def next_response(self):
        if self.responses:
            return self.responses.pop(0)
        return _Response(503, b"permanent failure")

    def close(self):
        self._httpd.shutdown()
        self._httpd.server_close()


@pytest.fixture
def retry_server(tmp_path, monkeypatch):
    srv = _Fixture(tmp_path, monkeypatch)
    yield srv
    srv.close()


def pkg_path(asset, rel):
    return f"/datasets/{DATASET}/resolve/main/{asset}/{rel}"


def _set(srv, responses):
    srv.responses = list(responses)
    srv.calls = []


def _packaging_body():
    import json

    return json.dumps(
        {
            "content_hash": {"sha256": "a" * 64},
            "package_id": "pkg",
            "license": "CC-BY-4.0",
        }
    ).encode()


def test_retry_then_success(retry_server, monkeypatch):
    pkg = _packaging_body()
    bom = b'{"format_version":"1.0","items":[]}'
    roots = b'{"format_version":"1.0","entries":[]}'
    base = b"custom double pxr:usd:physics_mass = 2.1654\n"
    _set(
        retry_server,
        [_Response(429, retry_after=0), _Response(503), _Response(200, pkg)]
        + [_Response(200, bom), _Response(200, roots), _Response(200, base), _Response(200, b"x")],
    )
    sleeps = []
    with mock.patch("simready.retry.sleep", lambda d: sleeps.append(d)):
        result = profile(ASSET)
    assert result["cache_state"] == "miss"
    assert result["profile"]["mass_kg"] == 2.1654
    # first file: 3 attempts (429, 503, 200); remaining four: 1 each = 7 calls
    pkg_path = f"/datasets/{DATASET}/resolve/main/{ASSET}/com.nvidia.simready.packaging.json"
    assert retry_server.calls.count(pkg_path) == 3
    assert len(retry_server.calls) == 7
    assert sleeps == [0.4, 1.2]


def test_permanent_503_within_cap(retry_server, monkeypatch):
    _set(retry_server, [_Response(503)] * 3)
    sleeps = []
    with mock.patch("simready.retry.sleep", lambda d: sleeps.append(d)):
        with pytest.raises(ProfileError) as exc:
            profile(ASSET)
    assert exc.value.code == "network_error"
    assert sleeps == [0.4, 1.2]  # two sleeps across three attempts


def test_404_not_retried(retry_server, monkeypatch):
    _set(retry_server, [_Response(404, b'{"error":"not found"}')])
    with pytest.raises(ProfileError) as exc:
        profile(ASSET)
    assert exc.value.code == "asset_not_found"
    assert retry_server.calls == [pkg_path(ASSET, "com.nvidia.simready.packaging.json")]


def test_stale_when_offline_with_warm_row(tmp_path, monkeypatch):
    import simready.store as store_mod

    paths.reset_root()
    monkeypatch.setenv("SIMREADY_HOME", str(tmp_path))
    monkeypatch.setenv("SIMREADY_HF_ENDPOINT", "http://127.0.0.1:1")
    conn = store_mod.connect()
    try:
        store_mod.upsert_profile(
            conn,
            {
                "asset_id": ASSET,
                "package_hash": "a" * 64,
                "package_id": "x",
                "license": "CC-BY-4.0",
                "mass_kg": 2.1654,
                "mass_measure": "ascii_payload",
                "fetched_at": "2026-10-01T00:00:00Z",
                "bytes_fetched": 100,
                "files_fetched": 5,
            },
        )
    finally:
        conn.close()

    old_ts = datetime.datetime(2026, 10, 1, tzinfo=datetime.UTC).timestamp()
    monkeypatch.setattr(clock, "now", lambda: old_ts + _TTL_SECONDS + 1000)

    def boom(url, max_bytes, timeout=None):
        raise FetchError(None, "socket down")

    monkeypatch.setattr(hf_client_mod, "get", boom)

    result = profile(ASSET)
    assert result["cache_state"] == "stale"
    assert result["profile"]["stale_age_s"] > 0
    assert result["profile"]["mass_kg"] == 2.1654


def test_cold_failure_offline(tmp_path, monkeypatch):
    paths.reset_root()
    monkeypatch.setenv("SIMREADY_HOME", str(tmp_path))
    monkeypatch.setenv("SIMREADY_HF_ENDPOINT", "http://127.0.0.1:1")

    def boom(url, max_bytes, timeout=None):
        raise FetchError(None, "socket down")

    monkeypatch.setattr(hf_client_mod, "get", boom)

    with pytest.raises(ProfileError) as exc:
        profile(ASSET)
    assert exc.value.code == "network_error"
