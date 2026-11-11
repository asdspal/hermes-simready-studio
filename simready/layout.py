"""Placement solver (R-030, R-031, R-032, R-033).

M0 ships a skeleton: one cell, support at the origin, members laid out along
+X with tz = 0. M2.1 replaces the body with the measured first-fit solver and
bounded separation pass, keeping the ``place(profiles, support, members)``
signature.
"""

from __future__ import annotations


def _placement(prof, asset_id, tx, ty, tz):
    p = prof["profile"]
    return {
        "prim_name": asset_id,
        "asset_id": asset_id,
        "package_hash": p["package_hash"],
        "mass_kg": p["mass_kg"],
        "mass_measure": p["mass_measure"],
        "translation": {"x": tx, "y": ty, "z": tz},
        "bbox": None,
        "bbox_source": "not_requested",
        "friction": {"static": p["friction"]["static"], "dynamic": p["friction"]["dynamic"]},
        "joint_count": p["joint_count"],
        "has_grasp": bool(p["has_grasp"]),
        "dataset_url": p["dataset_url"],
    }


def place(profiles, support_asset_id, member_ids):
    """Skeleton placement: support at origin, members along +X, tz = 0.0.

    Returns ``{"placements": [...]}``.
    """
    placements = []
    support = profiles[support_asset_id]["profile"]
    placements.append(
        {
            "prim_name": support_asset_id,
            "asset_id": support_asset_id,
            "package_hash": support["package_hash"],
            "mass_kg": support["mass_kg"],
            "mass_measure": support["mass_measure"],
            "translation": {"x": 0.0, "y": 0.0, "z": 0.0},
            "bbox": None,
            "bbox_source": "not_requested",
            "friction": {
                "static": support["friction"]["static"],
                "dynamic": support["friction"]["dynamic"],
            },
            "joint_count": support["joint_count"],
            "has_grasp": bool(support["has_grasp"]),
            "dataset_url": support["dataset_url"],
        }
    )
    x = 1.0
    for asset_id in member_ids:
        prof = profiles[asset_id]["profile"]
        placements.append(
            {
                "prim_name": asset_id,
                "asset_id": asset_id,
                "package_hash": prof["package_hash"],
                "mass_kg": prof["mass_kg"],
                "mass_measure": prof["mass_measure"],
                "translation": {"x": x, "y": 0.0, "z": 0.0},
                "bbox": None,
                "bbox_source": "not_requested",
                "friction": {
                    "static": prof["friction"]["static"],
                    "dynamic": prof["friction"]["dynamic"],
                },
                "joint_count": prof["joint_count"],
                "has_grasp": bool(prof["has_grasp"]),
                "dataset_url": prof["dataset_url"],
            }
        )
        x += 1.0
    return {"placements": placements}
