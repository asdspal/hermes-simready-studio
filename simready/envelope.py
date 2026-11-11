"""Response envelope builder.

Every tool response carries ``success`` and ``degraded`` unconditionally (R-074).
``fail`` always sets ``success=False``.
"""


def ok(**fields):
    degraded = fields.pop("degraded", False)
    return {"success": True, "degraded": bool(degraded), "error": None, **fields}


def fail(code, message, **fields):
    degraded = fields.pop("degraded", True)
    return {
        "success": False,
        "degraded": bool(degraded),
        "error": {"code": code, "message": message},
        **fields,
    }
