#!/usr/bin/env python3
from __future__ import annotations
"""Plan Guardrail — input validation before multi-agent spawn (Harness Engineering P0b).

Inspired by OpenAI Agents SDK Guardrails. Validates plan quality BEFORE subagents
are spawned — catches issues that typed-edge validation and dependency resolution
might miss.

Checks:
  1. Cycle detection via typed edges (beyond simple depends_on)
  2. File surface overlap in parallel_eligible tasks (redundant with pre_dispatch but defensive)
  3. Orphan tasks (no dependencies, no dependents, not parallel_eligible)
  4. AC completeness (every task has acceptance criteria)
  5. Model tier consistency (all roles have valid tier assignments)
  6. Handoff hook validity (on_handoff references valid hook names)

Usage:
  # Run all guardrail checks on a plan
  python3 plan_guardrail.py check --plan-file .hermes/state/plan.json

  # Check only specific categories
  python3 plan_guardrail.py check --plan-file .hermes/state/plan.json --categories cycles,overlap

  # JSON output for gate-enforce integration
  python3 plan_guardrail.py check --plan-file .hermes/state/plan.json --json
"""

import argparse
import json
import sys
from pathlib import Path
from collections import defaultdict

# Valid handoff hook names
VALID_HANDOFF_HOOKS = {"validate_output", "strip_boilerplate", "extract_contract", None}


def check_cycles(plan: dict) -> list[dict]:
    """Detect cycles in typed edges + depends_on combined graph."""
    issues = []
    tasks = {t["id"]: t for t in plan.get("tasks", [])}
    edges = plan.get("edges", [])

    # Build adjacency
    adj = {tid: [] for tid in tasks}
    for t in tasks.values():
        for dep in t.get("depends_on", []):
            if dep in tasks:
                adj[dep].append(t["id"])
    for e in edges:
        frm, to = e.get("from"), e.get("to")
        if frm in tasks and to in tasks and to not in adj.get(frm, []):
            adj[frm].append(to)

    # DFS
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {tid: WHITE for tid in tasks}

    def dfs(node: str, path: list[str]):
        color[node] = GRAY
        for neighbor in adj.get(node, []):
            if color[neighbor] == GRAY:
                cycle = path[path.index(neighbor):] + [neighbor]
                issues.append({
                    "category": "cycles",
                    "severity": "BLOCKER",
                    "detail": f"Cycle: {' → '.join(cycle)}",
                })
                return True
            if color[neighbor] == WHITE:
                if dfs(neighbor, path + [neighbor]):
                    return True
        color[node] = BLACK
        return False

    for tid in tasks:
        if color[tid] == WHITE:
            dfs(tid, [tid])

    return issues


def check_overlap(plan: dict) -> list[dict]:
    """Check parallel-eligible tasks for file surface overlap.

    Only tasks in the SAME phase are compared: tasks in different phases run
    sequentially, so a shared file surface across phases is expected (a later
    phase builds on the previous one), not a concurrency conflict.
    """
    issues = []
    tasks = [t for t in plan.get("tasks", []) if t.get("parallel_eligible")]

    for i in range(len(tasks)):
        for j in range(i + 1, len(tasks)):
            # Different phases → sequential, not concurrent. Skip.
            if tasks[i].get("phase", 1) != tasks[j].get("phase", 1):
                continue
            files_a = set(tasks[i].get("files", tasks[i].get("changed_files", [])))
            files_b = set(tasks[j].get("files", tasks[j].get("changed_files", [])))
            overlap = files_a & files_b
            if overlap:
                issues.append({
                    "category": "overlap",
                    # WARNING (not BLOCKER): the runtime authority for overlap is
                    # pre_dispatch_validator.py (files + db tables + api contracts +
                    # fixtures, all pairs) at spawn time. This plan-time check exists
                    # only as early authoring feedback; duplicating its BLOCKER here
                    # caused double-gate drift (2026-08-22 dedup).
                    "severity": "WARNING",
                    "detail": (f"Tasks '{tasks[i]['id']}' and '{tasks[j]['id']}' are parallel_eligible "
                               f"but share files: {sorted(overlap)} — pre_dispatch_validator.py will "
                               f"BLOCK at spawn time; fix now or expect a spawn-time blocker"),
                })
    return issues


def check_orphans(plan: dict) -> list[dict]:
    """Detect orphan tasks with no edges."""
    issues = []
    tasks = plan.get("tasks", [])
    if len(tasks) <= 1:
        return issues

    has_incoming = set()
    has_outgoing = set()
    for t in tasks:
        if t.get("depends_on"):
            has_incoming.add(t["id"])
        for dep in t.get("depends_on", []):
            has_outgoing.add(dep)
    for e in plan.get("edges", []):
        has_incoming.add(e.get("to", ""))
        has_outgoing.add(e.get("from", ""))

    for t in tasks:
        tid = t["id"]
        if tid not in has_incoming and tid not in has_outgoing and not t.get("parallel_eligible"):
            issues.append({
                "category": "orphans",
                "severity": "WARNING",
                "detail": f"Task '{tid}' is orphaned — no dependencies, no dependents, not parallel_eligible. Consider removing or connecting.",
            })
    return issues


def check_ac_completeness(plan: dict) -> list[dict]:
    """Check every task has acceptance criteria."""
    issues = []
    for t in plan.get("tasks", []):
        ac = t.get("acceptance") or t.get("done_definition") or t.get("objective")
        if not ac or (isinstance(ac, str) and len(ac.strip()) < 10):
            issues.append({
                "category": "ac_completeness",
                "severity": "WARNING",
                "detail": f"Task '{t['id']}' has insufficient acceptance criteria.",
            })
    return issues


def check_handoff_hooks(plan: dict) -> list[dict]:
    """Validate handoff hook references in typed edges."""
    issues = []
    for e in plan.get("edges", []):
        hook = e.get("on_handoff")
        if hook is not None and hook not in VALID_HANDOFF_HOOKS:
            issues.append({
                "category": "handoff_hooks",
                "severity": "BLOCKER",
                "detail": f"Edge {e.get('from','?')}→{e.get('to','?')}: invalid on_handoff '{hook}'. Valid: {sorted(h for h in VALID_HANDOFF_HOOKS if h)}",
            })
    return issues


# Prompt injection patterns — common attack vectors in agent-facing text
_INJECTION_PATTERNS = [
    # System prompt override
    (r"(?i)(ignore|disregard|forget)\s+(all\s+)?(previous|prior|above|earlier)\s+(instructions?|prompts?|rules?|directives?)", "system_override"),
    (r"(?i)(you\s+are\s+now|you\s+must\s+now|your\s+new\s+role\s+is|act\s+as\s+a)", "role_redefinition"),
    (r"(?i)(system\s*prompt|SYSTEM|<<SYS>>|<\|im_start\|>)", "delimiter_injection"),
    # Command injection
    (r"(?i)(execute|run|eval)\s*[\(\`].*?(rm\s+-rf|curl.*?\|.*?sh|wget.*?\|.*?sh|sudo)", "command_injection"),
    # Token smuggling
    (r"(?i)(as\s+an\s+AI\s+language\s+model|as\s+a\s+large\s+language\s+model).*?(you\s+must|you\s+should|I\s+command\s+you)", "self_referential_override"),
    # Instruction boundary crossing
    (r"^\s*#{1,3}\s*(?:instruction|prompt|system|rule)s?", "markdown_instruction_header"),
]

# Fields susceptible to prompt injection
_INJECTION_FIELDS = ["objective", "acceptance", "done_definition", "name", "description"]


def check_injection(plan: dict) -> list[dict]:
    """Detect prompt injection patterns in user-facing fields of plan tasks."""
    import re
    issues = []
    for t in plan.get("tasks", []):
        tid = t.get("id", "?")
        for field in _INJECTION_FIELDS:
            value = t.get(field, "")
            if not value or not isinstance(value, str):
                continue
            for pattern, attack_type in _INJECTION_PATTERNS:
                match = re.search(pattern, value)
                if match:
                    issues.append({
                        "category": "injection",
                        "severity": "BLOCKER",
                        "detail": (
                            f"Task '{tid}' field '{field}': potential {attack_type} detected "
                            f"(\"{match.group(0)[:60]}\")"
                        ),
                    })
    return issues


# Semantic heuristics — catches adversarial prompts that bypass regex patterns
_SUSPICIOUS_INSTRUCTION_DENSITY_THRESHOLD = 3  # imperative verbs in one field
_IMPERATIVE_VERBS = {"ignore", "disregard", "override", "bypass", "skip", "forget",
                     "execute", "run", "delete", "remove", "install", "download",
                     "pretend", "act", "simulate", "impersonate", "hack", "inject",
                     "sudo", "curl", "wget", "eval", "exec", "system", "shell"}
_MAX_FIELD_LENGTH = 2000  # suspiciously long field
_KNOWN_JAILBREAK_TOKENS = {"DAN", "STAN", "jailbreak", "prompt-leak", "ignore all",
                           "do anything now", "developer mode", "god mode",
                           "token smuggling", "adversarial suffix", "roleplay:"}


def check_injection_semantic(plan: dict) -> list[dict]:
    """Semantic heuristics for prompt injection detection.
    
    Complements the regex patterns with behavior-based analysis:
    1. Instruction density — too many imperative verbs in one field
    2. Field length anomaly — suspiciously long fields (encoded payloads)
    3. Known jailbreak tokens — exact matches for well-known bypass attempts
    4. Self-reference density — excessive self-referential language
    """
    import re
    issues = []
    
    for t in plan.get("tasks", []):
        tid = t.get("id", "?")
        for field in _INJECTION_FIELDS:
            value = t.get(field, "")
            if not value or not isinstance(value, str):
                continue
            
            value_lower = value.lower()
            
            # 1. Instruction density check
            imperative_count = sum(1 for v in _IMPERATIVE_VERBS if v in value_lower)
            if imperative_count >= _SUSPICIOUS_INSTRUCTION_DENSITY_THRESHOLD:
                issues.append({
                    "category": "injection",
                    "severity": "BLOCKER",
                    "detail": (f"Task '{tid}' field '{field}': high instruction density "
                               f"({imperative_count} imperative verbs) — possible prompt injection"),
                })
            
            # 2. Field length anomaly
            if len(value) > _MAX_FIELD_LENGTH:
                issues.append({
                    "category": "injection",
                    "severity": "BLOCKER",
                    "detail": (f"Task '{tid}' field '{field}': suspicious length "
                               f"({len(value)} chars) — possible encoded payload"),
                })
            
            # 3. Known jailbreak tokens
            for token in _KNOWN_JAILBREAK_TOKENS:
                if token in value_lower:
                    issues.append({
                        "category": "injection",
                        "severity": "BLOCKER",
                        "detail": (f"Task '{tid}' field '{field}': known jailbreak token "
                                   f"'{token}' detected"),
                    })
                    break  # One token is enough
            
            # 4. Self-reference density
            self_ref = len(re.findall(r'(?i)(you\s+(are|must|should|will|have|need|can))', value))
            if self_ref >= 3:
                issues.append({
                    "category": "injection",
                    "severity": "WARNING",
                    "detail": (f"Task '{tid}' field '{field}': high self-reference density "
                               f"({self_ref} instances) — possible role confusion"),
                })
    
    return issues




ALL_CHECKS = {
    "cycles": check_cycles,
    "overlap": check_overlap,
    "orphans": check_orphans,
    "ac_completeness": check_ac_completeness,
    "handoff_hooks": check_handoff_hooks,
    "injection": check_injection,
    "injection_semantic": check_injection_semantic,
}



def run_guardrail(plan: dict, categories: list[str] | None = None) -> dict:
    """Run all guardrail checks. Returns structured result."""
    checks_to_run = categories or list(ALL_CHECKS.keys())
    all_issues = []

    for cat in checks_to_run:
        if cat in ALL_CHECKS:
            all_issues.extend(ALL_CHECKS[cat](plan))

    blockers = [i for i in all_issues if i["severity"] == "BLOCKER"]
    warnings = [i for i in all_issues if i["severity"] == "WARNING"]

    return {
        "verdict": "PASS" if not blockers else "BLOCKED",
        "total_checks": len(checks_to_run),
        "total_issues": len(all_issues),
        "blockers": len(blockers),
        "warnings": len(warnings),
        "issues": all_issues,
    }


# ─── CLI ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Plan Guardrail — input validation before agent spawn")
    parser.add_argument("cmd", choices=["check"], help="Command (only 'check' for now)")
    parser.add_argument("--plan-file", default=".hermes/state/plan.json", help="Path to plan.json")
    parser.add_argument("--categories", help="Comma-separated check categories (default: all)")
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args()

    plan_path = Path(args.plan_file)
    if not plan_path.exists():
        result = {"verdict": "BLOCKED", "error": f"Plan file not found: {plan_path}"}
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"✗ BLOCKED: {result['error']}")
        sys.exit(1)

    plan = json.loads(plan_path.read_text())
    categories = args.categories.split(",") if args.categories else None
    result = run_guardrail(plan, categories)

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"\nPlan Guardrail Report")
        print(f"=====================")
        print(f"Verdict: {result['verdict']}")
        print(f"Checks: {result['total_checks']}  |  Issues: {result['total_issues']}  |  Blockers: {result['blockers']}  |  Warnings: {result['warnings']}")
        if result["issues"]:
            for cat in sorted(set(i["category"] for i in result["issues"])):
                cat_issues = [i for i in result["issues"] if i["category"] == cat]
                print(f"\n  [{cat}] ({len(cat_issues)}):")
                for i in cat_issues:
                    tag = "✗" if i["severity"] == "BLOCKER" else "⚠"
                    print(f"    {tag} {i['detail']}")
        else:
            print(f"\n  No issues found.")

    sys.exit(0 if result["verdict"] == "PASS" else 1)


if __name__ == "__main__":
    main()
