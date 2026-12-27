#!/usr/bin/env python3
"""Project the compiled Atlas registry into its canonical Pages location."""

from __future__ import annotations

import argparse
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "registry/compiled.json"
TARGET = ROOT / "site/registry.json"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail instead of writing when the projection is stale")
    args = parser.parse_args()
    if not SOURCE.is_file():
        print("compiled registry is missing: registry/compiled.json")
        return 1
    source = SOURCE.read_bytes()
    if TARGET.is_file() and TARGET.read_bytes() == source:
        print("site/registry.json matches registry/compiled.json")
        return 0
    if args.check:
        print("site/registry.json is stale; run python scripts/sync_registry_site.py")
        return 1
    TARGET.write_bytes(source)
    print("synced registry/compiled.json -> site/registry.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
