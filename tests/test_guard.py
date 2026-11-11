"""Payload guard: fail-closed, no I/O, never raises (R-040, R-041, R-042)."""

from __future__ import annotations

from unittest import mock

from simready import guard


class _ExplodingObject:
    """Attribute access raises — the guard must never touch it beyond what it needs."""

    def __getattr__(self, name):
        raise RuntimeError("attribute access exploded")


def test_blocks_when_mass_exceeds_limit():
    guard.MASS_MIRROR["pallet_a01"] = 50.0
    try:
        directive = guard.pre_tool_call(
            tool_name="simready_compose",
            args={
                "payload_limit_kg": 5.0,
                "grasp_target_asset_id": "pallet_a01",
            },
        )
    finally:
        guard.MASS_MIRROR.clear()
    assert directive["action"] == "block"
    assert "pallet_a01" in directive["message"]
    assert "50.0" in directive["message"]
    assert "5.0" in directive["message"]


def test_none_when_under_limit():
    guard.MASS_MIRROR["crate_yellow_a07"] = 2.1654
    try:
        directive = guard.pre_tool_call(
            tool_name="simready_compose",
            args={
                "payload_limit_kg": 10.0,
                "grasp_target_asset_id": "crate_yellow_a07",
            },
        )
    finally:
        guard.MASS_MIRROR.clear()
    assert directive is None


def test_none_when_unmeasured_and_no_target_mass():
    directive = guard.pre_tool_call(
        tool_name="simready_compose",
        args={"payload_limit_kg": 5.0, "grasp_target_asset_id": "never_measured_a01"},
    )
    assert directive is None


def test_none_for_other_tools():
    for tool in [
        "simready_search",
        "simready_inspect",
        "simready_upgrade",
        "some_other_tool",
    ]:
        assert guard.pre_tool_call(tool_name=tool, args={}) is None


def test_grasp_target_mass_kg_takes_precedence():
    guard.MASS_MIRROR["crate_yellow_a07"] = 999.0
    try:
        directive = guard.pre_tool_call(
            tool_name="simready_compose",
            args={
                "payload_limit_kg": 5.0,
                "grasp_target_asset_id": "crate_yellow_a07",
                "grasp_target_mass_kg": 1.0,
            },
        )
    finally:
        guard.MASS_MIRROR.clear()
    assert directive is None


def test_no_io_under_patched_call_sites():
    with (
        mock.patch("socket.socket", side_effect=OSError("no socket")),
        mock.patch("sqlite3.connect", side_effect=OSError("no sqlite")),
        mock.patch("builtins.open", side_effect=OSError("no open")),
    ):
        for _ in range(1000):
            assert (
                guard.pre_tool_call(
                    tool_name="simready_compose",
                    args={"payload_limit_kg": 1.0, "grasp_target_asset_id": "x"},
                )
                is None
            )


def test_hostile_argument_object():
    directive = guard.pre_tool_call(
        tool_name="simready_compose",
        args=_ExplodingObject(),
    )
    assert directive is None
