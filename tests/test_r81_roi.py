"""r81 ROI batch: memory lock/0600/separator, sqlite WAL, MCP trust default,
guardian prefix tightening, sensitive-path parity, prompt snapshot on rebuild,
plan/goal budget cache, external benchmark harness."""
from __future__ import annotations

import json
import os
import pathlib
import stat
import sys
import tempfile
import threading
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


class MemoryRoiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.home = pathlib.Path(self.tmp.name)

    def test_separator_escaped_and_file_mode_0600(self):
        from fish_harness.memory import MemoryStore
        store = MemoryStore(self.home)
        tricky = "line one\n§\nline two"
        store.apply("memory", [{"action": "add", "content": tricky},
                               {"action": "add", "content": "second entry"}])
        self.assertEqual(len(store.metadata("memory")), 2)
        self.assertEqual(store.metadata("memory")[0]["content"], tricky)
        self.assertEqual(store.metadata("memory")[1]["content"], "second entry")
        path = self.home / "memories" / "MEMORY.md"
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE((self.home / "memories" / "meta.json").stat().st_mode), 0o600)

    def test_concurrent_applies_do_not_lose_entries(self):
        from fish_harness.memory import MemoryStore

        def worker(index: int) -> None:
            store = MemoryStore(self.home)
            for step in range(4):
                store.apply("memory", [{"action": "add", "content": f"t{index}-e{step}"}])

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        store = MemoryStore(self.home)
        self.assertEqual(len(store.metadata("memory")), 24)


class SqliteWalTests(unittest.TestCase):
    def test_sessions_db_uses_wal_and_busy_timeout(self):
        from fish_harness.conversations import ConversationIndex
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            index = ConversationIndex(tmp)
            mode = index._conn.execute("PRAGMA journal_mode").fetchone()[0]
            timeout = index._conn.execute("PRAGMA busy_timeout").fetchone()[0]
            self.assertEqual(str(mode).lower(), "wal")
            self.assertEqual(int(timeout), 5000)
            index._conn.close()


class McpTrustDefaultTests(unittest.TestCase):
    def test_default_and_unknown_trust_fail_closed_to_prompt(self):
        from fish_harness.mcp import McpManager
        self.assertEqual(McpManager._trust({}), "prompt")
        self.assertEqual(McpManager._trust({"trust": "whatever"}), "prompt")
        self.assertEqual(McpManager._trust({"trust": "full"}), "full")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            manager = McpManager({"mcp_servers": {"x": {"command": "echo"}}}, cwd=tmp)
            rows = manager.list_servers()
            self.assertEqual(rows[0]["trust"], "prompt")

    def test_default_trust_tool_requires_approval(self):
        from fish_harness.mcp import McpManager
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            manager = McpManager({"mcp_servers": {"x": {"command": "echo"}}}, cwd=tmp)
            self.assertEqual(manager._trust(manager.servers["x"]), "prompt")


class GuardianRoiTests(unittest.TestCase):
    def test_redirection_and_prefix_lookalikes_denied(self):
        from fish_harness.permissions import Guardian
        guardian = Guardian()
        self.assertEqual(guardian.review("shell", {"command": "echo x > notes.txt"}).action, "deny")
        self.assertEqual(guardian.review("shell", {"command": "echo x >> ~/.zshrc"}).action, "deny")
        self.assertEqual(guardian.review("shell", {"command": "lsof -i"}).action, "deny")
        self.assertEqual(guardian.review("shell", {"command": "find . -delete"}).action, "deny")
        self.assertEqual(guardian.review("shell", {"command": "find . -name '*.py'"}).action, "allow")
        self.assertEqual(guardian.review("shell", {"command": "echo hello"}).action, "allow")
        self.assertEqual(guardian.review("shell", {"command": "ls -la"}).action, "allow")
        self.assertEqual(guardian.review("shell", {"command": "git status"}).action, "allow")
        self.assertEqual(guardian.review("shell", {"command": "git statusx"}).action, "deny")

    def test_rule_pattern_requires_boundary(self):
        from fish_harness.permissions import PermissionEngine
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            engine = PermissionEngine(mode="workspace-write", root=tmp, rules=[
                {"action": "deny", "tool": "shell", "pattern": "ls"},
                {"action": "deny", "tool": "read_file", "pattern": "secret/"}])
            self.assertEqual(engine.decide("shell", {"command": "ls -la"}).action, "deny")
            self.assertEqual(engine.decide("shell", {"command": "lsof"}).action, "allow")
            self.assertEqual(engine.decide("read_file", {"path": "secret/a.txt"}).action, "deny")
            self.assertEqual(engine.decide("read_file", {"path": "secret.txt"}).action, "allow")


class SensitivePathParityTests(unittest.TestCase):
    def test_is_sensitive_path_matches_shell_guard_scope(self):
        from fish_harness.permissions import is_sensitive_path
        self.assertTrue(is_sensitive_path(pathlib.Path("/etc/shadow")))
        self.assertTrue(is_sensitive_path(pathlib.Path("/etc/sudoers")))
        self.assertTrue(is_sensitive_path(pathlib.Path("/Users/someone/.ssh/config")))
        self.assertTrue(is_sensitive_path(pathlib.Path("/tmp/x/.aws/credentials")))
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            plain = pathlib.Path(tmp) / "notes.txt"
            plain.write_text("ok", encoding="utf-8")
            self.assertFalse(is_sensitive_path(plain))

    def test_read_file_and_grep_block_sensitive_paths(self):
        from fish_harness.builtin_tools import grep_tool, read_file
        from fish_harness.tools import ToolDenied
        from types import SimpleNamespace

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            work = pathlib.Path(tmp)
            (work / ".env").write_text("TOKEN=verysecret\n", encoding="utf-8")
            (work / "ok.txt").write_text("TOKEN=visible\n", encoding="utf-8")
            tc = SimpleNamespace(cwd=str(work), permissions=None)
            with self.assertRaises(PermissionError):
                read_file(tc, {"path": ".env"})
            out = grep_tool(tc, {"pattern": "TOKEN", "path": "."})
            self.assertNotIn("verysecret", out)
            self.assertIn("visible", out)
            self.assertNotIn("ToolDenied", out)


class PromptSnapshotAndStateCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.project = self.root / "project"
        self.project.mkdir()

    def test_prompt_snapshot_recorded_when_goal_changes_but_not_every_step(self):
        from fish_harness.agent import FishAgent
        from fish_harness.providers import EchoProvider
        from fish_harness.types import UserInput

        agent = FishAgent.create(cwd=str(self.project), home=self.home,
                                 provider=EchoProvider(),
                                 config={"provider": "echo", "model": "echo"})
        try:
            agent.thread.submit(UserInput("snapshot rebuild check"))
            self.assertTrue(agent.thread.wait_idle(timeout=10))
            first_events = agent.thread.drain_events()
            first = [e for e in first_events if e.type == "prompt_built"]
            self.assertEqual(len(first), 1)
            first_sha = first[0].data["rendered_sha256"]

            engine = agent.thread.engine
            sid = agent.thread.session_id
            # Unchanged prompt: building messages again must not emit a new snapshot.
            engine.build_messages(agent.thread)
            again = [e for e in agent.thread.drain_events() if e.type == "prompt_built"]
            self.assertEqual(again, [])

            agent.runtime.goal_store.set_goal(sid, "Ship r81 ROI batch")
            engine.build_messages(agent.thread)
            changed = [e for e in agent.thread.drain_events() if e.type == "prompt_built"]
            self.assertEqual(len(changed), 1)
            self.assertNotEqual(changed[0].data["rendered_sha256"], first_sha)
            self.assertTrue(changed[0].data.get("snapshot"))
        finally:
            agent.close()

    def test_plan_goal_share_budget_and_cache_reads(self):
        from fish_harness.agent import RuntimePromptBuilder
        from types import SimpleNamespace

        goal_file = self.root / "goal.md"
        plan_file = self.root / "plan.md"
        goal_file.write_text("G" * 30, encoding="utf-8")
        plan_file.write_text("P" * 30, encoding="utf-8")

        class _Store:
            def __init__(self, path):
                self._path = path
                self.reads = 0

            def path(self, _session_id):
                return self._path

            def read(self, _session_id):
                self.reads += 1
                return self._path.read_text(encoding="utf-8")

        goal_store, plan_store = _Store(goal_file), _Store(plan_file)
        runtime = SimpleNamespace(
            config={"injected_plan_max_chars": 40},
            memory=SimpleNamespace(snapshot=lambda: ""),
            persona="", cwd=str(self.project),
            skills=SimpleNamespace(index_text=lambda: ""),
            goal_store=goal_store, plan_store=plan_store)
        builder = RuntimePromptBuilder(runtime, session_id="s-budget")
        rendered = builder.render({"cwd": str(self.project), "model": "echo"})
        self.assertEqual(goal_store.reads, 1)
        self.assertEqual(plan_store.reads, 1)
        self.assertIn("G" * 30, rendered)
        # shared budget: 40 - 30 = 10 chars of plan plus truncation marker
        self.assertIn("P" * 10 + "\n...[truncated]", rendered)
        # second render with unchanged files is served from cache
        builder.render({"cwd": str(self.project), "model": "echo"})
        self.assertEqual(goal_store.reads, 1)
        self.assertEqual(plan_store.reads, 1)
        # file change invalidates cache via mtime/size signature
        goal_file.write_text("NEWGOAL", encoding="utf-8")
        updated = builder.render({"cwd": str(self.project), "model": "echo"})
        self.assertEqual(goal_store.reads, 2)
        self.assertIn("NEWGOAL", updated)
        self.assertIn("P" * 30, updated)


class ExternalBenchTests(unittest.TestCase):
    def test_verify_task_kinds(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import external_bench

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            work = pathlib.Path(tmp)
            (work / "a.txt").write_text("hello world", encoding="utf-8")
            task = {"id": "t", "prompt": "p", "verify": [
                {"kind": "file_contains", "path": "a.txt", "text": "hello"},
                {"kind": "python", "code": "assert open('a.txt').read() == 'hello world'"},
                {"kind": "file_absent", "path": "missing.txt"}]}
            self.assertTrue(external_bench.verify_task(work, task)["passed"])
            task["verify"].append({"kind": "file_absent", "path": "a.txt"})
            self.assertFalse(external_bench.verify_task(work, task)["passed"])

    def test_dataset_baseline_gate(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import external_bench

        tasks = external_bench.load_tasks(ROOT / "scripts" / "bench_tasks" / "external_smoke.jsonl")
        self.assertGreaterEqual(len(tasks), 5)
        result = external_bench.gate_check(
            ROOT / "scripts" / "bench_tasks" / "external_smoke.jsonl",
            ROOT / "scripts" / "external_baseline.json")
        self.assertTrue(result["passed"], result)
        # tampered dataset hash fails the gate
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            dataset = pathlib.Path(tmp) / "tasks.jsonl"
            dataset.write_text("{\"id\":\"x\",\"prompt\":\"y\"}\n", encoding="utf-8")
            bad = external_bench.gate_check(dataset, ROOT / "scripts" / "external_baseline.json")
            self.assertFalse(bad["passed"])


if __name__ == "__main__":
    unittest.main()
