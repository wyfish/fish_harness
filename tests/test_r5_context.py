"""T23 (r5 P0/P1): context window resolution, boundary rebuild, resilience,
artifacts, goal ledger, repo map, CLI and desktop API coverage.
"""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.compaction import estimate_tokens
from fish_harness.providers import EchoProvider, MockProvider
from fish_harness.session import SessionLog, SessionStore
from fish_harness.types import Compact, Message, ToolCall, UserInput


def _load(module, *names):
    import importlib
    try:
        mod = importlib.import_module(f"fish_harness.{module}")
    except ImportError as exc:
        raise AssertionError(f"fish_harness.{module} missing: {exc}")
    values = []
    for name in names:
        if not hasattr(mod, name):
            raise AssertionError(f"fish_harness.{module}.{name} missing")
        values.append(getattr(mod, name))
    return values[0] if len(names) == 1 else tuple(values)


def _git_repo(path: pathlib.Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=str(path), check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=str(path), check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=str(path), check=True)


def _big_history(log: SessionLog, count: int = 6, size: int = 400) -> None:
    for i in range(count):
        log.append("user_message", text=f"old {i} " + "x" * size)
        log.append("assistant_message", text=f"answer {i} " + "y" * (size // 2), tool_calls=[])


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


class WindowResolutionTests(unittest.TestCase):
    def test_resolve_context_window_catalog_override_cap_and_unknown(self):
        resolve = _load("context", "resolve_context_window")
        self.assertEqual(resolve({"model": "claude-sonnet-4-5", "context_window": 128000}), 200000)
        self.assertEqual(resolve({"model": "gpt-4o", "context_window": 128000}), 128000)
        self.assertEqual(resolve({"model": "claude-sonnet-4-5",
                                  "effective_context_window": 150000}), 150000)
        self.assertEqual(resolve({"model": "my-model", "context_window": 96000,
                                  "model_context_windows": {"my-model": 64000}}), 64000)
        self.assertEqual(resolve({"model": "unknown-model", "context_window": 96000}), 96000)
        self.assertEqual(resolve({"model": "unknown-model", "context_window": 96000,
                                  "effective_context_window": 32000}), 32000)

    def test_policy_from_config_uses_resolver_and_min_reduction(self):
        ContextPolicy = _load("context", "ContextPolicy")
        policy = ContextPolicy.from_config({"model": "claude-sonnet-4-5", "context_window": 128000,
                                            "compaction_min_reduction": 0.25})
        self.assertEqual(policy.context_window, 200000)
        self.assertEqual(policy.min_reduction, 0.25)
        capped = ContextPolicy.from_config({"model": "gpt-4.1", "effective_context_window": 400000})
        self.assertEqual(capped.context_window, 400000)


class RepoMapTests(unittest.TestCase):
    def test_build_repo_map_bounded_and_symbols(self):
        build_repo_map = _load("repomap", "build_repo_map")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = pathlib.Path(tmp)
            (root / "b.py").write_text("def helper():\n    return 1\n\nclass Bee:\n    pass\n")
            (root / "a.py").write_text("from b import helper\n\nclass A:\n    def run(self):\n        helper()\n")
            (root / "node_modules").mkdir()
            (root / "node_modules" / "x.py").write_text("def ignored_noise():\n    pass\n")
            (root / ".git").mkdir()
            (root / ".git" / "y.py").write_text("def git_noise():\n    pass\n")
            text = build_repo_map(root, budget_tokens=100)
            self.assertIn("a.py", text)
            self.assertIn("b.py", text)
            self.assertIn("class A", text)
            self.assertIn("def run", text)
            self.assertIn("def helper", text)
            self.assertNotIn("node_modules", text)
            self.assertNotIn("git_noise", text)
            self.assertLessEqual(len(text), 100 * 4 + 50)
            self.assertIn("Repository map", text)


class GitStatusTests(unittest.TestCase):
    def test_git_status_snapshot_repo_and_non_repo(self):
        git_status_snapshot = _load("prompt", "git_status_snapshot")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = pathlib.Path(tmp)
            self.assertEqual(git_status_snapshot(root), "")
            _git_repo(root)
            (root / "changed.txt").write_text("hi\n")
            snapshot = git_status_snapshot(root)
            self.assertIn("git status", snapshot.lower())
            self.assertIn("changed.txt", snapshot)
            self.assertLessEqual(len(snapshot), 1700)


class GoalStoreTests(unittest.TestCase):
    def test_goal_store_roundtrip(self):
        GoalStore = _load("goals", "GoalStore")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            home = pathlib.Path(tmp)
            store = GoalStore(home)
            store.set_goal("s1", "Ship r5 context improvements")
            store.add_task("s1", "write tests")
            store.add_task("s1", "update docs")
            self.assertTrue(store.complete_task("s1", "write tests"))
            state = store.state("s1")
            self.assertEqual(state["goal"], "Ship r5 context improvements")
            self.assertEqual([t["done"] for t in state["tasks"]], [True, False])
            self.assertTrue((home / "goals" / "s1.md").is_file())
            text = store.read("s1")
            self.assertIn("Ship r5 context improvements", text)
            self.assertIn("[x] write tests", text)
            self.assertIn("[ ] update docs", text)
            self.assertFalse(store.complete_task("s1", "missing task"))
            with self.assertRaises(ValueError):
                store.set_goal("s1", "  ")
            with self.assertRaises(ValueError):
                store.add_task("s1", "")


class RuntimePromptBuilderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.project = self.root / "project"
        self.project.mkdir()
        _git_repo(self.project)

    def _runtime(self, **overrides):
        from fish_harness.agent import FishRuntime
        config = {"provider": "echo", "model": "echo", "skills": {},
                  "plugins": {"enabled": [], "disabled": []},
                  "repo_map_tokens": 300, "include_git_status": True,
                  "memory_refresh_on_compact": True}
        config.update(overrides)
        return FishRuntime(cwd=str(self.project), home=self.home, config=config,
                           provider=EchoProvider())

    def test_builder_rebuild_refreshes_instructions_skills_memory_git_repo_map_goal(self):
        _load("agent", "RuntimePromptBuilder")
        from fish_harness.agent import RuntimePromptBuilder
        from fish_harness.memory import MemoryStore
        from fish_harness.skills import SkillLibrary
        GoalStore = _load("goals", "GoalStore")

        (self.project / "AGENTS.md").write_text("OLD-RULE: always run tests.\n", encoding="utf-8")
        (self.project / "alpha.py").write_text("class Alpha:\n    def go(self):\n        pass\n")
        memory = MemoryStore(self.home)
        memory.apply("memory", [{"action": "add", "content": "old memory fact"}])
        runtime = self._runtime()
        builder = RuntimePromptBuilder(runtime, session_id="s-builder")
        first = builder.render({"cwd": str(self.project), "model": "echo"})
        self.assertIn("OLD-RULE", first)
        self.assertIn("git status", first.lower())
        self.assertIn("class Alpha", first)
        self.assertIn("old memory fact", first)

        (self.project / "AGENTS.md").write_text("NEW-RULE: boundary reload.\n", encoding="utf-8")
        (self.project / "beta.py").write_text("class Beta:\n    pass\n")
        SkillLibrary([self.home / "skills"]).save("fresh-skill", "Fresh skill appears after rebuild.", "body")
        MemoryStore(self.home).apply("memory", [{"action": "add", "content": "new memory fact"}])
        GoalStore(self.home).set_goal("s-builder", "Persistent goal: finish r5")

        builder.rebuild()
        second = builder.render({"cwd": str(self.project), "model": "echo"})
        self.assertIn("NEW-RULE", second)
        self.assertIn("fresh-skill", second)
        self.assertIn("new memory fact", second)
        self.assertIn("class Beta", second)
        self.assertIn("Persistent goal: finish r5", second)
        self.assertNotIn("OLD-RULE", second.replace("NEW-RULE", ""))

    def test_compaction_boundary_rebuilds_prompt_from_disk(self):
        from fish_harness.agent import FishAgent

        (self.project / "AGENTS.md").write_text("OLD-RULE: initial instructions.\n", encoding="utf-8")
        systems = []
        summary_prompts = []

        def script(messages, tools):
            system = messages[0]["content"] if messages else ""
            if system.startswith("You compress conversation history"):
                summary_prompts.append(messages[1]["content"])
                return {"text": "BOUNDARY-SUMMARY"}
            systems.append(system)
            return {"text": "ok"}

        agent = FishAgent.create(cwd=str(self.project), home=self.home,
                                 config={"provider": "echo", "model": "echo", "skills": {},
                                         "plugins": {"enabled": [], "disabled": []},
                                         "context_engine": "staged", "context_window": 200,
                                         "auto_compact_threshold": 0.5, "repo_map_tokens": 0,
                                         "include_git_status": False,
                                         "compact_instructions": "Always keep API details."},
                                 provider=MockProvider(script))
        try:
            agent.run("first request")
            self.assertIn("OLD-RULE", systems[0])
            _big_history(agent.thread.log)
            (self.project / "AGENTS.md").write_text("NEW-RULE: reloaded at boundary.\n", encoding="utf-8")
            agent.thread.submit(Compact(instructions="focus on auth"))
            self.assertTrue(agent.thread.wait_idle(timeout=5))
            events = agent.thread.drain_events()
            compaction = [e for e in events if e.type == "compaction"]
            self.assertEqual(len(compaction), 1)
            self.assertTrue(compaction[0].data.get("summary", "").startswith("BOUNDARY-SUMMARY"))
            self.assertEqual(compaction[0].data.get("engine"), "staged")
            self.assertIn("forgotten_seqs", compaction[0].data)
            self.assertTrue(compaction[0].data["forgotten_seqs"])
            self.assertIn("focus on auth", summary_prompts[0])
            self.assertIn("Always keep API details.", summary_prompts[0])
            agent.run("second request")
            self.assertIn("NEW-RULE", systems[-1])
        finally:
            agent.close()


class ResilienceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)

    def _run_loop(self, provider, open_log=None, **config_overrides):
        from fish_harness.loop import AgentLoop
        from fish_harness.thread import Thread

        kernel, pipeline, tool_ctx, builder = _make_loop_ctx(self.root)
        store = SessionStore(self.root / ".sessions")
        log = open_log or store.create(cwd=str(self.root), model="mock")
        config = {"model": "mock", "context_window": 600, "auto_compact_threshold": 0.5,
                  "context_engine": "staged", "context_tail_ratio": 0.12,
                  "prune_tool_min_chars": 100}
        config.update(config_overrides)
        loop = AgentLoop(kernel, provider, pipeline, tool_ctx, builder, config=config, variables={})
        thread = Thread(kernel, log=log, engine=loop, cwd=str(self.root))
        thread.start()
        self.addCleanup(thread.stop)
        return thread, log

    def test_compaction_forgotten_seqs_and_thrash_guard(self):
        thread, log = self._run_loop(MockProvider([{"text": "T-SUMMARY"}]),
                                     compaction_min_reduction=0.99,
                                     max_compactions_per_turn=2)
        _big_history(log)
        thread.submit(Compact())
        self.assertTrue(thread.wait_idle(timeout=5))
        events = thread.drain_events()
        compactions = [e for e in events if e.type == "compaction"]
        self.assertEqual(len(compactions), 1)
        data = compactions[0].data
        self.assertTrue(data.get("thrashed"))
        self.assertIn("reduction", data)
        self.assertTrue(data.get("forgotten_seqs"))
        for seq in data["forgotten_seqs"]:
            self.assertIsInstance(seq, int)
        thrashed = [e for e in events if e.type == "compaction_thrashed"]
        self.assertEqual(len(thrashed), 1)
        self.assertEqual(thrashed[0].data.get("reason"), "insufficient_reduction")

    def test_auto_loop_stops_after_thrash_even_with_budget(self):
        summary_calls = []
        normal_calls = []

        def script(messages, tools):
            system = messages[0]["content"] if messages else ""
            if system.startswith("You compress conversation history"):
                summary_calls.append(1)
                return {"text": "S"}
            normal_calls.append(1)
            if len(normal_calls) == 1:
                return {"text": "", "tool_calls": [ToolCall("c1", "glob", {"pattern": "*.txt"})]}
            return {"text": "step answer"}

        thread, log = self._run_loop(MockProvider(script), context_window=600,
                                     auto_compact_threshold=0.2, context_tail_ratio=0.25,
                                     compaction_min_reduction=0.99,
                                     max_compactions_per_turn=2)
        _big_history(log)
        thread.submit(UserInput("current task"))
        self.assertTrue(thread.wait_idle(timeout=5))
        events = thread.drain_events()
        self.assertEqual(len([e for e in events if e.type == "compaction"]), 1)
        self.assertEqual(len(summary_calls), 1)
        self.assertIn("compaction_thrashed", [e.type for e in events])
        self.assertIn("step answer", [e.data.get("text") for e in events if e.type == "assistant_message"])

    def test_provider_overflow_triggers_compaction_and_retry(self):
        calls = {"normal": 0}

        def script(messages, tools):
            system = messages[0]["content"] if messages else ""
            if system.startswith("You compress conversation history"):
                return {"text": "FORCED-SUMMARY"}
            calls["normal"] += 1
            if calls["normal"] == 1:
                raise RuntimeError("maximum context length exceeded for model")
            return {"text": "recovered after overflow"}

        thread, log = self._run_loop(MockProvider(script), context_window=128000,
                                     auto_compact_threshold=0.9,
                                     context_tail_ratio=0.001)
        log.append("user_message", text="earlier request " + "x" * 600)
        log.append("assistant_message", text="earlier answer " + "y" * 300, tool_calls=[])
        thread.submit(UserInput("please continue"))
        self.assertTrue(thread.wait_idle(timeout=5))
        events = thread.drain_events()
        types = [e.type for e in events]
        self.assertEqual(types.count("compaction"), 1)
        comp = [e for e in events if e.type == "compaction"][0]
        self.assertIn("overflow", comp.data.get("instructions", "").lower())
        self.assertIn("recovered after overflow",
                      [e.data.get("text") for e in events if e.type == "assistant_message"])
        self.assertIn("turn_completed", types)
        self.assertNotIn("turn_aborted", types)
        self.assertEqual(calls["normal"], 2)

    def test_summary_provider_error_retries_with_smaller_input(self):
        staged_compact = _load("context", "staged_compact")
        ContextPolicy = _load("context", "ContextPolicy")
        calls = []

        def script(messages, tools):
            calls.append(messages[1]["content"])
            if len(calls) == 1:
                raise RuntimeError("context length exceeded")
            return {"text": "RETRY-SUMMARY"}

        messages = [Message(role="user", content=f"segment {i} " + "z" * 300) for i in range(8)]
        messages.append(Message(role="user", content="final ask"))
        policy = ContextPolicy(context_window=1000, threshold=0.5, tail_budget_ratio=0.05,
                               max_summary_chars=2000, max_input_chars=1500)
        outcome = staged_compact(messages, provider=MockProvider(script), policy=policy)
        self.assertTrue(outcome.boundary)
        self.assertEqual(outcome.summary, "RETRY-SUMMARY")
        self.assertEqual(len(calls), 2)
        self.assertLess(len(calls[1]), len(calls[0]))
        self.assertIn("[transcript truncated]", calls[1])

    def test_context_warning_event_emitted_once_per_threshold(self):
        def script(messages, tools):
            return {"text": "fine"}

        thread, log = self._run_loop(MockProvider(script), context_window=200,
                                     auto_compact_threshold=0.99,
                                     context_warning_thresholds=[0.5])
        log.append("user_message", text="w" * 400)
        thread.submit(UserInput("go"))
        self.assertTrue(thread.wait_idle(timeout=5))
        events = thread.drain_events()
        warnings = [e for e in events if e.type == "context_warning"]
        self.assertTrue(warnings)
        self.assertEqual(warnings[0].data.get("threshold"), 0.5)
        self.assertGreaterEqual(warnings[0].data.get("ratio"), 0.5)
        self.assertEqual(len([e for e in events if e.type == "compaction"]), 0)


class SeqAuditTests(unittest.TestCase):
    def test_message_seq_roundtrip_and_forgotten_seqs(self):
        message = Message(role="user", content="hello")
        setattr(message, "seq", 7)
        data = message.to_dict()
        self.assertEqual(data.get("seq"), 7)
        restored = Message.from_dict(data)
        self.assertEqual(getattr(restored, "seq", None), 7)

        log = SessionLog(session_id="s-seq")
        log.append("session_created", session_id="s-seq")
        log.append("user_message", text="a")
        log.append("assistant_message", text="b", tool_calls=[])
        seqs = [getattr(m, "seq", None) for m in log.messages()]
        self.assertEqual(seqs, [2, 3])

        ContextPolicy, staged_compact = _load("context", "ContextPolicy", "staged_compact")
        messages = []
        for i in range(6):
            m = Message(role="user", content="seg " + "q" * 200)
            setattr(m, "seq", 10 + i)
            messages.append(m)
        final = Message(role="user", content="now")
        setattr(final, "seq", 99)
        messages.append(final)
        outcome = staged_compact(messages, provider=None,
                                 policy=ContextPolicy(context_window=400, threshold=0.5,
                                                      tail_budget_ratio=0.1))
        self.assertTrue(outcome.boundary)
        self.assertTrue(getattr(outcome, "forgotten_seqs", None))
        self.assertTrue(set(getattr(outcome, "forgotten_seqs", [])).issubset(set(range(10, 16))))


class ArtifactSpillTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.project = self.root / "project"
        self.project.mkdir()

    def test_large_tool_output_spills_to_artifact_with_pointer(self):
        from fish_harness.agent import FishRuntime

        (self.project / "big.txt").write_text("A" * 600 + "\n", encoding="utf-8")
        (self.project / "small.txt").write_text("tiny\n", encoding="utf-8")
        runtime = FishRuntime(cwd=str(self.project), home=self.home,
                              config={"provider": "echo", "model": "echo", "skills": {},
                                      "plugins": {"enabled": [], "disabled": []},
                                      "artifact_threshold_chars": 200, "artifact_head_chars": 80},
                              provider=EchoProvider())
        runtime.session_id = "sess-art"
        big = runtime.pipeline.run(runtime.tool_ctx, ToolCall("call-big", "read_file", {"path": "big.txt"}))
        self.assertFalse(big.is_error, big.content)
        self.assertIn("[output saved to", big.content)
        match = re.search(r"\[output saved to ([^ ]+) \((\d+) chars\)", big.content)
        self.assertTrue(match, big.content)
        artifact = pathlib.Path(match.group(1))
        self.assertTrue(artifact.is_file())
        self.assertIn("artifacts", str(artifact))
        stored = artifact.read_text(encoding="utf-8")
        self.assertGreaterEqual(len(stored), 600)
        self.assertIn("AAAA", stored)
        self.assertLess(len(big.content), 400)
        self.assertIn("1|AAAA", big.content)

        small = runtime.pipeline.run(runtime.tool_ctx, ToolCall("call-small", "read_file", {"path": "small.txt"}))
        self.assertFalse(small.is_error)
        self.assertNotIn("output saved to", small.content)
        self.assertIn("tiny", small.content)


class GoalRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.project = self.root / "project"
        self.project.mkdir()

    def test_goal_tool_manages_persistent_tasks_and_prompt_section(self):
        from fish_harness.agent import FishRuntime

        runtime = FishRuntime(cwd=str(self.project), home=self.home,
                              config={"provider": "echo", "model": "echo", "skills": {},
                                      "plugins": {"enabled": [], "disabled": []}},
                              provider=EchoProvider())
        runtime.session_id = "sess-goal"
        tool = runtime.registry.get("goal")
        self.assertIsNotNone(tool, "goal tool must be registered")
        result = runtime.pipeline.run(runtime.tool_ctx, ToolCall(
            "g1", "goal", {"action": "set", "text": "Ship context v5"}))
        self.assertFalse(result.is_error, result.content)
        runtime.tool_ctx.thread = None
        runtime.pipeline.run(runtime.tool_ctx, ToolCall("g2", "goal", {"action": "add", "text": "step one"}))
        runtime.pipeline.run(runtime.tool_ctx, ToolCall("g3", "goal", {"action": "add", "text": "step two"}))
        done = runtime.pipeline.run(runtime.tool_ctx, ToolCall(
            "g4", "goal", {"action": "done", "text": "step one"}))
        self.assertFalse(done.is_error, done.content)
        payload = json.loads(done.content)
        self.assertEqual(payload["goal"], "Ship context v5")
        self.assertEqual([t["done"] for t in payload["tasks"]], [True, False])
        self.assertTrue((self.home / "goals" / "sess-goal.md").is_file())

        captures = []

        def script(messages, tools):
            captures.append(messages[0]["content"])
            return {"text": "done"}

        provider = MockProvider(script)
        thread = runtime.create_thread(provider=provider)
        thread.start()
        thread.engine.prompt_builder = _rebuild_builder(runtime, "sess-goal")
        try:
            thread.submit(UserInput("hi"))
            self.assertTrue(thread.wait_idle(timeout=5))
        finally:
            thread.stop(timeout=3)
        self.assertIn("Ship context v5", captures[-1])
        self.assertIn("step two", captures[-1])


def _rebuild_builder(runtime, session_id):
    from fish_harness.agent import RuntimePromptBuilder
    return RuntimePromptBuilder(runtime, session_id=session_id)


class RepoMapCliAndCompactTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.project = self.root / "project"
        self.project.mkdir()

    def _run(self, argv):
        from fish_harness import cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                rc = cli.main(argv)
            except SystemExit as exc:
                raise AssertionError(f"cli exited early: {exc}")
        return rc, out.getvalue()

    def test_cli_map_outputs_bounded_symbols(self):
        (self.project / "mod.py").write_text("class A:\n    def run(self):\n        pass\n\n"
                                             "def helper():\n    return 1\n")
        rc, out = self._run(["map", "--tokens", "80", "--home", str(self.home),
                             "--cwd", str(self.project)])
        self.assertEqual(rc, 0)
        self.assertIn("class A", out)
        self.assertIn("def helper", out)
        rc, out = self._run(["map", "--tokens", "80", "--json", "--home", str(self.home),
                             "--cwd", str(self.project)])
        self.assertEqual(rc, 0)
        payload = json.loads(out)
        self.assertEqual(payload["tokens"], 80)
        self.assertIn("class A", payload["map"])

    def test_cli_compact_session_with_focus(self):
        (self.home / "config.json").write_text(
            json.dumps({"context_degraded_fallback": True}), encoding="utf-8")
        store = SessionStore(self.home / "sessions")
        log = store.create(cwd=str(self.project), model="echo")
        _big_history(log)
        rc, out = self._run(["compact", "--session", log.session_id, "--instructions", "focus on auth",
                             "--provider", "mock", "--json", "--home", str(self.home),
                             "--cwd", str(self.project)])
        self.assertEqual(rc, 0)
        payload = json.loads(out)
        self.assertEqual(payload["session_id"], log.session_id)
        self.assertEqual(payload["engine"], "staged")
        self.assertTrue(payload["summary"])
        self.assertGreater(payload["tokens_before"], payload["tokens_after"])
        self.assertIn("focus on auth", payload["instructions"])
        self.assertTrue(payload["forgotten_seqs"])
        self.assertGreater(payload["pruned_tool_results"] + payload["summarized_messages"], 0)

    def test_cli_context_resolves_model_window_and_effective_cap(self):
        (self.home / "config.json").write_text(json.dumps({
            "model": "claude-sonnet-4-5", "effective_context_window": 150000}))
        rc, out = self._run(["context", "--json", "--home", str(self.home), "--cwd", str(self.project)])
        self.assertEqual(rc, 0)
        payload = json.loads(out)
        self.assertEqual(payload["context_window"], 150000)
        self.assertIn("min_reduction", payload["policy"])


class DesktopCompactApiTests(unittest.TestCase):
    def setUp(self):
        from fish_harness import webui

        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.project = self.root / "project"
        self.project.mkdir()
        (self.home / "config.json").write_text(
            json.dumps({"context_degraded_fallback": True}), encoding="utf-8")
        self.console = webui.ConsoleServer(self.home, self.project,
                                           config={"provider": "mock", "model": "mock"})
        self.port = self.console.start("127.0.0.1", 0)
        store = SessionStore(self.home / "sessions")
        self.log = store.create(cwd=str(self.project), model="echo")
        _big_history(self.log)

    def tearDown(self):
        self.console.stop()

    def _req(self, method, path, payload=None):
        import urllib.error
        import urllib.request

        data = json.dumps(payload).encode() if payload is not None else None
        headers = {"Content-Type": "application/json"} if data else {}
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/v1{path}", data=data,
                                         headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status, json.loads(response.read().decode() or "null")
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode() or "{}")

    def test_post_session_compact_and_get_context(self):
        status, body = self._req("POST", f"/sessions/{self.log.session_id}/compact",
                                 {"instructions": "focus on api"})
        self.assertEqual(status, 200, body)
        self.assertTrue(body.get("ok"))
        self.assertEqual(body.get("engine"), "staged")
        self.assertTrue(body.get("summary"))
        self.assertGreater(body.get("tokens_before", 0), body.get("tokens_after", 0))

        status, report = self._req("GET", f"/context?session={self.log.session_id}")
        self.assertEqual(status, 200, report)
        self.assertIn("policy", report)
        self.assertEqual(report["session_id"], self.log.session_id)
        self.assertIsNotNone(report.get("last_compaction"))


if __name__ == "__main__":
    unittest.main()
