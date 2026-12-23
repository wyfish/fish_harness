"""T16: app-server extension methods for platform resources + CLI integration tests."""
from __future__ import annotations

import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

try:
    from fish_harness import webui  # type: ignore
except Exception:  # pragma: no cover - RED phase
    webui = None


class AppServerExtensionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _call(self, server, method, params=None, request_id=1):
        response = server.handle({"jsonrpc": "2.0", "id": request_id, "method": method,
                                  "params": params or {}})
        self.assertNotIn("error", response, response)
        return response["result"]

    def test_resource_listing_methods(self):
        self.assertIsNotNone(webui, "webui module missing")
        from fish_harness.agent import FishRuntime
        from fish_harness.agents import AgentStore
        from fish_harness.app_server import AppServer
        from fish_harness.config import load_config
        from fish_harness.providers import EchoProvider
        from fish_harness.scheduler import CronStore
        from fish_harness.skills import SkillLibrary
        from fish_harness.workspaces import WorkspaceStore
        config = load_config(self.project, home=self.home, env={})
        runtime = FishRuntime(self.project, config=config, home=self.home, provider=EchoProvider())
        AgentStore(self.home).create("api-agent", persona="p")
        WorkspaceStore(self.home).create("api-ws", str(self.project))
        CronStore(self.home).create(name="api-job", script="echo x", schedule="every 5m")
        SkillLibrary([self.home / "skills"]).save("api-skill", "d", "b")
        plugin_dir = self.home / "plugins" / "api-plugin"
        plugin_dir.mkdir(parents=True)
        (plugin_dir / "plugin.json").write_text(json.dumps({"name": "api-plugin", "version": "1.0.0"}))
        server = AppServer(runtime, io.StringIO(), io.StringIO())
        try:
            self.assertEqual(self._call(server, "initialize")["serverInfo"]["name"], "fish_harness")
            self.assertEqual(self._call(server, "agents/list")["agents"][0]["name"], "api-agent")
            self.assertEqual(self._call(server, "workspaces/list")["workspaces"][0]["slug"], "api-ws")
            jobs = self._call(server, "cron/list")["jobs"]
            self.assertEqual(jobs[0]["name"], "api-job")
            skills = self._call(server, "skills/list")["skills"]
            self.assertIn("api-skill", [s["name"] for s in skills])
            plugins = self._call(server, "plugins/list")["plugins"]
            self.assertEqual(plugins[0]["name"], "api-plugin")
            self.assertEqual(self._call(server, "mcp/list")["servers"], [])
            self.assertEqual(self._call(server, "gateway/status")["routes"], 0)
            self.assertIsInstance(self._call(server, "sessions/list")["sessions"], list)
        finally:
            server.shutdown()

    def test_cli_desktop_overview(self):
        self.assertIsNotNone(webui, "webui module missing")
        from fish_harness import cli
        import contextlib
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["desktop", "--overview", "--provider", "echo",
                                       "--home", str(self.home), "--cwd", str(self.project)]), 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["provider"], "echo")
        self.assertIn("sessions", data)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["doctor", "--provider", "echo", "--home", str(self.home),
                                       "--cwd", str(self.project)]), 0)
        self.assertIn("agents", out.getvalue())
        self.assertIn("workspaces", out.getvalue())


if __name__ == "__main__":
    unittest.main()
