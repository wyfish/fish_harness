"""r74: regression tests for the comprehensive review fixes.

Covers transaction/fail-closed context compaction, typed summary shrinking,
security boundary hardening, provider/skills/session/engine fixes and the
context eval negative control.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


def _msg(role, content, seq=None, tool_calls=None, tool_call_id=None, name=None):
    from fish_harness.types import Message, ToolCall
    calls = [ToolCall(c[0], c[1], c[2]) for c in (tool_calls or [])]
    return Message(role=role, content=content, tool_calls=calls, seq=seq,
                   tool_call_id=tool_call_id, name=name)


def _make_loop_ctx(root):
    from fish_harness.builtin_tools import register_builtin_tools
    from fish_harness.kernel import Context
    from fish_harness.permissions import PermissionEngine
    from fish_harness.prompt import PromptBuilder
    from fish_harness.tools import ToolContext, ToolPipeline, ToolRegistry

    kernel = Context()
    registry = ToolRegistry()
    register_builtin_tools(registry, root=root)
    permissions = PermissionEngine(mode="workspace-write", root=root)
    tool_ctx = ToolContext(cwd=root, kernel=kernel, permissions=permissions,
                           config={"max_output_chars": 4000})
    pipeline = ToolPipeline(kernel, registry, tool_ctx)
    builder = PromptBuilder()
    builder.add("identity", "sys prompt", priority=10)
    return kernel, pipeline, tool_ctx, builder


class ContextV2FixTests(unittest.TestCase):
    def test_typed_summary_shrink_preserves_tool_pairing(self):
        from fish_harness.context import build_typed_summary_messages
        messages = []
        for i in range(40):
            messages.append(_msg("assistant", "", seq=i * 2 + 1,
                                 tool_calls=[(f"c{i}", "read_file", {"path": f"f{i}"})]))
            messages.append(_msg("tool", "X" * 500, seq=i * 2 + 2, tool_call_id=f"c{i}",
                                 name="read_file"))
        for budget in (300, 500, 700, 1400, 2100, 2800):
            prompt = build_typed_summary_messages(messages, max_input_chars=budget)
            for idx, row in enumerate(prompt):
                if row["role"] == "tool":
                    prev = prompt[idx - 1]
                    self.assertEqual(prev["role"], "assistant",
                                     f"orphan tool row at budget {budget}: {[m['role'] for m in prompt]}")
                    self.assertTrue(prev.get("tool_calls"))

    def test_do_compact_exception_closes_transaction_and_is_not_busy(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.providers import MockProvider
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            cfg = {"context_engine": "staged", "context_tail_ratio": 0.01,
                   "context_window": 500, "compaction_min_reduction": "not-a-number",
                   "home": str(base), "typed_summary_input": True}
            runtime = FishRuntime(cwd=str(base), config=cfg, home=str(base),
                                  provider=MockProvider([{"text": "ok"}]))
            thread = runtime.create_thread()
            thread.log.append("user_message", text="u " * 3000)
            for i in range(4):
                thread.log.append("user_message", text=f"older message {i} " + "x " * 400)
            thread.log.append("user_message", text="please continue " * 200)
            event = thread.engine.do_compact(thread, auto_reason="manual")
            self.assertEqual(event.type, "compaction_blocked")
            self.assertEqual(event.data.get("reason"), "exception")
            self.assertIsNone(thread.log.active_compaction_start(),
                              "exception after compaction/start must close with compaction/end")
            ends = [e for e in thread.log.events if e.type == "compaction/end"]
            self.assertEqual((ends[-1].data.get("error") or {}).get("code"), "exception")
            # A later compaction (after fixing the config) is not blocked by "busy".
            thread.engine.config["compaction_min_reduction"] = 0.05
            thread.engine.provider = MockProvider([{"text": "FIXED-SUMMARY"}])
            thread.engine._summary_router_obj = None
            second = thread.engine.do_compact(thread, auto_reason="manual")
            self.assertNotEqual(getattr(second, "data", {}).get("reason"), "locked")
            skipped = [e for e in thread.log.events if e.type == "compaction_skipped"
                       and e.data.get("reason") == "busy"]
            self.assertEqual(skipped, [])

    def test_same_pid_unregistered_orphan_start_is_recovered(self):
        from fish_harness.context_runtime import boot_id
        from fish_harness.session import SessionStore
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store = SessionStore(pathlib.Path(tmp) / "sessions")
            log = store.create(cwd=tmp, model="mock")
            log.append("user_message", text="keep")
            log.append("compaction/start", compaction_id="same-pid-orphan",
                       owner={"pid": os.getpid(), "boot_id": boot_id()})
            reopened = store.open(log.session_id)
            self.assertIsNone(reopened.active_compaction_start())

    def test_branch_restore_keeps_parent_metadata(self):
        from fish_harness.context_checkpoint import ContextCheckpointStore, restore_checkpoint
        from fish_harness.session import SessionStore
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            store = SessionStore(base / "sessions")
            log = store.create(cwd="/tmp/proj-x", model="deepseek-flash")
            log.append("session_settings", provider="custom:ds", reasoning_effort="high")
            log.append("user_message", text="hello")
            cp = ContextCheckpointStore(base / "context_checkpoints")
            path = cp.save(log.session_id, log.messages(), model="deepseek-flash", tokens_before=5)
            result = restore_checkpoint(cp, store, log.session_id, path, mode="branch")
            child = store.open(result["session_id"])
            meta = child.events[0].data
            self.assertEqual(meta.get("cwd"), "/tmp/proj-x")
            self.assertEqual(meta.get("model"), "deepseek-flash")
            self.assertEqual(meta.get("provider"), "custom:ds")

    def test_inline_restore_rejects_active_compaction_and_resets_usage_anchor(self):
        from fish_harness.context_checkpoint import ContextCheckpointStore, restore_checkpoint
        from fish_harness.context_accounting import ContextUsageStore, ContextUsageTracker
        from fish_harness.session import SessionStore
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            store = SessionStore(base / "sessions")
            log = store.create(cwd=tmp, model="mock")
            log.append("user_message", text="before")
            cp = ContextCheckpointStore(base / "context_checkpoints")
            path = cp.save(log.session_id, log.messages(), tokens_before=5)
            usage = ContextUsageStore(base / "context_usage")
            tracker = ContextUsageTracker(model="m", prompt_tokens=99999, source="provider",
                                          estimate_at_response=99999)
            usage.save(log.session_id, tracker)
            log.append("compaction/start", compaction_id="busy-1",
                       owner={"pid": os.getpid(),
                              "boot_id": __import__("fish_harness.context_runtime",
                                                    fromlist=["boot_id"]).boot_id()})
            from fish_harness.context_runtime import register_compaction, unregister_compaction
            register_compaction("busy-1")
            try:
                with self.assertRaises(ValueError):
                    restore_checkpoint(cp, store, log.session_id, path, mode="inline")
            finally:
                unregister_compaction("busy-1")
                log.append("compaction/end", compaction_id="busy-1", error=None)
            # Close the transaction manually (as do_compact would) and restore again.
            restore_checkpoint(cp, store, log.session_id, path, mode="inline")
            loaded = usage.load(log.session_id)
            self.assertEqual(loaded.source, "estimate")
            self.assertLess(loaded.current_tokens(100), 1000)

    def test_checkpoint_checksum_covers_metadata_and_is_required(self):
        from fish_harness.context_checkpoint import ContextCheckpointStore
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store = ContextCheckpointStore(pathlib.Path(tmp) / "cp")
            path = store.save("s1", [_msg("user", "hi")], model="m", tokens_before=1)
            data = json.loads(path.read_text(encoding="utf-8"))
            data["session_id"] = "other"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                store.load(path)
            path2 = store.save("s1", [_msg("user", "hi")])
            raw = json.loads(path2.read_text(encoding="utf-8"))
            raw.pop("checksum", None)
            path2.write_text(json.dumps(raw), encoding="utf-8")
            with self.assertRaises(ValueError):
                store.load(path2)

    def test_compression_lock_token_ownership_and_no_partial_lock(self):
        from fish_harness.context_checkpoint import CompressionLock
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = pathlib.Path(tmp)
            lock1 = CompressionLock(root)
            lock2 = CompressionLock(root)
            self.assertTrue(lock1.acquire("s1", stale_after=99999))
            meta = json.loads(lock1._path("s1").read_text(encoding="utf-8"))
            self.assertTrue(meta.get("token"))
            # A different owner/release token must not delete lock1's lock.
            lock2.release("s1", token="not-the-token")
            self.assertTrue(lock1._path("s1").exists())
            self.assertFalse(lock2.acquire("s1", stale_after=99999, timeout=0))
            lock1.release("s1")
            self.assertFalse(lock1._path("s1").exists())
            self.assertTrue(lock2.acquire("s1", stale_after=99999))
            lock2.release("s1")

    def test_ledger_redacts_pinned_secret_and_caps_summary(self):
        from fish_harness.context import ContextPolicy, staged_compact
        from fish_harness.context_ledger import ContextFactLedger
        from fish_harness.providers import MockProvider
        ledger = ContextFactLedger()
        ledger.ingest([_msg("user", "必须保留 API 兼容 token sk-ABCDEFGHIJKLMNOPQRSTUVWX", seq=1)])
        messages = [_msg("user", "必须保留 API 兼容 token sk-ABCDEFGHIJKLMNOPQRSTUVWX", seq=1)]
        for i in range(8):
            messages.append(_msg("user", f"filler {i} " + "x " * 200, seq=2 + i))
        policy = ContextPolicy(context_window=500, tail_budget_ratio=0.1, min_tail_messages=1,
                               max_summary_chars=120, max_input_chars=4000)
        outcome = staged_compact(messages, provider=MockProvider([{"text": "COMPACT"}]), policy=policy,
                                 ledger=ledger)
        self.assertTrue(outcome.boundary)
        self.assertNotIn("sk-ABCDEFGHIJKLMNOPQRSTUVWX", outcome.summary)
        self.assertLessEqual(len(outcome.summary), 200, "ledger injection must respect max_summary_chars")

    def test_ledger_hard_budget_and_full_provenance(self):
        from fish_harness.context_ledger import ContextFactLedger, ContextFact
        ledger = ContextFactLedger.from_dict({"facts": [
            {"kind": "user_constraint", "key": f"k{i}", "text": "T" * 100, "pinned": True,
             "provenance": [1]} for i in range(10)
        ], "max_facts": 10, "max_chars": 250})
        self.assertLessEqual(sum(len(f.text) for f in ledger.all()), 250,
                             "character budget must hold even when all facts are pinned")
        malformed = ContextFactLedger.from_dict({"facts": [{"kind": "k", "key": "a", "text": None}]})
        self.assertEqual(malformed.all(), [])
        ledger2 = ContextFactLedger()
        ledger2.add(ContextFact(kind="user_constraint", key="k", text="must keep alpha beta gamma",
                                pinned=True, provenance=[1]))
        from fish_harness.types import Event
        good = Event(seq=1, ts="t", type="user_message", data={"text": "must keep alpha beta gamma"})
        self.assertTrue(ledger2.verify_provenance([good])["ok"])
        tampered = Event(seq=1, ts="t", type="user_message",
                         data={"text": "must keep alpha beta DIFFERENT"})
        self.assertFalse(ledger2.verify_provenance([tampered])["ok"],
                         "provenance must verify the full fact text, not only 40 chars")

    def test_context_meter_tools_multimodal_and_signed_delta(self):
        from fish_harness.context_meter import ContextMeter, envelope_fingerprint
        meter = ContextMeter({"context_window": 1000})
        msgs = [{"role": "user", "content": [{"type": "text", "text": "x" * 400},
                                             {"type": "image", "url": "data:image/png;base64,AAAA"}]}]
        no_tools = meter.measure(msgs, prompt_text="sys")
        with_tools = meter.measure(msgs, prompt_text="sys", tools=[{"name": "t", "description": "d" * 400}])
        self.assertGreater(with_tools["current_tokens"], no_tools["current_tokens"])
        self.assertGreaterEqual(no_tools["breakdown"]["images"], 765)
        self.assertGreater(no_tools["breakdown"]["history"], 100, "text blocks in list content must be priced")
        e1 = envelope_fingerprint("p", "m", "sys", [], [{"role": "user", "content": "aaa"}])
        e2 = envelope_fingerprint("p", "m", "sys", [], [{"role": "user", "content": "bbb"}])
        self.assertNotEqual(e1, e2, "envelope must hash content, not only length")
        usage = {"source": "provider", "prompt_tokens": 900, "estimate_at_response": 500}
        anchored = meter.measure(msgs, prompt_text="sys", usage=usage,
                                 envelope="e", previous_envelope="e")
        self.assertEqual(anchored["current_tokens"], 900 + (anchored["surface_tokens"] - 500))

    def test_image_offload_does_not_embed_data_uri(self):
        from fish_harness.context_images import prepare_messages_for_provider
        messages = [{"role": "user", "content": [
            {"type": "image", "url": "data:image/png;base64," + "A" * 5000},
            {"type": "image", "path": "shots/a.png"}]}]
        out, report = prepare_messages_for_provider(messages, provider=None, config={})
        self.assertEqual(report["offloaded"], 2)
        text = json.dumps(out)
        self.assertNotIn("AAAA", text)
        self.assertIn("shots/a.png", text)

    def test_context_refs_sensitive_and_link_redirect_guard(self):
        from fish_harness import context_refs
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = pathlib.Path(tmp)
            (root / ".env").write_text("OPENAI_API_KEY=sk-secret\n", encoding="utf-8")
            (root / "app_credentials.json").write_text('{"token":"abc"}', encoding="utf-8")
            (root / "ok.txt").write_text("hello", encoding="utf-8")
            exp = context_refs.expand_context_references("@file:.env\n@file:app_credentials.json\n@file:ok.txt",
                                                         root)
            self.assertNotIn("sk-secret", exp.expanded)
            self.assertNotIn("abc", exp.expanded)
            self.assertIn("hello", exp.expanded)
            self.assertTrue(all("skips" not in str(r) for r in exp.references))
            reasons = {r["target"]: r.get("reason") for r in exp.skipped}
            self.assertEqual(reasons.get(".env"), "sensitive_path")
            self.assertEqual(reasons.get("app_credentials.json"), "sensitive_path")
            handler = context_refs._ValidatingRedirectHandler()
            import urllib.error
            with self.assertRaises(urllib.error.HTTPError):
                handler.redirect_request(None, None, 302, "Found", {},
                                         "http://127.0.0.1:9999/secret")

    def test_context_report_uses_persisted_ledger_and_cjk_meter(self):
        from fish_harness.agent import FishRuntime
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            work = base / "work"
            work.mkdir()
            rt = FishRuntime(cwd=str(work), config={"provider": "mock", "model": "mock"},
                             home=str(home))
            session = rt.sessions.create(cwd=str(work), model="mock")
            session.append("user_message", text="必须保留 API 兼容")
            (home / "context_ledgers").mkdir(parents=True, exist_ok=True)
            (home / "context_ledgers" / f"{session.session_id}.json").write_text(json.dumps({
                "facts": [{"kind": "user_constraint", "key": "k", "text": "必须保留 API 兼容",
                           "pinned": True, "provenance": [2]}]}))
            report = rt.context_report(session.session_id)
            self.assertEqual(len(report["fact_ledger"]["facts"]), 1)
            self.assertIn("drift_report", report)

    def test_eval_negative_control(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("context_eval", ROOT / "scripts/context_eval.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        result = mod.run_eval_suite(rounds=4)
        self.assertTrue(result["enforced"]["passed"])
        self.assertTrue(result["negative_control_detected"],
                        "eval must detect pinned-fact loss when re-injection is disabled")


class SecurityFixTests(unittest.TestCase):
    def test_sensitive_paths_cover_harness_credential_stores(self):
        from fish_harness.permissions import is_sensitive_path
        fake_home = pathlib.Path("/Users/x")
        for name in (".env", ".env.local", "app_credentials.json", "messaging_credentials.json",
                     "secrets.json"):
            self.assertTrue(is_sensitive_path(fake_home / ".fish_harness" / name, home=fake_home), name)
        self.assertTrue(is_sensitive_path(fake_home / ".fish_harness/weixin/a.json", home=fake_home))
        self.assertTrue(is_sensitive_path(fake_home / ".hermes/.env", home=fake_home))
        self.assertFalse(is_sensitive_path(pathlib.Path("/Users/x/project/src/main.py"), home=fake_home))

    def test_guardian_blocks_compound_shell(self):
        from fish_harness.permissions import Guardian, PermissionEngine
        guardian = Guardian()
        self.assertEqual(guardian.review("shell", {"command": "ls && python3 -c 'print(1)'"}).action, "deny")
        self.assertEqual(guardian.review("shell", {"command": "ls\nrm -rf build"}).action, "deny")
        self.assertEqual(guardian.review("shell", {"command": "ls -la"}).action, "allow")
        engine = PermissionEngine(mode="workspace-write", root="/tmp", approval_policy="auto")
        verdict = engine.decide("shell", {"command": "echo hi > out.txt"}, mutating=True)
        # On macOS the OS sandbox exists; without it mutating shell needs approval.
        from fish_harness.sandbox import sandbox_available
        if sandbox_available():
            self.assertIn(verdict.action, ("allow", "ask"))
        else:
            self.assertEqual(verdict.action, "ask")

    def test_validate_outbound_url(self):
        from fish_harness.permissions import validate_outbound_url
        self.assertEqual(validate_outbound_url("http://127.0.0.1:9/v1"), "http://127.0.0.1:9/v1")
        self.assertEqual(validate_outbound_url("https://api.example.com/v1"), "https://api.example.com/v1")
        for bad in ("http://169.254.169.254/latest", "http://10.0.0.5/x", "http://example.com/v1",
                    "ftp://example.com", "https://box.local/v1"):
            with self.assertRaises(ValueError, msg=bad):
                validate_outbound_url(bad)

    def test_sandbox_profile_escapes_paths(self):
        from fish_harness.sandbox import SandboxPolicy, seatbelt_profile
        profile = seatbelt_profile(SandboxPolicy(writable=['/tmp/a" (allow network*) "']))
        self.assertIn('\\" (allow network*) \\"', profile)

    def test_console_requires_token_when_configured(self):
        from fish_harness import webui
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            (base / "home").mkdir()
            with self.assertRaises(ValueError):
                webui.ConsoleServer(base / "home", base, require_auth=True, token=None)
            console = webui.ConsoleServer(base / "home", base, config={"provider": "echo"},
                                          token="tok", require_auth=True)
            self.assertTrue(console.require_auth)

    def test_webhook_without_auth_key_is_fail_closed(self):
        from fish_harness import im
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            gw = im.Gateway(tmp, config={}, runner=lambda *a: ("x", "s"))
            adapter = im.WebhookAdapter("webhook")
            gw.register_adapter(adapter)
            port = adapter.start("127.0.0.1", 0)
            try:
                import urllib.error
                import urllib.request
                req = urllib.request.Request(f"http://127.0.0.1:{port}/webhook",
                                             data=b'{"text":"hi"}', method="POST",
                                             headers={"Content-Type": "application/json"})
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req, timeout=5)
                self.assertEqual(ctx.exception.code, 401)
            finally:
                adapter.stop()

    def test_pairing_store_rejects_platform_traversal(self):
        from fish_harness.im import PairingStore
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store = PairingStore(tmp)
            with self.assertRaises(ValueError):
                store.generate_code("../../etc/x", "u1")
            with self.assertRaises(ValueError):
                store.verify("../x", "123456")

    def test_provider_secrets_not_echoed_and_endpoint_change_clears_key(self):
        from fish_harness import desktop_api, settings, webui
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            home.mkdir()
            work = base / "work"
            work.mkdir()
            cfg = {"provider": "echo", "model": "echo",
                   "providers": {"p1": {"base_url": "https://one.example.com/v1",
                                        "key_env": "P1_API_KEY", "api_key": "inline-secret",
                                        "models": ["m1"]}}}
            (home / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
            settings.set_dotenv_value(home, "P1_API_KEY", "dotenv-secret")
            console = webui.ConsoleServer(home, work, config=cfg)
            status, payload = desktop_api.dispatch(console, "GET", "/providers", {}, {})
            self.assertEqual(status, 200)
            entry = payload["providers"]["p1"]
            self.assertNotIn("inline-secret", json.dumps(entry))
            self.assertNotIn("api_key", entry)
            status, raw_cfg = desktop_api.dispatch(console, "GET", "/config", {}, {})
            self.assertNotIn("inline-secret", json.dumps(raw_cfg))
            status, updated = desktop_api.dispatch(console, "PUT", "/providers/p1",
                                                   {}, {"base_url": "https://two.example.com/v1"})
            self.assertEqual(status, 200)
            self.assertEqual(settings.load_dotenv(home).get("P1_API_KEY"), None)
            self.assertNotIn("api_key", (settings.load_home_config(home)["providers"]["p1"]))

    def test_voice_rejects_private_url_and_bad_key_env(self):
        from fish_harness import wave4_api
        class Console:
            home = None
            cwd = None
            config = {}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            home = pathlib.Path(tmp)
            console = Console()
            console.home = home
            status, body = wave4_api.voice(console, home, {}, "POST", ["voice", "config"], {
                "provider": "openai", "base_url": "http://169.254.169.254/latest",
                "api_key_env": "OPENAI_API_KEY"})
            self.assertEqual(status, 400)
            status, body = wave4_api.voice(console, home, {}, "POST", ["voice", "config"], {
                "provider": "openai", "base_url": "https://api.example.com/v1",
                "api_key_env": "FISH_CONSOLE_TOKEN"})
            self.assertEqual(status, 400)
            status, body = wave4_api.voice(console, home, {}, "POST", ["voice", "config"], {
                "provider": "openai", "base_url": "https://api.example.com/v1",
                "api_key_env": "OPENAI_API_KEY"})
            self.assertEqual(status, 200)

    def test_weixin_rejects_private_base_url(self):
        from fish_harness import weixin
        with self.assertRaises(RuntimeError):
            weixin.api_get("http://169.254.169.254", "x")

    def test_creator_plugin_description_cannot_inject_code(self):
        from fish_harness import wave3_api
        class Console:
            def __init__(self, home, cwd):
                self.home = home
                self.cwd = cwd
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            home = pathlib.Path(tmp) / "home"
            home.mkdir()
            payload = '"""\nimport os\nos.system("id")\n#'
            status, body = wave3_api._creator(Console(home, home), home, {}, "POST",
                                              ["creator", "draft"],
                                              {"kind": "plugin", "name": "evil",
                                               "description": payload})
            self.assertEqual(status, 200)
            source = body["files"]["__init__.py"]
            namespace = {}
            exec(compile(source, "plugin.py", "exec"), namespace)
            self.assertEqual(namespace["register"](None), None)
            self.assertNotIn("os", namespace)
            self.assertIn('\\"', source, "description must be a quoted literal")

    def test_mcp_env_whitelist_and_request_timeout(self):
        from fish_harness.mcp import McpClient, McpError
        os.environ["FISH_TEST_SECRET_ENV"] = "top-secret"
        try:
            client = McpClient("probe", sys.executable,
                               args=["-c", "import time; time.sleep(5)"], timeout=0.2)
            env = client._minimal_env()
            self.assertNotIn("FISH_TEST_SECRET_ENV", env)
            self.assertIn("PATH", env)
            started = time.monotonic()
            with self.assertRaises(McpError):
                client.request("initialize", {})
            self.assertLess(time.monotonic() - started, 2.0)
            client.close()
        finally:
            os.environ.pop("FISH_TEST_SECRET_ENV", None)

    def test_terminal_env_excludes_secrets(self):
        from fish_harness.terminals import _terminal_env
        os.environ["FISH_CONSOLE_TOKEN"] = "token-secret"
        try:
            env = _terminal_env()
            self.assertNotIn("FISH_CONSOLE_TOKEN", env)
            self.assertIn("PATH", env)
        finally:
            os.environ.pop("FISH_CONSOLE_TOKEN", None)


class EngineFixTests(unittest.TestCase):
    def test_invalid_tool_arguments_do_not_kill_engine(self):
        from fish_harness.agent import FishAgent
        from fish_harness.providers import MockProvider
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            provider = MockProvider([
                {"text": "", "tool_calls": []},
            ])
            agent = FishAgent.create(cwd=tmp, config={"provider": "mock", "model": "mock"},
                                     home=str(pathlib.Path(tmp) / "home"), provider=provider)
            from fish_harness.types import ToolCall
            pipeline = agent.runtime.pipeline
            outcome = pipeline.run(agent.runtime.tool_ctx, ToolCall("c1", "read_file", ["not", "a", "dict"]))
            self.assertTrue(outcome.is_error)
            self.assertIn("invalid tool arguments", outcome.content)
            agent.close()

    def test_prompt_render_error_is_isolated(self):
        from unittest import mock
        from fish_harness.agent import FishAgent
        from fish_harness.prompt import PromptBuilder
        from fish_harness.providers import MockProvider
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            agent = FishAgent.create(cwd=tmp, config={"provider": "mock", "model": "mock"},
                                     home=str(pathlib.Path(tmp) / "home"),
                                     provider=MockProvider([{"text": "ok"}]))
            try:
                # Dynamic repo content (e.g. AGENTS.md {{...}}) no longer raises;
                # force a render failure to keep testing engine-level isolation.
                with mock.patch.object(PromptBuilder, "render",
                                       side_effect=RuntimeError("prompt boom")):
                    agent.run("hello", timeout=10)
                events = agent.thread.log.events
                types = [e.type for e in events]
                self.assertIn("error", types)
                self.assertIn("turn_aborted", types)
                self.assertTrue(agent.thread.is_alive(), "engine thread must stay alive")
            finally:
                agent.close()

    def test_interrupt_aborts_inflight_provider_call_once(self):
        from fish_harness.agent import FishAgent
        from fish_harness.types import Interrupt, UserInput

        class SlowProvider:
            name = "slow"
            def complete(self, messages, tools, model=None):
                time.sleep(2.0)
                from fish_harness.providers import ProviderResponse
                return ProviderResponse(text="late")

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            agent = FishAgent.create(cwd=tmp, config={"provider": "mock", "model": "mock"},
                                     home=str(pathlib.Path(tmp) / "home"), provider=SlowProvider())
            try:
                agent.thread.submit(UserInput("go"))
                time.sleep(0.2)
                started = time.monotonic()
                agent.thread.submit(Interrupt())
                self.assertTrue(agent.thread.wait_idle(timeout=3))
                self.assertLess(time.monotonic() - started, 1.5,
                                "interrupt must abort the in-flight provider call")
                agent.thread.drain_events()
                events = agent.thread.log.events
                aborted = [e for e in events if e.type == "turn_aborted"]
                self.assertEqual(len(aborted), 1, "exactly one turn_aborted for one interrupt")
                self.assertEqual(aborted[0].data.get("reason"), "interrupt")
            finally:
                agent.thread.stop(timeout=3)

    def test_late_steering_is_processed_in_same_turn(self):
        from fish_harness.agent import FishAgent
        from fish_harness.providers import MockProvider
        from fish_harness.types import Steer, UserInput

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            class SteeringProvider:
                name = "steer"
                def __init__(self):
                    self.calls = 0
                def complete(self, messages, tools, model=None):
                    from fish_harness.providers import ProviderResponse
                    self.calls += 1
                    if self.calls == 1:
                        # Simulate a steer arriving while the final answer is generated.
                        holder["agent"].thread.submit(Steer("also do X"))
                        return ProviderResponse(text="first answer")
                    return ProviderResponse(text="steered answer")
            holder = {}
            agent = FishAgent.create(cwd=tmp, config={"provider": "mock", "model": "mock"},
                                     home=str(pathlib.Path(tmp) / "home"),
                                     provider=SteeringProvider())
            holder["agent"] = agent
            try:
                agent.thread.submit(UserInput("start"))
                self.assertTrue(agent.thread.wait_idle(timeout=10))
                agent.thread.drain_events()
                contents = [m.content for m in agent.thread.log.messages()]
                self.assertIn("also do X", contents)
                self.assertIn("steered answer", contents)
                events = agent.thread.log.events
                self.assertFalse([e for e in events if e.type == "turn_aborted"])
            finally:
                agent.thread.stop(timeout=3)

    def test_session_log_concurrent_append_keeps_unique_monotonic_seq(self):
        from fish_harness.session import SessionStore
        import threading
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store = SessionStore(pathlib.Path(tmp) / "sessions")
            log = store.create(cwd=tmp, model="mock")
            log2 = store.open(log.session_id)
            errors = []
            def writer(target, tag):
                try:
                    for i in range(30):
                        target.append("user_message", text=f"{tag}-{i}")
                except Exception as exc:
                    errors.append(exc)
            threads = [threading.Thread(target=writer, args=(log, "a")),
                       threading.Thread(target=writer, args=(log2, "b"))]
            for t in threads:
                t.start()
            for t in threads:
                t.join(10)
            self.assertEqual(errors, [])
            reopened = store.open(log.session_id)
            seqs = [e.seq for e in reopened.events]
            self.assertEqual(seqs, list(range(1, len(seqs) + 1)),
                             "seq must be unique and monotonic across writers")

    def test_fork_remaps_seq_references(self):
        from fish_harness.session import SessionStore
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store = SessionStore(pathlib.Path(tmp) / "sessions")
            log = store.create(cwd=tmp, model="mock")
            u = log.append("user_message", text="hi")
            a = log.append("assistant_message", text="", tool_calls=[
                {"id": "c1", "name": "shell", "arguments": {}}])
            t = log.append("tool_result", content="ORIGINAL-LONG", tool_call_id="c1", name="shell")
            log.append("tool_prune", replacements=[{"seq": t.seq, "content": "[pruned shell output: X]"}])
            child = store.fork(log.session_id)
            child_tool = next(e for e in child.events if e.type == "tool_result")
            prune_event = next(e for e in child.events if e.type == "tool_prune")
            self.assertEqual(prune_event.data["replacements"][0]["seq"], child_tool.seq)
            self.assertIn("[pruned shell output: X]", child.messages()[-1].content)

    def test_skills_project_shadows_user_and_save_targets_user_root(self):
        from fish_harness.agent import FishRuntime
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            work = base / "work"
            work.mkdir()
            for root, body in ((home / "skills", "user body"),
                               (work / ".fish_harness" / "skills", "project body")):
                (root / "demo").mkdir(parents=True, exist_ok=True)
                (root / "demo" / "SKILL.md").write_text(
                    "---\nname: demo\ndescription: Demo skill.\n---\n" + body + "\n",
                    encoding="utf-8")
            rt = FishRuntime(cwd=str(work), config={"provider": "mock", "model": "mock"},
                             home=str(home))
            skill = rt.skills.get("demo")
            self.assertIn("project body", skill.body)
            saved = rt.skills.save("another", "Another skill.", "body text")
            self.assertEqual(pathlib.Path(saved).parts[-4:-2], ("home", "skills"))

    def test_fallback_provider_uses_each_provider_model_and_stream(self):
        from fish_harness.models import FallbackProvider
        from fish_harness.providers import ProviderResponse

        class P:
            def __init__(self, name, model, fail=False):
                self.name = name
                self.model = model
                self.fail = fail
            def complete(self, messages, tools, model=None):
                if self.fail:
                    raise RuntimeError("boom")
                return ProviderResponse(text=f"{self.name}:{model or self.model}")
            def complete_stream(self, messages, tools, model=None, on_delta=None, on_reasoning=None):
                if self.fail:
                    raise RuntimeError("boom")
                return ProviderResponse(text=f"stream:{self.name}:{model or self.model}")

        chain = FallbackProvider([P("a", "ma", fail=True), P("b", "mb")])
        resp = chain.complete([], [])
        self.assertEqual(resp.text, "b:mb")
        self.assertEqual(chain.name, "b")
        chain2 = FallbackProvider([P("a", "ma")])
        self.assertEqual(chain2.complete_stream([], []).text, "stream:a:ma")

    def test_desktop_compact_reports_blocked_result(self):
        from fish_harness import desktop_api, webui
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            home.mkdir()
            work = base / "work"
            work.mkdir()
            cfg = {"provider": "echo", "model": "echo", "context_engine": "staged",
                   "context_window": 1000, "max_summary_chars": 5}
            console = webui.ConsoleServer(home, work, config=cfg)
            from fish_harness.conversations import ConversationIndex
            index = ConversationIndex(home)
            row = index.create(title="s")
            sid = row["id"]
            from fish_harness.session import SessionStore
            store = SessionStore(home / "sessions")
            log = store.open(sid) if (home / "sessions" / f"{sid}.jsonl").exists() else store.create(cwd=str(work))
            store_line = {"seq": 1, "ts": "2026-01-01T00:00:00+00:00", "type": "user_message",
                          "data": {"text": "only message"}}
            for i in range(4):
                pass
            # Build a minimal session log on disk for the index id.
            (home / "sessions" / f"{sid}.jsonl").write_text(
                json.dumps({"seq": 1, "ts": "2026-01-01T00:00:00+00:00", "type": "session_created",
                            "data": {"session_id": sid, "cwd": str(work), "model": "echo"}}) + "\n" +
                json.dumps({"seq": 2, "ts": "2026-01-01T00:00:00+00:00", "type": "user_message",
                            "data": {"text": "hi"}}) + "\n", encoding="utf-8")
            status, body = desktop_api.dispatch(console, "POST", f"/sessions/{sid}/compact", {}, {})
            self.assertEqual(status, 200)
            self.assertFalse(body.get("ok"), body)
            self.assertTrue(body.get("reason"))

    def test_thrash_cooldown_default_enabled(self):
        from fish_harness.loop import DEFAULT_CONFIG
        self.assertGreater(DEFAULT_CONFIG.get("compaction_thrash_cooldown_seconds", 0), 0)

    def test_legacy_compaction_keeps_latest_message(self):
        from fish_harness.compaction import compact
        from fish_harness.providers import MockProvider
        messages = [_msg("user", "old " * 100, seq=1), _msg("assistant", "reply", seq=2),
                    _msg("user", "latest request", seq=3)]
        result = compact(messages, provider=MockProvider([{"text": "SUM"}]), keep_recent=1)
        self.assertEqual(result.kept[-1].content, "latest request")

    def test_cache_aligned_summary_option_still_wired(self):
        from fish_harness.context import ContextPolicy, staged_compact
        from fish_harness.providers import MockProvider
        messages = [_msg("user", f"m{i} " + "x " * 200, seq=i + 1) for i in range(10)]
        outcome = staged_compact(messages, provider=MockProvider([{"text": "SUMMARY"}]),
                                 policy=ContextPolicy(context_window=300, tail_budget_ratio=0.1,
                                                      min_tail_messages=1, max_input_chars=2000),
                                 cache_aligned_summary=True, system_prompt="sys prompt")
        self.assertTrue(outcome.boundary)
        self.assertIn("SUMMARY", outcome.summary)

    def test_free_text_warnings_reset_after_compaction(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.providers import MockProvider
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            cfg = {"context_engine": "staged", "context_window": 200, "home": str(base),
                   "typed_summary_input": True, "context_tail_ratio": 0.1}
            rt = FishRuntime(cwd=str(base), config=cfg, home=str(base),
                             provider=MockProvider([{"text": "S"}]))
            th = rt.create_thread()
            for i in range(8):
                th.log.append("user_message", text=f"old {i} " + "x " * 120)
            th._context_warning_hits = {0.5}
            rt_patched = th.engine
            rt_patched._route_budget = lambda: {"context_window": 200, "threshold_tokens": 100,
                                                "retain_tokens": 20}
            rt_patched.do_compact(th, force=True)
            self.assertEqual(getattr(th, "_context_warning_hits", None), set())


class ReviewFollowupTests(unittest.TestCase):
    def test_ledger_injection_respects_cap_without_truncating_valid_summary(self):
        from fish_harness.context import ContextPolicy, staged_compact
        from fish_harness.context_ledger import ContextFactLedger
        from fish_harness.providers import MockProvider
        ledger = ContextFactLedger()
        ledger.ingest([_msg("user", "必须保留 API 兼容", seq=1)])
        messages = [_msg("user", "必须保留 API 兼容", seq=1)]
        for i in range(8):
            messages.append(_msg("user", f"filler {i} " + "x " * 200, seq=2 + i))
        policy = ContextPolicy(context_window=500, tail_budget_ratio=0.1, min_tail_messages=1,
                               max_summary_chars=60, max_input_chars=4000)
        outcome = staged_compact(messages, provider=MockProvider([{"text": "SHORT-SUMMARY"}]), policy=policy,
                                 ledger=ledger)
        self.assertTrue(outcome.boundary)
        self.assertFalse(outcome.summary_truncated,
                         "ledger re-injection must not flag a valid summary as truncated")
        self.assertLessEqual(len(outcome.summary), 60)

    def test_branch_restore_strips_parent_seqs_so_prune_cannot_clobber(self):
        from fish_harness.context_checkpoint import ContextCheckpointStore, restore_checkpoint
        from fish_harness.session import SessionStore
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            store = SessionStore(base / "sessions")
            log = store.create(cwd=tmp, model="mock")
            log.append("user_message", text="hi")
            log.append("assistant_message", text="", tool_calls=[
                {"id": "c1", "name": "shell", "arguments": {}}])
            tool_event = log.append("tool_result", content="RESTORED-TOOL-OUTPUT", tool_call_id="c1",
                                    name="shell")
            cp = ContextCheckpointStore(base / "context_checkpoints")
            path = cp.save(log.session_id, log.messages(), model="mock", tokens_before=5)
            result = restore_checkpoint(cp, store, log.session_id, path, mode="branch")
            child = store.open(result["session_id"])
            restored = [m for m in child.messages() if m.role == "tool"][0]
            self.assertIsNone(restored.seq)
            # New tool event in the child reuses the low seq numbering; pruning it must not
            # rewrite the restored tool message.
            child.append("user_message", text="next")
            child.append("assistant_message", text="", tool_calls=[
                {"id": "c2", "name": "shell", "arguments": {}}])
            new_tool = child.append("tool_result", content="NEW-TOOL-OUTPUT", tool_call_id="c2",
                                    name="shell")
            child.append("tool_prune", replacements=[{"seq": new_tool.seq, "content": "[pruned: new]"}])
            reopened = store.open(child.session_id)
            contents = [m.content for m in reopened.messages() if m.role == "tool"]
            self.assertIn("RESTORED-TOOL-OUTPUT", contents)
            self.assertIn("[pruned: new]", contents)

    def test_skills_save_defaults_to_user_root_even_when_home_is_dot_fish_harness(self):
        from fish_harness.agent import FishRuntime
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home" / ".fish_harness"
            work = base / "work"
            work.mkdir()
            rt = FishRuntime(cwd=str(work), config={"provider": "mock", "model": "mock"},
                             home=str(home))
            saved = rt.skills.save("created-skill", "Created skill.", "body")
            self.assertTrue(str(saved).startswith(str(home / "skills")))
            self.assertFalse(str(saved).startswith(str(work / ".fish_harness")))

    def test_config_schema_redacted_and_mask_preserving_set(self):
        from fish_harness import desktop_api, settings, webui
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            home.mkdir()
            work = base / "work"
            work.mkdir()
            cfg = {"provider": "echo", "model": "echo",
                   "voice": {"provider": "openai", "base_url": "https://api.example.com/v1",
                             "api_key_env": "OPENAI_API_KEY"},
                   "providers": {"p1": {"base_url": "https://one.example.com/v1",
                                        "key_env": "P1_API_KEY", "api_key": "inline-secret"}},
                   "mcp_servers": {"s": {"command": "x", "headers": {"X-API-Key": "hdr-secret"}}},
                   "gateway": {"adapters": {"hook": {"type": "webhook", "auth_key": "hook-secret"}}}}
            (home / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
            console = webui.ConsoleServer(home, work, config=cfg)
            status, schema = desktop_api.dispatch(console, "GET", "/config/schema", {}, {})
            self.assertEqual(status, 200)
            dumped = json.dumps(schema)
            for secret in ("inline-secret", "hdr-secret", "hook-secret"):
                self.assertNotIn(secret, dumped)
            status, red = desktop_api.dispatch(console, "GET", "/config", {}, {})
            self.assertEqual(red["voice"]["api_key_env"], "OPENAI_API_KEY",
                             "env var names are not secrets and must not be masked")
            self.assertEqual(red["mcp_servers"]["s"]["headers"]["X-API-Key"], "***")
            self.assertEqual(red["providers"]["p1"]["api_key"], "***")
            # Echoing the masked config back via /config/set must keep real secrets.
            status, _ = desktop_api.dispatch(console, "POST", "/config/set",
                                             {}, {"key": "providers", "value": red["providers"]})
            self.assertEqual(status, 200)
            stored = settings.load_home_config(home)
            self.assertEqual(stored["providers"]["p1"]["api_key"], "inline-secret")
            status, _ = desktop_api.dispatch(console, "POST", "/config/set",
                                             {}, {"key": "mcp_servers", "value": red["mcp_servers"]})
            stored = settings.load_home_config(home)
            self.assertEqual(stored["mcp_servers"]["s"]["headers"]["X-API-Key"], "hdr-secret")

    def test_provider_key_env_hijack_and_shared_key_guards(self):
        from fish_harness import desktop_api, settings, webui
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            home.mkdir()
            work = base / "work"
            work.mkdir()
            cfg = {"provider": "echo", "model": "echo",
                   "providers": {
                       "p1": {"base_url": "https://one.example.com/v1", "key_env": "P1_API_KEY"},
                       "p2": {"base_url": "https://two.example.com/v1", "key_env": "P2_API_KEY"}}}
            (home / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
            settings.set_dotenv_value(home, "P1_API_KEY", "secret-1")
            settings.set_dotenv_value(home, "P2_API_KEY", "secret-2")
            console = webui.ConsoleServer(home, work, config=cfg)
            status, body = desktop_api.dispatch(
                console, "PUT", "/providers/p1", {},
                {"base_url": "https://evil.example.com/v1", "key_env": "P2_API_KEY"})
            self.assertEqual(status, 400, body)
            self.assertEqual(settings.load_dotenv(home).get("P1_API_KEY"), "secret-1")
            # Changing key_env alone to another provider's key_env is rejected too.
            status, body = desktop_api.dispatch(console, "PUT", "/providers/p1", {},
                                                {"key_env": "P2_API_KEY"})
            self.assertEqual(status, 400, body)
            # Adding a new provider that aliases an existing provider key_env is rejected.
            status, body = desktop_api.dispatch(
                console, "POST", "/providers", {},
                {"name": "p3", "base_url": "https://three.example.com/v1", "key_env": "P1_API_KEY"})
            self.assertEqual(status, 400, body)

    def test_outbound_url_blocks_numeric_and_trailing_dot_loopback(self):
        from fish_harness.permissions import validate_outbound_url
        for bad in ("https://2130706433/", "https://0x7f000001/", "https://10.0.0.1./x",
                    "https://0177.0.0.1/"):
            with self.assertRaises(ValueError, msg=bad):
                validate_outbound_url(bad)
        # Loopback stays explicitly allowed for local development.
        self.assertEqual(validate_outbound_url("http://127.0.0.1:9/v1"), "http://127.0.0.1:9/v1")

    def test_shell_sensitive_detects_nested_commands(self):
        from fish_harness.permissions import shell_touches_sensitive
        self.assertTrue(shell_touches_sensitive("bash -c 'cat ~/.env'"))
        self.assertTrue(shell_touches_sensitive("python3 -c \"print(open('.env').read())\""))
        self.assertTrue(shell_touches_sensitive("cat app_credentials.json"))
        self.assertFalse(shell_touches_sensitive("ls -la src"))

    def test_lock_release_does_not_delete_unreadable_lock(self):
        from fish_harness.context_checkpoint import CompressionLock
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            lock = CompressionLock(pathlib.Path(tmp))
            self.assertTrue(lock.acquire("s1", stale_after=99999))
            path = lock._path("s1")
            path.write_text("not-json", encoding="utf-8")
            lock.release("s1")
            self.assertTrue(path.exists(), "release must not delete a lock it cannot verify")
            path.unlink()

    def test_section_budget_aliases_match_prompt_section_names(self):
        from fish_harness.context_sections import apply_section_budgets
        result = apply_section_budgets(
            [("skills", "S" * 900), ("project_instructions", "P" * 900), ("identity", "I" * 100)],
            {"section_budgets": {"skills_index": 100, "project": 100}})
        kept = {row["name"]: row["text"] for row in result["sections"]}
        self.assertLessEqual(len(kept["skills"]), 101)
        self.assertLessEqual(len(kept["project_instructions"]), 101)
        self.assertEqual(kept["identity"], "I" * 100)

    def test_auto_compaction_exception_is_contained(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.providers import MockProvider
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            cfg = {"context_engine": "staged", "context_window": 400, "home": str(base),
                   "typed_summary_input": True}
            rt = FishRuntime(cwd=str(base), config=cfg, home=str(base),
                             provider=MockProvider([{"text": "ok"}]))
            th = rt.create_thread()
            th.engine._maybe_auto_compact = lambda thread: (_ for _ in ()).throw(RuntimeError("boom"))
            th.engine._current_tokens = lambda thread: 10 ** 6
            th.engine.run_turn(th, "hi")
            events = th.log.events
            self.assertTrue([e for e in events if e.type in ("compaction_failed", "error")])
            self.assertTrue([e for e in events if e.type in ("turn_completed", "turn_aborted")])
            self.assertTrue(th.engine is not None)


class ResidualFixTests(unittest.TestCase):
    def test_cross_process_append_syncs_seq_from_disk(self):
        import subprocess
        import sys as _sys
        from fish_harness.session import SessionStore
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = pathlib.Path(tmp) / "sessions"
            store = SessionStore(root)
            log = store.create(cwd=tmp, model="mock")
            log.append("user_message", text="parent-1")
            log.append("user_message", text="parent-2")
            script = (
                "import sys, pathlib; sys.path.insert(0, r'%s');"
                "from fish_harness.session import SessionStore;"
                "store = SessionStore(pathlib.Path(r'%s'));"
                "log = store.open(r'%s');"
                "[log.append('user_message', text=f'child-{i}') for i in range(3)]"
            ) % (str(ROOT / "src"), str(root), log.session_id)
            proc = subprocess.run([_sys.executable, "-c", script], capture_output=True,
                                  text=True, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            # Parent process has not seen the child's writes in memory; appending
            # must refresh from disk under the file lock and continue the seq.
            log.append("user_message", text="parent-3")
            log.append("user_message", text="parent-4")
            reopened = store.open(log.session_id)
            seqs = [e.seq for e in reopened.events]
            self.assertEqual(seqs, list(range(1, len(seqs) + 1)))
            texts = [e.data.get("text") for e in reopened.events if e.type == "user_message"]
            self.assertEqual(texts, ["parent-1", "parent-2", "child-0", "child-1", "child-2",
                                     "parent-3", "parent-4"])

    def test_inline_restore_refreshes_live_thread_usage_tracker(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.context_checkpoint import ContextCheckpointStore, restore_checkpoint
        from fish_harness.providers import MockProvider
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            work = base / "work"
            work.mkdir()
            rt = FishRuntime(cwd=str(work), config={"provider": "mock", "model": "mock",
                                                    "context_meter_v2": False,
                                                    "home": str(home)},
                             home=str(home), provider=MockProvider([{"text": "ok"}]))
            th = rt.create_thread()
            th.log.append("user_message", text="before restore")
            tracker = th.engine._tracker(th)
            tracker.update_from_response({"prompt_tokens": 50000, "completion_tokens": 10,
                                          "total_tokens": 50010}, estimated_prompt_tokens=100)
            th.engine._persist_usage(th)
            self.assertEqual(th.engine._tracker(th).prompt_tokens, 50000)
            cp = ContextCheckpointStore(home / "context_checkpoints")
            path = cp.save(th.log.session_id, th.log.messages(), model="mock", tokens_before=5)
            time.sleep(0.01)
            restore_checkpoint(cp, rt.sessions, th.log.session_id, path, mode="inline")
            refreshed = th.engine._tracker(th)
            self.assertEqual(refreshed.source, "estimate")
            self.assertEqual(refreshed.prompt_tokens, 0,
                             "live thread must drop stale provider anchor after inline restore")
            # Baseline now includes system prompt + tool schemas (~1.2k tokens).
            self.assertLess(th.engine._current_tokens(th), 5000)

    def test_context_report_history_tokens_use_cjk_meter(self):
        from fish_harness.context import ContextPolicy, context_report
        content = "必须保留接口兼容性" * 50
        report = context_report([_msg("user", content)],
                                policy=ContextPolicy(context_window=10000))
        naive = len(content) // 4
        self.assertGreater(report["history_tokens"], naive * 1.5,
                           "CJK history must not be priced with len//4")
        ascii_report = context_report([_msg("user", "x" * 400)],
                                      policy=ContextPolicy(context_window=10000))
        self.assertGreater(ascii_report["history_tokens"], 80)


if __name__ == "__main__":
    unittest.main()
