"""T16: desktop console (HTTP JSON API + single-page HTML + chat) tests."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

try:
    from fish_harness import webui  # type: ignore
except Exception:  # pragma: no cover - RED phase
    webui = None


def _get(url: str):
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.status, response.headers.get("Content-Type", ""), response.read().decode()


def _post(url: str, payload: dict):
    data = json.dumps(payload).encode()
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"},
                                     method="POST")
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.status, json.loads(response.read().decode())


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_overview_html_chat_and_resources(self):
        self.assertIsNotNone(webui, "webui module missing")
        config = {"provider": "echo", "model": "echo"}
        console = webui.ConsoleServer(self.home, self.project, config=config)
        port = console.start("127.0.0.1", 0)
        base = f"http://127.0.0.1:{port}"
        try:
            status, ctype, body = _get(base + "/")
            self.assertEqual(status, 200)
            self.assertIn("text/html", ctype)
            self.assertIn("fish_harness console", body)
            self.assertIn("/api/chat", body)
            status, _, raw = _get(base + "/api/overview")
            overview = json.loads(raw)
            self.assertEqual(overview["model"], "echo")
            for key in ("sessions", "agents", "workspaces", "skills", "plugins", "cron_jobs",
                        "mcp_servers", "gateway_routes", "version"):
                self.assertIn(key, overview)
            status, reply = _post(base + "/api/chat", {"text": "hi"})
            self.assertEqual(status, 200)
            self.assertEqual(reply["reply"], "echo: hi")
            session_id = reply["session_id"]
            self.assertTrue(session_id)
            status, reply2 = _post(base + "/api/chat", {"text": "again", "session_id": session_id})
            self.assertEqual(reply2["reply"], "echo: again")
            self.assertEqual(reply2["session_id"], session_id)
            status, _, raw = _get(base + "/api/sessions")
            sessions = json.loads(raw)
            self.assertEqual(sessions[0]["id"], session_id)
            self.assertEqual(sessions[0]["source"], "desktop")
            status, ws = _post(base + "/api/workspaces",
                               {"name": "console-ws", "path": str(self.project)})
            self.assertEqual(status, 201)
            status, _, raw = _get(base + "/api/workspaces")
            self.assertEqual(json.loads(raw)[0]["slug"], "console-ws")
            status, agent = _post(base + "/api/agents", {"name": "console-agent", "persona": "p"})
            self.assertEqual(status, 201)
            status, _, raw = _get(base + "/api/agents")
            self.assertEqual(json.loads(raw)[0]["name"], "console-agent")
            for path in ("/api/cron", "/api/skills", "/api/plugins", "/api/mcp", "/api/gateway"):
                status, _, raw = _get(base + path)
                self.assertEqual(status, 200, path)
                json.loads(raw)
        finally:
            console.stop()


if __name__ == "__main__":
    unittest.main()
