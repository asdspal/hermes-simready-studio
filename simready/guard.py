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
    return None
