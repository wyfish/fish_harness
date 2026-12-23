"""T10: conversation index (list/rename/pin/archive/delete/search/fork/stats) tests."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

try:
    from fish_harness import conversations  # type: ignore
except Exception:  # pragma: no cover - RED phase
    conversations = None


class ConversationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _index(self):
        return conversations.ConversationIndex(self.home)

    def test_create_list_get_metadata(self):
        self.assertIsNotNone(conversations, "conversations module missing")
        index = self._index()
        row = index.create(source="cli", agent="coder", workspace_id="ws1", title="First chat",
                           cwd=str(self.project), model="echo")
        self.assertEqual(row["title"], "First chat")
        self.assertEqual(row["source"], "cli")
        self.assertEqual(row["agent"], "coder")
        self.assertEqual(row["workspace_id"], "ws1")
        self.assertEqual(row["message_count"], 0)
        self.assertTrue((self.home / "sessions" / f"{row['id']}.jsonl").is_file())
        rows = index.list()
        self.assertEqual([r["id"] for r in rows], [row["id"]])
        self.assertEqual(index.get(row["id"])["title"], "First chat")

    def test_sync_picks_up_sessions_created_directly(self):
        self.assertIsNotNone(conversations, "conversations module missing")
        from fish_harness.session import SessionStore
        store = SessionStore(self.home / "sessions")
        log = store.create(cwd=str(self.project), model="echo")
        log.append("user_message", text="hello from direct session")
        log.append("assistant_message", text="reply text", tool_calls=[])
        index = self._index()
        added = index.sync()
        self.assertGreaterEqual(added, 1)
        row = index.get(log.session_id)
        self.assertIsNotNone(row)
        self.assertEqual(row["message_count"], 2)
        self.assertIn("hello from direct", row["title"])
        self.assertEqual(index.list()[0]["id"], log.session_id)

    def test_rename_pin_archive_delete(self):
        self.assertIsNotNone(conversations, "conversations module missing")
        index = self._index()
        row = index.create(title="Old")
        self.assertTrue(index.rename(row["id"], "New title"))
        self.assertEqual(index.get(row["id"])["title"], "New title")
        self.assertTrue(index.rename(row["id"], "Manual title"))
        index.sync()  # manual titles survive re-sync
        self.assertEqual(index.get(row["id"])["title"], "Manual title")
        self.assertTrue(index.pin(row["id"], True))
        self.assertTrue(index.get(row["id"])["pinned"])
        self.assertTrue(index.archive(row["id"], True))
        self.assertEqual(index.list(), [])
        self.assertEqual(len(index.list(include_archived=True)), 1)
        self.assertTrue(index.delete(row["id"]))
        self.assertIsNone(index.get(row["id"]))
        self.assertFalse((self.home / "sessions" / f"{row['id']}.jsonl").exists())

    def test_search_fork_and_resume(self):
        self.assertIsNotNone(conversations, "conversations module missing")
        from fish_harness.agent import FishAgent
        from fish_harness.config import load_config
        from fish_harness.providers import EchoProvider
        index = self._index()
        row = index.create(title="Searchable")
        log = index.sessions.open(row["id"])
        log.append("user_message", text="alpha beta gamma")
        log.append("assistant_message", text="delta epsilon", tool_calls=[])
        index.sync()
        hits = index.search("alpha")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["session_id"], row["id"])
        self.assertIn("alpha", hits[0]["snippet"])
        self.assertEqual(index.search("zzz-not-there"), [])
        fork = index.fork(row["id"])
        self.assertEqual(fork["parent_id"], row["id"])
        self.assertEqual(fork["id"] != row["id"], True)
        self.assertEqual(len(index.search("alpha")), 2)
        # resume the original session through the agent loop
        config = load_config(str(self.project), home=str(self.home), env={})
        config["provider"] = "echo"
        config["model"] = "echo"
        agent = FishAgent.create(cwd=str(self.project), config=config, home=str(self.home),
                                 provider=EchoProvider(), session=index.sessions.open(row["id"]))
        try:
            self.assertEqual(agent.run("ping"), "echo: ping")
        finally:
            agent.close()
        index.sync()
        updated = index.get(row["id"])
        self.assertGreaterEqual(updated["message_count"], 4)
        self.assertEqual(index.stats()["sessions"], 2)

    def test_cli_sessions_commands(self):
        self.assertIsNotNone(conversations, "conversations module missing")
        from fish_harness import cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["sessions", "new", "--title", "CLI chat",
                                       "--home", str(self.home), "--cwd", str(self.project)]), 0)
        sid = out.getvalue().strip().splitlines()[-1]
        log = self._index().sessions.open(sid)
        log.append("user_message", text="needle phrase")
        log.append("assistant_message", text="ok", tool_calls=[])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["sessions", "list", "--json", "--home", str(self.home)]), 0)
        rows = json.loads(out.getvalue())
        self.assertEqual(rows[0]["title"], "CLI chat")
        self.assertEqual(cli.main(["sessions", "rename", sid, "Renamed",
                                   "--home", str(self.home)]), 0)
        self.assertEqual(cli.main(["sessions", "pin", sid, "--home", str(self.home)]), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["sessions", "search", "needle",
                                       "--home", str(self.home)]), 0)
        self.assertIn(sid, out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["sessions", "stats", "--json", "--home", str(self.home)]), 0)
        self.assertEqual(json.loads(out.getvalue())["sessions"], 1)
        self.assertEqual(cli.main(["sessions", "archive", sid, "--home", str(self.home)]), 0)
        self.assertEqual(self._index().list(), [])
        self.assertEqual(cli.main(["sessions", "delete", sid, "--home", str(self.home)]), 0)
        self.assertIsNone(self._index().get(sid))


if __name__ == "__main__":
    unittest.main()
