"""Build the shipped asset index by walking the Hugging Face tree API.

Follows ``Link: rel="next"`` headers (never builds a cursor), keeps top-level
directories only, derives ``category`` from the id prefix, sorts by id, and
writes ``{"source_revision", "retrieved_at", "count", "assets"}``.

Usage::

    python scripts/build_index.py --endpoint https://huggingface.co \
        --out data/assets.json --limit 1000
"""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import Request, urlopen

_LINK_RE = re.compile(r'<([^>]+)>;\s*rel="next"')
_DEFAULT_LIMIT = 1000


def _fetch(url):
    req = Request(url, headers={"User-Agent": "hermes-simready-studio"})
    with urlopen(req, timeout=15.0) as response:
        body = response.read()
        link = response.headers.get("Link", "")
        etag = response.headers.get("ETag", "")
        date = response.headers.get("Date", "")
    return body, link, etag, date


def _category(asset_id):
    return asset_id.split("_", 1)[0] if "_" in asset_id else asset_id


def build(
    endpoint, limit=_DEFAULT_LIMIT, out=None, dry_run=False, retrieved_at=None, source_revision=None
):
    """Walk the tree API and return the index dict (optionally writing it)."""
    assets = []
    next_url = f"{endpoint.rstrip('/')}/api/datasets/nvidia/simready-assets/tree/main"
    params = f"?recursive=false&limit={limit}"
    revision = source_revision
    if retrieved_at is not None:
        retrieved = retrieved_at
    else:
        retrieved = None
    seen = set()
    while next_url:
        body, link, etag, date = _fetch(next_url + params)
        params = ""  # cursor is carried in the Link URL from page 2 on
        page = json.loads(body)
        if etag and revision is None:
            tag = etag[2:] if etag.startswith("W/") else etag
            revision = tag.strip('"')
        if retrieved is None:
            retrieved = date
        for entry in page:
            if entry.get("type") != "directory":
                continue
            aid = entry["path"]
            if aid in seen:
                continue
            seen.add(aid)
            assets.append(
                {
                    "id": aid,
                    "category": _category(aid),
                    "dataset_url": (
                        f"{endpoint.rstrip('/')}/datasets/nvidia/simready-assets/tree/main/{aid}"
                    ),
                }
            )
        m = _LINK_RE.search(link)
        next_url = m.group(1) if m else None
    if retrieved is None:
        retrieved = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    assets.sort(key=lambda a: a["id"])
    index = {
        "source_revision": revision or "",
        "retrieved_at": retrieved,
        "count": len(assets),
        "assets": assets,
    }
    if not dry_run and out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        tmp = out + ".tmp"
        Path(tmp).write_text(json.dumps(index, indent=2) + "\n")
        os.replace(tmp, out)
    return index


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the SimReady asset index")
    parser.add_argument("--endpoint", default="https://huggingface.co")
    parser.add_argument("--out", required=True)
    parser.add_argument("--limit", type=int, default=_DEFAULT_LIMIT)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    index = build(args.endpoint, limit=args.limit, out=args.out, dry_run=args.dry_run)
    print(f"indexed {index['count']} assets -> {args.out}")


if __name__ == "__main__":
    main()
