"""Five-file ASCII profile (R-012, R-013, R-014, R-022)."""

from __future__ import annotations

import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from simready import paths
from simready.profiles import profile

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "hf"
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
            self._respond(404, b'{"error":"not found"}')
            return
        rest = self.path[len(prefix) :]
        parts = rest.split("/", 1)
        asset = parts[0]
        rel = parts[1] if len(parts) > 1 else ""
        self.server.requested.append((asset, rel))
        body = self.server.files.get((asset, rel))
        if body is None:
            self._respond(404, b'{"error":"not found"}')
            return
        self._respond(200, body)

    def _respond(self, status, body):
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def log_message(self, *args):
        pass


class _Fixture:
    def __init__(self, files, root):
        self.files = files
        self.requested = []
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._httpd.files = files
        self._httpd.requested = []
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        host, port = self._httpd.server_address
        self.endpoint = f"http://{host}:{port}"
        os.environ["SIMREADY_HF_ENDPOINT"] = self.endpoint
        os.environ["SIMREADY_HOME"] = str(root)

    def close(self):
        self._httpd.shutdown()
        self._httpd.server_close()


@pytest.fixture
def hf_fixture(tmp_path, monkeypatch):
    paths.reset_root()
    files = {}
    for rel in PROFILE_PATHS:
        files[(ASSET, rel)] = (FIXTURES / ASSET / rel).read_bytes()
    physics_no_mass = files[(ASSET, "simready_usd/payloads/Physics/physics.usda")].replace(
        b"custom double pxr:usd:physics_mass = 2.1654441271170835\n", b""
    )
    base_no_mass = files[(ASSET, "simready_usd/payloads/base.usda")].replace(
        b"custom double pxr:usd:physics_mass = 2.1654441271170835\n", b""
    )
    synthetic = "synthetic_no_mass_a01"
    files[(synthetic, "com.nvidia.simready.packaging.json")] = files[
        (ASSET, "com.nvidia.simready.packaging.json")
    ]
    files[(synthetic, "simready_usd/payloads/base.usda")] = base_no_mass
    files[(synthetic, ".metadata/com.nvidia.simready.packaging.bom.json")] = files[
        (ASSET, ".metadata/com.nvidia.simready.packaging.bom.json")
    ]
    files[(synthetic, ".metadata/com.nvidia.simready.root_usds.json")] = files[
        (ASSET, ".metadata/com.nvidia.simready.root_usds.json")
    ]
    files[(synthetic, "simready_usd/payloads/Physics/physics.usda")] = physics_no_mass
    srv = _Fixture(files, tmp_path)
    monkeypatch.setenv("SIMREADY_HF_ENDPOINT", srv.endpoint)
    monkeypatch.setenv("SIMREADY_HOME", str(tmp_path))
    yield {"srv": srv, "synthetic": synthetic}
    srv.close()


def test_five_file_profile(hf_fixture):
    srv = hf_fixture["srv"]
    result = profile(ASSET)
    assert result["files_fetched"] == 5
    assert result["bytes_fetched"] == 21_108
    assert sorted(srv._httpd.requested) == sorted((ASSET, p) for p in PROFILE_PATHS)
    prof = result["profile"]
    assert round(prof["mass_kg"], 4) == 2.1654
    assert prof["mass_measure"] == "ascii_payload"
    assert len(prof["package_hash"]) == 64
    assert prof["package_hash"].islower()
    assert prof["license"] == "CC-BY-4.0"
    assert prof["mass_measure"] in {"ascii_payload", "usd_core", "none"}
    assert result["cache_state"] == "miss"
    # friction/density/restitution from physics.usda
    assert prof["friction"]["static"] == 0.4
    assert prof["friction"]["dynamic"] == 0.4
    assert prof["restitution"] == 0.4
    assert prof["density"] == 950
    assert prof["joint_count"] == 0
    assert prof["has_grasp"] is True


def test_mass_absent_yields_none(hf_fixture):
    synthetic = hf_fixture["synthetic"]
    result = profile(synthetic)
    assert result["profile"]["mass_kg"] is None
    assert result["profile"]["mass_measure"] == "none"
    assert result["cache_state"] == "miss"
