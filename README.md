# hermes-simready-studio

`hermes-simready-studio` is a Hermes Agent plugin for measuring and composing assets from NVIDIA's public [SimReady OpenUSD asset library](https://huggingface.co/datasets/nvidia/simready-assets). It turns the dataset into a physics-aware workcell composer inside Hermes: search assets, inspect measured physical properties, compose a scene on a support surface, export OpenUSD, and inspect the result in Hermes Desktop.

The plugin is designed around measured values rather than hardcoded asset metadata. Where a value cannot be measured or verified, the response says so explicitly instead of inventing a result.

## What it does

- **Search the SimReady catalogue** by keyword and optional physical filters.
- **Inspect one asset** and measure properties such as mass, centre of mass, friction, density, restitution, joint count, and optionally bounding-box extents.
- **Compose a workcell** by placing assets on a support asset, separating their bounding boxes, checking centre-of-mass footprint, and producing a payload verdict when a limit is declared.
- **Export real OpenUSD** as a `.usda` scene referencing the immutable dataset URLs, plus a CC-BY attribution CSV.
- **Transfer measured physics** from a reference SimReady asset onto a user-supplied mesh candidate.
- **Show the latest scene in Hermes Desktop** at `/simready-studio`, including scene state, prim inspector, and bill of materials.

## Tools

| Tool | Purpose |
|---|---|
| `simready_search` | Search the bundled asset index with optional mass, dimension, joint, and grasp filters. |
| `simready_inspect` | Fetch and cache a measured physics profile for one asset. |
| `simready_compose` | Place assets on a support and write a `.usda` scene plus attribution CSV. |
| `simready_upgrade` | Copy measured physics from a reference asset onto a user mesh candidate. |

The plugin also registers:

- a `pre_tool_call` guard hook,
- the `/simready` chat command,
- the `/simready-studio` Desktop route, sidebar entry, and status chip,
- a read-only latest-scene backend route used by the Desktop pane.

## Requirements

- Hermes Agent `>=0.21.5`
- Python `>=3.11`
- Optional: `usd-core` for exact bounding-box measurement and USD round-trip validation. The plugin degrades visibly when `usd-core` is unavailable.
- Network access to `huggingface.co` for uncached asset profiles and geometry.

No API key, account, OAuth flow, or paid service is required.

## Install

Until the plugin is listed in the Hermes catalogue, install it from this repository at a pinned commit:

```bash
hermes plugins install asdspal/hermes-simready-studio --ref <full-40-character-commit-sha> --yes-deps --enable
hermes plugins list --plain --no-bundled
```

For local development:

```bash
git clone https://github.com/asdspal/hermes-simready-studio.git
cd hermes-simready-studio

HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
mkdir -p "$HERMES_HOME/plugins"
ln -s "$PWD" "$HERMES_HOME/plugins/hermes-simready-studio"
hermes plugins enable hermes-simready-studio
hermes plugins doctor . --ci
```

`hermes plugins install` accepts a catalogue name, Git URL, or `owner/repo`; it does not accept a local filesystem path. Use the symlink form for a development checkout.

## Quick start

Ask Hermes to use the tools directly, or orient with:

```text
/simready
```

Example tool calls:

```json
{
  "tool": "simready_inspect",
  "args": {
    "asset_id": "crate_yellow_a07"
  }
}
```

```json
{
  "tool": "simready_compose",
  "args": {
    "asset_ids": ["crate_yellow_a07", "powerTool_drill_a01"],
    "support_asset_id": "pallet_a01",
    "scene_name": "workcell_01",
    "payload_limit_kg": 5,
    "grasp_target_asset_id": "crate_yellow_a07"
  }
}
```

Then open `/simready-studio` in Hermes Desktop to inspect the latest composed scene.

## Data and output files

The plugin stores its state only under its plugin data directory, normally:

```text
~/.hermes/plugin-data/hermes-simready-studio/
```

Development and tests can override that root with `SIMREADY_HOME`.

Stored files include:

- a SQLite cache of measured asset profiles,
- `latest_scene.json`,
- generated `.usda` scenes,
- generated attribution CSV files,
- candidate packaging manifests produced by `simready_upgrade`.

Generated USD files reference the public SimReady dataset URLs; they do not copy texture or geometry payloads into the scene file.

## Offline and degraded behaviour

Search uses the bundled asset index and does not require network access. Inspection and composition need network access for uncached profiles. Cached profiles can be reused when the network fails, and the response marks the result as stale or degraded where appropriate.

Bounding-box measurement requires `usd-core`. Without it, the plugin still returns the ASCII physics profile but reports the bounding box as unavailable instead of estimating it.

## Security and privacy disclosure

Rule 13 disclosure for catalogue review:

- **Network calls:** the plugin makes HTTPS requests only to `huggingface.co` by default, plus same-family redirect hosts such as `*.hf.co`; requests are byte-capped and redirect hosts are allowlisted.
- **Reads outside plugin data:** none; user-supplied upgrade meshes must be placed inside the plugin data area before use.
- **Writes outside plugin data:** none; all cache, scene, export, and manifest writes are confined to the plugin data directory.
- **Shell commands:** none; the plugin does not spawn shell commands or background processes.
- **Stored credentials:** none; the plugin reads no `.env`, keychain, browser profile, Hermes `auth.json`, or other credential store.
- **Telemetry and usage reporting:** none; there is no analytics, tracking, or opt-out telemetry.
- **Self-updating code:** none; the plugin does not download or replace its own code. Updates are controlled by Hermes and the catalogue SHA-pinning process.

Additional controls:

- Asset IDs, scene names, output names, and mesh names are validated before use in URLs, SQL, file paths, or USD text.
- Remote JSON is byte- and depth-capped before parsing.
- Geometry downloads are capped before the response body is read.
- SQL statements are parameterised.
- The Desktop surface uses the public Desktop SDK surface rather than patching Hermes core UI.

## Scope and limitations

This plugin is not a physics simulator, renderer, CAD converter, or replacement for Isaac Sim. It computes static geometry and mass properties, writes a starting OpenUSD composition, and leaves simulation to a USD-compatible runtime.

It does not claim SimReady certification or conformance for generated scenes or upgraded meshes. `simready_upgrade` labels its output as a candidate calibrated from a reference asset.

Robot payload limits are evaluated only when explicitly declared by the caller. The dataset does not provide authoritative robot payload ratings, gripper compatibility, or complete joint-limit metadata.

## Development

Create the development environment:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install usd-core==26.11 pytest ruff openapi-spec-validator fastapi httpx2
```

Run checks:

```bash
.venv/bin/python -m pytest -m "not live" -q
.venv/bin/ruff check .
.venv/bin/ruff format --check .
node --check desktop/plugin.js
hermes plugins doctor . --ci
```

The test suite includes offline fixtures for the Hugging Face responses, ASCII USD parsing, layout, composition, security invariants, route contracts, Desktop static checks, and USD round-trip behaviour. Tests marked `live` touch the real Hugging Face endpoint and are excluded from the normal offline run.

## Attribution

NVIDIA SimReady assets are subject to the dataset's CC-BY-4.0 licence terms. `simready_compose` writes an attribution CSV beside each generated scene with the asset IDs, licence information, source URLs, and package hashes available to the plugin.

## Licence

MIT. See `plugin.yaml` and `pyproject.toml` for the declared package metadata.
