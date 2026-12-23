"""T9: agents (persona/model/skills/toolsets/permission/workspace binding) tests."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import tempfile
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

try:
    from fish_harness import agents  # type: ignore
except Exception:  # pragma: no cover - RED phase
    agents = None


class AgentStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_store_crud_and_active(self):
        self.assertIsNotNone(agents, "agents module missing")
        store = agents.AgentStore(self.home)
        spec = store.create("coder", description="writes code", persona="You are a meticulous pirate.",
                            model="echo-lite", provider="echo", skills=["alpha"],
                            toolsets=["file"], disabled_tools=["write_file"],
                            permission_mode="read-only", workspace="ws1")
        self.assertEqual(spec["name"], "coder")
        self.assertTrue((self.home / "agents" / "coder" / "SOUL.md").is_file())
        self.assertIn("pirate", store.persona("coder"))
        self.assertEqual([a["name"] for a in store.list()], ["coder"])
        with self.assertRaises(FileExistsError):
            store.create("coder")
        store.update("coder", description="updated")
        self.assertEqual(store.get("coder")["description"], "updated")
        store.use("coder")
        self.assertEqual(store.current()["name"], "coder")
        with self.assertRaises(ValueError):
            store.delete("coder")
        store.clear_active()
        self.assertTrue(store.delete("coder"))
        self.assertIsNone(store.get("coder"))

    def test_runtime_applies_agent_spec(self):
        self.assertIsNotNone(agents, "agents module missing")
        from fish_harness.agent import FishRuntime
        from fish_harness.config import load_config
        from fish_harness.skills import SkillLibrary
        from fish_harness.workspaces import WorkspaceStore
        lib = SkillLibrary([self.home / "skills"])
        lib.save("alpha", "first skill", "body alpha")
        lib.save("beta", "second skill", "body beta")
        ws_store = WorkspaceStore(self.home)
        ws = ws_store.create("backend", str(self.project))
        store = agents.AgentStore(self.home)
        store.create("coder", persona="You are a meticulous pirate.", model="echo-lite",
                     provider="echo", skills=["alpha"], toolsets=["file"],
                     disabled_tools=["write_file"], permission_mode="read-only",
                     workspace="backend")
        config = load_config(self.project, home=self.home, env={})
        runtime = FishRuntime(self.project, config=config, home=self.home, agent="coder")
        try:
            self.assertEqual(runtime.config["model"], "echo-lite")
            self.assertEqual(runtime.config["provider"], "echo")
            self.assertEqual(runtime.permissions.mode, "read-only")
            self.assertEqual(runtime.cwd, pathlib.Path(ws["primary_path"]).resolve())
            names = runtime.registry.names()
            self.assertIn("read_file", names)
            self.assertNotIn("write_file", names)
            self.assertNotIn("shell", names)
            self.assertNotIn("memory", names)
            self.assertEqual([s["name"] for s in runtime.skills.list()], ["alpha"])
            thread = runtime.create_thread()
            prompt = thread.engine.prompt_builder.render(thread.engine.variables)
            self.assertIn("pirate", prompt)
            self.assertNotIn("beta", prompt)
        finally:
            runtime.mcp.close_all()

    def test_cli_agent_commands(self):
        self.assertIsNotNone(agents, "agents module missing")
        from fish_harness import cli
        self.assertEqual(cli.main(["agent", "create", "coder", "--persona", "You are a pirate.",
                                   "--model", "echo-x", "--provider", "echo",
                                   "--toolsets", "file", "--disable-tools", "write_file",
                                   "--permission-mode", "read-only",
                                   "--home", str(self.home)]), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["agent", "list", "--json", "--home", str(self.home)]), 0)
        rows = json.loads(out.getvalue())
        self.assertEqual(rows[0]["name"], "coder")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["agent", "show", "coder", "--home", str(self.home)]), 0)
        shown = json.loads(out.getvalue())
        self.assertEqual(shown["model"], "echo-x")
        self.assertEqual(shown["disabled_tools"], ["write_file"])
        self.assertEqual(cli.main(["agent", "use", "coder", "--home", str(self.home)]), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["agent", "current", "--home", str(self.home)]), 0)
        self.assertEqual(out.getvalue().strip(), "coder")
        self.assertEqual(cli.main(["agent", "rm", "coder", "--home", str(self.home)]), 1)
        self.assertEqual(cli.main(["agent", "clear-active", "--home", str(self.home)]), 0)
        self.assertEqual(cli.main(["agent", "rm", "coder", "--home", str(self.home)]), 0)


if __name__ == "__main__":
    unittest.main()
