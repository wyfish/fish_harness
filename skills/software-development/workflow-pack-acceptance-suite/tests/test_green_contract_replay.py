"""Late regression: green-contract evidence must be replayed, not merely asserted."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]
VALIDATOR = PACK / "final-verification/scripts/green_contract_validator.py"


def run_validator(tmp_path: Path, command: list[str]) -> subprocess.CompletedProcess:
    from test_green_contract_validator import _test_evidence
    evidence = tmp_path / ".hermes/state/evidence.json"
    _test_evidence(evidence)
    data = json.loads(evidence.read_text())
    data["command"] = command or data["command"]
    evidence.write_text(json.dumps(data))
    return subprocess.run(
        [sys.executable, "-B", str(VALIDATOR), "--required", "L2", "--test-output", str(evidence),
         "--candidate-root", str(tmp_path)],
        text=True, capture_output=True, check=False, cwd=tmp_path,
    )


def test_nonexistent_declared_command_cannot_satisfy_green_contract(tmp_path: Path) -> None:
    result = run_validator(tmp_path, ["definitely-not-executed"])
    assert result.returncode == 1
    assert json.loads(result.stdout)["verdict"] == "UNSATISFIED"


def test_declared_command_that_fails_on_replay_is_rejected(tmp_path: Path) -> None:
    result = run_validator(tmp_path, [sys.executable, "-c", "raise SystemExit(7)"])
    assert result.returncode == 1
    assert "replay" in result.stdout.lower()


def test_successful_replay_can_satisfy_l2(tmp_path: Path) -> None:
    result = run_validator(tmp_path, [])
    assert result.returncode == 0, result.stdout + result.stderr
