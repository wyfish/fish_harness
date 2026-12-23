"""T27 (r7): model list import merging, provider model sync, model CRUD and
model switching API coverage.
"""
from __future__ import annotations

import http.server
import json
import pathlib
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))


def _load(module, *names):
    import importlib
    mod = importlib.import_module(f"fish_harness.{module}")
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
  default: deepseek-chat
  provider: deepseek
providers:
  deepseek:
    name: DeepSeek
    base_url: https://api.deepseek.com/v1
    key_env: DEEPSEEK_API_KEY
    default_model: deepseek-chat
    models: {'deepseek-chat': {}}
  customx:
    base_url: http://127.0.0.1:9/v1
    key_env: CX_KEY
    default_model: cx-one
    models: {'cx-one': {}}
"""


class _ModelsHandler(http.server.BaseHTTPRequestHandler):
    payload = {"data": [{"id": "remote-a"}, {"id": "remote-b"}, {"id": "cx-one"}]}

    def do_GET(self):
        if self.path.endswith("/models"):
            body = json.dumps(self.payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass


class ModelImportMergeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        self.hermes = root / "hermes"
        self.hermes.mkdir()
        (self.hermes / "config.yaml").write_text(HERMES_CONFIG, encoding="utf-8")
        (self.hermes / ".env").write_text("DEEPSEEK_API_KEY=ds-secret\nCX_KEY=cx-secret\n", encoding="utf-8")
        self.home = root / "fish_home"
        self.home.mkdir()

    def test_import_merges_catalog_models_for_known_provider(self):
        import_hermes = _load("hermes_import", "import_hermes")
        summary = import_hermes(self.hermes, self.home)
        self.assertIn("deepseek", summary["providers_imported"])
        self.assertGreater(summary.get("models_imported", 0), 1)
        self.assertNotIn("ds-secret", json.dumps(summary))
        config = json.loads((self.home / "config.json").read_text())
        deepseek = config["providers"]["deepseek"]
        models = deepseek["models"]
        self.assertGreater(len(models), 1)
        self.assertEqual(len(models), len(set(models)))
        self.assertIn("deepseek-chat", models)
        self.assertIn("deepseek-v4-flash", models)
        self.assertEqual(deepseek["default_model"], "deepseek-chat")
        customx = config["providers"]["customx"]
        self.assertEqual(customx["models"], ["cx-one"])

    def test_fetch_provider_models_and_sync_endpoint(self):
        from fish_harness import webui

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _ModelsHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        port = server.server_address[1]

        import_hermes = _load("hermes_import", "import_hermes")
        import_hermes(self.hermes, self.home)
        cfg_path = self.home / "config.json"
        cfg = json.loads(cfg_path.read_text())
        cfg["providers"]["customx"]["base_url"] = f"http://127.0.0.1:{port}/v1"
        cfg_path.write_text(json.dumps(cfg))

        fetch_provider_models = _load("models", "fetch_provider_models")
        result = fetch_provider_models(self.home, "customx")
        self.assertTrue(result["ok"], result)
        self.assertIn("remote-a", result["models"])
        self.assertIn("remote-a", result["added"])
        self.assertNotIn("cx-one", result["added"])
        self.assertIn("remote-b", result["models"])
        # reset provider models so the API sync below has models to add again
        cfg2 = json.loads(cfg_path.read_text())
        cfg2["providers"]["customx"]["models"] = ["cx-one"]
        cfg_path.write_text(json.dumps(cfg2))

        console = webui.ConsoleServer(self.home, self.home, config={"provider": "echo", "model": "echo"})
        port2 = console.start("127.0.0.1", 0)
        self.addCleanup(console.stop)
        req = urllib_request("POST", f"http://127.0.0.1:{port2}/api/v1/providers/customx/sync-models", {})
        self.assertEqual(req[0], 200, req[1])
        body = req[1]
        self.assertTrue(body["ok"], body)
        self.assertIn("remote-b", body["added"])
        self.assertIn("remote-b", body["models"])


def urllib_request(method, url, payload=None):
    import urllib.error
    import urllib.request

    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, json.loads(response.read().decode() or "null")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or "{}")


class ModelCrudApiTests(unittest.TestCase):
    def setUp(self):
        from fish_harness import webui

        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        self.home = root / "home"
        self.home.mkdir()
        self.project = root / "project"
        self.project.mkdir()
        (self.home / "config.json").write_text(json.dumps({
            "model": "m-one", "provider": "custom:p1",
            "providers": {"p1": {"base_url": "http://127.0.0.1:9/v1", "key_env": "P1_KEY",
                                 "default_model": "m-one", "models": ["m-one", "m-two"],
                                 "api_mode": "chat_completions"}},
        }))
        self.console = webui.ConsoleServer(self.home, self.project,
                                           config={"provider": "echo", "model": "echo"})
        self.port = self.console.start("127.0.0.1", 0)

    def tearDown(self):
        self.console.stop()

    def req(self, method, path, payload=None):
        return urllib_request(method, f"http://127.0.0.1:{self.port}/api/v1{path}", payload)

    def _config(self):
        return json.loads((self.home / "config.json").read_text())

    def test_add_rename_delete_models_and_default_fallback(self):
        status, body = self.req("POST", "/providers/p1/models", {"model": "m-three"})
        self.assertEqual(status, 200, body)
        self.assertIn("m-three", body["entry"]["models"])
        status, body = self.req("POST", "/providers/p1/models", {"model": "m-three"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["entry"]["models"].count("m-three"), 1)

        # rename default_model m-one -> m-new, with context window override
        status, body = self.req("PUT", "/providers/p1/models/m-one",
                                {"model": "m-new", "context_window": 64000})
        self.assertEqual(status, 200, body)
        entry = body["entry"]
        self.assertIn("m-new", entry["models"])
        self.assertNotIn("m-one", entry["models"])
        self.assertEqual(entry["default_model"], "m-new")
        config = self._config()
        self.assertEqual(config["model_context_windows"]["m-new"], 64000)
        self.assertEqual(config["model"], "m-new")

        from fish_harness.context import resolve_context_window
        self.assertEqual(resolve_context_window({"model": "m-new",
                                                 "model_context_windows": config["model_context_windows"]}), 64000)

        status, body = self.req("DELETE", "/providers/p1/models/m-new")
        self.assertEqual(status, 200, body)
        self.assertNotIn("m-new", body["entry"]["models"])
        self.assertIn(body["entry"]["default_model"], ["m-two", "m-three"])
        config = self._config()
        self.assertNotIn("m-new", config["model_context_windows"])

    def test_set_model_adds_missing_model_to_provider(self):
        status, body = self.req("POST", "/models/set", {"model": "m-missing", "provider": "custom:p1"})
        self.assertEqual(status, 200, body)
        self.assertTrue(body.get("added_model"))
        config = self._config()
        self.assertIn("m-missing", config["providers"]["p1"]["models"])
        self.assertEqual(config["model"], "m-missing")

        status, body = self.req("POST", "/models/set", {"model": "m-missing", "provider": "custom:p1"})
        self.assertEqual(status, 200, body)
        self.assertFalse(body.get("added_model"))

    def test_bulk_add_models_skips_duplicates(self):
        status, body = self.req("POST", "/providers/p1/models",
                                {"models": ["m-one", "m-two", "m-new-a", "m-new-b", "m-new-a"]})
        self.assertEqual(status, 200, body)
        self.assertEqual(body.get("added"), ["m-new-a", "m-new-b"])
        self.assertEqual(body["entry"]["models"].count("m-new-a"), 1)
        self.assertIn("m-new-b", body["entry"]["models"])

    def test_models_endpoint_metadata(self):
        status, body = self.req("GET", "/models")
        self.assertEqual(status, 200, body)
        options = body["models_by_provider"]["p1"]
        ids = {item["id"]: item for item in options}
        self.assertIn("m-one", ids)
        self.assertTrue(ids["m-one"].get("configured"))
        self.assertEqual(ids["m-one"].get("source"), "configured")
        for key in ("name", "context", "output", "reasoning"):
            self.assertIn(key, ids["m-one"])

    def test_missing_provider_or_model_errors(self):
        status, body = self.req("POST", "/providers/nope/models", {"model": "x"})
        self.assertEqual(status, 404, body)
        status, body = self.req("DELETE", "/providers/p1/models/nope")
        self.assertEqual(status, 404, body)


if __name__ == "__main__":
    unittest.main()
