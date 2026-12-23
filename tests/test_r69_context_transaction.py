"""r69: Phase 1 transactional, fail-closed context compaction.

Covers compaction/start -> compaction(commit) -> compaction/end ordering,
surface generation / sequence CAS, orphan-start recovery, busy locking,
summary truncation / non-shrinking / deterministic fallback fail-closed rules,
the compaction recovery ladder, and backward-compatible legacy projection.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def _make_loop_ctx(root: pathlib.Path):
    from fish_harness.builtin_tools import register_builtin_tools
    from fish_harness.kernel import Context
    from fish_harness.permissions import PermissionEngine
    from fish_harness.prompt import PromptBuilder
    from fish_harness.tools import ToolContext, ToolPipeline, ToolRegistry

    kernel = Context()
    registry = ToolRegistry()
    register_builtin_tools(registry, root=root)
    permissions = PermissionEngine(mode="workspace-write", root=root)
    tool_ctx = ToolContext(cwd=root, kernel=kernel, permissions=permissions,
                           config={"max_output_chars": 4000})
    pipeline = ToolPipeline(kernel, registry, tool_ctx)
    builder = PromptBuilder()
    builder.add("identity", "sys", priority=10)
    return kernel, pipeline, tool_ctx, builder


def _big_history(log, count=6, size=300):
    for i in range(count):
        log.append("user_message", text=f"old {i} " + "x" * size)
        log.append("assistant_message", text=f"answer {i} " + "y" * (size // 2), tool_calls=[])


def _run_compact(base: pathlib.Path, provider, *, config_extra=None, log_setup=None):
    from fish_harness.loop import AgentLoop
    from fish_harness.session import SessionStore
    from fish_harness.thread import Thread
    from fish_harness.types import Compact

    root = base / "project"
    home = base / "home"
    root.mkdir(parents=True, exist_ok=True)
    home.mkdir(parents=True, exist_ok=True)
    kernel, pipeline, tool_ctx, builder = _make_loop_ctx(root)
    store = SessionStore(home / "sessions")
    log = store.create(cwd=str(root), model="mock")
    _big_history(log)
    if log_setup is not None:
        log_setup(log)
    config = {"model": "mock", "home": str(home), "context_window": 700,
              "auto_compact_threshold": 0.9, "context_engine": "staged",
              "context_tail_ratio": 0.15, "prune_tool_min_chars": 100,
              "max_compactions_per_turn": 1, "summary_timeout_seconds": 3,
              "context_checkpoint_before_compress": True}
    config.update(config_extra or {})
    loop = AgentLoop(kernel, provider, pipeline, tool_ctx, builder, config=config, variables={})
    thread = Thread(kernel, log=log, engine=loop, cwd=str(root))
    thread.start()
    thread.submit(Compact(force=True))
    ok = thread.wait_idle(timeout=5)
    events = thread.drain_events()
    thread.stop(timeout=2)
    return {"log": log, "events": events, "thread": thread, "home": home,
            "root": root, "loop": loop, "idle": ok}


class TransactionProtocolTests(unittest.TestCase):
    def test_compaction_is_start_commit_end_with_single_projection_commit(self):
        from fish_harness.providers import MockProvider

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            result = _run_compact(pathlib.Path(tmp), MockProvider([{"text": "TXN-SUMMARY"}]))
            events = result["events"]
            compact_events = [e for e in events if e.type == "compaction"]
            self.assertEqual(len(compact_events), 1)
            commit = compact_events[0]
            ids = [e for e in events if e.type in ("compaction/start", "compaction", "compaction/end")]
            self.assertEqual([e.type for e in ids],
                             ["compaction/start", "compaction", "compaction/end"],
                             "transaction events must bracket the single commit event")
            start, end = ids[0], ids[2]
            cid = commit.data.get("compaction_id")
            self.assertTrue(cid, "commit must carry compaction_id")
            self.assertEqual(start.data.get("compaction_id"), cid)
            self.assertEqual(end.data.get("compaction_id"), cid)
            self.assertIsNone(end.data.get("error"))
            self.assertEqual(commit.data.get("summary"), "TXN-SUMMARY")
            self.assertEqual(commit.data.get("trigger"), "manual")
            for key in ("base_generation", "surface_generation", "shadowed_seqs",
                        "shadowed_range", "start_seq"):
                self.assertIn(key, commit.data, f"commit missing {key}")
            self.assertEqual(commit.data["surface_generation"],
                             commit.data["base_generation"] + 1)
            self.assertEqual(start.data.get("base_generation"), commit.data["base_generation"])
            relevant = [e for e in result["log"].events
                        if e.type in ("compaction/start", "compaction", "compaction/end")]
            self.assertEqual(relevant[-1].type, "compaction/end")
            self.assertIn("TXN-SUMMARY", result["log"].messages()[0].content)
            self.assertIn("compaction/start", [e.type for e in result["log"].events])
            self.assertIn("compaction", [e.type for e in result["log"].events])

    def test_surface_generation_legacy_projection_and_start_end_are_log_only(self):
        from fish_harness.session import SessionLog
        from fish_harness.types import ToolCall

        self.assertTrue(hasattr(SessionLog, "surface_generation"), "missing surface_generation")
        log = SessionLog(session_id="s-gen")
        log.append("user_message", text="q")
        log.append("assistant_message", text="", tool_calls=[
            {"id": "c1", "name": "shell", "arguments": {"command": "ls"}}])
        tool_event = log.append("tool_result", tool_call_id="c1", name="shell", content="X" * 500)
        base_messages = log.messages()
        self.assertEqual(log.surface_generation(), 0)
        log.append("compaction/start", compaction_id="cp1", base_generation=0, base_seq=tool_event.seq)
        self.assertEqual(log.surface_generation(), 0, "start is lock-only, not a surface replacement")
        self.assertEqual(len(log.messages()), len(base_messages))
        log.append("tool_prune", replacements=[{"seq": tool_event.seq, "content": "[pruned]"}], pruned=1)
        self.assertEqual(log.surface_generation(), 1)
        self.assertTrue(log.messages()[-1].content.startswith("[pruned"))
        log.append("compaction", summary="LEGACY-OK", tail=[{"role": "user", "content": "now"}],
                   compaction_id="cp1", base_generation=1, surface_generation=2, trigger="manual",
                   shadowed_seqs=[tool_event.seq], shadowed_range={"start": tool_event.seq, "end": tool_event.seq})
        self.assertEqual(log.surface_generation(), 2)
        log.append("compaction/end", compaction_id="cp1", error=None)
        self.assertEqual(log.surface_generation(), 2)
        messages = log.messages()
        self.assertEqual(len(messages), 2)
        self.assertIn("LEGACY-OK", messages[0].content)
        self.assertEqual(messages[1].content, "now")

    def test_changed_during_summary_aborts_without_commit(self):
        from fish_harness.providers import MockProvider

        holder = {}

        def script(messages, tools):
            log = holder.get("log")
            if log is not None:
                # Simulate a concurrent writer landing while summarization is pending.
                log.append("user_message", text="concurrent writer")
            return {"text": "SHOULD-NOT-COMMIT"}

        def setup(log):
            holder["log"] = log

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            result = _run_compact(pathlib.Path(tmp), MockProvider(script), log_setup=setup)
            events = result["events"]
            self.assertFalse([e for e in events if e.type == "compaction"],
                             "changed surface during summary must not commit")
            ends = [e for e in events if e.type == "compaction/end"]
            self.assertEqual(len(ends), 1)
            self.assertEqual((ends[0].data.get("error") or {}).get("code"), "changed")
            blocked = [e for e in events if e.type == "compaction_blocked"]
            self.assertEqual(len(blocked), 1)
            self.assertEqual(blocked[0].data.get("reason"), "changed")
            joined = "\n".join(m.content for m in result["log"].messages())
            self.assertNotIn("SHOULD-NOT-COMMIT", joined)
            self.assertIn("old 0", joined)
            self.assertIn("concurrent writer", joined)

    def test_orphan_start_recovered_on_open_and_active_start_returns_busy(self):
        from fish_harness.providers import MockProvider
        from fish_harness.session import SessionStore

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            store = SessionStore(base / "sessions")
            log = store.create(cwd=str(base), model="mock")
            log.append("user_message", text="keep me")
            log.append("compaction/start", compaction_id="orphan-1", trigger="manual",
                       base_generation=0, base_seq=log.events[-1].seq,
                       owner={"pid": 999999, "boot_id": "dead"})
            self.assertTrue(hasattr(log, "active_compaction_start"))
            self.assertEqual(log.active_compaction_start().data.get("compaction_id"), "orphan-1")
            reopened = store.open(log.session_id)
            self.assertIsNone(reopened.active_compaction_start(),
                              "dead-owner start must be recovered on session open")
            ends = [e for e in reopened.events if e.type == "compaction/end"]
            self.assertEqual(len(ends), 1)
            self.assertEqual(ends[0].data.get("compaction_id"), "orphan-1")
            self.assertEqual((ends[0].data.get("error") or {}).get("code"), "orphan_start")
            self.assertIn("keep me", [m.content for m in reopened.messages()])

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)

            def setup(log):
                from fish_harness.context_runtime import boot_id, register_compaction
                log.append("compaction/start", compaction_id="active-1", trigger="manual",
                           base_generation=0, base_seq=log.events[-1].seq,
                           owner={"pid": os.getpid(), "boot_id": boot_id()})
                register_compaction("active-1")

            try:
                result = _run_compact(base, MockProvider([{"text": "SHOULD-NOT-COMMIT"}]),
                                      log_setup=setup)
            finally:
                from fish_harness.context_runtime import unregister_compaction
                unregister_compaction("active-1")
            events = result["events"]
            self.assertFalse([e for e in events if e.type == "compaction"])
            skipped = [e for e in events if e.type == "compaction_skipped"]
            self.assertEqual(len(skipped), 1)
            self.assertEqual(skipped[0].data.get("reason"), "busy")
            self.assertIn("old 0", " ".join(m.content for m in result["log"].messages()))


class FailClosedSummaryTests(unittest.TestCase):
    def test_truncated_summary_fails_closed_unless_degraded_explicit(self):
        from fish_harness.providers import MockProvider

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            result = _run_compact(
                pathlib.Path(tmp), MockProvider([{"text": "LONG-" + "S" * 2000}]),
                config_extra={"max_summary_chars": 80})
            events = result["events"]
            self.assertFalse([e for e in events if e.type == "compaction"],
                             "truncated summary must not replace history by default")
            ends = [e for e in events if e.type == "compaction/end"]
            self.assertEqual(len(ends), 1)
            self.assertEqual((ends[0].data.get("error") or {}).get("code"), "summary_truncated")
            blocked = [e for e in events if e.type == "compaction_blocked"]
            self.assertEqual(len(blocked), 1)
            self.assertEqual(blocked[0].data.get("reason"), "summary_truncated")
            self.assertIn("old 0", " ".join(m.content for m in result["log"].messages()))

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            result = _run_compact(
                pathlib.Path(tmp), MockProvider([{"text": "LONG-" + "S" * 2000}]),
                config_extra={"max_summary_chars": 80, "context_degraded_fallback": True})
            compactions = [e for e in result["events"] if e.type == "compaction"]
            self.assertEqual(len(compactions), 1)
            self.assertTrue(compactions[0].data.get("degraded"))
            self.assertEqual(compactions[0].data.get("degraded_reason"), "summary_truncated")

    def test_finish_reason_length_is_truncated_failure(self):
        from fish_harness.providers import MockProvider

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            result = _run_compact(
                pathlib.Path(tmp),
                MockProvider([{"text": "HALF-SUMMARY", "finish_reason": "length"}]))
            self.assertFalse([e for e in result["events"] if e.type == "compaction"])
            ends = [e for e in result["events"] if e.type == "compaction/end"]
            self.assertEqual(len(ends), 1)
            self.assertEqual((ends[0].data.get("error") or {}).get("code"), "summary_truncated")

    def test_non_shrinking_summary_is_rejected(self):
        from fish_harness.providers import MockProvider

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            result = _run_compact(
                pathlib.Path(tmp), MockProvider([{"text": "S" * 6000}]),
                config_extra={"max_summary_chars": 20000, "context_window": 1200})
            self.assertFalse([e for e in result["events"] if e.type == "compaction"])
            ends = [e for e in result["events"] if e.type == "compaction/end"]
            self.assertEqual(len(ends), 1)
            self.assertEqual((ends[0].data.get("error") or {}).get("code"),
                             "summary_not_smaller")

    def test_deterministic_fallback_blocked_by_default_and_explicitly_allowed(self):
        from fish_harness.providers import MockProvider

        def boom(messages, tools):
            raise RuntimeError("summary provider down")

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            result = _run_compact(pathlib.Path(tmp), MockProvider(boom))
            events = result["events"]
            self.assertFalse([e for e in events if e.type == "compaction"])
            ends = [e for e in events if e.type == "compaction/end"]
            self.assertEqual(len(ends), 1)
            self.assertEqual((ends[0].data.get("error") or {}).get("code"),
                             "deterministic_fallback")
            blocked = [e for e in events if e.type == "compaction_blocked"]
            self.assertEqual(blocked[0].data.get("reason"), "deterministic_fallback")

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            result = _run_compact(pathlib.Path(tmp), MockProvider(boom),
                                  config_extra={"context_degraded_fallback": True})
            compactions = [e for e in result["events"] if e.type == "compaction"]
            self.assertEqual(len(compactions), 1)
            self.assertTrue(compactions[0].data.get("degraded"))
            self.assertIn("deterministic fallback", compactions[0].data.get("summary", ""))

    def test_checkpoint_required_failure_happens_before_start_event(self):
        from fish_harness.providers import MockProvider

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            home.mkdir()
            (home / "context_checkpoints").write_text("not-a-dir", encoding="utf-8")
            result = _run_compact(base, MockProvider([{"text": "NOPE"}]),
                                  config_extra={"context_checkpoint_required": True})
            events = result["events"]
            self.assertFalse([e for e in events if e.type == "compaction"])
            self.assertFalse([e for e in events if e.type == "compaction/start"],
                             "checkpoint failure must not acquire a transaction lock")
            failed = [e for e in events if e.type == "compaction_failed"]
            self.assertEqual(len(failed), 1)
            self.assertEqual(failed[0].data.get("reason"), "checkpoint_failed")


class RecoveryLadderTests(unittest.TestCase):
    def test_auto_compaction_failure_emits_blocked_and_turn_continues(self):
        from fish_harness.loop import AgentLoop
        from fish_harness.providers import MockProvider
        from fish_harness.session import SessionStore
        from fish_harness.thread import Thread
        from fish_harness.types import UserInput

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            root = base / "project"
            home = base / "home"
            root.mkdir()
            home.mkdir()
            kernel, pipeline, tool_ctx, builder = _make_loop_ctx(root)
            store = SessionStore(home / "sessions")
            log = store.create(cwd=str(root), model="mock")
            _big_history(log, count=4, size=200)
            calls = {"summary": 0, "normal": 0}

            def script(messages, tools):
                system = messages[0]["content"] if messages else ""
                if system.startswith("You compress conversation history"):
                    calls["summary"] += 1
                    raise RuntimeError("summary unavailable")
                calls["normal"] += 1
                return {"text": "normal reply"}

            loop = AgentLoop(kernel, MockProvider(script), pipeline, tool_ctx, builder,
                             config={"model": "mock", "home": str(home),
                                     "context_window": 400, "auto_compact_threshold": 0.2,
                                     "context_engine": "staged", "context_tail_ratio": 0.15,
                                     "prune_tool_min_chars": 100,
                                     "max_compactions_per_turn": 2,
                                     "summary_timeout_seconds": 3}, variables={})
            thread = Thread(kernel, log=log, engine=loop, cwd=str(root))
            thread.start()
            self.addCleanup(thread.stop)
            thread.submit(UserInput("continue please"))
            self.assertTrue(thread.wait_idle(timeout=5))
            events = thread.drain_events()
            self.assertFalse([e for e in events if e.type == "compaction"])
            blocked = [e for e in events if e.type == "compaction_blocked"]
            self.assertEqual(len(blocked), 1)
            self.assertEqual(blocked[0].data.get("reason"), "deterministic_fallback")
            self.assertEqual(calls["summary"], 1,
                             "blocked compaction must not retry every step in the same turn")
            self.assertIn("normal reply",
                          [e.data.get("text") for e in events if e.type == "assistant_message"])
            self.assertIn("turn_completed", [e.type for e in events])
            # Next turn resets the blocked latch and may try again.
            thread.submit(UserInput("try another turn"))
            self.assertTrue(thread.wait_idle(timeout=5))
            events2 = thread.drain_events()
            self.assertEqual(len([e for e in events2 if e.type == "compaction_blocked"]), 1)
            self.assertEqual(calls["summary"], 2)

    def test_provider_overflow_with_blocked_compaction_is_explicit_unrecoverable(self):
        from fish_harness.loop import AgentLoop
        from fish_harness.providers import MockProvider
        from fish_harness.session import SessionStore
        from fish_harness.thread import Thread
        from fish_harness.types import UserInput

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            root = base / "project"
            home = base / "home"
            root.mkdir()
            home.mkdir()
            kernel, pipeline, tool_ctx, builder = _make_loop_ctx(root)
            store = SessionStore(home / "sessions")
            log = store.create(cwd=str(root), model="mock")
            log.append("user_message", text="old question")
            log.append("assistant_message", text="old answer", tool_calls=[])
            calls = {"normal": 0}

            def script(messages, tools):
                system = messages[0]["content"] if messages else ""
                if system.startswith("You compress conversation history"):
                    raise RuntimeError("summary provider down")
                calls["normal"] += 1
                raise RuntimeError("maximum context length exceeded")

            loop = AgentLoop(kernel, MockProvider(script), pipeline, tool_ctx, builder,
                             config={"model": "mock", "home": str(home),
                                     "context_window": 128000, "auto_compact_threshold": 0.9,
                                     "context_engine": "staged", "context_tail_ratio": 0.15,
                                     "prune_tool_min_chars": 100,
                                     "max_compactions_per_turn": 1,
                                     "summary_timeout_seconds": 3}, variables={})
            thread = Thread(kernel, log=log, engine=loop, cwd=str(root))
            thread.start()
            self.addCleanup(thread.stop)
            thread.submit(UserInput("continue"))
            self.assertTrue(thread.wait_idle(timeout=5))
            events = thread.drain_events()
            types = [e.type for e in events]
            self.assertFalse([e for e in events if e.type == "compaction"])
            self.assertIn("compaction_blocked", types)
            unrecoverable = [e for e in events if e.type == "context_overflow_unrecoverable"]
            self.assertEqual(len(unrecoverable), 1)
            self.assertIn("turn_aborted", types)
            self.assertEqual(calls["normal"], 1, "must not retry provider without a committed reduction")

    def test_legacy_compaction_and_tool_prune_logs_still_replay(self):
        from fish_harness.session import SessionLog

        log = SessionLog(session_id="old-session")
        log.append("user_message", text="old ask")
        log.append("assistant_message", text="", tool_calls=[
            {"id": "c1", "name": "read_file", "arguments": {"path": "a.py"}}])
        ev = log.append("tool_result", tool_call_id="c1", name="read_file", content="RAW-" + "R" * 400)
        log.append("compaction", summary="OLD-SUMMARY", tail=[
            {"role": "user", "content": "latest"}],
            pruned_tool_results=1, summarized_messages=2)
        self.assertIn("OLD-SUMMARY", log.messages()[0].content)
        self.assertEqual(log.messages()[1].content, "latest")
        self.assertFalse(hasattr(log, "surface_generation") is False)


if __name__ == "__main__":
    unittest.main()
