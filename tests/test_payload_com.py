"""Centre-of-mass footprint test and payload verdict (R-033, R-034)."""

from __future__ import annotations

from simready import compose
from simready.layout import com_footprint


def _prof(asset_id, mass, com, bbox=(0.6, 0.4, 0.17), min_z=0.0):
    return {
        "asset_id": asset_id,
        "profile": {
            "package_hash": "a" * 64,
            "mass_kg": mass,
            "mass_measure": "ascii_payload",
            "com_m": list(com),
            "bbox_m": list(bbox),
            "bbox_min_z": min_z,
            "bbox_source": "usd_core",
            "friction": {"static": 0.4, "dynamic": 0.4},
            "joint_count": 0,
            "has_grasp": False,
            "dataset_url": f"https://huggingface.co/datasets/nvidia/simready-assets/tree/main/{asset_id}",
            "license": "CC-BY-4.0",
        },
    }


def test_verdict_exceeded():
    scene = {
        "placements": [
            {"asset_id": "pallet_a01", "translation": {"x": 0, "y": 0, "z": 0}, "mass_kg": 50.0},
            {
                "asset_id": "crate_yellow_a07",
                "translation": {"x": 0, "y": 0, "z": 0.1},
                "mass_kg": 2.1654,
            },
        ],
    }
    verdict = compose._verdict(
        scene, payload_limit_kg=1.0, grasp_target_asset_id="crate_yellow_a07"
    )
    assert verdict == "exceeded"


def test_verdict_ok():
    scene = {
        "placements": [
            {"asset_id": "pallet_a01", "translation": {"x": 0, "y": 0, "z": 0}, "mass_kg": 50.0},
            {
                "asset_id": "crate_yellow_a07",
                "translation": {"x": 0, "y": 0, "z": 0.1},
                "mass_kg": 2.1654,
            },
        ],
    }
    verdict = compose._verdict(
        scene, payload_limit_kg=10.0, grasp_target_asset_id="crate_yellow_a07"
    )
    assert verdict == "ok"


def test_verdict_not_declared():
    scene = {"placements": []}
    assert (
        compose._verdict(scene, payload_limit_kg=None, grasp_target_asset_id=None) == "not_declared"
    )


def test_com_inside_footprint():
    placement = {"translation": {"x": 0, "y": 0, "z": 0}, "com_m": [0.1, 0.1, 0.1]}
    support = {"translation": {"x": 0, "y": 0, "z": 0}, "bbox_m": [1.2, 0.8, 0.2]}
    assert com_footprint(placement, support) is True


def test_com_outside_footprint():
    placement = {"translation": {"x": 0, "y": 0, "z": 0}, "com_m": [0.7, 0.0, 0.1]}
    support = {"translation": {"x": 0, "y": 0, "z": 0}, "bbox_m": [1.2, 0.8, 0.2]}
    assert com_footprint(placement, support) is False


def test_com_null_is_null():
    placement = {"translation": {"x": 0, "y": 0, "z": 0}, "com_m": None}
    support = {"translation": {"x": 0, "y": 0, "z": 0}, "bbox_m": [1.2, 0.8, 0.2]}
    assert com_footprint(placement, support) is None
