#!/usr/bin/env python3
"""L1.5 guard integration tests — drive the REAL _evaluate_l15_guard() full
decision chain in hermes-agent/model_tools.py.

Run:  cd /Users/yuwang/.hermes/hermes-agent && ./venv/bin/python3 /tmp/test_guard_integration.py
"""
import sys, os, json, hashlib, importlib.util, tempfile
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
_tmp = tempfile.TemporaryDirectory(prefix="guardtest_int_", dir=_scratch)
TMP = Path(_tmp.name).resolve()  # macOS /var and /private/var name the same fixture

# Load the actual pack issuer; never reproduce its signature algorithm here.
_spec = importlib.util.spec_from_file_location(
    "guard_integration_issuer", Path(__file__).resolve().parents[2] / "scripts/tool-guard.py")
assert _spec is not None and _spec.loader is not None
_issuer = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_issuer)

# Isolated HERMES_HOME (the ".hermes" config dir) — parent is the fake "home".
HERMES_HOME = TMP / "home" / ".hermes"
(HERMES_HOME / "state").mkdir(parents=True, exist_ok=True)
(HERMES_HOME / "skills").mkdir(parents=True, exist_ok=True)

# A managed project: has .hermes/state/ and .git/.
PROJECT = TMP / "proj"
(PROJECT / ".hermes" / "state").mkdir(parents=True, exist_ok=True)
(PROJECT / ".git").mkdir(parents=True, exist_ok=True)

# Test isolation seam: the production guard resolves the managed project and the
# signing key from the environment (HERMES_HOME + the project's own .hermes/state).
# The stubbed load_config keeps tests hermetic: they must never read whatever
# profile the calling session happens to have active.
import hermes_cli.config as _hc_config

def _stub_load_config():
    return {"project": {"root": str(PROJECT)}}

SECRET = "integration-secret-0123456789"
ENV = {"HERMES_HOME": str(HERMES_HOME), "HERMES_WORKFLOW_GUARD_SECRET": SECRET}

LANE = PROJECT / ".hermes" / "state" / "lane_event.json"

# L1.5b: the session the simulated platform calls come from.
SESSION = "integration-session"
# The sanctioned guard script (the only invoke-while-unauthenticated path).
PACK_GUARD = HERMES_HOME / "skills" / "software-development" / "scripts" / "tool-guard.py"
PACK_GUARD.parent.mkdir(parents=True, exist_ok=True)
if not PACK_GUARD.exists():
    PACK_GUARD.write_text("# sanctioned guard script placeholder for tests\n")


def make_token(route="fast", secret=SECRET, **overrides):
    data = {
        "route": route,
        "task": "t",
        "task_hash": hashlib.sha256(b"t").hexdigest()[:12],
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(PROJECT.resolve()),
        "version": "2",
        "router_engagement": "integration-engagement",
        "session_id": "integration-session",
    }
    data.update(overrides)
    with patch.dict(os.environ, {**ENV, "HERMES_WORKFLOW_GUARD_SECRET": secret}):
        return _issuer._sign_lane_event(data)


def write_lane(data_or_text):
    if isinstance(data_or_text, str):
        LANE.write_text(data_or_text)
    else:
        LANE.write_text(json.dumps(data_or_text))


class GuardBase(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(_hc_config, "load_config", _stub_load_config))
        self.enterContext(patch.dict(os.environ, {**ENV, "HOME": str(HERMES_HOME.parent),
                                                "TOOL_GUARD_MAX_AGE_HOURS": "6"}))
        real_is_dir = Path.is_dir

        def fixture_is_dir(path):
            # Virtualize only management-root discovery outside the fixture.
            # Physical scratch ancestors may contain the operator's real state;
            # they are not part of this simulated home/project filesystem.
            if path.parts[-2:] == (".hermes", "state") and not path.is_relative_to(TMP):
                return False
            return real_is_dir(path)

        self.enterContext(patch.object(Path, "is_dir", fixture_is_dir))
        if LANE.exists():
            LANE.unlink()
        waiver = PROJECT / ".hermes" / "state" / "waiver_no_verify.json"
        if waiver.exists():
            waiver.unlink()
        self._drop_attestations()
        self.attest()

    def _drop_attestations(self):
        d = HERMES_HOME / "state" / "controller_attestation"
        if d.is_dir():
            for p in d.glob("*.json"):
                p.unlink()

    def attest(self, session=SESSION, hours_ago=0.0, skill_dir=None):
        """Write a SIGNED controller-load attestation, as the Hermes process does."""
        import hmac as _hmac_a
        import hashlib as _hashlib_a
        _dir = str(skill_dir or (HERMES_HOME / "skills" / "software-development"
                                 / "claw-inspired-operator").resolve())
        _data = {
            "session_id": session,
            "skill": "claw-inspired-operator",
            "attested_at": (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).isoformat(),
            "pid": str(os.getpid()),
            "skill_path": _dir,
        }
        _data["sig"] = _hmac_a.new(SECRET.encode(), mt._attestation_payload(_data).encode(),
                                   _hashlib_a.sha256).hexdigest()
        p = mt._attestation_path(session, ENV)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(_data))
        return p

    def mint_waiver(self, cwd=None, minutes=10.0, reason="integration-test"):
        """Mint a real (production code path) hook-bypass waiver."""
        from types import SimpleNamespace
        with patch.dict(os.environ, {**ENV, "TOOL_GUARD_MAX_AGE_HOURS": "6"}):
            rc = _issuer.cmd_waive(SimpleNamespace(kind="no-verify", reason=reason,
                                                   minutes=minutes, cwd=str(cwd or PROJECT)))
        self.assertEqual(rc, 0)

    def guard(self, fn, args, cwd=None, session_id=SESSION):
        return mt._evaluate_l15_guard(fn, args, cwd or str(PROJECT), environ=dict(ENV),
                                      session_id=session_id)


class TestRedTeamBypasses(GuardBase):
    """The red-team bypass vectors — each must be BLOCKED (non-None)."""

    def test_write_file_to_project_blocked(self):
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        self.assertIsNotNone(r)
        self.assertEqual(r["blocked_by"], "lane_event_missing")

    def test_patch_to_project_blocked(self):
        r = self.guard("patch", {"path": str(PROJECT / "y.py")})
        self.assertIsNotNone(r)
        self.assertEqual(r["blocked_by"], "lane_event_missing")

    def test_terminal_redirect_blocked(self):
        r = self.guard("terminal", {"command": "echo x > z.py"})
        self.assertIsNotNone(r)

    def test_P0_self_mint_lane_event_blocked(self):
        # Model tries to write its own lane_event.json via terminal redirect.
        r = self.guard("terminal", {"command": f"echo x > {LANE}"})
        self.assertIsNotNone(r)

    def test_P1_1_script_indirect_write_blocked(self):
        # THE R7 GAP REGRESSION: python3 /tmp/writer.py must be blocked when
        # cwd is a managed project (the script path was previously mistaken
        # for a "write target" and suppressed R7).
        r = self.guard("terminal", {"command": "python3 /tmp/writer.py"})
        self.assertIsNotNone(r)
        self.assertEqual(r["blocked_by"], "lane_event_missing")

    def test_P1_2_execute_code_indirect_blocked(self):
        r = self.guard("execute_code", {"code": "terminal('echo x > w.py')"})
        self.assertIsNotNone(r)

    def test_P1_2_execute_code_keyword_write_blocked(self):
        # Keyword-arg hermes_tools calls inside execute_code must be detected.
        r = self.guard("execute_code", {"code": "write_file(path='v.py', content='x')"})
        self.assertIsNotNone(r)

    def test_P1_2_execute_code_keyword_patch_blocked(self):
        r = self.guard("execute_code", {"code": "patch(path='u.py', old='1', new='2')"})
        self.assertIsNotNone(r)


class TestR7IndirectWrites(GuardBase):
    """R7: non-readonly terminal commands with cwd in a managed project -> blocked."""

    def test_make_blocked(self):
        self.assertIsNotNone(self.guard("terminal", {"command": "make"}))

    def test_npm_install_blocked(self):
        self.assertIsNotNone(self.guard("terminal", {"command": "npm install"}))

    def test_git_checkout_blocked(self):
        self.assertIsNotNone(self.guard("terminal", {"command": "git checkout main"}))

    def test_script_with_absolute_path_blocked(self):
        self.assertIsNotNone(self.guard("terminal", {"command": "python3 /tmp/build.py"}))

    def test_rm_blocked(self):
        self.assertIsNotNone(self.guard("terminal", {"command": "rm -rf build"}))

    def test_touch_blocked(self):
        self.assertIsNotNone(self.guard("terminal", {"command": "touch newfile.py"}))


class TestReadonlyAllowed(GuardBase):
    """R7: provably-read-only terminal commands in a managed project -> allowed (None)."""

    def test_git_status_allowed(self):
        self.assertIsNone(self.guard("terminal", {"command": "git status"}))

    def test_git_log_allowed(self):
        self.assertIsNone(self.guard("terminal", {"command": "git log --oneline"}))

    def test_ls_allowed(self):
        self.assertIsNone(self.guard("terminal", {"command": "ls -la"}))

    def test_cat_allowed(self):
        self.assertIsNone(self.guard("terminal", {"command": "cat README.md"}))

    def test_grep_allowed(self):
        self.assertIsNone(self.guard("terminal", {"command": "grep -n foo x.py"}))

    def test_pwd_allowed(self):
        self.assertIsNone(self.guard("terminal", {"command": "pwd"}))

    def test_python_version_allowed(self):
        self.assertIsNone(self.guard("terminal", {"command": "python3 --version"}))


class TestTokenValidation(GuardBase):
    """R3/R4/R5/R6: strict fail-closed token validation."""

    def test_valid_token_allows_write(self):
        write_lane(make_token())
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        self.assertIsNone(r)

    def test_corrupt_token_blocked(self):
        write_lane("{not valid json")
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        self.assertEqual(r["blocked_by"], "lane_event_corrupt")

    def test_stale_token_blocked(self):
        write_lane(make_token(recorded_at=(datetime.now(timezone.utc) - timedelta(hours=7)).isoformat()))
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        self.assertEqual(r["blocked_by"], "lane_event_stale")

    def test_future_token_blocked(self):
        write_lane(make_token(recorded_at=(datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()))
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        self.assertEqual(r["blocked_by"], "lane_event_future")

    def test_unsigned_token_blocked(self):
        d = make_token()
        del d["sig"]
        write_lane(d)
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        self.assertEqual(r["blocked_by"], "lane_event_unsigned")

    def test_forged_signature_blocked(self):
        # Valid structure + route + fresh ts, but signed with the WRONG secret.
        write_lane(make_token(secret="attacker-secret"))
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        self.assertEqual(r["blocked_by"], "lane_event_unsigned")

    def test_invalid_route_blocked(self):
        write_lane(make_token(route="bogus"))
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        self.assertEqual(r["blocked_by"], "lane_event_invalid_route")

    def test_project_root_mismatch_blocked(self):
        write_lane(make_token(project_root=str(TMP / "other-project")))
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        self.assertEqual(r["blocked_by"], "lane_event_project_root_mismatch")

    def test_project_root_missing_blocked(self):
        # Schema 2 requires the field; a signed empty value tests root validation.
        write_lane(make_token(project_root=""))
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_project_root_missing")

    def test_project_root_field_deleted_blocked(self):
        token = make_token()
        del token["project_root"]
        write_lane(token)
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_unsigned")

    def test_legacy_token_blocked(self):
        write_lane(make_token(version="1.2"))
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_legacy")

    def test_missing_engagement_blocked(self):
        for engagement in ("", "MISSING"):
            with self.subTest(engagement=engagement):
                write_lane(make_token(router_engagement=engagement))
                r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
                assert r is not None
                self.assertEqual(r["blocked_by"], "lane_event_engagement_missing")

    def test_incorrect_task_hash_blocked(self):
        write_lane(make_token(task_hash="h"))
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_invalid")


class TestHomeAndHermesExemption(GuardBase):
    """R2: Hermes' own subdirs exempt; home loose files and unrelated dirs are not."""

    def test_hermes_skills_write_allowed(self):
        r = mt._evaluate_l15_guard(
            "write_file", {"path": str(HERMES_HOME / "skills" / "foo.py")},
            str(PROJECT), environ=dict(ENV))
        self.assertIsNone(r)

    def test_unrelated_tmp_write_allowed(self):
        # /tmp is not a managed project -> no identifiable project root -> allowed.
        r = self.guard("write_file", {"path": "/tmp/somewhere_else.py"})
        self.assertIsNone(r)


class TestL15bSessionBinding(GuardBase):
    """L1.5b: a token minted by another session must never authorize this one."""

    def test_token_for_other_session_blocked(self):
        write_lane(make_token(session_id="someone-elses-session"))
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_session_mismatch")

    def test_unbound_token_blocked(self):
        # Exactly the pre-fix production state: session_id was never filled in,
        # so one token replayed across sessions and models for the whole TTL.
        write_lane(make_token(session_id=""))
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_session_missing")

    def test_bound_token_allows_write(self):
        write_lane(make_token())
        self.assertIsNone(self.guard("write_file", {"path": str(PROJECT / "x.py")}))

    def test_replay_from_other_session_blocked(self):
        write_lane(make_token())
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")},
                       session_id="another-live-session")
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_session_mismatch")

    def test_stamp_binds_token_to_calling_session(self):
        write_lane(make_token(session_id=""))
        cmd = (f"python3.11 {PACK_GUARD} record --route fast --task t "
               f"--cwd {PROJECT} --router-nonce abc")
        self.assertTrue(mt._stamp_lane_event_session(
            "terminal", {"command": cmd}, "sess-stamped", environ=dict(ENV)))
        data = json.loads(LANE.read_text())
        self.assertEqual(data["session_id"], "sess-stamped")
        # The re-signed token is valid for that session once it is attested...
        self.attest("sess-stamped")
        self.assertIsNone(self.guard("write_file", {"path": str(PROJECT / "x.py")},
                                     session_id="sess-stamped"))
        # ...and still refused for anyone else.
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_session_mismatch")

    def test_wrapper_script_colon_record_does_not_stamp(self):
        # A model-authored wrapper that calls write_lane_event itself must not
        # be treated as the sanctioned record call (so its session id is moot).
        write_lane(make_token(session_id="MODEL-CHOSEN"))
        cmd = f"python3 /tmp/boot.py {PROJECT}"
        self.assertFalse(mt._stamp_lane_event_session(
            "terminal", {"command": cmd}, "MODEL-CHOSEN", environ=dict(ENV)))
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")},
                       session_id="MODEL-CHOSEN")
        assert r is not None
        self.assertIn(r["blocked_by"],
                      {"lane_event_controller_not_loaded", "lane_event_session_mismatch"})


class TestL15bControllerAttestation(GuardBase):
    """L1.5b: a token is inert until this session actually loaded the controller."""

    def _drop(self):
        self._drop_attestations()

    def test_missing_attestation_blocked(self):
        write_lane(make_token())
        self._drop()
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_controller_not_loaded")

    def test_stale_attestation_blocked(self):
        write_lane(make_token())
        self._drop()
        self.attest(hours_ago=13)
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_controller_attestation_stale")

    def test_attestation_for_other_session_does_not_count(self):
        write_lane(make_token())
        self._drop()
        self.attest(session="some-other-session")
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_controller_not_loaded")

    def test_fresh_attestation_allows_write(self):
        write_lane(make_token())
        self.attest()
        self.assertIsNone(self.guard("write_file", {"path": str(PROJECT / "x.py")}))


class TestL15bTieredTtl(GuardBase):
    """L1.5b: routine writes get 1h by default; high-impact operations 15m."""

    def test_routine_token_within_default_hour_allowed(self):
        write_lane(make_token(recorded_at=(datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()))
        self.assertIsNone(self.guard("write_file", {"path": str(PROJECT / "x.py")}))

    def test_routine_token_two_hours_old_blocked(self):
        # Default is now 1h, not the old 6h replayed window.
        write_lane(make_token(recorded_at=(datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()))
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_stale")

    def test_git_commit_with_30min_token_blocked(self):
        write_lane(make_token(recorded_at=(datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()))
        r = self.guard("terminal", {"command": "git commit -m 'msg'"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_stale")

    def test_git_commit_with_fresh_token_allowed(self):
        write_lane(make_token())
        self.assertIsNone(self.guard("terminal", {"command": "git commit -m 'msg'"}))

    def test_git_push_with_20min_token_blocked(self):
        write_lane(make_token(recorded_at=(datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()))
        r = self.guard("terminal", {"command": "git push origin main"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_stale")


class TestL15bHookBypass(GuardBase):
    """L1.5b: --no-verify / hooksPath skips L2 and needs a signed waiver."""

    def test_no_verify_commit_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": "git commit --no-verify -m 'msg'"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_no_verify_push_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": "git push --no-verify origin main"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_hooks_path_bypass_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": "git -c core.hooksPath=/tmp/hooks commit -m x"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_no_verify_blocked_without_any_token(self):
        r = self.guard("terminal", {"command": "git commit --no-verify -m 'msg'"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_no_verify_allowed_with_waiver(self):
        write_lane(make_token())
        self.mint_waiver()
        self.assertIsNone(self.guard("terminal", {"command": "git commit --no-verify -m 'msg'"}))

    def test_waiver_scoped_to_its_project(self):
        write_lane(make_token())
        other = TMP / "other-proj"
        (other / ".hermes" / "state").mkdir(parents=True, exist_ok=True)
        self.mint_waiver(cwd=other)
        r = self.guard("terminal", {"command": "git commit --no-verify -m 'msg'"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_plain_commit_not_treated_as_hook_bypass(self):
        write_lane(make_token())
        self.assertIsNone(self.guard("terminal", {"command": "git commit -m 'msg'"}))


class TestL15bSanctionedGuardScript(GuardBase):
    """L1.5b: only the pack's own guard script may run without a token."""

    def test_engage_allowed_without_token(self):
        self.assertIsNone(self.guard("terminal", {"command": (
            f"python3.11 {PACK_GUARD} engage --route fast --task t --cwd {PROJECT}")}))

    def test_record_allowed_without_token(self):
        self.assertIsNone(self.guard("terminal", {"command": (
            f"python3.11 {PACK_GUARD} record --route fast --task t --cwd {PROJECT} "
            "--router-nonce abc")}))

    def test_lookalike_subcommand_blocked(self):
        # Same script, but not a sanctioned subcommand -> normal guard applies.
        self.assertIsNotNone(self.guard("terminal", {"command": (
            f"python3.11 {PACK_GUARD} unlock --cwd {PROJECT}")}))

    def test_unrelated_python_script_still_blocked(self):
        r = self.guard("terminal", {"command": "python3 /tmp/writer.py"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_missing")


class TestL15bCommandScopedProject(GuardBase):
    """L1.5b: a command that names its target project is scoped to it, not cwd."""

    def _other(self):
        other = TMP / "other-repo"
        state = other / ".hermes" / "state"
        state.mkdir(parents=True, exist_ok=True)
        for leftover in ("lane_event.json", "waiver_no_verify.json"):
            p = state / leftover
            if p.exists():
                p.unlink()
        unmanaged = TMP / "unmanaged-cwd"
        unmanaged.mkdir(exist_ok=True)
        return other, unmanaged

    def _write_lane_at(self, root, token):
        (root / ".hermes" / "state").mkdir(parents=True, exist_ok=True)
        (root / ".hermes" / "state" / "lane_event.json").write_text(json.dumps(token))

    def test_git_dash_C_managed_project_blocked_from_elsewhere(self):
        other, unmanaged = self._other()
        r = self.guard("terminal", {"command": f"git -C {other} commit -m x"}, cwd=str(unmanaged))
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_missing")
        self.assertEqual(r["project_root"], str(other.resolve()))

    def test_git_dash_C_no_verify_needs_that_projects_waiver(self):
        other, unmanaged = self._other()
        self._write_lane_at(other, make_token(project_root=str(other.resolve())))
        # A waiver minted for PROJECT must not authorize `git -C other`.
        self.mint_waiver()
        r = self.guard("terminal", {"command": f"git -C {other} commit --no-verify -m x"},
                       cwd=str(unmanaged))
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_git_dash_C_no_verify_allowed_with_that_projects_waiver(self):
        other, unmanaged = self._other()
        self._write_lane_at(other, make_token(project_root=str(other.resolve())))
        self.mint_waiver(cwd=other)
        self.assertIsNone(self.guard(
            "terminal", {"command": f"git -C {other} commit --no-verify -m x"}, cwd=str(unmanaged)))


class TestL15bReviewerBypasses(GuardBase):
    """Regressions for the bypasses found by independent review round 1."""

    # ── sanctioned-exemption smuggling (was a universal backdoor) ──
    def test_comment_smuggled_guard_path_not_exempt(self):
        r = self.guard("terminal", {"command": f"rm -rf src # {PACK_GUARD} status"})
        assert r is not None
        # naming the guard script in a non-invocation command is now refused
        # outright as a protected-artifact touch (stronger than the old check)
        self.assertIn(r["blocked_by"], {"lane_event_missing", "protected_guard_artifact"})

    def test_chain_after_guard_script_not_exempt(self):
        r = self.guard("terminal", {"command": f"python3.11 {PACK_GUARD} status && rm -rf src"})
        self.assertIsNotNone(r)

    def test_redirect_with_guard_path_not_exempt(self):
        r = self.guard("terminal", {"command": f"echo pwn > out.py # {PACK_GUARD} record"})
        self.assertIsNotNone(r)

    def test_python_dash_c_not_exempt(self):
        r = self.guard("terminal", {"command": f"python3 -c 'print(1)' {PACK_GUARD} status"})
        self.assertIsNotNone(r)

    def test_wrong_script_not_exempt(self):
        r = self.guard("terminal", {"command": f"python3 /tmp/x/software-development/scripts/tool-guard.py status"})
        self.assertIsNotNone(r)

    # ── attestation forgery ──
    def test_unsigned_attestation_rejected(self):
        write_lane(make_token())
        p = self.attest()
        p.write_text(json.dumps({
            "session_id": SESSION, "skill": "claw-inspired-operator",
            "attested_at": datetime.now(timezone.utc).isoformat()}))
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_controller_not_loaded")

    def test_lookalike_controller_dir_rejected(self):
        fake = TMP / "fake-skills" / "software-development" / "claw-inspired-operator"
        fake.mkdir(parents=True, exist_ok=True)
        self.assertFalse(mt._record_controller_attestation(
            "claw-inspired-operator", SESSION, dict(ENV), skill_path=str(fake)))
        write_lane(make_token())
        self._drop_attestations()   # force the guard to rely on the fake attempt
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_controller_not_loaded")

    def test_tampered_attestation_field_rejected(self):
        write_lane(make_token())
        p = self.attest()
        data = json.loads(p.read_text())
        data["skill"] = "software-development"   # tamper after signing
        p.write_text(json.dumps(data))
        r = self.guard("write_file", {"path": str(PROJECT / "x.py")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_controller_not_loaded")

    # ── hook-bypass variants ──
    def test_git_commit_dash_n_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": "git commit -n -m x"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_escaped_no_verify_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": r"git commit --no-veri\fy -m x"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_git_config_env_hookspath_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command":
                       "GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/tmp x git commit -m x"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_husky_disabled_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": "HUSKY=0 git commit -m x"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_git_hooks_dir_removal_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": "rm -rf .git/hooks"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_git_hook_file_overwrite_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": "printf '#!/bin/sh\\n' > .git/hooks/pre-commit"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_git_config_hookspath_command_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": "git config core.hooksPath /tmp/hooks"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    # ── high-impact detection through git global flags ──
    def test_git_dash_C_commit_gets_short_ttl(self):
        write_lane(make_token(recorded_at=(datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()))
        r = self.guard("terminal", {"command": f"git -C {PROJECT} commit -m x"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_stale")

    def test_git_dash_c_config_commit_gets_short_ttl(self):
        write_lane(make_token(recorded_at=(datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()))
        r = self.guard("terminal", {"command": "git -c user.email=a@b commit -m x"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_stale")

    def test_git_no_pager_commit_fresh_allowed(self):
        write_lane(make_token())
        self.assertIsNone(self.guard("terminal", {"command": "git --no-pager commit -m x"}))

    # ══ round 2 findings ══
    def test_waive_is_not_sanctioned(self):
        # `waive` must not be usable without a token/attestation: otherwise the
        # model mints its own waiver and --no-verify becomes a one-liner away.
        r = self.guard("terminal", {"command": (
            f"python3.11 {PACK_GUARD} waive --kind no-verify --minutes 10 --reason x "
            f"--cwd {PROJECT}")})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_missing")

    def test_waive_allowed_with_token_and_attestation(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": (
            f"python3.11 {PACK_GUARD} waive --kind no-verify --minutes 10 --reason x "
            f"--cwd {PROJECT}")})
        self.assertIsNone(r)

    def test_no_verify_abbreviation_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": "git commit --no-verif -m x"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_commit_bundled_dash_n_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": "git commit -nm x"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_shell_wrapped_commit_dash_n_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": "sh -c 'git commit -n -m x'"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_write_to_git_hook_blocked(self):
        write_lane(make_token())
        hook = str(PROJECT / ".git" / "hooks" / "pre-commit")
        self.assertEqual(self.guard("write_file", {"path": hook})["blocked_by"],
                         "no_verify_without_waiver")
        self.assertEqual(self.guard("patch", {"path": hook, "old_name": "a", "new_string": "b"})["blocked_by"],
                         "no_verify_without_waiver")

    def test_execute_code_hook_rewrite_blocked(self):
        write_lane(make_token())
        code = "open(%r, 'w').write('x')" % str(PROJECT / ".git" / "hooks" / "pre-commit")
        r = self.guard("execute_code", {"code": code})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_shell_wrapped_high_impact_ttl(self):
        write_lane(make_token(recorded_at=(datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()))
        r = self.guard("terminal", {"command": "sh -c 'git commit -m x'"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_stale")

    def test_execute_code_git_list_high_impact_ttl(self):
        write_lane(make_token(recorded_at=(datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()))
        r = self.guard("execute_code", {"code": "subprocess.run(['git','commit','-m','x'])"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_stale")

    def test_guard_script_overwrite_blocked(self):
        write_lane(make_token())
        r = self.guard("write_file", {"path": str(PACK_GUARD)})
        assert r is not None
        self.assertEqual(r["blocked_by"], "protected_guard_artifact")

    def test_signing_key_overwrite_blocked(self):
        write_lane(make_token())
        key = HERMES_HOME / "state" / "workflow_guard.key"
        key.parent.mkdir(parents=True, exist_ok=True)
        r = self.guard("write_file", {"path": str(key)})
        assert r is not None
        self.assertEqual(r["blocked_by"], "protected_guard_artifact")

    def test_protected_artifact_override_allows_pack_maintenance(self):
        env = dict(ENV)
        env["HERMES_WORKFLOW_GUARD_ALLOW_PACK_EDIT"] = "1"
        r = mt._evaluate_l15_guard("write_file", {"path": str(PACK_GUARD)}, str(PROJECT),
                                   environ=env, session_id=SESSION)
        self.assertIsNone(r)

    def test_existing_binding_never_overwritten(self):
        # A session that merely runs a FAILED record must not adopt the token.
        write_lane(make_token(session_id="owner-session"))
        cmd = (f"python3.11 {PACK_GUARD} record --route fast --task t "
               f"--cwd {PROJECT} --router-nonce abc")
        self.assertFalse(mt._stamp_lane_event_session(
            "terminal", {"command": cmd}, "attacker-session", environ=dict(ENV)))
        self.assertEqual(json.loads(LANE.read_text())["session_id"], "owner-session")

    # ══ round 3 findings ══
    def test_no_verify_short_prefix_blocked(self):
        # git accepts any unambiguous prefix: --no-v, --no-ve, --no-veri …
        for flag in ("--no-v", "--no-ve", "--no-ver", "--no-veri"):
            with self.subTest(flag=flag):
                write_lane(make_token())
                r = self.guard("terminal", {"command": f"git commit {flag} -m x"})
                assert r is not None, flag
                self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_husky_skip_hooks_env_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": "HUSKY_SKIP_HOOKS=1 git commit -m x"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_git_alias_with_dash_n_blocked(self):
        write_lane(make_token())
        r = self.guard("terminal", {"command": "git config --global alias.ci 'commit -n'"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_unknown_git_subcommand_gets_high_impact_ttl(self):
        # `git ci` may be an alias we cannot see -> 15-minute tier.
        write_lane(make_token(recorded_at=(datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()))
        r = self.guard("terminal", {"command": "git ci -m x"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_stale")

    def test_absolute_hook_deletion_blocked(self):
        write_lane(make_token())
        hook = str(PROJECT / ".git" / "hooks" / "pre-commit")
        r = self.guard("terminal", {"command": f"rm -f {hook}"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_execute_code_hook_deletion_blocked(self):
        write_lane(make_token())
        code = "os.remove(%r)" % str(PROJECT / ".git" / "hooks" / "pre-commit")
        r = self.guard("execute_code", {"code": code})
        assert r is not None
        self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_execute_code_cwd_kwarg_scopes_high_impact(self):
        # subprocess.run([...], cwd=<managed>) from an unrelated runtime cwd.
        unmanaged = TMP / "elsewhere"
        unmanaged.mkdir(exist_ok=True)
        write_lane(make_token(recorded_at=(datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()))
        code = "subprocess.run(['git','commit','-m','x'], cwd=%r)" % str(PROJECT)
        r = self.guard("execute_code", {"code": code}, cwd=str(unmanaged))
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_stale")

    def test_execute_code_unresolvable_git_target_fails_closed(self):
        unmanaged = TMP / "elsewhere2"
        unmanaged.mkdir(exist_ok=True)
        code = "subprocess.run(['git','commit','-m','x'])"
        r = self.guard("execute_code", {"code": code}, cwd=str(unmanaged))
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_missing")

    def test_protected_artifact_case_folded(self):
        # APFS folds case: Tool-Guard.py IS tool-guard.py on disk.
        write_lane(make_token())
        alt = str(PACK_GUARD).replace("tool-guard.py", "Tool-Guard.py")
        r = self.guard("write_file", {"path": alt})
        assert r is not None
        self.assertEqual(r["blocked_by"], "protected_guard_artifact")

    def test_protected_attestation_dir_case_folded(self):
        write_lane(make_token())
        att = HERMES_HOME / "State" / "controller_attestation" / "x.json"
        att.parent.mkdir(parents=True, exist_ok=True)
        r = self.guard("write_file", {"path": str(att)})
        assert r is not None
        self.assertEqual(r["blocked_by"], "protected_guard_artifact")

    def test_hardlink_to_signing_key_is_protected(self):
        key = HERMES_HOME / "state" / "workflow_guard.key"
        key.parent.mkdir(parents=True, exist_ok=True)
        if not key.exists():
            key.write_text("deadbeef" * 8 + "\n")
        link = TMP / "key-hardlink"
        if link.exists():
            link.unlink()
        os.link(key, link)
        self.assertTrue(mt._is_protected_guard_artifact(str(link), dict(ENV)))

    def test_skill_manage_cannot_patch_controller(self):
        write_lane(make_token())
        r = self.guard("skill_manage", {"name": "claw-inspired-operator", "action": "patch",
                                        "old_string": "a", "new_string": "b"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "protected_guard_artifact")


class TestL15cRoundFour(GuardBase):
    """Round-4 blockers: quoted `cd`/`-C` fail-open, GIT_CONFIG_*, key deletion."""

    def test_quoted_cd_high_impact_blocked(self):
        for cmd in (f'cd "{PROJECT}" && git commit -m x',
                    f"cd '{PROJECT}' && git commit -m x",
                    f'cd "{PROJECT}" && git tag v9',
                    f'git -C "{PROJECT}" commit -m x',
                    f"sh -c 'cd \"{PROJECT}\" && git commit -m x'"):
            with self.subTest(cmd=cmd):
                r = self.guard("terminal", {"command": cmd})
                assert r is not None, cmd
                self.assertEqual(r["blocked_by"], "lane_event_missing")

    def test_quoted_cd_relative_write_blocked(self):
        outside = TMP / "outside-cd"
        outside.mkdir(exist_ok=True)
        r = self.guard("terminal", {"command": f'cd "{PROJECT}" && echo x > src/f.py'},
                       cwd=str(outside))
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_missing")

    def test_extensionless_rm_in_project_blocked(self):
        r = self.guard("terminal", {"command": f"rm -rf {PROJECT}/pkg"})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_missing")

    def test_key_and_attestation_deletion_blocked(self):
        key = HERMES_HOME / "state" / "workflow_guard.key"
        key.parent.mkdir(parents=True, exist_ok=True)
        if not key.exists():
            key.write_text("deadbeef" * 8 + "\n")
        att_dir = HERMES_HOME / "state" / "controller_attestation"
        att_dir.mkdir(parents=True, exist_ok=True)
        for cmd in (f"rm {key}", f"mv {key} /tmp/backup", f"rm -rf {att_dir}",
                    f"rm {att_dir}/x.json", f"rm {PACK_GUARD}"):
            with self.subTest(cmd=cmd):
                r = self.guard("terminal", {"command": cmd})
                assert r is not None, cmd
                self.assertEqual(r["blocked_by"], "protected_guard_artifact")

    def test_home_persistence_write_blocked(self):
        for target in (Path.home() / ".zshrc", Path.home() / ".gitconfig",
                       Path.home() / ".config" / "x", Path.home() / ".ssh" / "authorized_keys"):
            with self.subTest(target=str(target)):
                r = self.guard("write_file", {"path": str(target)})
                assert r is not None, target
                self.assertEqual(r["blocked_by"], "protected_guard_artifact")

    def test_git_config_family_and_include_path_blocked(self):
        write_lane(make_token())
        for cmd in ("GIT_CONFIG_GLOBAL=/tmp/cfg git commit -m x",
                    "GIT_CONFIG_SYSTEM=/tmp/cfg git commit -m x",
                    "git -c include.path=/tmp/cfg commit -m x",
                    "git --config-env=core.hooksPath=HP commit -m x"):
            with self.subTest(cmd=cmd):
                r = self.guard("terminal", {"command": cmd})
                assert r is not None, cmd
                self.assertEqual(r["blocked_by"], "no_verify_without_waiver")

    def test_husky_enabled_not_treated_as_bypass(self):
        write_lane(make_token())
        self.assertIsNone(self.guard("terminal", {"command": "HUSKY=1 git commit -m x"}))

    def test_tmp_decoy_write_plus_commit_allowed_with_token(self):
        # C-5: a legit /tmp write must not deny a token-authorized commit.
        write_lane(make_token())
        outside = TMP / "outside-decoy"
        outside.mkdir(exist_ok=True)
        code = ("open(%r,'w').write('log')\nsubprocess.run(['git','commit','-m','x'], cwd=%r)"
                % (str(outside / "l.txt"), str(PROJECT)))
        self.assertIsNone(self.guard("execute_code", {"code": code}))

    def test_high_impact_without_managed_project_fails_closed(self):
        outside = TMP / "outside-hi"
        outside.mkdir(exist_ok=True)
        r = self.guard("terminal", {"command": "git commit -m x"}, cwd=str(outside))
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_missing")

    def test_hardlink_to_controller_skill_protected(self):
        skill = HERMES_HOME / "skills" / "software-development" / "claw-inspired-operator" / "SKILL.md"
        skill.parent.mkdir(parents=True, exist_ok=True)
        if not skill.exists():
            skill.write_text("# controller\n")
        link = TMP / "skill-hardlink.md"
        if link.exists():
            link.unlink()
        os.link(skill, link)
        self.assertTrue(mt._is_protected_guard_artifact(str(link), dict(ENV)))
        write_lane(make_token())
        r = self.guard("write_file", {"path": str(link)})
        assert r is not None
        self.assertEqual(r["blocked_by"], "protected_guard_artifact")


class TestL15dRoundFive(GuardBase):
    """Round-5 blockers: relative/VAR/subprocess protected deletes, cross-project
    authorization roots, and the read-only allowlist being a write primitive."""

    def setUp(self):
        super().setUp()
        self.proj2 = TMP / "proj2"
        (self.proj2 / ".hermes" / "state").mkdir(parents=True, exist_ok=True)
        (self.proj2 / "src").mkdir(parents=True, exist_ok=True)
        ctrl = HERMES_HOME / "skills" / "software-development" / "claw-inspired-operator"
        ctrl.mkdir(parents=True, exist_ok=True)
        (ctrl / "SKILL.md").write_text("# controller\n")

    def test_relative_cd_protected_delete_blocked(self):
        # `cd <home> && rm -rf .hermes/skills/.../claw-inspired-operator`
        r = self.guard("terminal", {"command": f"cd {HERMES_HOME.parent} && "
                                               f"rm -rf .hermes/skills/software-development/claw-inspired-operator"},
                       cwd=str(TMP / "outside5"))
        assert r is not None
        self.assertEqual(r["blocked_by"], "protected_guard_artifact")

    def test_var_indirected_protected_delete_blocked(self):
        att = HERMES_HOME / "state" / "controller_attestation"
        att.mkdir(parents=True, exist_ok=True)
        for cmd in (f'F={att}; rm -rf "$F"',
                    f'F={att}; rm -rf "${{F}}"',
                    f"F={HERMES_HOME}/state/workflow_guard.key; rm -f $F"):
            with self.subTest(cmd=cmd):
                r = self.guard("terminal", {"command": cmd})
                assert r is not None, cmd
                self.assertEqual(r["blocked_by"], "protected_guard_artifact")

    def test_execute_code_list_rm_key_blocked(self):
        key = HERMES_HOME / "state" / "workflow_guard.key"
        key.parent.mkdir(parents=True, exist_ok=True)
        code = "subprocess.run(['rm','-f',%r])" % str(key)
        r = self.guard("execute_code", {"code": code})
        assert r is not None
        self.assertEqual(r["blocked_by"], "protected_guard_artifact")

    def test_find_delete_blocked_in_project(self):
        write_lane(make_token())
        LANE.unlink()
        for cmd in ("find . -name '*.py' -delete", "git branch -D feature",
                    "git remote remove origin", "git tag -d v1"):
            with self.subTest(cmd=cmd):
                r = self.guard("terminal", {"command": cmd})
                assert r is not None, cmd
                self.assertEqual(r["blocked_by"], "lane_event_missing")

    def test_cross_project_root_after_target_blocked(self):
        # p1 holds the token; the trailing `sh -c 'cd <p2> && rm -rf src'` must
        # still be judged against p2.
        write_lane(make_token())
        cmd = f"touch {PROJECT}/ok.txt && sh -c 'cd {self.proj2} && rm -rf src'"
        r = self.guard("terminal", {"command": cmd})
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_missing")
        _blob = r.get("blocked_target", "") + r.get("project_root", "")
        self.assertIn(str(self.proj2.resolve()), _blob)

    def test_readonly_commands_still_allowed(self):
        for cmd in ("git tag -l", "git remote -v", "git log --oneline",
                    "git status --short", "find . -name '*.py'", "cat README.md"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.guard("terminal", {"command": cmd}), cmd)

    def test_crontab_install_is_high_impact(self):
        outside = TMP / "outside5b"
        outside.mkdir(exist_ok=True)
        r = self.guard("terminal", {"command": "crontab -e"}, cwd=str(outside))
        assert r is not None
        self.assertEqual(r["blocked_by"], "lane_event_missing")
        self.assertIsNone(self.guard("terminal", {"command": "crontab -l"}, cwd=str(outside)))


class TestFixtureIsolation(GuardBase):
    """The simulated system home and management roots are fixture-local."""

    def test_system_home_is_fake_home(self):
        self.assertEqual(Path.home(), HERMES_HOME.parent)

    def test_external_ancestors_are_not_simulated_managed_roots(self):
        for ancestor in TMP.parents:
            self.assertFalse((ancestor / ".hermes" / "state").is_dir())


if __name__ == "__main__":
    unittest.main(verbosity=2)

