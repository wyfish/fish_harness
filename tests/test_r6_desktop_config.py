"""T25 (r6): Hermes catalog import, Hermes config import, provider keys/tests,
config schema and desktop API coverage.
"""
from __future__ import annotations

import contextlib
import http.server
import io
import json
import os
import pathlib
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))


def _load(module, *names):
    import importlib
    try:
        mod = importlib.import_module(f"fish_harness.{module}")
    except ImportError as exc:
        raise AssertionError(f"fish_harness.{module} missing: {exc}")
    if not names:
        return mod
    values = []
    for name in names:
        if not hasattr(mod, name):
            raise AssertionError(f"fish_harness.{module}.{name} missing")
        values.append(getattr(mod, name))
    return values[0] if len(names) == 1 else tuple(values)


HERMES_CONFIG = """\
model:
  default: m-b
  provider: custom:myprov
  api_mode: chat_completions
providers:
  myprov:
    name: My Provider
    base_url: http://127.0.0.1:9/v1
    key_env: MYPROV_API_KEY
    model: m-a
    models: {'m-a': {}, 'm-b': {}}
    default_model: m-b
  azurex:
    api: http://127.0.0.1:9/azure/v1
    key_env: AZX_KEY
    transport: chat_completions
    default_model: k1
    models: {'k1': {}}
fallback_providers:
  - provider: azurex
    model: k1
"""

HERMES_ENV = "MYPROV_API_KEY=secret123\nAZX_KEY=azsecret\nUNRELATED=keep-out\n"


class HermesCatalogTests(unittest.TestCase):
    def test_bundled_catalog_providers_and_models(self):
        hermes_catalog = _load("hermes_catalog")
        catalog = hermes_catalog.load_catalog()
        counts = catalog.get("counts") or {}
        self.assertGreater(counts.get("providers", 0), 300)
        self.assertGreater(counts.get("models", 0), 5000)
        deepseek = hermes_catalog.get_provider("deepseek")
        self.assertIsNotNone(deepseek)
        self.assertIn("deepseek", (deepseek.get("api") or "").lower())
        self.assertIn("DEEPSEEK_API_KEY", deepseek.get("env") or [])
        anthropic = hermes_catalog.get_provider("anthropic")
        self.assertEqual(anthropic.get("transport"), "anthropic_messages")
        nous = hermes_catalog.get_provider("nous")
        self.assertEqual(nous.get("auth_type"), "oauth_device_code")
        models = hermes_catalog.provider_models("deepseek")
        self.assertTrue(models)
        self.assertTrue(any(m.get("id") and isinstance(m.get("context"), int) for m in models))
        hits = hermes_catalog.search_catalog("deepseek")
        self.assertTrue(any(p["id"] == "deepseek" for p in hits["providers"]))
        self.assertTrue(hits["models"])
        filtered = hermes_catalog.search_catalog("claude", provider="anthropic", limit=10)
        self.assertTrue(all(m["provider"] == "anthropic" for m in filtered["models"]))
        self.assertLessEqual(len(filtered["models"]), 10)


class HermesImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.hermes_dir = self.root / "hermes"
        self.hermes_dir.mkdir()
        (self.hermes_dir / "config.yaml").write_text(HERMES_CONFIG, encoding="utf-8")
        (self.hermes_dir / ".env").write_text(HERMES_ENV, encoding="utf-8")
        self.home = self.root / "fish_home"
        self.home.mkdir()
        self.project = self.root / "project"
        self.project.mkdir()

    def test_import_hermes_config_providers_model_and_keys(self):
        import_hermes = _load("hermes_import", "import_hermes")
        summary = import_hermes(self.hermes_dir, self.home)
        self.assertIn("myprov", summary["providers_imported"])
        self.assertIn("azurex", summary["providers_imported"])
        self.assertIn("MYPROV_API_KEY", summary["keys_imported"])
        self.assertIn("AZX_KEY", summary["keys_imported"])
        blob = json.dumps(summary, ensure_ascii=False)
        self.assertNotIn("secret123", blob)
        self.assertNotIn("azsecret", blob)
        config = json.loads((self.home / "config.json").read_text())
        self.assertEqual(config["model"], "m-b")
        self.assertEqual(config["provider"], "myprov")
        myprov = config["providers"]["myprov"]
        self.assertEqual(myprov["base_url"], "http://127.0.0.1:9/v1")
        self.assertEqual(myprov["key_env"], "MYPROV_API_KEY")
        self.assertEqual(myprov["default_model"], "m-b")
        self.assertEqual(sorted(myprov["models"]), ["m-a", "m-b"])
        self.assertEqual(myprov["name"], "My Provider")
        azurex = config["providers"]["azurex"]
        self.assertEqual(azurex["base_url"], "http://127.0.0.1:9/azure/v1")
        self.assertEqual(azurex["api_mode"], "chat_completions")
        self.assertEqual(config["fallback_providers"][0]["provider"], "azurex")
        env_path = self.home / ".env"
        self.assertTrue(env_path.is_file())
        if os.name != "nt":
            self.assertEqual(env_path.stat().st_mode & 0o777, 0o600)
        env_text = env_path.read_text()
        self.assertIn("MYPROV_API_KEY=secret123", env_text)
        self.assertNotIn("UNRELATED", env_text)

        again = import_hermes(self.hermes_dir, self.home)
        self.assertEqual(again["providers_count"], summary["providers_count"])
        self.assertEqual(again["keys_imported"], [])
        self.assertIn("MYPROV_API_KEY", again["keys_existing"])
        config2 = json.loads((self.home / "config.json").read_text())
        self.assertEqual(sorted(config2["providers"]["myprov"]["models"]), ["m-a", "m-b"])

    def test_import_hermes_cli_json(self):
        from fish_harness import cli

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                rc = cli.main(["import-hermes", "--from", str(self.hermes_dir), "--home", str(self.home),
                               "--cwd", str(self.project), "--json"])
            except SystemExit as exc:
                raise AssertionError(f"cli exited early: {exc}")
        self.assertEqual(rc, 0, out.getvalue())
        payload = json.loads(out.getvalue())
        self.assertIn("myprov", payload["providers_imported"])
        self.assertNotIn("secret123", out.getvalue())


class ProviderKeyAndResolverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.project = self.root / "project"
        self.project.mkdir()

    def test_dotenv_keys_resolve_and_set(self):
        set_dotenv_value = _load("settings", "set_dotenv_value")
        resolve_provider, provider_key_status = _load("models", "resolve_provider", "provider_key_status")
        set_dotenv_value(self.home, "MYPROV_API_KEY", "first-secret")
        if os.name != "nt":
            self.assertEqual((self.home / ".env").stat().st_mode & 0o777, 0o600)
        config = {"home": str(self.home), "provider": "myprov", "model": "m1",
                  "providers": {"myprov": {"base_url": "http://127.0.0.1:9/v1",
                                           "key_env": "MYPROV_API_KEY"}}}
        spec = resolve_provider(config, env={})
        self.assertEqual(spec.api_key, "first-secret")
        set_dotenv_value(self.home, "MYPROV_API_KEY", "second-secret")
        spec = resolve_provider(config, env={})
        self.assertEqual(spec.api_key, "second-secret")
        # process env wins over dotenv
        spec = resolve_provider(config, env={"MYPROV_API_KEY": "env-secret"})
        self.assertEqual(spec.api_key, "env-secret")
        status = provider_key_status(self.home, "myprov", config)
        self.assertTrue(status["configured"])
        self.assertNotIn("second-secret", json.dumps(status))

    def test_test_provider_offline_and_local_http(self):
        test_provider = _load("models", "test_provider")
        set_dotenv_value = _load("settings", "set_dotenv_value")
        set_dotenv_value(self.home, "MYPROV_API_KEY", "k")
        cfg = {"home": str(self.home), "providers": {
            "dead": {"base_url": "http://127.0.0.1:9/v1", "key_env": "MYPROV_API_KEY", "models": ["m1"]}}}

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.endswith("/models"):
                    body = json.dumps({"data": [{"id": "m-a"}, {"id": "m-b"}]}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        port = server.server_address[1]
        cfg["providers"]["live"] = {"base_url": f"http://127.0.0.1:{port}/v1",
                                    "key_env": "MYPROV_API_KEY", "models": ["m-a", "m-b"]}
        dead = test_provider(self.home, "dead", cfg)
        self.assertFalse(dead["ok"])
        self.assertTrue(dead.get("error"))
        live = test_provider(self.home, "live", cfg)
        self.assertTrue(live["ok"], live)
        self.assertIn("m-a", live.get("models") or [])

    def test_update_provider_accepts_dict_models(self):
        add_provider, update_provider, list_models = _load(
            "models", "add_provider", "update_provider", "list_models")
        entry = add_provider(self.home, "p1", base_url="http://127.0.0.1:9/v1",
                             key_env="P1_KEY", models={"a": {}, "b": {}},
                             default_model="a", api_mode="chat_completions")
        self.assertEqual(entry["models"], ["a", "b"])
        entry = update_provider(self.home, "p1", {"default_model": "b", "models": ["b", "c"]})
        self.assertEqual(entry["default_model"], "b")
        self.assertEqual(entry["models"], ["b", "c"])
        listed = list_models({"providers": json.loads((self.home / "config.json").read_text())["providers"]})
        self.assertIn("c", listed)


class DesktopConfigApiTests(unittest.TestCase):
    def setUp(self):
        from fish_harness import webui

        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.project = self.root / "project"
        self.project.mkdir()
        self.hermes_dir = self.root / "hermes"
        self.hermes_dir.mkdir()
        (self.hermes_dir / "config.yaml").write_text(HERMES_CONFIG, encoding="utf-8")
        (self.hermes_dir / ".env").write_text(HERMES_ENV, encoding="utf-8")
        self.console = webui.ConsoleServer(self.home, self.project,
                                           config={"provider": "echo", "model": "echo"})
        self.port = self.console.start("127.0.0.1", 0)

    def tearDown(self):
        self.console.stop()

    def _req(self, method, path, payload=None):
        import urllib.error
        import urllib.request

        data = json.dumps(payload).encode() if payload is not None else None
        headers = {"Content-Type": "application/json"} if data else {}
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/v1{path}", data=data,
                                         headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status, json.loads(response.read().decode() or "null")
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode() or "{}")

    def test_catalog_endpoint(self):
        status, body = self._req("GET", "/catalog?query=deepseek&limit=5")
        self.assertEqual(status, 200, body)
        self.assertTrue(any(p["id"] == "deepseek" for p in body["providers"]))
        self.assertIn("counts", body)
        status, body = self._req("GET", "/catalog?provider=anthropic&query=claude&limit=3")
        self.assertEqual(status, 200, body)
        self.assertTrue(all(m["provider"] == "anthropic" for m in body["models"]))
        self.assertLessEqual(len(body["models"]), 3)

    def test_import_endpoint_provider_key_status_and_key_save(self):
        status, summary = self._req("POST", "/import/hermes", {"source": str(self.hermes_dir)})
        self.assertEqual(status, 200, summary)
        self.assertIn("myprov", summary["providers_imported"])
        self.assertNotIn("secret123", json.dumps(summary))

        status, body = self._req("GET", "/providers")
        self.assertEqual(status, 200, body)
        myprov = body["providers"]["myprov"]
        self.assertTrue(myprov["key_status"]["configured"])
        self.assertEqual(myprov["key_status"]["source"], "dotenv")
        self.assertEqual(myprov["transport"], "chat_completions")

        status, body = self._req("POST", "/providers/myprov/key", {"value": "desk-secret-2"})
        self.assertEqual(status, 200, body)
        self.assertNotIn("desk-secret-2", json.dumps(body))
        env_text = (self.home / ".env").read_text()
        self.assertIn("MYPROV_API_KEY=desk-secret-2", env_text)

        status, body = self._req("POST", "/providers/myprov/test")
        self.assertEqual(status, 200, body)
        self.assertFalse(body["ok"])
        self.assertTrue(body.get("error"))

        status, body = self._req("PUT", "/providers/myprov",
                                 {"default_model": "m-a", "models": ["m-a", "m-c"],
                                  "api_mode": "chat_completions"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["entry"]["default_model"], "m-a")
        self.assertIn("m-c", body["entry"]["models"])

    def test_provider_add_accepts_comma_models_and_api_mode(self):
        status, body = self._req("POST", "/providers", {
            "name": "custom2", "base_url": "http://127.0.0.1:9/v1", "key_env": "C2_KEY",
            "models": "x1,x2", "api_mode": "chat_completions", "default_model": "x1"})
        self.assertTrue(status in (200, 201), body)
        status, body = self._req("GET", "/providers")
        self.assertEqual(body["providers"]["custom2"]["models"], ["x1", "x2"])

    def test_config_schema_endpoint_and_raw_config_compat(self):
        status, raw = self._req("GET", "/config")
        self.assertEqual(status, 200)
        self.assertNotIn("groups", raw)
        status, schema = self._req("GET", "/config/schema")
        self.assertEqual(status, 200, schema)
        self.assertTrue(schema["groups"])
        fields = {}
        for group in schema["groups"]:
            self.assertIn("title", group)
            for field in group["fields"]:
                fields[field["key"]] = field
                for key in ("key", "label", "description", "type", "default", "value", "modified"):
                    self.assertIn(key, field, field)
        self.assertEqual(fields["context_window"]["type"], "number")
        self.assertEqual(fields["permission_mode"]["type"], "select")
        self.assertIn("workspace-write", fields["permission_mode"]["options"])
        self.assertEqual(fields["include_git_status"]["type"], "bool")
        self.assertIn("effective", schema)
        self.assertIsInstance(schema["effective"]["context_window"], int)

        status, body = self._req("POST", "/config/set", {"key": "context_window", "value": 64000})
        self.assertEqual(status, 200, body)
        status, schema = self._req("GET", "/config/schema")
        fields = {f["key"]: f for g in schema["groups"] for f in g["fields"]}
        self.assertEqual(fields["context_window"]["value"], 64000)
        self.assertTrue(fields["context_window"]["modified"])
        self._req("POST", "/config/unset", {"key": "context_window"})
        status, schema = self._req("GET", "/config/schema")
        fields = {f["key"]: f for g in schema["groups"] for f in g["fields"]}
        self.assertFalse(fields["context_window"]["modified"])

    def test_models_endpoint_reports_context_window(self):
        status, body = self._req("GET", "/models")
        self.assertEqual(status, 200, body)
        self.assertIn("active_context_window", body)
        self.assertIsInstance(body["active_context_window"], int)
        self.assertIn("providers", body)
        self.assertIn("list", body)


if __name__ == "__main__":
    unittest.main()
