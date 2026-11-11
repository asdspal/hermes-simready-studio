"""Physics profile resolution (R-012…R-018, R-022, R-070, R-073).

Default path reads the five ASCII files — no ``pxr`` required (R-013).
``profile()`` resolves the cache first, fetches the five files on a miss,
parses the physics payload, upserts the row and refreshes the guard's mass
mirror (SD-08) before returning. With ``include_bbox`` it additionally fetches
the root stage(s) from ``root_usds.json``, verifies each against the BOM
sha256, and measures the exact AABB through ``pxr`` (R-015). When ``pxr`` is
absent the ASCII fields are still returned with ``bbox_source="unavailable"``
(R-016).
"""

from __future__ import annotations

import hashlib
import os
import time
from datetime import UTC, datetime

from simready import clock, geometry, guard, hf_client, jsoncaps, limits, retry, store
from simready.ascii_usd import count_joints, has_grasp, parse
from simready.errors import ErrorCode
from simready.hf_client import FetchError

_PACKAGE = "com.nvidia.simready.packaging.json"
_BOM = ".metadata/com.nvidia.simready.packaging.bom.json"
_ROOTS = ".metadata/com.nvidia.simready.root_usds.json"
_BASE = "simready_usd/payloads/base.usda"
_PHYSICS = "simready_usd/payloads/Physics/physics.usda"
PROFILE_PATHS = (_PACKAGE, _BOM, _ROOTS, _BASE, _PHYSICS)

_DATASET = "nvidia/simready-assets"

_TTL_SECONDS = 30 * 24 * 3600

_SWEEPED = False


class ProfileError(Exception):
    """A profile resolution failure carrying an error code."""

    def __init__(self, code, message, asset_id=None):
        self.code = code
        self.message = message
        self.asset_id = asset_id
        super().__init__(message)


def _manifest_url(asset_id, path):
    endpoint = os.environ.get("SIMREADY_HF_ENDPOINT", "https://huggingface.co").rstrip("/")
    return f"{endpoint}/datasets/{_DATASET}/resolve/main/{asset_id}/{path}"


def _now():
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_ts(value):
    from datetime import datetime

    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def _empty(asset_id, package_hash):
    return {
        "asset_id": asset_id,
        "package_hash": package_hash,
        "package_id": None,
        "license": None,
        "mass_kg": None,
        "mass_measure": "none",
        "com_x": None,
        "com_y": None,
        "com_z": None,
        "bbox_x": None,
        "bbox_y": None,
        "bbox_z": None,
        "bbox_min_z": None,
        "bbox_source": "not_requested",
        "static_friction": None,
        "dynamic_friction": None,
        "restitution": None,
        "density": None,
        "joint_count": 0,
        "has_grasp": False,
        "bytes_fetched": 0,
        "files_fetched": 0,
        "fetched_at": _now(),
    }


def _row_to_profile(row, cache_state, bytes_fetched, files_fetched, elapsed_ms, stale_age_s=None):
    profile_block = {
        "mass_kg": row["mass_kg"],
        "mass_measure": row["mass_measure"],
        "com_m": None if row["com_x"] is None else [row["com_x"], row["com_y"], row["com_z"]],
        "bbox_m": None
        if row["bbox_x"] is None
        else [
            row["bbox_x"],
            row["bbox_y"],
            row["bbox_z"],
        ],
        "bbox_min_z": row["bbox_min_z"],
        "bbox_source": row["bbox_source"],
        "friction": {
            "static": row["static_friction"],
            "dynamic": row["dynamic_friction"],
        },
        "restitution": row["restitution"],
        "density": row["density"],
        "joint_count": row["joint_count"],
        "has_grasp": bool(row["has_grasp"]),
        "package_id": row["package_id"],
        "package_hash": row["package_hash"],
        "license": row["license"],
        "dataset_url": f"https://huggingface.co/datasets/{_DATASET}/tree/main/{row['asset_id']}",
        "fetched_at": row["fetched_at"],
    }
    if stale_age_s is not None:
        profile_block["stale_age_s"] = round(stale_age_s, 3)
    return {
        "cache_state": cache_state,
        "bytes_fetched": bytes_fetched,
        "files_fetched": files_fetched,
        "elapsed_ms": elapsed_ms,
        "profile": profile_block,
    }


def _parse_bom(bom_bytes):
    """Return {relative_path: sha256} for the usd entries in the BOM."""
    bom = jsoncaps.loads(
        bom_bytes,
        max_bytes=limits.JSON_MAX_BYTES,
        max_depth=limits.JSON_MAX_DEPTH,
        max_keys=limits.JSON_MAX_KEYS,
    )
    expected = {}
    for item in bom.get("items", []):
        rel = item.get("relative_path", "")
        if rel.lower().endswith((".usd", ".usda")):
            expected[rel] = item.get("hash", {}).get("sha256")
    return expected


def profile(asset_id, include_bbox=False, refresh=False):
    start = time.perf_counter()
    conn = store.connect()
    try:
        global _SWEEPED
        if not _SWEEPED:
            store.sweep(conn)
            _SWEEPED = True
        if not refresh:
            cached = store.get_profile(conn, asset_id)
            if cached is not None and clock.now() - _parse_ts(cached["fetched_at"]) < _TTL_SECONDS:
                elapsed_ms = (time.perf_counter() - start) * 1000
                return _row_to_profile(
                    cached, "hit", cached["bytes_fetched"], cached["files_fetched"], elapsed_ms
                )

        bytes_fetched = 0
        files_fetched = 0
        bodies = {}
        try:
            for path in PROFILE_PATHS:
                res = retry.with_retry(
                    lambda p=path: hf_client.get(
                        _manifest_url(asset_id, p), max_bytes=limits.JSON_MAX_BYTES
                    ),
                    attempts=3,
                    delays=(0.4, 1.2, 3.6),
                    cap=12.0,
                )
                bodies[path] = res.bytes
                bytes_fetched += len(res.bytes)
                files_fetched += 1
        except FetchError as exc:
            cached = store.get_profile(conn, asset_id)
            if cached is not None:
                elapsed_ms = (time.perf_counter() - start) * 1000
                return _row_to_profile(
                    cached,
                    "stale",
                    cached["bytes_fetched"],
                    cached["files_fetched"],
                    elapsed_ms,
                    stale_age_s=clock.now() - _parse_ts(cached["fetched_at"]),
                )
            if exc.status == 404:
                raise ProfileError(ErrorCode.asset_not_found, str(exc), asset_id=asset_id) from exc
            raise ProfileError(ErrorCode.network_error, str(exc), asset_id=asset_id) from exc

        packaging = jsoncaps.loads(
            bodies[_PACKAGE],
            max_bytes=limits.JSON_MAX_BYTES,
            max_depth=limits.JSON_MAX_DEPTH,
            max_keys=limits.JSON_MAX_KEYS,
        )
        package_hash = packaging["content_hash"]["sha256"]
        package_id = packaging["package_id"]
        license_ = packaging["license"]

        base_text = bodies[_BASE].decode("utf-8", "replace")
        physics_text = bodies[_PHYSICS].decode("utf-8", "replace")
        base_attrs = parse(base_text)
        physics_attrs = parse(physics_text)

        mass = base_attrs.get("mass_kg", physics_attrs.get("mass_kg"))
        com = base_attrs.get("com_m", physics_attrs.get("com_m"))

        bbox_source = "not_requested"
        bbox_x = bbox_y = bbox_z = bbox_min_z = None

        if include_bbox:
            expected_hashes = _parse_bom(bodies[_BOM])
            roots = jsoncaps.loads(
                bodies[_ROOTS],
                max_bytes=limits.JSON_MAX_BYTES,
                max_depth=limits.JSON_MAX_DEPTH,
                max_keys=limits.JSON_MAX_KEYS,
            )
            root_entries = roots.get("entries", [])
            geom_files = {}
            for entry in root_entries:
                res = retry.with_retry(
                    lambda e=entry: hf_client.get(
                        _manifest_url(asset_id, e), max_bytes=limits.GEOMETRY_MAX_BYTES
                    ),
                    attempts=3,
                    delays=(0.4, 1.2, 3.6),
                    cap=12.0,
                )
                geom_files[entry] = res.bytes
                bytes_fetched += len(res.bytes)
                files_fetched += 1
                expected = expected_hashes.get(entry)
                if expected is not None:
                    actual = hashlib.sha256(res.bytes).hexdigest()
                    if actual != expected:
                        raise ProfileError(
                            ErrorCode.payload_hash_mismatch,
                            f"geometry hash mismatch for {entry}",
                            asset_id=asset_id,
                        )
            try:
                b = geometry.bbox(asset_id, geom_files, root_rel_path=root_entries[0])
                bbox_x, bbox_y, bbox_z = b["x"], b["y"], b["z"]
                bbox_min_z = b["min_z"]
                bbox_source = "usd_core"
            except ImportError:
                bbox_source = "unavailable"
            except ProfileError:
                raise
            except Exception:
                bbox_source = "unavailable"

        row = {
            "asset_id": asset_id,
            "package_hash": package_hash,
            "package_id": package_id,
            "license": license_,
            "mass_kg": mass,
            "mass_measure": "ascii_payload" if mass is not None else "none",
            "com_x": com[0] if com else None,
            "com_y": com[1] if com else None,
            "com_z": com[2] if com else None,
            "bbox_x": bbox_x,
            "bbox_y": bbox_y,
            "bbox_z": bbox_z,
            "bbox_min_z": bbox_min_z,
            "bbox_source": bbox_source,
            "static_friction": physics_attrs.get(
                "static_friction", base_attrs.get("static_friction")
            ),
            "dynamic_friction": physics_attrs.get(
                "dynamic_friction", base_attrs.get("dynamic_friction")
            ),
            "restitution": physics_attrs.get("restitution", base_attrs.get("restitution")),
            "density": physics_attrs.get("density", base_attrs.get("density")),
            "joint_count": count_joints(base_text) + count_joints(physics_text),
            "has_grasp": 1 if (has_grasp(base_text) or has_grasp(physics_text)) else 0,
            "bytes_fetched": bytes_fetched,
            "files_fetched": files_fetched,
            "fetched_at": _now(),
        }
        store.upsert_profile(conn, row)
        if mass is not None:
            guard.MASS_MIRROR[asset_id] = mass
        elapsed_ms = (time.perf_counter() - start) * 1000
        return _row_to_profile(row, "miss", bytes_fetched, files_fetched, elapsed_ms)
    except ProfileError:
        raise
    finally:
        conn.close()
