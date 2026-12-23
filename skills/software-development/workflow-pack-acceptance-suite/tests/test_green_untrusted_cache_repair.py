"""Disk workspace caches are hints, never proof that commands were replayed."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from green_fixture_helpers import candidate_command, capture_runner

PACK = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "green_untrusted_cache_repair", PACK / "final-verification/scripts/green_contract_validator.py"
)
assert spec and spec.loader
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


def _reports(tmp_path, command, output=None, output_transform=None):
    state = tmp_path / ".hermes/state"
    state.mkdir(parents=True)
    (tmp_path / "app.py").write_text("value = 1\n")
    result, machine = capture_runner(command, tmp_path, state)
    if output is None:
        output = result.stdout + result.stderr
    if output_transform is not None:
        output = output_transform(output)
    fingerprint = validator.compute_candidate_fingerprint(tmp_path, state)
    reports, keys = [], []
    for name in ("one.json", "two.json"):
        evidence = dict(command=command, cwd=str(tmp_path), candidate_fingerprint=fingerprint,
                        exit_code=0, output=output, output_normalization="runner-elapsed-v1", machine=machine,
                        dependency_context=validator.dependency_context(),
                        fingerprint_version=validator.FINGERPRINT_VERSION)
        report = state / name
        report.write_text(json.dumps(evidence))
        payload = [hashlib.sha256(report.read_bytes()).hexdigest(), fingerprint,
                   str(tmp_path), str(state), command, validator.environment_digest()]
        keys.append(hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest())
        reports.append(report)
    cache = state / "cache.json"
    cache.write_text(json.dumps(dict(schema_version=2, verified_keys=keys)))
    return reports, cache


@pytest.mark.parametrize("cached", [False, True])
def test_forged_schema2_keys_cannot_authorize_exit37(tmp_path, cached):
    command = [sys.executable, "-B", "-c", "raise SystemExit(37)"]
    # Real execution proves the discrepancy; reports still self-declare success.
    assert subprocess.run(command, cwd=tmp_path, capture_output=True).returncode == 37
    reports, cache = _reports(tmp_path, command, "fabricated tests passed\n")
    status, detail = validator.check_workspace_evidence(reports, str(cache) if cached else None)
    assert status == "FAIL", detail
    assert "replay" in detail.lower()


def test_forged_cache_cannot_hide_supplied_count_mismatch(tmp_path):
    command = candidate_command(tmp_path)
    reports, cache = _reports(tmp_path, command)
    for path in reports:
        data = json.loads(path.read_text())
        data["tests_total"] = data["machine"]["total"] + 996
        path.write_text(json.dumps(data))
    assert validator.check_workspace_evidence(reports, str(cache))[0] == "FAIL"


def test_existing_cache_replays_each_report_on_every_call(tmp_path):
    marker = tmp_path / ".hermes/state/replays.txt"
    command = candidate_command(tmp_path, source="""import unittest
from pathlib import Path
from app import value


class CandidateTests(unittest.TestCase):
    def test_candidate_assertion_and_replay_marker(self):
        self.assertEqual(value, 1)
        marker = Path('.hermes/state/replays.txt')
        marker.write_text(marker.read_text() + 'run\\n' if marker.exists() else 'run\\n')
""")
    reports, cache = _reports(tmp_path, command)
    # Count validator replays only, not the original evidence capture.
    marker.unlink()
    for expected in (1, 2):
        assert validator.check_workspace_evidence(reports, str(cache))[0] == "PASS"
        assert len(marker.read_text().splitlines()) == expected
    # Preserve the historical schema, without trusting its assertions on reads.
    data = json.loads(cache.read_text())
    assert data["schema_version"] == 2
    assert len(data["verified_keys"]) == 1


@pytest.mark.parametrize("cache_content", ["not json", '{"schema_version":1,"paths":[]}',
                                           '{"schema_version":2,"verified_keys":{}}'])
def test_legacy_or_malformed_cache_does_not_suppress_replay(tmp_path, cache_content):
    command = [sys.executable, "-B", "-c", "raise SystemExit(37)"]
    reports, cache = _reports(tmp_path, command, "fabricated tests passed\n")
    cache.write_text(cache_content)
    assert validator.check_workspace_evidence(reports, str(cache))[0] == "FAIL"
