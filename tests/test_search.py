"""Search with honest filters (R-020, R-021, R-022, R-023)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from simready import search

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "index_mixed.json"


def _load():
    return json.loads(FIXTURE.read_text())


def test_keyword_case_insensitive():
    data = _load()
    r = search.search(data["assets"], data["profiles"], query="crate", limit=20)
    assert r["total_matched"] == 3
    assert r["returned"] == 3
    assert {a["asset_id"] for a in r["assets"]} == {
        "crate_yellow_a07",
        "crate_blue_a01",
        "uncached_foo_a01",
    }
    r = search.search(data["assets"], data["profiles"], query="DRILL", limit=20)
    assert r["total_matched"] == 1
    assert r["assets"][0]["asset_id"] == "powerTool_drill_a01"


def test_empty_query_matches_nothing():
    data = _load()
    r = search.search(data["assets"], data["profiles"], query="", limit=20)
    assert r["total_matched"] == 0
    assert r["returned"] == 0
    assert r["assets"] == []


def test_limit_out_of_range_rejected():
    data = _load()
    with pytest.raises(search.SearchError) as exc:
        search.search(data["assets"], data["profiles"], query="crate", limit=1000)
    assert exc.value.code == "bad_argument"


def test_cap_with_total_matched():
    data = _load()
    r = search.search(data["assets"], data["profiles"], query="crate", limit=2)
    assert r["total_matched"] == 3
    assert r["returned"] == 2
    assert len(r["assets"]) == 2


def test_unfiltered_reported():
    data = _load()
    # "crate" matches two cached + one uncached; the mass filter can only be
    # evaluated against cached rows, so the uncached match is reported.
    r = search.search(data["assets"], data["profiles"], query="crate", limit=20, mass_kg_min=1.0)
    uncached = set(r["unfiltered"])
    assert uncached == {"crate_blue_a01", "uncached_foo_a01"}
    # every requested filter is echoed
    by_name = {f["name"]: f for f in r["filters"]}
    assert by_name["mass_kg_min"]["applied"] is True


def test_every_numeric_field_has_token():
    data = _load()
    r = search.search(data["assets"], data["profiles"], query="crate", limit=20)
    for a in r["assets"]:
        assert a["mass_measure"] in {"ascii_payload", "usd_core", "none"}
        assert a["profile"] in {"cached", "uncached"}
