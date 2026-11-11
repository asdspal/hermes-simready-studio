"""Route contract: empty then ready through the real APIRouter (R-063, R-064)."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from dashboard.plugin_api import router
from simready import paths
from simready.compose import compose

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "hf"
DATASET = "nvidia/simready-assets"
PROFILE_RELS = [
    "com.nvidia.simready.packaging.json",
    ".metadata/com.nvidia.simready.packaging.bom.json",
    ".metadata/com.nvidia.simready.root_usds.json",
    "simready_usd/payloads/base.usda",
    "simready_usd/payloads/Physics/physics.usda",
]


def _start_server(tmp_path, monkeypatch):
    paths.reset_root()
    files = {}
    for asset in ("crate_yellow_a07", "pallet_a01"):
        for rel in PROFILE_RELS:
            files[(asset, rel)] = (FIXTURES / asset / rel).read_bytes()

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            prefix = f"/datasets/{DATASET}/resolve/main/"
            if not self.path.startswith(prefix):
                self.send_response(404)
                self.end_headers()
                return
            asset, _, rel = self.path[len(prefix) :].partition("/")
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

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
    httpd.files = files
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    host, port = httpd.server_address
    endpoint = f"http://{host}:{port}"
    monkeypatch.setenv("SIMREADY_HF_ENDPOINT", endpoint)
    monkeypatch.setenv("SIMREADY_HOME", str(tmp_path))
    return httpd


def test_route_empty_then_ready(tmp_path, monkeypatch):
    httpd = _start_server(tmp_path, monkeypatch)
    try:
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)
        r = client.get("/scene/latest")
        assert r.status_code == 200
        assert r.json()["state"] == "empty"

        compose(["crate_yellow_a07"], "pallet_a01", scene_name="workcell_01")

        r = client.get("/scene/latest")
        assert r.status_code == 200
        body = r.json()
        assert body["state"] == "ready"
        assert body["scene"]["status"] == "unverified"
        assert body["scene"]["placements"][0]["bbox"] is None
    finally:
        httpd.shutdown()
        httpd.server_close()
