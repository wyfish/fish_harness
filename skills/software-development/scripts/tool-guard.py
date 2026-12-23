#!/usr/bin/env python3
"""Tool Guard — pre-tool enforcement against bypassing the workflow entry controller.

Detects file modifications made outside the software-development workflow.
Operates at L1.5 in the enforcement chain: between memory mandate (L1) and
gate enforcer (L2). Catches work done before a lane_event is recorded — the
telltale sign that the entry controller was never loaded.

Modes:
  check  — Scan for unauthorized file modifications (cron/watchdog use)
  block  — Fail-closed: non-zero exit if unauthorized work detected (pre-commit)
  engage — Router engagement proof: the router calls this after classification
            to generate a one-time nonce that record(1) will verify.
  record — Record a lane_event after the operator routes a task. REQUIRES a
            valid router engagement nonce (--router-nonce) to prevent bypass.
            Use --force only for emergency recovery from a stalled router.
  status — Show current workflow authorization state

Router Engagement Proof (REP) — anti-bypass:
  The record command previously accepted any --route from any working directory
  with --cwd, enabling a one-liner bypass: the agent could skip the entire entry
  controller and self-authorize with `tool-guard.py record --route fast --cwd <p>`.
  
  REP closes this: the router MUST call `engage` first (producing a time-limited,
  one-time-use nonce), and `record` MUST receive that nonce. Without a valid
  nonce, record refuses. The engagement file is HMAC-signed and expires after
  5 minutes — the agent cannot fabricate a valid nonce without knowing the
  signing secret (though same-user access to the key file is a known residual).

Detection logic:
  A file modification is *unauthorized* if:
  1. The project has .hermes/state/ (is Hermes-managed), AND
  2. No lane_event.json exists (entry controller never loaded), AND
  3. File mtime > last known clean state timestamp

Usage:
  # Router records engagement (called by engineering-workflow-router)
  python3 scripts/tool-guard.py engage --route lean --task "add CSV export" --cwd /path/to/project
  # → outputs: ROUTER_NONCE=<hex>

  # Operator records lane entry (called by claw-inspired-operator)
  python3 scripts/tool-guard.py record --route lean --task "add CSV export" \\
      --cwd /path/to/project --router-nonce <hex>

  # Emergency recovery (router stalled, nonce expired):
  python3 scripts/tool-guard.py record --route lean --task "..." \\
      --cwd /path/to/project --force

  # Check for unauthorized modifications (cron every 2 min)
  python3 scripts/tool-guard.py check

  # Pre-commit: block if unauthorized work exists
  python3 scripts/tool-guard.py block

  # Show current authorization status
  python3 scripts/tool-guard.py status
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROUTE_CONTRACTS_DIR = Path(__file__).resolve().parents[1] / "workflow-shared-references" / "scripts"
sys.path.insert(0, str(ROUTE_CONTRACTS_DIR))
from route_contracts import load_route_contracts

STATE_DIR = ".hermes/state"
LANE_EVENT_FILE = "lane_event.json"
ROUTER_ENGAGEMENT_FILE = ".router_engagement"  # hidden — one-time nonce from router
ROUTER_ENGAGEMENT_TTL_SEC = 300  # 5 minutes — nonce expires after this
# File patterns to skip (not "real" code changes)
SKIP_PATTERNS = {
    ".git", "__pycache__", ".pytest_cache", "dist", "node_modules",
    ".hermes", ".DS_Store", "*.pyc", "*.pyo",
}
# Extensions considered "code" (tool-guard only cares about these)
CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".go", ".rs", ".java", ".c", ".cpp",
    ".h", ".rb", ".php", ".swift", ".kt", ".scala", ".sh", ".bash", ".yaml",
    ".yml", ".toml", ".json", ".md", ".txt", ".cfg", ".ini", ".env",
    ".html", ".css", ".scss", ".sql", ".graphql", ".proto",
}
VALID_ROUTES = frozenset(load_route_contracts()["routes"])


def find_project_root(start: Path | None = None) -> Path | None:
    """Walk up from start to find a directory containing .hermes/state/."""
    current = (start or Path.cwd()).resolve()
    for _ in range(10):
        if (current / STATE_DIR).is_dir():
            return current
        parent = current.parent
        if parent == current:
            break
        current = parent
    return None


def find_state_dir(root: Path) -> Path:
    return root / STATE_DIR


def read_lane_event(state_dir: Path) -> dict | None:
    """Read the latest lane event. Returns None if never loaded."""
    path = state_dir / LANE_EVENT_FILE
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return None


def _guard_secret_path() -> Path:
    """Key file lives under HERMES_HOME/state/workflow_guard.key (shared across
    all projects, so the native guard in model_tools.py reads the same key)."""
    hermes_home = Path(os.environ.get("HERMES_HOME", str(Path.home() / ".hermes")))
    return hermes_home / "state" / "workflow_guard.key"


def _load_or_create_secret() -> bytes:
    """Load the signing secret, creating it (600 perms) on first use."""
    import secrets as _secrets
    env = os.environ.get("HERMES_WORKFLOW_GUARD_SECRET")
    if env:
        return env.encode()
    key_path = _guard_secret_path()
    if key_path.exists():
        raw = key_path.read_text().strip()
        if raw:
            return raw.encode()
    key_path.parent.mkdir(parents=True, exist_ok=True)
    secret = _secrets.token_hex(32)
    key_path.write_text(secret + "\n")
    os.chmod(key_path, 0o600)
    return secret.encode()


def _sign_lane_event(event: dict) -> dict:
    """Attach an HMAC-SHA256 signature over the forgeable fields (R6)."""
    import hmac as _hmac
    import hashlib as _hashlib
    secret = _load_or_create_secret()
    payload = _lane_event_signable_payload(event)
    event["sig"] = _hmac.new(secret, payload.encode(), _hashlib.sha256).hexdigest()
    return event


def validate_lane_event(state_dir: Path, project_root: Path, *, check_freshness: bool = True) -> dict | None:
    """Use the native pure validator; legacy tokens require fresh issuance."""
    try:
        env = os.environ.get("HERMES_WORKFLOW_GUARD_SECRET")
        secret = env.encode() if env else _guard_secret_path().read_text().strip().encode()
    except OSError:
        secret = None
    return _check_lane_event_token(state_dir / LANE_EVENT_FILE, project_root, secret,
                                   check_freshness=check_freshness)


def _lane_event_signable_payload(data: dict) -> str:
    """Schema 2 canonical JSON; all authorization fields are signed.

    Legacy pipe-delimited signatures are intentionally not accepted. Re-issue
    via engage -> record; do not auto-upgrade caller-controlled metadata.
    """
    import json as _json
    return _json.dumps({k: data.get(k) for k in (
        "version", "route", "task", "task_hash", "recorded_at",
        "project_root", "router_engagement", "session_id",
    )}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _lane_event_signature_valid(data: dict, secret: bytes | None) -> bool:
    """Fail closed on legacy schema, unknown fields, bad types or invalid HMAC."""
    import hmac as _hmac
    import hashlib as _hashlib
    fields = {"version", "route", "task", "task_hash", "recorded_at",
              "project_root", "router_engagement", "session_id", "sig"}
    if not secret or not isinstance(data, dict) or set(data) != fields:
        return False
    if data.get("version") != "2" or any(not isinstance(data[k], str) for k in fields):
        return False
    if len(data["sig"]) != 64:
        return False
    _expected = _hmac.new(secret, _lane_event_signable_payload(data).encode(),
                          _hashlib.sha256).hexdigest()
    return _hmac.compare_digest(_expected, data["sig"])


_ATTESTATION_DIRNAME = "controller_attestation"
_NO_VERIFY_WAIVER_FILE = "waiver_no_verify.json"
_DEFAULT_TOKEN_TTL_HOURS = 1.0
_DEFAULT_ATTESTATION_MAX_AGE_HOURS = 12.0


def _attestation_path(session_id: str) -> Path:
    """Per-session controller-load attestation written by the Hermes process."""
    safe = "".join(c if (c.isalnum() or c in "_.:-") else "_" for c in (session_id or "unbound"))
    return _guard_secret_path().parent / _ATTESTATION_DIRNAME / (safe + ".json")


_ATTESTATION_FIELDS = ("session_id", "skill", "attested_at", "pid", "skill_path")
_ATTESTATION_PATH_SUFFIX = "/software-development/claw-inspired-operator/SKILL.md"


def _attestation_payload(data: dict) -> str:
    return json.dumps({k: data.get(k) for k in _ATTESTATION_FIELDS},
                      sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _attestation_block_reason(session_id: str) -> str | None:
    """None when this session has a fresh, SIGNED `claw-inspired-operator` attestation.

    Mirrors the native guard: an unsigned JSON file dropped into the attestation
    directory (a guard-exempt Hermes path) must not count.
    """
    import math as _math
    import hmac as _hmac
    import hashlib as _hashlib
    try:
        secret = _load_or_create_secret()
    except OSError:
        return "lane_event_controller_not_loaded"
    try:
        data = json.loads(_attestation_path(session_id).read_text())
    except (OSError, ValueError):
        return "lane_event_controller_not_loaded"
    if not isinstance(data, dict) or set(data) != set(_ATTESTATION_FIELDS) | {"sig"}:
        return "lane_event_controller_not_loaded"
    if any(not isinstance(data[k], str) for k in _ATTESTATION_FIELDS):
        return "lane_event_controller_not_loaded"
    expected = _hmac.new(secret, _attestation_payload(data).encode(), _hashlib.sha256).hexdigest()
    if len(data["sig"]) != 64 or not _hmac.compare_digest(expected, data["sig"]):
        return "lane_event_controller_not_loaded"
    if data["session_id"] != session_id:
        return "lane_event_controller_not_loaded"
    expected_dir = str((_guard_secret_path().parent.parent / "skills" / "software-development"
                        / "claw-inspired-operator").resolve())
    if str(data["skill_path"]) != expected_dir:
        return "lane_event_controller_not_loaded"
    try:
        ts = datetime.fromisoformat(data["attested_at"])
        if ts.tzinfo is None:
            raise ValueError("naive attestation timestamp")
    except (ValueError, TypeError):
        return "lane_event_controller_not_loaded"
    try:
        max_h = float(os.environ.get("TOOL_GUARD_ATTESTATION_MAX_AGE_HOURS",
                                     str(_DEFAULT_ATTESTATION_MAX_AGE_HOURS)))
    except (TypeError, ValueError):
        return "lane_event_controller_not_loaded"
    if not _math.isfinite(max_h) or max_h <= 0:
        return "lane_event_controller_not_loaded"
    if (datetime.now(timezone.utc) - ts).total_seconds() > max_h * 3600:
        return "lane_event_controller_attestation_stale"
    return None


def _check_lane_event_token(token_path, project_root, guard_secret, *, check_freshness=True,
                            session_id=None, max_age_seconds=None) -> dict | None:
    """Validate schema, HMAC, engagement, project and TTL consistently.

    An engagement proves a local engage API call, NOT platform skill-loading
    attestation. Schema 1.x is fail-closed; migrate by fresh engage -> record.
    """
    import json as _json
    import os as _os
    import math as _math
    import hashlib as _hashlib
    from pathlib import Path as _Path
    from datetime import datetime as _dt, timezone as _tz, timedelta as _td

    def blocked(reason, detail):
        return {"error": "WORKFLOW GUARD BLOCKED — " + detail +
                " Re-issue through engage -> record (legacy tokens are not auto-migrated).",
                "blocked_by": reason, "project_root": str(project_root)}

    try:
        def unique_object(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("duplicate lane event field")
                result[key] = value
            return result
        _data = _json.loads(_Path(token_path).read_text(), object_pairs_hook=unique_object)
    except (ValueError, OSError, TypeError):
        return blocked("lane_event_corrupt", "lane_event is corrupt/unreadable.")
    if not isinstance(_data, dict):
        return blocked("lane_event_corrupt", "lane_event must be a JSON object.")
    if _data.get("version") != "2":
        return blocked("lane_event_legacy", "legacy/unsupported lane_event schema requires re-issuance.")
    if any(k in _data for k in ("timestamp", "created_at", "ts")):
        return blocked("lane_event_invalid", "timestamp aliases are forbidden; recorded_at is canonical.")
    if not _lane_event_signature_valid(_data, guard_secret):
        return blocked("lane_event_unsigned", "lane_event fields/signature missing or invalid.")
    if _data["route"] not in {"fast", "lean", "full", "exploratory", "investigation", "audit", "hotfix", "ai_release"}:
        return blocked("lane_event_invalid_route", "lane_event route invalid.")
    if not _data["router_engagement"] or _data["router_engagement"] == "MISSING":
        return blocked("lane_event_engagement_missing", "lane_event lacks verified local router engagement.")
    expected_hash = _hashlib.sha256(_data["task"].encode()).hexdigest()[:12] if _data["task"] else ""
    if _data["task_hash"] != expected_hash:
        return blocked("lane_event_invalid", "lane_event task hash mismatch.")
    if not _data["project_root"]:
        return blocked("lane_event_project_root_missing", "lane_event missing project_root.")
    try:
        if not _Path(_data["project_root"]).is_absolute() or _Path(_data["project_root"]).resolve() != _Path(project_root).resolve():
            return blocked("lane_event_project_root_mismatch", "lane_event project_root mismatch.")
    except (OSError, ValueError, TypeError):
        return blocked("lane_event_project_root_mismatch", "lane_event project_root invalid.")
    # L1.5b parity with the native guard: when a session is supplied, the token
    # must be platform-stamped for THAT session and that session must have
    # loaded the execution controller.
    if session_id is not None:
        bound = str(_data.get("session_id") or "")
        if not bound:
            return blocked("lane_event_session_missing",
                           "lane_event carries no platform-stamped session id; re-issue from this session.")
        if bound != str(session_id):
            return blocked("lane_event_session_mismatch",
                           "lane_event was issued to a different session; re-issue from this session.")
        reason = _attestation_block_reason(str(session_id))
        if reason:
            return blocked(reason,
                           "load the execution controller first: skill_view(name='claw-inspired-operator').")
    try:
        _ts = _dt.fromisoformat(_data["recorded_at"])
        if _ts.tzinfo is None:
            raise ValueError("timezone required")
    except (ValueError, TypeError):
        return blocked("lane_event_invalid", "recorded_at must be a timezone-aware ISO timestamp.")
    try:
        if max_age_seconds is not None:
            max_seconds = float(max_age_seconds)
        else:
            max_seconds = float(_os.environ.get("TOOL_GUARD_MAX_AGE_HOURS",
                                                str(_DEFAULT_TOKEN_TTL_HOURS))) * 3600.0
        if not _math.isfinite(max_seconds) or max_seconds <= 0:
            raise ValueError("positive finite TTL required")
    except (ValueError, TypeError, OverflowError):
        return blocked("lane_event_invalid", "TOOL_GUARD_MAX_AGE_HOURS must be positive and finite.")
    age = (_dt.now(_tz.utc) - _ts).total_seconds()
    if age < -300:
        return blocked("lane_event_future", "lane_event recorded_at is in the future (>5m skew).")
    if check_freshness and age > max_seconds:
        return blocked("lane_event_stale", "lane_event stale (TTL exceeded).")
    return None


# ── Router Engagement Proof (REP) — anti-bypass ──

def _engagement_path(state_dir: Path) -> Path:
    return state_dir / ROUTER_ENGAGEMENT_FILE


def _generate_engagement_nonce(state_dir: Path, route: str, task: str) -> str:
    """Generate a one-time router engagement nonce and write it to disk.

    The nonce is HMAC(secret, route|task|timestamp) so the record command
    can verify it was produced by a legitimate engage call (same secret).
    The engagement file itself is also HMAC-signed (sig field) to prevent
    fabrication of the entire engagement file (V6 bypass).
    """
    import hmac as _hmac
    import hashlib as _hashlib
    secret = _load_or_create_secret()
    now_ts = str(int(datetime.now(timezone.utc).timestamp()))
    payload = f"{route}|{task[:120]}|{now_ts}"
    nonce = _hmac.new(secret, payload.encode(), _hashlib.sha256).hexdigest()[:32]

    # Sign the engagement file itself to prevent fabrication (V6 fix)
    sig_payload = f"{nonce}|{route}|{task[:120]}|{now_ts}"
    eng_sig = _hmac.new(secret, sig_payload.encode(), _hashlib.sha256).hexdigest()[:32]

    engagement = {
        "nonce": nonce,
        "route": route,
        "task": task[:120],
        "created_at": now_ts,
        "consumed": False,
        "sig": eng_sig,
    }
    state_dir.mkdir(parents=True, exist_ok=True)
    _engagement_path(state_dir).write_text(json.dumps(engagement))
    return nonce


def _verify_and_consume_engagement(state_dir: Path, nonce: str,
                                   expected_route: str, expected_task: str) -> tuple[bool, str]:
    """Verify a router engagement nonce. Returns (valid, reason).

    On success, marks the engagement as consumed (one-time use).
    A nonce older than ROUTER_ENGAGEMENT_TTL_SEC is rejected.
    """
    eng_path = _engagement_path(state_dir)
    if not eng_path.exists():
        return False, "no router engagement found — router must call 'engage' first"

    try:
        engagement = json.loads(eng_path.read_text())
    except (json.JSONDecodeError, OSError):
        return False, "router engagement file corrupted"

    # Verify engagement file HMAC signature (V6 fix — prevents fabrication)
    eng_sig = engagement.get("sig", "")
    if not eng_sig:
        return False, "router engagement missing HMAC signature — file was fabricated, not issued by engage"
    import hmac as _hmac
    import hashlib as _hashlib
    secret = _load_or_create_secret()
    sig_payload = f"{engagement.get('nonce', '')}|{engagement.get('route', '')}|{engagement.get('task', '')}|{engagement.get('created_at', '')}"
    expected_sig = _hmac.new(secret, sig_payload.encode(), _hashlib.sha256).hexdigest()[:32]
    if not _hmac.compare_digest(eng_sig, expected_sig):
        return False, "router engagement HMAC invalid — file was fabricated, not issued by engage"

    if engagement.get("consumed"):
        return False, "router engagement already consumed (one-time use)"

    if engagement.get("nonce") != nonce:
        return False, "nonce mismatch — engagement was not issued by this router call"

    if engagement.get("route") != expected_route:
        return False, (f"route mismatch: engagement={engagement.get('route')} "
                       f"vs requested={expected_route}")
    if engagement.get("task") != expected_task[:120]:
        return False, "task mismatch: engagement was not issued for this task"

    # Check TTL
    try:
        created_ts = int(engagement["created_at"])
        now_ts = int(datetime.now(timezone.utc).timestamp())
        if created_ts > now_ts + 5:
            return False, "router engagement timestamp is in the future"
        if now_ts - created_ts > ROUTER_ENGAGEMENT_TTL_SEC:
            age_s = now_ts - created_ts
            return False, f"router engagement expired ({age_s}s > {ROUTER_ENGAGEMENT_TTL_SEC}s)"
    except (ValueError, KeyError, TypeError):
        return False, "router engagement timestamp invalid"

    # Consume the nonce (one-time use)
    engagement["consumed"] = True
    engagement["consumed_at"] = str(int(datetime.now(timezone.utc).timestamp()))
    eng_path.write_text(json.dumps(engagement))

    return True, "ok"


def write_lane_event(state_dir: Path, route: str, task: str = "",
                     session_id: str = "", router_nonce: str = "",
                     project_root: str = "") -> dict:
    """Record that the workflow entry controller was loaded.

    Includes task_hash for scope traceability — prevents one lane_event
    from being silently reused for entirely different work — and an
    HMAC-SHA256 signature (R6) so the native guard can reject forged tokens.

    router_nonce is the REP nonce from the router's engage call — stored
    for audit trail so post-hoc analysis can verify the router was engaged.
    """
    import hashlib
    task_hash = hashlib.sha256(task.encode()).hexdigest()[:12] if task else ""
    state_dir.mkdir(parents=True, exist_ok=True)
    event = {
        "route": route,
        "task": task,
        "task_hash": task_hash,
        "session_id": session_id,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(Path(project_root).resolve()),
        "version": "2",
        "router_engagement": router_nonce[:16] if router_nonce else "MISSING",
    }
    event = _sign_lane_event(event)
    (state_dir / LANE_EVENT_FILE).write_text(json.dumps(event, indent=2))
    return event


def should_skip(path: Path, root: Path) -> bool:
    """Check if a file should be skipped by the tool guard."""
    try:
        rel = path.relative_to(root)
    except ValueError:
        return True

    parts = rel.parts
    for part in parts:
        if part in SKIP_PATTERNS or part.startswith("."):
            return True

    # Check extensions
    if path.suffix and path.suffix not in CODE_EXTENSIONS:
        return True

    return False


def get_unauthorized_files(root: Path, state_dir: Path,
                           since: float | None = None) -> list[dict]:
    """Find files modified without workflow authorization.

    Returns list of {path, mtime, age_min} for unauthorized modifications.
    """
    lane_event = read_lane_event(state_dir)
    # A fresh signed lane authorizes edits AFTER record. Invalid/stale tokens
    # never grant a timestamp boundary; all visible files remain unauthorized.
    if validate_lane_event(state_dir, root) is None:
        return []
    auth_time = since if since is not None else 0

    unauthorized = []
    now = datetime.now().timestamp()

    for file_path in root.rglob("*"):
        if not file_path.is_file():
            continue
        if should_skip(file_path, root):
            continue

        mtime = file_path.stat().st_mtime
        if mtime > auth_time:
            age_sec = now - mtime
            unauthorized.append({
                "path": str(file_path.relative_to(root)),
                "mtime": mtime,
                "age_min": round(age_sec / 60, 1),
            })

    return sorted(unauthorized, key=lambda x: -x["mtime"])


# ── R9: filesystem-permission gate ──

def _project_code_files(root: Path) -> list[Path]:
    """All code files under root (CODE_EXTENSIONS, skipping caches/hidden)."""
    files = []
    for fp in root.rglob("*"):
        if not fp.is_file():
            continue
        if should_skip(fp, root):
            continue
        files.append(fp)
    return files


def _lock_project_files(root: Path) -> int:
    """Remove write permission (a-w) from all code files.  OS-level gate: the
    model cannot write files the OS marks read-only — this closes the residual
    indirect-write gap that static analysis cannot see."""
    count = 0
    for fp in _project_code_files(root):
        try:
            _mode = fp.stat().st_mode
            fp.chmod(_mode & ~0o222)  # clear write bits for all
            count += 1
        except OSError:
            pass
    return count


def _unlock_project_files(root: Path) -> int:
    """Restore owner write permission (u+w) on all code files."""
    count = 0
    for fp in _project_code_files(root):
        try:
            _mode = fp.stat().st_mode
            fp.chmod(_mode | 0o200)  # restore owner write bit
            count += 1
        except OSError:
            pass
    return count


def cmd_engage(args):
    """Router engagement — called by engineering-workflow-router after classification.

    Generates a one-time nonce that cmd_record will verify. Outputs the nonce
    as ROUTER_NONCE=<hex> for the operator to capture and pass to record.
    """
    root = Path(args.cwd) if args.cwd else find_project_root()
    if not root:
        print("ERROR: Not in a Hermes-managed project (no .hermes/state/ found)")
        return 1

    if args.route not in VALID_ROUTES:
        print(f"ERROR: Unknown route: {args.route}. Valid: {sorted(VALID_ROUTES)}")
        return 1
    state_dir = find_state_dir(root)
    nonce = _generate_engagement_nonce(state_dir, route=args.route,
                                       task=args.task or "")
    print(f"ROUTER_NONCE={nonce}")
    return 0


def _audit_token_rotation(state_dir: Path, action: str, bound: str, caller: str,
                          task: str = "", route: str = "") -> None:
    """Append an auditable record when a token binding is replaced or refused.

    Session ids are personal but not secret; they are hashed anyway so the audit
    file cannot be used as a session-id oracle.
    """
    import hashlib as _hl
    import json as _json
    from datetime import datetime as _dt, timezone as _tz
    try:
        rec = {
            "ts": _dt.now(_tz.utc).isoformat(),
            "action": action,
            "bound": _hl.sha256(bound.encode()).hexdigest()[:16] if bound else "",
            "caller": _hl.sha256(caller.encode()).hexdigest()[:16] if caller else "",
            "route": route,
            "task": task,
            "pid": os.getpid(),
        }
        path = Path(state_dir) / "lane_event.audit.jsonl"
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(_json.dumps(rec, ensure_ascii=False) + "\n")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except OSError:
        pass


def cmd_record(args):
    """Record a lane event — called by the operator after routing.

    REQUIRES a valid router engagement nonce (--router-nonce) to prevent
    the bypass where the agent self-authorizes without loading the entry
    controller. Use --force only for emergency recovery from a stalled
    router (nonce expired, router crashed, etc.).
    """
    root = Path(args.cwd) if args.cwd else find_project_root()
    if not root:
        print("ERROR: Not in a Hermes-managed project (no .hermes/state/ found)")
        return 1

    if args.route not in VALID_ROUTES:
        print(f"ERROR: Unknown route: {args.route}. Valid: {sorted(VALID_ROUTES)}")
        return 1
    state_dir = find_state_dir(root)

    # Never silently stomp a still-fresh token bound to another session: that
    # would let one session deny/replace another's authorization at will. A
    # same-session re-record stays allowed (the terminal env carries the caller
    # id). Checked BEFORE the engagement nonce is consumed so a refusal does not
    # burn the nonce.
    _existing = read_lane_event(state_dir)
    if _existing:
        _bound = str(_existing.get("session_id") or "").strip()
        _caller = (os.environ.get("HERMES_SESSION_ID") or "").strip()
        _fresh = bool(_bound) and validate_lane_event(state_dir, root) is None
        if _fresh and _bound != _caller and not getattr(args, "rotate", False):
            _audit_token_rotation(state_dir, "refused", _bound, _caller, args.task or "", args.route)
            print("ERROR: a fresh lane_event for this project is already bound to "
                  "another session. Re-issue from that session, let it expire, or "
                  "pass --rotate (audited) to replace it deliberately.")
            return 1
        if _fresh and _bound and _bound != _caller and getattr(args, "rotate", False):
            _audit_token_rotation(state_dir, "rotated", _bound, _caller, args.task or "", args.route)
            print("⚠️  Tool guard: --rotate replaced a fresh binding from another "
                  "session; this was written to state/lane_event.audit.jsonl.")

    # REP check: verify router engagement unless --force
    if args.force:
        print("⚠️  Tool guard: --force used — router engagement NOT verified. "
              "Audit trail will show router_engagement=MISSING.")
        router_nonce = ""
    elif args.router_nonce:
        valid, reason = _verify_and_consume_engagement(
            state_dir, args.router_nonce, args.route, args.task or "")
        if not valid:
            print(f"ERROR: Router engagement verification failed: {reason}")
            print("The entry controller (router) must call 'engage' before 'record'.")
            print("Load software-development → claw-inspired-operator → "
                  "engineering-workflow-router first.")
            print("Emergency: use --force to bypass (audit trail will flag this).")
            return 1
        router_nonce = args.router_nonce
    else:
        print("ERROR: --router-nonce is REQUIRED. The entry controller (router) "
              "must call 'engage' before 'record'.")
        print("This prevents bypassing the workflow entry controller.")
        print("Load: software-development → claw-inspired-operator → "
              "engineering-workflow-router")
        print("Emergency: use --force to bypass (audit trail will flag this).")
        return 1

    # Never silently stomp a still-fresh token bound to another session: that
    # would let one session deny/replace another's authorization at will. A
    # same-session re-record stays allowed (the terminal env carries the caller id).
    # (Checked above, before the nonce is consumed.)

    event = write_lane_event(
        state_dir,
        route=args.route,
        task=args.task or "",
        # Deliberately NOT caller-supplied: the runtime stamps the real session
        # id right after this call and re-signs the token.  A script that let the
        # model choose the session id would defeat cross-session replay defence.
        session_id="",
        router_nonce=router_nonce,
        project_root=str(root),
    )
    print(f"Tool guard: lane event recorded — route={event['route']} "
          f"task={event['task'][:60]}")
    # R9: authorization grants write access — unlock code files.
    if router_nonce:
        _n = _unlock_project_files(root)
        if _n:
            print(f"Tool guard: unlocked {_n} code file(s) — authorized writes enabled.")
    else:
        print("Tool guard: emergency audit event is NOT authorization; writes remain locked.")
    return 0


def cmd_check(args):
    """Machine JSON is one object; invalid authorization never means clean."""
    root = Path(args.cwd).resolve() if getattr(args, "cwd", None) else find_project_root()
    error = validate_lane_event(find_state_dir(root), root) if root else None
    unauthorized = []
    if root and error:
        try:
            unauthorized = get_unauthorized_files(root, find_state_dir(root))
        except OSError as exc:
            error = {"blocked_by": "scan_error", "error": f"Tool guard scan failed: {exc}"}
    report = {"clean": error is None, "authorized": root is not None and error is None,
              "managed": root is not None, "unauthorized": unauthorized, "error": error}
    if getattr(args, "format", "text") == "json":
        print(json.dumps(report, indent=2))
    elif error:
        print(error["error"], file=sys.stderr)
    elif getattr(args, "verbose", False):
        print("Tool guard: CLEAN — valid workflow authorization." if root else "Not a Hermes-managed project.")
    return (2 if error["blocked_by"] == "lane_event_stale" else 1) if error else 0


def cmd_block(args):
    """Fail closed in managed projects regardless of file mtimes."""
    root = Path(args.cwd).resolve() if getattr(args, "cwd", None) else find_project_root()
    if not root:
        return 0
    error = validate_lane_event(find_state_dir(root), root)
    if error:
        print(error["error"], file=sys.stderr)
        return 2 if error["blocked_by"] == "lane_event_stale" else 1
    return 0


def cmd_status(args):
    """Same authorization verdict as block/check/unlock and native guard."""
    root = Path(args.cwd).resolve() if getattr(args, "cwd", None) else find_project_root()
    if not root:
        print("Not a Hermes-managed project.")
        return 0
    error = validate_lane_event(find_state_dir(root), root)
    if error:
        print(error["error"])
        return 2 if error["blocked_by"] == "lane_event_stale" else 1
    event = read_lane_event(find_state_dir(root))
    if not isinstance(event, dict):
        print("Tool guard: lane event changed while reading; re-run validation.")
        return 1
    _bound = str(event.get("session_id") or "")
    if not _bound:
        # Token-intrinsic checks pass, but the native guard additionally
        # requires a platform-stamped session id + controller attestation.
        print(f"AUTHORIZED (unbound): route={event.get('route', '?')} "
              f"recorded_at={event.get('recorded_at', '?')} session_id=<unset> — "
              "the native L1.5 guard rejects unbound tokens; run engage -> record "
              "from the working session.")
        return 0
    print(f"AUTHORIZED: route={event.get('route', '?')} recorded_at={event.get('recorded_at', '?')} "
          f"session={_bound}")
    return 0


def cmd_waive(args):
    """Mint a short-lived signed waiver — the only way past a hook-bypass block.

    `git commit/push --no-verify` (or `-c core.hooksPath=...`) skips the L2
    gate entirely; the native L1.5 guard refuses it unless a waiver for THIS
    project exists and has not expired. Waivers are audited: a reason is
    mandatory and the lifetime is capped at 60 minutes.
    """
    from datetime import timedelta
    import hmac as _hmac
    import hashlib as _hashlib

    root = Path(args.cwd).resolve() if getattr(args, "cwd", None) else find_project_root()
    if not root:
        print("ERROR: Not in a Hermes-managed project (no .hermes/state/ found)")
        return 1
    if args.kind != "no-verify":
        print(f"ERROR: unsupported waiver kind: {args.kind} (only 'no-verify')")
        return 1
    reason = (args.reason or "").strip()
    if not reason:
        print("ERROR: --reason is required (waivers are audited)")
        return 1
    try:
        minutes = float(args.minutes)
    except (TypeError, ValueError):
        print("ERROR: --minutes must be a number")
        return 1
    if not (0 < minutes <= 60):
        print("ERROR: --minutes must be within (0, 60]")
        return 1

    secret = _load_or_create_secret()
    state_dir = find_state_dir(root)
    state_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    data = {
        "version": "1",
        "kind": "no-verify",
        "project_root": str(root),
        "reason": reason,
        "created_at": now.isoformat(),
        "expires_at": (now + timedelta(minutes=minutes)).isoformat(),
    }
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    data["sig"] = _hmac.new(secret, payload.encode(), _hashlib.sha256).hexdigest()
    (state_dir / _NO_VERIFY_WAIVER_FILE).write_text(json.dumps(data, indent=2))
    print(f"Tool guard: waiver '{args.kind}' recorded — expires {data['expires_at']} (reason: {reason})")
    return 0


def cmd_lock(args):
    """Lock project code files (remove write permission) — OS-level gate.

    Use when no valid lane_event exists / the token has expired, so the model
    cannot write project files even through indirect vectors (scripts, builds)
    that static analysis cannot see."""
    root = Path(args.cwd) if args.cwd else find_project_root()
    if not root:
        print("ERROR: Not in a Hermes-managed project (no .hermes/state/ found)")
        return 1
    n = _lock_project_files(root)
    print(f"Tool guard: LOCKED {n} code file(s) in {root} — write permission removed.")
    return 0


def cmd_unlock(args):
    """Restore write permission on project code files.

    REQUIRES a valid lane_event (engage→record must have been completed first).
    This prevents the lock→unlock bypass (V10) where the attacker skips the
    entry controller entirely.
    """
    root = Path(args.cwd) if args.cwd else find_project_root()
    if not root:
        print("ERROR: Not in a Hermes-managed project (no .hermes/state/ found)")
        return 1

    # REP check: unlock requires a valid lane_event (engage→record must have run)
    state_dir = find_state_dir(root)
    error = validate_lane_event(state_dir, root)
    if error:
        print(error["error"])
        return 1

    n = _unlock_project_files(root)
    print(f"Tool guard: UNLOCKED {n} code file(s) in {root}.")
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Tool Guard — pre-tool enforcement against workflow bypass"
    )
    sub = parser.add_subparsers(dest="command")

    p_engage = sub.add_parser("engage", help="Prove local engage API call, not platform skill-loading attestation; generate nonce")
    p_engage.add_argument("--route", required=True, choices=sorted(VALID_ROUTES))
    p_engage.add_argument("--task", default="")
    p_engage.add_argument("--cwd", default=None,
                          help="Project root (default: auto-detect from cwd)")

    p_record = sub.add_parser("record", help="Record lane event after operator routes")
    p_record.add_argument("--route", required=True, choices=sorted(VALID_ROUTES))
    p_record.add_argument("--task", default="")
    p_record.add_argument("--cwd", default=None,
                          help="Project root to record against (default: auto-detect from cwd)")
    p_record.add_argument("--router-nonce", default=None,
                          help="REP nonce from 'engage' (required unless --force)")
    p_record.add_argument("--force", action="store_true",
                          help="Record MISSING engagement for a documented recovery; "
                               "the resulting token is NOT valid authorization")
    p_record.add_argument("--rotate", action="store_true",
                          help="Allow replacing a fresh token that is still bound to another session")

    p_check = sub.add_parser("check", help="Check for unauthorized modifications")
    p_check.add_argument("--verbose", "-v", action="store_true")
    p_check.add_argument("--format", choices=["text", "json"], default="text")

    p_block = sub.add_parser("block", help="Fail-closed: block if unauthorized work exists")

    p_status = sub.add_parser("status", help="Show current authorization status")
    for project_parser in (p_check, p_block, p_status):
        project_parser.add_argument("--cwd", default=None,
                                    help="Explicit project root; never inferred from unrelated invocation cwd")

    p_lock = sub.add_parser("lock", help="Lock project code files (remove write permission)")
    p_lock.add_argument("--cwd", default=None)

    p_unlock = sub.add_parser("unlock", help="Unlock project code files (restore write permission)")
    p_unlock.add_argument("--cwd", default=None)

    p_waive = sub.add_parser("waive", help="Mint a short-lived signed waiver (audited)")
    p_waive.add_argument("--kind", required=True, choices=["no-verify"],
                         help="Waiver kind (only 'no-verify' today)")
    p_waive.add_argument("--reason", required=True, help="Why the gate is being skipped (audited)")
    p_waive.add_argument("--minutes", type=float, default=30.0,
                         help="Waiver lifetime in minutes (max 60, default 30)")
    p_waive.add_argument("--cwd", default=None)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return 1

    return {
        "engage": cmd_engage,
        "record": cmd_record,
        "check": cmd_check,
        "block": cmd_block,
        "status": cmd_status,
        "lock": cmd_lock,
        "unlock": cmd_unlock,
        "waive": cmd_waive,
    }[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
