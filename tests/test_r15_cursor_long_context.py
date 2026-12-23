"""r15: verify long context triggers Cursor-like context handling in Fish.

Cursor-style mechanisms mapped by Fish:
1. large tool output -> artifact file + head/pointer in model-visible history;
2. long context -> staged compaction primes old tool outputs (keeping artifact
   pointer reference), rolling summary + tail, summary prompt lists paths/tools;
3. repository symbol map (repo_map) in system prompt, rebuilt at compaction.
"""
from __future__ import annotations

import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fish_harness.agent import FishRuntime
from fish_harness.providers import MockProvider
from fish_harness.types import ToolCall, UserInput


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


BASE_CONFIG = {
    "provider": "mock", "model": "mock",
    "skills": {}, "plugins": {"enabled": [], "disabled": []},
    "context_engine": "staged", "context_window": 1000,
    "context_degraded_fallback": True,
    "auto_compact_threshold": 0.2, "context_tail_ratio": 0.1,
    "prune_tool_min_chars": 200, "prune_keep_recent_tools": 1,
    "max_compactions_per_turn": 1, "max_summary_chars": 1200,
    "max_input_chars": 24000, "spill_tool_outputs": True,
    "artifact_threshold_chars": 1000, "artifact_head_chars": 300,
    "max_output_chars": 12000, "repo_map_tokens": 200,
    "include_git_status": False, "permission_mode": "workspace-write",
    "approval_policy": "on-request",
}


class CursorLikeLongContextTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.base = pathlib.Path(self._tmp.name)
        self.project = self.base / "project"
        self.home = self.base / "home"
        self.project.mkdir()
        self.home.mkdir()
        self.big_text = "\n".join(f"line {i} " + "L" * 40 for i in range(120))
        (self.project / "big.log").write_text(self.big_text, encoding="utf-8")
        (self.project / "notes.txt").write_text("NOTE " + "N" * 800, encoding="utf-8")
        (self.project / "mod.py").write_text(
            "def alpha(x):\n    return beta(x)\n\ndef beta(y):\n    return y + 1\n",
            encoding="utf-8",
        )

    def _runtime(self, script, **overrides):
        cfg = dict(BASE_CONFIG)
        cfg.update(overrides)
        return FishRuntime(cwd=str(self.project), home=str(self.home), config=cfg,
                           provider=MockProvider(script))

    def _seed_long_session(self, runtime):
        tc = runtime.tool_ctx
        outcome = runtime.pipeline.run(tc, ToolCall("call-art", "read_file", {"path": "big.log"}))
        self.assertFalse(outcome.is_error, outcome.content)
        self.assertIn("[output saved to", outcome.content)
        match = re.search(r"\[output saved to ([^ ]+) \((\d+) chars\)", outcome.content)
        self.assertTrue(match, outcome.content)
        artifact = pathlib.Path(match.group(1))
        self.assertTrue(artifact.is_file())
        stored = artifact.read_text(encoding="utf-8")
        self.assertIn("1|line 0", stored)
        self.assertIn("line 119", stored)

        # Simulate an earlier turn whose big tool output spilled to an artifact,
        # followed by a non-spilled numeric/medium output and long filler history.
        sid = runtime.sessions.create(cwd=str(self.project), model="mock",
                                      extra={"provider": "mock"}).session_id
        log = runtime.sessions.open(sid)
        log.append("user_message", text="please read big.log")
        log.append("assistant_message", text="", tool_calls=[
            {"id": "call-art", "name": "read_file", "arguments": {"path": "big.log"}}])
        log.append("tool_result", tool_call_id="call-art", name="read_file",
                   content=outcome.content)
        log.append("user_message", text="read notes")
        log.append("assistant_message", text="", tool_calls=[
            {"id": "call-note", "name": "read_file", "arguments": {"path": "notes.txt"}}])
        log.append("tool_result", tool_call_id="call-note", name="read_file",
                   content="NOTE " + "N" * 800)
        for i in range(4):
            log.append("user_message", text=f"history {i} " + "h" * 300)
            log.append("assistant_message", text=f"reply {i}", tool_calls=[])
        return sid, log, artifact

    @_guarded
    def test_tool_output_artifact_spill_threshold_pointer_and_model_readback(self):
        def script(messages, tools):
            return {"text": "ok"}

        runtime = self._runtime(script)
        big = runtime.pipeline.run(
            runtime.tool_ctx, ToolCall("call-big", "read_file", {"path": "big.log"}))
        self.assertFalse(big.is_error, big.content)
        self.assertIn("[output saved to", big.content)
        self.assertIn("use read_file to inspect", big.content)
        match = re.search(r"\[output saved to ([^ ]+) \((\d+) chars\)", big.content)
        self.assertTrue(match, big.content)
        artifact = pathlib.Path(match.group(1))
        self.assertTrue(artifact.is_file())
        stored = artifact.read_text(encoding="utf-8")
        self.assertIn("1|line 0", stored)
        self.assertIn("line 119", stored)
        self.assertLess(len(big.content), 900)

        # A small output stays inline (threshold is strictly greater-than).
        small = runtime.pipeline.run(
            runtime.tool_ctx, ToolCall("call-small", "read_file", {"path": "notes.txt"}))
        self.assertFalse(small.is_error, small.content)
        self.assertNotIn("output saved to", small.content)
        self.assertIn("NOTE NNNN", small.content)

        # The route back works: reading the artifact path recovers the full output.
        again = runtime.pipeline.run(
            runtime.tool_ctx, ToolCall("call-read", "read_file", {"path": str(artifact)}))
        self.assertFalse(again.is_error, again.content)
        self.assertIn("line 0", again.content)

    @_guarded
    def test_long_context_triggers_compaction_pruning_artifact_reference_and_fallback_summary(self):
        captured = {"summary": [], "normal": []}

        def script(messages, tools):
            system = messages[0]["content"] if messages else ""
            if system.startswith("You compress conversation history"):
                captured["summary"].append(messages)
                raise RuntimeError("summary provider unavailable")  # force deterministic fallback
            captured["normal"].append(messages)
            return {"text": "final answer"}

        runtime = self._runtime(script)
        sid, log, artifact = self._seed_long_session(runtime)
        thread = runtime.create_thread(session=log)
        self.addCleanup(thread.stop)
        thread.start()
        thread.submit(UserInput("current request after long context"))
        self.assertTrue(thread.wait_idle(timeout=10))
        events = thread.drain_events()
        thread.stop()

        compactions = [e for e in events if e.type == "compaction"]
        self.assertEqual(len(compactions), 1)
        data = compactions[0].data
        self.assertEqual(data.get("engine"), "staged")
        self.assertLess(data["tokens_after"], data["tokens_before"])
        self.assertGreater(data["pruned_tool_results"], 0)
        self.assertTrue(data.get("forgotten_seqs"))
        self.assertIn("current request after long context",
                      [m.get("content") for m in data.get("tail", []) if m.get("role") == "user"])

        # Summary prompt: old tool outputs are pruned to deterministic stubs,
        # and the artifact path survives pruning so it can be read back later.
        self.assertTrue(captured["summary"])
        summary_input = "\n".join(m.get("content", "") for m in captured["summary"][0])
        self.assertIn("[pruned read_file output", summary_input)
        self.assertIn("saved:", summary_input)
        self.assertIn(str(artifact), summary_input)
        self.assertIn("big.log", summary_input)

        # Provider fallback summary also carries the artifact reference into the
        # persisted compaction event and the next model request.
        summary = data.get("summary", "")
        self.assertIn(str(artifact), summary)
        self.assertTrue(captured["normal"])
        normal = captured["normal"][-1]
        self.assertEqual(normal[0]["role"], "system")
        joined = "\n".join(m.get("content", "") for m in normal)
        self.assertIn(str(artifact), joined)
        self.assertIn("current request after long context", joined)

        # Projection after compaction is summary + tail; log still keeps pointer.
        reopened = runtime.sessions.open(sid)
        projected = reopened.messages()
        self.assertTrue(projected[0].content.startswith("[compaction summary]"))
        self.assertIn(str(artifact), projected[0].content)
        raw_events = reopened.events
        stored_tool = [e for e in raw_events if e.type == "tool_result"
                       and e.data.get("tool_call_id") == "call-art"][0].data["content"]
        self.assertIn("[output saved to", stored_tool)
        self.assertIn("line 0", artifact.read_text(encoding="utf-8"))

    @_guarded
    def test_repo_map_signature_context_present_and_rebuilt_at_compaction_boundary(self):
        (self.project / "mod.py").write_text(
            "def alpha(x):\n    return x\n", encoding="utf-8")
        summary_calls = []
        normal_systems = []

        def script(messages, tools):
            system = messages[0]["content"] if messages else ""
            if system.startswith("You compress conversation history"):
                summary_calls.append(system)
                (self.project / "mod.py").write_text(
                    "def alpha(x):\n    return x\n\ndef gamma(z):\n    return z + 7\n",
                    encoding="utf-8")
                return {"text": "MAP-SUMMARY"}
            normal_systems.append(system)
            return {"text": "map answer"}

        runtime = self._runtime(script, repo_map_tokens=500, context_window=600,
                                auto_compact_threshold=0.2, context_tail_ratio=0.2)
        sid = runtime.sessions.create(cwd=str(self.project), model="mock",
                                      extra={"provider": "mock"}).session_id
        log = runtime.sessions.open(sid)
        for i in range(6):
            log.append("user_message", text=f"old {i} " + "x" * 300)
            log.append("assistant_message", text=f"ans {i}", tool_calls=[])
        thread = runtime.create_thread(session=log)
        self.addCleanup(thread.stop)
        thread.start()
        thread.submit(UserInput("map question"))
        self.assertTrue(thread.wait_idle(timeout=10))
        events = thread.drain_events()
        thread.stop()

        self.assertTrue(any(e.type == "compaction" for e in events))
        self.assertTrue(summary_calls)
        self.assertTrue(normal_systems)
        system = normal_systems[-1]
        self.assertIn("# Repository map", system)
        self.assertIn("mod.py", system)
        self.assertIn("alpha", system)
        self.assertIn("gamma", system)  # rebuilt from disk at compaction boundary


if __name__ == "__main__":
    unittest.main()
