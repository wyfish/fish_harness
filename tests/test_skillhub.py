"""T13: skill hub (install local/zip/url/tap, lock ledger, audit, taps) tests."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import sys
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

try:
    from fish_harness import skillhub  # type: ignore
except Exception:  # pragma: no cover - RED phase
    skillhub = None


def make_skill(directory: pathlib.Path, name: str, description: str = "demo skill",
               body: str = "Do the thing.", extra: dict | None = None) -> pathlib.Path:
    directory.mkdir(parents=True, exist_ok=True)
    text = f"---\nname: {name}\ndescription: {description}\nversion: 1.0.0\n---\n\n{body}\n"
    (directory / "SKILL.md").write_text(text, encoding="utf-8")
    for rel, content in (extra or {}).items():
        target = directory / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return directory


def make_zip(path: pathlib.Path, entries: dict, symlinks: tuple = ()) -> pathlib.Path:
    with zipfile.ZipFile(path, "w") as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
        for link in symlinks:
            info = zipfile.ZipInfo(link)
            info.external_attr = (0o120777 << 16)
            zf.writestr(info, "/etc/passwd")
    return path


class SkillHubTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()
        self.src = self.base / "src"

    def tearDown(self):
        self._tmp.cleanup()

    def test_install_local_dir_lock_and_library(self):
        self.assertIsNotNone(skillhub, "skillhub module missing")
        make_skill(self.src / "foo", "my-skill", extra={"references/a.md": "ref"})
        hub = skillhub.SkillHub(self.home, self.project)
        rec = hub.install(str(self.src / "foo"))
        self.assertEqual(rec["name"], "my-skill")
        self.assertTrue((self.home / "skills" / "my-skill" / "SKILL.md").is_file())
        self.assertEqual(sorted(rec["files"]), ["SKILL.md", "references/a.md"])
        lock = json.loads((self.home / "skills" / ".hub" / "lock.json").read_text())
        self.assertIn("my-skill", lock["installed"])
        self.assertEqual(lock["installed"]["my-skill"]["content_hash"], rec["content_hash"])
        lib = hub.library()
        self.assertEqual(lib.get("my-skill").description, "demo skill")
        self.assertEqual(len(hub.list_installed()), 1)
        self.assertTrue(hub.audit()["ok"])
        with self.assertRaises(FileExistsError):
            hub.install(str(self.src / "foo"))
        hub.install(str(self.src / "foo"), force=True)

    def test_install_zip_and_reject_traversal_or_symlink(self):
        self.assertIsNotNone(skillhub, "skillhub module missing")
        good = make_zip(self.base / "good.zip", {
            "SKILL.md": "---\nname: zipped\ndescription: from zip\n---\n\nbody\n",
            "scripts/run.sh": "echo ok\n"})
        hub = skillhub.SkillHub(self.home, self.project)
        rec = hub.install(str(good))
        self.assertEqual(rec["name"], "zipped")
        self.assertIn("scripts/run.sh", rec["files"])
        evil = make_zip(self.base / "evil.zip", {
            "SKILL.md": "---\nname: evil\ndescription: x\n---\n\nb\n",
            "../escape.txt": "bad"})
        with self.assertRaises(ValueError):
            hub.install(str(evil))
        self.assertFalse((self.base / "escape.txt").exists())
        link_zip = make_zip(self.base / "link.zip", {
            "SKILL.md": "---\nname: linked\ndescription: x\n---\n\nb\n"}, symlinks=("link",))
        with self.assertRaises(ValueError):
            hub.install(str(link_zip))

    def test_install_from_url(self):
        self.assertIsNotNone(skillhub, "skillhub module missing")
        body = "---\nname: remote-skill\ndescription: from url\n---\n\nremote body\n"

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                return

            def do_GET(self):  # noqa: N802
                data = body.encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            hub = skillhub.SkillHub(self.home, self.project)
            rec = hub.install(f"http://127.0.0.1:{port}/SKILL.md")
            self.assertEqual(rec["name"], "remote-skill")
            self.assertIn("remote body", hub.library().get("remote-skill").body)
        finally:
            server.shutdown()
            server.server_close()

    def test_update_uninstall_and_audit_tamper(self):
        self.assertIsNotNone(skillhub, "skillhub module missing")
        make_skill(self.src / "foo", "my-skill")
        hub = skillhub.SkillHub(self.home, self.project)
        hub.install(str(self.src / "foo"))
        installed = self.home / "skills" / "my-skill" / "SKILL.md"
        installed.write_text("tampered", encoding="utf-8")
        report = hub.audit()
        self.assertFalse(report["ok"])
        self.assertIn("my-skill", report["mismatched"])
        hub.update("my-skill")
        self.assertTrue(hub.audit()["ok"])
        self.assertTrue(hub.uninstall("my-skill"))
        self.assertIsNone(hub.library().get("my-skill"))
        self.assertFalse(hub.uninstall("my-skill"))

    def test_guard_rejects_private_key_and_invalid_names(self):
        self.assertIsNotNone(skillhub, "skillhub module missing")
        hub = skillhub.SkillHub(self.home, self.project)
        leaky = make_skill(self.src / "leaky", "leaky", extra={
            "references/secret.txt": "-----BEGIN RSA PRIVATE KEY-----\nabc\n"})
        with self.assertRaises(ValueError):
            hub.install(str(leaky))
        bad_name = make_skill(self.src / "bad", "../evil")
        with self.assertRaises(ValueError):
            hub.install(str(bad_name))
        empty = self.src / "empty"; empty.mkdir()
        with self.assertRaises(ValueError):
            hub.install(str(empty))

    def test_taps_search_and_install(self):
        self.assertIsNotNone(skillhub, "skillhub module missing")
        tap_dir = self.base / "tap"
        make_skill(tap_dir / "tap-skill", "tap-skill", description="from the tap")
        (tap_dir / "index.json").write_text(json.dumps({
            "skills": [{"name": "tap-skill", "description": "from the tap", "path": "tap-skill"}]}))
        hub = skillhub.SkillHub(self.home, self.project)
        hub.tap_add("my-tap", str(tap_dir))
        self.assertIn("my-tap", hub.tap_list())
        hits = hub.search("tap-skill")
        self.assertTrue(any(h["source"] == "my-tap" for h in hits))
        rec = hub.install_from_tap("my-tap", "tap-skill")
        self.assertEqual(rec["name"], "tap-skill")
        self.assertEqual(rec["source"], "tap:my-tap:tap-skill")
        sources = {h["source"] for h in hub.search("tap-skill")}
        self.assertIn("installed", sources)
        hub.update("tap-skill")
        self.assertTrue(hub.audit()["ok"])
        self.assertTrue(hub.tap_remove("my-tap"))

    def test_cli_skills_commands(self):
        self.assertIsNotNone(skillhub, "skillhub module missing")
        from fish_harness import cli
        make_skill(self.src / "foo", "my-skill", description="cli skill")
        tap_dir = self.base / "tap2"
        make_skill(tap_dir / "tap-skill", "tap-skill", description="tap desc")
        (tap_dir / "index.json").write_text(json.dumps({
            "skills": [{"name": "tap-skill", "description": "tap desc", "path": "tap-skill"}]}))
        base_args = ["--home", str(self.home), "--cwd", str(self.project)]
        self.assertEqual(cli.main(["skills", "install", str(self.src / "foo")] + base_args), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["skills", "list"] + base_args), 0)
        self.assertIn("my-skill", out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["skills", "search", "my-skill", "--json"] + base_args), 0)
        self.assertEqual(json.loads(out.getvalue())[0]["name"], "my-skill")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["skills", "audit", "--json"] + base_args), 0)
        self.assertTrue(json.loads(out.getvalue())["ok"])
        self.assertEqual(cli.main(["skills", "taps", "add", "t2", str(tap_dir)] + base_args), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["skills", "taps", "list", "--json"] + base_args), 0)
        self.assertIn("t2", json.loads(out.getvalue()))
        self.assertEqual(cli.main(["skills", "tap-install", "t2", "tap-skill"] + base_args), 0)
        self.assertEqual(cli.main(["skills", "uninstall", "my-skill"] + base_args), 0)


if __name__ == "__main__":
    unittest.main()
