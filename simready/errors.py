"""Error codes for every tool envelope (srd.md §1).

A StrEnum so codes compare by value and serialize as plain strings.
"""

from enum import StrEnum


class ErrorCode(StrEnum):
    bad_argument = "bad_argument"
    asset_not_found = "asset_not_found"
    index_missing = "index_missing"
    network_error = "network_error"
    host_not_allowed = "host_not_allowed"
    payload_cap_exceeded = "payload_cap_exceeded"
    payload_hash_mismatch = "payload_hash_mismatch"
    geometry_cap_exceeded = "geometry_cap_exceeded"
    unknown_asset = "unknown_asset"
    too_many_assets = "too_many_assets"
    no_profile = "no_profile"
    path_rejected = "path_rejected"
    mesh_not_found = "mesh_not_found"
    write_failed = "write_failed"
    fetch_budget_exhausted = "fetch_budget_exhausted"
    internal_error = "internal_error"
