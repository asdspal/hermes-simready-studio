"""Deterministic placement solver (R-030, R-031, R-032, R-033, R-037).

Members are sorted by ``(max_dimension desc, asset_id asc)``, placed first-fit
along +X with a 0.05 m gap, wrapping at the support's X extent. Each member is
Z-snapped so its measured min-Z sits on the support top (world origin). A
bounded separation pass (20 iterations) pushes the later member of any
overlapping pair by the exact overlap plus the gap; a pair that still overlaps
makes the scene ``conflict`` and is named.

All translations are rounded to six decimals so the same request is byte-
identical (R-037).
"""

from __future__ import annotations

GAP = 0.05
MAX_SEPARATION_ITERATIONS = 20


def _bbox(profile):
    """Return (x, y, z, min_z) from a profile row, or None if not measured."""
    bm = profile.get("bbox_m")
    if bm is None:
        return None
    return (bm[0], bm[1], bm[2], profile.get("bbox_min_z"))


def _max_dimension(profile):
    bm = profile.get("bbox_m")
    if bm is None:
        return 0.0
    return max(bm[0], bm[1], bm[2])


def _footprint(cx, cy, bx, by):
    return (cx - bx / 2.0, cy - by / 2.0, cx + bx / 2.0, cy + by / 2.0)


def _overlap(a, b):
    """Overlap (dx, dy) of two footprints; zero if they do not overlap."""
    dx = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    dy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    return (dx, dy)


def place(profiles, support_asset_id, member_ids):
    """Deterministic first-fit placement with Z-snap and bounded separation.

    Returns a ``Scene`` dict with ``placements[]``, ``collisions[]`` and
    ``status`` (``ok`` or ``conflict``).
    """
    support = profiles[support_asset_id]["profile"]
    sb = _bbox(support)
    support_z = round(-sb[3], 6) if sb is not None else 0.0  # support min-Z at origin

    # Sort members deterministically (SD-05).
    ordered = sorted(
        member_ids,
        key=lambda a: (-_max_dimension(profiles[a]["profile"]), a),
    )

    placements = []
    support_placement = {
        "prim_name": support_asset_id,
        "asset_id": support_asset_id,
        "package_hash": support["package_hash"],
        "mass_kg": support["mass_kg"],
        "mass_measure": support["mass_measure"],
        "translation": {"x": 0.0, "y": 0.0, "z": support_z},
        "bbox": list(sb) if sb else None,
        "bbox_source": support["bbox_source"],
        "friction": {
            "static": support["friction"]["static"],
            "dynamic": support["friction"]["dynamic"],
        },
        "joint_count": support["joint_count"],
        "has_grasp": bool(support["has_grasp"]),
        "dataset_url": support["dataset_url"],
    }
    placements.append(support_placement)

    sx, sy = (sb[0], sb[1]) if sb else (1.0, 1.0)
    cell_x, cell_y = 0.0, 0.0
    footprints = {support_asset_id: _footprint(0.0, 0.0, sx, sy)}

    for asset_id in ordered:
        prof = profiles[asset_id]["profile"]
        b = _bbox(prof)
        bx, by, bz, min_z = b if b else (0.0, 0.0, 0.0, 0.0)
        # First-fit along +X, wrap at the support's X extent.
        if cell_x + bx > sx and cell_x > 0:
            cell_x = 0.0
            cell_y += by + GAP
        cx = round(cell_x + bx / 2.0, 6)
        cy = round(cell_y + by / 2.0, 6)
        cz = round(-min_z, 6)
        fp = _footprint(cx, cy, bx, by)
        placements.append(
            {
                "prim_name": asset_id,
                "asset_id": asset_id,
                "package_hash": prof["package_hash"],
                "mass_kg": prof["mass_kg"],
                "mass_measure": prof["mass_measure"],
                "translation": {"x": cx, "y": cy, "z": cz},
                "bbox": [bx, by, bz, min_z] if b else None,
                "bbox_source": prof["bbox_source"],
                "friction": {
                    "static": prof["friction"]["static"],
                    "dynamic": prof["friction"]["dynamic"],
                },
                "joint_count": prof["joint_count"],
                "has_grasp": bool(prof["has_grasp"]),
                "dataset_url": prof["dataset_url"],
            }
        )
        footprints[asset_id] = fp
        cell_x = round(cx + bx / 2.0 + GAP, 6)

    # Separation pass: bounded iterations, push the later member.
    collisions = []
    status = "ok"
    for _iteration in range(MAX_SEPARATION_ITERATIONS):
        overlapping = None
        for i in range(1, len(placements)):
            for j in range(i):
                pa, pb = placements[i], placements[j]
                ba = _bbox_from_placement(pa)
                bb = _bbox_from_placement(pb)
                if ba is None or bb is None:
                    continue
                fa = _footprint(pa["translation"]["x"], pa["translation"]["y"], ba[0], ba[1])
                fb = _footprint(pb["translation"]["x"], pb["translation"]["y"], bb[0], bb[1])
                ox, oy = _overlap(fa, fb)
                if ox > 1e-6 and oy > 1e-6:
                    overlapping = (j, i, ox, oy)
                    break
            if overlapping is not None:
                break
        if overlapping is None:
            break
        earlier_idx, later_idx, ox, oy = overlapping
        later = placements[later_idx]
        push_x = ox + GAP
        later["translation"]["x"] = round(later["translation"]["x"] + push_x, 6)
        footprints[later["asset_id"]] = _footprint(
            later["translation"]["x"],
            later["translation"]["y"],
            _bbox_from_placement(later)[0],
            _bbox_from_placement(later)[1],
        )
    else:
        # Exhausted iterations: check once more for a remaining overlap.
        remaining = None
        for i in range(1, len(placements)):
            for j in range(i):
                pa, pb = placements[i], placements[j]
                fa = _footprint(
                    pa["translation"]["x"],
                    pa["translation"]["y"],
                    _bbox_from_placement(pa)[0],
                    _bbox_from_placement(pa)[1],
                )
                fb = _footprint(
                    pb["translation"]["x"],
                    pb["translation"]["y"],
                    _bbox_from_placement(pb)[0],
                    _bbox_from_placement(pb)[1],
                )
                ox, oy = _overlap(fa, fb)
                if ox > 1e-6 and oy > 1e-6:
                    remaining = (pa["asset_id"], pb["asset_id"])
                    break
            if remaining is not None:
                break
        if remaining is not None:
            status = "conflict"
            collisions = [
                {
                    "a": remaining[0],
                    "b": remaining[1],
                    "overlap_m": {"x": 0.0, "y": 0.0, "z": 0.0},
                }
            ]

    return {"placements": placements, "collisions": collisions, "status": status}


def _bbox_from_placement(p):
    b = p["bbox"]
    if b is None:
        return None
    return (b[0], b[1], b[2], b[3])


def com_footprint(placement, support):
    """Whether the placement's centre-of-mass projects inside the support footprint.

    Returns True/False, or None when the centre of mass is not measured or the
    support has no measured bbox (R-033).
    """
    com = placement.get("com_m")
    if com is None:
        return None
    sb = support.get("bbox_m")
    if sb is None:
        return None
    pt = placement["translation"]
    st = support["translation"]
    cx = pt["x"] + com[0]
    cy = pt["y"] + com[1]
    return (
        st["x"] - sb[0] / 2.0 <= cx <= st["x"] + sb[0] / 2.0
        and st["y"] - sb[1] / 2.0 <= cy <= st["y"] + sb[1] / 2.0
    )
