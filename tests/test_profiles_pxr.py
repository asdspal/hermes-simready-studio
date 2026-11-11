"""Exact bbox via pxr, and the degraded path without it (R-015, R-016, R-018)."""

from __future__ import annotations

import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from simready import paths
from simready.profiles import ProfileError, profile

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "geometry"
DATASET = "nvidia/simready-assets"

GEOMETRY_ASSET = "bbox_asset_a01"
HASHBAD_ASSET = "bbox_asset_a01_hashbad"

# Measured from the self-contained root.usda fixture.
RECORDED_EXTENTS = (1.0, 1.0, 1.0)
RECORDED_MIN_Z = -0.5


class _Handler(BaseHTTPRequestHandler):
    server: _Fixture

    def do_GET(self):
        prefix = f"/datasets/{DATASET}/resolve/main/"
        if not self.path.startswith(prefix):
            self._respond(404, b'{"error":"not found"}')
            return
        rest = self.path[len(prefix) :]
        asset, _, rel = rest.partition("/")
        self.server.requested.append((asset, rel))
        body = self.server.files.get((asset, rel))
        if body is None:
            self._respond(404, b'{"error":"not found"}')
            return
        self._respond(200, body)

    def _respond(self, status, body):
        self.send_response(status)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def log_message(self, *args):
        pass


class _Fixture:
    def __init__(self, files, root, monkeypatch):
        self.files = files
        self.requested = []
        paths.reset_root()
        monkeypatch.setenv("SIMREADY_HOME", str(root))
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._httpd.files = files
        self._httpd.requested = []
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        host, port = self._httpd.server_address
        self.endpoint = f"http://{host}:{port}"
        self.requested = self._httpd.requested  # same list the handler appends to
        monkeypatch.setenv("SIMREADY_HF_ENDPOINT", self.endpoint)

    def close(self):
        self._httpd.shutdown()
        self._httpd.server_close()


def _load(rel):
    return (FIXTURES / rel).read_bytes()


def _fixture_files(asset):
    files = {}
    base = asset
    for rel in [
        "com.nvidia.simready.packaging.json",
        ".metadata/com.nvidia.simready.packaging.bom.json",
        ".metadata/com.nvidia.simready.root_usds.json",
        "simready_usd/payloads/base.usda",
        "simready_usd/payloads/Physics/physics.usda",
        "root.usda",
    ]:
        files[(asset, rel)] = _load(f"{base}/{rel}")
    return files


@pytest.fixture
def geom_server(tmp_path, monkeypatch):
    files = {}
    files.update(_fixture_files(GEOMETRY_ASSET))
    files.update(_fixture_files(HASHBAD_ASSET))
    srv = _Fixture(files, tmp_path, monkeypatch)
    yield srv
    srv.close()


def test_pxr_present_measures_bbox(geom_server):
    result = profile(GEOMETRY_ASSET, include_bbox=True)
    assert result["profile"]["bbox_source"] == "usd_core"
    bm = result["profile"]["bbox_m"]
    assert bm is not None
    assert abs(bm[0] - RECORDED_EXTENTS[0]) < 1e-4
    assert abs(bm[1] - RECORDED_EXTENTS[1]) < 1e-4
    assert abs(bm[2] - RECORDED_EXTENTS[2]) < 1e-4
    assert abs(result["profile"]["bbox_min_z"] - RECORDED_MIN_Z) < 1e-4
    assert result["profile"]["mass_kg"] is not None
    assert result["cache_state"] == "miss"
    # the root stage and packaging/BOM/roots were all fetched
    assert any(r == "root.usda" for _, r in geom_server.requested)


def test_degraded_without_pxr(geom_server, monkeypatch):
    monkeypatch.setitem(sys.modules, "pxr", None)
    result = profile(GEOMETRY_ASSET, include_bbox=True)
    assert result["profile"]["mass_kg"] is not None  # ASCII fields unchanged
    assert result["profile"]["bbox_m"] is None
    assert result["profile"]["bbox_source"] == "unavailable"
    assert result["profile"]["bbox_min_z"] is None


def test_hash_mismatch_leaves_no_file(geom_server, tmp_path, monkeypatch):
    with pytest.raises(ProfileError) as exc:
        profile(HASHBAD_ASSET, include_bbox=True)
    assert exc.value.code == "payload_hash_mismatch"
    assert "root.usda" in exc.value.message
    # nothing written under the geometry cache dir
    cache_dir = paths.root() / "usd" / HASHBAD_ASSET
    assert not cache_dir.exists() or not any(cache_dir.rglob("*"))
