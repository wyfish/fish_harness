#!/usr/bin/env python3
"""Regenerate candidate-bound execution evidence for review/final gates.

Captures genuine executions of: compileall, runtime probe (`fish run`), and
the full unittest suite. Evidence files live in .hermes/state/evidence/ and
are excluded from the candidate fingerprint by the workflow pack.
"""
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATE = ROOT / ".hermes/state"
EVIDENCE = STATE / "evidence"
PACK_SCRIPTS = "/Users/yuwang/.hermes/skills/software-development/workflow-shared-references/scripts"
sys.path.insert(0, PACK_SCRIPTS)
import gate_enforcer  # noqa: E402

for cache in list(ROOT.rglob("__pycache__")):
    if cache.is_dir():
        shutil.rmtree(cache)
fingerprint = gate_enforcer.compute_candidate_fingerprint(ROOT, STATE)
EVIDENCE.mkdir(parents=True, exist_ok=True)


def run(command):
    proc = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=300)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def record(name, command, code, output, extra=None):
    raw_name = f"{name}.raw"
    (EVIDENCE / raw_name).write_text(output)
    payload = {
        "candidate_fingerprint": fingerprint,
        "exit_code": code,
        "command": command,
        "output_ref": f"evidence/{raw_name}",
        "output_sha256": hashlib.sha256(output.encode()).hexdigest(),
    }
    payload.update(extra or {})
    (EVIDENCE / f"{name}.json").write_text(json.dumps(payload, indent=2) + "\n")
    return payload


compile_cmd = ["python3.11", "-m", "compileall", "src", "tests"]
code, out = run(compile_cmd)
record("compile", compile_cmd, code, out)

probe_home = "/Users/yuwang/.hermes/cache/scratch/fish-review-home"
runtime_cmd = ["./fish", "run", "runtime-probe", "--provider", "echo",
               "--cwd", str(ROOT), "--home", probe_home]
code, out = run(runtime_cmd)
record("runtime", runtime_cmd, code, out)

test_cmd = ["python3.11", "-m", "unittest", "discover", "-s", "tests", "-v"]
code, out = run(test_cmd)
ran = [line for line in out.splitlines() if line.startswith("Ran ")]
record("automated-checks", test_cmd, code, out, {"tests_line": ran[-1] if ran else ""})

for cache in list(ROOT.rglob("__pycache__")):
    if cache.is_dir():
        shutil.rmtree(cache)

final = gate_enforcer.compute_candidate_fingerprint(ROOT, STATE)
print(json.dumps({"candidate_fingerprint": final, "stable": final == fingerprint,
                  "tests": ran[-1] if ran else "", "compile": code}))
