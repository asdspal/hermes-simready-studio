"""Scene composition (R-030…R-037, R-071).

M0 skeleton: resolve member + support profiles, place in one cell, emit
``.usda`` + attribution CSV, then write ``latest_scene.json`` last (SD-02).
M2 replaces the placement body with the measured solver.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path

from simready import envelope, errors, guard, paths, store
from simready.layout import com_footprint, place
from simready.profiles import profile
from simready.usda import round_trip, write_attribution, write_scene


def _now():
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _canonical(asset_ids, support_asset_id, scene_name):
    payload = {
        "asset_ids": sorted(asset_ids),
        "support_asset_id": support_asset_id,
        "scene_name": scene_name,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _verdict(scene, payload_limit_kg, grasp_target_asset_id, grasp_target_mass_kg=None):
    """Payload verdict against the declared limit (R-034).

    Never invents a rating: returns ``not_declared`` when no limit is declared
    or the target mass is unknown.
    """
    if payload_limit_kg is None:
        return "not_declared"
    mass = grasp_target_mass_kg
    if mass is None and grasp_target_asset_id is not None:
        mass = guard.MASS_MIRROR.get(grasp_target_asset_id)
        if mass is None:
            for p in scene["placements"]:
                if p["asset_id"] == grasp_target_asset_id:
                    mass = p["mass_kg"]
                    break
    if mass is None:
        return "not_declared"
    return "exceeded" if mass > payload_limit_kg else "ok"


def _load_scene(conn, scene_id):
    row = conn.execute("SELECT * FROM scene WHERE scene_id=?", (scene_id,)).fetchone()
    if row is None:
        return None
    cols = [
        d[0] for d in conn.execute("SELECT * FROM scene WHERE scene_id=?", (scene_id,)).description
    ]
    scene = dict(zip(cols, row, strict=False))
    placements = [
        dict(
            zip(
                [
                    d[0]
                    for d in conn.execute(
                        "SELECT * FROM scene_placement WHERE scene_id=? ORDER BY prim_name",
                        (scene_id,),
                    ).description
                ],
                r,
                strict=False,
            )
        )
        for r in conn.execute(
            "SELECT * FROM scene_placement WHERE scene_id=? ORDER BY prim_name",
            (scene_id,),
        ).fetchall()
    ]
    scene["placements"] = placements
    scene["collisions"] = []
    scene["stability"] = []
    return scene


def _validate_id(value, what):
    if not paths._NAME_ALLOW.match(value or ""):
        return envelope.fail(errors.ErrorCode.bad_argument, f"invalid {what}: {value!r}")
    return None


def compose(
    asset_ids,
    support_asset_id,
    scene_name=None,
    payload_limit_kg=None,
    grasp_target_asset_id=None,
    grasp_target_mass_kg=None,
    output_path=None,
):
    if not isinstance(asset_ids, list) or not asset_ids or len(asset_ids) > 24:
        return envelope.fail(errors.ErrorCode.too_many_assets, "asset_ids must be 1-24")
    if len(set(asset_ids)) != len(asset_ids):
        return envelope.fail(errors.ErrorCode.bad_argument, "asset_ids must be unique")
    err = _validate_id(support_asset_id, "support_asset_id")
    if err:
        return err
    for aid in asset_ids:
        err = _validate_id(aid, "asset_id")
        if err:
            return err
    if scene_name is None:
        scene_name = f"workcell_{int(time.time())}"
    err = _validate_id(scene_name, "scene_name")
    if err:
        return err

    members = [a for a in asset_ids if a != support_asset_id]

    # Resolve profiles: support first, then members.
    profiles = {}
    for aid in [support_asset_id] + members:
        if aid not in profiles:
            profiles[aid] = profile(aid)

    placement_dicts = place(profiles, support_asset_id, members)["placements"]

    scene_id = f"{scene_name}@{_canonical(asset_ids, support_asset_id, scene_name)}"
    usda_rel = f"{scene_name}.usda"
    att_rel = f"{scene_name}.attribution.csv"
    usda_path = str(paths.resolve_under("scenes", usda_rel, ""))
    attribution_path = str(paths.resolve_under("scenes", att_rel, ""))

    # Idempotency: same request -> stored scene.
    conn = store.connect()
    try:
        existing = conn.execute("SELECT 1 FROM scene WHERE scene_id=?", (scene_id,)).fetchone()
        if existing is not None:
            return envelope.ok(
                scene=_load_scene(conn, scene_id),
                degraded=False,
                message="scene already exists",
            )

        usda_text = write_scene(scene_name, placement_dicts)
        Path(usda_path).parent.mkdir(parents=True, exist_ok=True)
        Path(usda_path).write_text(usda_text)
        Path(attribution_path).parent.mkdir(parents=True, exist_ok=True)
        write_attribution(attribution_path, placement_dicts, profiles)

        usd_round_trip = round_trip(usda_path)

        total_mass = 0.0
        for p in placement_dicts:
            if p["mass_kg"] is not None:
                total_mass += p["mass_kg"]

        # Stability / CoM footprint test per member (R-033).
        support = profiles[support_asset_id]["profile"]
        stability = []
        for p in placement_dicts:
            inside = com_footprint(p, support)
            stability.append({"prim": p["prim_name"], "in_support_footprint": inside})

        payload_verdict = _verdict(
            {"placements": placement_dicts},
            payload_limit_kg,
            grasp_target_asset_id,
            grasp_target_mass_kg,
        )
        # The verdict's "scene" argument is unused; placements carry the masses.
        scene = {
            "scene_id": scene_id,
            "scene_name": scene_name,
            "status": "unverified",
            "support_asset_id": support_asset_id,
            "total_mass_kg": round(total_mass, 4),
            "total_mass_measure": "ascii_payload",
            "payload_limit_kg": payload_limit_kg,
            "grasp_target_asset_id": grasp_target_asset_id,
            "payload_verdict": payload_verdict,
            "collision_free": None,
            "usd_round_trip": usd_round_trip,
            "placements": placement_dicts,
            "collisions": placement_dicts and [] or [],
            "stability": stability,
            "attribution": [
                {
                    "asset_id": p["asset_id"],
                    "license": profiles[p["asset_id"]]["profile"]["license"],
                    "source_url": profiles[p["asset_id"]]["profile"]["dataset_url"],
                    "package_sha256": profiles[p["asset_id"]]["profile"]["package_hash"],
                }
                for p in placement_dicts
            ],
            "usda_path": usda_path,
            "attribution_path": attribution_path,
            "created_at": _now(),
        }

        # SD-02 write order: rows, then latest_scene.json last.
        conn.execute(
            "INSERT INTO scene (scene_id, scene_name, status, support_asset_id, "
            "total_mass_kg, payload_verdict, "
            "request_sha256, usda_path, attribution_path, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                scene_id,
                scene_name,
                scene["status"],
                support_asset_id,
                scene["total_mass_kg"],
                payload_verdict,
                _canonical(asset_ids, support_asset_id, scene_name),
                usda_path,
                attribution_path,
                scene["created_at"],
            ),
        )
        for p in placement_dicts:
            conn.execute(
                "INSERT INTO scene_placement (scene_id, prim_name, asset_id, package_hash, "
                "tx, ty, tz, mass_kg, bbox_x, bbox_y, bbox_z, bbox_min_z, com_inside_support) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    scene_id,
                    p["prim_name"],
                    p["asset_id"],
                    p["package_hash"],
                    p["translation"]["x"],
                    p["translation"]["y"],
                    p["translation"]["z"],
                    p["mass_kg"],
                    None,
                    None,
                    None,
                    None,
                    0,
                ),
            )
        conn.commit()

        latest_path = str(paths.resolve_under("", "latest_scene.json"))
        latest_body = {
            "success": True,
            "degraded": usd_round_trip != "ok",
            "state": "ready",
            "generated_at": scene["created_at"],
            "scene": scene,
            "profile_summary": [
                {
                    "asset_id": p["asset_id"],
                    "mass_kg": p["mass_kg"],
                    "mass_measure": p["mass_measure"],
                    "max_dimension_m": None,
                    "joint_count": p["joint_count"],
                    "has_grasp": p["has_grasp"],
                    "cache_state": "hit",
                }
                for p in placement_dicts
            ],
            "errors": [],
        }
        tmp = latest_path + ".tmp"
        Path(tmp).write_text(json.dumps(latest_body, indent=2))
        os.replace(tmp, latest_path)
    finally:
        conn.close()

    return envelope.ok(scene=scene, degraded=(usd_round_trip != "ok"))
