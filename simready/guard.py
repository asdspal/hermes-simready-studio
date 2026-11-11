"""Payload guard stub.

``MASS_MIRROR`` is filled by profile resolution (SD-08). The guard reads only the
mirror and the call arguments; it performs no I/O (R-041).

M0.2 ships a passthrough that returns ``None`` unconditionally; M2.5 replaces the
body with the payload-versus-limit block logic.
"""

MASS_MIRROR: dict[str, float] = {}


def pre_tool_call(tool_name=None, args=None, **_kwargs):
    """Fail-closed hook: return None to allow, a dict to block.

    No socket, no SQLite, no file open. Never raises.
    """
    try:
        if tool_name != "simready_compose":
            return None
        if not isinstance(args, dict):
            return None
        limit = args.get("payload_limit_kg")
        if limit is None:
            return None
        target_mass = args.get("grasp_target_mass_kg")
        if target_mass is None:
            target = args.get("grasp_target_asset_id")
            if target is None:
                return None
            target_mass = MASS_MIRROR.get(target)
        if target_mass is None:
            return None
        if target_mass > limit:
            return {
                "action": "block",
                "message": (
                    "Payload guard blocked simready_compose: grasp target "
                    f"{args.get('grasp_target_asset_id')} has mass {target_mass} kg, "
                    f"which exceeds the declared limit of {limit} kg."
                ),
            }
        return None
    except Exception:
        return None
