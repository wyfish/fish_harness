#!/usr/bin/env python3
"""Validate and print the machine-readable Multi-Agent capability matrix."""
from __future__ import annotations

import json
import sys
from pathlib import Path

SHARED_ROOT = Path(__file__).resolve().parents[1]
PACK_ROOT = SHARED_ROOT.parent
MATRIX = SHARED_ROOT / "capability-matrix.json"
ALLOWED = {"SUPPORTED", "SUPPORTED_WITH_FRESH_EVIDENCE", "SUPPORTED_WITH_CONFIG", "PROTOCOL_REQUIRED", "PARTIAL", "DOCUMENTED_ONLY", "NOT_PROVIDED"}

def main() -> int:
    try:
        data = json.loads(MATRIX.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"verdict":"ERROR", "error":str(exc)}))
        return 2
    items = data.get("capabilities")
    errors = []
    if data.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    if not isinstance(items, list) or not items:
        errors.append("capabilities must be non-empty list")
    ids = set()
    for item in items or []:
        for key in ("id", "status", "layer", "evidence"):
            if not item.get(key): errors.append(f"missing {key}")
        if item.get("id") in ids: errors.append(f"duplicate id: {item.get('id')}")
        ids.add(item.get("id"))
        if item.get("status") not in ALLOWED: errors.append(f"invalid status: {item.get('status')}")
    result = {"verdict": "PASS" if not errors else "FAIL", "pack_version": data.get("pack_version"), "capability_count": len(items or []), "errors": errors, "capabilities": items or []}
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if not errors else 1

if __name__ == "__main__": sys.exit(main())
