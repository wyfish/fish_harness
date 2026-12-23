import pathlib
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.agent import FishRuntime
from fish_harness.builtin_tools import register_builtin_tools
from fish_harness.config import load_config
from fish_harness.kernel import Context
from fish_harness.patch import PatchError, apply_patch
from fish_harness.permissions import PermissionEngine
from fish_harness.providers import MockProvider
from fish_harness.tools import ToolContext, ToolPipeline, ToolRegistry
from fish_harness.types import ToolCall

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "fake_mcp_server.py"


class SecurityFixTests(unittest.TestCase):
    """Regression tests for the blocking findings of independent review 1."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.root = self.base / "project"
        self.home = self.base / "home"
        self.fake_home = self.base / "userhome"
        for path in (self.root, self.home, self.fake_home):
            path.mkdir()
        (self.fake_home / ".ssh").mkdir()
        (self.fake_home / ".ssh" / "id_rsa").write_text("SECRET-KEY-MATERIAL\n")

    def test_allow_rule_cannot_override_read_only_mode(self):
        engine = PermissionEngine("read-only", self.root,
                                  rules=[{"action": "allow", "tool": "*", "pattern": "*"}])
        verdict = engine.decide("write_file", {"path": "a.txt"}, mutating=True)
        self.assertEqual(verdict.action, "deny")
        self.assertEqual(engine.decide("shell", {"command": "ls"}).action, "deny")

    def test_allow_rule_cannot_override_sensitive_path(self):
        with mock.patch.object(pathlib.Path, "home", lambda: self.fake_home):
            engine = PermissionEngine("workspace-write", self.root,
                                      rules=[{"action": "allow", "tool": "write_file", "pattern": "*"}])
            target = self.fake_home / ".ssh" / "authorized_keys"
            self.assertEqual(engine.decide("write_file", {"path": str(target)}, mutating=True).action, "deny")

    def test_shell_sensitive_paths_are_denied(self):
        engine = PermissionEngine("workspace-write", self.root)
        self.assertEqual(engine.decide("shell", {"command": "cat ~/.ssh/id_rsa"}).action, "deny")
        self.assertEqual(engine.decide("shell", {"command": "cat /home/x/.aws/credentials"}).action, "deny")
        self.assertEqual(engine.decide("shell", {"command": "echo hi"}).action, "allow")

    def test_rm_split_flags_are_detected(self):
        engine = PermissionEngine("workspace-write", self.root)
        self.assertEqual(engine.decide("shell", {"command": "rm -r -f build"}).action, "ask")
        self.assertEqual(engine.decide("shell", {"command": "rm  -rf  build"}).action, "ask")

    def test_apply_patch_cannot_write_sensitive_path_inside_home_workspace(self):
        with mock.patch.object(pathlib.Path, "home", lambda: self.fake_home):
            registry = ToolRegistry()
            register_builtin_tools(registry, root=self.fake_home)
            kernel = Context()
            permissions = PermissionEngine("workspace-write", self.fake_home)
            ctx = ToolContext(cwd=self.fake_home, kernel=kernel, permissions=permissions)
            pipeline = ToolPipeline(kernel, registry, ctx)
            patch = "*** Begin Patch\n*** Add File: .ssh/authorized_keys\n+evil\n*** End Patch\n"
            out = pipeline.run(ctx, ToolCall("c1", "apply_patch", {"patch": patch}))
            self.assertTrue(out.is_error)
            self.assertFalse((self.fake_home / ".ssh" / "authorized_keys").exists())


class RuntimeFixTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.root = self.base / "project"
        self.home = self.base / "home"
        self.root.mkdir()
        self.home.mkdir()

    def config(self, extra=None):
        cfg = load_config(self.root, home=self.home, env={})
        if extra:
            cfg.update(extra)
        return cfg

    def test_mcp_servers_are_wired_into_runtime(self):
        cfg = self.config({"mcp_servers": {"fake": {"command": sys.executable,
                                                     "args": [str(FIXTURE)]}}})
        runtime = FishRuntime(self.root, cfg, self.home, provider=MockProvider([]))
        try:
            # Lazy startup: servers are not started during runtime construction.
            self.assertNotIn("mcp__fake__echo", runtime.registry.names())
            runtime.ensure_mcp_ready()
            self.assertIn("mcp__fake__echo", runtime.registry.names())
        finally:
            runtime.mcp.close_all()

    def test_background_delegate_injects_result_into_parent(self):
        runtime = FishRuntime(self.root, self.config(), self.home, provider=MockProvider([]))
        runtime.provider_factory = lambda: MockProvider([{"text": "bg child summary"}])
        thread = runtime.create_thread()
        thread.start()
        try:
            tool = runtime.registry.get("delegate_task")
            out = tool.handler(runtime.tool_ctx, {"tasks": [{"goal": "bg task"}], "background": True})
            self.assertIn("spawned", out)
            deadline = time.time() + 5
            injected = None
            while time.time() < deadline and injected is None:
                for event in thread.drain_events():
                    if event.type == "subagent_result":
                        injected = event
                if injected is None:
                    time.sleep(0.05)
            self.assertIsNotNone(injected)
            self.assertEqual(injected.data.get("summary"), "bg child summary")
        finally:
            thread.stop(timeout=3)

    def test_session_start_and_user_prompt_hooks_fire(self):
        runtime = FishRuntime(self.root, self.config(), self.home,
                              provider=MockProvider([{"text": "done"}]))
        seen = []
        runtime.hooks.on("session_start", lambda payload: seen.append("session_start") or None)
        runtime.hooks.on("user_prompt_submit", lambda payload: seen.append(payload.get("text")) or None)
        thread = runtime.create_thread()
        thread.start()
        try:
            thread.submit(__import__("fish_harness.types", fromlist=["UserInput"]).UserInput("hi"))
            thread.wait_idle(timeout=5)
        finally:
            thread.stop(timeout=3)
        self.assertIn("session_start", seen)
        self.assertIn("hi", seen)

    def test_subagent_hooks_fire(self):
        runtime = FishRuntime(self.root, self.config(), self.home, provider=MockProvider([]))
        runtime.provider_factory = lambda: MockProvider([{"text": "ok"}])
        seen = []
        runtime.hooks.on("subagent_start", lambda payload: seen.append(("start", payload.get("goal"))) or None)
        runtime.hooks.on("subagent_stop", lambda payload: seen.append(("stop", payload.get("status"))) or None)
        from fish_harness.subagents import SubagentManager
        SubagentManager(runtime).run_sync({"goal": "g1", "role": "scout"})
        self.assertIn(("start", "g1"), seen)
        self.assertTrue(any(kind == "stop" for kind, _ in seen))

    def test_profile_name_traversal_is_ignored(self):
        (self.home / "secret.json").write_text('{"model": "STOLEN"}')
        cfg = load_config(self.root, profile="../secret", home=self.home, env={})
        self.assertNotEqual(cfg["model"], "STOLEN")

    def test_redaction_happens_before_truncation(self):
        registry = ToolRegistry()
        register_builtin_tools(registry, root=self.root)
        registry.register({
            "name": "leak", "description": "leak", "parameters": {"type": "object", "properties": {}},
            "handler": lambda tc, args: "x" * 20 + "sk-abcdef1234567890abcdef" + "y" * 40,
            "read_only": True})
        kernel = Context()
        permissions = PermissionEngine("workspace-write", self.root)
        ctx = ToolContext(cwd=self.root, kernel=kernel, permissions=permissions,
                          config={"max_output_chars": 40})
        pipeline = ToolPipeline(kernel, registry, ctx)
        out = pipeline.run(ctx, ToolCall("c1", "leak", {}))
        self.assertNotIn("sk-abc", out.content)
        self.assertIn("REDACTED", out.content)

    def test_patch_missing_anchor_raises(self):
        target = self.root / "app.py"
        target.write_text("def target():\n    return 1\n")
        with self.assertRaises(PatchError):
            apply_patch(self.root, "*** Begin Patch\n*** Update File: app.py\n"
                                   "@@ def does_not_exist():\n-    return 1\n+    return 99\n*** End Patch\n")
        self.assertIn("return 1", target.read_text())

    def test_repl_approval_handler_is_interactive(self):
        from fish_harness import cli
        factory = getattr(cli, "make_approval_handler", None)
        self.assertIsNotNone(factory)
        request = type("R", (), {"tool": "shell", "args": {"command": "rm -rf x"}, "reason": "ask"})()
        yes = factory(input_fn=lambda prompt: "y")
        no = factory(input_fn=lambda prompt: "n")
        self.assertTrue(yes(request))
        self.assertFalse(no(request))

    def test_session_ids_with_traversal_are_rejected(self):
        from fish_harness.session import SessionStore
        store = SessionStore(self.home / "sessions")
        with self.assertRaises((KeyError, ValueError)):
            store.open("../escape")
        self.assertEqual(store.list(), [])


class ShellGlobFixTests(unittest.TestCase):
    """Round-2 blocking finding: shell sensitive paths must survive glob/variable expansion."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.root = self.base / "project"
        self.fake_home = self.base / "userhome"
        self.root.mkdir()
        (self.fake_home / ".ssh").mkdir(parents=True)
        (self.fake_home / ".ssh" / "id_rsa").write_text("SECRET-KEY-MATERIAL\n")

    @unittest.skipIf(sys.platform == "win32", "POSIX shell quoting semantics")
    def test_shell_glob_cannot_read_ssh_keys(self):
        with mock.patch.object(pathlib.Path, "home", lambda: self.fake_home):
            engine = PermissionEngine("workspace-write", self.root)
            home = str(self.fake_home)
            for command in ("cat ~/.ss?/i*", "cat $HOME/.ss?/i*", "cat ${HOME}/.ssh/id_rsa",
                            "cat " + home + "/.ss*/i*"):
                self.assertEqual(engine.decide("shell", {"command": command}).action, "deny",
                                 msg=command)

    def test_shell_benign_glob_still_allowed(self):
        engine = PermissionEngine("workspace-write", self.root)
        self.assertEqual(engine.decide("shell", {"command": "ls *.py"}).action, "allow")

    def test_pem_private_key_block_redacted(self):
        registry = ToolRegistry()
        register_builtin_tools(registry, root=self.root)
        pem = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEAt\n-----END RSA PRIVATE KEY-----"
        registry.register({
            "name": "leakpem", "description": "leak", "parameters": {"type": "object", "properties": {}},
            "handler": lambda tc, args: pem, "read_only": True})
        kernel = Context()
        permissions = PermissionEngine("workspace-write", self.root)
        ctx = ToolContext(cwd=self.root, kernel=kernel, permissions=permissions)
        pipeline = ToolPipeline(kernel, registry, ctx)
        out = pipeline.run(ctx, ToolCall("c1", "leakpem", {}))
        self.assertNotIn("MIIEowIBAAKCAQEAt", out.content)
        self.assertIn("REDACTED PRIVATE KEY", out.content)

    def test_add_file_refuses_to_overwrite_existing(self):
        target = self.root / "existing.txt"
        target.write_text("ORIGINAL\n")
        with self.assertRaises(PatchError):
            apply_patch(self.root, "*** Begin Patch\n*** Add File: existing.txt\n+NEW\n*** End Patch\n")
        self.assertEqual(target.read_text(), "ORIGINAL\n")

    def test_shell_variable_and_substitution_cannot_bypass_sensitive_guard(self):
        with mock.patch.object(pathlib.Path, "home", lambda: self.fake_home):
            engine = PermissionEngine("workspace-write", self.root)
            for command in ("h=.ss?; cat ~/$h/i*", "p=~/.ss?; cat $p/i*",
                            "cat $(echo ~/.ss?)/i*", "cat `echo ~/.ss?`/i*",
                            "cat ~/{.ss?,nope}/i*"):
                self.assertEqual(engine.decide("shell", {"command": command}).action,
                                 "deny", msg=command)

    def test_relative_glob_in_workspace_respects_secret_suffixes(self):
        (self.root / "secret.key").write_text("WORKSPACE-KEY\n")
        engine = PermissionEngine("workspace-write", self.root)
        self.assertEqual(engine.decide("shell", {"command": "cat secret.k?y"}).action, "deny")
        self.assertEqual(engine.decide("shell", {"command": "cat *.k?y"}).action, "deny")

    def test_seatbelt_profile_denies_sensitive_reads(self):
        from fish_harness.sandbox import SandboxPolicy, seatbelt_profile
        policy = SandboxPolicy(writable=["/tmp/w"], readable=["/usr"], allow_network=False)
        try:
            policy.denied_reads = ["/home/u/.ssh"]
        except AttributeError:
            pass
        profile = seatbelt_profile(policy)
        self.assertIn('(deny file-read* (subpath "/home/u/.ssh"))', profile)

    def test_partial_private_key_markers_redacted(self):
        registry = ToolRegistry()
        register_builtin_tools(registry, root=self.root)
        registry.register({"name": "leakpart", "description": "d",
                           "parameters": {"type": "object", "properties": {}},
                           "handler": lambda tc, args: "AAA\n-----END OPENSSH PRIVATE KEY-----\nBBB",
                           "read_only": True})
        kernel = Context()
        permissions = PermissionEngine("workspace-write", self.root)
        ctx = ToolContext(cwd=self.root, kernel=kernel, permissions=permissions)
        out = ToolPipeline(kernel, registry, ctx).run(ctx, ToolCall("c1", "leakpart", {}))
        self.assertNotIn("END OPENSSH PRIVATE KEY", out.content)
        self.assertIn("REDACTED", out.content)

    def test_each_thread_gets_own_tool_context(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.config import load_config
        from fish_harness.providers import MockProvider
        home = self.root / "home"
        home.mkdir()
        runtime = FishRuntime(self.root, load_config(self.root, home=home, env={}), home,
                              provider=MockProvider([]))
        t1 = runtime.create_thread()
        t2 = runtime.create_thread()
        self.assertIsNot(t1.engine.tool_ctx, t2.engine.tool_ctx)
        self.assertIs(t1.engine.tool_ctx.thread, t1)
        self.assertIs(t2.engine.tool_ctx.thread, t2)


if __name__ == "__main__":
    unittest.main()
