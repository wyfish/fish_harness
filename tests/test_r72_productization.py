"""r72: productization — desktop context UI/API, live eval harness, multimodal offload."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def _msg(role, content, **kwargs):
    from fish_harness.types import Message
    return Message(role=role, content=content, **kwargs)


class ImageOffloadIntegrationTests(unittest.TestCase):
    def test_prepare_messages_text_only_and_vision_budget(self):
        import fish_harness.context_images as ci
        prepare_messages_for_provider = getattr(ci, "prepare_messages_for_provider", None)
        self.assertIsNotNone(prepare_messages_for_provider,
                             "provider-aware image offload helper missing")

        class TextOnly:
            supports_images = False
            max_images = 0

        class Vision:
            supports_images = True
            max_images = 1

        messages = [
            {"role": "user", "content": [
                {"type": "text", "text": "imgs"},
                {"type": "image", "path": "/tmp/old.png"},
                {"type": "image", "path": "/tmp/new.png"}]},
        ]
        out, report = prepare_messages_for_provider(messages, TextOnly(), {})
        self.assertEqual(report["offloaded"], 2)
        self.assertEqual(report["reason"], "text_only_provider")
        self.assertFalse([b for b in out[0]["content"] if b.get("type") == "image"])

        out2, report2 = prepare_messages_for_provider(messages, Vision(), {})
        self.assertEqual(report2["offloaded"], 1)
        self.assertEqual(report2["reason"], "image_budget")
        remaining = [b for b in out2[0]["content"] if b.get("type") == "image"]
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0]["path"], "/tmp/new.png")
        self.assertFalse([b for b in messages[0]["content"] if b.get("type") == "image"][0].get("offloaded"))

        out3, report3 = prepare_messages_for_provider(messages, Vision(), {"context_image_offload": False})
        self.assertEqual(report3["offloaded"], 0)
        self.assertEqual(len(out3[0]["content"]), 3)

    def test_provider_capability_defaults_and_config(self):
        from fish_harness.providers import OpenAICompatProvider, build_single_provider
        prov = build_single_provider({"provider": "mock"})
        self.assertFalse(getattr(prov, "supports_images", True))
        self.assertEqual(getattr(OpenAICompatProvider, "supports_images"), False)


class DesktopContextApiTests(unittest.TestCase):
    def setUp(self):
        from fish_harness import webui
        from fish_harness.session import SessionStore

        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        base = pathlib.Path(self.tmp.name)
        self.home = base / "home"
        self.project = base / "project"
        self.home.mkdir()
        self.project.mkdir()
        (self.home / "config.json").write_text(
            json.dumps({"provider": "mock", "model": "mock"}), encoding="utf-8")
        self.console = webui.ConsoleServer(self.home, self.project,
                                           config={"provider": "mock", "model": "mock"})
        self.port = self.console.start("127.0.0.1", 0)
        self.addCleanup(self.console.stop)
        store = SessionStore(self.home / "sessions")
        self.log = store.create(cwd=str(self.project), model="mock")
        self.log.append("user_message", text="before checkpoint")
        self.log.append("assistant_message", text="reply", tool_calls=[])
        from fish_harness.context_checkpoint import ContextCheckpointStore
        self.ckpt_store = ContextCheckpointStore(self.home / "context_checkpoints")
        self.ckpt = self.ckpt_store.save(self.log.session_id, self.log.messages(),
                                         reason="manual", tokens_before=10)

    def _req(self, method, path, payload=None):
        import urllib.error
        import urllib.request
        data = json.dumps(payload).encode() if payload is not None else None
        headers = {"Content-Type": "application/json"} if data else {}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/v1{path}",
                                     data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                return response.status, json.loads(response.read().decode() or "null")
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode() or "{}")

    def test_checkpoints_list_and_restore_branch_inline(self):
        status, body = self._req("GET", f"/context/checkpoints?session={self.log.session_id}")
        self.assertEqual(status, 200, body)
        self.assertEqual(body.get("count"), 1)
        self.assertEqual(body["checkpoints"][0]["reason"], "manual")
        status, report = self._req("GET", f"/context?session={self.log.session_id}")
        self.assertEqual(status, 200, report)
        for key in ("metrics", "compaction_timeline", "health", "fact_ledger"):
            self.assertIn(key, report)

        self.log.append("user_message", text="after checkpoint")
        status, restored = self._req("POST", "/context/restore", {
            "session_id": self.log.session_id, "checkpoint": str(self.ckpt), "mode": "branch"})
        self.assertEqual(status, 200, restored)
        self.assertTrue(restored["session_id"])
        self.assertEqual(restored["parent_id"], self.log.session_id)
        self.assertEqual(restored["mode"], "branch")

        # Path traversal / outside root is rejected.
        status, bad = self._req("POST", "/context/restore", {
            "session_id": self.log.session_id, "checkpoint": "/etc/passwd", "mode": "branch"})
        self.assertEqual(status, 400, bad)

        status, inline = self._req("POST", "/context/restore", {
            "session_id": self.log.session_id, "checkpoint": str(self.ckpt), "mode": "inline"})
        self.assertEqual(status, 200, inline)
        self.assertEqual(inline["mode"], "inline")


class DesktopSettingsUiSourceTests(unittest.TestCase):
    def test_settings_has_context_tab_and_restore_controls(self):
        settings = (ROOT / "apps/desktop/src/pages/Settings.tsx").read_text(encoding="utf-8")
        api = (ROOT / "apps/desktop/src/api.ts").read_text(encoding="utf-8")
        for needle in ("上下文管理", "ContextPane", "压缩时间线", "检查点与恢复",
                       "分支恢复", "原地恢复", "contextReport(sid)", "contextCheckpoints"):
            self.assertIn(needle, settings, f"Settings.tsx missing {needle}")
        self.assertIn("contextCheckpoints", api)
        self.assertIn("restoreContext", api)


class CliAndLiveEvalTests(unittest.TestCase):
    def test_cli_context_list_and_restore_checkpoint(self):
        from fish_harness import cli
        from fish_harness.context_checkpoint import ContextCheckpointStore
        from fish_harness.session import SessionStore
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            root = base / "project"
            home.mkdir()
            root.mkdir()
            store = SessionStore(home / "sessions")
            log = store.create(cwd=str(root), model="mock")
            log.append("user_message", text="before")
            log.append("assistant_message", text="reply", tool_calls=[])
            cp = ContextCheckpointStore(home / "context_checkpoints").save(
                log.session_id, log.messages(), reason="manual", tokens_before=5)

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = cli.main(["--home", str(home), "context", "--cwd", str(root),
                               "--list-checkpoints", "--session", log.session_id])
            self.assertEqual(rc, 0)
            rows = json.loads(out.getvalue())
            self.assertEqual(len(rows["checkpoints"]), 1)

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = cli.main(["--home", str(home), "context", "--cwd", str(root),
                               "--session", log.session_id,
                               "--restore-checkpoint", str(cp), "--restore-mode", "branch"])
            self.assertEqual(rc, 0)
            result = json.loads(out.getvalue())
            self.assertTrue(result["session_id"])
            self.assertEqual(result["mode"], "branch")

    def test_live_eval_harness_with_injected_provider(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("context_eval_r72",
                                                      ROOT / "scripts/context_eval.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        class FakeProvider:
            name = "fake-live"
            def complete(self, messages, tools):
                return {"text": "LIVE-SUMMARY"}

        live_fn = getattr(mod, "run_live_long_horizon_eval", None)
        self.assertIsNotNone(live_fn, "live eval entry point missing")
        result = live_fn(rounds=2, provider=FakeProvider(),
                         config={"provider": "fake", "model": "fake"})
        for key in ("mode", "rounds", "compactions", "pinned_fact_retention",
                    "degraded_summaries", "passed"):
            self.assertIn(key, result)
        self.assertEqual(result["mode"], "live")
        self.assertGreaterEqual(result["compactions"], 2)
        self.assertGreaterEqual(result["pinned_fact_retention"], 0.99)
        self.assertTrue(result["passed"], result)
        src = (ROOT / "scripts/context_eval.py").read_text(encoding="utf-8")
        self.assertIn("--live", src)
        self.assertIn("printed or persisted", src)


if __name__ == "__main__":
    unittest.main()
