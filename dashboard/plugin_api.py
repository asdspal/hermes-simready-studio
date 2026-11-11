"""Read-only scene route for the SimReady Studio desktop pane (R-063, R-064).

Mounted by the gateway at ``/api/plugins/hermes-simready-studio/``. Reads
``latest_scene.json`` only (SD-02); never touches SQLite. The empty case is
``200 + state=empty`` (SD-03), never ``404``.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from simready import paths

router = APIRouter()
LATEST_NAME = "latest_scene.json"


def _now():
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _empty():
    return {
        "success": True,
        "degraded": False,
        "state": "empty",
        "generated_at": _now(),
        "scene": None,
        "profile_summary": [],
        "errors": [],
    }


def _read_latest():
    p = paths.root() / LATEST_NAME
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


@router.get("/scene/latest")
def get_latest_scene():
    body = _read_latest() or _empty()
    return JSONResponse(content=body, headers={"Cache-Control": "no-store"})
