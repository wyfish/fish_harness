"""B3 descriptor-bound reads: no symlink following or special-file wait.

These tests do not claim isolation from same-user writes to an open inode.
"""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

import pytest

PACK = Path(__file__).resolve().parents[2]
SCRIPTS = PACK / 'workflow-shared-references/scripts'
sys.path.insert(0, str(SCRIPTS))
import recovery_ledger as rec
import lane_event as lane
from gate_enforcer import compute_candidate_fingerprint


@pytest.fixture
def context(tmp_path):
    root = tmp_path / 'candidate'
    state = root / '.hermes/state'
    state.mkdir(parents=True)
    (root / 'app.py').write_text('value = 1\n')
    fingerprint = compute_candidate_fingerprint(root, state)
    output = 'descriptor recovery passed\n'
    command = [sys.executable, '-B', '-c', "print('descriptor recovery passed')"]
    data = dict(lane_id='b3', candidate_fingerprint=fingerprint, command=command,
                cwd=str(root), exit_code=0, output=output)
    row = dict(schema_version=2, lane_id='b3', scenario='stale_review',
               state='recovered', candidate_fingerprint=fingerprint,
               evidence_refs=['exec.json'])
    (state / 'exec.json').write_text(json.dumps(data))
    (state / 'ledger.jsonl').write_text(json.dumps(row) + '\n')
    return root, state, data, row


def validate(context):
    root, state, _, _ = context
    return rec.validate_recovery_ledger(state / 'ledger.jsonl', root, state, 'b3')


@pytest.mark.parametrize('plane', ['ledger', 'evidence', 'output'])
def test_fifo_rejected_without_writer_real_timeout(context, plane):
    root, state, data, _ = context
    target = state / {'ledger': 'ledger.jsonl', 'evidence': 'exec.json', 'output': 'out.txt'}[plane]
    if plane == 'output':
        data.pop('output')
        data.update(output_ref='out.txt', output_sha256=hashlib.sha256(b'ignored').hexdigest())
        (state / 'exec.json').write_text(json.dumps(data))
    if target.exists():
        target.unlink()
    os.mkfifo(target)
    code = (f'import sys; sys.path.insert(0,{str(SCRIPTS)!r}); import recovery_ledger as r; '
            f'r.validate_recovery_ledger({str(state / "ledger.jsonl")!r},'
            f'{str(root)!r},{str(state)!r},"b3")')
    try:
        result = subprocess.run([sys.executable, '-B', '-c', code], capture_output=True,
                                text=True, timeout=2)
    except subprocess.TimeoutExpired:
        pytest.fail('FIFO input hung before rejection')
    assert result.returncode != 0
    assert 'ValueError' in result.stderr and 'regular file' in result.stderr


@pytest.mark.parametrize('kind', ['directory', 'socket', 'device'])
def test_nonregular_rejected_before_read(tmp_path, kind, monkeypatch):
    path = tmp_path / 'input'
    sock = None
    if kind == 'directory':
        path.mkdir()
    elif kind == 'socket':
        sock = socket.socket(socket.AF_UNIX)
        monkeypatch.chdir(tmp_path)
        sock.bind(path.name)
    else:
        path = Path('/dev/null')
    try:
        with pytest.raises(ValueError):
            rec._read_bounded(path, 'ledger')
    finally:
        if sock:
            sock.close()


@pytest.mark.parametrize('plane', ['ledger', 'evidence', 'output'])
def test_symlink_inputs_rejected(context, plane):
    root, state, data, _ = context
    target = state / {'ledger': 'ledger.jsonl', 'evidence': 'exec.json', 'output': 'out.txt'}[plane]
    if plane == 'output':
        content = data.pop('output').encode()
        data.update(output_ref='out.txt', output_sha256=hashlib.sha256(content).hexdigest())
        target.write_bytes(content)
        (state / 'exec.json').write_text(json.dumps(data))
    outside = root / 'outside'
    outside.write_bytes(target.read_bytes())
    target.unlink()
    target.symlink_to(outside)
    with pytest.raises(ValueError):
        validate(context)


def test_reference_leaf_replacement_at_open_rejected(context, monkeypatch):
    root, state, data, _ = context
    content = data.pop('output').encode()
    target = state / 'out.txt'
    target.write_bytes(content)
    outside = root / 'outside'
    outside.write_bytes(content)
    data.update(output_ref='out.txt', output_sha256=hashlib.sha256(content).hexdigest())
    original = os.open
    swapped = []
    def replace(path, flags, *args, **kwargs):
        if str(path) in ('out.txt', str(target)) and not swapped:
            swapped.append(True)
            target.unlink()
            target.symlink_to(outside)
        return original(path, flags, *args, **kwargs)
    monkeypatch.setattr(rec.os, 'open', replace)
    # Legacy uses Path.open: inject the same real replacement at that boundary.
    original_path_open = Path.open
    def replace_legacy(path, *args, **kwargs):
        if path == target and not swapped:
            swapped.append(True)
            target.unlink()
            target.symlink_to(outside)
        return original_path_open(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'open', replace_legacy)
    with pytest.raises(ValueError):
        rec._execution_evidence(data, 'b3', data['candidate_fingerprint'], root, state)
    assert swapped


@pytest.mark.parametrize('after_pin', [False, True])
def test_parent_replacement_does_not_follow_outside(context, monkeypatch, after_pin):
    root, state, data, _ = context
    nested = state / 'nested'
    nested.mkdir()
    target = nested / 'out.txt'
    content = data.pop('output').encode()
    target.write_bytes(content)
    outside = root / 'outside'
    outside.mkdir()
    (outside / 'out.txt').write_bytes(content)
    original_inode = target.stat().st_ino
    original_read = os.read
    def checked_read(fd, size):
        assert os.fstat(fd).st_ino == original_inode
        return original_read(fd, size)
    monkeypatch.setattr(rec.os, 'read', checked_read)
    data.update(output_ref='nested/out.txt', output_sha256=hashlib.sha256(content).hexdigest())
    original = os.open
    swapped = []
    def swap():
        nested.rename(state / 'pinned-original')
        nested.symlink_to(outside, target_is_directory=True)
        swapped.append(True)
    def replace(path, flags, *args, **kwargs):
        if str(path) == 'nested' and not swapped:
            if after_pin:
                fd = original(path, flags, *args, **kwargs)
                swap()
                return fd
            swap()
        return original(path, flags, *args, **kwargs)
    monkeypatch.setattr(rec.os, 'open', replace)
    # Legacy replacement after its resolve/is_file precheck.
    original_path_open = Path.open
    def replace_legacy(path, *args, **kwargs):
        if path == target and not swapped:
            swap()
        return original_path_open(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'open', replace_legacy)
    if after_pin:
        result = rec._execution_evidence(data, 'b3', data['candidate_fingerprint'], root, state)
        assert result[1] == content.decode()
    else:
        with pytest.raises(ValueError):
            rec._execution_evidence(data, 'b3', data['candidate_fingerprint'], root, state)
    assert swapped


def test_legal_inline_and_outputref_replay(context, monkeypatch):
    root, state, data, _ = context
    original = rec._replay
    calls = []
    def replay(*args):
        calls.append(args)
        return original(*args)
    monkeypatch.setattr(rec, '_replay', replay)
    assert len(validate(context)) == 1
    content = data.pop('output').encode()
    (state / 'out.txt').write_bytes(content)
    data.update(output_ref='out.txt', output_sha256=hashlib.sha256(content).hexdigest())
    (state / 'exec.json').write_text(json.dumps(data))
    assert len(validate(context)) == 1
    assert len(calls) == 2


@pytest.mark.parametrize('field', ['event', 'route', 'fault_class', 'provenance'])
@pytest.mark.parametrize('bad', [[], {}, None, False, 42])
def test_enum_bad_type_structured_errors(field, bad):
    data = dict(event='lane.started', route='full', fault_class='', provenance='test',
                lane_id='b3', timestamp='now')
    data[field] = bad
    errors = lane.validate_event(data)
    assert errors and any(field in error for error in errors)


@pytest.mark.parametrize('data', [[], None, 42, 'event'])
def test_event_not_object_structured_error(data):
    assert lane.validate_event(data)


@pytest.mark.parametrize('plane', ['evidence', 'output'])
def test_fifo_replacement_at_open_real_timeout(context, plane):
    root, state, data, _ = context
    name = 'exec.json' if plane == 'evidence' else 'out.txt'
    if plane == 'output':
        content = data.pop('output').encode()
        (state / name).write_bytes(content)
        data.update(output_ref=name, output_sha256=hashlib.sha256(content).hexdigest())
        (state / 'exec.json').write_text(json.dumps(data))
    code = (f'import sys, os; sys.path.insert(0,{str(SCRIPTS)!r}); '
            'import recovery_ledger as r; from pathlib import Path\n'
            f'target=Path({str(state / name)!r}); original=os.open; swapped=[]\n'
            'def replace(path, flags, *args, **kwargs):\n'
            f' if str(path)=={name!r} and not swapped:\n'
            '  swapped.append(True); target.unlink(); os.mkfifo(target)\n'
            ' return original(path, flags, *args, **kwargs)\n'
            'r.os.open=replace\n'
            f'r.validate_recovery_ledger({str(state / "ledger.jsonl")!r},'
            f'{str(root)!r},{str(state)!r},"b3")')
    try:
        result = subprocess.run([sys.executable, '-B', '-c', code], capture_output=True,
                                text=True, timeout=2)
    except subprocess.TimeoutExpired:
        pytest.fail('FIFO replacement hung during secure open')
    assert result.returncode != 0 and 'regular file' in result.stderr


def test_descriptor_size_read_bound_and_growth(tmp_path, monkeypatch):
    target = tmp_path / 'input'
    target.write_bytes(b'x' * rec.MAX_EVIDENCE_BYTES)
    original_read, original_stat = os.read, os.fstat
    requested = []
    checked = []
    def read(fd, size):
        assert fd in checked  # regular-file fstat precedes any read
        requested.append(size)
        return original_read(fd, size)
    def checked_stat(fd):
        checked.append(fd)
        return original_stat(fd)
    monkeypatch.setattr(rec.os, 'read', read)
    monkeypatch.setattr(rec.os, 'fstat', checked_stat)
    assert len(rec._read_bounded(target, 'output')) == rec.MAX_EVIDENCE_BYTES
    assert sum(requested) == rec.MAX_EVIDENCE_BYTES + 1
    grown = []
    def grow(fd):
        info = original_stat(fd)
        if not grown:
            grown.append(True)
            with target.open('ab') as stream:
                stream.write(b'x')
        return info
    monkeypatch.setattr(rec.os, 'fstat', grow)
    with pytest.raises(ValueError, match='limit exceeded'):
        rec._read_bounded(target, 'output')


def test_fd_cleanup_success_and_rejection(tmp_path, monkeypatch):
    original_open, original_close = os.open, os.close
    opened, closed = [], []
    def tracked_open(*args, **kwargs):
        fd = original_open(*args, **kwargs)
        opened.append(fd)
        return fd
    def tracked_close(fd):
        closed.append(fd)
        return original_close(fd)
    monkeypatch.setattr(rec.os, 'open', tracked_open)
    monkeypatch.setattr(rec.os, 'close', tracked_close)
    target = tmp_path / 'regular'
    target.write_bytes(b'valid')
    assert rec._read_bounded(target, 'ledger') == b'valid'
    with pytest.raises(ValueError):
        rec._read_bounded(tmp_path, 'ledger')
    assert opened and sorted(opened) == sorted(closed)
