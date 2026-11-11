"""Remote JSON caps and BOM path validation (R-080, R-082)."""

from __future__ import annotations

from pathlib import Path

import pytest

from simready import limits, paths
from simready.jsoncaps import PayloadCapExceeded, loads

BOM_BAD = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "bom_bad"


def _deep(depth):
    obj = {}
    cur = obj
    for _ in range(depth):
        cur["x"] = {}
        cur = cur["x"]
    return obj


def test_body_over_cap_refused_before_parse():
    oversize = b"x" * (limits.JSON_MAX_BYTES + 1)
    with pytest.raises(PayloadCapExceeded) as exc:
        loads(oversize, max_bytes=limits.JSON_MAX_BYTES, max_depth=32, max_keys=10_000)
    assert exc.value.cap == "bytes"


def test_depth_cap_refused():
    deep = _deep(200)
    import json

    body = json.dumps(deep).encode()
    with pytest.raises(PayloadCapExceeded) as exc:
        loads(body, max_bytes=limits.JSON_MAX_BYTES, max_depth=32, max_keys=10_000)
    assert exc.value.cap == "depth"


def test_nan_refused():
    body = b'{"value": NaN}'
    with pytest.raises(PayloadCapExceeded):
        loads(body, max_bytes=limits.JSON_MAX_BYTES, max_depth=32, max_keys=10_000)


def test_exact_cap_ok():
    body = b'{"ok": true}'
    assert loads(body, max_bytes=len(body), max_depth=32, max_keys=10_000) == {"ok": True}


@pytest.fixture
def asset_root(tmp_path, monkeypatch):
    paths.reset_root()
    monkeypatch.setenv("SIMREADY_HOME", str(tmp_path))
    root = paths.root() / "usd" / "crate_yellow_a07" / "abc123"
    root.mkdir(parents=True)
    return root


@pytest.mark.parametrize("rel", ["../../etc/passwd", "/etc/passwd", "a\x00b"])
def test_bad_bom_rows_rejected(asset_root, rel):
    with pytest.raises(paths.PathRejected) as exc:
        paths.validate_remote(rel, asset_root)
    assert exc.value.code == "path_rejected"
    assert exc.value.reason


def test_valid_bom_row_resolves_under_root(asset_root):
    rel = "simready_usd/payloads/base.usda"
    resolved = paths.validate_remote(rel, asset_root)
    assert resolved.is_relative_to(asset_root)
    assert resolved == asset_root / rel
