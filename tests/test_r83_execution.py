"""r83: skills hashes/index visibility, persistence hardening, tool safety,
error semantics, subagent inheritance, provider stream errors, desktop SSE
resume hooks, SBOM + release docs."""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


class SkillsRoiTests(unittest.TestCase):
    def test_index_text_groups_pack_and_lists_all_skills(self):
        from fish_harness.skills import SkillLibrary
        library = SkillLibrary([ROOT / "skills"])
        text = library.index_text()
        self.assertLessEqual(len(text), 2000)
        self.assertIn("software-development (pack", text)
        for name in ("lean-disciplined-execution", "dual-review", "final-verification",
                     "claw-inspired-operator"):
            self.assertIn(name, text)

    def test_verify_hashes_detects_tampering(self):
        from fish_harness.skill_manager import ProjectSkillManager
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            project = base / "proj"
            project.mkdir()
            mgr = ProjectSkillManager(project, home=base / "home")
            mgr.create("hash-skill", "desc", "body")
            self.assertTrue(mgr.verify(hashes=True)["ok"])
            target = project / "skills" / "hash-skill" / "SKILL.md"
            target.write_text(target.read_text(encoding="utf-8") + "\nedited\n", encoding="utf-8")
            report = mgr.verify(hashes=True)
            self.assertFalse(report["ok"])
            self.assertTrue(any("sha256 mismatch" in item["issue"] for item in report["issues"]))

    def test_repo_skills_verify_with_hashes(self):
        from fish_harness.skill_manager import ProjectSkillManager
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            report = ProjectSkillManager(ROOT, home=tmp).verify(hashes=True)
        self.assertTrue(report["ok"], report["issues"][:5])
        self.assertGreaterEqual(report["skills"], 69)


class SessionPersistenceTests(unittest.TestCase):
    def test_damaged_only_file_is_repaired_before_append(self):
        from fish_harness.session import SessionStore
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            store = SessionStore(base / "sessions")
            sid = "damaged-empty"
            path = base / "sessions" / f"{sid}.jsonl"
            path.write_text('{"seq": 1, "ts"', encoding="utf-8")  # torn line only
            log = store.open(sid)
            self.assertEqual(log.events, [])
            content = path.read_text(encoding="utf-8")
            self.assertEqual(content, "")
            self.assertTrue((base / "sessions" / f"{sid}.jsonl.corrupt").is_file())
            log.append("user_message", text="after repair")
            reopened = store.open(sid)
            self.assertEqual([e.type for e in reopened.events], ["user_message"])

    def test_thread_stop_end_seed_is_idempotent(self):
        from fish_harness.agent import FishAgent
        from fish_harness.providers import EchoProvider
        from fish_harness.types import UserInput
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            home.mkdir()
            project = base / "work"
            project.mkdir()
            agent = FishAgent.create(cwd=str(project), home=str(home),
                                     config={"provider": "echo", "model": "echo"},
                                     provider=EchoProvider())
            try:
                agent.thread.submit(UserInput("hi"))
                agent.thread.wait_idle(timeout=10)
                agent.thread.stop()
                agent.thread.stop()
                sid = agent.thread.session_id
                from fish_harness.session import SessionStore
                log = SessionStore(home / "sessions").open(sid)
                seeds = [e for e in log.events if e.type == "session/end-seed"]
                self.assertEqual(len(seeds), 1)
            finally:
                agent.close()


class StreamJobRoiTests(unittest.TestCase):
    def _write_job(self, home, job_id, session_id, status, reply=""):
        jobs = home / "turn_jobs"
        jobs.mkdir(parents=True, exist_ok=True)
        meta = {"id": job_id, "session_id": session_id, "status": status, "reply": reply,
                "error": "", "pid": os.getppid(), "created_at": time.time(),
                "event_counter": 1, "trace_id": "t-1"}
        (jobs / f"{job_id}.json").write_text(json.dumps(meta), encoding="utf-8")
        events = [{"seq": 1, "ts": "2026-01-01T00:00:00Z", "type": "turn_started", "data": {}}]
        (jobs / f"{job_id}.events.jsonl").write_text(
            "\n".join(json.dumps(item) for item in events) + "\n", encoding="utf-8")
        return jobs

    def test_disk_job_cache_refreshes_on_meta_change(self):
        from fish_harness.stream_jobs import TurnJobManager
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            home = pathlib.Path(tmp)
            jobs = self._write_job(home, "job-refresh", "sess-r", "running")
            manager = TurnJobManager()
            first = manager.get("job-refresh", 0, home=home)
            self.assertEqual(first["status"], "running")
            # Another backend finishes the job on disk.
            meta = json.loads((jobs / "job-refresh.json").read_text(encoding="utf-8"))
            meta["status"] = "completed"
            meta["reply"] = "done later"
            time.sleep(0.01)
            (jobs / "job-refresh.json").write_text(json.dumps(meta), encoding="utf-8")
            second = manager.get("job-refresh", 0, home=home)
            self.assertEqual(second["status"], "completed")
            self.assertEqual(second["reply"], "done later")

    def test_latest_for_session_and_sse_cursor_frames(self):
        from fish_harness.stream_jobs import TurnJobManager
        from fish_harness import desktop_api
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            home = pathlib.Path(tmp)
            self._write_job(home, "job-active", "sess-active", "running")
            manager = desktop_api._TURN_JOBS
            old = dict(manager._jobs)
            manager._jobs = {}
            self.addCleanup(lambda: setattr(manager, "_jobs", old))
            snapshot = manager.latest_for_session("sess-active", home=home)
            self.assertIsNotNone(snapshot)
            self.assertEqual(snapshot["job_id"], "job-active")
            stream = desktop_api.run_event_stream("job-active", 0, home=home)
            first = next(stream)
            self.assertTrue(first.startswith("retry: 1000"))
            update = next(stream)
            self.assertIn("event: update", update)
            self.assertIn("\nid: ", update)
            # Job finishes on disk; the cached snapshot refreshes and the stream ends with done.
            jobs_dir = home / "turn_jobs"
            meta = json.loads((jobs_dir / "job-active.json").read_text(encoding="utf-8"))
            meta["status"] = "completed"
            meta["reply"] = "finished"
            time.sleep(0.01)
            (jobs_dir / "job-active.json").write_text(json.dumps(meta), encoding="utf-8")
            rest = []
            for chunk in stream:
                rest.append(chunk)
                if "event: done" in chunk or len(rest) > 20:
                    break
            self.assertTrue(any("event: done" in chunk and "\nid: " in chunk for chunk in rest),
                            rest[-3:])


class ToolsRoiTests(unittest.TestCase):
    def test_shell_cd_tracks_workdir_for_sensitive_globs(self):
        from fish_harness.permissions import shell_touches_sensitive
        self.assertTrue(shell_touches_sensitive("cd ~ && cat .ss?/id_rsa"))
        self.assertFalse(shell_touches_sensitive("cd /tmp && cat ok.txt"))
        self.assertTrue(shell_touches_sensitive("cd && cat .ssh/config"))

    def test_hooks_handler_failure_policy_and_invalid_matcher(self):
        from fish_harness.hooks import HookRunner
        runner = HookRunner({"hook_failure_policy": "block",
                             "hooks": [{"event": "pre_tool_use", "command": "echo hi",
                                        "matcher": "("}]})
        def boom(_data):
            raise RuntimeError("handler exploded")
        runner.on("pre_tool_use", boom)
        result = runner.run("pre_tool_use", {"tool": "shell", "command": "echo 1"})
        self.assertTrue(result.blocked)
        self.assertIn("handler error", result.reason)
        self.assertTrue(runner.matcher_errors)
        warn_runner = HookRunner({"hook_failure_policy": "warn"})
        warn_runner.on("pre_tool_use", boom)
        warned = warn_runner.run("pre_tool_use", {"tool": "shell"})
        self.assertFalse(warned.blocked)
        self.assertIn("handler error", warned.reason)

    def test_apply_patch_rolls_back_and_writes_are_atomic(self):
        from fish_harness.builtin_tools import apply_patch_tool, read_file, write_file
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            work = pathlib.Path(tmp)
            (work / "a.txt").write_text("one\n", encoding="utf-8")
            tc = SimpleNamespace(cwd=str(work), permissions=None, config={})
            bad_patch = ("*** Begin Patch\n"
                         "*** Update File: a.txt\n@@\n-one\n+two\n"
                         "*** Update File: missing.txt\n@@\n-x\n+y\n"
                         "*** End Patch")
            with self.assertRaises(Exception):
                apply_patch_tool(tc, {"patch": bad_patch})
            self.assertEqual((work / "a.txt").read_text(encoding="utf-8"), "one\n")
            write_file(tc, {"path": "big.txt", "content": "\n".join(f"line {i}" for i in range(20))})
            out = read_file(tc, {"path": "big.txt"})
            self.assertIn("line 0", out)
            limited = SimpleNamespace(cwd=str(work), permissions=None,
                                      config={"read_file_max_chars": 30})
            truncated = read_file(limited, {"path": "big.txt"})
            self.assertIn("truncated", truncated)
            self.assertLess(len(truncated), 200)

    def test_shell_timeout_returns_bounded_error(self):
        from fish_harness.builtin_tools import shell
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tc = SimpleNamespace(cwd=tmp, permissions=None, config={"shell_max_output_chars": 1000})
            output, is_error = shell(tc, {"command": f"{sys.executable} -c \"import time; time.sleep(5)\"",
                                          "timeout": 1})
            self.assertTrue(is_error)
            self.assertIn("timeout after", output)


class ErrorSemanticsTests(unittest.TestCase):
    def test_approval_policy_never_denies_ask(self):
        from fish_harness.permissions import PermissionEngine
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            engine = PermissionEngine(mode="workspace-write", root=tmp, approval_policy="never")
            verdict = engine.decide("shell", {"command": "rm -rf x"})
            self.assertEqual(verdict.action, "deny")
            self.assertIn("never", verdict.reason)

    def test_requires_approval_tool_asks_and_denies_without_handler(self):
        from fish_harness.kernel import Context
        from fish_harness.permissions import PermissionEngine
        from fish_harness.tools import ToolContext, ToolPipeline, ToolRegistry
        from fish_harness.types import ToolCall
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            registry = ToolRegistry()
            registry.register({"name": "dangerous", "description": "d", "parameters": {},
                               "handler": lambda tc, args: "ran", "requires_approval": True})
            kernel = Context()
            permissions = PermissionEngine(mode="workspace-write", root=tmp)
            tc = ToolContext(cwd=tmp, kernel=kernel, permissions=permissions)
            pipeline = ToolPipeline(kernel, registry, tc)
            out = pipeline.run(tc, ToolCall("c1", "dangerous", {}))
            self.assertTrue(out.is_error)
            self.assertIn("denied", out.content)

    def test_classify_error_redacts_secrets(self):
        from fish_harness.errors import classify_error
        info = classify_error(RuntimeError("provider HTTP 401: invalid key sk-abcdefghijklmnop"))
        self.assertNotIn("sk-abcdefghijklmnop", info["technical"])
        self.assertIn("sk-REDACTED", info["technical"])

    def _serve(self, handler_cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        return server.server_address[1]

    def test_provider_sse_error_event_raises(self):
        from fish_harness.providers import OpenAICompatProvider

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                self.rfile.read(length)
                body = (
                    b'data: {"choices":[{"delta":{"content":"hi"}}]}\n\n'
                    b'data: {"error":{"message":"upstream boom"}}\n\n'
                    b'data: [DONE]\n\n')
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        port = self._serve(Handler)
        provider = OpenAICompatProvider(f"http://127.0.0.1:{port}", "sk", "m", max_retries=0)
        with self.assertRaises(RuntimeError) as ctx:
            provider.complete_stream([{"role": "user", "content": "hi"}], [])
        self.assertIn("provider stream error", str(ctx.exception))

    def test_max_tokens_for_chat_and_provider_error_redaction(self):
        from fish_harness.providers import OpenAICompatProvider
        captured = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length)
                captured["body"] = json.loads(raw.decode("utf-8"))
                if captured.get("fail"):
                    data = b'{"error":"invalid api_key sk-secretsecretsecret123"}'
                    self.send_response(400)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                data = json.dumps({"choices": [{"message": {"content": "ok"},
                                                "finish_reason": "stop"}],
                                   "usage": {}}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        port = self._serve(Handler)
        provider = OpenAICompatProvider(f"http://127.0.0.1:{port}", "sk", "m",
                                        max_tokens=123, max_retries=0)
        response = provider.complete([{"role": "user", "content": "hi"}], [])
        self.assertEqual(response.text, "ok")
        self.assertEqual(captured["body"].get("max_tokens"), 123)
        captured["fail"] = True
        with self.assertRaises(RuntimeError) as ctx:
            provider.complete([{"role": "user", "content": "hi"}], [])
        self.assertNotIn("sk-secretsecretsecret123", str(ctx.exception))


class CollaborationAndSubagentTests(unittest.TestCase):
    def test_collab_concurrent_sends_and_inbox_identity(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.collab import CollabStore
        from fish_harness.providers import EchoProvider
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            store = CollabStore(base)
            def sender(index):
                for step in range(5):
                    store.send("peer", f"m-{index}-{step}", sender=f"a{index}")
            threads = [threading.Thread(target=sender, args=(i,)) for i in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            rows = store.inbox("peer", include_read=True, limit=100)
            self.assertEqual(len(rows), 20)

            home = base / "home"
            home.mkdir()
            project = base / "work"
            project.mkdir()
            runtime = FishRuntime(str(project), {"provider": "echo", "model": "echo"},
                                  home, provider=EchoProvider())
            try:
                tool = runtime.registry.get("agent_bus")
                self.assertIsNotNone(tool)
                with self.assertRaises(ValueError):
                    tool.handler(runtime.tool_ctx, {"action": "inbox", "to": "someone-else"})
            finally:
                runtime.mcp.close_all()

    def test_subagent_role_tools_and_inherited_prompt(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.providers import MockProvider, ProviderResponse
        from fish_harness.subagents import SubagentManager
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            home.mkdir()
            project = base / "work"
            project.mkdir()
            (project / "AGENTS.md").write_text("PROJECT-RULE-XYZ: always test.\n", encoding="utf-8")
            captured = []

            def reply(messages, tools):
                captured.append(messages)
                return ProviderResponse(text='{"summary":"done","verification":["looked"]}')

            runtime = FishRuntime(str(project), {"provider": "mock", "model": "mock"},
                                  home, provider=MockProvider(reply))
            try:
                session = runtime.sessions.create(cwd=str(project), model="mock")
                runtime.session_id = session.session_id
                runtime.goal_store.set_goal(session.session_id, "INHERITED-GOAL-XYZ")
                # give the child a skill from a project skills directory
                skills = runtime.cwd / "skills" / "demo-skill"
                skills.mkdir(parents=True)
                (skills / "SKILL.md").write_text(
                    "---\nname: demo-skill\ndescription: DEMO-SKILL-DESC\n---\nbody\n",
                    encoding="utf-8")
                runtime.skills = __import__("fish_harness.skills", fromlist=["SkillLibrary"]).SkillLibrary(
                    [runtime.cwd / "skills", runtime.home / "skills"])
                manager = SubagentManager(runtime)
                reviewer_tools = manager._filtered_names("reviewer")
                self.assertIn("shell", reviewer_tools)
                self.assertIn("plan", reviewer_tools)
                self.assertIn("goal", reviewer_tools)
                self.assertIn("agent_bus", reviewer_tools)
                scout_tools = manager._filtered_names("scout")
                self.assertNotIn("shell", scout_tools)
                result = manager.run_sync({"goal": "verify inherited context", "role": "reviewer",
                                           "timeout": 15}, parent_session_id=session.session_id)
                self.assertIn(result.status, ("completed", "contract_failed"), result.summary)
                self.assertTrue(captured)
                system_text = "\n".join(str(m.get("content", "")) for m in captured[0]
                                        if isinstance(m, dict) and m.get("role") == "system")
                self.assertIn("PROJECT-RULE-XYZ", system_text)
                self.assertIn("INHERITED-GOAL-XYZ", system_text)
                self.assertIn("DEMO-SKILL-DESC", system_text)
            finally:
                runtime.mcp.close_all()


class ReleaseRoiTests(unittest.TestCase):
    def test_sbom_script_and_docs_split(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import sbom
        data = sbom.build_sbom()
        self.assertEqual(data["bomFormat"], "CycloneDX")
        names = {item["name"] for item in data["components"]}
        self.assertIn("electron", names)
        self.assertTrue((ROOT / "docs" / "CHANGELOG.md").is_file())
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("docs/CHANGELOG.md", readme)
        self.assertLess(len(readme), 40000)
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("scripts/manage_skills.py verify --hashes", ci)
        self.assertIn("scripts/sbom.py", ci)


if __name__ == "__main__":
    unittest.main()
