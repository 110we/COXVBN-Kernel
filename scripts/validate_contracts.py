#!/usr/bin/env python3
"""Validate COXVBN-system component registry and JSON schemas (zero external deps)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    json_files = [
        ROOT / "components" / "registry.json",
        ROOT / "contracts" / "component-manifest.schema.json",
        ROOT / "contracts" / "event-envelope.schema.json",
    ]
    for path in json_files:
        if not path.is_file():
            print(f"[FAIL] Missing required contract file: {path}", file=sys.stderr)
            return 1
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            print(f"[FAIL] Expected JSON object in {path}", file=sys.stderr)
            return 1

    registry = json.loads((ROOT / "components" / "registry.json").read_text(encoding="utf-8"))
    components = registry.get("components")
    if not isinstance(components, list) or not components:
        print("[FAIL] components/registry.json must contain a non-empty 'components' array", file=sys.stderr)
        return 1

    seen_ids: set[str] = set()
    for item in components:
        cid = item.get("component_id")
        if not cid or cid in seen_ids:
            print(f"[FAIL] Invalid or duplicate component_id: {cid!r}", file=sys.stderr)
            return 1
        seen_ids.add(cid)
        for field in ("repository", "default_branch", "visibility", "role", "status", "integration"):
            if not item.get(field):
                print(f"[FAIL] Component {cid!r} missing required field {field!r}", file=sys.stderr)
                return 1

    print(f"[OK] Validated {len(json_files)} JSON contract files and {len(components)} registered components.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
