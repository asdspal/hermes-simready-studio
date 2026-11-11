"""SQLite store under the plugin data root (R-017, R-076).

Opens ``<root>/studio.db`` with the three PRAGMAs *before* any DDL, executes the
vendored schema, and provides upsert/get/latest_scene accessors. One writer at a
time; WAL lets the read route proceed without blocking a tool write.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from simready import paths

_SCHEMA = (Path(__file__).resolve().parent / "schema.sql").read_text()


def connect():
    root = paths.root()
    root.mkdir(parents=True, exist_ok=True)
    db = root / "studio.db"
    conn = sqlite3.connect(db)
    try:
        conn.execute("PRAGMA journal_mode=wal")
        conn.execute("PRAGMA foreign_keys=1")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.executescript(_SCHEMA)
        conn.commit()
    except Exception:
        conn.close()
        raise
    return conn


def upsert_profile(conn, profile):
    cols = ", ".join(profile.keys())
    placeholders = ", ".join("?" for _ in profile)
    updates = ", ".join(
        f"{c}=excluded.{c}" for c in profile.keys() if c not in ("asset_id", "package_hash")
    )
    sql = (
        f"INSERT INTO asset_profile ({cols}) VALUES ({placeholders}) "
        f"ON CONFLICT(asset_id, package_hash) DO UPDATE SET {updates}"
    )
    conn.execute(sql, tuple(profile.values()))
    conn.commit()


def get_profile(conn, asset_id):
    cur = conn.execute(
        "SELECT * FROM asset_profile WHERE asset_id=? ORDER BY fetched_at DESC LIMIT 1",
        (asset_id,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    return {d[0]: v for d, v in zip(cur.description, row, strict=False)}


def latest_scene_row(conn):
    cur = conn.execute("SELECT * FROM scene ORDER BY created_at DESC, scene_id DESC LIMIT 1")
    row = cur.fetchone()
    if row is None:
        return None
    return {d[0]: v for d, v in zip(cur.description, row, strict=False)}
