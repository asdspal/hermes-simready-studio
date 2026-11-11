"""Path allowlist (R-080) and lazy data root (R-076).

Every caller-supplied name is validated *before* any I/O: no NUL, never
absolute, no ``..`` segment, allowlisted characters only, and the resolved path
must stay under the plugin data root. Symlinked parents are rejected too, since
we resolve the parent that exists before checking the prefix (TB-3).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from simready.errors import ErrorCode

_NAME_ALLOW = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
_DOTDOT = re.compile(r"(^|/)\.\.(/|$)")
_ROOT = None


class PathRejected(Exception):
    """A caller path failed validation; carries error code path_rejected."""

    def __init__(self, name, reason):
        self.name = name
        self.reason = reason
        self.code = ErrorCode.path_rejected
        super().__init__(f"path_rejected: {name!r} ({reason})")


def reset_root():
    """Forget the cached root so it is re-resolved (tests)."""
    global _ROOT
    _ROOT = None


def root():
    """Plugin data root for this plugin, resolved lazily.

    ``SIMREADY_HOME`` overrides the default (hermes plugin-data dir) so tests
    can point at a temporary directory without touching the real home.
    """
    global _ROOT
    if _ROOT is None:
        default = Path.home() / ".hermes" / "plugin-data" / "hermes-simready-studio"
        _ROOT = Path(os.environ.get("SIMREADY_HOME", default))
    return _ROOT


def _valid_name(name):
    if not name:
        return False, "empty name"
    if "\x00" in name:
        return False, "NUL byte"
    if Path(name).is_absolute():
        return False, "absolute path"
    if _DOTDOT.search(name):
        return False, "traversal segment"
    if not _NAME_ALLOW.match(name):
        return False, "disallowed character"
    return True, None


def resolve_under(subdir, name, ext=""):
    """Resolve ``ROOT/subdir/name`` (plus ``ext``) and confirm it stays under ROOT.

    Returns a resolved :class:`~pathlib.Path`; raises :class:`PathRejected`
    (code ``path_rejected``) on any violation.
    """
    if "\x00" in subdir or "\x00" in (ext or ""):
        raise PathRejected(subdir or ext, "NUL byte")

    ok, reason = _valid_name(name)
    if not ok:
        raise PathRejected(name, reason)

    filename = name if ext and name.endswith(ext) else (name + ext if ext else name)
    candidate = root() / subdir / filename
    try:
        resolved = candidate.resolve()
    except (OSError, ValueError) as exc:
        raise PathRejected(name, f"cannot resolve: {exc}") from exc

    root_resolved = root().resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError:
        raise PathRejected(name, "resolved path escapes the data root") from None

    return resolved


def validate_remote(rel, asset_root):
    """Validate a BOM ``relative_path`` before using it for a URL or cache path.

    Same rules as a caller path (no NUL, not absolute, no traversal, allowlisted
    segments) plus a resolved-prefix check under ``asset_root``
    (``plugin_data_dir()/usd/<asset>/<package_hash>/``).
    """
    asset_root = Path(asset_root)
    if "\x00" in rel:
        raise PathRejected(rel, "NUL byte")
    if Path(rel).is_absolute():
        raise PathRejected(rel, "absolute path")
    for part in rel.split("/"):
        if part in ("..", "."):
            raise PathRejected(rel, "traversal segment")
        if not _NAME_ALLOW.match(part):
            raise PathRejected(rel, f"disallowed segment {part!r}")
    resolved = (asset_root / rel).resolve()
    root_resolved = asset_root.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError:
        raise PathRejected(rel, "resolved path escapes the asset root") from None
    return resolved
