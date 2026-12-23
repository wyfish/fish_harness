#!/usr/bin/env python3
"""Commercial hard-gate checker for the software-development pack release surface."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

REQUIRED = ("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md", "SECURITY.md", "pack-support.yaml")

def run(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, timeout=120)

def command_check(check_id, cmd, cwd):
    try:
        return {"id": check_id, "status": "PASS" if run(cmd, cwd).returncode == 0 else "FAIL"}
    except (OSError, subprocess.SubprocessError) as exc:
        return {"id": check_id, "status": "NOT_VERIFIED", "reason": str(exc)}

def release_verdict(checks):
    return "PASS" if checks and all(isinstance(c, dict) and c.get("status") == "PASS" for c in checks) else "NOT_READY"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path.cwd())
    ap.add_argument("--output", type=Path)
    args = ap.parse_args(); root = args.root.resolve(); checks=[]
    for name in REQUIRED:
        try:
            checks.append({"id":f"legal:{name}", "status":"PASS" if (root/name).is_file() and (root/name).stat().st_size else "FAIL"})
        except OSError as exc:
            checks.append({"id":f"legal:{name}", "status":"NOT_VERIFIED", "reason":str(exc)})
    checks.append(command_check("pack-audit", ["bash", str(root/"scripts/run-pack-audit.sh")], root))
    matrix = root/"workflow-shared-references/scripts/check_capability_matrix.py"
    checks.append(command_check("capability-matrix", [sys.executable, str(matrix)], root))
    for check_id, tool in (("dependency-scan", "pip-audit"), ("secret-scan", "gitleaks"),
                           ("sbom", "syft"), ("artifact-signing", "cosign")):
        reason = "Tool discovery only; no executed scan, artifact or trust-verification evidence is consumed."
        try:
            available = shutil.which(tool) is not None
        except OSError as exc:
            available = None
            reason = str(exc)
        checks.append({"id": check_id, "status": "NOT_VERIFIED", "tool": tool,
                       "available": available, "reason": reason})
    try:
        material = sorted(p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts and ".hermes/state" not in str(p))
        h=hashlib.sha256()
        for p in material: h.update(str(p.relative_to(root)).encode()); h.update(p.read_bytes())
        checks.append({"id":"release-fingerprint", "status":"PASS", "sha256":h.hexdigest()})
    except OSError as exc:
        checks.append({"id":"release-fingerprint", "status":"NOT_VERIFIED", "reason":str(exc)})
    verdict = release_verdict(checks)
    result={"verdict":verdict,"root":str(root),"checks":checks}
    text=json.dumps(result,indent=2,ensure_ascii=False)+"\n"; print(text,end="")
    if args.output: args.output.write_text(text)
    return 0 if verdict == "PASS" else 1
if __name__ == "__main__": sys.exit(main())
