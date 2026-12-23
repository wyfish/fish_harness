"""r84: desktop SSE resume hooks, skills diff/update/strict/index budget,
release pipeline (version/changelog/SBOM), error redaction, persistence
housekeeping, and active-run job scanning."""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


class SkillsRoiTests(unittest.TestCase):
    def test_index_text_compacts_pack_members_within_budget(self):
        from fish_harness.skills import SkillLibrary
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp) / "skills"
            pack = base / "bigpack"
            pack.mkdir(parents=True)
            (pack / "SKILL.md").write_text(
                "---\nname: bigpack\ndescription: A large pack of test skills for budget checks\n---\nbody\n",
                encoding="utf-8")
            for index in range(30):
                member = pack / f"member-{index:02d}"
                member.mkdir()
                (member / "SKILL.md").write_text(
                    f"---\nname: member-{index:02d}\ndescription: member description {index}\n---\nbody\n",
                    encoding="utf-8")
            library = SkillLibrary([base])
            text = library.index_text(max_chars=420)
            self.assertLessEqual(len(text), 420)
            self.assertIn("bigpack (pack, 30 skills)", text)
            self.assertIn("more", text)
            full = library.index_text()
            self.assertIn("member-29", full)

    def test_verify_strict_flags_unregistered_skills(self):
        from fish_harness.skill_manager import ProjectSkillManager
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            project = pathlib.Path(tmp) / "proj"
            stray = project / "skills" / "stray-skill"
            stray.mkdir(parents=True)
            (stray / "SKILL.md").write_text(
                "---\nname: stray-skill\ndescription: not registered\n---\nbody\n",
                encoding="utf-8")
            manager = ProjectSkillManager(project, home=pathlib.Path(tmp) / "home")
            lenient = manager.verify()
            self.assertTrue(lenient["ok"])
            self.assertIn("stray-skill", lenient["unregistered"])
            strict = manager.verify(strict=True)
            self.assertFalse(strict["ok"])
            self.assertTrue(any("unregistered" in item["issue"] for item in strict["issues"]))

    def test_pack_diff_dry_run_and_update(self):
        from fish_harness.skill_manager import ProjectSkillManager
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            source = base / "pack-src"
            (source / "member-a").mkdir(parents=True)
            (source / "SKILL.md").write_text(
                "---\nname: demo-pack\ndescription: demo pack\nversion: 1.0.0\n---\nbody\n",
                encoding="utf-8")
            (source / "member-a" / "SKILL.md").write_text(
                "---\nname: member-a\ndescription: member a\n---\nbody\n", encoding="utf-8")
            project = base / "proj"
            manager = ProjectSkillManager(project, home=base / "home")
            dry = manager.sync_pack(source, "demo-pack", dry_run=True, force=True)
            self.assertTrue(dry["dry_run"])
            self.assertFalse((project / "skills" / "demo-pack").exists())
            self.assertEqual(dry["diff"]["counts"]["added"], 2)
            first = manager.sync_pack(source, "demo-pack", force=True)
            self.assertFalse(first.get("dry_run"))
            self.assertEqual(first["diff"]["counts"]["added"], 2)
            self.assertTrue(manager.verify(hashes=True)["ok"])
            # Modify the source, inspect the diff, then update in place.
            (source / "SKILL.md").write_text(
                "---\nname: demo-pack\ndescription: demo pack\nversion: 1.1.0\n---\nbody v2\n",
                encoding="utf-8")
            (source / "NEW.txt").write_text("new file\n", encoding="utf-8")
            diff = manager.diff_pack(source, "demo-pack")
            self.assertEqual(diff["added"], ["NEW.txt"])
            self.assertEqual(diff["changed"], ["SKILL.md"])
            updated = manager.update("demo-pack")
            self.assertEqual(updated["kind"], "pack")
            self.assertEqual(updated["diff"]["counts"]["changed"], 1)
            installed = (project / "skills" / "demo-pack" / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("body v2", installed)
            self.assertTrue((project / "skills" / "demo-pack" / "NEW.txt").is_file())
            self.assertTrue(manager.verify(hashes=True)["ok"])

    def test_created_skill_update_rejected(self):
        from fish_harness.skill_manager import ProjectSkillManager
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            project = pathlib.Path(tmp) / "proj"
            manager = ProjectSkillManager(project, home=pathlib.Path(tmp) / "home")
            manager.create("local-only", "desc", "body")
            with self.assertRaises(ValueError):
                manager.update("local-only")


class SessionAndJobTests(unittest.TestCase):
    def test_fsync_env_toggle_and_corrupt_cleanup(self):
        from fish_harness.session import SessionStore
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = pathlib.Path(tmp) / "sessions"
            old_value = os.environ.get("FISH_SESSION_FSYNC")
            os.environ["FISH_SESSION_FSYNC"] = "0"
            try:
                store = SessionStore(root)
                log = store.create(cwd=tmp, model="m")
                log.append("user_message", text="hello")
                reopened = store.open(log.session_id)
                self.assertEqual(reopened.events[-1].data.get("text"), "hello")
            finally:
                if old_value is None:
                    os.environ.pop("FISH_SESSION_FSYNC", None)
                else:
                    os.environ["FISH_SESSION_FSYNC"] = old_value
            stale = root / "old.jsonl.corrupt"
            fresh = root / "new.jsonl.corrupt"
            stale.write_text("old", encoding="utf-8")
            fresh.write_text("new", encoding="utf-8")
            old_time = time.time() - 40 * 86400
            os.utime(stale, (old_time, old_time))
            removed = store.cleanup_corrupt(max_age_days=30)
            self.assertEqual(removed, ["old.jsonl.corrupt"])
            self.assertFalse(stale.exists())
            self.assertTrue(fresh.exists())

    def _write_job(self, home, job_id, session_id, status, created_at):
        jobs = home / "turn_jobs"
        jobs.mkdir(parents=True, exist_ok=True)
        meta = {"id": job_id, "session_id": session_id, "status": status, "reply": "",
                "error": "", "pid": os.getppid(), "created_at": created_at,
                "event_counter": 0, "trace_id": "t"}
        (jobs / f"{job_id}.json").write_text(json.dumps(meta), encoding="utf-8")
        (jobs / f"{job_id}.events.jsonl").write_text("", encoding="utf-8")

    def test_latest_for_session_skips_terminal_newest_job(self):
        from fish_harness import desktop_api
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            home = pathlib.Path(tmp)
            self._write_job(home, "old-running", "sess-scan", "running", 100.0)
            self._write_job(home, "new-done", "sess-scan", "completed", 200.0)
            manager = desktop_api._TURN_JOBS
            old_jobs = dict(manager._jobs)
            manager._jobs = {}
            self.addCleanup(lambda: setattr(manager, "_jobs", old_jobs))
            snapshot = manager.latest_for_session("sess-scan", home=home)
            self.assertIsNotNone(snapshot)
            self.assertEqual(snapshot["job_id"], "old-running")


class ReleasePipelineTests(unittest.TestCase):
    def test_release_check_and_bump(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import release
        report = release.check(ROOT)
        self.assertTrue(report["ok"], report["issues"])
        self.assertEqual(release.bump_version("0.2.0", "patch"), "0.2.1")
        self.assertEqual(release.bump_version("0.2.9", "minor"), "0.3.0")
        self.assertEqual(release.bump_version("0.9.9", "major"), "1.0.0")
        with self.assertRaises(ValueError):
            release.bump_version("v1", "patch")

    def test_release_prepare_updates_version_and_changelog(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import release
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = pathlib.Path(tmp)
            (root / "docs").mkdir()
            (root / "apps" / "desktop").mkdir(parents=True)
            (root / "pyproject.toml").write_text('[project]\nversion = "0.1.0"\n', encoding="utf-8")
            (root / "apps" / "desktop" / "package.json").write_text(
                json.dumps({"name": "demo", "version": "0.1.0"}) + "\n", encoding="utf-8")
            (root / "docs" / "CHANGELOG.md").write_text(
                "# CHANGELOG\n\n## 0.1.0 — 2026-01-01\n\n- init\n", encoding="utf-8")
            (root / "README.md").write_text("See docs/CHANGELOG.md\n", encoding="utf-8")
            dry = release.prepare(root, "0.2.0", notes="line one\nline two",
                                  date="2026-12-24", dry_run=True)
            self.assertTrue(dry["dry_run"])
            self.assertIn("0.1.0", (root / "pyproject.toml").read_text(encoding="utf-8"))
            result = release.prepare(root, "0.2.0", notes="line one\nline two", date="2026-12-24")
            self.assertEqual(result["version"], "0.2.0")
            self.assertIn('version = "0.2.0"', (root / "pyproject.toml").read_text(encoding="utf-8"))
            package = json.loads((root / "apps" / "desktop" / "package.json").read_text(encoding="utf-8"))
            self.assertEqual(package["version"], "0.2.0")
            changelog = (root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
            self.assertIn("## 0.2.0 — 2026-12-24", changelog)
            self.assertIn("- line one", changelog)
            self.assertLess(changelog.index("## 0.2.0"), changelog.index("## 0.1.0"))
            self.assertTrue(release.check(root)["ok"])

    def test_sbom_includes_transitive_deps_and_docs_split(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import sbom
        data = sbom.build_sbom()
        components = data["components"]
        names = {item["name"] for item in components}
        self.assertIn("electron", names)
        self.assertGreater(len(components), 50)
        self.assertTrue(all(item["purl"].startswith("pkg:") for item in components))
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("## r80 — core audit", readme)
        self.assertIn("docs/CHANGELOG.md", readme)
        changelog = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
        for heading in ("## r80 — core audit", "## r83 — 综合加固"):
            self.assertIn(heading, changelog)

    def test_desktop_sse_resume_wiring(self):
        api_ts = (ROOT / "apps" / "desktop" / "src" / "api.ts").read_text(encoding="utf-8")
        self.assertIn("export function parseSseFrame", api_ts)
        self.assertIn("since=${cursor}", api_ts)
        self.assertIn("_sse_id", api_ts)
        chat = (ROOT / "apps" / "desktop" / "src" / "Chat.tsx").read_text(encoding="utf-8")
        self.assertIn("activeRunAbortRef", chat)
        self.assertIn("activeController.abort()", chat)


class ErrorClosureTests(unittest.TestCase):
    def test_redact_text_strips_secret_tokens(self):
        from fish_harness.errors import redact_text
        cleaned = redact_text("boom sk-abcdefghijklmnop and Bearer abcdefghijklmnop")
        self.assertNotIn("sk-abcdefghijklmnop", cleaned)
        self.assertNotIn("abcdefghijklmnop", cleaned)

    def test_engine_error_event_is_redacted(self):
        from fish_harness.agent import FishAgent
        from fish_harness.types import UserInput

        class BoomProvider:
            name = "boom"
            model = "boom"

            def complete(self, *args, **kwargs):
                raise RuntimeError("upstream failed sk-abcdefghijklmnop")

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            home.mkdir()
            work = base / "work"
            work.mkdir()
            agent = FishAgent.create(cwd=str(work), home=str(home),
                                     config={"provider": "boom", "model": "boom"},
                                     provider=BoomProvider())
            try:
                agent.thread.submit(UserInput("hi"))
                agent.thread.wait_idle(timeout=10)
                from fish_harness.session import SessionStore
                log = SessionStore(home / "sessions").open(agent.thread.session_id)
                errors = [event for event in log.events if event.type == "error"]
                self.assertTrue(errors)
                blob = json.dumps(errors[0].data, ensure_ascii=False)
                self.assertNotIn("sk-abcdefghijklmnop", blob)
                self.assertIn("sk-REDACTED", blob)
            finally:
                agent.close()

    def test_provider_http_error_drops_exception_chain(self):
        import traceback
        from fish_harness.providers import OpenAICompatProvider

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                self.rfile.read(length)
                body = b'{"error":"invalid api_key sk-secretsecretsecret123"}'
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        provider = OpenAICompatProvider(f"http://127.0.0.1:{server.server_address[1]}", "sk", "m",
                                        max_retries=0)
        with self.assertRaises(RuntimeError) as ctx:
            provider.complete([{"role": "user", "content": "hi"}], [])
        self.assertIsNone(ctx.exception.__cause__)
        rendered = "".join(traceback.format_exception(type(ctx.exception), ctx.exception,
                                                      ctx.exception.__traceback__))
        self.assertNotIn("sk-secretsecretsecret123", rendered)


if __name__ == "__main__":
    unittest.main()
