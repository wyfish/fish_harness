"""Focused technical-gate regressions; no real scanner/signing claims."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

PACK = Path(__file__).resolve().parents[2]
SCRIPT = PACK / "scripts/commercial-release-gate.py"
spec = importlib.util.spec_from_file_location("commercial_release_gate", SCRIPT)
assert spec and spec.loader
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def fixture_root(tmp_path):
    root = tmp_path / "candidate"
    root.mkdir()
    for name in gate.REQUIRED:
        (root / name).write_text("fixture only\n")
    (root / "scripts").mkdir()
    (root / "scripts/run-pack-audit.sh").write_text("exit 0\n")
    matrix = root / "workflow-shared-references/scripts"
    matrix.mkdir(parents=True)
    (matrix / "check_capability_matrix.py").write_text("raise SystemExit(0)\n")
    return root


@pytest.mark.parametrize("status", ["AVAILABLE", "NOT_VERIFIED", "FAIL", "UNKNOWN", "pass", None, 0, True])
def test_only_exact_pass_is_accepted(status):
    assert gate.release_verdict([{"id": "fixture", "status": status}]) == "NOT_READY"


def test_strict_pass_and_malformed_results():
    assert gate.release_verdict([{"status": "PASS"}]) == "PASS"
    for checks in ([], [{}], [None], ["PASS"]):
        assert gate.release_verdict(checks) == "NOT_READY"


@pytest.mark.parametrize("available", [True, False])
def test_real_cli_no_scan_evidence_is_not_ready(tmp_path, available):
    root = fixture_root(tmp_path)
    tools = tmp_path / "tools"
    tools.mkdir()
    marker = tmp_path / "scanner-executed"
    for name in ("pip-audit", "gitleaks", "syft", "cosign"):
        tool = tools / name
        tool.write_text(f"#!/bin/sh\nprintf executed >> '{marker}'\nexit 0\n")
        tool.chmod(0o755)
    bash = tools / "bash"
    bash.symlink_to("/bin/bash")
    output = tmp_path / "result.json"
    env = {**os.environ, "PATH": str(tools) if available else "/nonexistent", "PYTHONDONTWRITEBYTECODE": "1"}
    if not available:
        # Bash is needed for the existing audit command, but no scanner exists.
        env["PATH"] = str(tmp_path / "bash-only")
        Path(env["PATH"]).mkdir()
        (Path(env["PATH"]) / "bash").symlink_to("/bin/bash")
    proc = subprocess.run([sys.executable, "-B", str(SCRIPT), "--root", str(root), "--output", str(output)],
                          cwd=tmp_path, env=env, text=True, capture_output=True)
    result = json.loads(proc.stdout)
    assert proc.returncode != 0, result
    assert result["verdict"] == "NOT_READY"
    assert json.loads(output.read_text()) == result
    checks = {c["id"]: c for c in result["checks"]}
    assert set(checks) == {*(f"legal:{n}" for n in gate.REQUIRED), "pack-audit", "capability-matrix",
                           "dependency-scan", "secret-scan", "sbom", "artifact-signing", "release-fingerprint"}
    for name in ("dependency-scan", "secret-scan", "sbom", "artifact-signing"):
        assert checks[name]["status"] == "NOT_VERIFIED"
        assert checks[name]["available"] is available
    assert not marker.exists(), "Discovery must not be represented as a scanner execution"


@pytest.mark.parametrize("error", [OSError("cannot launch"), subprocess.TimeoutExpired(["fixture"], 120)])
def test_command_exception_still_emits_fail_closed_json(tmp_path, monkeypatch, capsys, error):
    root = fixture_root(tmp_path)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--root", str(root)])
    monkeypatch.setattr(gate, "run", lambda *args: (_ for _ in ()).throw(error))
    assert gate.main() != 0
    result = json.loads(capsys.readouterr().out)
    assert result["verdict"] == "NOT_READY"
    for check in result["checks"]:
        if check["id"] in ("pack-audit", "capability-matrix"):
            assert check["status"] == "NOT_VERIFIED"


@pytest.mark.parametrize("failure", ["discovery", "fingerprint"])
def test_evidence_io_errors_emit_not_ready_json(tmp_path, monkeypatch, capsys, failure):
    root = fixture_root(tmp_path)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--root", str(root)])
    if failure == "discovery":
        monkeypatch.setattr(gate.shutil, "which", lambda *args: (_ for _ in ()).throw(OSError("discovery denied")))
    else:
        monkeypatch.setattr(Path, "read_bytes", lambda *args: (_ for _ in ()).throw(OSError("fingerprint unreadable")))
    assert gate.main() == 1
    result = json.loads(capsys.readouterr().out)
    assert result["verdict"] == "NOT_READY"
    checks = {c["id"]: c for c in result["checks"]}
    assert checks["dependency-scan" if failure == "discovery" else "release-fingerprint"]["status"] == "NOT_VERIFIED"


def test_real_cli_failed_command_is_not_ready(tmp_path):
    root = fixture_root(tmp_path)
    (root / "scripts/run-pack-audit.sh").write_text("exit 7\n")
    proc = subprocess.run([sys.executable, "-B", str(SCRIPT), "--root", str(root)],
                          cwd=tmp_path, text=True, capture_output=True)
    result = json.loads(proc.stdout)
    assert proc.returncode == 1
    assert result["verdict"] == "NOT_READY"
    assert next(c for c in result["checks"] if c["id"] == "pack-audit")["status"] == "FAIL"
