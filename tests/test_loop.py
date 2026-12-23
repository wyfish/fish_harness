import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.builtin_tools import register_builtin_tools
from fish_harness.kernel import Context
from fish_harness.loop import AgentLoop
from fish_harness.permissions import PermissionEngine
from fish_harness.prompt import PromptBuilder
from fish_harness.providers import MockProvider, ProviderResponse
from fish_harness.session import SessionStore
from fish_harness.thread import Thread
from fish_harness.tools import ToolContext, ToolPipeline, ToolRegistry
from fish_harness.types import Compact, Shutdown, Steer, ToolCall, UserInput


class FakeHooks:
    def __init__(self, stop_block=False):
        self.stop_block = stop_block
        self.events = []

    def run(self, event, payload):
        self.events.append(event)
        if event == "stop" and self.stop_block:
            return type("HookResult", (), {"blocked": True, "reason": "stop hook says no", "context": ""})()
        return type("HookResult", (), {"blocked": False, "reason": "", "context": ""})()


class LoopTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        (self.root / "hello.txt").write_text("hello world\n")
        self.kernel = Context()
        self.store = SessionStore(self.root / ".sessions")
        self.log = self.store.create(cwd=str(self.root), model="mock")
        self.registry = ToolRegistry()
        register_builtin_tools(self.registry, root=self.root)
        self.permissions = PermissionEngine(mode="workspace-write", root=self.root)
        self.tool_ctx = ToolContext(cwd=self.root, kernel=self.kernel, permissions=self.permissions,
                                    config={"max_output_chars": 4000})
        self.pipeline = ToolPipeline(self.kernel, self.registry, self.tool_ctx)

    def make_loop(self, provider, hooks=None, **kwargs):
        builder = PromptBuilder()
        builder.add("identity", "You are fish_harness.", priority=10)
        builder.add("env", "cwd={{cwd}} model={{model}}", priority=20)
        loop = AgentLoop(self.kernel, provider, self.pipeline, self.tool_ctx, builder,
                         config={"model": "mock", "context_window": 128000,
                                 "auto_compact_threshold": 0.8},
                         hooks=hooks, variables={"cwd": str(self.root), "model": "mock"}, **kwargs)
        return loop

    def test_multi_step_tool_loop(self):
        provider = MockProvider([
            {"text": "", "tool_calls": [ToolCall("c1", "read_file", {"path": "hello.txt"})]},
            {"text": "file says hello world", "tool_calls": []},
        ])
        loop = self.make_loop(provider)
        thread = Thread(self.kernel, log=self.log, engine=loop, cwd=str(self.root))
        thread.start()
        self.addCleanup(thread.stop)
        thread.submit(UserInput("read hello.txt"))
        self.assertTrue(thread.wait_idle(timeout=5))
        events = thread.drain_events()
        types = [e.type for e in events]
        self.assertIn("turn_started", types)
        self.assertIn("step_started", types)
        self.assertIn("assistant_message", types)
        self.assertIn("tool_result", types)
        self.assertIn("turn_completed", types)
        tool_result = [e for e in events if e.type == "tool_result"][0]
        self.assertIn("1|hello world", tool_result.data["content"])
        msgs = self.log.messages()
        self.assertEqual([m.role for m in msgs], ["user", "assistant", "tool", "assistant"])
        self.assertEqual(msgs[-1].content, "file says hello world")
        self.assertEqual([e.type for e in events if e.type == "turn_completed"], ["turn_completed"])

    def test_provider_sees_system_prompt_and_tools(self):
        captured = {}

        def script(messages, tools):
            captured["system"] = messages[0]["content"]
            captured["tools"] = [t["name"] for t in tools]
            return {"text": "done"}

        loop = self.make_loop(MockProvider(script))
        thread = Thread(self.kernel, log=self.log, engine=loop, cwd=str(self.root))
        thread.start()
        self.addCleanup(thread.stop)
        thread.submit(UserInput("hi"))
        self.assertTrue(thread.wait_idle(timeout=5))
        self.assertIn("You are fish_harness.", captured.get("system") or "")
        self.assertIn("read_file", captured.get("tools") or [])

    def test_stop_hook_blocks_completion(self):
        hooks = FakeHooks(stop_block=True)
        loop = self.make_loop(MockProvider([{"text": "done"}]), hooks=hooks)
        thread = Thread(self.kernel, log=self.log, engine=loop, cwd=str(self.root))
        thread.start()
        self.addCleanup(thread.stop)
        thread.submit(UserInput("hi"))
        self.assertTrue(thread.wait_idle(timeout=5))
        events = thread.drain_events()
        completed = [e for e in events if e.type == "turn_completed"]
        self.assertTrue(completed)
        self.assertEqual(completed[0].data.get("stop_reason"), "stop_hook")
        self.assertIn("stop", hooks.events)

    def test_steering_is_injected_before_next_step(self):
        captured = {}

        def script(messages, tools):
            captured["messages"] = [m["content"] for m in messages]
            return {"text": "ok"}

        loop = self.make_loop(MockProvider(script))
        thread = Thread(self.kernel, log=self.log, engine=loop, cwd=str(self.root))
        thread.start()
        self.addCleanup(thread.stop)
        thread.submit(Steer("extra context"))
        thread.submit(UserInput("start"))
        self.assertTrue(thread.wait_idle(timeout=5))
        events = thread.drain_events()
        types = [e.type for e in events]
        self.assertIn("steering_queued", types)
        self.assertIn("extra context", captured["messages"])

    def test_manual_compact_emits_boundary_and_replaces_history(self):
        for i in range(6):
            self.log.append("user_message", text=f"old {i}")
            self.log.append("assistant_message", text=f"answer {i}", tool_calls=[])
        provider = MockProvider([{"text": "CONDENSED"}])
        loop = self.make_loop(provider)
        thread = Thread(self.kernel, log=self.log, engine=loop, cwd=str(self.root))
        thread.start()
        self.addCleanup(thread.stop)
        thread.submit(Compact())
        self.assertTrue(thread.wait_idle(timeout=5))
        events = thread.drain_events()
        compaction = [e for e in events if e.type == "compaction"]
        self.assertEqual(len(compaction), 1)
        self.assertEqual(compaction[0].data.get("summary"), "CONDENSED")
        msgs = self.log.messages()
        self.assertEqual(len(msgs), 1)
        self.assertIn("CONDENSED", msgs[0].content)

    def test_auto_compaction_before_step(self):
        self.log.append("user_message", text="x" * 4000)
        provider = MockProvider([{"text": "AUTO-SUMMARY"}, {"text": "final"}])
        builder = PromptBuilder()
        builder.add("identity", "sys", priority=10)
        loop = AgentLoop(self.kernel, provider, self.pipeline, self.tool_ctx, builder,
                         config={"model": "mock", "context_window": 200,
                                 "context_meter_v2": False,
                                 "auto_compact_threshold": 0.5},
                         variables={})
        thread = Thread(self.kernel, log=self.log, engine=loop, cwd=str(self.root))
        thread.start()
        self.addCleanup(thread.stop)
        thread.submit(UserInput("next"))
        self.assertTrue(thread.wait_idle(timeout=5))
        events = thread.drain_events()
        self.assertIn("compaction", [e.type for e in events])
        self.assertIn("final", [e.data.get("text") for e in events if e.type == "assistant_message"])

    def test_interrupt_and_shutdown_ops(self):
        loop = self.make_loop(MockProvider([]))
        thread = Thread(self.kernel, log=self.log, engine=loop, cwd=str(self.root))
        thread.start()
        thread.submit(type("I", (), {})())  # unknown op is ignored safely
        thread.submit(Shutdown())
        thread.stop(timeout=3)
        self.assertFalse(thread.is_alive())

    def test_provider_error_produces_error_event(self):
        def boom(messages, tools):
            raise RuntimeError("provider down")

        loop = self.make_loop(MockProvider(boom))
        thread = Thread(self.kernel, log=self.log, engine=loop, cwd=str(self.root))
        thread.start()
        self.addCleanup(thread.stop)
        thread.submit(UserInput("hi"))
        self.assertTrue(thread.wait_idle(timeout=5))
        events = thread.drain_events()
        self.assertIn("error", [e.type for e in events])
        self.assertIn("turn_aborted", [e.type for e in events])


if __name__ == "__main__":
    unittest.main()
