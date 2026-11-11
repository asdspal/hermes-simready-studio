"""Capped HTTPS client with a redirect allowlist (R-078, R-082, R-083).

Only ``huggingface.co`` (and its ``*.hf.co`` family) may be contacted, and every
redirect hop is checked against that allowlist. Bodies are read in chunks and
aborted at ``max_bytes`` *before* any parse, so an oversized body can never be
parsed or buffered in full.
"""

from __future__ import annotations

import email.utils
import os
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from simready import limits

_DEFAULT_ENDPOINT = "https://huggingface.co"


class HostNotAllowed(Exception):
    """A redirect (or initial URL) targets a host outside the allowlist."""

    def __init__(self, host):
        self.host = host
        super().__init__(f"host_not_allowed: {host}")


class PayloadCapExceeded(Exception):
    """A response body exceeded ``max_bytes`` before parsing completed."""

    def __init__(self, observed, cap):
        self.observed = observed
        self.cap = cap
        super().__init__(f"payload_cap_exceeded: bytes ({observed} > {cap})")


class FetchError(Exception):
    """A fetch failed; carries the HTTP status (None for non-HTTP failures)."""

    def __init__(self, status, message, retry_after=None):
        self.status = status
        self.retry_after = retry_after
        super().__init__(message)


def _parse_retry_after(headers):
    value = headers.get("Retry-After")
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        try:
            stamp = email.utils.parsedate_to_datetime(value).timestamp()
            return max(0, int(stamp - time.time()))
        except Exception:
            return None


def _endpoint():
    return os.environ.get("SIMREADY_HF_ENDPOINT", _DEFAULT_ENDPOINT)


def allowed_hosts(endpoint=None):
    """Hosts the client may contact: endpoint host, huggingface.co, *.hf.co."""
    endpoint = endpoint or _endpoint()
    host = urlparse(endpoint).hostname or _DEFAULT_ENDPOINT.split("//")[1]
    return {host, "huggingface.co", "*.hf.co"}


def _host_allowed(host, allowed):
    if host in allowed:
        return True
    for pattern in allowed:
        if pattern.startswith("*.") and host.endswith(pattern[2:]):
            return True
    return False


class _RedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed, max_redirects=20):
        self._allowed = allowed
        self._remaining = max_redirects

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self._remaining -= 1
        if self._remaining < 0:
            return None  # stop following; urllib returns the last response
        host = urlparse(newurl).hostname
        if not _host_allowed(host, self._allowed):
            raise HostNotAllowed(host)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def get(url, max_bytes, timeout=None):
    """GET ``url``; follow only allow-listed redirects; cap the body at ``max_bytes``.

    Returns a record with ``.bytes`` (the body) and ``.final_url`` (the URL after
    redirects). Raises :class:`HostNotAllowed` for a disallowed hop and
    :class:`PayloadCapExceeded` when the body exceeds the cap mid-read.
    """
    timeout = timeout if timeout is not None else limits.FETCH_TIMEOUT_S
    initial_host = urlparse(url).hostname
    if not _host_allowed(initial_host, allowed_hosts()):
        raise HostNotAllowed(initial_host)

    handler = _RedirectHandler(allowed_hosts())
    opener = urllib.request.build_opener(handler)
    headers = {"User-Agent": "hermes-simready-studio"}
    request = urllib.request.Request(url, method="GET", headers=headers)
    try:
        with opener.open(request, timeout=timeout) as response:
            final_url = response.geturl()
            chunks = []
            total = 0
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise PayloadCapExceeded(total, max_bytes)
                chunks.append(chunk)
    except PayloadCapExceeded:
        raise
    except HostNotAllowed:
        raise
    except urllib.error.HTTPError as exc:  # transient or permanent HTTP failure
        retry_after = _parse_retry_after(exc.headers)
        raise FetchError(exc.code, f"HTTP {exc.code}", retry_after=retry_after) from exc
    except Exception as exc:  # network failures surface as a named network error
        raise FetchError(None, f"network_error: {exc}") from exc

    body = b"".join(chunks)
    return _FetchResult(body, final_url)


class _FetchResult:
    __slots__ = ("bytes", "final_url")

    def __init__(self, data, final_url):
        self.bytes = data
        self.final_url = final_url

    def __repr__(self):
        return f"_FetchResult(bytes={len(self.bytes)}B, final_url={self.final_url!r})"
