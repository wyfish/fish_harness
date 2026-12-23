#!/usr/bin/env python3
from __future__ import annotations

"""Fail-closed route gate enforcer for CI and explicit gate checks.

The pack ships no git commit hook: run this from CI or invoke it explicitly.
"""

import argparse
import hashlib
import hmac
import json
import subprocess
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from route_contracts import level_at_least, load_route_contracts, read_context, dependency_context_valid, resolve_mode_contract


STATE_DIR = Path(".hermes/state")
MANIFEST = load_route_contracts()
ROUTES = MANIFEST["routes"]
EVIDENCE_CLASSES = tuple(MANIFEST["evidence_classes"])
REVIEW_EVIDENCE_BY_ROLE = {
    role: tuple(fields) for role, fields in MANIFEST["review_evidence_by_role"].items()
}
PLACEHOLDER_TERMS = {"placeholder", "todo", "tbd", "n/a", "pass", "ok", "done"}
HARD_PLACEHOLDER_TERMS = {"placeholder", "todo", "tbd"}
SOFT_PLACEHOLDER_TERMS = PLACEHOLDER_TERMS - HARD_PLACEHOLDER_TERMS
REVIEW_TYPES = {"independent", "acceptance", "quality"}
# A build/parse step only exists for these surfaces; a docs-only change must not be
# forced to invent a compile row (or an "n/a" one, which the validator then rejects).
BUILDABLE_SUFFIXES = (".py", ".pyi", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go",
                      ".rs", ".java", ".kt", ".c", ".h", ".cc", ".cpp", ".cs", ".rb", ".php",
                      ".swift", ".scala", ".sh", ".sql", ".proto")
TEST_ARTIFACT_NAMES = {"test-results.xml", "coverage.json", ".coverage"}


def _read_json(path: Path) -> tuple[dict | None, str | None]:
    if not path.exists():
        return None, None
    try:
        data = json.loads(path.read_text())
        return (data, None) if isinstance(data, dict) else (None, "JSON root must be an object")
    except (json.JSONDecodeError, OSError) as exc:
        return None, f"Invalid JSON: {exc}"


def _get_route(state_dir: Path) -> str | None:
    context, error = read_context(state_dir / "context.yaml")
    if error:
        return None
    route = context.get("route", "").strip()
    if route:
        return route
    plan, _ = _read_json(state_dir / "plan.json")
    return str(plan.get("route", "")).strip() if plan else None


def _read_lane_event(state_dir: Path) -> dict | None:
    event, error = _read_json(state_dir / "lane_event.json")
    return event if not error else None


def _canonical_lane_event_dir(candidate_root: Path) -> Path:
    """Where tool-guard writes the single project authorization token."""
    return (Path(candidate_root) / ".hermes" / "state").resolve()


def _resolve_lane_event_dir(state_dir: Path, candidate_root: Path) -> Path | None:
    """Locate the lane_event.json that authorizes this lane.

    The token is a per-project artifact, not a per-lane one: tool-guard writes
    exactly one `lane_event.json` at `<candidate_root>/.hermes/state/`. Lanes may
    keep their plan/reviews/verification in any `--state-dir`, so when that dir
    has no token of its own (e.g. a global task directory), resolve it from the
    canonical project state dir instead of failing with 'corrupt/unreadable'.
    """
    direct = Path(state_dir) / "lane_event.json"
    if direct.exists():
        return state_dir
    canonical = _canonical_lane_event_dir(candidate_root)
    if (canonical / "lane_event.json").exists():
        return canonical
    found = _find_lane_event(state_dir)
    return found.parent if found else None


def _guard_validator():
    """Load the single authorization implementation; never duplicate its HMAC."""
    import importlib.util
    path = Path(__file__).resolve().parents[2] / "scripts/tool-guard.py"
    spec = importlib.util.spec_from_file_location("l2_tool_guard", path)
    if not spec or not spec.loader:
        raise ImportError("Workflow guard validator unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.validate_lane_event


def _validate_lane_event(state_dir: Path, route: str, candidate_root: Path) -> str | None:
    """Live authorization always enforces schema 2, HMAC, project and TTL."""
    lane_event_dir = _resolve_lane_event_dir(state_dir, candidate_root)
    if lane_event_dir is None:
        return "Lane event missing: no lane_event.json under state_dir or the project's canonical .hermes/state"
    try:
        failure = _guard_validator()(lane_event_dir, candidate_root)
    except (OSError, ValueError, ImportError) as exc:
        return f"Lane event validator unavailable: {exc}"
    if failure:
        return "Lane event HMAC/router engagement validation failed: " + failure["error"]
    event = _read_lane_event(lane_event_dir)
    if not event or event.get("route") != route:
        return "Lane event route mismatch with selected registered route"
    return None


def _validate_archived_lane_event(archive_directory: Path, route: str, candidate_root: Path,
                                  *, candidate_fingerprint: str | None = None,
                                  commit: str | None = None) -> str | None:
    """Historical authorization only for receipt-verified canonical archives.

    Receipt integrity is local evidence, not platform identity attestation.
    Watchdog supplies scanned commit/fingerprint to enforce historical lineage.
    The live validator has no option to disable freshness.
    """
    from archive_ledger import validate_archive_receipt
    directory = Path(archive_directory).resolve()
    archive_root = Path(candidate_root).resolve() / ".hermes/archive"
    # Never let canonical workflow evidence become an external symlink alias.
    if archive_root.parent.is_symlink() or archive_root.is_symlink() or archive_root.resolve() != archive_root:
        return "Historical archive root must be a real canonical project directory"
    if Path(archive_directory).is_symlink() or directory.parent != archive_root or directory == archive_root:
        return "Historical lane validation requires a canonical project archive entry"
    try:
        receipt = validate_archive_receipt(directory, candidate_fingerprint, commit)
        if receipt.get("route") != route:
            return "Historical archive receipt route mismatch"
        evidence = directory / "evidence"
        if evidence.is_symlink() or evidence.resolve().parent != directory:
            return "Historical archive evidence path is invalid"
        failure = _guard_validator()(evidence, candidate_root, check_freshness=False)
        if failure:
            return "Historical lane event validation failed: " + failure["error"]
        event = _read_lane_event(evidence)
        if not event or event.get("route") != route:
            return "Historical lane event route mismatch"
    except (OSError, ValueError, ImportError, TypeError) as exc:
        return f"Historical archive authorization failed: {exc}"
    return None


def _artifact_exists(state_dir: Path, artifact: str) -> bool:
    alternatives = artifact.split("|")
    for name in alternatives:
        path = state_dir / name
        if name.endswith("/"):
            if path.is_dir() and any(path.iterdir()):
                return True
        elif path.exists() and (not path.is_file() or path.stat().st_size > 0):
            return True
    return False


def _nonempty_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _nonempty_evidence(value: object) -> bool:
    return bool(
        _nonempty_text(value)
        or (isinstance(value, list) and value and all(_nonempty_text(item) for item in value))
    )


def _validate_investigation_closeout(closeout: dict | None) -> str | None:
    if not closeout:
        return "Investigation closeout is missing or invalid"
    decision = closeout.get("decision")
    if decision not in {"handoff", "no_change"}:
        return "Investigation closeout requires handoff or no_change decision"
    if not _nonempty_text(closeout.get("diagnosis")):
        return "Investigation closeout requires a diagnosis"
    if not _nonempty_evidence(closeout.get("evidence")):
        return "Investigation closeout requires evidence"
    if decision == "handoff" and closeout.get("handoff_target") not in {"fast", "lean", "full", "hotfix", "ai_release"}:
        return "Investigation handoff closeout requires a registered implementation handoff_target"
    if decision == "no_change" and not _nonempty_text(closeout.get("no_fix_result")):
        return "Investigation no_change closeout requires a truthful no_fix_result"
    return None


def _audit_scope_files(candidate_root: Path, state_dir: Path, paths: list[str]) -> dict[str, str]:
    """Read the controlled scope, not all writable report/scratch artifacts."""
    root = candidate_root.resolve()
    state = state_dir.resolve()
    files: dict[str, str] = {}
    for name in paths:
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Audit scope paths must be candidate-relative')
        target = root / relative
        if any(parent.is_symlink() for parent in [target, *target.parents] if parent != root):
            raise ValueError('Audit controlled scope must not be a symlink')
        if not target.exists():
            raise ValueError('Audit scope target missing: ' + name)
        entries = [target] if target.is_file() else target.rglob('*')
        for path in entries:
            rel = path.relative_to(root)
            if (state == path or state in path.parents or rel.parts[0] in {'.git', 'scratch'}
                    or path == root / '.hermes/archive' or root / '.hermes/archive' in path.parents):
                continue
            # Even an alias with identical bytes must not redirect the audited source.
            if any(parent.is_symlink() for parent in [path, *path.parents] if parent != root):
                raise ValueError('Audit controlled source must not be a symlink')
            if path.is_file():
                files[rel.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def _validate_audit_readonly(state_dir: Path, candidate_root: Path) -> str | None:
    """Compare an explicit scoped baseline to this actual candidate.

    This detects controlled-source writes at exit; it is not OS write prevention
    or platform attestation. Baselines are evidence, not trusted identities.
    """
    baseline, error = _read_json(state_dir / 'audit-scope.json')
    report, _ = _read_json(state_dir / 'audit-report.json')
    try:
        if error:
            return 'Audit scope baseline is invalid: ' + error
        if baseline:
            if baseline.get('candidate_root') != str(candidate_root.resolve()):
                return 'Audit scope baseline candidate root mismatch'
            paths = baseline.get('paths')
            before = baseline.get('source_fingerprints_before')
            if not (isinstance(paths, list) and paths and all(_nonempty_text(p) for p in paths)
                    and isinstance(before, dict) and all(isinstance(k, str) and isinstance(v, str)
                        and re.fullmatch(r'[0-9a-f]{64}', v) for k, v in before.items())):
                return 'Audit scope requires explicit paths and source baseline hashes'
            # A JSON report's path scope must agree; Markdown may describe scope
            # narratively while the companion manifest remains machine authority.
            if report and report.get('scope') not in paths:
                return 'Audit report scope does not match bound audit scope'
            actual = _audit_scope_files(candidate_root, state_dir, paths)
        elif report and isinstance(report.get('source_fingerprint_before'), str):
            # Existing single-source report shape binds its baseline to the exact
            # scope path; never compare it to an unrelated whole-tree fingerprint.
            scope = report.get('scope')
            if not isinstance(scope, str) or not scope.strip():
                return 'Audit source baseline requires explicit scope'
            actual = _audit_scope_files(candidate_root, state_dir, [scope])
            if len(actual) != 1 or scope not in actual:
                return 'Single-source audit baseline must bind one controlled source'
            before = {scope: report['source_fingerprint_before']}
        else:
            return 'Audit requires a scope-bound source baseline (audit-scope.json)'
        if actual != before:
            return 'Audit read-only violation: controlled source changed from scoped baseline'
    except (OSError, ValueError, TypeError) as exc:
        return 'Audit scope validation failed: ' + str(exc)
    return None


def _validate_exploratory_closeout(closeout: dict | None, state_dir: Path,
                                   fingerprint: str) -> str | None:
    if not closeout or not isinstance(closeout.get('decision'), str) or closeout['decision'] not in {'keep', 'discard', 'next'}:
        return 'Exploratory closeout requires keep, discard, or next'
    if not _nonempty_evidence(closeout.get('evidence')):
        return 'Exploratory closeout requires experiment/result evidence'
    if not _nonempty_text(closeout.get('result') or closeout.get('reason')):
        return 'Exploratory closeout requires observed result or truthful shortfall'
    if closeout.get('no_brief') is not True:
        if not _nonempty_text(closeout.get('experiment')) or not _nonempty_text(closeout.get('next')):
            return 'Full exploratory closeout requires experiment summary and explicit next/stop'
        if not isinstance(closeout.get('verdict'), str) or closeout['verdict'] not in {'VALIDATED', 'PARTIAL', 'INVALIDATED', 'INCONCLUSIVE'}:
            return 'Exploratory result requires explicit verdict'
    for ref in ([closeout['execution_ref']] if 'execution_ref' in closeout else []):
        if not _execution_ref(state_dir, ref, fingerprint):
            return 'Exploratory execution reference missing, stale or invalid'
    try:
        started = datetime.fromisoformat(closeout['started_at'].replace('Z', '+00:00'))
        ended = datetime.fromisoformat(closeout['ended_at'].replace('Z', '+00:00'))
        if started.utcoffset() is None or ended.utcoffset() is None:
            raise ValueError('timezone required')
        if ended <= started or ended > datetime.now(timezone.utc):
            raise ValueError('time ordering/future evidence')
        limit = ROUTES['exploratory']['entry']['time_box_hours'] * 3600
        if (ended - started).total_seconds() >= limit:
            if (closeout.get('decision') == 'keep' or closeout.get('verdict') != 'INCONCLUSIVE'
                    or not _nonempty_text(closeout.get('shortfall')) or not _nonempty_text(closeout.get('next'))):
                return 'Exploratory timebox expired; close inconclusive with shortfall and explicit next/stop'
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        return 'Exploratory closeout requires legal timebox deadline evidence: ' + str(exc)
    return None


def _validate_audit_report(state_dir: Path) -> str | None:
    report, parse_error = _read_json(state_dir / "audit-report.json")
    if parse_error:
        return "Audit report must be a valid structured audit-report.json object"
    if not report:
        path = state_dir / "audit-report.md"
        if not path.is_file():
            return "Audit report requires structured JSON or registered Markdown sections"
        sections = re.split(r"(?m)^#{1,6}\s+", path.read_text())
        required = ROUTES["audit"]["markdown_sections"]
        found = {}
        for section in sections[1:]:
            heading, _, body = section.partition("\n")
            key = heading.strip().lower()
            if key in required and body.strip():
                found[key] = body.strip()
        if set(found) != set(required):
            return "Audit Markdown requires nonempty structured Scope, Evidence, Findings, Handoff sections"
        return None
    if not _nonempty_text(report.get("scope")):
        return "Structured audit report requires scope"
    if not _nonempty_evidence(report.get("evidence")):
        return "Structured audit report requires evidence"
    if not isinstance(report.get("findings"), list):
        return "Structured audit report requires findings array"
    if not _nonempty_text(report.get("handoff")):
        return "Structured audit report requires handoff"
    return None


def compute_candidate_fingerprint(candidate_root: Path, state_dir: Path) -> str:
    """Hash the candidate; only canonical .hermes/archive is archive evidence.

    Arbitrary directories named archive remain source and affect the hash.
    """
    root = candidate_root.resolve()
    excluded_state = state_dir.resolve()
    excluded_archive = root / ".hermes/archive"
    canonical_state = root / ".hermes/state"
    rows: list[str] = []
    excluded_parts = {".git", "__pycache__", ".pytest_cache", "dist"}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or any(part in excluded_parts for part in path.parts):
            continue
        resolved = path.resolve()
        if excluded_archive in path.parents or canonical_state in path.parents:
            continue
        if resolved == excluded_state or excluded_state in resolved.parents:
            continue
        relative = path.relative_to(root).as_posix()
        rows.append(f"{relative}\0{hashlib.sha256(path.read_bytes()).hexdigest()}")
    return hashlib.sha256(("candidate-fingerprint-v2\n" + "\n".join(rows)).encode()).hexdigest()


def compute_scope_fingerprint(candidate_root: Path, files: list[str]) -> str:
    """Fingerprint only the reviewed surface (scope-scoped staleness).

    A review stays valid while every file it actually reviewed is byte-identical,
    even if the whole-tree fingerprint drifted in an unrelated file. Presence and
    deletion are part of the scope identity.
    """
    root = candidate_root.resolve()
    rows: list[str] = []
    for name in sorted(set(files)):
        target = root / name
        if not target.is_file():
            rows.append(f"{name}\0ABSENT")
            continue
        rows.append(f"{name}\0{hashlib.sha256(target.read_bytes()).hexdigest()}")
    return hashlib.sha256(("scope-fingerprint-v1\n" + "\n".join(rows)).encode()).hexdigest()


def _scope_files(value: object, candidate_root: Path) -> list[str] | None:
    """Validate a declared covered_files scope; None when unusable.

    A scope entry must be an existing regular file inside the candidate. A typo,
    a deleted file or a symlink is not "stable forever": it makes the scope
    unusable, so the review falls back to whole-tree binding and goes STALE.
    """
    if not isinstance(value, list) or not value:
        return None
    root = candidate_root.resolve()
    files: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip() or item != item.strip():
            return None
        relative = Path(item)
        if relative.is_absolute() or ".." in relative.parts:
            return None
        target = root / relative
        if not target.is_file() or target.is_symlink():
            return None
        if root not in target.resolve().parents:
            return None
        files.append(relative.as_posix())
    return files


def _review_candidate_ok(review: dict, candidate_root: Path, actual_fingerprint: str) -> tuple[bool, str]:
    """Whole-tree match, or a still-current reviewed scope (drift elsewhere).

    Returns (ok, note) where note is "exact", "" or a drift explanation.
    """
    declared = review.get("candidate_fingerprint")
    if isinstance(declared, str) and declared.strip() == actual_fingerprint:
        return True, "exact"
    files = _scope_files(review.get("covered_files"), candidate_root)
    if not files:
        return False, ""
    # A declared scope cannot be smaller than the change size the review claims.
    declared_files = review.get("changed_files_count")
    if type(declared_files) is int and declared_files > len(files):
        return False, ""
    scope_fingerprint = review.get("scope_fingerprint")
    if not isinstance(scope_fingerprint, str) or not scope_fingerprint.strip():
        return False, ""
    if compute_scope_fingerprint(candidate_root, files) != scope_fingerprint.strip():
        return False, ""
    return True, "scope-stable"


def _blocking_findings_ok(review: dict, *, require: bool = False) -> bool:
    """Only blocking findings can fail a review; non-blocking are follow-ups.

    Omitting the field must not be a way to skip grading: when the route
    requires graded findings, the count has to be present and be an integer.
    """
    blocking = review.get("blocking_findings")
    nonblocking = review.get("nonblocking_findings")
    if nonblocking is not None and (type(nonblocking) is not int or nonblocking < 0):
        return False
    if blocking is None:
        return not require
    if type(blocking) is not int or blocking < 0:
        return False
    return blocking == 0


def _substantive_evidence(value: object) -> bool:
    if isinstance(value, dict):
        return bool(value.get("type") and _substantive_evidence(value.get("summary") or value.get("output")))
    if isinstance(value, list):
        return bool(value and all(_substantive_evidence(item) for item in value))
    if not isinstance(value, str):
        return False
    normalized = " ".join(value.lower().split()).strip(" .:-_")
    # Honest non-execution markers only. Legitimate probe wording ("synthetic
    # fixture data", "fixture only") must not read as fabrication: the execution
    # reference, not prose, is what binds an evidence class to a real command.
    if any(term in normalized for term in ("not executed", "not run", "fabricated")):
        return False
    tokens = normalized.split()
    if len(normalized) < 12:
        return False
    if any(token in HARD_PLACEHOLDER_TERMS for token in tokens):
        return False
    if all(token in PLACEHOLDER_TERMS for token in tokens):
        return False
    if normalized in PLACEHOLDER_TERMS:
        return False
    # "<class> ok|pass|done" with nothing else is a placeholder; the same word
    # inside a real result ("compile ok (py_compile exit 0, 3 files)") is not.
    if (any(token in SOFT_PLACEHOLDER_TERMS for token in tokens)
            and any(token in EVIDENCE_CLASSES for token in tokens)):
        residual = " ".join(token for token in tokens
                            if token not in SOFT_PLACEHOLDER_TERMS
                            and token not in EVIDENCE_CLASSES)
        if len(residual) < 12:
            return False
    if normalized in {f"{kind} success" for kind in EVIDENCE_CLASSES}:
        return False
    return True


def _identity(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _scope_identifier_ok(value: object) -> bool:
    """A stable scope ID is not an evidence paragraph; no prose-length minimum."""
    normalized = _identity(value).strip(" .:-_<>")
    tokens = normalized.split()
    return bool(normalized and not any(token in HARD_PLACEHOLDER_TERMS for token in tokens)
                and not all(token in PLACEHOLDER_TERMS for token in tokens))


def _reviewer_id(review: dict) -> str:
    return _identity(review.get("reviewer_id") or review.get("reviewer"))


def contract_identity_rule(route: str) -> str:
    """Route-declared reviewer identity rule.

    all_distinct (default) keeps every required role on its own identity;
    implementer_distinct lets one reviewer hold all roles of a single packet;
    independent_distinct keeps the independent reviewers distinct from each other
    while letting one of them also issue the acceptance and quality verdicts.
    """
    rule = (ROUTES.get(route) or {}).get("reviewer_identity_rule", "all_distinct")
    return rule if rule in {"all_distinct", "implementer_distinct", "independent_distinct"} else "all_distinct"


def identity_rule_errors(rule: str, reviewer_ids: list[str], independent_ids: list[str]) -> list[str]:
    """Identity uniqueness failures for the declared rule.

    Implementer exclusion is enforced separately; this only decides whether the
    required review roles may share an identity. `independent_distinct` exists so
    a full-route change can keep two genuinely independent reviewers and still
    collect acceptance and quality from one of them instead of minting roles.
    """
    if _identity(rule) == "all_distinct":
        return [] if len(reviewer_ids) == len(set(reviewer_ids)) else [
            "Reviewers must be distinct across required review roles"]
    if _identity(rule) == "independent_distinct":
        return [] if len(independent_ids) == len(set(independent_ids)) else [
            "Independent reviewers must have distinct identities"]
    return []


AC_VERDICT_STATES = {"met", "not_met", "unknown"}


def _actual_buildable_changes(root: Path, covered: list) -> list[str]:
    """Buildable files the repository actually changed but the review did not declare.

    The compile exemption cannot be self-certified: a source change declared as docs
    would otherwise pass with no parse evidence. Returns [] when git cannot answer.
    """
    try:
        outside = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"],
                                 capture_output=True, timeout=10)
        if outside.returncode:
            return []
        diff = subprocess.run(["git", "-C", str(root), "diff", "--name-only", "HEAD"],
                              capture_output=True, text=True, timeout=10)
        extra = subprocess.run(["git", "-C", str(root), "ls-files", "--others", "--exclude-standard"],
                               capture_output=True, text=True, timeout=10)
        if diff.returncode or extra.returncode:
            return []
    except (OSError, subprocess.SubprocessError):
        return []
    declared = {str(name) for name in covered}
    changed = [line.strip() for line in (diff.stdout + "\n" + extra.stdout).splitlines() if line.strip()]
    return [name for name in changed
            if name.lower().endswith(BUILDABLE_SUFFIXES) and name not in declared]


def _required_evidence(review: dict, review_type: str, root: Path | None = None) -> tuple[str, ...]:
    """Role evidence minus rows the change surface cannot supply."""
    fields = REVIEW_EVIDENCE_BY_ROLE.get(review_type, ())
    covered = review.get("covered_files")
    if review_type == "independent" and isinstance(covered, list) and covered:
        if not any(str(name).lower().endswith(BUILDABLE_SUFFIXES) for name in covered):
            # Exempt only when no undeclared buildable file moved in the real diff.
            if root is None or not _actual_buildable_changes(root, covered):
                fields = tuple(field for field in fields if field != "compile")
    return fields


def _accepted_ac_ids(plan: dict | None) -> set[str]:
    """Read accepted business scope from the plan, never from reviewer claims."""
    if (not plan or not _exact_tokens([plan.get("plan_revision")])
            or not _exact_tokens([plan.get("approved_by")])
            or _identity(plan["approved_by"]) == _identity(plan.get("implementer_id"))):
        raise ValueError("Accepted requirements require plan_revision and independent plan.approved_by")
    criteria = plan.get("acceptance_criteria")
    if not isinstance(criteria, list) or not criteria:
        raise ValueError("Accepted requirements require complete plan.acceptance_criteria")
    ids = []
    for criterion in criteria:
        if (not isinstance(criterion, dict) or not _exact_tokens([criterion.get("id")])
                or not _nonempty_text(criterion.get("text"))
                or not _exact_tokens([criterion.get("source_ref")])):
            raise ValueError("Each accepted criterion requires exact id, text and original source_ref")
        ids.append(criterion["id"])
    if len(ids) != len(set(ids)):
        raise ValueError("Accepted requirement IDs must be unique")
    return set(ids)


def _ac_verdict_ok(review: dict, expected_ids: set[str] | None = None) -> bool:
    """Per-criterion business judgement: PASS cannot carry not_met or unknown."""
    verdicts = review.get("per_ac_verdict")
    if not isinstance(verdicts, dict) or not verdicts:
        return False
    for key in ("material_ac_ids", "covered_ac_ids"):
        if key in review and (not _exact_tokens(review[key]) or set(review[key]) != set(verdicts)):
            return False
    if expected_ids is not None:
        if set(verdicts) != expected_ids:
            return False
        if "acceptance_criteria_count" in review and (
                type(review["acceptance_criteria_count"]) is not int
                or review["acceptance_criteria_count"] != len(expected_ids)):
            return False
    for ac_id, entry in verdicts.items():
        if not isinstance(ac_id, str) or not ac_id.strip():
            return False
        if not isinstance(entry, dict):
            return False
        if entry.get("status") not in AC_VERDICT_STATES:
            return False
        if not _substantive_evidence(entry.get("evidence")):
            return False
        if entry["status"] != "met":
            return False
    return True


def _residual_risks_ok(review: dict) -> bool:
    """1-3 concrete risks, or an explicit none; vague reassurance is refused."""
    risks = review.get("residual_risks")
    if isinstance(risks, str) and risks.strip().lower() == "none":
        return True
    if not isinstance(risks, list) or not (1 <= len(risks) <= 3):
        return False
    if len(risks) == 1 and isinstance(risks[0], str) and risks[0].strip().lower() == "none":
        return True
    return all(_substantive_evidence(risk) for risk in risks)


BUSINESS_FIELDS = tuple(MANIFEST.get("review_business_fields", {}).get("independent", ()))


def _business_ok(review: dict) -> bool:
    """Business judgement fields are declared in the route contract, not in code."""
    for field in BUSINESS_FIELDS:
        if field == "per_ac_verdict" and not _ac_verdict_ok(review):
            return False
        if field == "residual_risks" and not _residual_risks_ok(review):
            return False
    return True


def _review_valid(review: dict | None, *, require_grading: bool = False,
                  candidate_root: Path | None = None) -> bool:
    if not review:
        return False
    evidence = review.get("evidence") if review else None
    review_type = review.get("review_type") if review else None
    required_fields = _required_evidence(review, review_type, candidate_root)
    evidence_ok = bool(isinstance(evidence, dict) and required_fields)
    if evidence_ok:
        for field in required_fields:
            value = evidence.get(field)
            if field == "independent_evidence_refs":
                evidence_ok = bool(
                    isinstance(value, list)
                    and value
                    and all(isinstance(item, str) and item.strip() for item in value)
                )
            else:
                evidence_ok = _substantive_evidence(value)
            if not evidence_ok:
                break
    return bool(
        review
        and review.get("verdict") == "PASS"
        and _reviewer_id(review)
        and review_type in REVIEW_TYPES
        and isinstance(review.get("candidate_fingerprint"), str)
        and review["candidate_fingerprint"].strip()
        and evidence_ok
        and _blocking_findings_ok(review, require=require_grading)
        and (review_type != "independent" or _scope_identifier_ok(review.get("primary_scope")))
        and (not require_grading or review_type != "independent" or _business_ok(review))
    )


def _select_required_reviews(reviews: list[dict], required_independent: int, required_dual: list[str]) -> tuple[list[dict], list[dict]]:
    """Select exact current cardinality; extra active reviews are ambiguous."""
    selected: list[dict] = []
    independent = [review for review in reviews if review["review_type"] == "independent"]
    if len(independent) == required_independent:
        selected.extend(independent)
    for role in required_dual:
        matches = [review for review in reviews if review["review_type"] == role]
        if len(matches) == 1:
            selected.extend(matches)
    return selected, independent


def _resolve_state_json_ref(state_dir: Path, reference: object, candidate_fingerprint: str) -> bool:
    """Resolve a state-relative JSON evidence reference bound to this candidate."""
    if isinstance(reference, dict):
        reference = reference.get("ref")
    if not isinstance(reference, str) or not reference.strip():
        return False
    relative = Path(reference)
    if relative.is_absolute() or ".." in relative.parts:
        return False
    path = (state_dir / relative).resolve()
    root = state_dir.resolve()
    if root not in path.parents or not path.is_file():
        return False
    evidence, parse_error = _read_json(path)
    return bool(
        not parse_error
        and evidence
        and evidence.get("candidate_fingerprint") == candidate_fingerprint
        and evidence.get("exit_code") == 0
        and _substantive_evidence(evidence.get("output"))
    )


def verify_test_evidence(state_dir: Path = STATE_DIR, lane_event_path: Path | None = None) -> tuple[bool, dict]:
    """Verify test artifacts exist and are newer than the lane event.

    Checks for test artifacts (test-results.xml, coverage.json, .coverage) in
    state_dir. Timestamps of found artifacts must be newer than the lane_event
    to prove tests ran after the most recent task activity.

    Returns:
        (passed, evidence) where evidence is a dict with artifact details.
    """
    state = state_dir.resolve()
    if not state.is_dir():
        return False, {"error": "state_dir does not exist", "artifacts_found": 0}

    # Determine cutoff timestamp from lane_event
    cutoff: float | None = None
    if lane_event_path and lane_event_path.exists():
        cutoff = lane_event_path.stat().st_mtime
    else:
        # Fall back: use the newest lane_event.json in state_dir
        default_event = state / "lane_event.json"
        if default_event.exists():
            cutoff = default_event.stat().st_mtime

    # Find test artifacts
    found: dict[str, float] = {}
    for name in TEST_ARTIFACT_NAMES:
        path = state / name
        if path.exists():
            mtime = path.stat().st_mtime
            found[name] = mtime

    evidence: dict = {
        "state_dir": str(state),
        "artifacts_found": len(found),
        "artifacts": {},
        "cutoff_ts": cutoff,
    }

    if not found:
        return False, {**evidence, "error": "No test artifacts found"}

    # Build artifact details
    artifacts_detail: dict[str, dict] = {}
    all_fresh = True
    for name, mtime in found.items():
        path = state / name
        size = path.stat().st_size if path.is_file() else 0
        fresh = cutoff is None or mtime > cutoff
        artifacts_detail[name] = {
            "path": str(path),
            "size_bytes": size,
            "mtime": mtime,
            "fresh": fresh,
        }
        if not fresh:
            all_fresh = False

    evidence["artifacts"] = artifacts_detail

    if not all_fresh:
        stale = [name for name, d in artifacts_detail.items() if not d["fresh"]]
        return False, {
            **evidence,
            "error": f"Stale test artifacts (older than lane_event): {', '.join(stale)}",
        }

    return True, evidence


def _execution_ref(state_dir: Path, reference: object, fingerprint: str) -> bool:
    """Check a candidate-bound runner record against its actual output artifact.

    This is verifiable local provenance, NOT platform identity authentication.
    The caller's trusted runner/CI remains the source of execution authority.
    """
    if isinstance(reference, dict):
        reference = reference.get("ref")
    if not isinstance(reference, str) or not reference:
        return False
    relative = Path(reference)
    if relative.is_absolute() or ".." in relative.parts:
        return False
    path = (state_dir / relative).resolve()
    if state_dir.resolve() not in path.parents:
        return False
    data, error = _read_json(path)
    if error or not data or data.get("candidate_fingerprint") != fingerprint or type(data.get("exit_code")) is not int or data["exit_code"] != 0:
        return False
    command = data.get("command")
    if not (isinstance(command, list) and command and all(_nonempty_text(item) for item in command)):
        return False
    output_ref = data.get("output_ref")
    if not isinstance(output_ref, str) or Path(output_ref).is_absolute() or ".." in Path(output_ref).parts:
        return False
    output_path = (state_dir / output_ref).resolve()
    if state_dir.resolve() not in output_path.parents or not output_path.is_file():
        return False
    content = output_path.read_bytes()
    return bool(content and data.get("output_sha256") == hashlib.sha256(content).hexdigest()
                and _substantive_evidence(content.decode("utf-8", "replace")))


def _phase_result(state_dir: Path, stem: str, allowed: set[str]) -> bool:
    """Never accept a prose NO-GO/FAIL merely because a file exists."""
    data, error = _read_json(state_dir / f"{stem}.json")
    if error:
        return False
    if data:
        verdict = data.get("verdict", data.get("status"))
        if verdict == "PASS-WITH-CONDITIONS":
            waiver = data.get("waiver", {})
            return bool(verdict in allowed and isinstance(waiver, dict) and waiver.get("reason")
                        and waiver.get("accepted_by") and waiver.get("remediation") and waiver.get("due_at"))
        return verdict in allowed
    path = state_dir / f"{stem}.md"
    if not path.is_file():
        return False
    text = path.read_text()
    if re.search(r"\b(NO[- ]GO|FAIL|BLOCKED|NOT APPROVED)\b", text, re.I):
        return False
    return any(re.search(r"(?mi)^\s*(?:verdict\s*:\s*)?" + re.escape(status) + r"\s*[.!]?\s*$", text) for status in allowed)


def resolve_fast_mode(state_dir: Path, mode: str | None = None, *, include_verification: bool = False) -> tuple[str, list[str]]:
    """Bind all declared modes; evidence-only legacy callers keep their mode.

    Classification does not require future verification. At exit, verification
    may supply the mode only when no plan/context/caller declared one.
    """
    declarations = []
    errors = []
    if mode is not None:
        declarations.append(("explicit", mode))
    plan, error = _read_json(state_dir / "plan.json")
    if error:
        errors.append("Fast mode plan is invalid: " + error)
    context, error = read_context(state_dir / "context.yaml")
    if error:
        errors.append(error)
    for source, data in (("plan", plan or {}), ("context", context)):
        if "mode" in data:
            declarations.append((source, data["mode"]))
    if include_verification:
        verify, error = _read_json(state_dir / "fast-verification.json")
        if error:
            errors.append("Fast verification mode is invalid: " + error)
        if verify:
            declarations.append(("verification", verify.get("mode", "normal")))
    for source, value in declarations:
        if not isinstance(value, str) or value not in ("normal", "ultra"):
            errors.append(f"Invalid fast mode in {source}; expected normal or ultra")
    selected = declarations[0][1] if declarations else "normal"
    if any(value != selected for _, value in declarations):
        errors.append("Fast mode mismatch across explicit/plan/context/verification declarations")
    return selected if isinstance(selected, str) and selected in ("normal", "ultra") else "normal", errors


def _route_specific_checks(route: str, state_dir: Path, fingerprint: str, checks: dict, errors: list, explicit_mode: str | None = None) -> None:
    from lane_contract_validator import data_quality_skip, tdd_valid
    plan, _ = _read_json(state_dir / "plan.json")
    context, error = read_context(state_dir / "context.yaml")
    if error and error not in errors:
        errors.append(error)
    mode = (plan or {}).get("mode", context.get("mode", "standard"))

    def record(key, good, message, skipped=False):
        checks[key] = "SKIPPED" if good and skipped else "PASS" if good else "FAIL"
        if not good:
            errors.append(message)
    if route == "full":
        try:
            mode_contract = resolve_mode_contract(route, mode, "exit", MANIFEST)
            record("tdd", tdd_valid(state_dir, mode_contract["mode"]), "TDD requires RED/GREEN references or an approved structured waiver", skipped=(mode == "refactor"))
        except ValueError as exc:
            errors.append(str(exc))
    if route == "fast":
        verify, _ = _read_json(state_dir / "fast-verification.json")
        fast_mode, mode_errors = resolve_fast_mode(state_dir, explicit_mode, include_verification=True)
        errors.extend(mode_errors)
        level = MANIFEST["modes"].get(fast_mode, {}).get("minimum_level", "L1") if isinstance(fast_mode, str) else "L1"
        good = bool(not mode_errors and verify and fast_mode in ("normal", "ultra") and verify.get("verdict") == "SATISFIED"
                    and level_at_least(verify.get("observed_level", ""), level, MANIFEST)
                    and verify.get("candidate_fingerprint") == fingerprint
                    and _execution_ref(state_dir, verify.get("execution_ref"), fingerprint))
        record("fast_verification", good, "Fast inline self-verification requires candidate-bound actual local execution at normal L1 / ultra L0")
    if route == "hotfix":
        incident, _ = _read_json(state_dir / "incident.json")
        good = bool(incident and incident.get("incident_id") and incident.get("severity") in {"SEV0", "SEV1"}
                    and incident.get("confirmed") is True and incident.get("mitigation_underway") is True
                    and incident.get("authorized_by"))
        record("incident_response", good, "Hotfix requires confirmed SEV0/SEV1 incident, mitigation and owner authorization")
        deploy, _ = _read_json(state_dir / "deployment.json")
        good = bool(deploy and deploy.get("status") == "DEPLOYED" and deploy.get("candidate_fingerprint") == fingerprint
                    and deploy.get("deployment_ref") and deploy.get("rollback_ref")
                    and _execution_ref(state_dir, deploy.get("execution_ref"), fingerprint))
        record("deployment", good, "Hotfix requires deployed candidate and deployment/rollback references")
        deploy_level_required = ROUTES[route].get("deploy_verification_level")
        if deploy_level_required:
            # Mitigation may ship before the full production bar exists; the
            # deferred path must be explicit and is bound to the 24h obligation.
            production_verified = bool(deploy and deploy.get("production_verified") is True)
            deferred = bool(deploy and deploy.get("l4_deferred") is True)
            record("deploy_level", production_verified or deferred,
                   f"Hotfix deploy requires {deploy_level_required} production verification or an explicit deferred 24h obligation")
        obligation, _ = _read_json(state_dir / "regression-obligation.json")
        good = False
        if obligation:
            try:
                created = datetime.fromisoformat(str(obligation.get("created_at")).replace("Z", "+00:00"))
                due = datetime.fromisoformat(str(obligation.get("due_at")).replace("Z", "+00:00"))
                now = datetime.now(timezone.utc)
                good = bool(obligation.get("owner") and obligation.get("task_ref") and 0 < (due-created).total_seconds() <= 86400
                            and created <= now and (obligation.get("status") == "COMPLETE" and _execution_ref(state_dir, obligation.get("execution_ref"), fingerprint)
                            or obligation.get("status") == "TRACKED" and now <= due))
            except (ValueError, TypeError):
                pass
        record("regression_obligation", good, "Hotfix requires a tracked, unexpired 24h regression obligation or executed completion")
    if route == "ai_release" or (route == "hotfix" and context.get("production_ai_behavior_change") in (True, "true")):
        evaluations = list((state_dir / "evaluations").glob("*.json"))
        good = bool(evaluations and all(_phase_result(path.parent, path.stem, {"PASS", "GO"})
                    and (_read_json(path)[0] or {}).get("candidate_fingerprint") == fingerprint
                    and _execution_ref(state_dir, (_read_json(path)[0] or {}).get("execution_ref"), fingerprint)
                    for path in evaluations))
        record("llm_evaluation", good, "AI evaluation must explicitly PASS; arbitrary files are not evaluation results")
        record("safety_gate", _phase_result(state_dir, "safety-gate", {"PASS", "GO"}), "AI safety gate must be GO/PASS, never NO-GO")
        skip = data_quality_skip(state_dir)
        record("data_quality", skip or _phase_result(state_dir, "data-quality", {"PASS", "PASS-WITH-CONDITIONS"}), "AI data quality requires PASS or structured no-data SKIPPED", skipped=skip)
        rollout, _ = _read_json(state_dir / "staged-rollout.json")
        good = bool(rollout and rollout.get("status") == "VERIFIED" and rollout.get("candidate_fingerprint") == fingerprint
                    and rollout.get("rollout_ref") and rollout.get("monitoring_ref") and rollout.get("rollback_ref")
                    and _execution_ref(state_dir, rollout.get("execution_ref"), fingerprint))
        record("staged_rollout", good, "AI staged rollout must be verified for this candidate with rollout, monitoring and rollback references")


FINAL_GREEN_REPLAY_MARKER = "HERMES_FINAL_GREEN_REPLAY_ACTIVE"


def _final_replay_conflict(candidate_root: Path, state_dir: Path) -> bool:
    """Reject malformed markers and re-entry into this candidate's evidence tree.

    Independent fixture contexts remain usable. This cooperative environment
    marker is not a sandbox or an identity/security attestation.
    """
    marker = os.environ.get(FINAL_GREEN_REPLAY_MARKER)
    if marker is None:
        return False
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate replay context key")
            result[key] = value
        return result
    try:
        context = json.loads(marker, object_pairs_hook=unique_object)
        if not isinstance(context, dict) or set(context) != {"candidate_root", "state_dir"}:
            return True
        for value in context.values():
            if not isinstance(value, str) or not Path(value).is_absolute() or str(Path(value).resolve()) != value:
                return True
        active_root, active_state = Path(context["candidate_root"]), Path(context["state_dir"])
        state = state_dir.resolve()
        return (candidate_root.resolve() == active_root
                and (state == active_state or state in active_state.parents or active_state in state.parents))
    except (OSError, ValueError, TypeError, RuntimeError):
        return True


def _execution_binding(route: str | None, state_dir: Path, candidate_root: Path | None,
                       lane_id: str | None = None) -> tuple[str, Path, Path, str | None]:
    """Resolve only an explicit root or the canonical state location, never cwd."""
    state = Path(state_dir).resolve()
    if not state.is_dir():
        raise ValueError("state binding requires an existing directory")
    if candidate_root is None:
        if state.name != "state" or state.parent.name != ".hermes":
            raise ValueError("external evidence requires explicit candidate_root")
        candidate_root = state.parents[1]
    root = Path(candidate_root)
    if not root.is_absolute() or not root.is_dir():
        raise ValueError("candidate_root must be an existing absolute directory")
    root = root.resolve()
    if state.name == "state" and state.parent.name == ".hermes" and state.parents[1] != root:
        raise ValueError("canonical state/candidate_root binding mismatch")
    declarations = []
    context, context_error = read_context(state / "context.yaml")
    if context_error:
        raise ValueError("context binding invalid: " + context_error)
    if context:
        declarations.append(context)
    for name in ("plan.json", "verification.json"):
        document, error = _read_json(state / name)
        if error:
            raise ValueError(f"Invalid {name} binding: {error}")
        if document:
            declarations.append(document)
            inputs = document.get("green_contract_inputs")
            if isinstance(inputs, dict):
                declarations.append(inputs)
    route = route or _get_route(state)
    if not isinstance(route, str) or route not in ROUTES:
        raise ValueError("route binding is unknown")
    lanes = {d["lane_id"] for d in declarations if isinstance(d.get("lane_id"), str) and d["lane_id"].strip()}
    if lane_id is not None:
        lanes.add(lane_id)
    if len(lanes) > 1:
        raise ValueError("lane_id binding mismatch")
    lane = next(iter(lanes), None)
    for declaration in declarations:
        for key, expected in (("route", route), ("candidate_root", str(root)),
                              ("state_dir", str(state)), ("lane_id", lane)):
            if key in declaration and declaration[key] != expected:
                raise ValueError(f"{key} binding mismatch")
    return route, state, root, lane


def _binding_failure(route, state_dir, error):
    """Structured diagnostics only: a rejected binding never invokes gates."""
    errors = [str(error)]
    state = Path(state_dir)
    _, context_error = read_context(state / "context.yaml")
    if context_error and context_error not in errors:
        errors.append(context_error)
    if route == "fast":
        _, mode_errors = resolve_fast_mode(state, include_verification=True)
        errors.extend(item for item in mode_errors if item not in errors)
    return dict(route=route if route in ROUTES else None, valid=False,
                status="BLOCKED", errors=errors, checks={"binding": "FAIL"})


class _FinalGreenReplay(tuple):
    """Keep the two-value API while carrying this call's actual native result."""
    native_result: dict
    def __new__(cls, valid, detail, native_result):
        pair = super().__new__(cls, (valid, detail))
        pair.native_result = native_result
        return pair


def _replay_final_green(verification: dict, route: str, state_dir: Path,
                        candidate_root: Path, fingerprint: str) -> tuple[bool, str]:
    """Consume real Green inputs, never a stored/declarative final verdict.

    Green imports only our fingerprint helper, not check_gates. The inherited
    context marker rejects re-entry into this candidate/state, not independent
    fixture calls elsewhere in the same process.
    """
    import importlib.util
    candidate_root, state = candidate_root.resolve(), state_dir.resolve()
    if _final_replay_conflict(candidate_root, state):
        return False, "Recursive final Green/gate replay is forbidden"
    if not dependency_context_valid(verification.get("dependency_context")):
        return False, "STALE: missing/changed final Green dependencies; new freeze required"
    marker = FINAL_GREEN_REPLAY_MARKER
    inputs = verification.get("green_contract_inputs")
    if not isinstance(inputs, dict) or not inputs.get("test_output_path"):
        return False, "Final verification requires green_contract_inputs.test_output_path"
    lane = verification.get("lane_id")
    if not _nonempty_text(lane):
        return False, "Final Green replay requires verification.lane_id"
    required = ROUTES[route]["verification_level"]
    allowed = {"test_output_path", "workspace_evidence", "base_branch", "recovery_ledger_path",
               "regression_baseline", "locale", "xml_path", "tool_guard_path", "regression_check",
               "required", "fast_lane", "candidate_root", "state_dir", "lane_id"}
    if set(inputs) - allowed:
        return False, "Unknown final Green inputs: " + ", ".join(sorted(set(inputs) - allowed))
    for key, expected in (("required", required), ("fast_lane", False),
                          ("candidate_root", str(candidate_root)), ("state_dir", str(state)),
                          ("lane_id", lane)):
        if key in inputs and inputs[key] != expected:
            return False, f"Final Green input {key} cannot override route/root/state/lane"
    def ref(value):
        if not _nonempty_text(value):
            raise ValueError("Green evidence refs must be nonempty state-relative paths")
        relative = Path(value)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Green evidence refs must be state-relative without traversal")
        target = (state / relative).resolve()
        if state not in target.parents or not target.is_file():
            raise ValueError("Final Green evidence missing or outside state: " + value)
        return str(target)
    try:
        workspace = inputs.get("workspace_evidence", [])
        if not isinstance(workspace, list):
            raise ValueError("Green workspace_evidence must be an array of state-relative refs")
        locale = inputs.get("locale", "en")
        if locale not in ("en", "zh") or type(inputs.get("regression_check", False)) is not bool:
            raise ValueError("Invalid Green locale/regression_check")
        test_path = ref(inputs["test_output_path"])
        evidence, error = _read_json(Path(test_path))
        if error or not evidence or ("verdict" in evidence and evidence["verdict"] != "SATISFIED"):
            raise ValueError("Final Green test evidence invalid or explicitly UNSATISFIED")
        script = Path(__file__).resolve().parents[2] / "final-verification/scripts/green_contract_validator.py"
        spec = importlib.util.spec_from_file_location("final_gate_green", script)
        if spec is None or spec.loader is None:
            raise ImportError("Green validator unavailable")
        green = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(green)
        # Resolve before setting the marker; no persistent cache or report write.
        workspace_refs = [ref(value) for value in workspace]
        recovery = ref(inputs["recovery_ledger_path"]) if inputs.get("recovery_ledger_path") else None
        baseline = ref(inputs["regression_baseline"]) if inputs.get("regression_baseline") else None
        xml = ref(inputs["xml_path"]) if inputs.get("xml_path") else None
        guard = inputs.get("tool_guard_path")
        if guard is not None:
            if not _nonempty_text(guard):
                raise ValueError("Explicit Green tool_guard_path must be nonempty")
            guard = str((state / guard).resolve()) if not Path(guard).is_absolute() else guard
        previous_marker = os.environ.get(marker)
        os.environ[marker] = json.dumps({"candidate_root": str(candidate_root), "state_dir": str(state)}, sort_keys=True)
        try:
            result = green.evaluate_contract(
                required, test_path, workspace_refs, inputs.get("base_branch", "main"), recovery,
                locale=locale, fast_lane=False, xml_path=xml, tool_guard_path=guard,
                regression_baseline=baseline, regression_check=inputs.get("regression_check", False),
                candidate_root=candidate_root, state_dir=state, lane_id=lane)
        finally:
            if previous_marker is None:
                os.environ.pop(marker, None)
            else:
                os.environ[marker] = previous_marker
        if (result.get("verdict") != "SATISFIED" or result.get("required_level") != required
                or not level_at_least(result.get("observed_level", ""), required, MANIFEST)
                or result.get("candidate_fingerprint") != fingerprint
                or compute_candidate_fingerprint(candidate_root, state) != fingerprint):
            return _FinalGreenReplay(False, "Final Green replay UNSATISFIED: " + ", ".join(result.get("missing", [])), result)
        return _FinalGreenReplay(True, "Actual final Green replay satisfies " + required, result)
    except (OSError, ValueError, TypeError, ImportError, KeyError) as exc:
        return False, "Final Green replay failed: " + str(exc)


def _check_review_packet(route: str, state_dir: Path, actual_fingerprint: str, paths: list[Path],
                         required_independent: int, required_dual: list[str],
                         checks: dict, errors: list, *,
                         candidate_root: Path | None = None,
                         warnings: list | None = None,
                         accepted_ac_ids: set[str] | None = None) -> tuple[list[dict], str]:
    review_error_start = len(errors)
    reviews = []
    invalid_reviews: list[str] = []
    for path in paths:
        review, parse_error = _read_json(path)
        if review and _identity(review.get("status")) == "superseded":
            continue
        if parse_error or not _review_valid(review, require_grading=route in {"lean", "full", "hotfix"},
                                           candidate_root=candidate_root):
            invalid_reviews.append(path.stem)
        else:
            assert review is not None
            review = dict(review)
            review["_artifact_id"] = str(review.get("review_id") or path.stem).strip()
            reviews.append(review)
    plan, _ = _read_json(state_dir / "plan.json")
    current_plan_revision = str(plan.get("plan_revision", "")).strip() if plan else ""
    if current_plan_revision:
        reviews = [review for review in reviews if str(review.get("plan_revision", "")).strip() == current_plan_revision]
    if route in {"lean", "full"}:
        try:
            basis = _accepted_ac_ids(plan)
            if accepted_ac_ids is None:
                accepted_ac_ids = basis
            elif not accepted_ac_ids or not accepted_ac_ids <= basis:
                raise ValueError("Review boundary AC scope differs from accepted requirements")
        except ValueError as exc:
            errors.append(str(exc))
        for review in reviews:
            if review["review_type"] == "independent" and not _ac_verdict_ok(review, accepted_ac_ids):
                errors.append(f"Independent review must judge all exact accepted ACs with truthful count: {review['_artifact_id']}")
    selected_reviews, independent = _select_required_reviews(reviews, required_independent, required_dual)
    root = (candidate_root or Path.cwd())
    for review in independent:
        refs = review.get("execution_refs", {})
        evidence = review.get("evidence", {})
        for kind in [field for field in _required_evidence(review, "independent", root)
                     if field in ("compile", "runtime")]:
            typed = evidence.get(kind, {})
            reference = refs.get(kind) if isinstance(refs, dict) else None
            if not reference and isinstance(typed, dict):
                reference = typed.get("ref")
            if not _execution_ref(state_dir, reference, review["candidate_fingerprint"]):
                errors.append(f"Independent review requires verifiable actual {kind} execution reference: {review['_artifact_id']}")
        candidate_ok, note = _review_candidate_ok(review, root, actual_fingerprint)
        if not candidate_ok:
            errors.append("Review candidate fingerprint does not match actual candidate")
        elif note == "scope-stable" and warnings is not None:
            warnings.append(
                f"Scope-scoped staleness accepted for {review['_artifact_id']}: "
                "whole-tree fingerprint drifted outside the reviewed covered_files")
        ac_count = review.get("acceptance_criteria_count")
        file_count = review.get("changed_files_count")
        ac_limit = MANIFEST["review_boundary_contract"]["max_material_criteria"]
        file_limit = MANIFEST["review_boundary_contract"]["max_covered_files"]
        if isinstance(ac_count, int) and ac_count > ac_limit:
            errors.append(f"Independent review packet exceeds {ac_limit} acceptance criteria: {ac_count} (review {review['_artifact_id']})")
        if route in {"lean", "full"} and accepted_ac_ids is not None and len(accepted_ac_ids) > ac_limit:
            errors.append(f"Independent review packet exceeds {ac_limit} acceptance criteria: {len(accepted_ac_ids)} accepted (review {review['_artifact_id']})")
        if isinstance(file_count, int) and file_count > file_limit:
            errors.append(f"Independent review packet exceeds {file_limit} changed files: {file_count} (review {review['_artifact_id']})")
    artifact_ids = [review["_artifact_id"] for review in reviews]
    if len(artifact_ids) != len(set(artifact_ids)):
        errors.append("Active review_id values must be unique")
    reviewer_ids = [_reviewer_id(review) for review in selected_reviews]
    # Lean runs one reviewer over one packet: the same reviewer may hold the
    # independent, acceptance and quality verdicts, but never the implementer.
    # Full keeps the independent reviewers distinct and lets one of them carry
    # the acceptance and quality verdicts (independent_distinct); stricter
    # routes keep one identity per role.
    for message in identity_rule_errors(contract_identity_rule(route), reviewer_ids,
                                        [_reviewer_id(review) for review in independent]):
        errors.append(message)
    role_counts = {role: sum(review["review_type"] == role for review in reviews) for role in required_dual}
    checks["independent_reviews"] = f"PASS ({len(independent)}/{required_independent})" if len(independent) == required_independent else f"FAIL ({len(independent)}/{required_independent})"
    if len(independent) != required_independent:
        errors.append(f"Independent review cardinality must be exact: {len(independent)}/{required_independent}")
    if required_independent:
        independent_ids = {review["_artifact_id"] for review in independent}
        for review in reviews:
            if review["review_type"] != "acceptance":
                continue
            ref_list = review["evidence"]["independent_evidence_refs"]
            refs = set(ref_list)
            if len(ref_list) != len(refs) or refs != independent_ids:
                errors.append("Acceptance review has a missing or stale independent evidence reference")
    for review in reviews:
        if review["review_type"] != "quality":
            continue
        reference = review["evidence"]["automated_checks_ref"]
        if not _resolve_state_json_ref(state_dir, reference, review["candidate_fingerprint"]):
            errors.append("Quality review has an invalid automated evidence reference")
    if required_independent > 1:
        scopes = [_identity(review.get("primary_scope")) for review in independent]
        if len(scopes) != len(set(scopes)):
            errors.append("Independent reviewers must have distinct primary scopes")
    plan, _ = _read_json(state_dir / "plan.json")
    implementer_id = _identity(plan.get("implementer_id")) if plan else ""
    # Local recorded identity is not platform authentication, but absence
    # must never make independence vacuously true.
    if route in {"lean", "full"} and not implementer_id:
        errors.append("Implementer identity is required in plan.implementer_id for independent review and final verification")
    if any(_identity((plan or {}).get(key)) in reviewer_ids for key in ("implementer_id", "approved_by")):
        errors.append("Required reviewer identity must differ from implementer identity and approval authority")
    for role, count in role_counts.items():
        checks[f"review:{role}"] = "PASS" if count == 1 else "MISSING" if count == 0 else f"FAIL ({count})"
        if count != 1:
            errors.append(f"Dual-review role cardinality must be exact for {role}: {count}/1")
    if invalid_reviews:
        errors.append(f"Invalid review JSON or schema: {', '.join(invalid_reviews)}")
    checks["review_integrity"] = "PASS" if len(errors) == review_error_start else "FAIL"
    return reviews, implementer_id


def _registry_digest(registry: dict) -> str:
    return hashlib.sha256(json.dumps(registry, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _registered_review_replacements(state_dir: Path, declared: dict, plan: dict,
                                    fingerprint: str, digest: str, candidate_root: Path) -> set[Path]:
    """Read explicit append-only local authority; never mutate historical reviews.

    Hashes bind retained bytes, not authenticated platform identities. Replacement
    chains are deliberately unsupported. Invalid ledgers abort before packet review.
    """
    ledger = state_dir / "review-replacements.jsonl"
    if ledger.is_symlink():
        raise ValueError("Review replacement ledger must not be a symlink")
    if not ledger.exists():
        return set()
    if not ledger.is_file():
        raise ValueError("Review replacement ledger must be a regular local file")
    fields = {"schema_version", "replacement_id", "old_review_ref", "old_review_sha256",
              "new_review_ref", "new_review_sha256", "boundary_id", "review_type",
              "candidate_fingerprint", "plan_revision", "review_registry_sha256",
              "disposition", "reason", "authority_ref"}
    entries = []
    try:
        for line in ledger.read_text().splitlines():
            entry = json.loads(line)
            if not isinstance(entry, dict) or set(entry) != fields:
                raise ValueError("Review replacement ledger requires exact entry fields")
            entries.append(entry)
    except (json.JSONDecodeError, UnicodeError) as exc:
        raise ValueError("Malformed review replacement ledger") from exc
    if not entries:
        raise ValueError("Review replacement ledger cannot be empty")
    old_refs, new_refs, ids = set(), set(), set()
    identities = {_reviewer_id(review) for path in (state_dir / "reviews").glob("*.json")
                  for review, error in [_read_json(path)] if review and not error}
    excluded = set()

    def resolve(reference: object, *, review: bool = False) -> Path:
        if not _exact_tokens([reference], paths=True):
            raise ValueError("Review replacement requires exact state-relative refs")
        assert isinstance(reference, str)
        path = state_dir / reference
        if (path.resolve() != path or state_dir.resolve() not in path.parents
                or not path.is_file() or path.is_symlink()
                or (review and (path.parent != state_dir / "reviews" or path.suffix != ".json"))):
            raise ValueError("Review replacement requires retained regular review/authority files")
        return path

    for entry in entries:
        if (type(entry["schema_version"]) is not int or entry["schema_version"] != 1
                or not _exact_tokens([entry["replacement_id"]])
                or entry["replacement_id"] in ids
                or entry["old_review_ref"] in old_refs or entry["new_review_ref"] in new_refs
                or entry["old_review_ref"] == entry["new_review_ref"]):
            raise ValueError("Duplicate/invalid review replacement entry")
        ids.add(entry["replacement_id"])
        old_refs.add(entry["old_review_ref"])
        new_refs.add(entry["new_review_ref"])
    if old_refs & new_refs:
        raise ValueError("Review replacement chains/cycles are forbidden")
    for entry in entries:
        bid = entry["boundary_id"]
        if (not isinstance(bid, str) or bid not in declared
                or entry["review_type"] not in REVIEW_TYPES
                or entry["candidate_fingerprint"] != fingerprint
                or entry["plan_revision"] != plan["plan_revision"]
                or entry["review_registry_sha256"] != digest
                or entry["disposition"] not in {"RESOLVED_RETESTED", "INCONCLUSIVE"}
                or not _substantive_evidence(entry["reason"])):
            raise ValueError("Review replacement requires current binding and preserved historical disposition")
        old_path = resolve(entry["old_review_ref"], review=True)
        new_path = resolve(entry["new_review_ref"], review=True)
        for kind, path in (("old", old_path), ("new", new_path)):
            if hashlib.sha256(path.read_bytes()).hexdigest() != entry[kind + "_review_sha256"]:
                raise ValueError("Review replacement retained artifact hash differs")
        old, old_error = _read_json(old_path)
        new, new_error = _read_json(new_path)
        if (old_error or new_error or not old or not new or not _reviewer_id(old)
                or old.get("verdict") not in {"PASS", "FAIL"}
                or _reviewer_id(old) == _identity(plan.get("implementer_id"))
                or not _review_valid(new, candidate_root=candidate_root) or new.get("status") != "active"
                or new.get("candidate_fingerprint") != fingerprint
                or new.get("review_staleness", "fresh") != "fresh"
                or _reviewer_id(new) == _reviewer_id(old)
                or _reviewer_id(new) == _identity(plan.get("implementer_id"))):
            raise ValueError("Review replacement requires new independent valid current review schema")
        boundary = declared[bid]
        for review in (old, new):
            if (review.get("boundary_id") != bid or review.get("review_type") != entry["review_type"]
                    or review.get("review_boundary") != boundary["review_boundary"]
                    or review.get("plan_revision") != plan["plan_revision"]
                    or review.get("review_registry_sha256") != digest):
                raise ValueError("Review replacement unrelated/cross-boundary/role/revision evidence")
            for key in ("task_ids", "covered_files", "material_ac_ids"):
                if not _exact_tokens(review.get(key), paths=key == "covered_files") or set(review[key]) != set(boundary[key]):
                    raise ValueError("Review replacement requires same complete registered boundary coverage")
            for count, key in (("changed_files_count", "covered_files"), ("acceptance_criteria_count", "material_ac_ids")):
                if count in review and (type(review[count]) is not int or review[count] != len(boundary[key])):
                    raise ValueError("Review replacement declared coverage count differs")
        authority, error = _read_json(resolve(entry["authority_ref"]))
        if (error or not authority or authority.get("status") != "APPROVED"
                or authority.get("action") != "replace_registered_review"
                or authority.get("replacement_sha256") != _registry_digest(entry)
                or not _substantive_evidence(authority.get("user_authority"))
                or not _identity(authority.get("approved_by"))
                or _identity(authority["approved_by"]) == _identity(plan.get("implementer_id"))
                or _identity(authority["approved_by"]) in identities):
            raise ValueError("Review replacement requires explicit independent controller/user authority")
        # Validate substantive schema before resolving compile/runtime executions.
        if new["review_type"] == "independent":
            refs = new.get("execution_refs", {})
            for kind in [field for field in _required_evidence(new, "independent", candidate_root)
                         if field in ("compile", "runtime")]:
                typed = new["evidence"].get(kind)
                ref = refs.get(kind) if isinstance(refs, dict) else None
                if not ref and isinstance(typed, dict):
                    ref = typed.get("ref")
                if not _execution_ref(state_dir, ref, fingerprint):
                    raise ValueError("Review replacement requires actual current compile/runtime evidence")
        excluded.add(old_path)
    return excluded


def _exact_tokens(value: object, *, paths: bool = False) -> bool:
    if not isinstance(value, list) or not value:
        return False
    if any(not isinstance(item, str) or not item or item != item.strip() for item in value):
        return False
    if len(value) != len(set(value)):
        return False
    return not paths or all(not Path(item).is_absolute() and ".." not in Path(item).parts
                            and Path(item).as_posix() == item and "." not in Path(item).parts for item in value)


def _validate_scope_assets(registry: dict, approval: dict, candidate_root: Path, state_dir: Path) -> None:
    """Validate explicit authorized origins; asset hashes supplement, not alter, pack hash."""
    assets = registry.get("scope_assets", [])
    roots = registry.get("origin_roots", {})
    if not isinstance(assets, list) or not isinstance(roots, dict):
        raise ValueError("Invalid typed scope assets/origins")
    if roots != approval.get("authorized_origin_roots", {}):
        raise ValueError("Scope asset origin roots lack explicit scope-bound authorization")
    for key, value in roots.items():
        if (not _exact_tokens([key]) or any(c in key for c in '/\\:')
                or not isinstance(value, str) or not Path(value).is_absolute()
                or str(Path(value)) != value or Path(value).resolve() != Path(value)
                or not Path(value).is_dir()):
            raise ValueError("Scope asset origin must be an exact canonical authorized root")
    tokens = set()
    for asset in assets:
        if (not isinstance(asset, dict) or not _exact_tokens([asset.get("asset_id")])
                or any(c in asset["asset_id"] for c in '/\\:')
                or asset.get("asset_type") not in {"external_source", "deployment_support"}
                or asset.get("origin_root") not in roots
                or not _exact_tokens([asset.get("relative_path")], paths=True)
                or asset.get("exists") is not True
                or not isinstance(asset.get("content_sha256"), str)
                or len(asset["content_sha256"]) != 64
                or any(c not in '0123456789abcdef' for c in asset["content_sha256"])):
            raise ValueError("Scope asset requires typed authorized origin/path/current existence/SHA256")
        token = "asset:" + asset["asset_id"]
        if token in tokens:
            raise ValueError("Duplicate scope asset id")
        tokens.add(token)
        target = Path(roots[asset["origin_root"]]) / asset["relative_path"]
        origin = Path(roots[asset["origin_root"]])
        if target.resolve() != target or origin not in target.parents:
            raise ValueError("Scope asset path is noncanonical, symlinked or escaping origin")
        if state_dir.resolve() == target or state_dir.resolve() in target.parents:
            raise ValueError("Scope asset cannot be state evidence")
        if asset["asset_type"] == "external_source" and (candidate_root == target or candidate_root in target.parents):
            raise ValueError("Candidate source must use canonical candidate-relative coverage")
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != asset["content_sha256"]:
            raise ValueError("STALE scope asset content/existence differs from authorized binding")
    declared = {name for name in registry["covered_files"] if name.startswith("asset:")}
    if tokens != declared:
        raise ValueError("Typed scope assets must exactly match complete declared asset coverage")


def _check_review_boundaries(route: str, state_dir: Path, candidate_root: Path,
                             fingerprint: str, plan: dict, checks: dict, errors: list,
                             warnings: list | None = None
                             ) -> tuple[list[dict], str, dict]:
    """Aggregate every approved boundary; never filter away prior batch truth.

    Approval/identity records are local evidence, not user/platform attestation.
    There is no service, scheduling, state mutation or automatic scope approval.
    """
    start = len(errors)
    registry = plan.get("review_boundaries")
    results: dict[str, dict] = {}
    reviews: list[dict] = []
    implementer = _identity(plan.get("implementer_id"))
    contract = ROUTES[route]
    policy = MANIFEST["review_boundary_contract"]
    revision = plan.get("plan_revision")
    try:
        if route not in policy["allowed_routes"] or not isinstance(registry, dict):
            raise ValueError("Unsupported or invalid review boundary registry")
        if (type(registry.get("schema_version")) is not int or registry.get("schema_version") != policy["schema_version"] or not _nonempty_text(revision)
                or revision != revision.strip() or registry.get("plan_revision") != revision):
            raise ValueError("Review registry requires exact current plan revision/schema")
        if not implementer:
            raise ValueError("Review registry requires implementer identity")
        for key in ("covered_files", "material_ac_ids"):
            if not _exact_tokens(registry.get(key), paths=key == "covered_files"):
                raise ValueError("Review registry scope lists must be explicit unique exact tokens")
        if route in {"lean", "full"} and set(registry["material_ac_ids"]) != _accepted_ac_ids(plan):
            raise ValueError("Review registry must cover all exact accepted requirement IDs without narrowing or additions")
        for name in registry["covered_files"]:
            if name.startswith("asset:"):
                continue
            target = candidate_root / name
            if (not target.is_file() or target.is_symlink() or target.resolve() != target
                    or any(part in {".git", "dist", "__pycache__", ".pytest_cache"} for part in Path(name).parts)
                    or candidate_root / ".hermes/archive" in target.parents
                    or state_dir.resolve() in target.resolve().parents):
                raise ValueError("Review registry support path must be canonical candidate source")
        approval_ref = registry.get("approval_ref")
        digest = _registry_digest(registry)
        if approval_ref is None:
            # Derived approval: scope authority comes from the plan itself, so a
            # second approval document and registry digest are not required.
            if registry.get("scope_assets"):
                raise ValueError("Review registry scope assets require an explicit approval_ref")
            derived_by = _identity(plan.get("approved_by") or plan.get("approver_id"))
            if not derived_by or derived_by == implementer:
                raise ValueError(
                    "Review registry requires plan.approved_by distinct from the implementer, or an approval_ref")
            approval = {"approved_by": derived_by, "plan_revision": revision, "derived": True}
            checks["review_registry_approval"] = "DERIVED"
        else:
            if not _exact_tokens([approval_ref], paths=True):
                raise ValueError("Review registry approval requires a state-relative reference")
            approval_path = (state_dir / approval_ref).resolve()
            if state_dir.resolve() not in approval_path.parents:
                raise ValueError("Review registry approval reference escapes state")
            approval, error = _read_json(approval_path)
            if (error or not approval or approval.get("status") != "APPROVED"
                    or not _identity(approval.get("approved_by"))
                    or _identity(approval.get("approved_by")) == implementer
                    or approval.get("plan_revision") != revision
                    or approval.get("review_registry_sha256") != digest):
                raise ValueError("Review registry requires scope-bound independent approval, not proposal/self-signoff")
            _validate_scope_assets(registry, approval, candidate_root, state_dir)
            checks["review_registry_approval"] = "PASS"
        boundaries = registry.get("boundaries")
        if not isinstance(boundaries, list) or not boundaries:
            raise ValueError("Review registry requires all declared boundaries")
        declared: dict[str, dict] = {}
        memberships: dict[str, list[str]] = {}
        file_union: set[str] = set()
        ac_partition: list[str] = []
        for boundary in boundaries:
            if not isinstance(boundary, dict) or not _exact_tokens([boundary.get("boundary_id")]):
                raise ValueError("Review boundary requires exact boundary id")
            bid = boundary["boundary_id"]
            if bid in declared:
                raise ValueError("Duplicate review boundary id")
            if boundary.get("review_boundary") not in ("task", "review_batch"):
                raise ValueError("Unknown review boundary kind")
            for key in ("task_ids", "covered_files", "material_ac_ids"):
                if not _exact_tokens(boundary.get(key), paths=key == "covered_files"):
                    raise ValueError("Review boundary requires complete unique task/file/AC lists")
            if any('/' in task or '\\' in task or task in ('.', '..') for task in boundary["task_ids"]):
                raise ValueError("Review task ids must be exact task filename stems")
            if boundary["review_boundary"] == "task" and len(boundary["task_ids"]) != 1:
                raise ValueError("Task boundary requires exactly one task id")
            if (len(boundary["covered_files"]) > policy["max_covered_files"]
                    or len(boundary["material_ac_ids"]) > policy["max_material_criteria"]):
                raise ValueError(
                    "Review boundary exceeds complete coverage budget "
                    f"({policy['max_covered_files']} files / {policy['max_material_criteria']} material criteria)")
            declared[bid] = boundary
            file_union.update(boundary["covered_files"])
            ac_partition.extend(boundary["material_ac_ids"])
            for task in boundary["task_ids"]:
                memberships.setdefault(task, []).append(bid)
        if (file_union != set(registry["covered_files"]) or len(ac_partition) != len(set(ac_partition))
                or set(ac_partition) != set(registry["material_ac_ids"])):
            raise ValueError("Review boundary scope must cover all approved files and partition all material ACs without omission/duplication")
        binding_errors: dict[str, list[str]] = {bid: [] for bid in declared}
        for task_id, bids in memberships.items():
            task, error = _read_json(state_dir / "tasks" / (task_id + ".json"))
            if (error or not task or task.get("status") not in {"complete", "done", "DONE"}
                    or task.get("plan_revision") != revision
                    or not _exact_tokens(task.get("review_boundary_ids"))
                    or set(task["review_boundary_ids"]) != set(bids)):
                message = "Registered task is missing, superseded, stale, incomplete or boundary membership differs"
                errors.append(message)
                for bid in bids:
                    binding_errors[bid].append(message)
        # All current tasks must map; old/superseded registered tasks above still block.
        for path in (state_dir / "tasks").glob("*.json"):
            task, error = _read_json(path)
            if error or not task:
                errors.append("Invalid task JSON in review registry")
            elif task.get("plan_revision") == revision and _identity(task.get("status")) != "superseded" and path.stem not in memberships:
                errors.append("Current task omitted from approved review boundary registry")
        replaced = _registered_review_replacements(state_dir, declared, plan, fingerprint, digest, candidate_root)
        grouped: dict[str, list[Path]] = {bid: [] for bid in declared}
        for path in sorted((state_dir / "reviews").glob("*.json")):
            if path in replaced:
                continue
            review, error = _read_json(path)
            if error or not review or not isinstance(review.get("boundary_id"), str) or review["boundary_id"] not in declared:
                errors.append("Invalid review or unknown/missing review boundary")
                continue
            bid = review["boundary_id"]
            boundary = declared[bid]
            binding_start = len(errors)
            # Superseded FAILs remain visible and blocking for this registry.
            if (review.get("status") != "active" or review.get("verdict") != "PASS"
                    or not _review_candidate_ok(review, candidate_root, fingerprint)[0]
                    or review.get("plan_revision") != revision
                    or review.get("review_registry_sha256") not in (None, digest)):
                errors.append("Review boundary has failed, stale, superseded or mismatched candidate/plan evidence")
            if review.get("review_staleness", "fresh") != "fresh":
                errors.append("Review boundary explicitly stale or requiring remap")
            if review.get("review_boundary") != boundary["review_boundary"]:
                errors.append("Review boundary kind mismatch")
            for key in ("task_ids", "covered_files", "material_ac_ids"):
                if not _exact_tokens(review.get(key), paths=key == "covered_files") or set(review[key]) != set(boundary[key]):
                    errors.append("Review boundary complete task/file/AC coverage differs from approved boundary")
            for count_key, list_key in (("changed_files_count", "covered_files"), ("acceptance_criteria_count", "material_ac_ids")):
                if count_key in review and (type(review[count_key]) is not int or review[count_key] != len(boundary[list_key])):
                    errors.append("Review boundary declared count differs from complete coverage")
            binding_errors[bid].extend(errors[binding_start:])
            grouped[bid].append(path)
        for bid, paths in grouped.items():
            local_checks: dict = {}
            local_errors: list = []
            packet_reviews, _ = _check_review_packet(route, state_dir, fingerprint, paths,
                contract["independent_review_count"], list(contract["dual_review_roles"]), local_checks, local_errors,
                candidate_root=candidate_root, warnings=warnings,
                accepted_ac_ids=set(declared[bid]["material_ac_ids"]))
            reviews.extend(packet_reviews)
            errors.extend(f"Review boundary {bid}: {message}" for message in local_errors)
            results[bid] = {"status": "FAIL" if local_errors or binding_errors[bid] else "PASS", "checks": local_checks,
                            "errors": binding_errors[bid] + local_errors,
                            "review_ids": [r["_artifact_id"] for r in packet_reviews]}
        ids = [r["_artifact_id"] for r in reviews]
        identities = [_reviewer_id(r) for r in reviews]
        identities_distinct = (len(identities) == len(set(identities))
                               or contract_identity_rule(route) in {"implementer_distinct", "independent_distinct"})
        if len(ids) != len(set(ids)) or not identities_distinct:
            errors.append("Review ids and reviewer identities must be distinct across all boundaries/roles")
        if _identity(approval["approved_by"]) in identities:
            errors.append("Boundary approval authority cannot reuse a required reviewer identity")
    except (ValueError, TypeError, OSError, KeyError, RuntimeError) as exc:
        # Path.resolve may raise RuntimeError on symlink loops; never echo raw assets.
        message = str(exc) if isinstance(exc, ValueError) else "Malformed or unsafe registry/asset value"
        errors.append("Review boundary registry invalid: " + message)
    good = len(errors) == start
    for key in ("independent_reviews", "review:acceptance", "review:quality", "review_integrity"):
        checks[key] = "PASS" if good else "FAIL"
    checks["review_boundary_coverage"] = "PASS" if good else "FAIL"
    return reviews, implementer, results


def check_gates(route: str | None = None, state_dir: Path = STATE_DIR, candidate_root: Path | None = None, *, mode: str | None = None, finalize: bool = False, verifier_id: str | None = None) -> dict:
    global MANIFEST, ROUTES, EVIDENCE_CLASSES, REVIEW_EVIDENCE_BY_ROLE
    MANIFEST = load_route_contracts()
    ROUTES = MANIFEST["routes"]
    EVIDENCE_CLASSES = tuple(MANIFEST["evidence_classes"])
    REVIEW_EVIDENCE_BY_ROLE = {role: tuple(fields) for role, fields in MANIFEST["review_evidence_by_role"].items()}
    if finalize:
        route, state_dir, candidate_root, _ = _execution_binding(route, state_dir, candidate_root)
        declared, _ = _read_json(state_dir / "verification.json")
        if not _nonempty_text(verifier_id) or not declared or declared.get("verifier_id") != verifier_id:
            raise ValueError("final verifier_id binding requires the actual explicit verifier identity")
        if not ROUTES[route]["final_verification_required"]:
            raise ValueError("outputs requires a route with native final verification")
    state_dir = state_dir.resolve()
    candidate_root = (candidate_root or Path.cwd()).resolve()
    if _final_replay_conflict(candidate_root, state_dir):
        return {"valid": False, "route": route, "errors": ["Recursive final Green/gate replay is forbidden"],
                "warnings": [], "checks": {"verification": "FAIL"}, "gate_results": {}}
    context, context_error = read_context(state_dir / "context.yaml")
    if context_error:
        return {"valid": False, "route": route if isinstance(route, str) and route in ROUTES else None, "errors": [context_error], "warnings": [], "checks": {"context": "FAIL"}}
    route = route or _get_route(state_dir)
    if not route:
        return {"valid": False, "route": None, "errors": ["No route found. Run engineering-workflow-router first."], "warnings": [], "checks": {}}
    if not isinstance(route, str) or route not in ROUTES:
        return {"valid": False, "route": None, "errors": [f"Unknown route in explicit/context/plan; expected one of {list(ROUTES)}"], "warnings": [], "checks": {}}

    contract = ROUTES[route]
    actual_fingerprint = compute_candidate_fingerprint(candidate_root, state_dir)
    errors: list[str] = []
    warnings: list[str] = []
    checks: dict[str, str] = {}
    reviews: list[dict] = []
    implementer_id = ""
    boundary_results: dict = {}
    final_green_replay = None
    final_green_result = None
    verify = None

    lane_error = _validate_lane_event(state_dir, route, candidate_root)
    checks["lane_event"] = "PASS" if not lane_error else "FAIL"
    if lane_error:
        errors.append(lane_error)

    for artifact in contract["required_artifacts"]:
        exists = _artifact_exists(state_dir, artifact)
        checks[f"artifact:{artifact}"] = "PASS" if exists else "MISSING"
        if not exists:
            errors.append(f"Required artifact missing: {artifact}")

    if contract.get("requires_exploratory_closeout"):
        closeout, parse_error = _read_json(state_dir / "exploratory-closeout.json")
        if parse_error:
            errors.append(f"Invalid exploratory closeout JSON: {parse_error}")
        decision = closeout.get("decision") if closeout else None
        closeout_error = _validate_exploratory_closeout(closeout, state_dir, actual_fingerprint)
        checks["exploratory_closeout"] = f"PASS ({decision})" if not closeout_error else "INVALID"
        if closeout_error:
            errors.append(closeout_error)

    if contract.get("requires_investigation_closeout"):
        closeout, parse_error = _read_json(state_dir / "investigation-closeout.json")
        if parse_error:
            errors.append(f"Invalid investigation closeout JSON: {parse_error}")
        decision = closeout.get("decision") if closeout else None
        closeout_error = _validate_investigation_closeout(closeout)
        checks["investigation_closeout"] = f"PASS ({decision})" if not closeout_error else "INVALID"
        if closeout_error:
            errors.append(closeout_error)

    if contract.get("requires_audit_report"):
        readonly_error = _validate_audit_readonly(state_dir, candidate_root)
        checks["audit_readonly"] = "PASS" if not readonly_error else "FAIL"
        audit_error = _validate_audit_report(state_dir) or readonly_error
        checks["audit_report"] = "PASS" if not audit_error else "INVALID"
        if audit_error:
            errors.append(audit_error)

    tasks_dir = state_dir / "tasks"
    if contract["tasks_required"]:
        task_files = sorted(tasks_dir.glob("*.json")) if tasks_dir.exists() else []
        plan, _ = _read_json(state_dir / "plan.json")
        current_plan_revision = str(plan.get("plan_revision", "")).strip() if plan else ""
        invalid: list[str] = []
        incomplete: list[str] = []
        active_task_files: list[Path] = []
        for path in task_files:
            task, parse_error = _read_json(path)
            if parse_error or not task:
                invalid.append(path.stem)
            elif _identity(task.get("status")) == "superseded":
                continue
            elif current_plan_revision and str(task.get("plan_revision", "")).strip() != current_plan_revision:
                continue
            else:
                active_task_files.append(path)
            if task and path in active_task_files and task.get("status") not in {"complete", "done", "DONE"}:
                incomplete.append(path.stem)
        good = len(active_task_files) - len(incomplete)
        checks["tasks_complete"] = f"PASS ({good}/{len(active_task_files)})" if active_task_files and not invalid and not incomplete else "NO TASKS" if not active_task_files else f"FAIL ({good}/{len(active_task_files)})"
        if not active_task_files:
            errors.append("No tasks found — plan execution incomplete")
        if invalid:
            errors.append(f"Invalid task JSON: {', '.join(invalid)}")
        if incomplete:
            errors.append(f"Incomplete tasks: {', '.join(incomplete)}")

    if route == "hotfix":
        if not context.get("incident_id") or context.get("incident_severity") not in {"SEV0", "SEV1"}:
            errors.append("Hotfix implementation entry requires incident_id and SEV0/SEV1 context")
    _route_specific_checks(route, state_dir, actual_fingerprint, checks, errors, explicit_mode=mode)

    required_independent = int(contract["independent_review_count"])
    required_dual = list(contract["dual_review_roles"])
    if required_independent or required_dual:
        registry_plan, _ = _read_json(state_dir / "plan.json")
        if registry_plan and "review_boundaries" in registry_plan:
            reviews, implementer_id, boundary_results = _check_review_boundaries(
                route, state_dir, candidate_root, actual_fingerprint, registry_plan, checks, errors)
        else:
            review_dir = state_dir / "reviews"
            paths = sorted(review_dir.glob("*.json")) if review_dir.exists() else []
            for path in paths:
                data, _ = _read_json(path)
                if data and any(key in data for key in ("boundary_id", "review_boundary", "task_ids", "material_ac_ids", "review_registry_sha256")):
                    errors.append("Boundary review requires an approved plan.review_boundaries registry")
            reviews, implementer_id = _check_review_packet(
                route, state_dir, actual_fingerprint, paths, required_independent, required_dual, checks, errors,
                candidate_root=candidate_root, warnings=warnings)

    if tasks_dir.exists():
        plan, _ = _read_json(state_dir / "plan.json")
        current_plan_revision = str(plan.get("plan_revision", "")).strip() if plan else ""
        blocked = []
        for path in tasks_dir.glob("*.json"):
            task, parse_error = _read_json(path)
            if parse_error:
                errors.append(f"Invalid task JSON: {path.stem}")
            elif task and (_identity(task.get("status")) == "superseded" or (
                current_plan_revision and str(task.get("plan_revision", "")).strip() != current_plan_revision
            )):
                continue
            elif task and task.get("status") == "blocked":
                blocked.append(path.stem)
        checks["blocked_tasks"] = "PASS (0)" if not blocked else f"BLOCKED: {', '.join(blocked)}"
        if blocked:
            errors.append(f"Blocked tasks without resolution: {', '.join(blocked)}")

    required_level = contract["verification_level"]
    if contract["final_verification_required"]:
        verify, parse_error = _read_json(state_dir / "verification.json")
        if parse_error:
            checks["verification"] = "INVALID"
            errors.append(f"Invalid verification JSON: {parse_error}")
        elif not verify:
            checks["verification"] = "MISSING"
            errors.append("Final verification not run")
        else:
            replay = _replay_final_green(verify, route, state_dir, candidate_root, actual_fingerprint)
            green_ok, green_detail = replay
            final_green_result = getattr(replay, "native_result", None)
            if finalize:
                if not isinstance(final_green_result, dict):
                    green_ok, green_detail = False, "Final outputs require this invocation's actual native Green result"
                verify = dict(verify, status="COMPLETE" if green_ok else "BLOCKED",
                              verdict=(final_green_result or {}).get("verdict", "UNSATISFIED"),
                              observed_level=(final_green_result or {}).get("observed_level", "L0"),
                              required_level=required_level,
                              candidate_root=str(candidate_root), state_dir=str(state_dir), route=route)
            status = str(verify.get("status", "")).strip()
            verdict = str(verify.get("verdict", "")).strip()
            observed = str(verify.get("observed_level", "")).strip()
            declared_required = str(verify.get("required_level", "")).strip()
            conditional = status == "COMPLETE-WITH-CONDITIONS"
            waiver = verify.get("waiver") if conditional else None
            waiver_ok = not conditional
            if conditional and required_level == "L4" and isinstance(waiver, dict):
                try:
                    accepted_dt = datetime.fromisoformat(str(waiver.get("accepted_at")).replace("Z", "+00:00"))
                    due_dt = datetime.fromisoformat(str(waiver.get("remediation_due")).replace("Z", "+00:00"))
                    now = datetime.now(timezone.utc)
                    requirement = str(waiver.get("requirement_unsatisfied", "")).strip()
                    waiver_ok = bool(
                        requirement in {"base_freshness", "flakes_blocked", "recovery_context", "test_provenance"}
                        and str(waiver.get("reason", "")).strip()
                        and str(waiver.get("residual_risk", "")).strip()
                        and str(waiver.get("accepted_by", "")).strip()
                        and str(waiver.get("remediation", "")).strip()
                        and waiver.get("re_verify_required") in {True, "yes"}
                        and accepted_dt <= now <= due_dt
                        and (due_dt - accepted_dt).total_seconds() <= 7 * 86400
                        and not any(waiver.get(key) is True for key in ("security_risk", "data_integrity_risk", "customer_data_risk"))
                    )
                except (TypeError, ValueError):
                    waiver_ok = False
            allowed_statuses = {"COMPLETE", "COMPLETE-WITH-CONDITIONS", "PASS"}
            level_ok = level_at_least(observed, required_level, MANIFEST) and level_at_least((final_green_result or {}).get("observed_level", required_level), observed, MANIFEST)
            verdict_ok = verdict == "SATISFIED"
            fingerprint_ok = isinstance(verify.get("candidate_fingerprint"), str) and bool(verify["candidate_fingerprint"].strip())
            actual_candidate_ok = fingerprint_ok and verify["candidate_fingerprint"].strip() == actual_fingerprint
            required_ok = declared_required == required_level
            review_candidate_ok = True
            if reviews:
                verify_fp = str(verify.get("candidate_fingerprint", "")).strip()
                for review in reviews:
                    ok, note = _review_candidate_ok(review, candidate_root, verify_fp)
                    if not ok:
                        review_candidate_ok = False
                    elif note == "scope-stable":
                        warnings.append(
                            f"Final verification accepts scope-stable review {review.get('_artifact_id')}: "
                            "drift is outside its reviewed covered_files")
            verifier_id = _identity(verify.get("verifier_id"))
            verification_mode = str(verify.get("verification_mode", "independent-subagent")).strip()
            allowed_modes = ROUTES[route].get("verification_modes_allowed") or ["independent-subagent"]
            mode_ok = verification_mode in allowed_modes
            identity_required = route in {"lean", "full"} or bool(implementer_id)
            verifier_present = not identity_required or bool(verifier_id)
            verifier_independent = not identity_required or (bool(implementer_id) and verifier_present and verifier_id not in {implementer_id, *(_reviewer_id(review) for review in reviews)})
            registry_plan, _ = _read_json(state_dir / "plan.json")
            registry = (registry_plan or {}).get("review_boundaries")
            boundary_binding_ok = True
            if "review_boundaries" in (registry_plan or {}):
                declared_boundaries = registry.get("boundaries") if isinstance(registry, dict) else None
                expected_ids = [b.get("boundary_id") for b in declared_boundaries if isinstance(b, dict)] if isinstance(declared_boundaries, list) else []
                actual_ids = verify.get("review_boundary_ids")
                boundary_binding_ok = bool(isinstance(registry, dict) and expected_ids
                    and _exact_tokens(actual_ids) and set(actual_ids) == set(expected_ids)
                    and verify.get("review_registry_sha256") in (None, _registry_digest(registry)))
                if not boundary_binding_ok:
                    errors.append("Final verification must independently bind all exact approved review boundaries and registry digest")
            checks["final_green"] = "PASS" if green_ok else "FAIL"
            if not green_ok:
                errors.append(green_detail)
            else:
                final_green_replay = {
                    "route": route, "candidate_root": str(candidate_root),
                    "state_dir": str(state_dir), "candidate_fingerprint": actual_fingerprint,
                    "verification": verify,
                }
            passed = status in allowed_statuses and waiver_ok and verdict_ok and level_ok and fingerprint_ok and actual_candidate_ok and required_ok and review_candidate_ok and verifier_independent and green_ok and boundary_binding_ok and mode_ok
            checks["verification"] = f"PASS ({observed}>={required_level})" if passed else f"FAIL ({observed or 'MISSING'}<{required_level})"
            if not mode_ok:
                errors.append("verification_mode must be independent-subagent, or parent-script on lean only")
            if status not in allowed_statuses:
                errors.append(f"Final verification not complete: {status or 'missing status'}")
            if conditional and not waiver_ok:
                errors.append("COMPLETE-WITH-CONDITIONS requires a valid, unexpired L4 waiver")
            if not verdict_ok:
                errors.append(f"Final verification verdict must be SATISFIED, got: {verdict or 'missing'}")
            if not level_ok:
                errors.append(f"Observed green level {observed or 'missing'} does not satisfy required {required_level}")
            if not fingerprint_ok:
                errors.append("Final verification missing candidate_fingerprint")
            elif not actual_candidate_ok:
                errors.append("Evidence candidate fingerprint does not match actual candidate fingerprint")
            if not required_ok:
                errors.append(f"Verification required_level must equal route requirement {required_level}, got: {declared_required or 'missing'}")
            if not review_candidate_ok:
                errors.append("Review candidate fingerprint does not match final verification candidate fingerprint")
            if not verifier_present:
                errors.append("Final verifier identity is required for independent final verification")
            elif not verifier_independent:
                errors.append("Final verifier identity must differ from implementer and reviewer identities")

    # Fixed side artifacts are advisory unless explicitly consumed by Green.
    # Explicit XML is content-checked against the same actual primary replay.
    if contract.get("verification_level"):
        checks["test_evidence"] = "ADVISORY (unreferenced side artifacts are not execution or coverage proof)"

    gate_results = {}
    for gate_id, check_ids in contract["gate_checks"].items():
        related = {key: checks.get(key, "MISSING") for key in check_ids}
        passed = all(str(value).startswith(("PASS", "SKIPPED")) for value in related.values())
        status = "SKIPPED" if passed and all(str(value).startswith("SKIPPED") for value in related.values()) else "PASS" if passed else "FAIL"
        gate_results[gate_id] = {"status": status, "checks": related}
    # A route-level failure must not leave an all-green per-gate matrix.
    if errors and all(result["status"] in {"PASS", "SKIPPED"} for result in gate_results.values()):
        final_gate = contract["gates"][-1]
        gate_results[final_gate]["status"] = "FAIL"
        gate_results[final_gate]["checks"]["route_exit_integrity"] = "FAIL"
    valid = not errors and all(result["status"] in {"PASS", "SKIPPED"} for result in gate_results.values())
    if finalize and verify:
        verify["status"] = "COMPLETE" if valid else "BLOCKED"
    return {"valid": valid, "route": route, "errors": errors, "warnings": warnings, "checks": checks, "gate_results": gate_results, "review_boundaries": boundary_results,
            "final_green_replay": final_green_replay if valid else None,
            "final_green_result": final_green_result, "verification": verify if finalize else None}


def _find_lane_event(state_dir: Path) -> Path | None:
    """Locate lane_event.json under state_dir (or a profile state dir)."""
    direct = state_dir / "lane_event.json"
    if direct.exists():
        return direct
    for cand in state_dir.rglob("lane_event.json"):
        return cand
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Fail-closed route gate enforcer")
    parser.add_argument("--route", choices=list(ROUTES), help="Route to check")
    parser.add_argument("--state-dir", default=str(STATE_DIR), help="State directory")
    parser.add_argument("--candidate-root", help="Candidate root hashed for evidence binding (legacy default: cwd)")
    parser.add_argument("--outputs", metavar="STATE_DIR", help="Execute native final gates once and write verification/gate-results/gate-compliance to this bound state")
    parser.add_argument("--verifier-id", help="Actual independent verifier identity, required with --outputs")
    parser.add_argument("--json", action="store_true", help="JSON output")
    parser.add_argument("--no-block", action="store_true", help="Report without non-zero exit")
    parser.add_argument("--fingerprint", action="store_true", help="Print the single canonical candidate fingerprint and exit")
    parser.add_argument("--stamp-review", default=None, metavar="REVIEW_JSON",
                        help="Fill candidate_fingerprint and scope_fingerprint from the current tree; reviewers never copy hashes")
    parser.add_argument("--scope-files", nargs="+", default=None,
                        help="With --fingerprint: hash only these candidate-relative files (reviewed scope)")
    args = parser.parse_args()
    if args.stamp_review:
        root = Path(args.candidate_root or ".").resolve()
        review_path = Path(args.stamp_review)
        review, error = _read_json(review_path)
        if review is None:
            raise SystemExit(f"stamp-review: not a JSON object: {review_path} ({error})")
        covered = _scope_files(review.get("covered_files"), root)
        if not covered:
            raise SystemExit("stamp-review: covered_files must list existing candidate files first")
        review["candidate_fingerprint"] = compute_candidate_fingerprint(root, Path(args.state_dir))
        review["scope_fingerprint"] = compute_scope_fingerprint(root, covered)
        review_path.write_text(json.dumps(review, indent=1, sort_keys=True) + "\n")
        print(json.dumps({"stamped": str(review_path), "covered_files": covered,
                          "candidate_fingerprint": review["candidate_fingerprint"],
                          "scope_fingerprint": review["scope_fingerprint"]}, indent=1))
        return

    if args.fingerprint:
        if args.scope_files:
            print(compute_scope_fingerprint(Path(args.candidate_root or "."), list(args.scope_files)))
        else:
            print(compute_candidate_fingerprint(Path(args.candidate_root or "."), Path(args.state_dir)))
        return
    if args.outputs:
        try:
            route, state, root, lane = _execution_binding(args.route, Path(args.state_dir),
                                                         args.candidate_root if args.candidate_root is not None else None)
            output = Path(args.outputs)
            if (not output.is_absolute() or output.resolve() != state
                    or ((state == root or root in state.parents) and state != root / ".hermes/state")
                    or any((state / name).is_symlink() for name in ("verification.json", "gate-results.json", "gate-compliance.json"))):
                raise ValueError("outputs must be the bound evidence state, never source or another state")
            result = check_gates(route, state, root, finalize=True, verifier_id=args.verifier_id)
            result.update(candidate_root=str(root), state_dir=str(state), lane_id=lane,
                          candidate_fingerprint=compute_candidate_fingerprint(root, state))
            from gate_compliance import _project_compliance
            compliance = _project_compliance(route, result)
            verification = result.get("verification")
            if not verification:
                verification = {key: result[key] for key in ("route", "candidate_root", "state_dir", "lane_id", "candidate_fingerprint")}
                verification.update(status="BLOCKED", verdict="UNSATISFIED", errors=result["errors"])
            for name, report in (("verification", verification), ("gate-results", result), ("gate-compliance", compliance)):
                (state / (name + ".json")).write_text(json.dumps(report, indent=2) + "\n")
        except (OSError, ValueError, TypeError, ImportError) as exc:
            result = _binding_failure(args.route, Path(args.state_dir), exc)
        print(json.dumps(result, indent=1) if args.json else result)
        if not result["valid"] and not args.no_block:
            raise SystemExit(1)
        return
    # 精简模式（slim）：项目写 .hermes/state/precommit-mode.json = {"mode": "slim"} 时，
    # 只跑 5 条真正有价值的验证（测试新鲜 / 构建过门 / 生产实测 / 授权范围 / 变更说明），
    # 不再要求三份审查 JSON、指纹冻结与 final Green 重放。CI 不写 marker 即仍走完整门。
    slim_marker, _slim_error = _read_json(Path(args.state_dir) / "precommit-mode.json")
    _requested_route = (args.route or _get_route(Path(args.state_dir)) or "").strip()
    _route_contract = (load_route_contracts().get("routes") or {}).get(_requested_route) or {}
    _slim_allowed = _route_contract.get("slim_allowed", True) is not False
    if _slim_allowed and isinstance(slim_marker, dict) and str(slim_marker.get("mode", "")).strip() == "slim":
        import importlib.util
        slim_path = Path(__file__).resolve().parents[2] / "scripts" / "precommit-slim.py"
        if not slim_path.is_file():
            raise SystemExit("gate: 找不到 scripts/precommit-slim.py")
        try:
            spec = importlib.util.spec_from_file_location("precommit_slim", slim_path)
            if spec is None or spec.loader is None:
                raise RuntimeError("slim 脚本无法加载")
            slim = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(slim)
            slim_result = slim.run(Path(args.candidate_root or ".").resolve(), Path(args.state_dir).resolve(),
                                   slim_path.parents[1])
        except Exception as exc:  # 崩溃要给可读结论，不是 traceback
            print(f"FAIL: slim gate crashed: {type(exc).__name__}: {exc}")
            if not args.no_block:
                raise SystemExit(1)
            return
        if args.json:
            print(json.dumps(slim_result, ensure_ascii=False, indent=1))
        else:
            for row in slim_result["checks"]:
                print(f"[{row['status']}] {row['check']}：{row['detail']}")
            print("gate: 五关全过" if slim_result["valid"] else "gate: 未通过")
        if not slim_result["valid"] and not args.no_block:
            raise SystemExit(1)
        return
    result = check_gates(args.route, Path(args.state_dir), Path(args.candidate_root or "."))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"Gate Enforcer — Route: {result['route'] or 'UNKNOWN'}")
        for check, status in result["checks"].items():
            print(f"  {check:<30} {status}")
        for error in result["errors"]:
            print(f"  FAIL: {error}")
        print("  VERDICT: ALL GATES PASS" if result["valid"] else "  VERDICT: BLOCKED")
    if not result["valid"] and not args.no_block:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
