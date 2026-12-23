"""Business AC3 and narrow AC4 regressions with actual candidate runners."""
from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from test_final_green_closure_repair import lawful_full_state
import green_fixture_helpers as fixtures
from test_route_contract_enforcement import _lane_event

PACK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACK / "workflow-shared-references/scripts"))
import archive_ledger as archive
import gate_enforcer as gate

spec = importlib.util.spec_from_file_location(
    "business_archive_green", PACK / "final-verification/scripts/green_contract_validator.py")
assert spec and spec.loader
green = importlib.util.module_from_spec(spec)
spec.loader.exec_module(green)


@pytest.fixture
def marked_full(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    source = (
        'from pathlib import Path\n' + fixtures.SOURCE_CONTRACT.replace(
            'self.assertEqual(VALUE, 1)',
            "self.assertEqual(VALUE, 1); marker = Path('.hermes/state/runner-markers.txt'); marker.write_text(marker.read_text() + 'run\\n' if marker.exists() else 'run\\n'); self.assertFalse(Path('.hermes/state/fail-runner').exists())")
    )
    monkeypatch.setattr(fixtures, "SOURCE_CONTRACT", source)
    state = lawful_full_state(tmp_path, monkeypatch)
    (state / "runner-markers.txt").unlink()
    return tmp_path, state


def runs(state):
    marker = state / "runner-markers.txt"
    return len(marker.read_text().splitlines()) if marker.exists() else 0


def test_archive_reuses_only_the_direct_successful_green(marked_full):
    root, state = marked_full
    fingerprint, verification = archive.archive_precheck("full", state, root)
    assert fingerprint == verification["candidate_fingerprint"]
    # One invocation replays the identical full runner once; collection runs no tests.
    assert runs(state) == 1


def test_each_independent_archive_call_reexecutes_green(marked_full):
    root, state = marked_full
    archive.archive_precheck("full", state, root)
    first = runs(state)
    archive.archive_precheck("full", state, root)
    assert (first, runs(state)) == (1, 2)


def test_actual_assertion_failure_blocks_archive_and_next_call_replays(marked_full):
    root, state = marked_full
    # This state-only switch preserves the recorded candidate and disk PASS.
    (state / "fail-runner").touch()
    with pytest.raises(ValueError, match="Archive gate precheck failed"):
        archive.archive_precheck("full", state, root)
    first = runs(state)
    # Failed provenance plus the first failed workspace stops further workspaces.
    assert first == 1
    with pytest.raises(ValueError, match="Archive gate precheck failed"):
        archive.archive_precheck("full", state, root)
    assert runs(state) == first + 1
    (state / "fail-runner").unlink()
    archive.archive_precheck("full", state, root)
    assert runs(state) == first + 2


def test_forged_disk_satisfied_cannot_skip_real_failed_runner(marked_full):
    root, state = marked_full
    for name in ("green.json", "workspace-cache.json"):
        (state / name).write_text(json.dumps({
            "verdict": "SATISFIED", "status": "PASS",
            "candidate_fingerprint": gate.compute_candidate_fingerprint(root, state),
            "lane_id": "final-closure-full", "final_green_replay": True,
        }))
    (state / "fail-runner").touch()
    result = archive.record_change("forged-pass", "full", state, root / ".hermes/archive", candidate_root=root)
    assert "error" in result and "Archive gate precheck failed" in result["error"]
    assert runs(state) == 1
    assert not (root / ".hermes/archive/manifest.json").exists()


def test_candidate_drift_still_blocks_archive(marked_full):
    root, state = marked_full
    (root / "source.py").write_text("VALUE = 2\n")
    with pytest.raises(ValueError, match="Archive gate precheck failed"):
        archive.archive_precheck("full", state, root)


@pytest.mark.parametrize("field", ["route", "candidate_root", "state_dir", "candidate_fingerprint", "lane_id"])
def test_mismatched_direct_replay_context_does_not_authorize_skip(marked_full, monkeypatch, field):
    root, state = marked_full
    actual_check = gate.check_gates

    def altered_context(*args, **kwargs):
        result = actual_check(*args, **kwargs)
        assert result["valid"], result["errors"]
        result = copy.deepcopy(result)
        context = result.get("final_green_replay")
        if context:
            if field == "lane_id":
                context["verification"]["lane_id"] = "other-lane"
            else:
                context[field] = "other-context"
        return result

    monkeypatch.setattr(gate, "check_gates", altered_context)
    archive.archive_precheck("full", state, root)
    assert runs(state) == 2


def test_route_without_gate_green_retains_necessary_archive_replay(marked_full):
    root, state = marked_full
    _lane_event("fast", root)
    plan = json.loads((state / "plan.json").read_text())
    plan.update(route="fast", mode="normal")
    (state / "plan.json").write_text(json.dumps(plan))
    verification = json.loads((state / "verification.json").read_text())
    verification.update(required_level="L1", observed_level="L1")
    (state / "verification.json").write_text(json.dumps(verification))
    (state / "fast-verification.json").write_text(json.dumps({
        "mode": "normal", "observed_level": "L1", "verdict": "SATISFIED",
        "candidate_fingerprint": verification["candidate_fingerprint"],
        "execution_ref": "automated/test-evidence.json",
    }))
    result = gate.check_gates("fast", state, root)
    assert result["valid"], result["errors"]
    assert runs(state) == 0
    archive.archive_precheck("fast", state, root)
    assert runs(state) == 1


@pytest.mark.parametrize("message,locale", [
    ("retry policy is configured with zero pending operations", "en"),
    ("重试策略已配置，没有发生重试", "zh"),
])
def test_ordinary_retry_wording_is_not_flaky_proof(tmp_path, monkeypatch, message, locale):
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    state = tmp_path / ".hermes/state"
    state.mkdir(parents=True)
    (tmp_path / "source.py").write_text("VALUE = 1\n")
    source = fixtures.SOURCE_CONTRACT.replace("self.assertEqual(VALUE, 1)",
                                             f"print({message!r}); self.assertEqual(VALUE, 1)")
    command = fixtures.candidate_command(tmp_path, source)
    result = subprocess.run(command, cwd=tmp_path, text=True, capture_output=True, check=True)
    path = state / "tests.json"
    path.write_text(json.dumps({"output": result.stdout + result.stderr}))
    assert message in result.stdout
    assert green.check_flakes_blocked(str(path), locale=locale)[0] == "PASS"


@pytest.mark.parametrize("message,locale", [
    ("flaky test observed", "en"), ("unstable test observed", "en"),
    ("intermittent test observed", "en"), ("测试不稳定", "zh"),
])
def test_explicit_flaky_signatures_remain_blocking(tmp_path, message, locale):
    path = tmp_path / "tests.json"
    path.write_text(json.dumps({"output": message}))
    assert green.check_flakes_blocked(str(path), locale=locale)[0] == "FAIL"
