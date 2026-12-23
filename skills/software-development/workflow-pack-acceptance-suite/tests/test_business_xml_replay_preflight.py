"""Referenced XML cannot be repaired silently by the replay command."""
import importlib.util
import json
import sys
from pathlib import Path

from green_fixture_helpers import capture_runner

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('xml_preflight_green', ROOT / 'final-verification/scripts/green_contract_validator.py')
assert spec and spec.loader
green = importlib.util.module_from_spec(spec)
spec.loader.exec_module(green)


def test_invalid_explicit_xml_is_rejected_before_runner_can_overwrite_it(tmp_path, monkeypatch):
    monkeypatch.setenv('PYTHONDONTWRITEBYTECODE', '1')
    state = tmp_path / '.hermes/state'
    state.mkdir(parents=True)
    (tmp_path / 'test_candidate.py').write_text('def test_value(): assert 1 == 1\n')
    xml = state / 'explicit.xml'
    command = [sys.executable, '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', '--junitxml=' + str(xml), 'test_candidate.py']
    completed, machine = capture_runner(command, tmp_path, state)
    assert completed.returncode == 0 and machine is not None and xml.exists()
    path = state / 'report.json'
    path.write_text(json.dumps(dict(command=command, cwd=str(tmp_path), state_dir=str(state),
        candidate_fingerprint=green.compute_candidate_fingerprint(tmp_path, state),
        dependency_context=green.dependency_context(), fingerprint_version=green.FINGERPRINT_VERSION,
        exit_code=completed.returncode, output=completed.stdout + completed.stderr, machine=machine)))
    xml.write_text('deliberately malformed referenced XML')
    assert green.check_test_provenance(str(path), xml_path=str(xml), candidate_root=tmp_path, state_dir=state)[0] == 'FAIL'
    assert xml.read_text() == 'deliberately malformed referenced XML'
