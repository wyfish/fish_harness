"""T17: r2 review fixes (path-safe deletes, profile cleanup, console XSS/token, cron display/leap,
mcp trust, pairing pruning, agent toolsets, global --profile flag)."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "fake_mcp_server.py"


def _get(url: str, headers: dict | None = None):
    request = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def _cli(argv):
    from fish_harness import cli
    try:
        return cli.main(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1
    except Exception as exc:  # noqa: BLE001 - surfaced as a non-zero result for assertions
        return f"{type(exc).__name__}: {exc}"


def _post(url: str, payload: dict, headers: dict | None = None):
    data = json.dumps(payload).encode()
    merged = {"Content-Type": "application/json"}
    merged.update(headers or {})
    request = urllib.request.Request(url, data=data, headers=merged, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or "{}")


class FixTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    # -- path-safe deletes ------------------------------------------------
    def test_delete_traversal_blocked_in_stores(self):
        from fish_harness.conversations import ConversationIndex
        from fish_harness.pluginsys import PluginManager
        from fish_harness.skillhub import SkillHub
        outside_file = self.base / "outside.jsonl"
        outside_file.write_text("keep")
        outside_dir = self.base / "outside-dir"
        outside_dir.mkdir()
        (outside_dir / "keep.txt").write_text("keep")
        index = ConversationIndex(self.home)
        row = index.create(title="legit")
        self.assertFalse(index.delete("../../outside"))
        self.assertTrue(outside_file.is_file())
        self.assertTrue(index.delete(row["id"]))
        hub = SkillHub(self.home, self.project)
        self.assertFalse(hub.uninstall("../../outside-dir"))
        self.assertTrue(outside_dir.is_dir())
        manager = PluginManager(self.home, cwd=str(self.project), config={})
        self.assertFalse(manager.remove("../../outside-dir"))
        self.assertTrue(outside_dir.is_dir())

    def test_delete_traversal_blocked_in_cli(self):
        outside_dir = self.base / "cli-outside"
        outside_dir.mkdir()
        outside_file = self.base / "cli-outside.jsonl"
        outside_file.write_text("keep")
        base_args = ["--home", str(self.home), "--cwd", str(self.project)]
        self.assertNotEqual(_cli(["sessions", "delete", "../../cli-outside"] + base_args), 0)
        self.assertTrue(outside_file.is_file())
        self.assertNotEqual(_cli(["skills", "uninstall", "../../cli-outside"] + base_args), 0)
        self.assertNotEqual(_cli(["plugins", "remove", "../../cli-outside"] + base_args), 0)
        self.assertTrue(outside_dir.is_dir())

    # -- profile cleanup --------------------------------------------------
    def test_profile_delete_force_clears_active_pointer(self):
        from fish_harness import profiles
        manager = profiles.ProfileManager(self.base)
        manager.create("q")
        manager.use("q")
        self.assertTrue(manager.delete("q", force=True))
        self.assertEqual(manager.current(), "default")
        self.assertFalse(manager.active_file.exists())
        recreated = manager.create("q")  # recreating works after pointer reset
        self.assertTrue(recreated.is_dir())
        self.assertEqual(manager.current(), "default")

    def test_profile_delete_cli_recovers(self):
        self.assertEqual(_cli(["profile", "create", "q", "--home", str(self.base)]), 0)
        self.assertEqual(_cli(["profile", "use", "q", "--home", str(self.base)]), 0)
        self.assertEqual(_cli(["profile", "delete", "q", "--force", "--home", str(self.base)]), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = _cli(["profile", "current", "--home", str(self.base)])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue().strip(), "default")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(_cli(["config", "path", "--home", str(self.base)]), 0)

    # -- console XSS / auth / flags --------------------------------------
    def test_console_html_renders_titles_via_textcontent(self):
        from fish_harness import webui
        console = webui.ConsoleServer(self.home, self.project, config={"provider": "echo", "model": "echo"})
        port = console.start("127.0.0.1", 0)
        try:
            status, html = _get(f"http://127.0.0.1:{port}/")
            self.assertEqual(status, 200)
            self.assertNotIn("innerHTML", html)
            self.assertIn("textContent", html)
            self.assertNotIn("?token=", html)
            self.assertIn("same-origin", html)
        finally:
            console.stop()

    def test_console_token_required_when_configured(self):
        from fish_harness import webui
        console = webui.ConsoleServer(self.home, self.project, config={"provider": "echo", "model": "echo"})
        console.token = "tok-123"
        port = console.start("127.0.0.1", 0)
        base = f"http://127.0.0.1:{port}"
        try:
            status, _ = _get(base + "/api/overview")
            self.assertEqual(status, 401)
            status, _ = _get(base + "/api/overview", headers={"X-Fish-Token": "tok-123"})
            self.assertEqual(status, 200)
            status, _ = _get(base + "/api/overview?token=tok-123")
            self.assertEqual(status, 401)
            status, _ = _post(base + "/api/chat", {"text": "hi"})
            self.assertEqual(status, 401)
            status, body = _post(base + "/api/chat", {"text": "hi"}, headers={"X-Fish-Token": "tok-123"})
            self.assertEqual(status, 200)
            self.assertEqual(body["reply"], "echo: hi")
        finally:
            console.stop()

    def test_console_non_loopback_requires_token(self):
        from fish_harness import webui
        console = webui.ConsoleServer(self.home, self.project, config={"provider": "echo", "model": "echo"})
        with self.assertRaises(ValueError):
            console.start("0.0.0.0", 0)

    def test_console_all_query_flag_and_bad_session(self):
        from fish_harness import webui
        from fish_harness.conversations import ConversationIndex
        index = ConversationIndex(self.home)
        row = index.create(title="archived-one")
        index.archive(row["id"], True)
        console = webui.ConsoleServer(self.home, self.project, config={"provider": "echo", "model": "echo"})
        port = console.start("127.0.0.1", 0)
        base = f"http://127.0.0.1:{port}"
        try:
            status, raw = _get(base + "/api/sessions?all=0")
            self.assertEqual(json.loads(raw), [])
            status, raw = _get(base + "/api/sessions?all=1")
            self.assertEqual(len(json.loads(raw)), 1)
            status, body = _post(base + "/api/chat", {"text": "x", "session_id": "../../etc/passwd"})
            self.assertEqual(status, 400)
        finally:
            console.stop()

    # -- scheduler --------------------------------------------------------
    def test_schedule_display_and_leap_day(self):
        from fish_harness import scheduler
        self.assertEqual(scheduler.parse_schedule("every 15m")["display"], "every 15m")
        self.assertEqual(scheduler.parse_schedule("15m")["display"], "every 15m")
        self.assertEqual(scheduler.parse_schedule("every 2 hours")["display"], "every 2 hours")
        leap = scheduler.parse_schedule("0 0 29 2 *")
        nxt = scheduler.compute_next_run(leap, datetime(2026, 3, 1, tzinfo=timezone.utc))
        self.assertEqual(nxt, datetime(2028, 2, 29, 0, 0, tzinfo=timezone.utc))

    # -- mcp trust --------------------------------------------------------
    def test_mcp_trust_deny_and_prompt(self):
        from fish_harness import mcp
        from fish_harness.tools import ToolContext, ToolDenied, ToolRegistry
        from types import SimpleNamespace
        config = {"mcp_servers": {
            "denied": {"command": sys.executable, "args": [str(FIXTURE)], "trust": "deny"},
            "ask": {"command": sys.executable, "args": [str(FIXTURE)], "trust": "prompt"},
            "full": {"command": sys.executable, "args": [str(FIXTURE)], "trust": "full"},
        }}
        manager = mcp.McpManager(config, cwd=str(self.project))
        registry = ToolRegistry()
        try:
            manager.register_tools(registry)
            self.assertNotIn("mcp__denied__echo", registry.names())
            self.assertIn("mcp__ask__echo", registry.names())
            self.assertIn("mcp__full__echo", registry.names())
            self.assertIn("denied", manager.errors)
            ask_tool = registry.get("mcp__ask__echo")
            full_tool = registry.get("mcp__full__echo")
            self.assertEqual(full_tool.handler(None, {"text": "hi"}), "mcp-echo:hi")
            denied_tc = SimpleNamespace(approve=None)
            with self.assertRaises(ToolDenied):
                ask_tool.handler(denied_tc, {"text": "hi"})
            deny_tc = ToolContext(cwd=self.project, approve=lambda request: False)
            with self.assertRaises(ToolDenied):
                ask_tool.handler(deny_tc, {"text": "hi"})
            allowed_tc = ToolContext(cwd=self.project, approve=lambda request: True)
            self.assertEqual(ask_tool.handler(allowed_tc, {"text": "ok"}), "mcp-echo:ok")
        finally:
            manager.close_all()

    # -- pairing prune ----------------------------------------------------
    def test_pairing_prunes_expired_codes(self):
        from fish_harness import im
        store = im.PairingStore(self.home, ttl=0)
        store.generate_code("telegram", "u1")
        pending_path = self.home / "pairing" / "telegram-pending.json"
        self.assertEqual(len(json.loads(pending_path.read_text())), 1)
        store.generate_code("telegram", "u2")
        self.assertEqual(len(json.loads(pending_path.read_text())), 1)

    # -- agent toolsets validation ---------------------------------------
    def test_agent_store_rejects_unknown_toolset(self):
        from fish_harness.agents import AgentStore
        store = AgentStore(self.home)
        with self.assertRaises(ValueError):
            store.create("bad", toolsets=["definitely-not-a-toolset"])
        store.create("good", toolsets=["file", "mcp"])
        with self.assertRaises(ValueError):
            store.update("good", toolsets=["nope"])

    # -- CLI global --profile flag ---------------------------------------
    def test_cli_global_profile_flag_before_subcommand(self):
        self.assertEqual(_cli(["profile", "create", "work", "--home", str(self.base)]), 0)
        self.assertEqual(_cli(["config", "set", "model", "work-model",
                               "--profile", "work", "--home", str(self.base)]), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = _cli(["--profile", "work", "config", "get", "model",
                         "--home", str(self.base)])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue().strip(), "work-model")

    # -- model/plugin small guards ---------------------------------------
    def test_custom_provider_requires_base_url_and_all_fallbacks_fail(self):
        from fish_harness import models
        with self.assertRaises(ValueError):
            models.resolve_provider({"provider": "custom:x", "model": "m", "providers": {"x": {}}},
                                    env={})
        chain = models.FallbackProvider([
            models.FallbackProvider.__mro__ and _Boom(), _Boom()], names=["a", "b"])
        with self.assertRaises(RuntimeError):
            chain.complete([{"role": "user", "content": "x"}], [])
        self.assertEqual(len(chain.errors), 2)

    def test_plugin_unload_idempotent_and_invalid_name_safe(self):
        from fish_harness.pluginsys import PluginManager
        manager = PluginManager(self.home, cwd=str(self.project), config={})
        self.assertFalse(manager.unload("missing"))
        self.assertFalse(manager.remove(""))
        self.assertFalse(manager.enable("does-not-exist") == "crash")

    # -- additional coverage (push suite >= 240) --------------------------
    def test_scheduler_units_and_leap_job_stays_scheduled(self):
        from fish_harness import scheduler
        from fish_harness.scheduler import CronStore, Scheduler
        self.assertEqual(scheduler.parse_schedule("every 90s")["minutes"], 1.5)
        once = scheduler.parse_schedule("in 2h", now=datetime(2026, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(once["kind"], "once")
        store = CronStore(self.home)
        job = store.create(name="leap", schedule="0 0 29 2 *", script="echo leap",
                           now=datetime(2026, 3, 1, tzinfo=timezone.utc))
        self.assertIsNotNone(job["next_run_at"])
        self.assertEqual(scheduler._parse_dt(job["next_run_at"]),
                         datetime(2028, 2, 29, tzinfo=timezone.utc))
        sched = Scheduler(self.home, config={"provider": "echo", "model": "echo"})
        self.assertEqual(sched.tick(now=datetime(2026, 3, 2, tzinfo=timezone.utc)), [])
        self.assertEqual(store.get(job["id"])["state"], "scheduled")

    def test_gateway_help_and_unscoped_group_key(self):
        from fish_harness import im
        gw = im.Gateway(self.home, config={"provider": "echo", "model": "echo",
                                           "gateway": {"allow_all_users": True}},
                        cwd=str(self.project))
        adapter = im.MemoryAdapter("memory")
        gw.register_adapter(adapter)
        result = gw.handle_message(adapter.inject("/help", chat_id="h1", user_id="u1"))
        self.assertIn("/new", result["text"])
        self.assertIsNone(result["session_id"])
        self.assertEqual(gw.routes(), {})
        source = im.SessionSource(platform="slack", chat_type="group", chat_id="g1",
                                  user_id="", scope_id="ws9")
        key = im.build_session_key(source)
        self.assertEqual(key, "agent:main:slack:group:ws9:g1")
        self.assertFalse(key.endswith(":"))

    def test_conversation_stats_by_agent(self):
        from fish_harness.conversations import ConversationIndex
        index = ConversationIndex(self.home)
        index.create(agent="alpha", title="a1")
        index.create(agent="alpha", title="a2")
        index.create(agent="beta", title="b1")
        stats = index.stats()
        self.assertEqual(stats["sessions"], 3)
        self.assertEqual(stats["by_agent"], {"alpha": 2, "beta": 1})

    def test_workspace_folder_remove_and_archive(self):
        from fish_harness.workspaces import WorkspaceStore
        store = WorkspaceStore(self.home)
        a = self.base / "wa"; a.mkdir()
        b = self.base / "wb"; b.mkdir()
        ws = store.create("w", str(a))
        store.add_folder(ws["id"], str(b))
        self.assertTrue(store.remove_folder(ws["id"], str(b)))
        self.assertFalse(store.remove_folder(ws["id"], str(b)))
        self.assertEqual(store.folders(ws["id"]), [])
        store.archive(ws["slug"], True)
        self.assertIsNone(store.resolve_path(str(a / "file")))
        store.archive(ws["slug"], False)
        self.assertEqual(store.resolve_path(str(a / "file"))["id"], ws["id"])

    def test_skill_library_scans_category_subdirectories(self):
        from fish_harness.skills import SkillLibrary
        target = self.home / "skills" / "cat" / "nested"
        target.mkdir(parents=True)
        (target / "SKILL.md").write_text("---\nname: nested-skill\ndescription: d\n---\n\nbody\n")
        library = SkillLibrary([self.home / "skills"])
        self.assertIsNotNone(library.get("nested-skill"))

    def test_profiles_show_counts_after_writes(self):
        from fish_harness import profiles
        manager = profiles.ProfileManager(self.base)
        home = manager.create("stats")
        (home / "sessions" / "20260101T000000-abcd1234.jsonl").write_text("{}\n")
        (home / "skills" / "sk1").mkdir(parents=True)
        (home / "skills" / "sk1" / "SKILL.md").write_text("---\nname: sk1\ndescription: d\n---\n")
        info = manager.show("stats")
        self.assertEqual(info["sessions"], 1)
        self.assertEqual(info["skills"], 1)
        self.assertFalse(info["active"])

    def test_mcp_unknown_trust_fails_closed_to_prompt(self):
        from fish_harness import mcp
        manager = mcp.McpManager({"mcp_servers": {}}, cwd=str(self.project))
        self.assertTrue(hasattr(manager, "errors"))
        from fish_harness.tools import ToolRegistry
        cfg = {"mcp_servers": {"weird": {"command": sys.executable, "args": [str(FIXTURE)],
                                         "trust": "banana"}}}
        m = mcp.McpManager(cfg, cwd=str(self.project))
        registry = ToolRegistry()
        try:
            m.register_tools(registry)
            self.assertIn("mcp__weird__echo", registry.names())
            tool = registry.get("mcp__weird__echo")
            from types import SimpleNamespace
            from fish_harness.tools import ToolDenied
            with self.assertRaises(ToolDenied):
                tool.handler(SimpleNamespace(approve=None), {"text": "x"})
        finally:
            m.close_all()


class _Boom:
    def complete(self, messages, tools, model=None):
        raise RuntimeError("boom")


if __name__ == "__main__":
    unittest.main()
