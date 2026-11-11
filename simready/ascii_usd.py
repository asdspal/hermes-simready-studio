"""ASCII .usda physics reader — no ``pxr`` import required (R-013, R-016).

Reads the ``base.usda`` and ``physics.usda`` payload texts and extracts the
asset-level physics attributes published by the SimReady publisher:

* mass           -> ``pxr:usd:physics_mass`` (asset-level aggregate, SD-04)
* centre of mass -> ``pxr:usd:physics_centerofmass``
* density        -> ``physics:density``
* static/dynamic friction, restitution -> ``physics:staticFriction`` etc.
* joint_count    -> prims declared inside ``Scope "Joints"``
* has_grasp      -> a ``Scope "Grasp"`` is present

Only attributes that actually appear in the text are returned; absent fields
stay absent (caller labels them ``none``, SD-10).
"""

from __future__ import annotations

import re

_MASS = re.compile(r"pxr:usd:physics_mass\s*=\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)")
_CENTER = re.compile(
    r"pxr:usd:physics_centerofmass\s*=\s*\(\s*"
    r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*,\s*"
    r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*,\s*"
    r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*\)"
)
_DENSITY = re.compile(r"physics:density\s*=\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)")
_STATIC = re.compile(r"physics:staticFriction\s*=\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)")
_DYNAMIC = re.compile(r"physics:dynamicFriction\s*=\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)")
_RESTITUTION = re.compile(r"physics:restitution\s*=\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)")
_JOINT = re.compile(r"^\s*def\s+\w+\s+\"", re.M)


def parse(text):
    """Extract physics attributes from one .usda text.

    Returns a dict with only the fields found in ``text``.
    """
    found = {}
    m = _MASS.search(text)
    if m:
        found["mass_kg"] = float(m.group(1))
    m = _CENTER.search(text)
    if m:
        found["com_m"] = (float(m.group(1)), float(m.group(2)), float(m.group(3)))
    for key, rx in (
        ("density", _DENSITY),
        ("static_friction", _STATIC),
        ("dynamic_friction", _DYNAMIC),
        ("restitution", _RESTITUTION),
    ):
        m = rx.search(text)
        if m:
            found[key] = float(m.group(1))
    return found


def count_joints(text):
    """Count prim definitions nested inside a ``Scope "Joints"`` block."""
    in_joints = False
    count = 0
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith('def Scope "Joints"'):
            in_joints = True
            continue
        if in_joints:
            # A Scope block ends at its closing brace at column 0.
            if stripped == "}":
                in_joints = False
                continue
            if _JOINT.match(line):
                count += 1
    return count


def has_grasp(text):
    return 'def Scope "Grasp"' in text
