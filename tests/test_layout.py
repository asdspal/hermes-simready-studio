"""Deterministic placement with Z-snap and bounded separation (R-030, R-031, R-032, R-037)."""

from __future__ import annotations

from simready.layout import place

GAP = 0.05


def _prof(asset_id, bx, by, bz, min_z, mass=1.0):
    return {
        "asset_id": asset_id,
        "profile": {
            "package_hash": "a" * 64,
            "mass_kg": mass,
            "mass_measure": "ascii_payload",
            "bbox_m": [bx, by, bz],
            "bbox_min_z": min_z,
            "bbox_source": "usd_core",
            "friction": {"static": 0.4, "dynamic": 0.4},
            "joint_count": 0,
            "has_grasp": False,
            "dataset_url": f"https://huggingface.co/datasets/nvidia/simready-assets/tree/main/{asset_id}",
            "license": "CC-BY-4.0",
        },
    }


def _placement_of(scene, asset_id):
    for p in scene["placements"]:
        if p["asset_id"] == asset_id:
            return p
    raise AssertionError(f"{asset_id} not placed")


def test_two_members_non_overlap():
    profiles = {
        "pallet_a01": _prof("pallet_a01", 1.2, 0.8, 0.2, 0.0),
        "crate_yellow_a07": _prof("crate_yellow_a07", 0.6, 0.4, 0.17, 0.0),
        "powerTool_drill_a01": _prof("powerTool_drill_a01", 0.4, 0.3, 0.2, 0.0),
    }
    scene = place(profiles, "pallet_a01", ["crate_yellow_a07", "powerTool_drill_a01"])
    assert scene["status"] == "ok"
    assert scene["collisions"] == []
    crate = _placement_of(scene, "crate_yellow_a07")
    drill = _placement_of(scene, "powerTool_drill_a01")
    # Z-snap: min-Z on the support top (origin)
    assert crate["translation"]["z"] == 0.0
    assert drill["translation"]["z"] == 0.0
    # distinct cells
    assert (crate["translation"]["x"], crate["translation"]["y"]) != (
        drill["translation"]["x"],
        drill["translation"]["y"],
    )


def test_overlap_resolved_or_conflict():
    profiles = {
        "pallet_a01": _prof("pallet_a01", 1.0, 1.0, 0.2, 0.0),
        "big_a": _prof("big_a", 0.9, 0.9, 0.2, 0.0),
        "big_b": _prof("big_b", 0.9, 0.9, 0.2, 0.0),
    }
    scene = place(profiles, "pallet_a01", ["big_a", "big_b"])
    assert scene["status"] in ("ok", "conflict")
    a = _placement_of(scene, "big_a")
    b = _placement_of(scene, "big_b")
    if scene["status"] == "ok":
        # separated by at least the gap
        ox = max(
            0.0,
            min(a["translation"]["x"] + 0.45, b["translation"]["x"] + 0.45)
            - max(a["translation"]["x"] - 0.45, b["translation"]["x"] - 0.45),
        )
        oy = max(
            0.0,
            min(a["translation"]["y"] + 0.45, b["translation"]["y"] + 0.45)
            - max(a["translation"]["y"] - 0.45, b["translation"]["y"] - 0.45),
        )
        assert ox <= 1e-6 or oy <= 1e-6
    else:
        named = {c["a"] for c in scene["collisions"]} | {c["b"] for c in scene["collisions"]}
        assert "big_a" in named and "big_b" in named


def test_negative_support_min_z():
    profiles = {
        "pallet_a01": _prof("pallet_a01", 1.2, 0.8, 0.2, -0.3),
        "crate_yellow_a07": _prof("crate_yellow_a07", 0.6, 0.4, 0.17, 0.0),
    }
    scene = place(profiles, "pallet_a01", ["crate_yellow_a07"])
    assert scene["status"] == "ok"
    crate = _placement_of(scene, "crate_yellow_a07")
    assert crate["translation"]["z"] == 0.0
    support = _placement_of(scene, "pallet_a01")
    assert support["translation"]["z"] == 0.3


def test_determinism():
    profiles = {
        "pallet_a01": _prof("pallet_a01", 1.2, 0.8, 0.2, 0.0),
        "crate_yellow_a07": _prof("crate_yellow_a07", 0.6, 0.4, 0.17, 0.0),
        "powerTool_drill_a01": _prof("powerTool_drill_a01", 0.4, 0.3, 0.2, 0.0),
        "screw_a01": _prof("screw_a01", 0.1, 0.1, 0.05, 0.0),
        "washer_a01": _prof("washer_a01", 0.1, 0.1, 0.02, 0.0),
    }
    members = ["crate_yellow_a07", "powerTool_drill_a01", "screw_a01", "washer_a01"]
    a = place(profiles, "pallet_a01", members)
    b = place(profiles, "pallet_a01", members)

    def rows(scene):
        return [
            (p["asset_id"], p["translation"]["x"], p["translation"]["y"], p["translation"]["z"])
            for p in scene["placements"]
        ]

    assert rows(a) == rows(b)
    assert a["status"] == b["status"]
