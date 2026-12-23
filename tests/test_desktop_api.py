"""T18: Desktop backend API v1 (/api/v1) HTTP tests over ConsoleServer."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness import webui  # noqa: E402

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "fake_mcp_server.py"


def make_skill(directory: pathlib.Path, name: str, description: str = "demo") -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\nversion: 1.0.0\n---\n\nBody.\n")


class DesktopApiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base_path = pathlib.Path(self._tmp.name)
        self.home = self.base_path / "home"
        self.home.mkdir()
        self.project = self.base_path / "project"
        self.project.mkdir()
        self.console = webui.ConsoleServer(self.home, self.project,
                                           config={"provider": "echo", "model": "echo"})
        self.port = self.console.start("127.0.0.1", 0)
        self.root = f"http://127.0.0.1:{self.port}/api/v1"

    def tearDown(self):
        self.console.stop()
        self._tmp.cleanup()

    # -- helpers ----------------------------------------------------------
    def _req(self, method: str, path: str, payload=None, expect=None):
        data = json.dumps(payload).encode() if payload is not None else None
        headers = {"Content-Type": "application/json"} if data else {}
        request = urllib.request.Request(self.root + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = json.loads(response.read().decode() or "null")
                status = response.status
        except urllib.error.HTTPError as exc:
            status = exc.code
            body = json.loads(exc.read().decode() or "{}")
        if expect is not None:
            self.assertEqual(status, expect, f"{method} {path} -> {status}: {body}")
        return status, body

    def _get(self, path, expect=200):
        return self._req("GET", path, expect=expect)[1]

    def _post(self, path, payload=None, expect=None):
        status, body = self._req("POST", path, payload if payload is not None else {},
                                 expect=None)
        allowed = (expect,) if expect is not None else (200, 201)
        self.assertIn(status, allowed, f"POST {path} -> {status}: {body}")
        return body

    def _put(self, path, payload, expect=200):
        return self._req("PUT", path, payload, expect=expect)[1]

    def _delete(self, path, expect=200):
        return self._req("DELETE", path, expect=expect)[1]

    # -- tests ------------------------------------------------------------
    def test_overview_and_doctor(self):
        overview = self._get("/overview")
        self.assertEqual(overview["version"], "0.2.0")
        self.assertEqual(overview["provider"], "echo")
        for key in ("sessions", "agents", "workspaces", "skills", "plugins", "cron_jobs",
                    "mcp_servers", "gateway_routes", "home"):
            self.assertIn(key, overview)
        doctor = self._get("/doctor")
        self.assertIn("python", doctor)
        self.assertIn("sandbox", doctor)
        self.assertEqual(doctor["home"], str(self.home))

    def test_chat_creates_session_and_continues(self):
        first = self._post("/chat", {"text": "hello desktop"})
        self.assertEqual(first["reply"], "echo: hello desktop")
        session_id = first["session_id"]
        self.assertTrue(session_id)
        rows = self._get("/sessions")
        self.assertEqual(rows[0]["id"], session_id)
        self.assertEqual(rows[0]["source"], "desktop")
        again = self._post(f"/sessions/{session_id}/chat", {"text": "second"})
        self.assertEqual(again["reply"], "echo: second")
        self.assertEqual(again["session_id"], session_id)

    def test_session_search_and_events(self):
        chat = self._post("/chat", {"text": "find the coconut phrase"})
        session_id = chat["session_id"]
        hits = self._get("/sessions/search?q=coconut")
        self.assertTrue(any(h["session_id"] == session_id for h in hits))
        detail = self._get(f"/sessions/{session_id}")
        self.assertEqual(detail["session"]["id"], session_id)
        types = [event["type"] for event in detail["events"]]
        self.assertIn("user_message", types)
        self.assertIn("assistant_message", types)

    def test_session_rename_pin_archive_delete_fork(self):
        row = self._post("/sessions", {"title": "Original"})
        sid = row["id"]
        self._post(f"/sessions/{sid}/rename", {"title": "Renamed"})
        self.assertEqual(self._get(f"/sessions/{sid}")["session"]["title"], "Renamed")
        self._post(f"/sessions/{sid}/pin", {"pinned": True})
        self.assertTrue(self._get(f"/sessions/{sid}")["session"]["pinned"])
        self._post(f"/sessions/{sid}/archive", {"archived": True})
        self.assertEqual(self._get("/sessions"), [])
        self.assertEqual(len(self._get("/sessions?all=1")), 1)
        self._post(f"/sessions/{sid}/archive", {"archived": False})
        fork = self._post(f"/sessions/{sid}/fork")
        self.assertEqual(fork["parent_id"], sid)
        self._delete(f"/sessions/{sid}")
        self._get(f"/sessions/{sid}", expect=404)

    def test_agents_crud_and_current(self):
        spec = self._post("/agents", {"name": "coder", "description": "d",
                                      "persona": "You are a careful pirate.", "model": "echo",
                                      "provider": "echo", "skills": [], "toolsets": ["file"],
                                      "disabled_tools": ["write_file"],
                                      "permission_mode": "read-only"})
        self.assertEqual(spec["name"], "coder")
        names = [a["name"] for a in self._get("/agents")]
        self.assertIn("coder", names)
        detail = self._get("/agents/coder")
        self.assertIn("pirate", detail["persona"])
        self.assertEqual(detail["toolsets"], ["file"])
        self._put("/agents/coder", {"description": "updated"})
        self.assertEqual(self._get("/agents/coder")["description"], "updated")
        self._post("/agents/coder/use")
        self.assertEqual(self._get("/agents/current")["name"], "coder")
        self._delete("/agents/coder", expect=409)
        self._post("/agents/clear-active")
        self._delete("/agents/coder")

    def test_agent_chat_override_and_workspace_binding(self):
        self._post("/agents", {"name": "helper", "persona": "p", "provider": "echo",
                               "model": "echo", "toolsets": ["file"]})
        ws = self._post("/workspaces", {"name": "ws-one", "path": str(self.project)})
        self._post("/agents", {"name": "binder", "persona": "p", "provider": "echo",
                               "model": "echo", "workspace": ws["slug"]})
        result = self._post("/chat", {"text": "hi agent", "agent": "helper"})
        rows = self._get("/sessions")
        self.assertEqual(rows[0]["id"], result["session_id"])
        self.assertEqual(rows[0]["agent"], "helper")
        bound = self._post("/chat", {"text": "hi bound", "agent": "binder"})
        self.assertEqual(bound["session_id"], self._get("/sessions")[0]["id"])
        self._delete("/agents/helper")
        self._post("/agents/clear-active")
        self._delete("/agents/binder")

    def test_workspaces_crud_folders_resolve(self):
        ws = self._post("/workspaces", {"name": "ws-one", "path": str(self.project),
                                        "description": "main"})
        self.assertEqual(ws["slug"], "ws-one")
        extra = self.base_path / "extra"
        extra.mkdir()
        self._post("/workspaces/ws-one/folders", {"path": str(extra)})
        detail = self._get("/workspaces/ws-one")
        self.assertEqual(len(detail["folders"]), 1)
        resolved = self._post("/workspaces/resolve", {"path": str(extra / "sub" / "file.txt")})
        self.assertEqual(resolved["slug"], "ws-one")
        self._delete("/workspaces/ws-one/folders?path=" + urllib.parse.quote(str(extra)))
        self.assertEqual(self._get("/workspaces/ws-one")["folders"], [])

    def test_workspace_active_and_delete(self):
        self._post("/workspaces", {"name": "one", "path": str(self.project)})
        self._post("/workspaces/one/use")
        self.assertEqual(self._get("/workspaces/current")["slug"], "one")
        self.assertIn("one", [w["slug"] for w in self._get("/workspaces")])
        self._delete("/workspaces/one")
        self.assertEqual(self._get("/workspaces"), [])

    def test_cron_create_run_logs_pause_resume(self):
        job = self._post("/cron", {"name": "j1", "schedule": "every 1m",
                                   "script": "echo cron-ok"})
        job_id = job["id"]
        self.assertIn(job_id, [j["id"] for j in self._get("/cron")])
        result = self._post(f"/cron/{job_id}/run")
        self.assertEqual(result["status"], "ok")
        self.assertIn("cron-ok", result["output"])
        logs = self._get(f"/cron/{job_id}/logs")
        self.assertEqual(len(logs), 1)
        self.assertEqual(self._post(f"/cron/{job_id}/pause")["state"], "paused")
        self.assertEqual(self._post(f"/cron/{job_id}/resume")["state"], "scheduled")
        self._delete(f"/cron/{job_id}")
        self.assertEqual(self._get("/cron"), [])

    def test_cron_prompt_mode_invalid_schedule_and_400(self):
        self._req("POST", "/cron", {"name": "bad", "schedule": "nonsense", "prompt": "x"},
                  expect=400)
        job = self._post("/cron", {"name": "prompt-job", "schedule": "every 5m", "prompt": "ping"})
        result = self._post(f"/cron/{job['id']}/run")
        self.assertEqual(result["status"], "ok")
        self.assertIn("echo: ping", result["output"])

    def test_skills_install_audit_update_uninstall(self):
        src = self.base_path / "skill-src"
        make_skill(src, "api-skill", "api desc")
        record = self._post("/skills/install", {"source": str(src)})
        self.assertEqual(record["name"], "api-skill")
        entries = self._get("/skills")
        self.assertIn("api-skill", [e["name"] for e in entries])
        self.assertTrue(self._get("/skills/audit")["ok"])
        self._post("/skills/update", {"name": "api-skill"})
        self._delete("/skills/api-skill")
        self.assertNotIn("api-skill", [e["name"] for e in self._get("/skills")])

    def test_skills_taps_add_search_install_remove(self):
        tap_dir = self.base_path / "tap"
        make_skill(tap_dir / "tap-skill", "tap-skill", "from tap")
        (tap_dir / "index.json").write_text(json.dumps({
            "skills": [{"name": "tap-skill", "description": "from tap", "path": "tap-skill"}]}))
        self._post("/skills/taps", {"name": "mytap", "location": str(tap_dir)})
        taps = self._get("/skills/taps")
        self.assertIn("mytap", taps)
        hits = self._get("/skills?query=tap-skill")
        self.assertTrue(any(h["source"] == "mytap" for h in hits))
        self._post("/skills/taps/mytap/install", {"skill": "tap-skill"})
        self.assertIn("tap-skill", [e["name"] for e in self._get("/skills")])
        self._delete("/skills/taps/mytap")

    def test_plugins_install_list_toggle_remove(self):
        plugin_dir = self.base_path / "plug"
        plugin_dir.mkdir()
        (plugin_dir / "plugin.json").write_text(json.dumps({
            "name": "demo-plugin", "version": "1.0.0", "description": "d"}))
        (plugin_dir / "__init__.py").write_text(
            "def register(ctx):\n    ctx.register_command('demo', lambda arg='': 'ok')\n")
        self._post("/plugins/install", {"source": str(plugin_dir)})
        rows = self._get("/plugins")
        self.assertEqual(rows[0]["name"], "demo-plugin")
        self.assertTrue(rows[0]["enabled"])
        detail = self._get("/plugins/demo-plugin")
        self.assertEqual(detail["manifest"]["version"], "1.0.0")
        self._post("/plugins/demo-plugin/disable")
        self.assertFalse(self._get("/plugins/demo-plugin")["enabled"])
        self._post("/plugins/demo-plugin/enable")
        self.assertTrue(self._get("/plugins/demo-plugin")["enabled"])
        self._delete("/plugins/demo-plugin")
        self.assertEqual(self._get("/plugins"), [])

    def test_mcp_add_test_toggle_remove(self):
        self._post("/mcp", {"name": "fake", "command": sys.executable,
                            "args": [str(FIXTURE)]})
        servers = self._get("/mcp")["servers"]
        self.assertEqual(servers[0]["name"], "fake")
        result = self._post("/mcp/fake/test")
        self.assertTrue(result["ok"])
        self.assertEqual(result["tools"], ["echo"])
        self._post("/mcp/fake/disable")
        self.assertFalse(self._get("/mcp")["servers"][0]["enabled"])
        self._post("/mcp/fake/enable")
        self._delete("/mcp/fake")
        self.assertEqual(self._get("/mcp")["servers"], [])

    def test_models_and_providers_crud(self):
        info = self._get("/models")
        self.assertEqual((info["model"], info["provider"]), ("echo", "echo"))
        self._post("/providers", {"name": "corp", "base_url": "http://127.0.0.1:9/v1",
                                  "key_env": "CORP_KEY", "default_model": "m1",
                                  "models": ["m1", "m2"]})
        providers = self._get("/providers")["providers"]
        self.assertEqual(providers["corp"]["default_model"], "m1")
        self._post("/models/set", {"model": "m1", "provider": "custom:corp"})
        info = self._get("/models")
        self.assertEqual((info["model"], info["provider"]), ("m1", "custom:corp"))
        self._req("DELETE", "/providers/corp", expect=409)
        self._delete("/providers/corp?force=1")
        self._post("/models/set", {"model": "echo", "provider": "echo"})

    def test_profiles_create_use_live_home_switch(self):
        profiles = self._get("/profiles")
        self.assertIn("default", profiles["profiles"])
        self._post("/profiles", {"name": "p1"})
        self.assertIn("p1", self._get("/profiles")["profiles"])
        self._post("/profiles/p1/use")
        self.assertEqual(self._get("/profiles")["current"], "p1")
        overview = self._get("/overview")
        self.assertEqual(overview["home"], str(self.home / "profiles" / "p1"))
        self._post("/config/set", {"key": "model", "value": "profile-model"})
        self.assertEqual(self._get("/config")["model"], "profile-model")
        self._post("/profiles/default/use")
        self.assertEqual(self._get("/profiles")["current"], "default")
        self.assertNotIn("model", self._get("/config"))

    def test_config_get_set_unset(self):
        self._post("/config/set", {"key": "theme.name", "value": "dark"})
        self.assertEqual(self._get("/config")["theme"]["name"], "dark")
        self._post("/config/unset", {"key": "theme.name"})
        self.assertNotIn("theme", self._get("/config"))

    def test_gateway_status_and_pair_approve(self):
        status = self._get("/gateway")
        self.assertIn("adapters", status)
        self.assertIn("routes", status)
        from fish_harness.im import PairingStore
        store = PairingStore(self.home)
        code = store.generate_code("telegram", "u1")
        self._post("/gateway/pair-approve", {"platform": "telegram", "code": code})
        self.assertTrue(store.is_approved("telegram", "u1"))
        self._req("POST", "/gateway/pair-approve",
                  {"platform": "telegram", "code": "000000"}, expect=400)
        pairs = self._get("/gateway/pairs?platform=telegram")
        self.assertIn("telegram", pairs)

    def test_chat_with_workspace_sets_workspace(self):
        ws = self._post("/workspaces", {"name": "proj", "path": str(self.project)})
        result = self._post("/chat", {"text": "in workspace", "workspace": ws["slug"]})
        row = self._get(f"/sessions/{result['session_id']}")["session"]
        self.assertEqual(row["workspace_id"], ws["slug"])

    def test_errors_404_and_400(self):
        self._get("/sessions/nope", expect=404)
        self._get("/agents/ghost", expect=404)
        self._get("/plugins/nope", expect=404)
        self._get("/unknown/route", expect=404)
        self._req("POST", "/agents", {"name": "Bad Name!"}, expect=400)
        self._req("POST", "/skills/install", {"source": "/nonexistent/path"}, expect=400)


if __name__ == "__main__":
    unittest.main()
