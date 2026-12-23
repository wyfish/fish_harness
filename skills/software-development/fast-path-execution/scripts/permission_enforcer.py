#!/usr/bin/env python3
"""Permission Enforcer — Structured fast-path eligibility check.

Called by fast-path-execution before executing work. Evaluates 12 checks
against the proposed change and returns ALLOWED or DENIED with reasons.

Usage:
    # Explicit 12-check mode (full control):
    python3 permission_enforcer.py --single-surface --local-scope --clear-acceptance \\
        --low-risk --no-auth-surface --no-retry-logic --no-default-change \\
        --no-ops-signal --no-billing --no-migration --verifiable --no-hidden-coupling

    # Auto mode (infers flags from git state):
    python3 permission_enforcer.py --auto

    # From a JSON input:
    python3 permission_enforcer.py --from-json check_input.json

Output (JSON):
    {"verdict": "ALLOWED|DENIED", "checks_run": 12, "checks_passed": 12,
     "checks_failed": 0, "failed_checks": [], "next": "execute|escalate_to_lean"}
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


CHECKS = {
    "single_surface": {
        "label": "Single surface",
        "question": "Does work touch exactly one behavior unit?",
        "deny_reason": "multi_surface — more than one behavior unit affected",
    },
    "local_scope": {
        "label": "Local scope",
        "question": "No cross-module, cross-service, or external dependency change?",
        "deny_reason": "non_local — change crosses module/service boundary",
    },
    "clear_acceptance": {
        "label": "Clear acceptance",
        "question": "Are acceptance criteria explicit and directly verifiable?",
        "deny_reason": "interpretive — acceptance is subjective or requires judgment",
    },
    "low_risk": {
        "label": "Low risk",
        "question": "Is failure impact local and correction cheap?",
        "deny_reason": "elevated_risk — failure affects users, data, auth, billing, or ops",
    },
    "no_auth_surface": {
        "label": "No auth surface",
        "question": "Does NOT touch permissions, auth, or access control?",
        "deny_reason": "auth_surface — authentication/authorization changed",
    },
    "no_retry_logic": {
        "label": "No retry logic",
        "question": "Does NOT add/modify retry, idempotency, or fallback logic?",
        "deny_reason": "retry_surface — retry/fallback behavior changed",
    },
    "no_default_change": {
        "label": "No default change",
        "question": "Does NOT alter default values, feature flags, or config affecting users?",
        "deny_reason": "config_surface — runtime behavior default changed",
    },
    "no_ops_signal": {
        "label": "No ops signal",
        "question": "Does NOT modify logging level, alert threshold, or ops-visible signals?",
        "deny_reason": "ops_signal — observability signal changed",
    },
    "no_billing": {
        "label": "No billing",
        "question": "Does NOT touch pricing, billing, or business-policy computation?",
        "deny_reason": "billing_surface — billing/policy computation changed",
    },
    "no_migration": {
        "label": "No migration",
        "question": "Does NOT touch rollout, migration, or upgrade-path logic?",
        "deny_reason": "migration_surface — rollout/migration path changed",
    },
    "verifiable": {
        "label": "Verifiable",
        "question": "Is local validation available after the change?",
        "deny_reason": "unverifiable — no local validation possible",
    },
    "no_hidden_coupling": {
        "label": "No hidden coupling",
        "question": "No hidden dependency to another surface discovered?",
        "deny_reason": "hidden_coupling — implementation revealed unexpected coupling",
    },
}


def evaluate(args_dict, mode="ultra"):
    """Evaluate all checks against the provided input."""
    if mode not in {"normal", "ultra"}:
        raise ValueError(f"Unknown fast mode: {mode}")
    passed = []
    failed = []

    for check_id, check_info in CHECKS.items():
        # Check if the corresponding flag was set (value = True means condition is met)
        # For "no_*" checks, value=True means the negative condition IS true (safe)
        # For positive checks (single_surface, local_scope, etc.), value=True means condition IS met
        value = args_dict.get(check_id)  # Missing is UNKNOWN, never explicit False.
        if value is True or (mode == "normal" and check_id in {"no_default_change", "no_ops_signal"} and value is False):
            passed.append(check_id)
        else:
            failed.append({"check": check_id, "reason": check_info["deny_reason"] if type(value) is bool
                           else "UNKNOWN — explicit boolean assertion required"})

    return passed, failed


FORBIDDEN_PATH_PATTERNS = [
    "auth", "permission", "access_control", "login", "oauth",
    "payment", "billing", "pricing", "invoice", "checkout",
    "pii", "privacy", "gdpr", "personal_data",
    "migration", "upgrade_path", "rollout",
    "retry", "idempotent", "fallback", "reconciliation",
]


def auto_infer(cwd=None):
    """Git only establishes scope, not acceptance, risk or hidden coupling.

    UNKNOWN semantic checks are not inferred; --auto cannot self-authorize work.
    Explicit flags/JSON can assert them after actual controller assessment.
    """
    scripts = Path(__file__).resolve().parents[2] / "workflow-shared-references/scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    from lane_contract_validator import _get_git_diff_stats
    stats = _get_git_diff_stats(cwd)
    result: dict[str, bool | None] = {key: None for key in CHECKS}
    if stats["status"] != "KNOWN" or stats["binary_files"]:
        return result
    result["local_scope"] = 0 < stats["files"] <= 3 and stats["lines"] <= 50
    for key in ("no_auth_surface", "no_billing", "no_migration", "no_retry_logic"):
        result[key] = True
    for name in stats["files_list"]:
        name = name.lower()
        for pattern in FORBIDDEN_PATH_PATTERNS:
            if pattern not in name:
                continue
            if pattern in ("auth", "permission", "access_control", "login", "oauth"):
                result["no_auth_surface"] = False
            elif pattern in ("payment", "billing", "pricing", "invoice", "checkout"):
                result["no_billing"] = False
            elif pattern in ("migration", "upgrade_path", "rollout"):
                result["no_migration"] = False
            elif pattern in ("retry", "idempotent", "fallback", "reconciliation"):
                result["no_retry_logic"] = False
    return result


def main():
    parser = argparse.ArgumentParser(description="Permission Enforcer — Fast-path eligibility")
    parser.add_argument("--from-json", help="Read check input from JSON file")
    parser.add_argument("--mode", choices=["normal", "ultra"], default="ultra")
    parser.add_argument("--auto", action="store_true",
                        help="Auto-infer all 12 flags from git state (git diff --stat)")
    parser.add_argument("--cwd", default=None,
                        help="Working directory for git diff (default: current)")

    # All 12 check flags
    for check_id in CHECKS:
        parser.add_argument(f"--{check_id.replace('_', '-')}",
                            dest=check_id, action="store_true", default=None,
                            help=f"Assert: {CHECKS[check_id]['question']}")

    args = parser.parse_args()

    if args.auto:
        check_input = auto_infer(cwd=args.cwd)
    elif args.from_json:
        with open(args.from_json) as f:
            check_input = json.load(f)
    else:
        check_input = {k: getattr(args, k) for k in CHECKS}

    passed, failed = evaluate(check_input, mode=args.mode)

    checks_run = len(CHECKS)
    checks_passed = len(passed)
    checks_failed = len(failed)
    verdict = "ALLOWED" if checks_failed == 0 else "DENIED"

    result = {
        "verdict": verdict,
        "mode": args.mode,
        "assurance": "explicit assertions; auto semantic checks remain UNKNOWN, not authenticated permission",
        "checks_run": checks_run,
        "checks_passed": checks_passed,
        "checks_failed": checks_failed,
        "failed_checks": failed,
        "next": "execute" if verdict == "ALLOWED" else "escalate_to_lean",
    }

    print(json.dumps(result, indent=2))
    sys.exit(0 if verdict == "ALLOWED" else 1)


if __name__ == "__main__":
    main()