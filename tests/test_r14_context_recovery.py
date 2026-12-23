"""r14: independent verification of session context management and recovery."""
from __future__ import annotations

import io
import json
import pathlib
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fish_harness.conversations import ConversationIndex
from fish_harness.providers import EchoProvider, MockProvider
from fish_harness.session import SessionStore
from fish_harness.types import Compact, UserInput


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


def _guarded(fn):
    def wrapper(self):
        try:
            fn(self)
        except AssertionError:
            raise
        except Exception as exc:
            self.fail(f"{type(exc).__name__}: {exc}")

    wrapper.__name__ = fn.__name__
    return wrapper


def _big_history(log, count: int = 8, size: int = 320) -> None:
    for i in range(count):
        log.append("user_message", text=f"old {i} " + "x" * size)
        log.append("assistant_message", text=f"answer {i} " + "y" * (size // 2), tool_calls=[])


class ContextRecoveryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.base = pathlib.Path(self._tmp.name)
        self.root = self.base / "project"
        self.home = self.base / "home"
        self.root.mkdir()
        self.home.mkdir()

    def _thread(self, store, log, provider, **overrides):
        from fish_harness.loop import AgentLoop
        from fish_harness.thread import Thread

        kernel, pipeline, tool_ctx, builder = _make_loop_ctx(self.root)
        config = {"model": "mock", "context_window": 500, "auto_compact_threshold": 0.2,
                  "context_engine": "staged", "context_tail_ratio": 0.15,
                  "prune_tool_min_chars": 100, "max_compactions_per_turn": 1}
        config.update(overrides)
        loop = AgentLoop(kernel, provider, pipeline, tool_ctx, builder, config=config, variables={})
        thread = Thread(kernel, log=log, engine=loop, cwd=str(self.root))
        thread.start()
        return thread

    @_guarded
    def test_torn_tail_and_corrupt_middle_are_recovered_with_backup(self):
        store = SessionStore(self.base / "sessions")
        log = store.create(cwd=str(self.root), model="mock")
        log.append("user_message", text="hello")
        log.append("assistant_message", text="world", tool_calls=[])
        path = self.base / "sessions" / f"{log.session_id}.jsonl"
        with path.open("a", encoding="utf-8") as fh:
            fh.write('{"seq": 4, "ts": "2026')
        recovered = store.open(log.session_id)
        self.assertEqual(len(recovered.events), 3)
        self.assertEqual([m.content for m in recovered.messages()], ["hello", "world"])
        backup = self.base / "sessions" / (log.session_id + ".jsonl.corrupt")
        self.assertTrue(backup.is_file())
        self.assertIn('"seq": 4', backup.read_text(encoding="utf-8"))
        # File is repaired atomically; appending continues from the last valid seq.
        recovered.append("user_message", text="after recovery")
        reopened = store.open(log.session_id)
        self.assertEqual(len(reopened.events), 4)
        self.assertEqual(reopened.events[-1].seq, 4)
        self.assertEqual(reopened.messages()[-1].content, "after recovery")

        log2 = store.create(cwd=str(self.root), model="mock")
        log2.append("user_message", text="a")
        log2.append("assistant_message", text="b", tool_calls=[])
        p2 = self.base / "sessions" / f"{log2.session_id}.jsonl"
        lines = p2.read_text(encoding="utf-8").splitlines()
        lines.insert(1, '{"seq": 2, "ts": "bad"')
        p2.write_text("\n".join(lines) + "\n", encoding="utf-8")
        middle = store.open(log2.session_id)
        self.assertEqual([m.content for m in middle.messages()], ["a", "b"])
        self.assertTrue((self.base / "sessions" / (log2.session_id + ".jsonl.corrupt")).is_file())

        index = ConversationIndex(self.home, sessions=store)
        rows = {row["id"]: row for row in index.list()}
        self.assertIn(log.session_id, rows)
        self.assertIn(log2.session_id, rows)
        self.assertGreaterEqual(rows[log.session_id]["message_count"], 3)

    @_guarded
    def test_truncated_session_resumes_in_new_thread_and_persists_reply(self):
        store = SessionStore(self.base / "sessions")
        log = store.create(cwd=str(self.root), model="mock")
        log.append("user_message", text="before crash")
        log.append("assistant_message", text="saved answer", tool_calls=[])
        path = self.base / "sessions" / f"{log.session_id}.jsonl"
        with path.open("a", encoding="utf-8") as fh:
            fh.write('{"seq": 4, "ts": "2026')  # simulate crash mid-write

        reopened = store.open(log.session_id)
        thread = self._thread(store, reopened, MockProvider([{"text": "resumed reply"}]),
                              auto_compact_threshold=0.99)
        self.addCleanup(thread.stop)
        thread.submit(UserInput("continue after crash"))
        self.assertTrue(thread.wait_idle(timeout=5))
        events = thread.drain_events()
        self.assertIn("resumed reply", [e.data.get("text") for e in events if e.type == "assistant_message"])
        fresh = store.open(log.session_id)
        self.assertEqual(fresh.messages()[-1].content, "resumed reply")
        self.assertTrue(fresh.events[-1].seq > reopened.events[2].seq)

    @_guarded
    def test_incomplete_turn_is_resumable_without_duplicate_processing(self):
        store = SessionStore(self.base / "sessions")
        log = store.create(cwd=str(self.root), model="mock")
        log.append("user_message", text="unanswered prompt")  # crash before assistant reply
        reopened = store.open(log.session_id)
        self.assertEqual([m.content for m in reopened.messages()], ["unanswered prompt"])
        thread = self._thread(store, reopened, MockProvider([{"text": "completed"}]), auto_compact_threshold=0.99)
        self.addCleanup(thread.stop)
        thread.submit(UserInput("new prompt after restart"))
        self.assertTrue(thread.wait_idle(timeout=5))
        events = thread.drain_events()
        self.assertIn("completed", [e.data.get("text") for e in events if e.type == "assistant_message"])
        fresh = store.open(log.session_id)
        self.assertEqual([m.role for m in fresh.messages()], ["user", "user", "assistant"])
        self.assertEqual(fresh.messages()[-2].content, "new prompt after restart")

    @_guarded
    def test_auto_compaction_persists_and_resumes_with_summary_and_tail(self):
        store = SessionStore(self.base / "sessions")
        log = store.create(cwd=str(self.root), model="mock", extra={"provider": "mock"})
        _big_history(log)
        captured = []

        def script(messages, tools):
            system = messages[0]["content"] if messages else ""
            if system.startswith("You compress conversation history"):
                return {"text": "RESUME-SUMMARY-KEEP-API"}
            captured.append(messages)
            return {"text": "answer after restart"}

        thread = self._thread(store, log, MockProvider(script), context_window=500,
                              auto_compact_threshold=0.2, context_tail_ratio=0.15)
        self.addCleanup(thread.stop)
        thread.submit(UserInput("current task alpha"))
        self.assertTrue(thread.wait_idle(timeout=5))
        events = thread.drain_events()
        compactions = [e for e in events if e.type == "compaction"]
        self.assertEqual(len(compactions), 1)
        data = compactions[0].data
        self.assertLess(data["tokens_after"], data["tokens_before"])
        self.assertIn("RESUME-SUMMARY-KEEP-API", data["summary"])
        self.assertTrue(data.get("forgotten_seqs"))
        thread.stop()

        # Simulate process restart: reopen from disk, build a fresh loop/thread.
        store2 = SessionStore(self.base / "sessions")
        reopened = store2.open(log.session_id)
        self.assertTrue(any(e.type == "compaction" for e in reopened.events))
        projected = reopened.messages()
        self.assertTrue(projected[0].content.startswith("[compaction summary]"))
        self.assertIn("RESUME-SUMMARY-KEEP-API", projected[0].content)
        self.assertIn("current task alpha", "\n".join(m.content for m in projected))

        captured.clear()
        thread2 = self._thread(store2, reopened, MockProvider(script), context_window=500,
                               auto_compact_threshold=0.99, context_tail_ratio=0.15)
        self.addCleanup(thread2.stop)
        thread2.submit(UserInput("follow up beta"))
        self.assertTrue(thread2.wait_idle(timeout=5))
        self.assertTrue(captured, "normal provider call missing after resume")
        sent = captured[-1]
        self.assertEqual(sent[0]["role"], "system")
        joined = "\n".join(m.get("content", "") for m in sent)
        self.assertIn("RESUME-SUMMARY-KEEP-API", joined)
        self.assertIn("current task alpha", joined)
        self.assertIn("follow up beta", joined)
        fresh = store2.open(log.session_id)
        self.assertEqual(fresh.last_assistant_text(), "answer after restart")
        index = ConversationIndex(self.home, sessions=store2)
        row = index.get(log.session_id)
        self.assertIsNotNone(row)
        self.assertGreaterEqual(row["message_count"], 2)

    @_guarded
    def test_desktop_api_compact_context_report_and_resume_after_restart(self):
        from fish_harness import desktop_api

        (self.home / "config.json").write_text(json.dumps({
            "provider": "echo", "model": "echo", "context_engine": "staged",
            "context_window": 320, "auto_compact_threshold": 0.2,
            "context_tail_ratio": 0.15, "max_summary_chars": 800,
        }), encoding="utf-8")
        console = types.SimpleNamespace(home=str(self.home), cwd=str(self.root), config={})
        status, row = desktop_api.dispatch(console, "POST", "/sessions", {}, {
            "title": "上下文恢复测试", "model": "echo", "provider": "echo",
            "reasoning_effort": "high",
        })
        self.assertEqual(status, 201)
        sid = row["id"]
        store = SessionStore(self.home / "sessions")
        log = store.open(sid)
        _big_history(log, count=6, size=300)
        ConversationIndex(self.home, sessions=store).sync()

        status, compacted = desktop_api.dispatch(
            console, "POST", f"/sessions/{sid}/compact", {}, {"instructions": "keep api facts"})
        self.assertEqual(status, 200, compacted)
        self.assertTrue(compacted.get("ok"))
        self.assertEqual(compacted.get("engine"), "staged")
        self.assertGreater(compacted.get("tokens_before", 0), compacted.get("tokens_after", 0))
        self.assertTrue(compacted.get("summary"))

        status, report = desktop_api.dispatch(console, "GET", "/context", {"session": sid}, {})
        self.assertEqual(status, 200, report)
        self.assertEqual(report.get("session_id"), sid)
        self.assertEqual(report["policy"]["context_window"], 320)
        self.assertIsNotNone(report.get("last_compaction"))
        self.assertGreater(report.get("history_tokens", 0), 0)
        self.assertGreater(report.get("total_tokens", 0), 0)
        self.assertLess(report.get("ratio", 1), 5.0)

        # Simulate desktop backend restart: fresh console/runtime, same home.
        console2 = types.SimpleNamespace(home=str(self.home), cwd=str(self.root), config={})
        status, detail = desktop_api.dispatch(console2, "GET", f"/sessions/{sid}", {}, {})
        self.assertEqual(status, 200)
        self.assertTrue(any(e["type"] == "compaction" for e in detail["events"]))
        self.assertEqual(detail["session"].get("reasoning_effort"), "high")
        status, reply = desktop_api.dispatch(
            console2, "POST", f"/sessions/{sid}/chat", {}, {"text": "继续"})
        self.assertEqual(status, 200, reply)
        self.assertEqual(reply.get("session_id"), sid)
        self.assertTrue(reply.get("reply"))
        status, detail2 = desktop_api.dispatch(console2, "GET", f"/sessions/{sid}", {}, {})
        self.assertEqual(status, 200)
        self.assertGreater(len(detail2["events"]), len(detail["events"]))
        status, forked = desktop_api.dispatch(console2, "POST", f"/sessions/{sid}/fork", {}, {})
        self.assertEqual(status, 200, forked)
        self.assertEqual(forked.get("parent_id"), sid)
        status, fork_detail = desktop_api.dispatch(console2, "GET", f"/sessions/{forked['id']}", {}, {})
        self.assertEqual(status, 200)
        self.assertTrue(any(e["type"] == "compaction" for e in fork_detail["events"]))
        self.assertEqual(fork_detail["session"].get("reasoning_effort"), "high")

    @_guarded
    def test_app_server_thread_resume_after_runtime_restart(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.app_server import AppServer
        from fish_harness.config import load_config

        config = load_config(self.root, home=self.home, env={})
        config["provider"] = "echo"
        config["model"] = "echo"
        runtime1 = FishRuntime(self.root, config, self.home, provider=EchoProvider())
        server1 = AppServer(runtime1, io.StringIO(""), io.StringIO())
        server1.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        started = server1.handle({"jsonrpc": "2.0", "id": 2, "method": "thread/start", "params": {}})
        tid = started["result"]["thread_id"]
        sid = started["result"]["session_id"]
        server1.handle({"jsonrpc": "2.0", "id": 3, "method": "thread/submit",
                        "params": {"thread_id": tid, "text": "first turn"}})
        waited = server1.handle({"jsonrpc": "2.0", "id": 4, "method": "thread/wait",
                                 "params": {"thread_id": tid, "timeout": 5}})
        self.assertTrue(waited["result"]["idle"])
        self.assertIn("echo: first turn", waited["result"]["text"])
        server1.shutdown()

        runtime2 = FishRuntime(self.root, config, self.home, provider=EchoProvider())
        server2 = AppServer(runtime2, io.StringIO(""), io.StringIO())
        server2.handle({"jsonrpc": "2.0", "id": 10, "method": "initialize", "params": {}})
        resumed = server2.handle({"jsonrpc": "2.0", "id": 11, "method": "thread/resume",
                                  "params": {"session_id": sid}})
        self.assertEqual(resumed["result"]["session_id"], sid)
        tid2 = resumed["result"]["thread_id"]
        server2.handle({"jsonrpc": "2.0", "id": 12, "method": "thread/submit",
                        "params": {"thread_id": tid2, "text": "second turn"}})
        waited2 = server2.handle({"jsonrpc": "2.0", "id": 13, "method": "thread/wait",
                                  "params": {"thread_id": tid2, "timeout": 5}})
        self.assertTrue(waited2["result"]["idle"])
        self.assertIn("echo: second turn", waited2["result"]["text"])
        server2.shutdown()
        events = SessionStore(self.home / "sessions").open(sid).events
        texts = [e.data.get("text") for e in events if e.type == "user_message"]
        self.assertEqual(texts, ["first turn", "second turn"])
        index = ConversationIndex(self.home)
        self.assertIsNotNone(index.get(sid))


if __name__ == "__main__":
    unittest.main()
