"""``.usda`` stage emission (R-035, R-036, R-081).

One reference per member with exactly one ``@`` on each side; ``@@`` is a
parse error (S-3). Absolute/local filesystem paths are never interpolated
(TB-5).
"""

from __future__ import annotations

import re
from pathlib import Path

_ALLOWED = re.compile(r"^[A-Za-z0-9_.:/@-]+$")


def _ref(url):
    if not _ALLOWED.match(url):
        raise ValueError(f"reference url not allowlisted: {url!r}")
    return url


def write_scene(scene_name, placements):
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
        lines.append(f'    def Xform "{p["prim_name"]}"')
        lines.append("    (")
        lines.append(f"        prepend references = @{_ref(p['dataset_url'])}@")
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
        lines.append(f"{aid},{prof['license']},{prof['dataset_url']},{prof['package_hash']}")
    Path(path).write_text("\n".join(lines) + "\n")
