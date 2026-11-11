"""SQLite store: PRAGMAs, upsert/select round trip, CHECK constraints."""

import sqlite3

import pytest

from simready import store


@pytest.fixture
def conn(tmp_path, monkeypatch):
    import simready.paths as paths

    paths.reset_root()
    monkeypatch.setenv("SIMREADY_HOME", str(tmp_path))
    c = store.connect()
    yield c
    c.close()


def test_pragmas_and_upsert(conn):
    # PRAGMAs asserted by querying them, not by reading source.
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000

    profile = {
        "asset_id": "crate_yellow_a07",
        "package_hash": "9a8b7c6d5e4f30211203f4e5d6c7b8a99f0e1d2c3b4a5968778695a4b3c2d1e0",
        "package_id": "com.nvidia.simready.crate_yellow_a07",
        "license": "CC-BY-4.0",
        "mass_kg": 2.1654,
        "mass_measure": "ascii_payload",
        "fetched_at": "2026-11-11T09:00:00Z",
    }
    store.upsert_profile(conn, profile)
    row = store.get_profile(conn, "crate_yellow_a07")
    assert row is not None
    assert row["asset_id"] == "crate_yellow_a07"
    assert row["mass_kg"] == 2.1654
    assert row["license"] == "CC-BY-4.0"


def test_newline_in_asset_id_raises(conn):
    bad = {
        "asset_id": "bad\nasset",
        "package_hash": "0" * 64,
        "package_id": "x",
        "license": "CC-BY-4.0",
        "fetched_at": "2026-11-11T09:00:00Z",
    }
    with pytest.raises(sqlite3.IntegrityError):
        store.upsert_profile(conn, bad)
