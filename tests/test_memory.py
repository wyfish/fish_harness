import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.memory import MemoryBudgetError, MemoryStore


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.home = pathlib.Path(self.tmp.name)
        self.store = MemoryStore(self.home, budgets={"memory": 200, "user": 120})

    def test_add_and_snapshot_frozen_view(self):
        result = self.store.apply("memory", [{"action": "add", "content": "python is 3.11 here"}])
        self.assertIn("python is 3.11 here", result["entries"])
        snapshot = self.store.snapshot()
        self.assertIn("python is 3.11 here", snapshot)
        self.assertTrue((self.home / "memories" / "MEMORY.md").is_file())

    def test_patch_replaces_span_inside_entry(self):
        self.store.apply("user", [{"action": "add", "content": "prefers tabs for indentation"}])
        self.store.apply("user", [{"action": "patch", "old_text": "tabs", "content": "spaces"}])
        entries = self.store.read("user")
        self.assertIn("spaces", entries)
        self.assertNotIn("tabs", entries)

    def test_remove_entry(self):
        self.store.apply("memory", [{"action": "add", "content": "temp fact one"},
                                    {"action": "add", "content": "temp fact two"}])
        self.store.apply("memory", [{"action": "remove", "old_text": "temp fact one"}])
        entries = self.store.read("memory")
        self.assertNotIn("temp fact one", entries)
        self.assertIn("temp fact two", entries)

    def test_budget_overflow_is_atomic(self):
        self.store.apply("memory", [{"action": "add", "content": "a" * 150}])
        before = self.store.read("memory")
        with self.assertRaises(MemoryBudgetError):
            self.store.apply("memory", [{"action": "add", "content": "b" * 100}])
        self.assertEqual(self.store.read("memory"), before)

    def test_batch_can_remove_and_add_within_budget(self):
        self.store.apply("memory", [{"action": "add", "content": "z" * 150}])
        result = self.store.apply("memory", [
            {"action": "remove", "old_text": "z" * 150},
            {"action": "add", "content": "short fact"},
        ])
        self.assertIn("short fact", result["entries"])
        self.assertLessEqual(result["current_chars"], 200)

    def test_snapshot_has_both_targets_and_is_stable(self):
        self.store.apply("memory", [{"action": "add", "content": "env fact"}])
        self.store.apply("user", [{"action": "add", "content": "user pref"}])
        snap1 = self.store.snapshot()
        self.assertIn("Memory", snap1)
        self.assertIn("User", snap1)
        self.store.apply("memory", [{"action": "add", "content": "later fact"}])
        self.assertEqual(self.store.snapshot(), snap1)


if __name__ == "__main__":
    unittest.main()
