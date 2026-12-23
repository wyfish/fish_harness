"""Supply-chain checks: dependency license inventory and tree integrity manifest.

Usage:
  python3.11 scripts/supply_chain_check.py --check
  python3.11 scripts/supply_chain_check.py --write-manifest [--sign]
  python3.11 scripts/supply_chain_check.py --verify

Signing uses HMAC-SHA256 with env ``FISH_SUPPLY_CHAIN_KEY`` (never logged).
License parsing reads apps/desktop/package-lock.json and package.json; the
Python project declares zero third-party runtime dependencies.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "supply-chain-manifest.json"
TREE_ROOTS = ("src", "scripts", "apps/desktop/src", "apps/desktop/electron")
DENY_LICENSES = ("GPL", "AGPL", "SSPL", "BUSL", "Commons-Clause", "Elastic-2.0")
PERMISSIVE_MARKERS = ("MIT", "ISC", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause",
                      "0BSD", "Python-2.0", "BlueOak-1.0.0", "CC0-1.0", "Unlicense",
                      "MPL-2.0", "Zlib")


def _sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_manifest(roots=TREE_ROOTS) -> dict:
    files: dict[str, str] = {}
    for root_name in roots:
        root = ROOT / root_name
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(ROOT).as_posix()
            if "/__pycache__/" in f"/{rel}/" or rel.endswith(".pyc"):
                continue
            if "node_modules/" in rel or "/dist/" in f"/{rel}":
                continue
            files[rel] = _sha256_file(path)
    aggregate = hashlib.sha256(
        "\n".join(f"{name}:{digest}" for name, digest in sorted(files.items())).encode("utf-8")
    ).hexdigest()
    return {"version": 1, "file_count": len(files), "aggregate_sha256": aggregate,
            "files": files}


def sign_manifest(manifest: dict, key: str) -> str:
    body = json.dumps({k: v for k, v in manifest.items() if k != "signature"},
                      ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hmac.new(str(key).encode("utf-8"), body, hashlib.sha256).hexdigest()


def _license_of(pkg: dict) -> str:
    lic = pkg.get("license")
    if isinstance(lic, str):
        return lic
    if isinstance(lic, dict):
        return str(lic.get("type") or "")
    licenses = pkg.get("licenses")
    if isinstance(licenses, list):
        values = []
        for item in licenses:
            if isinstance(item, dict):
                values.append(str(item.get("type") or ""))
            elif isinstance(item, str):
                values.append(item)
        return " OR ".join(v for v in values if v)
    return ""


def license_inventory() -> dict:
    direct: list[dict] = []
    lock_rows: list[dict] = []
    lock_path = ROOT / "apps" / "desktop" / "package-lock.json"
    pkg_path = ROOT / "apps" / "desktop" / "package.json"
    direct_names: set[str] = set()
    if pkg_path.is_file():
        pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
        for section in ("dependencies", "devDependencies"):
            for name, version in (pkg.get(section) or {}).items():
                direct_names.add(name)
                direct.append({"name": name, "declared": version, "scope": section})
    if lock_path.is_file():
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        packages = lock.get("packages") if isinstance(lock.get("packages"), dict) else {}
        for path, info in packages.items():
            if not isinstance(info, dict) or not path.startswith("node_modules/"):
                continue
            name = path.split("node_modules/", 1)[-1]
            lic = _license_of(info)
            lock_rows.append({"name": name, "version": info.get("version", ""),
                              "license": lic or "UNKNOWN",
                              "direct": name in direct_names})
    by_name = {row["name"]: row for row in lock_rows}
    for row in direct:
        row["license"] = by_name.get(row["name"], {}).get("license", "UNKNOWN")
    denied = [row for row in lock_rows
              if row["license"] != "UNKNOWN"
              and any(marker.lower() in row["license"].lower() for marker in DENY_LICENSES)]
    unknown = [row for row in lock_rows if row["license"] == "UNKNOWN"]
    return {"python_runtime_dependencies": [],
            "project_license": "MIT",
            "desktop_direct": direct,
            "desktop_packages": len(lock_rows),
            "denied_licenses": denied,
            "unknown_licenses": len(unknown),
            "passed": not denied and all(row["license"] != "UNKNOWN" for row in direct)}


def main() -> int:
    parser = argparse.ArgumentParser(description="supply-chain license and integrity checks")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--write-manifest", action="store_true")
    parser.add_argument("--sign", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report: dict = {"license": license_inventory()}
    exit_code = 0
    if args.write_manifest or args.sign:
        manifest = tree_manifest()
        key = os.environ.get("FISH_SUPPLY_CHAIN_KEY", "")
        if args.sign:
            if not key:
                report["signing_error"] = "FISH_SUPPLY_CHAIN_KEY not set"
                exit_code = 1
            else:
                manifest["signature"] = sign_manifest(manifest, key)
                manifest["signature_alg"] = "hmac-sha256"
        MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
        report["manifest"] = {"path": str(MANIFEST_PATH),
                              "aggregate_sha256": manifest["aggregate_sha256"],
                              "file_count": manifest["file_count"],
                              "signed": bool(manifest.get("signature"))}
    if args.verify:
        if not MANIFEST_PATH.is_file():
            report["verify"] = {"ok": False, "error": "manifest missing"}
            exit_code = 1
        else:
            stored = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            current = tree_manifest()
            ok = stored.get("aggregate_sha256") == current.get("aggregate_sha256")
            key = os.environ.get("FISH_SUPPLY_CHAIN_KEY", "")
            sig_ok = True
            if stored.get("signature"):
                sig_ok = bool(key) and hmac.compare_digest(
                    str(stored.get("signature")),
                    sign_manifest({k: v for k, v in stored.items() if k not in ("signature", "signature_alg")}, key))
            report["verify"] = {"ok": bool(ok and sig_ok),
                                "aggregate_sha256": current.get("aggregate_sha256"),
                                "signature_ok": bool(sig_ok)}
            if not (ok and sig_ok):
                exit_code = 1
    if args.check and not report["license"]["passed"]:
        exit_code = 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
