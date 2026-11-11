"""Physics profile resolution (R-012…R-018, R-022, R-070, R-073).

Default path reads the five ASCII files — no ``pxr`` required (R-013).
``profile()`` resolves the cache first, fetches the five files on a miss,
parses the physics payload, upserts the row and refreshes the guard's mass
mirror (SD-08) before returning.
"""

from __future__ import annotations

import os
import time
from datetime import UTC, datetime

from simready import guard, hf_client, jsoncaps, limits, store
from simready.ascii_usd import count_joints, has_grasp, parse

_PACKAGE = "com.nvidia.simready.packaging.json"
_BOM = ".metadata/com.nvidia.simready.packaging.bom.json"
_ROOTS = ".metadata/com.nvidia.simready.root_usds.json"
_BASE = "simready_usd/payloads/base.usda"
_PHYSICS = "simready_usd/payloads/Physics/physics.usda"
PROFILE_PATHS = (_PACKAGE, _BOM, _ROOTS, _BASE, _PHYSICS)

_DATASET = "nvidia/simready-assets"


def _manifest_url(asset_id, path):
    endpoint = os.environ.get("SIMREADY_HF_ENDPOINT", "https://huggingface.co").rstrip("/")
    return f"{endpoint}/datasets/{_DATASET}/resolve/main/{asset_id}/{path}"


def _now():
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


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


def _row_to_profile(row, cache_state, bytes_fetched, files_fetched, elapsed_ms):
    return {
        "cache_state": cache_state,
        "bytes_fetched": bytes_fetched,
        "files_fetched": files_fetched,
        "elapsed_ms": elapsed_ms,
        "profile": {
            "mass_kg": row["mass_kg"],
            "mass_measure": row["mass_measure"],
            "com_m": None if row["com_x"] is None else [row["com_x"], row["com_y"], row["com_z"]],
            "bbox_m": None,
            "bbox_source": row["bbox_source"],
            "bbox_min_z": row["bbox_min_z"],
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
        },
    }


def profile(asset_id, include_bbox=False, refresh=False):
    start = time.perf_counter()
    conn = store.connect()
    try:
        if not refresh:
            cached = store.get_profile(conn, asset_id)
            if cached is not None:
                elapsed_ms = (time.perf_counter() - start) * 1000
                return _row_to_profile(
                    cached, "hit", cached["bytes_fetched"], cached["files_fetched"], elapsed_ms
                )

        bytes_fetched = 0
        bodies = {}
        for path in PROFILE_PATHS:
            res = hf_client.get(_manifest_url(asset_id, path), max_bytes=limits.JSON_MAX_BYTES)
            bodies[path] = res.bytes
            bytes_fetched += len(res.bytes)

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
            "bbox_x": None,
            "bbox_y": None,
            "bbox_z": None,
            "bbox_min_z": None,
            "bbox_source": "not_requested",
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
            "files_fetched": len(PROFILE_PATHS),
            "fetched_at": _now(),
        }
        store.upsert_profile(conn, row)
        if mass is not None:
            guard.MASS_MIRROR[asset_id] = mass
        elapsed_ms = (time.perf_counter() - start) * 1000
        return _row_to_profile(row, "miss", bytes_fetched, len(PROFILE_PATHS), elapsed_ms)
    finally:
        conn.close()
