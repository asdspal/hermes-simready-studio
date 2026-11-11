"""Plugin registration: four tools, one hook, one command.

``register(ctx)`` is the only public entry point. No heavy module (pxr, profiles)
is imported here, so load stays under the R-075 budget and pxr stays out of
sys.modules until a tool actually needs it (R-016, R-077).

``register_tool`` is called **positionally**: (name, toolset, schema, handler,
description=...), matching the installed host signature.
"""

from __future__ import annotations

from pathlib import Path

from simready import jsoncaps, limits, search, store

from . import envelope, errors, guard

TOOL_NAMES = (
    "simready_search",
    "simready_inspect",
    "simready_compose",
    "simready_upgrade",
)

TOOLSET = "simready_studio"

_INDEX = None


def _index():
    global _INDEX
    if _INDEX is None:
        path = Path(__file__).resolve().parents[1] / "data" / "assets.json"
        _INDEX = []
        if path.exists():
            try:
                _INDEX = jsoncaps.loads(
                    path.read_bytes(),
                    max_bytes=limits.JSON_MAX_BYTES,
                    max_depth=limits.JSON_MAX_DEPTH,
                    max_keys=limits.JSON_MAX_KEYS,
                )
            except (OSError, ValueError):
                _INDEX = []
    return _INDEX


def _search_handler(
    query="",
    limit=20,
    mass_kg_min=None,
    mass_kg_max=None,
    max_dimension_m=None,
    min_joints=None,
    has_grasp=None,
    **_kwargs,
):
    index = _index()
    conn = store.connect()
    try:
        profiles = {}
        for a in index:
            row = store.get_profile(conn, a["asset_id"])
            if row is not None:
                profiles[a["asset_id"]] = row
    finally:
        conn.close()
    try:
        result = search.search(
            index,
            profiles,
            query=query,
            limit=limit,
            mass_kg_min=mass_kg_min,
            mass_kg_max=mass_kg_max,
            max_dimension_m=max_dimension_m,
            min_joints=min_joints,
            has_grasp=has_grasp,
        )
    except search.SearchError as exc:
        return envelope.fail(exc.code, str(exc))
    return envelope.ok(**result)


def _stub_handler(**_kwargs):
    return envelope.fail(errors.ErrorCode.internal_error, "not implemented")


def _command_handler(query=None):
    if not query:
        return (
            "SimReady Studio — four tools and one view:\n"
            "  simready_search   find assets by name, mass, size, joints\n"
            "  simready_inspect  measure one asset's mass, extents, friction, joints\n"
            "  simready_compose  lay assets on a support and write a .usda\n"
            "  simready_upgrade  copy measured physics onto your own mesh\n"
            "Open /simready-studio in Hermes Desktop to inspect a composed scene."
        )
    index = _index()
    q = str(query).strip().lower()
    matches = (
        [a.get("asset_id") for a in index if q in str(a.get("asset_id", "")).lower()] if q else []
    )
    shown = matches[:5]
    lines = [f"  {m}" for m in shown]
    lines.append(f"{len(matches)} matched")
    return "\n".join(lines)


_TOOL_SCHEMAS = {
    "simready_search": {
        "type": "object",
        "additionalProperties": False,
        "required": ["query"],
        "properties": {
            "query": {"type": "string", "maxLength": 200},
            "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
            "mass_kg_min": {"type": "number", "minimum": 0},
            "mass_kg_max": {"type": "number", "minimum": 0},
            "max_dimension_m": {"type": "number", "exclusiveMinimum": 0},
            "min_joints": {"type": "integer", "minimum": 0},
            "has_grasp": {"type": "boolean"},
        },
    },
    "simready_inspect": {
        "type": "object",
        "additionalProperties": False,
        "required": ["asset_id"],
        "properties": {
            "asset_id": {
                "type": "string",
                "pattern": "^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$",
            },
            "include_bbox": {"type": "boolean", "default": False},
            "refresh": {"type": "boolean", "default": False},
        },
    },
    "simready_compose": {
        "type": "object",
        "additionalProperties": False,
        "required": ["asset_ids", "support_asset_id"],
        "properties": {
            "asset_ids": {
                "type": "array",
                "minItems": 1,
                "maxItems": 24,
                "uniqueItems": True,
                "items": {
                    "type": "string",
                    "pattern": "^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$",
                },
            },
            "support_asset_id": {
                "type": "string",
                "pattern": "^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$",
            },
            "scene_name": {
                "type": "string",
                "pattern": "^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$",
            },
            "payload_limit_kg": {"type": "number", "exclusiveMinimum": 0},
            "grasp_target_asset_id": {
                "type": "string",
                "pattern": "^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$",
            },
            "grasp_target_mass_kg": {"type": "number", "minimum": 0},
            "output_path": {"type": "string", "maxLength": 128},
        },
    },
    "simready_upgrade": {
        "type": "object",
        "additionalProperties": False,
        "required": ["mesh_path", "reference_asset_id"],
        "properties": {
            "mesh_path": {"type": "string", "maxLength": 128},
            "reference_asset_id": {
                "type": "string",
                "pattern": "^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$",
            },
            "output_path": {"type": "string", "maxLength": 128},
        },
    },
}

COMMAND_HANDLER = _command_handler


def register(ctx):
    # Import the heavier handler modules lazily so the plugin body stays light
    # and pxr never enters sys.modules at import time (R-016, R-077).
    from simready import compose, profiles, upgrade

    handlers = {
        "simready_search": _search_handler,
        "simready_inspect": profiles.profile,
        "simready_compose": compose.compose,
        "simready_upgrade": upgrade.upgrade,
    }

    for name in TOOL_NAMES:
        ctx.register_tool(
            name,
            TOOLSET,
            _TOOL_SCHEMAS[name],
            handlers[name],
            description=f"{name} — hermes-simready-studio",
        )
    ctx.register_hook("pre_tool_call", guard.pre_tool_call)
    ctx.register_command(
        "simready",
        COMMAND_HANDLER,
        description="Orient to the SimReady Studio plugin",
    )
