#!/usr/bin/env python3
"""L1.5 guard unit tests — drive the REAL production helper functions in
hermes-agent/model_tools.py (not a copy).

Run:  cd /Users/yuwang/.hermes/hermes-agent && ./venv/bin/python3 /tmp/test_guard_unit.py
"""
import sys, os, hashlib, importlib.util, tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

HERMES_DIR = os.environ.get("HERMES_AGENT_DIR") or os.path.expanduser("~/.hermes/hermes-agent")

def _load_guard_module():
    """Resolve the L1.5 guard wherever it currently lives.

    The guard ships as the ``l15-workflow-guard`` plugin (``pre_tool_call`` hook) since
    upstream split ``model_tools.py`` into ``tools/schemas.py`` + ``tools/calls.py``. A
    core-patched ``model_tools.py`` is still honoured if someone re-applied the
    historical patch, so this suite exercises the same decision chain either way.
    """
    sys.path.insert(0, HERMES_DIR)  # the suite also imports hermes_cli.config for its env stub
    plug = Path(os.environ.get("HERMES_HOME") or (Path.home() / ".hermes")) / "plugins/l15-workflow-guard/guard.py"
    if plug.exists():
        spec = importlib.util.spec_from_file_location("l15_plugin_guard", plug)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    import model_tools
    return model_tools


mt = _load_guard_module()

import unittest
from unittest.mock import patch

_scratch = Path(os.environ.get("TMPDIR", str(Path.home() / ".hermes/cache/scratch")))
_tmp = tempfile.TemporaryDirectory(prefix="guardtest_unit_", dir=_scratch)
TMP = Path(_tmp.name)

# Exercise the pack's real schema-2 issuer, not a test-side signing algorithm.
_spec = importlib.util.spec_from_file_location(
    "guard_unit_issuer", Path(__file__).resolve().parents[2] / "scripts/tool-guard.py")
assert _spec is not None and _spec.loader is not None
_issuer = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_issuer)


def _make_token(route="fast", secret="unit-secret", **overrides):
    data = {
        "route": route,
        "task": "t",
        "task_hash": hashlib.sha256(b"t").hexdigest()[:12],
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(TMP.resolve()),
        "version": "2",
        "router_engagement": "unit-engagement",
        "session_id": "unit-session",
    }
    data.update(overrides)
    with patch.dict(os.environ, {"HERMES_HOME": str(TMP / "hermes_home"),
                                 "HERMES_WORKFLOW_GUARD_SECRET": secret}):
        return _issuer._sign_lane_event(data)


class TestR1CdAwareResolution(unittest.TestCase):
    """R1: relative write targets resolve against BOTH host cwd and each cd dir."""

    def test_cd_relative_redirect_resolves_both(self):
        t = mt._resolve_terminal_write_targets("cd sub && echo x > f.py", str(TMP))
        resolved = {str(p) for p in t}
        self.assertIn(str((TMP / "f.py").resolve()), resolved)       # host cwd
        self.assertIn(str((TMP / "sub" / "f.py").resolve()), resolved)  # cd dir

    def test_plain_relative_redirect_resolves_against_cwd(self):
        t = mt._resolve_terminal_write_targets("echo x > out.txt", str(TMP))
        self.assertEqual([str((TMP / "out.txt").resolve())], [str(p) for p in t])

    def test_tilde_expansion(self):
        home = Path.home()
        t = mt._resolve_terminal_write_targets("echo x > ~/z.py", str(TMP))
        resolved = [str(p) for p in t]
        # Correct ~ expansion must be present.  (The generic absolute-path
        # fallback also emits a benign "/z.py" false positive — over-blocking,
        # not a bypass.)
        self.assertIn(str((home / "z.py").resolve()), resolved)


class TestP12CodeWriteTargets(unittest.TestCase):
    """P1-2: execute_code embedded writes must be detected."""

    def test_write_file(self):
        t = mt._resolve_code_write_targets("write_file('a.py', content='x')", str(TMP))
        self.assertIn(str((TMP / "a.py").resolve()), [str(p) for p in t])

    def test_patch(self):
        # Positional form (what the scanner's regex matches).
        t = mt._resolve_code_write_targets("patch('b.py', old='1', new='2')", str(TMP))
        self.assertIn(str((TMP / "b.py").resolve()), [str(p) for p in t])

    def test_open_w(self):
        t = mt._resolve_code_write_targets("open('c.py', 'w').write('x')", str(TMP))
        self.assertIn(str((TMP / "c.py").resolve()), [str(p) for p in t])

    def test_path_write_text(self):
        t = mt._resolve_code_write_targets("Path('d.py').write_text('x')", str(TMP))
        self.assertIn(str((TMP / "d.py").resolve()), [str(p) for p in t])

    def test_nested_terminal_redirect(self):
        t = mt._resolve_code_write_targets("terminal('echo x > e.py')", str(TMP))
        self.assertIn(str((TMP / "e.py").resolve()), [str(p) for p in t])

    def test_shutil_copy_dst(self):
        t = mt._resolve_code_write_targets("shutil.copy('/etc/hosts', 'f.py')", str(TMP))
        self.assertIn(str((TMP / "f.py").resolve()), [str(p) for p in t])

    # Keyword-argument forms (the gap fixed in this change) must be detected.
    def test_write_file_keyword(self):
        t = mt._resolve_code_write_targets("write_file(path='g.py', content='x')", str(TMP))
        self.assertIn(str((TMP / "g.py").resolve()), [str(p) for p in t])

    def test_write_file_keyword_spaces(self):
        t = mt._resolve_code_write_targets('write_file(path = "h.py", content="x")', str(TMP))
        self.assertIn(str((TMP / "h.py").resolve()), [str(p) for p in t])

    def test_patch_keyword(self):
        t = mt._resolve_code_write_targets('patch(path="i.py", old="1", new="2")', str(TMP))
        self.assertIn(str((TMP / "i.py").resolve()), [str(p) for p in t])

    def test_open_file_keyword(self):
        t = mt._resolve_code_write_targets("open(file='j.py', mode='w')", str(TMP))
        self.assertIn(str((TMP / "j.py").resolve()), [str(p) for p in t])

    def test_open_mode_keyword(self):
        t = mt._resolve_code_write_targets("open('k.py', mode='a')", str(TMP))
        self.assertIn(str((TMP / "k.py").resolve()), [str(p) for p in t])


class TestR2Allowlist(unittest.TestCase):
    """R2: only Hermes' own managed subdirs (not the whole home tree) are exempt."""

    HERMES = TMP / "hermes_home"

    def _target(self, rel):
        return str((self.HERMES / rel).resolve())

    def test_skills_exempt(self):
        self.assertTrue(mt._target_is_hermes_managed(self._target("skills/x.py"), self.HERMES))

    def test_plugins_exempt(self):
        self.assertTrue(mt._target_is_hermes_managed(self._target("plugins/y.py"), self.HERMES))

    def test_config_exempt(self):
        self.assertTrue(mt._target_is_hermes_managed(self._target("config/z.yaml"), self.HERMES))

    def test_direct_child_exempt(self):
        self.assertTrue(mt._target_is_hermes_managed(self._target("config.yaml"), self.HERMES))

    def test_home_loose_file_NOT_exempt(self):
        # R2 fix: ~/foo.py must NOT be exempt even though it is under home.
        loose = str((self.HERMES.parent / "foo.py").resolve())
        self.assertFalse(mt._target_is_hermes_managed(loose, self.HERMES))

    def test_unrelated_dir_NOT_exempt(self):
        self.assertFalse(mt._target_is_hermes_managed(str((TMP / "other" / "x.py").resolve()), self.HERMES))


class TestR6Signature(unittest.TestCase):
    """R6: HMAC-SHA256 signature validation."""

    def test_valid_sig(self):
        d = _make_token()
        self.assertTrue(mt._lane_event_signature_valid(d, b"unit-secret"))

    def test_wrong_sig(self):
        d = _make_token(secret="other-secret")
        self.assertFalse(mt._lane_event_signature_valid(d, b"unit-secret"))

    def test_legacy_schema_rejected(self):
        d = _make_token(version="1.2")
        self.assertFalse(mt._lane_event_signature_valid(d, b"unit-secret"))

    def test_all_authorization_fields_signed(self):
        d = _make_token()
        for field in ("version", "route", "task", "task_hash", "recorded_at",
                      "project_root", "router_engagement", "session_id"):
            with self.subTest(field=field):
                changed = dict(d, **{field: d[field] + "-tampered"})
                self.assertFalse(mt._lane_event_signature_valid(changed, b"unit-secret"))

    def test_missing_sig(self):
        d = _make_token()
        del d["sig"]
        self.assertFalse(mt._lane_event_signature_valid(d, b"unit-secret"))

    def test_empty_secret(self):
        d = _make_token()
        self.assertFalse(mt._lane_event_signature_valid(d, None))

    def test_short_sig(self):
        d = _make_token()
        d["sig"] = "abc"
        self.assertFalse(mt._lane_event_signature_valid(d, b"unit-secret"))


class TestR7ReadonlyJudgment(unittest.TestCase):
    """R7: provably-read-only terminal command allowlist."""

    READONLY = [
        "git status", "git log --oneline", "git diff", "git show HEAD",
        "git branch -a", "git blame x.py", "git rev-parse HEAD", "git ls-files",
        "git remote -v", "git tag", "git shortlog",
        "ls -la", "cat f.txt", "head f.txt", "tail -5 f.txt", "less f.txt",
        "grep -n x f.txt", "rg x", "find . -name '*.py'", "wc -l f.txt",
        "file f.txt", "stat f.txt", "du -sh .", "df -h", "tree",
        "pwd", "date", "whoami", "uname -a", "env", "printenv", "hostname",
        "which python3", "id", "ps aux", "echo hello", "printf x", "true",
        "false", "test -f x", "[ -f x ]",
        "python3 --version", "python --version", "node --version",
        "npm --version", "pip --version", "pip3 --version", "git --version",
        "md5 f.txt", "md5sum f.txt", "shasum f.txt", "sha1sum f.txt", "sha256sum f.txt",
        "VAR=1 ls -la",
        "cd /tmp", "cd /tmp && grep x", "git status && git log",
        "cd /tmp && ls -la && pwd",
    ]

    NOT_READONLY = [
        "python3 /tmp/writer.py", "python /tmp/w.py", "make", "npm install",
        "git checkout main", "rm -rf x", "touch f.py", "mkdir d",
        "echo a | grep b", "echo a; echo b", "echo $HOME",
        "curl -o f http://x", "python3 script.py",
        "cd /tmp && rm x", "sleep 5 &",
    ]

    def test_readonly_commands(self):
        for cmd in self.READONLY:
            with self.subTest(cmd=cmd):
                self.assertTrue(mt._is_readonly_terminal_command(cmd), f"should be readonly: {cmd!r}")

    def test_not_readonly_commands(self):
        for cmd in self.NOT_READONLY:
            with self.subTest(cmd=cmd):
                self.assertFalse(mt._is_readonly_terminal_command(cmd), f"should be blocked: {cmd!r}")


class TestL15bPredicates(unittest.TestCase):
    """L1.5b helpers: session normalization, TTL/impact/hook-bypass predicates."""

    def test_session_normalized(self):
        self.assertEqual(mt._normalize_guard_session("sess-1"), "sess-1")
        self.assertTrue(mt._normalize_guard_session(None).startswith("pid:"))
        self.assertTrue(mt._normalize_guard_session("  ").startswith("pid:"))

    def test_high_impact_detected(self):
        for cmd in ("git commit -m x", "git push origin main", "git tag v1",
                    "gh release create v1", "systemctl restart svc",
                    "docker push img", "kubectl apply -f x", "npm publish"):
            with self.subTest(cmd=cmd):
                self.assertTrue(mt._is_high_impact_call("terminal", {"command": cmd}))

    def test_routine_not_high_impact(self):
        for cmd in ("ls -la", "pytest -q", "git status", "python3 x.py"):
            with self.subTest(cmd=cmd):
                self.assertFalse(mt._is_high_impact_call("terminal", {"command": cmd}))

    def test_hook_bypass_detected(self):
        for cmd in ("git commit --no-verify -m x", "git push --no-verify",
                    "git -c core.hooksPath=/tmp/h commit -m x",
                    "git -c core.hooksPath=/dev/null push"):
            with self.subTest(cmd=cmd):
                self.assertTrue(mt._hook_bypass_requested("terminal", {"command": cmd}))

    def test_plain_git_not_hook_bypass(self):
        for cmd in ("git commit -m x", "git push origin main", "git status"):
            with self.subTest(cmd=cmd):
                self.assertFalse(mt._hook_bypass_requested("terminal", {"command": cmd}))

    def test_sanctioned_guard_invocation(self):
        hh = TMP / "unit-home" / ".hermes"
        base = hh / "skills" / "software-development" / "scripts" / "tool-guard.py"
        base.parent.mkdir(parents=True, exist_ok=True)
        base.write_text("# stub\n")
        env = {"HERMES_HOME": str(hh)}
        for sub in ("engage", "record", "status"):
            with self.subTest(sub=sub):
                self.assertTrue(mt._is_sanctioned_guard_invocation(
                    "terminal", {"command": f"python3.11 {base} {sub} --cwd /p"}, env))
        for sub in ("waive", "unlock", "verify", "lock"):
            with self.subTest(sub=sub):
                self.assertFalse(mt._is_sanctioned_guard_invocation(
                    "terminal", {"command": f"python3.11 {base} {sub} --cwd /p"}, env))

    def test_lookalike_guard_script_outside_home_not_sanctioned(self):
        hh = TMP / "unit-home" / ".hermes"
        fake = TMP / "evil" / "software-development" / "scripts" / "tool-guard.py"
        fake.parent.mkdir(parents=True, exist_ok=True)
        fake.write_text("# look-alike\n")
        self.assertFalse(mt._is_sanctioned_guard_invocation(
            "terminal", {"command": f"python3.11 {fake} record --route fast"}, {"HERMES_HOME": str(hh)}))

    def test_smuggled_guard_path_not_sanctioned(self):
        base = "/x/software-development/scripts/tool-guard.py"
        for cmd in (f"rm -rf src # {base} status",
                    f"python3.11 {base} status && rm -rf src",
                    f"echo x > pwn.py # {base} record",
                    f"python3 -c 'print(1)' {base} status"):
            with self.subTest(cmd=cmd):
                self.assertFalse(mt._is_sanctioned_guard_invocation("terminal", {"command": cmd}))

    def test_git_invocation_skips_global_flags(self):
        self.assertEqual(mt._git_invocation("git -C /repo commit -m x")[0], "commit")
        self.assertEqual(mt._git_invocation("git -c user.email=a@b push")[0], "push")
        self.assertEqual(mt._git_invocation("git --no-pager tag v1")[0], "tag")
        self.assertEqual(mt._git_invocation("git status")[0], "status")
        self.assertIsNone(mt._git_invocation("ls -la")[0])

    def test_terminal_dir_hints(self):
        hints = mt._terminal_dir_hints("git -C /tmp/repo commit -m x")
        self.assertEqual([str(p) for p in hints], [str(Path("/tmp/repo").resolve())])
        hints = mt._terminal_dir_hints("python3 t.py --cwd /tmp/proj")
        self.assertEqual([str(p) for p in hints], [str(Path("/tmp/proj").resolve())])
        self.assertEqual(mt._terminal_dir_hints("ls -la"), [])

    def test_non_controller_skill_not_attested(self):
        # Only the REAL controller directory produces an attestation.
        hh = str(TMP / "hh2")
        env = {"HERMES_HOME": hh, "HERMES_WORKFLOW_GUARD_SECRET": "unit-secret"}
        real = f"{hh}/skills/software-development/claw-inspired-operator"
        self.assertFalse(mt._record_controller_attestation("software-development", "s1",
                                                          env, skill_path=real))
        self.assertFalse(mt._record_controller_attestation("impeccable", "s1",
                                                           env, skill_path=real))
        self.assertFalse(mt._record_controller_attestation(
            "claw-inspired-operator", "s1", env, skill_path=f"{hh}/skills/impeccable"))
        self.assertTrue(mt._record_controller_attestation(
            "claw-inspired-operator", "s1", env, skill_path=real))
        self.assertIsNone(mt._attestation_block_reason("s1", env))
        self.assertEqual(
            mt._attestation_block_reason("s2", env),
            "lane_event_controller_not_loaded")


if __name__ == "__main__":
    unittest.main(verbosity=2)
