"""USDA stage emission with an interpolation allowlist (R-035, R-081)."""

from __future__ import annotations

import pytest

from simready.usda import round_trip, write_attribution, write_scene
from simready.validate import check_dataset_url, check_prim_name, check_scene_name


def test_emitted_stage_opens_with_reference_metadata(tmp_path, monkeypatch):
    import simready.paths as paths

    paths.reset_root()
    monkeypatch.setenv("SIMREADY_HOME", str(tmp_path))

    placements = [
        {
            "prim_name": "pallet_a01",
            "asset_id": "pallet_a01",
            "package_hash": "a" * 64,
            "mass_kg": 50.0,
            "mass_measure": "ascii_payload",
            "translation": {"x": 0.0, "y": 0.0, "z": 0.0},
            "bbox": None,
            "bbox_source": "unavailable",
            "friction": {"static": 0.5, "dynamic": 0.5},
            "joint_count": 0,
            "has_grasp": False,
            "dataset_url": "https://huggingface.co/datasets/nvidia/simready-assets/tree/main/pallet_a01",
        },
        {
            "prim_name": "crate_yellow_a07",
            "asset_id": "crate_yellow_a07",
            "package_hash": "b" * 64,
            "mass_kg": 2.1654,
            "mass_measure": "ascii_payload",
            "translation": {"x": 1.0, "y": 0.0, "z": 0.0},
            "bbox": None,
            "bbox_source": "unavailable",
            "friction": {"static": 0.4, "dynamic": 0.4},
            "joint_count": 0,
            "has_grasp": True,
            "dataset_url": "https://huggingface.co/datasets/nvidia/simready-assets/tree/main/crate_yellow_a07",
        },
    ]
    profiles = {
        "pallet_a01": {
            "profile": {
                "license": "CC-BY-4.0",
                "package_hash": "a" * 64,
                "dataset_url": placements[0]["dataset_url"],
            }
        },
        "crate_yellow_a07": {
            "profile": {
                "license": "CC-BY-4.0",
                "package_hash": "b" * 64,
                "dataset_url": placements[1]["dataset_url"],
            }
        },
    }
    out_dir = tmp_path / "scenes"
    out_dir.mkdir()
    usda_path = out_dir / "workcell_01.usda"
    text = write_scene("workcell_01", placements)
    usda_path.write_text(text)
    write_attribution(str(out_dir / "workcell_01.attribution.csv"), placements, profiles)

    from pxr import Usd, UsdGeom

    stage = Usd.Stage.Open(str(usda_path))
    assert stage.GetDefaultPrim().GetName() == "workcell_01"
    assert UsdGeom.GetStageMetersPerUnit(stage) == 1.0
    assert UsdGeom.GetStageUpAxis(stage) == "Z"
    # authored reference assetPath equals the dataset URL exactly, single @ each side
    assert "@https://huggingface.co/datasets/nvidia/simready-assets/tree/main/pallet_a01@" in text
    assert (
        "@https://huggingface.co/datasets/nvidia/simready-assets/tree/main/crate_yellow_a07@"
        in text
    )
    assert "@@" not in text
    assert "/home/" not in text and "C:\\" not in text
    assert round_trip(usda_path) == "ok"


@pytest.mark.parametrize("bad", ['we"ird', "we\nird", "we@ird", "we</ird"])
def test_prim_name_injection_rejected(bad):
    with pytest.raises(ValueError):
        check_prim_name(bad)


def test_scene_name_injection_rejected():
    with pytest.raises(ValueError):
        check_scene_name("we</ird")


def test_dataset_url_must_be_https_on_allowlisted_host():
    check_dataset_url("https://huggingface.co/datasets/x/y")
    with pytest.raises(ValueError):
        check_dataset_url("http://evil.example/x")
    with pytest.raises(ValueError):
        check_dataset_url("https://evil.example/x")
    with pytest.raises(ValueError):
        check_dataset_url("https://huggingface.co/datasets/x@y")


def test_attribution_csv_columns(tmp_path):
    placements = [
        {"asset_id": "pallet_a01", "package_hash": "a" * 64},
        {"asset_id": "crate_yellow_a07", "package_hash": "b" * 64},
    ]
    profiles = {
        "pallet_a01": {
            "profile": {
                "license": "CC-BY-4.0",
                "package_hash": "a" * 64,
                "dataset_url": "https://huggingface.co/datasets/nvidia/simready-assets/tree/main/pallet_a01",
            }
        },
        "crate_yellow_a07": {
            "profile": {
                "license": "CC-BY-4.0",
                "package_hash": "b" * 64,
                "dataset_url": "https://huggingface.co/datasets/nvidia/simready-assets/tree/main/crate_yellow_a07",
            }
        },
    }
    p = tmp_path / "attr.csv"
    write_attribution(str(p), placements, profiles)
    text = p.read_text()
    lines = [line for line in text.split("\n") if line]
    assert lines[0] == "asset_id,license,source_url,package_sha256"
    assert len(lines) == 3  # header + 2 rows
    assert lines[1].startswith("pallet_a01,CC-BY-4.0,")
    assert lines[2].startswith("crate_yellow_a07,CC-BY-4.0,")
    assert text.endswith("\n")
