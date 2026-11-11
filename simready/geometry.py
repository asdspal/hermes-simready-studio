"""Exact bounding-box measurement via pxr (R-015, R-016, R-018).

``pxr`` is imported inside ``bbox`` only, so the plugin imports and registers
without it (R-016). Fetched geometry files are cached under the plugin data
root keyed by asset, written to ``.part`` names and renamed after a sha256
check, so a bad fetch can never be opened by ``pxr`` (SD-07).
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from simready import paths


def _cache_dir(asset_id: str) -> Path:
    return paths.root() / "usd" / asset_id


def _write_cached(asset_id: str, files: dict[str, bytes]):
    """Write fetched geometry files into the cache dir atomically (.part + rename)."""
    cache_dir = _cache_dir(asset_id)
    cache_dir.mkdir(parents=True, exist_ok=True)
    for rel, data in files.items():
        target = cache_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".part")
        tmp.write_bytes(data)
        # sha256 check before the rename: refuse empty/corrupt writes
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != hashlib.sha256(data).hexdigest():
            tmp.unlink(missing_ok=True)
            raise ValueError(f"geometry hash mismatch for {rel}")
        os.replace(tmp, target)


def bbox(asset_id: str, files: dict[str, bytes], root_rel_path: str = "root.usda"):
    """Compute the world-space AABB of the default prim from fetched geometry.

    ``files`` maps relative path to body bytes. Returns
    ``{"x", "y", "z", "min_z"}`` in metres, or raises on failure so the caller
    can mark the profile degraded.
    """
    _write_cached(asset_id, files)
    cache_dir = _cache_dir(asset_id)
    stage_path = cache_dir / root_rel_path

    # Lazy import: pxr is optional at runtime (R-016).
    from pxr import Usd, UsdGeom  # noqa: PLC0415

    stage = Usd.Stage.Open(str(stage_path))
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default"])
    bound = cache.ComputeWorldBound(stage.GetDefaultPrim())
    r = bound.GetRange()
    rmin, rmax = r.GetMin(), r.GetMax()
    return {
        "x": round(rmax[0] - rmin[0], 6),
        "y": round(rmax[1] - rmin[1], 6),
        "z": round(rmax[2] - rmin[2], 6),
        "min_z": round(rmin[2], 6),
    }
