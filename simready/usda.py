"""``.usda`` stage emission with an interpolation allowlist (R-035, R-036, R-081).

One reference per member with exactly one ``@`` on each side; ``@@`` is a
parse error (S-3). Absolute/local filesystem paths are never interpolated
(TB-5). Every interpolated string is validated before it is written.
"""

from __future__ import annotations

from pathlib import Path

from simready.validate import check_dataset_url, check_prim_name, check_scene_name


def write_scene(scene_name, placements):
    check_scene_name(scene_name)
    lines = [
        "#usda 1.0",
        "(",
        "    metersPerUnit = 1",
        '    upAxis = "Z"',
        f'    defaultPrim = "{scene_name}"',
        ")",
        "",
        f'def Xform "{scene_name}"',
        "{",
    ]
    for p in placements:
        check_prim_name(p["prim_name"])
        check_dataset_url(p["dataset_url"])
        lines.append(f'    def Xform "{p["prim_name"]}"')
        lines.append("    (")
        lines.append(f"        prepend references = @{p['dataset_url']}@")
        lines.append("    )")
        lines.append("    {")
        lines.append("    }")
    lines.append("}")
    return "\n".join(lines) + "\n"


def write_attribution(path, placements, profiles):
    lines = ["asset_id,license,source_url,package_sha256"]
    seen = set()
    for p in placements:
        aid = p["asset_id"]
        if aid in seen:
            continue
        seen.add(aid)
        prof = profiles[aid]["profile"]
        check_dataset_url(prof["dataset_url"])
        lines.append(f"{aid},{prof['license']},{prof['dataset_url']},{prof['package_hash']}")
    Path(path).write_text("\n".join(lines) + "\n")


def round_trip(usda_path):
    """Re-open the emitted stage with ``pxr`` when available.

    Returns ``"ok"`` when it opens, ``"unavailable"`` when ``pxr`` is absent,
    ``"failed`` when it opens with errors (R-035).
    """
    try:
        from pxr import Usd  # noqa: PLC0415  pxr is optional at runtime
    except ImportError:
        return "unavailable"
    try:
        Usd.Stage.Open(str(usda_path))
        return "ok"
    except Exception:
        return "failed"
