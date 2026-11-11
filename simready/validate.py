"""Interpolation allowlist for USD text (R-081).

Every string interpolated into emitted ``.usda`` text is validated here rather
than escaped: quotes, newlines, ``@`` and ``</`` are rejected, and dataset URLs
must be ``https://`` on an allowlisted host.
"""

from __future__ import annotations

from urllib.parse import urlparse

_ALLOWED_HOSTS = {"huggingface.co", "*.hf.co"}

_FORBIDDEN = ('"', "\n", "@", "</")


def _host_allowed(host):
    if host in _ALLOWED_HOSTS:
        return True
    for pattern in _ALLOWED_HOSTS:
        if pattern.startswith("*.") and host.endswith(pattern[2:]):
            return True
    return False


def check_prim_name(value):
    if not isinstance(value, str) or not value:
        raise ValueError(f"prim name must be a non-empty string, got {value!r}")
    if any(c in value for c in _FORBIDDEN):
        raise ValueError(f"prim name contains a forbidden character: {value!r}")
    return value


def check_scene_name(value):
    return check_prim_name(value)


def check_dataset_url(value):
    if not isinstance(value, str) or not value:
        raise ValueError(f"dataset URL must be a non-empty string, got {value!r}")
    if any(c in value for c in _FORBIDDEN):
        raise ValueError(f"dataset URL contains a forbidden character: {value!r}")
    parsed = urlparse(value)
    if parsed.scheme != "https":
        raise ValueError(f"dataset URL must use https: {value!r}")
    if not _host_allowed(parsed.hostname or ""):
        raise ValueError(f"dataset URL host not allowlisted: {value!r}")
    return value
