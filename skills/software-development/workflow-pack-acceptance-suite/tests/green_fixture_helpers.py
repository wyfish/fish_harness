"""Small shared fixture builder; evidence is captured by real runner execution."""
import sys
from pathlib import Path

DEFAULT_SOURCE = '''import unittest
from app import value
class CandidateTests(unittest.TestCase):
    def test_first_candidate_assertion(self): self.assertEqual(value, 1)
    def test_second_candidate_assertion(self): self.assertGreater(value, 0)
    def test_third_candidate_assertion(self): self.assertIsInstance(value, int)
'''

SOURCE_CONTRACT = '''import unittest
from source import VALUE
class CandidateContractTests(unittest.TestCase):
    def test_value_matches_specification(self): self.assertEqual(VALUE, 1)
    def test_value_has_integer_type(self): self.assertIsInstance(VALUE, int)
    def test_value_retains_positive_contract(self): self.assertGreater(VALUE, 0)
'''


def candidate_command(root, source=None, module='test_candidate_fixture'):
    root = Path(root)
    path = root / (module + '.py')
    content = DEFAULT_SOURCE if source is None else source
    if not path.exists() or path.read_text() != content:
        path.write_text(content)
    return [sys.executable, '-B', '-m', 'unittest', '-v', module]


def capture_runner(command, root, state=None, *, candidate_root=None):
    """Capture current native API results, including identities, in the real run."""
    import importlib.util
    root = Path(root).resolve()
    state = Path(state).resolve() if state is not None else root / '.hermes/state'
    script = Path(__file__).resolve().parents[2] / 'final-verification/scripts/green_contract_validator.py'
    spec = importlib.util.spec_from_file_location('green_fixture_capture', script)
    assert spec and spec.loader
    validator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validator)
    return validator._replay_runner(command, root, state, candidate_root=candidate_root)


def configure_scope(root, state, command):
    """Fixture plan declares accepted whole-directory runners, not report scope."""
    import json
    root, state = Path(root).resolve(), Path(state).resolve()
    path = state / 'plan.json'
    plan = json.loads(path.read_text()) if path.exists() else dict(
        approval_state='approved', approved_by='fixture-request-owner', implementer_id='fixture-builder',
        plan_revision='fixture-r1', acceptance_criteria=[dict(id='AC1', text='Candidate contract', source_ref='spec.md')])
    if not (state / 'spec.md').exists():
        (state / 'spec.md').write_text('Accepted fixture request: all candidate assertions must hold.\n')
    plan['verification_scope'] = dict(
        packages=[dict(id='fixture-package', command=command, cwd=str(root), test_root='.')],
        workspace=dict(command=command, cwd=str(root)), cross_package_checks=[])
    path.write_text(json.dumps(plan))


def capture_evidence(path, root, command, state=None, *, cwd=None):
    """Real independent history/current capture with retained bytes and identity."""
    import hashlib
    import json
    import uuid
    from datetime import datetime, timezone
    from route_contracts import dependency_context, FINGERPRINT_VERSION
    from gate_enforcer import compute_candidate_fingerprint
    root = Path(root).resolve(); path = Path(path)
    state = Path(state).resolve() if state is not None else path.parent.resolve()
    cwd = Path(cwd).resolve() if cwd is not None else root
    started = datetime.now(timezone.utc).isoformat()
    completed, machine = capture_runner(command, cwd, state, candidate_root=root)
    output = completed.stdout + completed.stderr
    raw = path.with_suffix('.raw'); raw.write_text(output)
    data = dict(command=command, cwd=str(cwd), candidate_root=str(root), state_dir=str(state),
                exit_code=completed.returncode, output=output, machine=machine,
                candidate_fingerprint=compute_candidate_fingerprint(root, state),
                dependency_context=dependency_context(), fingerprint_version=FINGERPRINT_VERSION,
                execution_id=str(uuid.uuid4()), started_at=started, completed_at=datetime.now(timezone.utc).isoformat(),
                output_ref=raw.relative_to(state).as_posix(), output_sha256=hashlib.sha256(raw.read_bytes()).hexdigest(),
                output_normalization='runner-elapsed-v1')
    if machine is not None:
        data.update(tests_total=machine['total'], tests_passed=machine['passed'], tests_failed=machine['failed'])
    path.write_text(json.dumps(data))
    return data
