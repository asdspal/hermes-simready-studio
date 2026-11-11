"""Capped HTTPS client: same-origin redirect followed, cross-host refused,
body cap enforced before any parse. No test touches the internet."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from simready import limits
from simready.hf_client import HostNotAllowed, PayloadCapExceeded, allowed_hosts, get


class _TwoPath(BaseHTTPRequestHandler):
    def do_GET(self):
        if not self.server.location:
            # no redirect configured: serve the body on any path
            self.send_response(200)
            self.send_header("Content-Length", str(len(self.server.body)))
            self.end_headers()
            self.wfile.write(self.server.body)
        elif self.path == "/second":
            self.send_response(200)
            self.send_header("Content-Length", str(len(self.server.body)))
            self.end_headers()
            self.wfile.write(self.server.body)
        else:
            self.send_response(307)
            self.send_header("Location", self.server.location)
            self.send_header("Content-Length", "0")
            self.end_headers()
        self.server.calls += 1

    def log_message(self, *args):
        pass


def _two_path_server(location, body):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _TwoPath)
    httpd.location = location
    httpd.body = body
    httpd.calls = 0
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def _endpoint_for(httpd):
    host, port = httpd.server_address
    return f"http://{host}:{port}"


def test_follows_same_host_redirect(monkeypatch):
    body = b"manifest-body"
    httpd = _two_path_server("", body)
    try:
        monkeypatch.setenv("SIMREADY_HF_ENDPOINT", _endpoint_for(httpd))
        httpd.location = f"{_endpoint_for(httpd)}/second"
        url = f"{_endpoint_for(httpd)}/first"
        res = get(url, max_bytes=limits.JSON_MAX_BYTES)
        assert res.bytes == body
        assert res.final_url == f"{_endpoint_for(httpd)}/second"
        assert httpd.calls == 2
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_refuses_cross_host_redirect(monkeypatch):
    body = b"ignore"
    httpd = _two_path_server("http://evil.example/nope", body)
    try:
        monkeypatch.setenv("SIMREADY_HF_ENDPOINT", _endpoint_for(httpd))
        url = f"{_endpoint_for(httpd)}/first"
        with pytest.raises(HostNotAllowed) as exc:
            get(url, max_bytes=limits.JSON_MAX_BYTES)
        assert exc.value.host == "evil.example"
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_body_over_cap_refused(monkeypatch):
    oversize = b"x" * (limits.JSON_MAX_BYTES + 1)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _TwoPath)
    httpd.location = ""
    httpd.body = oversize
    httpd.calls = 0
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        monkeypatch.setenv("SIMREADY_HF_ENDPOINT", _endpoint_for(httpd))
        url = f"{_endpoint_for(httpd)}/first"
        with pytest.raises(PayloadCapExceeded):
            get(url, max_bytes=limits.JSON_MAX_BYTES)
        # get never parses JSON, so the cap fires before any parse.
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_allowed_hosts_families():
    hosts = allowed_hosts()
    assert "huggingface.co" in hosts
    assert any(p.startswith("*.") for p in hosts)


def test_exact_size_body_ok(monkeypatch):
    body = b"y" * limits.JSON_MAX_BYTES
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _TwoPath)
    httpd.location = ""
    httpd.body = body
    httpd.calls = 0
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        monkeypatch.setenv("SIMREADY_HF_ENDPOINT", _endpoint_for(httpd))
        url = f"{_endpoint_for(httpd)}/first"
        res = get(url, max_bytes=limits.JSON_MAX_BYTES)
        assert res.bytes == body
    finally:
        httpd.shutdown()
        httpd.server_close()
