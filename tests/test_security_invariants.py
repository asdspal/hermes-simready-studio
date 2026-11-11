"""Security invariants (R-045, R-052, R-076, R-077, R-078)."""

from __future__ import annotations

from pathlib import Path

from simready import hf_client, paths


def test_no_secret_sources():
    # No .env loading / dotenv / keychain / getpass anywhere in the plugin body.
    root = Path(__file__).resolve().parents[1] / "simready"
    for py in root.glob("*.py"):
        text = py.read_text().lower()
        assert "load_dotenv" not in text, py.name
        assert "dotenv" not in text, py.name
        assert "keychain" not in text, py.name
        assert "getpass" not in text, py.name


def test_no_certification_phrase():
    import simready.upgrade as upgrade

    text = (upgrade.__file__ and open(upgrade.__file__).read()) or ""
    for bad in ("certified", "conformant", "passed"):
        assert bad not in text.lower(), bad


def test_egress_hosts_allowlisted(monkeypatch):
    monkeypatch.setenv("SIMREADY_HF_ENDPOINT", "https://huggingface.co")
    hosts = hf_client.allowed_hosts()
    assert "huggingface.co" in hosts
    assert all(h == "huggingface.co" or h == "*.hf.co" or h.endswith(".hf.co") for h in hosts)


def test_writes_confined_to_root(tmp_path, monkeypatch):
    from simready import store

    paths.reset_root()
    monkeypatch.setenv("SIMREADY_HOME", str(tmp_path))
    conn = store.connect()
    try:
        data_root = paths.root()
        conn.execute(
            "INSERT INTO asset_profile (asset_id, package_hash, package_id, license, fetched_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("x", "a" * 64, "p", "CC-BY-4.0", "2026-01-01T00:00:00Z"),
        )
        conn.commit()
    finally:
        conn.close()
    assert data_root.exists()
    assert str(data_root) in str(tmp_path)
