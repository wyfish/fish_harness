#!/usr/bin/env python3
"""Green Contract Validator — Programmatic enforcement of the green contract.

Called by final-verification. Evaluates evidence depth against the required
green level. Returns structured JSON with SATISFIED/UNSATISFIED verdict.

Usage:
    python3 green_contract_validator.py --required L3 [--test-output PATH]
        [--base-branch main] [--recovery-ledger PATH] [--locale zh]
        [--xml PATH] [--fast-lane] [--tool-guard PATH]

Enhanced (v3.3.0):
  --xml PATH           Supplementary JUnit counts (not provenance)
  --locale zh|en       Test-runner signature locale (default: en)
  --fast-lane          Fast-route L0/L1 depth; provenance remains enforced
  --tool-guard PATH    Auto-verify lane_event exists (L1.5 integration)
  --workspace-cache    Write workspace evidence hints; commands still replay

Output (JSON):
    {"verdict": "SATISFIED|UNSATISFIED", "required_level": "L3",
     "observed_level": "L2", "fix_suggestions": [...],
     "requirements": {"test_provenance": "PASS|FAIL", ...},
     "missing": ["requirement names..."]}
"""

import argparse
import hashlib
import os
import re
import json
import shlex

import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "workflow-shared-references/scripts"))
from gate_enforcer import compute_candidate_fingerprint
from route_contracts import dependency_context, dependency_context_valid, FINGERPRINT_VERSION
from recovery_ledger import validate_recovery_ledger


def _safe_candidate_path(value, root, state):
    """Reject lexical symlinks as well as resolved escapes/excluded evidence."""
    path = Path(value)
    if not path.is_absolute() or not path.exists():
        raise ValueError('Command cwd/source must be an existing absolute candidate path')
    resolved = path.resolve()
    excluded = (state.resolve(), root / '.hermes/state', root / '.hermes/archive')
    if (not resolved.is_relative_to(root) or any(resolved.is_relative_to(p) for p in excluded)
            or any(p in {'.git', '__pycache__', '.pytest_cache', 'dist'} for p in resolved.relative_to(root).parts)):
        raise ValueError('Command cwd/source escapes candidate or belongs to excluded evidence')
    if not path.is_relative_to(root) or any(p.is_symlink() for p in [path, *path.parents] if p.is_relative_to(root)):
        raise ValueError('Symlink command cwd/source is not supported')
    return resolved


def evidence_context(evidence: dict, candidate_root=None, state_dir=None):
    """Validate declared command workspace against the actual candidate root."""
    cwd = evidence.get("cwd")
    if not isinstance(cwd, str) or not Path(cwd).is_dir():
        raise ValueError("Evidence requires existing command cwd")
    root_value = candidate_root or evidence.get("candidate_root") or cwd
    if not isinstance(root_value, (str, Path)):
        raise ValueError("candidate_root must be a path")
    root = Path(root_value).resolve()
    state_value = state_dir or evidence.get("state_dir") or root / ".hermes/state"
    if not isinstance(state_value, (str, Path)):
        raise ValueError("state_dir must be a path")
    state = Path(state_value).resolve()
    _safe_candidate_path(cwd, root, state)
    if not root.is_dir():
        raise ValueError("Candidate root must exist")
    if evidence.get("fingerprint_version") != FINGERPRINT_VERSION or not dependency_context_valid(evidence.get("dependency_context")):
        raise ValueError("STALE: legacy fingerprint or changed/missing pack dependencies; new evidence/freeze required")
    actual = compute_candidate_fingerprint(root, state)
    if evidence.get("candidate_fingerprint") != actual:
        raise ValueError("Evidence candidate fingerprint differs from actual candidate")
    return root, state, actual


EXECUTION_ENV_KEYS = ("PATH", "PYTHONPATH", "PYTHONHOME", "PYTHONHASHSEED", "PYTHONUTF8",
                      "PYTHONIOENCODING", "VIRTUAL_ENV", "CONDA_PREFIX", "LANG", "LC_ALL",
                      "LC_CTYPE", "TZ", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH",
                      "TMPDIR", "PYTHONDONTWRITEBYTECODE", "PYTEST_ADDOPTS",
                      "PYTEST_PLUGINS", "PYTEST_DISABLE_PLUGIN_AUTOLOAD")


def environment_digest():
    # No platform.platform(): it may spawn a subprocess. Never include provider
    # secrets in cache artifacts; bind only the selected execution context.
    uname = os.uname() if hasattr(os, "uname") else None
    payload = dict(executable=sys.executable, python=sys.version, platform=sys.platform,
                   system=list(uname) if uname else [os.name],
                   environment={key: os.environ.get(key) for key in EXECUTION_ENV_KEYS})
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def outputs_match(captured: str, replayed: str, normalization=None) -> bool:
    """Opt-in removal of elapsed fields only; preserve counts and all other text."""
    if normalization not in (None, "runner-elapsed-v1"):
        return False
    def normalize(output):
        if normalization == "runner-elapsed-v1":
            output = re.sub(r"(?m)^(Ran \d+ tests? in )\d+(?:\.\d+)?(s)$",
                            r"\1<elapsed>\2", output)
            # pytest's final summary line, not arbitrary numbers in test output.
            output = re.sub(r"(?m)^((?:=+ )?(?:\d+ (?:passed|failed|skipped|errors?|warnings?|xfailed|xpassed|deselected)(?:, )?)+ in )\d+(?:\.\d+)?(s(?: =+)?[ \t]*)$",
                            r"\1<elapsed>\2", output)
        return output.strip()
    return normalize(captured) == normalize(replayed)



# ── Signature locales ────────────────────────────────────────
LOCALE_SIGNATURES = {
    "en": {"passed", "test", "ok", "successful", "tests passed"},
    "zh": {"通过", "passed", "ok", "成功", "✓"},
}
LOCALE_TEST_RUNNERS = {
    "en": ("pytest", "unittest", "test suite", "results:", "passed"),
    "zh": ("pytest", "unittest", "通过", "测试", "结果"),
}


def _load_test_evidence(test_output_path: str | None) -> tuple[dict | None, str | None]:
    if not test_output_path:
        return None, "No test output provided"
    path = Path(test_output_path)
    if not path.exists():
        return None, f"Test output file not found: {test_output_path}"
    try:
        evidence = json.loads(path.read_text(errors="replace"))
    except (ValueError, OSError) as exc:
        return None, f"Cannot read structured test evidence: {exc}"
    return (evidence, None) if isinstance(evidence, dict) else (None, "Test evidence must be a JSON object")


def _xml_to_evidence(xml_path: str) -> dict | None:
    """Parse pytest JUnit XML into structured test evidence."""
    path = Path(xml_path)
    if not path.exists():
        return None
    try:
        tree = ET.parse(path)
        root = tree.getroot()
    except (ET.ParseError, OSError):
        return None

    testsuite = root if root.tag == "testsuite" else root.find("testsuite")
    if testsuite is None:
        return None

    tests = int(testsuite.get("tests", "0"))
    failures = int(testsuite.get("failures", "0"))
    errors = int(testsuite.get("errors", "0"))
    skipped = int(testsuite.get("skipped", "0"))
    passed = tests - failures - errors - skipped
    elapsed = float(testsuite.get("time", "0"))

    return {
        "exit_code": 0 if failures == 0 and errors == 0 else 1,
        "output": f"pytest: {passed} passed, {failures} failed, {errors} errors, {skipped} skipped in {elapsed:.2f}s",
        "command": ["pytest", f"--junitxml={xml_path}"],
        "cwd": str(Path(xml_path).parent.resolve()),
        "candidate_fingerprint": _hash_file(xml_path),
        "tests_total": tests,
        "tests_passed": passed,
        "tests_failed": failures,
        "source": "junitxml",
    }


def _hash_file(path: str) -> str:
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


# Adapter code is owned by the validator, never supplied by evidence. Results
# are emitted through runner APIs, not interpreted from stdout or argv prose.
_RUNNER_ADAPTER = r'''
import inspect, json, pathlib, sys, unittest
runner, destination, *args = sys.argv[1:]
sources, test_ids, results, assertion_ids = set(), [], {}, set()
priority = dict(passed=1, skipped=2, xfailed=2, failed=3, error=4, xpassed=5)
def outcome(test_id, value):
    if priority[value] >= priority.get(results.get(test_id), 0):
        results[test_id] = value
if runner == 'pytest':
    import pytest
    class Plugin:
        def pytest_collection_modifyitems(self, items):
            sources.update(str(pathlib.Path(item.path).absolute()) for item in items)
        def pytest_runtest_logstart(self, nodeid, location):
            test_ids.append(nodeid)
        def pytest_runtest_logreport(self, report):
            if report.failed:
                outcome(report.nodeid, 'failed' if report.when == 'call' else 'error')
                message = getattr(getattr(report.longrepr, 'reprcrash', None), 'message', '')
                if report.when == 'call' and message.startswith(('assert ', 'AssertionError')):
                    assertion_ids.add(report.nodeid)
            elif report.skipped:
                outcome(report.nodeid, 'xfailed' if hasattr(report, 'wasxfail') else 'skipped')
            elif report.when == 'call':
                outcome(report.nodeid, 'xpassed' if hasattr(report, 'wasxfail') else 'passed')
    code = pytest.main(args, plugins=[Plugin()])
else:
    class Result(unittest.TextTestResult):
        def startTest(self, test):
            super().startTest(test)
            test_ids.append(test.id())
            source = inspect.getsourcefile(type(test))
            if source:
                sources.add(str(pathlib.Path(source).absolute()))
        def addSuccess(self, test):
            super().addSuccess(test)
            outcome(test.id(), 'passed')
        def addFailure(self, test, err):
            super().addFailure(test, err)
            outcome(test.id(), 'failed')
            assertion_ids.add(test.id())
        def addError(self, test, err):
            super().addError(test, err)
            outcome(test.id(), 'error')
        def addSkip(self, test, reason):
            super().addSkip(test, reason)
            outcome(test.id(), 'skipped')
        def addExpectedFailure(self, test, err):
            super().addExpectedFailure(test, err)
            outcome(test.id(), 'xfailed')
        def addUnexpectedSuccess(self, test):
            super().addUnexpectedSuccess(test)
            outcome(test.id(), 'xpassed')
        def addSubTest(self, test, subtest, err):
            super().addSubTest(test, subtest, err)
            if err is not None:
                assertion = issubclass(err[0], test.failureException)
                outcome(test.id(), 'failed' if assertion else 'error')
                if assertion:
                    assertion_ids.add(test.id())
    class Runner(unittest.TextTestRunner):
        resultclass = Result
    program = unittest.main(module=None, argv=['python -m unittest', *args], testRunner=Runner, exit=False)
    code = int(not program.result.wasSuccessful())
counts = dict(total=len(test_ids), passed=sum(v == 'passed' for v in results.values()),
    failed=sum(v == 'failed' for v in results.values()), errors=sum(v == 'error' for v in results.values()),
    skipped=sum(v in ('skipped', 'xfailed') for v in results.values()), assertion_failures=len(assertion_ids))
pathlib.Path(destination).write_text(json.dumps(dict(runner=runner, sources=sorted(sources),
    test_ids=sorted(test_ids), test_results=results, **counts)))
raise SystemExit(code)
'''


def _runner_spec(command):
    """Exact supported entry points, never substring/inline-Python recognition."""
    executable = Path(command[0]).name
    if re.fullmatch(r'python(?:\d+(?:\.\d+)*)?', executable):
        index = 1
        while index < len(command) and command[index] in ('-B', '-u'):
            index += 1
        if command[index:index+2] in (['-m', 'pytest'], ['-m', 'unittest']):
            return command[:index], command[index+1], command[index+2:]
    if executable in ('pytest', 'py.test'):
        # Console scripts use their declared Python shebang, not argv prose.
        import shutil
        resolved = shutil.which(command[0])
        if resolved:
            first = Path(resolved).read_text(errors='replace').splitlines()[0]
            interpreter = first[2:] if first.startswith('#!') else ''
            if Path(interpreter).is_file() and re.fullmatch(r'python(?:\d+(?:\.\d+)*)?', Path(interpreter).name):
                return [interpreter, '-B'], 'pytest', command[1:]
    return None


def _state_artifact(state, reference):
    if not isinstance(reference, str) or not reference or Path(reference).is_absolute() or '..' in Path(reference).parts:
        raise ValueError('Expected relative evidence reference')
    path = (state / reference).resolve()
    if not path.is_relative_to(state.resolve()) or not path.is_file():
        raise ValueError('Missing or escaping evidence reference')
    return path


def _source_hashes(root, names):
    if not isinstance(names, list) or not names or len(set(names)) != len(names):
        raise ValueError('Explicit unique source/test files required')
    rows = {}
    for name in names:
        if not isinstance(name, str) or Path(name).is_absolute() or '..' in Path(name).parts:
            raise ValueError('Source references must be candidate-relative')
        path = (root / name).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError('Missing or escaping candidate source')
        rows[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return rows


def record_tdd_execution(command, root, state, *, phase, source_files, task_ref, plan_ref, red_ref=None):
    """Execute the existing supported adapter and retain scoped stage snapshots.

    Local execution provenance only; no identity, review or approval is minted.
    RED is an assertion failure in collected tests, not a collection/setup error.
    """
    root, state = Path(root).resolve(), Path(state).resolve()
    if phase not in {'RED', 'GREEN'} or _runner_spec(command) is None:
        raise ValueError('TDD requires supported runner and RED/GREEN phase')
    state.mkdir(parents=True, exist_ok=True)
    task_path, plan_path = _state_artifact(state, task_ref), _state_artifact(state, plan_ref)
    task, plan = json.loads(task_path.read_text()), json.loads(plan_path.read_text())
    if not task.get('id') or not any(t.get('id') == task['id'] for t in plan.get('tasks', [])):
        raise ValueError('Task not present in exact plan')
    task_before = hashlib.sha256(task_path.read_bytes()).hexdigest()
    plan_before = hashlib.sha256(plan_path.read_bytes()).hexdigest()
    before = _source_hashes(root, source_files)
    tag = phase.lower()
    if (state / f'{tag}.json').exists():
        raise ValueError('Retain prior execution; use a new state directory')
    snapshot = state / f'{tag}-source'
    snapshot.mkdir()
    for name in source_files:
        target = snapshot / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((root / name).read_bytes())
    deps_before = dependency_context()
    started = datetime.now(timezone.utc).isoformat()
    completed, machine = _replay_runner(command, root, state, expected_red=(phase == 'RED'))
    output = completed.stdout + completed.stderr
    (state / f'{tag}.raw').write_text(output)
    record = dict(schema_version=3, phase=phase, command=command, cwd=str(root),
                  candidate_root=str(root), exit_code=completed.returncode,
                  output_ref=f'{tag}.raw', output_sha256=hashlib.sha256(output.encode()).hexdigest(),
                  started_at=started, completed_at=datetime.now(timezone.utc).isoformat(),
                  source_before=before, source_after=_source_hashes(root, source_files),
                  source_snapshot_ref=f'{tag}-source', machine=machine,
                  dependency_before=deps_before, dependency_after=dependency_context(),
                  task_ref=task_ref, task_id=task['id'], task_sha256=task_before, task_after_sha256=hashlib.sha256(task_path.read_bytes()).hexdigest(),
                  plan_ref=plan_ref, plan_sha256=plan_before, plan_after_sha256=hashlib.sha256(plan_path.read_bytes()).hexdigest())
    if phase == 'GREEN':
        red_path = _state_artifact(state, red_ref)
        record.update(red_ref=red_ref, red_sha256=hashlib.sha256(red_path.read_bytes()).hexdigest())
    (state / f'{tag}.json').write_text(json.dumps(record, indent=2) + '\n')
    return record


def validate_tdd_lineage(state, record, *, red=False):
    """Verify retained RED bytes and current GREEN bytes; never rerun old RED."""
    try:
        state = Path(state).resolve()
        root = Path(record['cwd']).resolve()
        if (not isinstance(record.get('candidate_root'), str)
                or not Path(record['cwd']).is_absolute()
                or not Path(record['candidate_root']).is_absolute()
                or Path(record['candidate_root']).resolve() != root):
            return False
        if record.get('schema_version') != 3 or record.get('phase') != ('RED' if red else 'GREEN'):
            return False
        if record.get('dependency_before') != record.get('dependency_after'):
            return False
        if not red and not dependency_context_valid(record.get('dependency_before')):
            return False
        before = record['source_before']
        if before != record['source_after'] or not isinstance(before, dict) or not before:
            return False
        snapshot = record['source_snapshot_ref']
        for name, digest in before.items():
            path = _state_artifact(state, str(Path(snapshot) / name))
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                return False
        for prefix in ('task', 'plan'):
            path = _state_artifact(state, record[prefix + '_ref'])
            if (hashlib.sha256(path.read_bytes()).hexdigest() != record[prefix + '_sha256']
                    or record[prefix + '_sha256'] != record.get(prefix + '_after_sha256')):
                return False
        task = json.loads(_state_artifact(state, record['task_ref']).read_text())
        plan = json.loads(_state_artifact(state, record['plan_ref']).read_text())
        if task.get('id') != record['task_id'] or not any(t.get('id') == task['id'] for t in plan.get('tasks', [])):
            return False
        output = _state_artifact(state, record['output_ref']).read_bytes()
        if not output or hashlib.sha256(output).hexdigest() != record['output_sha256']:
            return False
        machine = record['machine']
        if not machine or machine['total'] <= 0 or machine.get('errors', 0) != 0:
            return False
        sources = {Path(p).resolve().relative_to(root).as_posix() for p in machine['sources']}
        if not sources or not sources.issubset(before):
            return False
        if red:
            return (type(record['exit_code']) is int and record['exit_code'] == 1
                    and machine['failed'] > 0 and machine.get('assertion_failures') == machine['failed'])
        if type(record['exit_code']) is not int or record['exit_code'] != 0 or machine['failed'] != 0 or machine['passed'] <= 0:
            return False
        if _source_hashes(root, list(before)) != before:
            return False
        red_path = _state_artifact(state, record['red_ref'])
        prior = json.loads(red_path.read_text())
        if hashlib.sha256(red_path.read_bytes()).hexdigest() != record['red_sha256'] or not validate_tdd_lineage(state, prior, red=True):
            return False
        if any(prior.get(key) != record.get(key) for key in ('command', 'cwd', 'task_id', 'task_ref', 'task_sha256', 'plan_ref', 'plan_sha256')):
            return False
        previous_sources = {Path(p).resolve().relative_to(root).as_posix() for p in prior['machine']['sources']}
        return (set(prior['source_before']) == set(before) and previous_sources == sources
                and all(prior['source_before'][p] == before[p] for p in sources))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return False


def _machine_valid(machine):
    if not isinstance(machine, dict) or machine.get('runner') not in ('pytest', 'unittest'):
        return False
    ids, results, sources = machine.get('test_ids'), machine.get('test_results'), machine.get('sources')
    if (not isinstance(ids, list) or not ids or not all(isinstance(i, str) and i for i in ids)
            or len(ids) != len(set(ids)) or not isinstance(results, dict) or set(results) != set(ids)
            or not isinstance(sources, list) or not sources
            or not all(isinstance(s, str) and s for s in sources) or len(sources) != len(set(sources))):
        return False
    counts = {key: machine.get(key) for key in ('total', 'passed', 'failed', 'skipped', 'errors')}
    if any(type(value) is not int or value < 0 for value in counts.values()):
        return False
    if 'assertion_failures' in machine and (type(machine['assertion_failures']) is not int
                                           or not 0 <= machine['assertion_failures'] <= counts['total']):
        return False
    allowed = {'passed', 'failed', 'skipped', 'xfailed', 'error'}
    return (all(isinstance(v, str) and v in allowed for v in results.values())
            and counts['total'] == len(ids)
            and counts['passed'] == sum(v == 'passed' for v in results.values())
            and counts['failed'] == sum(v == 'failed' for v in results.values())
            and counts['errors'] == sum(v == 'error' for v in results.values())
            and counts['skipped'] == sum(v in ('skipped', 'xfailed') for v in results.values()))


def _replay_runner(command, root, state, *, expected_red=False, candidate_root=None):
    """Execute custom commands for records; only supported APIs grant provenance."""
    spec = _runner_spec(command)
    if spec is None:
        completed = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=300, check=False)
        return completed, None
    prefix, runner, args = spec
    scratch = Path(os.environ.get('TMPDIR', Path.home() / '.hermes/cache/scratch'))
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='green-runner-', dir=scratch) as directory:
        machine_path = Path(directory) / 'results.json'
        completed = subprocess.run([*prefix, '-c', _RUNNER_ADAPTER, runner, str(machine_path), *args],
                                   cwd=root, capture_output=True, text=True, timeout=600, check=False)
        if not machine_path.exists():
            return completed, None
        machine = json.loads(machine_path.read_text())
    sources = machine.get('sources', [])
    if machine.get('runner') != runner or not _machine_valid(machine):
        return completed, None
    # Every collected test source must belong to the fingerprinted candidate,
    # never its excluded evidence directory or an external test installation.
    candidate = Path(candidate_root or root).resolve()
    for source in sources:
        try:
            path = _safe_candidate_path(source, candidate, Path(state))
            if not path.is_file():
                return completed, None
        except ValueError:
            return completed, None
    return completed, machine


def _xml_matches_machine(xml_path, machine, state):
    path = Path(xml_path).resolve()
    if not path.is_relative_to(state) or not path.is_file():
        raise ValueError('Explicit XML is missing or outside the evidence state')
    document = ET.parse(path).getroot()
    suites = [document] if document.tag == 'testsuite' else list(document.iter('testsuite'))
    if not suites:
        raise ValueError('Explicit XML has no test suite')
    cases, aggregate = {}, dict(total=0, passed=0, failed=0, errors=0, skipped=0)
    for suite in suites:
        declared = {}
        for xml_key, key in (('tests', 'total'), ('failures', 'failed'), ('errors', 'errors'), ('skipped', 'skipped')):
            value = suite.get(xml_key, '')
            if not re.fullmatch(r'\d+', value):
                raise ValueError('Explicit XML requires nonnegative integer counts')
            declared[key] = int(value)
        observed = dict(total=0, passed=0, failed=0, errors=0, skipped=0)
        for case in suite.findall('testcase'):
            identity = (case.get('classname'), case.get('name'))
            if not all(identity) or identity in cases:
                raise ValueError('Explicit XML missing or duplicate testcase identity')
            statuses = [key for key in ('failure', 'error', 'skipped') if case.find(key) is not None]
            if len(statuses) > 1 or any(len(case.findall(key)) > 1 for key in statuses):
                raise ValueError('Explicit XML has ambiguous testcase outcomes')
            outcome = {'failure': 'failed', 'error': 'error', 'skipped': 'skipped'}.get(statuses[0], 'passed') if statuses else 'passed'
            cases[identity] = outcome
            observed['total'] += 1
            observed['errors' if outcome == 'error' else outcome] += 1
        if any(observed[key] != value for key, value in declared.items()):
            raise ValueError('Explicit XML counts contradict actual testcase elements')
        for key in aggregate:
            aggregate[key] += observed[key]
    expected = {}
    for test_id, outcome in machine['test_results'].items():
        if machine['runner'] == 'unittest':
            identity = tuple(test_id.rsplit('.', 1))
        else:
            parts = test_id.split('::')
            identity = ('.'.join([str(Path(parts[0]).with_suffix('')).replace('/', '.'), *parts[1:-1]]), parts[-1])
        expected[identity] = 'skipped' if outcome == 'xfailed' else outcome
    if cases != expected or any(aggregate[key] != machine[key] for key in aggregate):
        raise ValueError('Explicit XML identities/results/counts differ from actual primary runner')


def _retained_output(evidence, state):
    if 'output_ref' in evidence or 'output_sha256' in evidence:
        raw = _state_artifact(state, evidence.get('output_ref')).read_bytes()
        if not raw or hashlib.sha256(raw).hexdigest() != evidence.get('output_sha256'):
            raise ValueError('Retained output bytes/hash differ')
        if raw != evidence.get('output', '').encode():
            raise ValueError('Retained output differs from supplied output')


def _invocation_replay(command, cwd, root, state, fingerprint, deps, invocation):
    key = json.dumps([command, str(cwd), str(root), str(state), fingerprint, deps, environment_digest()], sort_keys=True)
    if key not in invocation:
        invocation[key] = _replay_runner(command, cwd, state, candidate_root=root)
    return invocation[key]


def _test_provenance_result(test_output_path, *, replay=True, locale='en', fast_lane=False,
                            xml_path=None, candidate_root=None, state_dir=None, invocation=None):
    if xml_path and not test_output_path:
        return 'FAIL', 'JUnit XML alone is not command/candidate provenance; provide structured test JSON', None
    evidence, error = _load_test_evidence(test_output_path)
    if error or evidence is None:
        return 'FAIL', error or 'Test evidence unavailable', None
    command, output = evidence.get('command'), evidence.get('output')
    if not isinstance(command, list) or not command or not all(isinstance(v, str) and v for v in command):
        return 'FAIL', 'Test evidence command must be a non-empty argv list', None
    if type(evidence.get('exit_code')) is not int or evidence['exit_code'] != 0:
        return 'FAIL', 'Test command exit_code must be integer 0', None
    if not isinstance(output, str) or len(output.strip()) < 10:
        return 'FAIL', 'Test output is empty or too short', None
    try:
        root, state, actual = evidence_context(evidence, candidate_root, state_dir)
        for field, expected in (('candidate_root', root), ('state_dir', state)):
            if field in evidence and Path(evidence[field]).resolve() != expected:
                raise ValueError('Report context mismatch: ' + field)
        _retained_output(evidence, state)
        if evidence.get('verdict') == 'UNSATISFIED':
            raise ValueError('Primary evidence explicitly UNSATISFIED')
        if 'environment_digest' in evidence and evidence['environment_digest'] != environment_digest():
            raise ValueError('Evidence execution environment changed')
        retained = evidence.get('machine')
        if not _machine_valid(retained):
            raise ValueError('Retained runner machine identity/results missing or invalid; recapture required')
        if xml_path:
            # Check supplied evidence before a replay command can overwrite it.
            _xml_matches_machine(xml_path, retained, state)
        if not replay:
            raise ValueError('Supported runner machine provenance requires actual replay')
        replayed, machine = _invocation_replay(command, Path(evidence['cwd']), root, state, actual,
                                               evidence['dependency_context'], invocation if invocation is not None else {})
        if replayed.returncode != 0:
            raise ValueError(f'Test command replay exited {replayed.returncode}')
        if machine is None or machine['failed'] or machine['errors'] or machine['passed'] <= 0:
            raise ValueError('Replay lacks successful supported runner machine results and candidate test sources')
        keys = ('runner', 'sources', 'test_ids', 'test_results', 'total', 'passed', 'failed', 'skipped', 'errors')
        if any(retained[key] != machine[key] for key in keys):
            raise ValueError('Retained runner identities/results/counts/sources differ from actual replay')
        if 'assertion_failures' in retained and retained['assertion_failures'] != machine['assertion_failures']:
            raise ValueError('Retained assertion failure count differs from actual replay')
        for key, field in (('total', 'tests_total'), ('passed', 'tests_passed'), ('failed', 'tests_failed'),
                           ('skipped', 'tests_skipped'), ('errors', 'tests_errors'),
                           ('assertion_failures', 'tests_assertion_failures')):
            for provided in (field, key):
                if provided in evidence and (type(evidence[provided]) is not int or evidence[provided] != machine[key]):
                    raise ValueError('Supplied counts differ from actual replay: ' + provided)
        if compute_candidate_fingerprint(root, state) != actual or not dependency_context_valid(evidence.get('dependency_context')):
            raise ValueError('Candidate or pack dependencies changed during command replay')
        if xml_path:
            _xml_matches_machine(xml_path, machine, state)
    except (OSError, ValueError, TypeError, IndexError, KeyError, ET.ParseError, subprocess.TimeoutExpired) as exc:
        return 'FAIL', str(exc), None
    return 'PASS', f"Supported {machine['runner']} adapter replayed {machine['passed']} passing tests with retained candidate-bound identities", machine


def check_test_provenance(test_output_path: str | None, *, replay: bool = True,
                          locale: str = 'en', fast_lane: bool = False,
                          xml_path: str | None = None, candidate_root=None, state_dir=None) -> tuple[str, str]:
    return _test_provenance_result(test_output_path, replay=replay, locale=locale, fast_lane=fast_lane,
                                  xml_path=xml_path, candidate_root=candidate_root, state_dir=state_dir)[:2]



def check_base_freshness(base_branch: str = "main", candidate_root=None) -> tuple[str, str]:
    """Check if current branch is up to date with base branch."""
    try:
        fetched = subprocess.run(["git", "fetch", "origin", base_branch],
                       capture_output=True, timeout=30, cwd=candidate_root)
        if fetched.returncode != 0:
            return ("UNKNOWN", f"Git fetch failed ({fetched.returncode})")
        result = subprocess.run(
            ["git", "rev-list", "--count", f"HEAD..origin/{base_branch}"],
            capture_output=True, text=True, timeout=10, cwd=candidate_root
        )
        if result.returncode != 0 or not result.stdout.strip().isdigit():
            return ("UNKNOWN", f"Git rev-list failed ({result.returncode}): {result.stderr.strip()}")
        behind = int(result.stdout.strip())
        if behind > 0:
            return ("FAIL", f"Branch is {behind} commits behind origin/{base_branch}")
        return ("PASS", "Branch is current with base")
    except Exception as e:
        return ("UNKNOWN", f"Cannot check base freshness: {e}")


def check_recovery_context(recovery_ledger_path: str | None, candidate_root=None,
                           state_dir=None, lane_id=None) -> tuple[str, str]:
    if not recovery_ledger_path:
        return ("FAIL", "L4 requires a recovery ledger (explicit no-recovery record is permitted)")
    try:
        validate_recovery_ledger(Path(recovery_ledger_path), candidate_root, state_dir, lane_id)
    except (ValueError, OSError) as exc:
        return ("FAIL", str(exc))
    return ("PASS", "Structured recovery ledger and candidate evidence references validated")


def _test_output(path: str | None) -> str | None:
    if not path:
        return None
    evidence_path = Path(path)
    if not evidence_path.exists():
        return None
    try:
        evidence = json.loads(evidence_path.read_text(errors="replace"))
    except json.JSONDecodeError:
        return None
    output = evidence.get("output") if isinstance(evidence, dict) else None
    return output if isinstance(output, str) else None


def check_flakes_blocked(test_output_path: str | None, locale: str = "en") -> tuple[str, str]:
    """Check structured test output for known flaky signatures (locale-aware)."""
    content = _test_output(test_output_path)
    if content is None:
        return ("N/A", "Structured test output not found")
    flaky_sigs = {"flaky", "unstable", "intermittent"}
    if locale == "zh":
        flaky_sigs |= {"不稳定", "flaky"}
    found = [s for s in flaky_sigs if s in content.lower()]
    if found:
        return ("FAIL", f"Potential flaky behavior detected: {found}")
    return ("PASS", "No flaky signatures detected")


_COLLECTION_ADAPTER = r'''
import inspect, json, pathlib, sys, unittest
runner, destination, *args = sys.argv[1:]
ids, sources = [], set()
if runner == 'pytest':
    import pytest
    class Plugin:
        def pytest_collection_finish(self, session):
            ids.extend(item.nodeid for item in session.items)
            sources.update(str(pathlib.Path(item.path).absolute()) for item in session.items)
    code = pytest.main([*args, '--collect-only', '-o', 'addopts='], plugins=[Plugin()])
else:
    class Collector:
        def run(self, suite):
            def visit(item):
                if isinstance(item, unittest.TestSuite):
                    for test in item: visit(test)
                else:
                    ids.append(item.id())
                    source = inspect.getsourcefile(type(item))
                    if source: sources.add(str(pathlib.Path(source).absolute()))
            visit(suite)
            return unittest.TestResult()
    unittest.main(module=None, argv=['python -m unittest', *args], testRunner=Collector(), exit=False)
    code = 0
pathlib.Path(destination).write_text(json.dumps(dict(runner=runner, test_ids=sorted(ids), sources=sorted(sources))))
raise SystemExit(code)
'''


def _collect_scope(command, cwd, root, state, collections):
    spec = _runner_spec(command)
    if spec is None:
        raise ValueError('Accepted scope requires supported Python test runner')
    key = json.dumps([command, str(cwd), str(root), dependency_context(), environment_digest()], sort_keys=True)
    if key not in collections:
        prefix, runner, args = spec
        scratch = Path(os.environ.get('TMPDIR', Path.home() / '.hermes/cache/scratch'))
        scratch.mkdir(parents=True, exist_ok=True)
        before = compute_candidate_fingerprint(root, state)
        with tempfile.TemporaryDirectory(prefix='green-collection-', dir=scratch) as directory:
            path = Path(directory) / 'collection.json'
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
            completed = subprocess.run([*prefix, '-c', _COLLECTION_ADAPTER, runner, str(path), *args],
                                       cwd=cwd, env=env, capture_output=True, text=True, timeout=300, check=False)
            if completed.returncode != 0 or not path.is_file():
                raise ValueError('Accepted scope full collection failed')
            data = json.loads(path.read_text())
        ids = data.get('test_ids')
        if not isinstance(ids, list) or not ids or len(set(ids)) != len(ids):
            raise ValueError('Accepted scope collection missing/duplicate test identities')
        for source in data.get('sources', []):
            _safe_candidate_path(source, root, state)
        if not data.get('sources') or compute_candidate_fingerprint(root, state) != before:
            raise ValueError('Accepted scope collection has no candidate sources or changed candidate')
        collections[key] = set(_test_identities(dict(data, test_results={i: 'collected' for i in ids}), cwd, root))
    return collections[key]


def _full_scope_command(command, cwd, test_root):
    spec = _runner_spec(command)
    if spec is None:
        raise ValueError('Full scope requires supported runner')
    _, runner, args = spec
    selectors = ('-k', '-m', '--deselect', '--ignore', '--ignore-glob', '--lf', '--last-failed', '--ff', '--failed-first', '--sw', '--stepwise', '--collect-only')
    if any(a == s or a.startswith(s + '=') or (s in ('-k', '-m') and a.startswith(s)) for a in args for s in selectors):
        raise ValueError('Full scope command cannot filter test identities')
    expected = (cwd / test_root).resolve()
    if runner == 'unittest':
        if 'discover' not in args:
            raise ValueError('Full unittest scope requires discover, not selected modules/tests')
        parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
        parser.add_argument('-s', '--start-directory', default='.')
        parser.add_argument('-p', '--pattern', default='test*.py')
        parser.add_argument('-t', '--top-level-directory')
        for option in ('-v', '--verbose', '-q', '--quiet', '-f', '--failfast', '-b', '--buffer', '-c', '--catch'):
            parser.add_argument(option, action='store_true')
        try:
            parsed, extra = parser.parse_known_args([arg for arg in args if arg != 'discover'])
        except SystemExit:
            raise ValueError('Unsupported full unittest discovery options')
        if extra or parsed.pattern != 'test*.py':
            raise ValueError('Full unittest scope cannot narrow discovery or use positional subsets')
        start = parsed.start_directory
        if (cwd / start).resolve() != expected:
            raise ValueError('Full unittest command does not discover declared test root')
    else:
        # Scope-changing ini keys are not proof of full discovery. Output/logging
        # overrides remain supported; inspect hidden addopts rather than erase it.
        collection_keys = {'python_files', 'python_classes', 'python_functions', 'testpaths', 'norecursedirs'}
        takes_value = {'-p', '--basetemp', '--rootdir', '--confcutdir', '--import-mode', '--tb', '--color', '--capture',
                       '-r', '--junitxml', '--junit-xml', '--log-file', '--log-file-level', '--log-file-format',
                       '--log-file-date-format', '--log-level', '--log-format', '--log-date-format',
                       '--log-cli-level', '--log-cli-format', '--log-cli-date-format', '--show-capture'}

        def scope_tokens(tokens, depth=0):
            if depth > 2:
                raise ValueError('Full scope cannot use recursively nested pytest addopts')
            targets, configs = [], []
            index = 0
            while index < len(tokens):
                arg = tokens[index]
                index += 1
                if arg == '--':
                    targets.extend(tokens[index:])
                    break
                if any(arg == s or arg.startswith(s + '=') or (s in ('-k', '-m') and arg.startswith(s)) for s in selectors):
                    raise ValueError('Full scope command cannot filter test identities (including addopts)')
                override = arg in ('-o', '--override-ini') or arg.startswith(('-o', '--override-ini='))
                config = arg in ('-c', '--config-file') or arg.startswith(('-c', '--config-file='))
                if override or config or arg in takes_value:
                    if arg in takes_value or arg in ('-o', '--override-ini', '-c', '--config-file'):
                        if index == len(tokens):
                            raise ValueError('Missing pytest option value')
                        value = tokens[index]
                        index += 1
                    else:
                        value = arg.split('=', 1)[1] if arg.startswith('--') else arg[2:].removeprefix('=')
                    if override:
                        key, separator, setting = value.partition('=')
                        if not separator:
                            raise ValueError('Invalid pytest ini override')
                        if key in collection_keys:
                            raise ValueError('Full scope cannot override collection configuration: ' + key)
                        if key == 'addopts':
                            nested_targets, nested_configs = scope_tokens(shlex.split(setting), depth + 1)
                            targets.extend(nested_targets)
                            configs.extend(nested_configs)
                    elif config:
                        configs.append((cwd / value).resolve())
                elif not arg.startswith('-'):
                    targets.append(arg)
            return targets, configs

        targets, configs = scope_tokens([*shlex.split(os.environ.get('PYTEST_ADDOPTS', '')), *args])
        # Use pytest's own config reader, not a second ini/TOML parser or registry.
        from _pytest.config.findpaths import load_config_dict_from_file, locate_config
        configuration = load_config_dict_from_file(configs[-1]) if configs else locate_config(cwd, [expected])[2]
        configuration = configuration or {}
        narrowed = collection_keys.intersection(configuration)
        if narrowed:
            raise ValueError('Full scope cannot use collection configuration: ' + ', '.join(sorted(narrowed)))
        addopts = configuration.get('addopts', '')
        addopts = getattr(addopts, 'value', addopts)  # pytest 9 wraps config values.
        hidden_targets, hidden_configs = scope_tokens(shlex.split(addopts) if isinstance(addopts, str) else addopts)
        if hidden_configs:
            raise ValueError('Full scope cannot switch configuration through hidden addopts')
        targets.extend(hidden_targets)
        targets = targets or ['.']
        if len(targets) != 1 or '::' in targets[0] or not (cwd / targets[0]).is_dir() or (cwd / targets[0]).resolve() != expected:
            raise ValueError('Full pytest command must collect declared directory, not subsets/nodeids')


def _accepted_scope(root, state, *, need_workspace=True):
    plan = json.loads(_state_artifact(state, 'plan.json').read_text())
    approver, implementer = plan.get('approved_by'), plan.get('implementer_id', plan.get('implementer'))
    if (not isinstance(implementer, str) or not implementer.strip()
            or not isinstance(approver, str) or not approver.strip() or approver == implementer
            or not plan.get('plan_revision') or plan.get('approval_state', 'approved') != 'approved'):
        raise ValueError('Accepted plan verification scope requires independent approval and revision')
    scope = plan.get('verification_scope')
    if not isinstance(scope, dict) or not isinstance(scope.get('packages'), list) or not scope['packages']:
        raise ValueError('Accepted plan has no required package verification scope')
    if need_workspace and (not isinstance(scope.get('workspace'), dict) or not isinstance(scope.get('cross_package_checks'), list)):
        raise ValueError('Accepted plan workspace/cross-package scope missing')
    seen = set()
    for package in scope['packages']:
        if not isinstance(package, dict) or not package.get('id') or package['id'] in seen:
            raise ValueError('Required package identities missing/duplicate')
        seen.add(package['id'])
        cwd = _safe_candidate_path(package['cwd'], root, state)
        test_root = package.get('test_root')
        if not isinstance(test_root, str) or Path(test_root).is_absolute() or '..' in Path(test_root).parts:
            raise ValueError('Package test root must be candidate cwd-relative')
        _safe_candidate_path(cwd / test_root, root, state)
        _full_scope_command(package['command'], cwd, test_root)
    if not need_workspace:
        return scope
    workspace = scope['workspace']
    cwd = _safe_candidate_path(workspace['cwd'], root, state)
    if cwd != root:
        raise ValueError('Full workspace must discover from candidate root')
    _full_scope_command(workspace['command'], cwd, '.')
    acs = {ac['id'] for ac in plan.get('acceptance_criteria', [])}
    seen = set()
    for check in scope['cross_package_checks']:
        if (not isinstance(check, dict) or not check.get('id') or check['id'] in seen
                or not isinstance(check.get('ac_ids'), list) or not check['ac_ids']
                or len(set(check['ac_ids'])) != len(check['ac_ids']) or not set(check['ac_ids']).issubset(acs)):
            raise ValueError('Cross-package checks require unique identities and accepted AC binding')
        seen.add(check['id'])
        if _runner_spec(check['command']) is None:
            raise ValueError('Unsupported cross-package runner')
    return scope


def _scope_coverage(entries, root, state, reports, collections):
    for entry in entries:
        cwd = _safe_candidate_path(entry.get('cwd', str(root)), root, state)
        required = _collect_scope(entry['command'], cwd, root, state, collections)
        matching = [machine for evidence, machine in reports if evidence['command'] == entry['command'] and Path(evidence['cwd']).resolve() == cwd]
        if not matching:
            raise ValueError('Required runner command/cwd has no actual report')
        covered = {i for machine in matching for i, outcome in _test_identities(machine, cwd, root).items() if outcome == 'passed'}
        if not required.issubset(covered):
            raise ValueError('Required full collection passing identities missing: ' + ', '.join(sorted(i for _, i in required - covered)))
    return 'PASS', 'Accepted plan full collection and passing identities covered'


def _workspace_result(paths, cache_file=None, candidate_root=None, state_dir=None, primary=None, *, invocation=None, verified=None):
    reports = [Path(path) for path in (paths or [])]
    if not reports:
        return 'FAIL', 'Need at least one workspace evidence report', set()
    keys, contexts, successful = set(), set(), set()
    invocation = invocation if invocation is not None else {}
    try:
        for path in reports:
            raw = path.read_bytes()
            evidence = json.loads(raw)
            if not isinstance(evidence, dict):
                raise ValueError('Workspace report must be a JSON object')
            root, state, actual = evidence_context(evidence, candidate_root, state_dir)
            status, detail, machine = _test_provenance_result(str(path), candidate_root=root, state_dir=state, invocation=invocation)
            if status != 'PASS':
                raise ValueError('Report replay failed: ' + detail)
            if verified is not None:
                verified.append((evidence, machine))
            contexts.add((str(root), str(state), actual))
            successful.update((machine['runner'], test_id) for test_id, outcome in machine['test_results'].items() if outcome == 'passed')
            payload = [hashlib.sha256(raw).hexdigest(), actual, str(root), str(state), evidence['command'], environment_digest(), evidence['dependency_context']]
            keys.add(hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest())
        if len(contexts) != 1:
            raise ValueError('Reports must bind the same actual candidate and command workspace')
        if primary is not None:
            required = {(primary['runner'], test_id) for test_id in primary['test_ids']}
            if not required.issubset(successful):
                raise ValueError('Successful workspace test identities do not cover verified primary scope')
        if cache_file:
            cp = Path(cache_file)
            cp.parent.mkdir(parents=True, exist_ok=True)
            cp.write_text(json.dumps(dict(schema_version=2, verified_keys=sorted(keys))))
    except (OSError, ValueError, TypeError, KeyError, IndexError, subprocess.TimeoutExpired) as exc:
        return 'FAIL', str(exc), set()
    return 'PASS', f'Validated {len(reports)} report provenance' + (' and verified primary scope' if primary is not None else ' only'), successful


def check_workspace_evidence(paths: list[str], cache_file: str | None = None,
                             candidate_root=None, state_dir=None) -> tuple[str, str]:
    """Standalone provenance only; evaluate_contract owns primary scope sufficiency."""
    return _workspace_result(paths, cache_file, candidate_root, state_dir)[:2]



def determine_observed_level(test_output_path: str | None, requirements: dict,
                              locale: str = "en", fast_lane: bool = False) -> str:
    """Purely determine the highest level from already-evaluated requirements."""
    level = "L0"

    provenance_ok = requirements["test_provenance"][0] == "PASS"
    content = _test_output(test_output_path) if provenance_ok else None

    if provenance_ok:
        level = "L1"
        if fast_lane:
            return "L1"  # L0 ultra-small and L1 normal fast are selected by required.

    if provenance_ok and requirements.get('package_scope', ('N/A', ''))[0] == 'PASS':
        level = "L2"

    if level == "L2" and requirements.get("workspace_evidence", ("N/A", ""))[0] == "PASS" and requirements.get("regression_check", ("N/A", ""))[0] == "PASS":
        level = "L3"

    base_ok = requirements.get("base_freshness", ("N/A", ""))[0] == "PASS"
    recovery_ok = requirements.get("recovery_context", ("N/A", ""))[0] == "PASS"
    flakes_ok = requirements.get("flakes_blocked", ("N/A", ""))[0] == "PASS"
    if base_ok and recovery_ok and flakes_ok and level == "L3":
        level = "L4"

    return level


def _build_fix_suggestions(requirements: dict, required: str, observed: str) -> list[str]:
    """P2-7: Generate human-readable fix suggestions."""
    suggestions = []
    level_order = {"L0": 0, "L1": 1, "L2": 2, "L3": 3, "L4": 4}
    need = level_order.get(required, 0)
    have = level_order.get(observed, 0)

    if have >= need:
        return suggestions

    for key, (status, detail) in requirements.items():
        if status != "FAIL":
            continue
        if key == "test_provenance":
            suggestions.append(
                f"[test_provenance] {detail}\n"
                f"  → Fix: Capture real argv/cwd/exit_code/output and actual candidate fingerprint in structured JSON\n"
                f"  → XML is only supplementary counts/baseline evidence, not command/candidate provenance"
            )
        elif key == "workspace_evidence":
            suggestions.append(
                f"[workspace_evidence] {detail}\n"
                f"  → Fix: Provide accepted full workspace/cross-package commands and passing collection identities\n"
                f"  → Each file needs: command, exit_code, output, candidate_fingerprint, cwd"
            )
        elif key == "base_freshness":
            suggestions.append(
                f"[base_freshness] {detail}\n"
                f"  → Fix: Run 'git fetch origin && git merge origin/main' before verification"
            )
        elif key == "recovery_context":
            suggestions.append(
                f"[recovery_context] {detail}\n"
                f"  → Fix: Run recovery_ledger.py record after any recovery attempt"
            )
        elif key == "flakes_blocked":
            suggestions.append(
                f"[flakes_blocked] {detail}\n"
                f"  → Fix: Quarantine or document known flaky tests, then re-run verification"
            )

    return suggestions


def check_tool_guard(tool_guard_path: str | None, candidate_root=None) -> tuple[str, str]:
    """P2-5: Verify tool-guard lane_event exists before verification."""
    if not tool_guard_path:
        return ("N/A", "No tool-guard path provided")
    tp = Path(tool_guard_path).resolve()
    if not tp.exists():
        return ("FAIL", f"tool-guard not found at {tool_guard_path}")
    try:
        result = subprocess.run(
            [sys.executable, str(tp), "status"],
            capture_output=True, text=True, timeout=10, cwd=Path(candidate_root).resolve() if candidate_root else Path.cwd()
        )
        if result.returncode == 0:
            return ("PASS", "Tool guard: lane event exists, workflow authorized")
        return ("FAIL", f"Tool guard: no lane event — entry controller was never loaded")
    except (OSError, subprocess.TimeoutExpired) as exc:
        return ("FAIL", f"Tool guard check failed: {exc}")


def _execution_identity(path, data):
    """Validate retained execution bytes; legacy history may use real companions."""
    state = path.parent.resolve()
    identity = data
    if not data.get('execution_id') and data.get('actual_command_ref'):
        command_path = _state_artifact(state, data['actual_command_ref'])
        execution_path = command_path.with_name(command_path.name.replace('.command.json', '.execution.json'))
        execution = json.loads(execution_path.read_text())
        command_record = json.loads(command_path.read_text())
        if any(execution.get(k) != command_record.get(k) for k in ('command', 'cwd', 'started_at', 'stdout_ref', 'stderr_ref')):
            raise ValueError('Historical execution companion differs from retained command')
        spec = _runner_spec(data['command'])
        if spec is None:
            raise ValueError('Historical command has no supported runner identity')
        prefix, runner, args = spec
        actual = execution['command']
        if (actual[:len(prefix)] != prefix or actual[len(prefix):len(prefix)+1] != ['-c']
                or actual[len(prefix)+2] != runner or actual[len(prefix)+4:] != args
                or execution.get('cwd') != data['cwd'] or execution.get('exit_code') != data['exit_code']):
            raise ValueError('Historical companion does not bind native command/cwd/result')
        machine_path = Path(actual[len(prefix)+3]).resolve()
        if not machine_path.is_relative_to(state) or json.loads(machine_path.read_text()) != data['machine']:
            raise ValueError('Historical companion machine differs from retained baseline')
        output = b''
        for stream in ('stdout', 'stderr'):
            raw = _state_artifact(state, execution[stream + '_ref']).read_bytes()
            if hashlib.sha256(raw).hexdigest() != execution[stream + '_sha256']:
                raise ValueError('Historical companion raw digest differs')
            output += raw
        if output != data.get('output', '').encode():
            raise ValueError('Historical companion raw differs from baseline output')
        identity = dict(execution, execution_id='retained-execution-sha256:' + hashlib.sha256(execution_path.read_bytes()).hexdigest())
    else:
        if not data.get('output_ref') or not data.get('output_sha256'):
            raise ValueError('Execution requires retained output reference and digest')
        _retained_output(data, state)
    if not isinstance(identity.get('execution_id'), str) or not identity['execution_id']:
        raise ValueError('Missing actual execution identity')
    started = datetime.fromisoformat(identity['started_at'].replace('Z', '+00:00'))
    completed = datetime.fromisoformat(identity['completed_at'].replace('Z', '+00:00'))
    if not started.tzinfo or not completed.tzinfo or completed < started or completed > datetime.now(timezone.utc):
        raise ValueError('Execution timestamps invalid')
    return identity['execution_id'], started, completed


def _test_identities(machine, cwd, root):
    identities = {}
    for test_id, outcome in machine['test_results'].items():
        if machine['runner'] == 'pytest':
            path, *parts = test_id.split('::')
            sources = [Path(s).resolve() for s in machine['sources'] if Path(s).as_posix().endswith('/' + path)]
            if len(sources) != 1:
                raise ValueError('Test identity has missing/ambiguous candidate source')
            identity = sources[0].relative_to(root).as_posix() + '::' + '::'.join(parts)
        else:
            # Discovery module prefixes depend on cwd/-t; canonicalize by source.
            sources = [Path(s).resolve() for s in machine['sources']
                       if test_id.startswith(Path(s).stem + '.') or '.' + Path(s).stem + '.' in test_id]
            if len(sources) != 1:
                raise ValueError('Unittest identity has missing/ambiguous candidate source')
            source = sources[0]
            suffix = test_id.split(source.stem + '.', 1)[1]
            identity = source.relative_to(root).as_posix() + '::' + suffix
        identities[(machine['runner'], identity)] = outcome
    return identities


def check_regression(current_path: str | None, baseline_path: str | None,
                     xml_mode: bool = False, *, verified=None, candidate_root=None) -> tuple[str, str]:
    """Retain every required historical identity, with all current results passing."""
    try:
        if not baseline_path or not current_path:
            raise ValueError('Required regression baseline/current missing')
        baseline, current = Path(baseline_path).resolve(), Path(current_path).resolve()
        if baseline == current or baseline.read_bytes() == current.read_bytes():
            raise ValueError('Baseline cannot be current same path or copied current execution')
        historical = json.loads(baseline.read_text())
        data = json.loads(current.read_text())
        if not _machine_valid(historical.get('machine')) or not _machine_valid(data.get('machine')):
            raise ValueError('Regression requires machine test identities/results')
        if not historical.get('candidate_fingerprint') or not isinstance(historical.get('dependency_context'), dict):
            raise ValueError('Historical candidate/dependency identity missing')
        old_id, _, old_end = _execution_identity(baseline, historical)
        new_id, new_start, _ = _execution_identity(current, data)
        if old_id == new_id or old_end >= new_start:
            raise ValueError('Baseline is not a distinct earlier actual execution')
        root = Path(candidate_root or data.get('candidate_root') or data['cwd']).resolve()
        if Path(historical.get('candidate_root', historical['cwd'])).resolve() != root:
            raise ValueError('Historical baseline belongs to another candidate root')
        prior = _test_identities(historical['machine'], historical['cwd'], root)
        results = {}
        for evidence, machine in verified if verified is not None else [(data, data['machine'])]:
            current_state = Path(evidence.get('state_dir', str(current.parent))).resolve()
            execution_id, started, _ = _execution_identity(current_state / 'current-evidence.json', evidence)
            if old_id == execution_id or old_end >= started:
                raise ValueError('Baseline is a current/workspace execution, not independent history')
            results.update(_test_identities(machine, evidence['cwd'], root))
        missing = {i for i in prior if results.get(i) != 'passed'}
        if missing:
            raise ValueError('Required historical identities missing/regressed: ' + ', '.join(sorted(i for _, i in missing)))
        if any(outcome != 'passed' for outcome in results.values()):
            raise ValueError('Current regression evidence is not entirely passing')
        failures = sum(outcome in ('failed', 'error') for outcome in prior.values())
        return 'PASS', f'All required historical identities retained and now passing; {failures} historical failures disclosed'
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        return 'FAIL', str(exc)


def evaluate_contract(required: str, test_output_path: str | None,
                       workspace_evidence: list[str] | None,
                       base_branch: str, recovery_ledger_path: str | None,
                       locale: str = "en", fast_lane: bool = False,
                       xml_path: str | None = None,
                       tool_guard_path: str | None = None,
                       workspace_cache: str | None = None,
                       regression_baseline: str | None = None,
                       regression_check: bool = False, candidate_root=None,
                       state_dir=None, lane_id=None) -> dict:
    """Evaluate every applicable checker once and reuse its result."""
    level_order = {"L0": 0, "L1": 1, "L2": 2, "L3": 3, "L4": 4}
    need_workspace = level_order[required] >= level_order["L3"] and not fast_lane
    need_merge_ready = required == "L4" and not fast_lane
    need_regression = (regression_check or level_order[required] >= level_order["L3"]) and not fast_lane

    evidence, _ = _load_test_evidence(test_output_path)
    root = candidate_root or (evidence or {}).get("candidate_root") or (evidence or {}).get("cwd")
    if not isinstance(root, (str, Path)):
        root = None
    state = state_dir or (evidence or {}).get("state_dir") or (Path(root) / ".hermes/state" if root else None)
    if not isinstance(state, (str, Path)):
        state = None
    invocation, collections, verified = {}, {}, []
    initial_dependencies = dependency_context()
    initial_fingerprint, plan_digest, scope, scope_error = None, None, None, None
    try:
        if root and state:
            initial_fingerprint = compute_candidate_fingerprint(Path(root).resolve(), Path(state).resolve())
        if level_order[required] >= 2 and not fast_lane:
            plan_digest = hashlib.sha256(_state_artifact(Path(state).resolve(), 'plan.json').read_bytes()).hexdigest()
            scope = _accepted_scope(Path(root).resolve(), Path(state).resolve(), need_workspace=need_workspace)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        scope_error = str(exc)
    primary = _test_provenance_result(test_output_path, locale=locale, fast_lane=fast_lane,
                                     xml_path=xml_path, candidate_root=root, state_dir=state, invocation=invocation)
    if primary[0] == 'PASS':
        verified.append((evidence, primary[2]))
    workspace = _workspace_result(workspace_evidence or [], workspace_cache, root, state,
                                  invocation=invocation, verified=verified) if need_workspace or workspace_evidence else None
    package_scope = ('N/A', 'Not required below L2')
    cross_scope = ('N/A', 'Not required below L3')
    if level_order[required] >= 2 and not fast_lane:
        try:
            if scope is None:
                raise ValueError(scope_error or 'Accepted plan verification scope unavailable')
            package_scope = _scope_coverage(scope['packages'], Path(root).resolve(), Path(state).resolve(), verified, collections)
            if need_workspace:
                if workspace[0] != 'PASS':
                    raise ValueError(workspace[1])
                workspace_reports = verified[1:] if primary[0] == 'PASS' else verified
                workspace_scope = _scope_coverage([scope['workspace']], Path(root).resolve(), Path(state).resolve(), workspace_reports, collections)
                workspace = (*workspace_scope, workspace[2])
                cross_scope = _scope_coverage(scope['cross_package_checks'], Path(root).resolve(), Path(state).resolve(), workspace_reports, collections)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, subprocess.TimeoutExpired) as exc:
            if package_scope[0] != 'PASS':
                package_scope = ('FAIL', str(exc))
            if need_workspace:
                workspace = ('FAIL', str(exc), set())
                cross_scope = ('FAIL', str(exc))
    requirements = {
        "test_provenance": primary[:2],
        "package_scope": package_scope,
        "cross_package_checks": cross_scope,
        "workspace_evidence": workspace[:2] if need_workspace else ("N/A", "Not required below L3"),
        "regression_check": check_regression(
            test_output_path, regression_baseline, verified=verified, candidate_root=root
        ) if need_regression else ("N/A", "Not required below L3"),
        "base_freshness": check_base_freshness(base_branch, root) if need_merge_ready
        else ("N/A", "Not required below L4"),
        "recovery_context": check_recovery_context(recovery_ledger_path, root, state, lane_id) if need_merge_ready
        else ("N/A", "Not required below L4"),
        "flakes_blocked": check_flakes_blocked(test_output_path, locale=locale) if need_merge_ready
        else ("N/A", "Not required below L4"),
    }

    # P2-5: tool-guard check
    tg_status, tg_detail = check_tool_guard(tool_guard_path, root)
    requirements["tool_guard"] = (tg_status, tg_detail)

    observed_level = determine_observed_level(test_output_path, requirements, locale=locale, fast_lane=fast_lane)
    met = level_order.get(observed_level, 0) >= level_order.get(required, 0)
    missing = [key for key, (value, _) in requirements.items() if value in ("FAIL", "UNKNOWN", "WARN")]

    fingerprint = None
    if root and state:
        try:
            fingerprint = compute_candidate_fingerprint(Path(root), Path(state))
            if fingerprint != initial_fingerprint or dependency_context() != initial_dependencies:
                raise ValueError('Candidate or dependencies changed during evaluation')
            if plan_digest is not None and hashlib.sha256(_state_artifact(Path(state).resolve(), 'plan.json').read_bytes()).hexdigest() != plan_digest:
                raise ValueError('Accepted verification scope changed during evaluation')
        except (OSError, ValueError) as exc:
            missing.append("candidate_scan")
            requirements["candidate_scan"] = ("FAIL", str(exc))
    result = {
        "verdict": "SATISFIED" if met and not missing else "UNSATISFIED",
        "required_level": required,
        "observed_level": observed_level,
        "requirements": {key: value for key, (value, _) in requirements.items()},
        "requirement_details": {key: detail for key, (_, detail) in requirements.items()},
        "missing": missing,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "verification_scope_plan_sha256": plan_digest,
        "candidate_fingerprint": fingerprint,
        "fingerprint_version": FINGERPRINT_VERSION,
        "dependency_context": dependency_context(),
        "candidate_root": str(Path(root).resolve()) if root else None,
        "state_dir": str(Path(state).resolve()) if state else None,
        "lane_id": lane_id,

    }

    # P2-7: fix suggestions
    suggestions = _build_fix_suggestions(requirements, required, observed_level)
    if suggestions:
        result["fix_suggestions"] = suggestions

    return result


def main():
    parser = argparse.ArgumentParser(description="Green Contract Validator")
    parser.add_argument("--required", required=True, choices=["L0", "L1", "L2", "L3", "L4"],
                        help="Required green level")
    parser.add_argument("--test-output", help="Path to structured test evidence JSON")
    parser.add_argument("--xml", help="Supplementary JUnit counts; structured command JSON is still required")
    parser.add_argument("--workspace-evidence", action="append", default=[],
                        help="Reproducible workspace report; repeat for each independent report")
    parser.add_argument("--workspace-cache", help="Write workspace evidence hints; never skips command replay")
    parser.add_argument("--base-branch", default="main", help="Base branch name")
    parser.add_argument("--recovery-ledger", help="Path to recovery ledger file")
    parser.add_argument("--locale", choices=["en", "zh"], default="en",
                        help="Test-runner signature locale")
    parser.add_argument("--fast-lane", action="store_true",
                        help="Fast-route L0/L1 depth; provenance remains enforced")
    parser.add_argument("--tool-guard", help="Path to tool-guard.py for L1.5 check")
    parser.add_argument("--baseline", help="Path to baseline test results for regression check")
    parser.add_argument("--regression", action="store_true",
                        help="Enable regression check (auto-enabled for L3+)")

    parser.add_argument("--candidate-root", help="Expected candidate root; defaults to invocation cwd")
    parser.add_argument("--state-dir", help="Evidence directory excluded from candidate hash")
    parser.add_argument("--lane-id", help="Expected recovery lane")
    args = parser.parse_args()

    result = evaluate_contract(
        args.required, args.test_output,
        args.workspace_evidence or [],
        args.base_branch, args.recovery_ledger,
        locale=args.locale, fast_lane=args.fast_lane,
        xml_path=args.xml, tool_guard_path=args.tool_guard,
        workspace_cache=args.workspace_cache,
        regression_baseline=args.baseline,
        regression_check=args.regression,
        candidate_root=args.candidate_root or Path.cwd(), state_dir=args.state_dir,
        lane_id=args.lane_id,
    )

    print(json.dumps(result, indent=2))
    sys.exit(0 if result["verdict"] == "SATISFIED" else 1)


if __name__ == "__main__":
    main()
