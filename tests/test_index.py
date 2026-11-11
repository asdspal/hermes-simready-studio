"""Asset index: paging from a recorded fixture, byte-determinism, abort-safe."""

from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError

import pytest

from simready import index as index_module

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "tree"
PAGE1 = (FIXTURES / "page1.json").read_bytes()
PAGE2 = (FIXTURES / "page2.json").read_bytes()


class _Handler(BaseHTTPRequestHandler):
    server: _Fixture

    def do_GET(self):
        if self.path.endswith("page2") or "cursor=" in self.path:
            body = PAGE2
            link = ""
        else:
            body = PAGE1
            link = f'<{self.server.endpoint}?cursor=next>; rel="next"'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        if link:
            self.send_header("Link", link)
        self.send_header("ETag", '"fixture-revision-1"')
        self.send_header("Date", "Wed, 11 Nov 2026 18:00:00 GMT")
        self.end_headers()
        self.wfile.write(body)
        self.server.calls.append(self.path)

    def log_message(self, *args):
        pass


class _Fixture:
    def __init__(self, monkeypatch):
        self.calls = []
        self.endpoint = None
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._httpd.calls = []
        self._httpd.endpoint = ""
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        host, port = self._httpd.server_address
        self.endpoint = f"http://{host}:{port}"
        self._httpd.endpoint = self.endpoint
        self.calls = self._httpd.calls  # same list the handler appends to
        monkeypatch.setenv("SIMREADY_HF_ENDPOINT", self.endpoint)
        os.environ["SIMREADY_HF_ENDPOINT"] = self.endpoint

    def close(self):
        self._httpd.shutdown()
        self._httpd.server_close()


@pytest.fixture
def tree_fixture(tmp_path, monkeypatch):
    import simready.paths as paths

    paths.reset_root()
    monkeypatch.setenv("SIMREADY_HOME", str(tmp_path))
    srv = _Fixture(monkeypatch)
    yield srv
    srv.close()


def test_follows_link_cursor(tree_fixture, tmp_path, monkeypatch):
    out = tmp_path / "index.json"
    import scripts.build_index as bi

    bi.build(tree_fixture.endpoint, limit=1000, out=str(out), dry_run=False)
    data = json.loads(out.read_text())
    assert data["count"] == 2000
    assert len(data["assets"]) == 2000
    # both pages were requested
    paths_requested = [c for c in tree_fixture.calls]
    assert any("cursor=" in c for c in paths_requested)
    assert all(a["category"] for a in data["assets"])
    assert data["assets"] == sorted(data["assets"], key=lambda a: a["id"])


def test_byte_determinism(tree_fixture, tmp_path, monkeypatch):
    import scripts.build_index as bi

    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    bi.build(tree_fixture.endpoint, limit=1000, out=str(a), dry_run=False)
    bi.build(tree_fixture.endpoint, limit=1000, out=str(b), dry_run=False)
    assert a.read_bytes() == b.read_bytes()


def test_partial_page_abort_without_touching(tree_fixture, tmp_path, monkeypatch):
    # Page 1 advertises a next page that errors: the build must abort and leave
    # any existing index file untouched (atomic tmp + replace).
    import scripts.build_index as bi

    out = tmp_path / "index.json"
    out.write_bytes(b'{"existing": true}')
    before = out.read_bytes()
    state = {"n": 0}

    class Partial(BaseHTTPRequestHandler):
        def do_GET(self):
            state["n"] += 1
            if state["n"] == 1:
                body = PAGE1
                link = f'<{self.server.endpoint}?cursor=next>; rel="next"'
                self.send_response(200)
                self.send_header("Link", link)
            else:
                body = b""
                self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Partial)
    httpd.endpoint = None
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        host, port = httpd.server_address
        endpoint = f"http://{host}:{port}"
        httpd.endpoint = endpoint
        monkeypatch.setenv("SIMREADY_HF_ENDPOINT", endpoint)
        os.environ["SIMREADY_HF_ENDPOINT"] = endpoint
        with pytest.raises(HTTPError):
            bi.build(endpoint, limit=1000, out=str(out), dry_run=False)
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert out.read_bytes() == before


def test_index_load_and_exists(tmp_path, monkeypatch):
    import simready.paths as paths

    paths.reset_root()
    monkeypatch.setenv("SIMREADY_HOME", str(tmp_path))
    data = {
        "source_revision": "fixture-revision-1",
        "retrieved_at": "2026-11-11T18:00:00Z",
        "count": 2,
        "assets": [
            {
                "id": "crate_yellow_a07",
                "category": "crate",
                "dataset_url": "https://huggingface.co/datasets/nvidia/simready-assets/tree/main/crate_yellow_a07",
            },
            {
                "id": "pallet_a01",
                "category": "pallet",
                "dataset_url": "https://huggingface.co/datasets/nvidia/simready-assets/tree/main/pallet_a01",
            },
        ],
    }
    index_path = tmp_path / "data" / "assets.json"
    index_path.parent.mkdir(parents=True)
    index_path.write_text(json.dumps(data))

    # point the index loader at this file
    idx = index_module.Index(str(index_path))
    assert idx.all_ids() == ["crate_yellow_a07", "pallet_a01"]
    assert idx.exists("crate_yellow_a07") is True
    assert idx.exists("nope_a01") is False
    res = idx.search("crate", limit=20)
    assert res["returned"] == 1
    assert res["assets"][0]["id"] == "crate_yellow_a07"
    res = idx.search("", limit=20)
    assert res["returned"] == 0
