"""Desktop static: import allowlist + registration areas (R-060, R-065)."""

from __future__ import annotations

import re
from pathlib import Path

JS = Path(__file__).resolve().parents[1] / "desktop" / "plugin.js"

EXPECTED_IMPORTS = {
    "@hermes/plugin-sdk",
    "react",
    "react/jsx-runtime",
}


def test_import_allowlist():
    src = JS.read_text()
    specifiers = re.findall(r'^import\s+.*?\s+from\s+["\']([^"\']+)["\']', src, re.M)
    assert set(specifiers) == EXPECTED_IMPORTS


def test_registration_areas():
    src = JS.read_text()
    for area in ("ROUTES_AREA", "SIDEBAR_NAV_AREA", "STATUSBAR_AREAS"):
        assert area in src, area
