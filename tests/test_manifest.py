"""Manifest: fields the host validates at install."""

from pathlib import Path

import yaml

MANIFEST = Path(__file__).resolve().parents[1] / "plugin.yaml"


def test_manifest_fields():
    data = yaml.safe_load(MANIFEST.read_text())
    assert data["name"] == "hermes-simready-studio"
    assert data["version"] == "0.1.0"
    assert data["license"] == "MIT"
    assert data["requires_hermes"] == ">=0.21.5"
    assert data["provides_tools"] == [
        "simready_search",
        "simready_inspect",
        "simready_compose",
        "simready_upgrade",
    ]
    assert data["provides_hooks"] == ["pre_tool_call"]
    assert data["python_dependencies"] == []


def test_requires_hermes_admits_host_version():
    data = yaml.safe_load(MANIFEST.read_text())
    # ">=0.21.5" admits the installed 0.21.5+...
    assert data["requires_hermes"] == ">=0.21.5"


def test_no_sibling_plugin_dependency():
    data = yaml.safe_load(MANIFEST.read_text())
    assert "sibling" not in str(data).lower()


def test_manifest_has_no_requires_env():
    data = yaml.safe_load(MANIFEST.read_text())
    assert "requires_env" not in str(data).lower()


def test_catalogue_entry_fields():
    data = yaml.safe_load(MANIFEST.read_text())
    assert data["name"]
    assert data["version"]
    assert data["description"]
    assert data["author"]
    assert data["license"] == "MIT"
