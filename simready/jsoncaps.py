"""Remote JSON parsing behind byte, depth and key caps (R-082, SD-06).

Every remote JSON document is read chunk by chunk and aborted at ``max_bytes``
*before* parsing, parsed with a ``parse_constant`` that rejects ``NaN`` /
``Infinity``, then walked iteratively to enforce a depth limit and a per-
container key ceiling. Every cap raises :class:`PayloadCapExceeded` naming the
axis that fired.
"""

from __future__ import annotations

import json


class PayloadCapExceeded(Exception):
    """A remote document exceeded one of the parse caps."""

    def __init__(self, cap, detail, observed=None):
        self.cap = cap  # "bytes" | "depth" | "keys" | "constant"
        self.detail = detail
        self.observed = observed
        super().__init__(f"payload_cap_exceeded: {cap} ({detail})")


def _reject_constant(value):
    raise PayloadCapExceeded("constant", f"{value} is not allowed in JSON")


def loads(data: bytes, *, max_bytes, max_depth, max_keys):
    """Read ``data`` under the byte cap, parse, then enforce depth/keys."""
    total = 0
    chunks = []
    for i in range(0, len(data), 65536):
        chunk = data[i : i + 65536]
        total += len(chunk)
        if total > max_bytes:
            raise PayloadCapExceeded("bytes", "body exceeds the per-document cap", observed=total)
        chunks.append(chunk)

    obj = json.loads(b"".join(chunks).decode("utf-8"), parse_constant=_reject_constant)
    _walk(obj, max_depth=max_depth, max_keys=max_keys)
    return obj


def _walk(obj, max_depth, max_keys):
    stack = [(obj, 1)]
    while stack:
        current, depth = stack.pop()
        if depth > max_depth:
            raise PayloadCapExceeded(
                "depth", f"nesting exceeds the {max_depth}-level limit", observed=depth
            )
        if isinstance(current, dict):
            if len(current) > max_keys:
                raise PayloadCapExceeded(
                    "keys", f"object exceeds the {max_keys}-key ceiling", observed=len(current)
                )
            for value in current.values():
                stack.append((value, depth + 1))
        elif isinstance(current, list):
            if len(current) > max_keys:
                raise PayloadCapExceeded(
                    "keys", f"array exceeds the {max_keys}-item ceiling", observed=len(current)
                )
            for value in current:
                stack.append((value, depth + 1))
