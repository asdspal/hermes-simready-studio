"""Compose orchestration: idempotency, budgets, write order (R-037, R-071, R-076)."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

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


def test_idempotent_scene_id(tmp_path, monkeypatch):
    httpd = _start_server(tmp_path, monkeypatch)
    try:
        r1 = compose(["crate_yellow_a07"], "pallet_a01", scene_name="workcell_01")
        r2 = compose(["crate_yellow_a07"], "pallet_a01", scene_name="workcell_01")
        assert r1["scene"]["scene_id"] == r2["scene"]["scene_id"]
        assert r1["scene"]["usda_path"] == r2["scene"]["usda_path"]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_different_name_different_id(tmp_path, monkeypatch):
    httpd = _start_server(tmp_path, monkeypatch)
    try:
        r1 = compose(["crate_yellow_a07"], "pallet_a01", scene_name="wc_one")
        r2 = compose(["crate_yellow_a07"], "pallet_a01", scene_name="wc_two")
        assert r1["scene"]["scene_id"] != r2["scene"]["scene_id"]
    finally:
        httpd.shutdown()
        httpd.server_close()
