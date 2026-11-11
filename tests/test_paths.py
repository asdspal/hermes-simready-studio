"""Path allowlist: twelve caller-supplied cases plus accepted names."""

import pytest

from simready.paths import PathRejected, reset_root, resolve_under, root

BAD = [
    "../x",
    "/etc/passwd",
    "a/../../b",
    "a\x00b",
    "",
    "crate/../../x",
    "/tmp/x",
    "C:\\x",
    "..",
    "./..",
    "a\x00b",
    "weird/name",
]
GOOD = ["crate_yellow_a07", "pallet_a01", "scene-1.usda", "mesh_v2.obj"]


@pytest.fixture(autouse=True)
def temp_root(tmp_path, monkeypatch):
    reset_root()
    monkeypatch.setenv("SIMREADY_HOME", str(tmp_path))
    yield


@pytest.mark.parametrize("name", BAD)
def test_bad_paths_rejected(name):
    with pytest.raises(PathRejected) as exc:
        resolve_under("scenes", name, ".usda")
    assert exc.value.code == "path_rejected"


@pytest.mark.parametrize("name", GOOD)
def test_good_paths_accepted(name):
    resolved = resolve_under("scenes", name, ".usda")
    assert resolved.is_relative_to(root())
    assert resolved.parent == root() / "scenes"
