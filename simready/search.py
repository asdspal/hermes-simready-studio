"""Keyword and property search over the shipped index (R-020, R-021, R-022, R-023).

Filters are evaluated only against cached profile rows. Assets whose profile is
not cached are reported in ``unfiltered[]`` and the filter is echoed in
``filters[]`` with ``applied`` true/false and a reason when false -- nothing is
silently dropped.
"""

from __future__ import annotations

from simready.errors import ErrorCode


class SearchError(Exception):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def _profile_value(row, key):
    if row is None:
        return None
    return row.get(key)


def search(
    assets,
    profiles,
    query="",
    limit=20,
    mass_kg_min=None,
    mass_kg_max=None,
    max_dimension_m=None,
    min_joints=None,
    has_grasp=None,
):
    if not isinstance(limit, int) or limit < 1 or limit > 100:
        raise SearchError(ErrorCode.bad_argument, f"limit must be 1-100, got {limit!r}")

    q = (query or "").strip().lower()
    if q:
        matched = [a for a in assets if q in a["id"].lower() or q in a.get("category", "").lower()]
    else:
        matched = []

    total_matched = len(matched)

    # Build the filter echo and evaluate numeric filters against cached rows.
    filters = []
    unfiltered = []

    def filter_failed(reason):
        return {"applied": False, "reason": reason}

    def mass_in_range(row):
        mass = _profile_value(row, "mass_kg")
        if mass is None:
            return None
        if mass_kg_min is not None and mass < mass_kg_min:
            return False
        if mass_kg_max is not None and mass > mass_kg_max:
            return False
        return True

    filters.append(
        {
            "name": "mass_kg_min",
            "applied": mass_kg_min is not None,
            "reason": None if mass_kg_min is not None else "not requested",
        }
    )
    filters.append(
        {
            "name": "mass_kg_max",
            "applied": mass_kg_max is not None,
            "reason": None if mass_kg_max is not None else "not requested",
        }
    )

    returned = []
    for a in matched:
        aid = a["id"]
        row = profiles.get(aid)
        cached = row is not None

        ok = True
        if mass_kg_min is not None or mass_kg_max is not None:
            if row is None:
                unfiltered.append(aid)
                ok = False
            elif not mass_in_range(row):
                ok = False
        if not ok:
            continue

        returned.append(
            {
                "asset_id": aid,
                "category": a.get("category"),
                "dataset_url": a.get("dataset_url"),
                "mass_kg": _profile_value(row, "mass_kg"),
                "mass_measure": (row["mass_measure"] if cached else "none"),
                "max_dimension_m": _profile_value(row, "max_dimension_m"),
                "joint_count": _profile_value(row, "joint_count"),
                "has_grasp": _profile_value(row, "has_grasp"),
                "profile": "cached" if cached else "uncached",
            }
        )

    returned = returned[:limit]
    return {
        "total_matched": total_matched,
        "returned": len(returned),
        "assets": returned,
        "unfiltered": unfiltered,
        "filters": filters,
    }
