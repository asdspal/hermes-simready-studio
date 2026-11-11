"""Physics transfer onto a user mesh (R-050, R-051, R-052).

Copies measured physics from a reference SimReady asset onto a user-supplied
mesh and emits a candidate packaging manifest. Never makes certification
claims (provenance is always ``calibrated from <asset_id>``).
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from simready import envelope, errors, paths, store

_DATASET = "nvidia/simready-assets"
_ALLOWED_MESH_EXT = {".glb", ".gltf", ".obj", ".usda"}


def _dataset_url(asset_id):
    return f"https://huggingface.co/datasets/{_DATASET}/tree/main/{asset_id}"


def _now():
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate_id(value, what):
    if not paths._NAME_ALLOW.match(value or ""):
        return envelope.fail(errors.ErrorCode.bad_argument, f"invalid {what}: {value!r}")
    return None


def upgrade(mesh_path, reference_asset_id, output_path=None):
    err = _validate_id(mesh_path, "mesh_path")
    if err:
        return err
    err = _validate_id(reference_asset_id, "reference_asset_id")
    if err:
        return err
    if not any(mesh_path.lower().endswith(ext) for ext in _ALLOWED_MESH_EXT):
        return envelope.fail(
            errors.ErrorCode.bad_argument,
            f"mesh_path must be one of {sorted(_ALLOWED_MESH_EXT)}",
        )
    if output_path is not None:
        err = _validate_id(output_path, "output_path")
        if err:
            return err

    conn = store.connect()
    try:
        ref = conn.execute(
            "SELECT * FROM asset_profile WHERE asset_id=? ORDER BY fetched_at DESC LIMIT 1",
            (reference_asset_id,),
        ).fetchone()
        if ref is None:
            return envelope.fail(
                errors.ErrorCode.unknown_asset,
                f"no measured profile for reference {reference_asset_id}",
            )
        cols = [d[0] for d in conn.execute("SELECT * FROM asset_profile LIMIT 0").description]
        ref = dict(zip(cols, ref, strict=False))
    finally:
        conn.close()

    mesh_stem = Path(mesh_path).stem
    out_name = output_path or f"{mesh_stem}.simready.usda"
    out_usda = str(paths.resolve_under("scenes", out_name))
    out_manifest = str(
        paths.resolve_under("scenes", f"{Path(out_name).stem}.simready.packaging.json")
    )

    physics = {
        "mass_kg": ref["mass_kg"],
        "density": ref["density"],
        "static_friction": ref["static_friction"],
        "dynamic_friction": ref["dynamic_friction"],
        "restitution": ref["restitution"],
    }

    usda_text = (
        "#usda 1.0\n"
        '(\n    metersPerUnit = 1\n    upAxis = "Z"\n)\n'
        f'def Xform "{mesh_stem}"\n'
        "    (\n"
        f"        prepend references = @{_dataset_url(reference_asset_id)}@\n"
        "    )\n    {\n    }\n"
    )

    manifest = {
        "candidate": True,
        "format_version": "1.0",
        "package_id": f"candidate.{mesh_stem}",
        "license": ref["license"],
        "reference_asset_id": reference_asset_id,
        "reference_package_hash": ref["package_hash"],
        "physics": physics,
        "metadata": [
            {"output": out_name, "sha256": hashlib.sha256(usda_text.encode()).hexdigest()},
        ],
        "provenance": f"calibrated from {reference_asset_id}",
    }

    Path(out_usda).parent.mkdir(parents=True, exist_ok=True)
    Path(out_usda).write_text(usda_text)
    Path(out_manifest).parent.mkdir(parents=True, exist_ok=True)
    Path(out_manifest).write_text(json.dumps(manifest, indent=2) + "\n")

    return envelope.ok(
        success=True,
        degraded=False,
        provenance=f"calibrated from {reference_asset_id}",
        physics=physics,
        outputs={"usda": out_usda, "manifest": out_manifest},
        warnings=[],
    )
