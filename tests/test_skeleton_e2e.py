"""Walking skeleton: compose writes .usda + latest_scene.json, pxr round trip."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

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


def test_compose_writes_scene_and_usda(tmp_path, monkeypatch):
    httpd = _start_server(tmp_path, monkeypatch)
    try:
        result = compose(["crate_yellow_a07"], "pallet_a01", scene_name="workcell_01")
        assert result["success"] is True
        scene = result["scene"]
        assert scene["status"] == "unverified"
        assert scene["placements"][0]["asset_id"] == "pallet_a01"
        assert scene["placements"][0]["bbox"] is None
        crate = next(p for p in scene["placements"] if p["asset_id"] == "crate_yellow_a07")
        assert crate["bbox"] is None
        usda_path = Path(scene["usda_path"])
        assert usda_path.exists()
        latest = paths.root() / "latest_scene.json"
        assert latest.exists()
        body = json.loads(latest.read_text())
        assert body["state"] == "ready"

        from pxr import Usd, UsdGeom

        stage = Usd.Stage.Open(str(usda_path))
        assert UsdGeom.GetStageMetersPerUnit(stage) == 1.0
        assert UsdGeom.GetStageUpAxis(stage) == "Z"
        assert stage.GetDefaultPrim().GetName() == "workcell_01"
        names = [c.GetName() for c in stage.GetDefaultPrim().GetChildren()]
        assert "pallet_a01" in names
        assert "crate_yellow_a07" in names
    finally:
        httpd.shutdown()
        httpd.server_close()
