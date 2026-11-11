"""Response envelope: success and degraded are unconditional (R-074)."""

from simready import envelope
from simready.errors import ErrorCode


def test_both_booleans_always_present():
    ok_env = envelope.ok(asset_id="crate_yellow_a07", mass_kg=2.1654)
    assert ok_env["success"] is True
    assert "degraded" in ok_env
    assert ok_env["error"] is None
    assert ok_env["asset_id"] == "crate_yellow_a07"

    fail_env = envelope.fail(ErrorCode.network_error, "down", asset_id="x")
    assert fail_env["success"] is False
    assert "degraded" in fail_env
    assert fail_env["error"]["code"] == ErrorCode.network_error
    assert fail_env["error"]["message"] == "down"


def test_error_code_enum_values():
    assert ErrorCode.network_error.value == "network_error"
    assert ErrorCode.asset_not_found.value == "asset_not_found"
    assert ErrorCode.path_rejected.value == "path_rejected"
    assert ErrorCode.internal_error.value == "internal_error"
