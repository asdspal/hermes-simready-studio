"""Loopback fixture server for the Hugging-Face client tests.

Binds to 127.0.0.1 on an ephemeral port, so no test opens an external socket.
``SIMREADY_HF_ENDPOINT`` is pointed at the server for the duration of the test.
"""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        fixture = self.server.fixture
        fixture.call_count += 1
        body = fixture.body
        if isinstance(body, str):
            body = body.encode()
        self.send_response(fixture.status)
        if fixture.location is not None:
            self.send_header("Location", fixture.location)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def log_message(self, *args):
        pass


class FixtureServer:
    def __init__(self):
        self.status = 200
        self.body = b""
        self.location = None
        self.call_count = 0
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._httpd.fixture = self
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    @property
    def url(self):
        host, port = self._httpd.server_address
        return f"http://{host}:{port}"

    def set(self, status=200, body=b"", location=None):
        self.status = status
        self.body = body
        self.location = location
        self.call_count = 0

    def close(self):
        self._httpd.shutdown()
        self._httpd.server_close()


@pytest.fixture
def fixture_server(monkeypatch):
    srv = FixtureServer()
    monkeypatch.setenv("SIMREADY_HF_ENDPOINT", srv.url)
    yield srv
    srv.close()
