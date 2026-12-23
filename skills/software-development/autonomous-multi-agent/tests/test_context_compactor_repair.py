"""M1 regression: lossless authority/history; local pack, not live agents."""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/context_compactor.py"
spec = importlib.util.spec_from_file_location("repair_compactor", SCRIPT)
assert spec is not None and spec.loader is not None
cc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc)


@pytest.fixture
def history():
    return [
        {"role": "user", "content": "approval=APPROVED candidate=tree-A FAIL blockers=review next=independent-review"},
        {"role": "assistant", "content": [{"type": "text", "text": "opaque tool truth"}], "tool_calls": [{"id": "call-1"}]},
        {"role": "user", "content": "latest"},
    ]


def test_legacy_call_without_safe_archive_is_lossless(history):
    assert cc.compact_context(history, 1) == history
    assert cc.compact_context(history, 0, False) == history


@pytest.mark.parametrize("keep", [-1, 1.5, True, "0", None])
def test_illegal_keep_last_rejected(history, keep):
    with pytest.raises((ValueError, TypeError)):
        cc.compact_context(history, keep)


@pytest.mark.parametrize("keep", [0, 1])
def test_archive_roundtrip_and_canonical_truth(history, tmp_path, keep):
    state = {"approval": "APPROVED", "candidate": "tree-A", "review": "FAIL", "blockers": ["review"], "next": "independent-review"}
    archive = tmp_path / "archive.json"
    compacted = cc.compact_context(history, keep, archive_path=archive, canonical_state=state)
    assert cc.restore_context(compacted) == history
    payload = json.loads(archive.read_text())
    assert payload["canonical_state"] == state
    assert payload["messages"] == history
    assert compacted[0]["canonical_state"] == state
    assert os.stat(archive).st_mode & 0o777 == 0o600
    assert len(compacted) == keep + 1


def test_multiple_rounds_recover_without_old_archive(history, tmp_path):
    first = cc.compact_context(history, 1, archive_path=tmp_path / "first.json", canonical_state={"review": "FAIL"})
    second_input = first + [{"role": "user", "content": "candidate=tree-B next=independent-review"}]
    second = cc.compact_context(second_input, 1, archive_path=tmp_path / "second.json", canonical_state={"candidate": "tree-B"})
    (tmp_path / "first.json").unlink()
    assert cc.restore_context(second) == history + second_input[-1:]
    assert json.loads((tmp_path / "second.json").read_text())["state_history"] == [{"review": "FAIL"}]


def test_archive_failure_and_no_note_never_drop_history(history, tmp_path):
    bad = tmp_path / "not-a-directory"
    bad.write_text("keep me")
    assert cc.compact_context(history, 1, archive_path=bad / "archive.json") == history
    assert cc.compact_context(history, 1, False, archive_path=tmp_path / "archive.json") == history


def test_tampered_archive_blocks_next_lossy_round(history, tmp_path):
    archive = tmp_path / "archive.json"
    first = cc.compact_context(history, 1, archive_path=archive)
    archive.write_text('{}')
    with pytest.raises(ValueError):
        cc.restore_context(first)
    assert cc.compact_context(first, 0, archive_path=tmp_path / "second.json") == first


@pytest.mark.parametrize("bad", [None, {}, ["bad"], [{"content": "missing role"}], [{"role": "user"}]])
def test_bad_message_shapes_rejected(bad):
    with pytest.raises((TypeError, ValueError)):
        cc.compact_context(bad, 1)


def test_existing_archive_and_fsync_failure_are_lossless(history, tmp_path, monkeypatch):
    archive = tmp_path / "existing.json"
    archive.write_text("do not overwrite")
    assert cc.compact_context(history, 0, archive_path=archive) == history
    assert archive.read_text() == "do not overwrite"
    def fail_fsync(fd):
        raise OSError("storage unavailable")
    monkeypatch.setattr(cc.os, "fsync", fail_fsync)
    new_archive = tmp_path / "new.json"
    assert cc.compact_context(history, 0, archive_path=new_archive) == history
    assert not new_archive.exists()


def test_cli_archive_output_alias_rejected(history, tmp_path):
    source = tmp_path / "messages.json"
    source.write_text(json.dumps(history))
    target = tmp_path / "archive.json"
    proc = subprocess.run([sys.executable, str(SCRIPT), "compact", "--history-file", str(source), "--keep-last", "0", "--archive-file", str(target), "--output", str(target)], capture_output=True, text=True)
    assert proc.returncode != 0
    assert not target.exists()


def test_cli_corrupt_jsonl_fails_without_output(tmp_path):
    source = tmp_path / "messages.jsonl"
    source.write_text('{"role":"user","content":"approval"}\nBROKEN\n')
    output = tmp_path / "out.json"
    proc = subprocess.run([sys.executable, str(SCRIPT), "compact", "--history-file", str(source), "--output", str(output)], capture_output=True, text=True)
    assert proc.returncode != 0
    assert not output.exists()


def test_cli_roundtrip_recompact_and_unknown_window(history, tmp_path):
    source = tmp_path / "messages.jsonl"
    source.write_text("\n".join(json.dumps(m) for m in history))
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"review": "FAIL", "next": "independent-review"}))
    output = tmp_path / "out.json"
    cmd = [sys.executable, str(SCRIPT), "compact", "--history-file", str(source), "--keep-last", "0", "--canonical-state-file", str(state), "--output", str(output)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert cc.restore_context(json.loads(output.read_text())) == history
    again = subprocess.run([sys.executable, str(SCRIPT), "compact", "--history-file", str(output), "--keep-last", "0"], capture_output=True, text=True)
    assert again.returncode == 0, again.stderr
    assert cc.restore_context(json.loads(again.stdout)) == history
    estimate = subprocess.run([sys.executable, str(SCRIPT), "estimate", "--model", "unknown-upstream", "--plan-file", str(state)], capture_output=True, text=True)
    result = json.loads(estimate.stdout)
    assert result["context_window_source"] == "fallback_estimate"
    assert result["effective_context_window_verified"] is False
