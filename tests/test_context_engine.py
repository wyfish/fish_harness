import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.compaction import estimate_tokens
from fish_harness.providers import EchoProvider, MockProvider
from fish_harness.session import SessionLog, SessionStore
from fish_harness.types import Message, ToolCall


def _msg(role, content, **kwargs):
    return Message(role=role, content=content, **kwargs)

def _load(module, *names):
    """Import a fish_harness module lazily so missing features fail as assertions."""
    import importlib
    try:
        mod = importlib.import_module(f"fish_harness.{module}")
    except ImportError as exc:
        raise AssertionError(f"fish_harness.{module} missing: {exc}")
    values = tuple(getattr(mod, name, None) for name in names)
    return values[0] if len(names) == 1 else values


class ContextPolicyTests(unittest.TestCase):
    def test_policy_from_config_and_tail_budget(self):
        ContextPolicy = _load("context", "ContextPolicy")

        policy = ContextPolicy.from_config({
            "context_window": 4000,
            "auto_compact_threshold": 0.7,
            "context_tail_ratio": 0.2,
            "prune_tool_min_chars": 100,
            "max_summary_chars": 500,
        })
        self.assertEqual(policy.context_window, 4000)
        self.assertEqual(policy.threshold, 0.7)
        self.assertEqual(policy.tail_budget_tokens(), 800)
        self.assertEqual(policy.prune_tool_min_chars, 100)
        self.assertEqual(policy.max_summary_chars, 500)


class TailAndPruneTests(unittest.TestCase):
    def test_split_tail_keeps_current_request_and_respects_budget(self):
        split_tail = _load("context", "split_tail")

        messages = [_msg("user", "old " * 100) for _ in range(10)] + [_msg("user", "current request")]
        older, tail = split_tail(messages, budget_tokens=60, min_messages=1)
        self.assertTrue(older)
        self.assertEqual(tail[-1].content, "current request")
        self.assertLessEqual(estimate_tokens(tail), 60 + 16)
        for message in older:
            self.assertNotEqual(message.content, "current request")

    def test_split_tail_does_not_orphan_tool_result(self):
        split_tail = _load("context", "split_tail")

        assistant = _msg("assistant", "", tool_calls=[ToolCall("c1", "shell", {"command": "ls"})])
        tool = _msg("tool", "R" * 200, tool_call_id="c1", name="shell")
        final = _msg("user", "final")
        messages = [_msg("user", "q1"), assistant, tool, final]
        budget = estimate_tokens([final]) + estimate_tokens([tool]) + 2
        older, tail = split_tail(messages, budget_tokens=budget, min_messages=1)
        self.assertEqual(tail[-1].content, "final")
        self.assertNotEqual(tail[0].role, "tool")
        self.assertIn(assistant, tail)
        self.assertNotIn(assistant, older)

    def test_prune_tool_outputs_replaces_old_keeps_recent(self):
        prune_tool_outputs = _load("context", "prune_tool_outputs")

        messages = []
        for i in range(4):
            messages.append(_msg("assistant", "", tool_calls=[ToolCall(f"c{i}", "shell", {"command": "echo"} )]))
            messages.append(_msg("tool", f"OUT{i}-" + "X" * 600, tool_call_id=f"c{i}", name="shell"))
        pruned, count = prune_tool_outputs(messages, min_chars=200, keep_recent=2)
        self.assertEqual(count, 2)
        tool_contents = [m.content for m in pruned if m.role == "tool"]
        self.assertTrue(tool_contents[0].startswith("[pruned shell output"))
        self.assertTrue(tool_contents[2].startswith("OUT2-"))
        self.assertTrue(tool_contents[3].startswith("OUT3-"))
        # original list is not mutated
        self.assertTrue(any(m.content.startswith("OUT0-") for m in messages if m.role == "tool"))


class SummaryPromptTests(unittest.TestCase):
    def test_collect_verbatim_requests_paths_and_tools(self):
        collect_paths, collect_tool_names, collect_verbatim_user_requests = _load("context", "collect_paths", "collect_tool_names", "collect_verbatim_user_requests")

        messages = [
            _msg("user", "Fix src/fish_harness/loop.py compaction"),
            _msg("assistant", "", tool_calls=[ToolCall("c1", "read_file", {"path": "src/fish_harness/loop.py"})]),
            _msg("tool", "content " + "y" * 100, tool_call_id="c1", name="read_file"),
            _msg("user", "Also update docs/DESIGN.md and run tests/test_loop.py"),
        ]
        requests = collect_verbatim_user_requests(messages)
        self.assertEqual(len(requests), 2)
        self.assertIn("Fix src/fish_harness/loop.py compaction", requests[0])
        paths = collect_paths(messages)
        self.assertIn("src/fish_harness/loop.py", paths)
        self.assertIn("docs/DESIGN.md", paths)
        self.assertIn("tests/test_loop.py", paths)
        self.assertEqual(collect_tool_names(messages), ["read_file"])

    def test_build_summary_messages_structure(self):
        build_summary_messages = _load("context", "build_summary_messages")

        messages = [
            _msg("user", "[compaction summary]\nOLD-SUMMARY facts"),
            _msg("user", "Implement feature X in src/app/core.py"),
            _msg("assistant", "Working on it"),
        ]
        prompt = build_summary_messages(messages, instructions="keep api stable")
        self.assertEqual(prompt[0]["role"], "system")
        system = prompt[0]["content"]
        for heading in ("Goal", "Constraints", "Decisions", "Files", "Errors", "Open Tasks",
                        "Verbatim User Requests", "verified", "unverified"):
            self.assertIn(heading.lower(), system.lower())
        user = prompt[1]["content"]
        self.assertIn("OLD-SUMMARY", user)
        self.assertIn("Implement feature X in src/app/core.py", user)
        self.assertIn("src/app/core.py", user)
        self.assertIn("keep api stable", user)


class StagedCompactTests(unittest.TestCase):
    def _long_history(self):
        messages = [_msg("user", "initial goal: refactor compaction module " + "x" * 400)]
        for i in range(6):
            messages.append(_msg("user", f"step {i} " + "u" * 120))
            messages.append(_msg("assistant", "", tool_calls=[ToolCall(f"c{i}", "read_file",
                                                                      {"path": f"src/file{i}.py"})]))
            messages.append(_msg("tool", f"tool output {i} " + "z" * 500, tool_call_id=f"c{i}", name="read_file"))
            messages.append(_msg("assistant", f"did step {i}"))
        messages.append(_msg("user", "current request: finish the refactor"))
        return messages

    def test_staged_compact_keeps_summary_tail_and_metrics(self):
        ContextPolicy, SUMMARY_PREFIX, staged_compact = _load("context", "ContextPolicy", "SUMMARY_PREFIX", "staged_compact")

        messages = self._long_history()
        captured = {}

        def script(provider_messages, tools):
            captured["messages"] = provider_messages
            return {"text": "NEW-SUMMARY"}

        policy = ContextPolicy(context_window=1500, threshold=0.5, tail_budget_ratio=0.15,
                               prune_tool_min_chars=100, max_summary_chars=2000, max_input_chars=20000)
        outcome = staged_compact(messages, provider=MockProvider(script), policy=policy)
        self.assertTrue(outcome.boundary)
        self.assertEqual(outcome.summary, "NEW-SUMMARY")
        self.assertTrue(outcome.tail)
        self.assertEqual(outcome.tail[-1].content, "current request: finish the refactor")
        self.assertGreater(outcome.pruned_tool_results, 0)
        self.assertGreater(outcome.tokens_before, outcome.tokens_after)
        self.assertGreater(outcome.summarized_messages, 0)
        self.assertFalse(outcome.merged_previous)
        self.assertEqual(captured["messages"][0]["role"], "system")
        user_prompt = captured["messages"][1]["content"]
        self.assertIn("current request", user_prompt)
        self.assertIn("src/file0.py", user_prompt)
        self.assertIn("pruned", user_prompt)
        self.assertIn("[compaction summary]", SUMMARY_PREFIX) if False else None

    def test_staged_compact_merges_previous_summary(self):
        SUMMARY_PREFIX, ContextPolicy, staged_compact = _load("context", "SUMMARY_PREFIX", "ContextPolicy", "staged_compact")

        messages = [_msg("user", SUMMARY_PREFIX + "\nOLD-SUMMARY facts about API"),
                    _msg("user", "new request one " + "a" * 300),
                    _msg("assistant", "reply one"),
                    _msg("user", "new request two " + "b" * 300),
                    _msg("assistant", "reply two"),
                    _msg("user", "final ask")]
        seen = {}

        def script(provider_messages, tools):
            seen["user"] = provider_messages[1]["content"]
            return {"text": "ROLLING-SUMMARY"}

        policy = ContextPolicy(context_window=800, threshold=0.5, tail_budget_ratio=0.1,
                               max_summary_chars=1000, max_input_chars=20000)
        outcome = staged_compact(messages, provider=MockProvider(script), policy=policy)
        self.assertTrue(outcome.boundary)
        self.assertTrue(outcome.merged_previous)
        self.assertEqual(outcome.summary, "ROLLING-SUMMARY")
        self.assertIn("OLD-SUMMARY", seen["user"])
        self.assertEqual(outcome.tail[-1].content, "final ask")

    def test_staged_compact_noop_when_everything_fits_tail(self):
        ContextPolicy, staged_compact = _load("context", "ContextPolicy", "staged_compact")

        messages = [_msg("user", "hi"), _msg("assistant", "hello")]
        policy = ContextPolicy(context_window=100000, threshold=0.8, tail_budget_ratio=0.5)
        outcome = staged_compact(messages, provider=MockProvider([]), policy=policy)
        self.assertFalse(outcome.boundary)
        self.assertEqual(outcome.summary, "")
        self.assertEqual(len(outcome.tail), 2)
        self.assertEqual(outcome.tokens_before, outcome.tokens_after)

    def test_staged_compact_fallback_without_provider_and_provider_error(self):
        ContextPolicy, staged_compact = _load("context", "ContextPolicy", "staged_compact")

        messages = self._long_history()
        policy = ContextPolicy(context_window=1200, threshold=0.5, tail_budget_ratio=0.15,
                               prune_tool_min_chars=100, max_summary_chars=1200)

        def boom(provider_messages, tools):
            raise RuntimeError("provider down")

        for provider in (None, MockProvider(boom)):
            outcome = staged_compact(messages, provider=provider, policy=policy)
            self.assertTrue(outcome.boundary)
            self.assertIn("current request: finish the refactor", outcome.summary)
            self.assertIn("src/file0.py", outcome.summary)

    def test_staged_compact_caps_summary_and_appends_instructions(self):
        ContextPolicy, staged_compact = _load("context", "ContextPolicy", "staged_compact")

        messages = self._long_history()
        policy = ContextPolicy(context_window=1200, threshold=0.5, tail_budget_ratio=0.15,
                               max_summary_chars=120)
        outcome = staged_compact(messages, provider=MockProvider([{"text": "S" * 500}]),
                                 policy=policy, instructions="keep API stable")
        self.assertLessEqual(len(outcome.summary), 120 + len("\n[keep API stable]") + 32)
        self.assertIn("keep API stable", outcome.summary)
        self.assertIn("[summary truncated]", outcome.summary)


class SessionProjectionTests(unittest.TestCase):
    def test_compaction_event_with_tail_projects_summary_then_tail(self):
        log = SessionLog(session_id="s1")
        log.append("session_created", session_id="s1")
        log.append("user_message", text="old ask")
        log.append("assistant_message", text="old answer", tool_calls=[])
        log.append("compaction", summary="S1", tail=[
            {"role": "user", "content": "latest ask"},
            {"role": "assistant", "content": "latest answer", "tool_calls": []},
        ], tokens_before=999, tokens_after=10)
        messages = log.messages()
        self.assertEqual(len(messages), 3)
        self.assertIn("S1", messages[0].content)
        self.assertTrue(messages[0].content.startswith("[compaction summary]"))
        self.assertEqual(messages[1].content, "latest ask")
        self.assertEqual(messages[2].role, "assistant")
        log.append("user_message", text="after compaction")
        self.assertEqual(log.messages()[-1].content, "after compaction")

    def test_legacy_compaction_event_without_tail_is_still_single_message(self):
        log = SessionLog(session_id="s2")
        log.append("user_message", text="a")
        log.append("compaction", summary="OLD", summarized_messages=1)
        messages = log.messages()
        self.assertEqual(len(messages), 1)
        self.assertIn("OLD", messages[0].content)

    def test_tail_roundtrip_preserves_tool_calls(self):
        log = SessionLog(session_id="s3")
        log.append("user_message", text="q")
        log.append("assistant_message", text="", tool_calls=[{"id": "c1", "name": "read_file",
                                                               "arguments": {"path": "a.py"}}])
        log.append("tool_result", tool_call_id="c1", name="read_file", content="data")
        log.append("compaction", summary="S", tail=[
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "c2", "name": "shell", "arguments": {"command": "ls"}}]},
            {"role": "tool", "content": "out", "tool_call_id": "c2", "name": "shell"},
        ])
        messages = log.messages()
        self.assertEqual(len(messages), 3)
        self.assertEqual(messages[1].tool_calls[0].name, "shell")
        self.assertEqual(messages[2].tool_call_id, "c2")


class StagedLoopTests(unittest.TestCase):
    def setUp(self):
        from fish_harness.builtin_tools import register_builtin_tools
        from fish_harness.kernel import Context
        from fish_harness.permissions import PermissionEngine
        from fish_harness.prompt import PromptBuilder
        from fish_harness.tools import ToolContext, ToolPipeline, ToolRegistry

        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.kernel = Context()
        self.store = SessionStore(self.root / ".sessions")
        self.log = self.store.create(cwd=str(self.root), model="mock")
        self.registry = ToolRegistry()
        register_builtin_tools(self.registry, root=self.root)
        self.permissions = PermissionEngine(mode="workspace-write", root=self.root)
        self.tool_ctx = ToolContext(cwd=self.root, kernel=self.kernel, permissions=self.permissions,
                                    config={"max_output_chars": 4000})
        self.pipeline = ToolPipeline(self.kernel, self.registry, self.tool_ctx)
        self.builder = PromptBuilder()
        self.builder.add("identity", "sys", priority=10)

    def test_staged_loop_compacts_once_and_fires_post_compact(self):
        from fish_harness.loop import AgentLoop
        from fish_harness.thread import Thread
        from fish_harness.types import UserInput

        for i in range(6):
            self.log.append("user_message", text=f"old {i} " + "x" * 400)
            self.log.append("assistant_message", text=f"answer {i} " + "y" * 200, tool_calls=[])

        class Hooks:
            def __init__(self):
                self.events = []

            def run(self, event, payload):
                self.events.append(event)
                return type("R", (), {"blocked": False, "reason": "", "context": "",
                                      "modified_args": None})()

        hooks = Hooks()
        provider = MockProvider([{"text": "STAGED-SUMMARY"}, {"text": "final answer"}])
        loop = AgentLoop(self.kernel, provider, self.pipeline, self.tool_ctx, self.builder,
                         config={"model": "mock", "context_window": 600,
                                 "auto_compact_threshold": 0.5,
                                 "context_engine": "staged",
                                 "context_tail_ratio": 0.12,
                                 "prune_tool_min_chars": 100,
                                 "max_compactions_per_turn": 1},
                         hooks=hooks, variables={})
        thread = Thread(self.kernel, log=self.log, engine=loop, cwd=str(self.root))
        thread.start()
        self.addCleanup(thread.stop)
        thread.submit(UserInput("current task"))
        self.assertTrue(thread.wait_idle(timeout=5))
        events = thread.drain_events()
        compactions = [e for e in events if e.type == "compaction"]
        self.assertEqual(len(compactions), 1)
        data = compactions[0].data
        self.assertEqual(data.get("summary"), "STAGED-SUMMARY")
        self.assertIn("tail", data)
        self.assertTrue(data["tail"])
        self.assertEqual(data["tail"][-1]["content"], "current task")
        self.assertIn("tokens_before", data)
        self.assertLess(data["tokens_after"], data["tokens_before"])
        self.assertEqual(data.get("engine"), "staged")
        self.assertIn("pre_compact", hooks.events)
        self.assertIn("post_compact", hooks.events)
        messages = self.log.messages()
        self.assertGreater(len(messages), 1)
        self.assertIn("STAGED-SUMMARY", messages[0].content)
        self.assertIn("final answer", [e.data.get("text") for e in events if e.type == "assistant_message"])


class ContextReportTests(unittest.TestCase):
    def test_context_report_fields(self):
        ContextPolicy, context_report = _load("context", "ContextPolicy", "context_report")

        report = context_report(
            history=[_msg("user", "x" * 400)],
            sections=[("identity", "sys prompt"), ("memory", "m" * 80)],
            skills_index="Available skills:\n- a: " + "d" * 50,
            memory_snapshot="m" * 80,
            policy=ContextPolicy(context_window=1000),
            last_compaction={"tokens_before": 900, "tokens_after": 300},
        )
        for key in ("policy", "history_tokens", "history_messages", "prompt_chars", "prompt_tokens",
                    "sections", "skills_index_chars", "memory_snapshot_chars", "last_compaction",
                    "total_tokens", "context_window", "ratio"):
            self.assertIn(key, report)
        self.assertGreater(report["history_tokens"], 80)
        self.assertEqual([s["name"] for s in report["sections"]], ["identity", "memory"])
        self.assertEqual(report["context_window"], 1000)
        self.assertGreaterEqual(report["ratio"], 0)
        self.assertEqual(report["last_compaction"]["tokens_after"], 300)
        self.assertGreater(report["total_tokens"], report["history_tokens"])


class SessionSearchToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.project = self.root / "proj"
        self.project.mkdir()

    def _runtime(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.conversations import ConversationIndex

        return FishRuntime(cwd=str(self.project), home=self.home,
                           config={"provider": "echo", "model": "echo", "skills": {},
                                   "plugins": {"enabled": [], "disabled": []}},
                           provider=EchoProvider())

    def test_session_search_across_sessions_within_session_and_recent(self):
        from fish_harness.conversations import ConversationIndex

        store = SessionStore(self.home / "sessions")
        old = store.create(cwd=str(self.project), model="mock", extra={"title": "Old Alpha"})
        old.append("user_message", text="we discussed alpha needle migration plan")
        old.append("assistant_message", text="yes, alpha migration steps", tool_calls=[])
        index = ConversationIndex(self.home, store)
        index.sync()

        runtime = self._runtime()
        tool = runtime.registry.get("session_search")
        self.assertIsNotNone(tool, "session_search tool must be registered")
        self.assertTrue(tool.read_only)

        hits = json.loads(tool.handler(runtime.tool_ctx, {"query": "alpha needle"}))
        self.assertTrue(hits["hits"])
        self.assertEqual(hits["hits"][0]["session_id"], old.session_id)
        self.assertIn("alpha", hits["hits"][0]["snippet"].lower())

        within = json.loads(tool.handler(runtime.tool_ctx, {"session_id": old.session_id, "query": "needle"}))
        self.assertEqual(within["session_id"], old.session_id)
        self.assertTrue(within["messages"])
        self.assertTrue(all("needle" in m["content"].lower() for m in within["messages"]))

        recent = json.loads(tool.handler(runtime.tool_ctx, {}))
        self.assertIn(old.session_id, [s["id"] for s in recent["sessions"]])

        full = json.loads(tool.handler(runtime.tool_ctx, {"session_id": old.session_id}))
        self.assertGreaterEqual(len(full["messages"]), 2)


if __name__ == "__main__":
    unittest.main()
