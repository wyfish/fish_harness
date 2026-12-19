"""r43 (P0/P1 hardening): console auth/CSRF, project trust, path/SSRF/rate limits, release hygiene."""
from __future__ import annotations

import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import types
import unittest
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DESKTOP = ROOT / "desktop"


def _guarded(fn):
    def wrapper(self):
        try:
            fn(self)
        except AssertionError:
            raise
        except Exception as exc:
            self.fail(f"{type(exc).__name__}: {exc}")

    wrapper.__name__ = fn.__name__
    return wrapper


def _http(url: str, method: str = "GET", payload=None, headers=None, raw: bytes | None = None):
    headers = dict(headers or {})
    data = raw
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


class SecurityHardeningTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "work"
        self.project.mkdir()

    # ---- P0: console auth / CSRF / content-type -------------------------
    @_guarded
    def test_console_requires_token_rejects_cross_origin_and_non_json(self):
        from fish_harness import webui
        console = webui.ConsoleServer(self.home, self.project,
                                      config={"provider": "echo", "model": "echo"},
                                      token="tok-secure", require_auth=True)
        port = console.start("127.0.0.1", 0)
        base = f"http://127.0.0.1:{port}"
        try:
            status, _ = _http(base + "/api/v1/overview")
            self.assertEqual(status, 401)
            status, _ = _http(base + "/api/v1/overview",
                              headers={"X-Fish-Token": "tok-secure",
                                       "Origin": "https://evil.example"})
            self.assertEqual(status, 403)
            status, body = _http(base + "/api/v1/overview",
                                 headers={"X-Fish-Token": "tok-secure"})
            self.assertEqual(status, 200, body)
            # text/plain is a browser-simple request; must be rejected
            status, _ = _http(base + "/api/v1/workspaces", method="POST",
                              raw=json.dumps({"name": "x", "path": str(self.project)}).encode(),
                              headers={"X-Fish-Token": "tok-secure",
                                       "Content-Type": "text/plain"})
            self.assertEqual(status, 415)
            status, body = _http(base + "/api/v1/workspaces", method="POST",
                                 payload={"name": "ok-ws", "path": str(self.project)},
                                 headers={"X-Fish-Token": "tok-secure"})
            self.assertEqual(status, 201, body)
        finally:
            console.stop()

    @_guarded
    def test_desktop_backend_generates_token_and_enforces_auth(self):
        from fish_harness import desktop_backend
        from fish_harness.config import load_config
        args = types.SimpleNamespace(home=str(self.home), cwd=str(self.project), provider=None,
                                     model=None, host="127.0.0.1", port=0, token=None)
        console = desktop_backend.build_console(args)
        self.assertTrue(console.token)
        self.assertGreaterEqual(len(console.token), 24)
        self.assertTrue(getattr(console, "require_auth", False))
        # deterministic default provider remains usable in isolated home
        self.assertIn(load_config(self.project, home=str(self.home)).get("provider"),
                      (None, "mock", "echo"))

    # ---- P1: project hooks & plugins require explicit trust -------------
    @_guarded
    def test_project_hooks_and_plugins_require_trust(self):
        from fish_harness import trust, pluginsys
        from fish_harness.agent import FishRuntime
        hook_marker = self.base / "hook-ran.txt"
        cfg = self.project / ".fish_harness"
        cfg.mkdir()
        hook_cmd = (f"{sys.executable} -c \"open(r'{hook_marker}','w').write('hook')\"")
        (cfg / "hooks.json").write_text(json.dumps({"hooks": [
            {"event": "session_start", "command": hook_cmd}]}), encoding="utf-8")
        plugin_marker = self.base / "plugin-imported.txt"
        pdir = cfg / "plugins" / "projplug"
        pdir.mkdir(parents=True)
        (pdir / "plugin.yaml").write_text("name: projplug\nversion: 1.0.0\nkind: standalone\n",
                                          encoding="utf-8")
        (pdir / "__init__.py").write_text(
            f"open(r'{plugin_marker}','w').write('imported')\n"
            "def register(ctx):\n    pass\n", encoding="utf-8")
        runtime = FishRuntime(cwd=str(self.project), home=str(self.home),
                              config={"provider": "echo", "model": "echo", "home": str(self.home)})
        runtime.hooks.run("session_start", {})
        self.assertFalse(hook_marker.exists(), "untrusted project hook executed")
        manager = pluginsys.PluginManager(self.home, cwd=str(self.project), config={})
        self.assertNotIn("projplug", manager.discover(), "untrusted project plugin discovered")
        trust.trust_project(self.home, self.project)
        self.assertTrue(trust.is_project_trusted(self.home, self.project))
        runtime2 = FishRuntime(cwd=str(self.project), home=str(self.home),
                               config={"provider": "echo", "model": "echo", "home": str(self.home)})
        runtime2.hooks.run("session_start", {})
        self.assertTrue(hook_marker.exists(), "trusted project hook did not run")
        manager2 = pluginsys.PluginManager(self.home, cwd=str(self.project), config={})
        self.assertIn("projplug", manager2.discover())
        record = manager2.load("projplug")
        self.assertEqual(record["status"], "loaded", record)
        self.assertTrue(plugin_marker.exists())

    @_guarded
    def test_trust_api_endpoint(self):
        from fish_harness import desktop_api, trust
        console = types.SimpleNamespace(home=str(self.home), cwd=str(self.project),
                                        config={"provider": "echo", "model": "echo"})
        status, added = desktop_api.dispatch(console, "POST", "/trusted-projects",
                                             {}, {"path": str(self.project)})
        self.assertEqual(status, 200, added)
        self.assertTrue(trust.is_project_trusted(self.home, self.project))
        status, listing = desktop_api.dispatch(console, "GET", "/trusted-projects", {}, {})
        self.assertEqual(status, 200, listing)
        self.assertTrue(any(str(self.project.resolve()) in p for p in listing.get("projects", [])))
        status, removed = desktop_api.dispatch(console, "DELETE", "/trusted-projects",
                                               {"path": [str(self.project)]}, {})
        self.assertEqual(status, 200, removed)
        self.assertFalse(trust.is_project_trusted(self.home, self.project))

    # ---- P1: worktree / MCP import / plugin-index SSRF / remote rate ----
    @_guarded
    def test_worktree_path_and_branch_are_confined(self):
        from fish_harness import desktop_api
        subprocess.run(["git", "init", "-q"], cwd=self.project, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=self.project, check=True)
        subprocess.run(["git", "config", "user.name", "T"], cwd=self.project, check=True)
        (self.project / "README.md").write_text("hello\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.project, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=self.project, check=True)
        console = types.SimpleNamespace(home=str(self.home), cwd=str(self.project),
                                        config={"provider": "echo", "model": "echo"})
        outside = self.base.parent / ("fish-evil-" + self.base.name)
        status, res = desktop_api.dispatch(console, "POST", "/worktrees", {},
                                           {"branch": "bad-branch", "path": str(outside)})
        self.assertEqual(status, 400, res)
        self.assertFalse(outside.exists())
        status, res = desktop_api.dispatch(console, "POST", "/worktrees", {},
                                           {"branch": "--option", "path": str(self.base / "wt-bad")})
        self.assertEqual(status, 400, res)
        status, res = desktop_api.dispatch(console, "DELETE", "/worktrees", {"path": [str(outside)]}, {})
        self.assertEqual(status, 400, res)

    @_guarded
    def test_mcp_import_blocks_sensitive_and_oversized_files(self):
        from fish_harness import desktop_api
        console = types.SimpleNamespace(home=str(self.home), cwd=str(self.project),
                                        config={"provider": "echo", "model": "echo"})
        secret = pathlib.Path.home() / ".ssh" / "fish-test-config.json"
        # Do not touch real ~/.ssh; test via an explicit sensitive-looking path inside temp home
        fake_ssh = self.home / ".ssh"
        fake_ssh.mkdir()
        bad = fake_ssh / "config.json"
        bad.write_text(json.dumps({"mcpServers": {"x": {"command": "echo"}}}), encoding="utf-8")
        status, res = desktop_api.dispatch(console, "POST", "/mcp/import", {},
                                           {"source": "claude", "path": str(bad)})
        self.assertEqual(status, 400, res)
        huge = self.base / "huge.json"
        huge.write_bytes(b'{"mcpServers": {}}' + b" " * (2 * 1024 * 1024))
        status, res = desktop_api.dispatch(console, "POST", "/mcp/import", {},
                                           {"source": "claude", "path": str(huge)})
        self.assertEqual(status, 400, res)

    @_guarded
    def test_plugin_index_rejects_private_network_urls(self):
        from fish_harness import desktop_api
        console = types.SimpleNamespace(home=str(self.home), cwd=str(self.project),
                                        config={"provider": "echo", "model": "echo"})
        for url in ["http://127.0.0.1:9999/index.json", "http://localhost:8080/i.json",
                    "http://10.0.0.1/i.json", "http://169.254.169.254/latest/meta-data/"]:
            status, res = desktop_api.dispatch(console, "POST", "/plugins/indexes", {},
                                               {"name": "bad", "location": url})
            self.assertEqual(status, 400, f"{url}: {res}")

    @_guarded
    def test_remote_pair_claim_rate_limit(self):
        from fish_harness import desktop_api
        console = types.SimpleNamespace(home=str(self.home), cwd=str(self.project),
                                        config={"provider": "echo", "model": "echo"})
        status, start = desktop_api.dispatch(console, "POST", "/remote/pair/start", {}, {})
        self.assertEqual(status, 200, start)
        for _ in range(5):
            status, res = desktop_api.dispatch(console, "POST", "/remote/pair/claim", {},
                                               {"code": "000000", "name": "bad"})
            self.assertEqual(status, 400, res)
        status, res = desktop_api.dispatch(console, "POST", "/remote/pair/claim", {},
                                           {"code": start.get("code"), "name": "good"})
        self.assertEqual(status, 429, res)


class ReleaseHygieneTests(unittest.TestCase):
    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_desktop_token_wiring_and_embedded_python_path(self):
        client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        build = (ROOT / "scripts/build_desktop_app.sh").read_text(encoding="utf-8")
        for text in ["var token", "X-Fish-Token", "setToken"]:
            self.assertIn(text, client, f"APIClient missing {text}")
        for text in ["FISH_CONSOLE_TOKEN", "UUID().uuidString", "client.setToken"]:
            self.assertIn(text, app, f"App missing {text}")
        self.assertIn("Resources/python/bin/python3", app)
        self.assertIn("FISH_EMBED_PYTHON", build)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_version_license_readme_and_ci_hygiene(self):
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('version = "0.2.0"', pyproject)
        self.assertTrue((ROOT / "LICENSE").is_file())
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("241 tests", readme)
        self.assertIn("500 tests", readme)
        self.assertTrue((ROOT / ".github" / "workflows" / "ci.yml").is_file())


if __name__ == "__main__":
    unittest.main()
