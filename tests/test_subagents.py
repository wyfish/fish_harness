import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.agent import FishRuntime
from fish_harness.config import load_config
from fish_harness.providers import MockProvider
from fish_harness.subagents import DepthLimitError, SubagentManager


class SubagentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.root = self.base / "project"
        self.home = self.base / "home"
        self.root.mkdir()
        self.home.mkdir()
        (self.root / "code.py").write_text("x = 1\n")
        self.config = load_config(self.root, home=self.home, env={})
        self.config["max_spawn_depth"] = 2
        self.runtime = FishRuntime(self.root, self.config, self.home,
                                   provider=MockProvider([{"text": "parent answer"}]))

    def test_sync_child_runs_isolated_session(self):
        self.runtime.provider_factory = lambda: MockProvider([{"text": "child summary"}])
        manager = SubagentManager(self.runtime)
        result = manager.run_sync({"goal": "Inspect code.py", "context": "read only", "role": "scout"})
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.summary, "child summary")
        self.assertTrue(result.session_id)
        child = self.runtime.sessions.open(result.session_id)
        meta = child.events[0].data
        self.assertEqual(meta.get("parent_id") is not None, True)

    def test_spawn_ledger_records_children(self):
        self.runtime.provider_factory = lambda: MockProvider([{"text": "done"}])
        manager = SubagentManager(self.runtime)
        manager.run_sync({"goal": "task one"})
        ledger = self.home / "spawn-ledger.jsonl"
        self.assertTrue(ledger.is_file())
        self.assertIn("task one", ledger.read_text())

    def test_scout_role_filters_mutating_tools(self):
        self.runtime.provider_factory = lambda: MockProvider([{"text": "scout done"}])
        manager = SubagentManager(self.runtime)
        names = manager.child_tool_names(role="scout")
        self.assertIn("read_file", names)
        self.assertNotIn("write_file", names)
        self.assertNotIn("shell", names)
        worker_names = manager.child_tool_names(role="worker")
        self.assertIn("write_file", worker_names)

    def test_depth_limit_enforced(self):
        self.runtime.depth = 2
        manager = SubagentManager(self.runtime)
        with self.assertRaises(DepthLimitError):
            manager.run_sync({"goal": "too deep"})

    def test_child_tools_exclude_delegate_at_max_depth(self):
        self.runtime.depth = 1
        manager = SubagentManager(self.runtime)
        names = manager.child_tool_names(role="worker")
        self.assertNotIn("delegate_task", names)
        self.runtime.depth = 0
        names = manager.child_tool_names(role="worker")
        self.assertIn("delegate_task", names)

    def test_background_spawn_returns_result(self):
        self.runtime.provider_factory = lambda: MockProvider([{"text": "bg summary"}])
        manager = SubagentManager(self.runtime)
        handle = manager.spawn_async({"goal": "background task"})
        result = handle.result(timeout=10)
        self.assertEqual(result.summary, "bg summary")
        self.assertEqual(result.status, "completed")


if __name__ == "__main__":
    unittest.main()
