#!/usr/bin/env python3
"""PR Auto-Label — classify PRs and assign labels, reviewers, and size tiers.

Usage:
  python3 pr_auto_label.py --pr-body "..." --changed-files "src/auth/login.py,src/api/users.py" --format json
  python3 pr_auto_label.py --pr-body "..." --diff-stats "+120,-45" --format text

Labeling rules:
  - File-path based: matches changed files against rule patterns
  - Size-based: labels based on total line changes
  - Content-based: scans PR body for keywords (breaking, WIP, hotfix, etc.)

Reviewer assignment is advisory — this script outputs the recommendation;
the actual assignment happens via `gh pr edit --add-reviewer`.
"""

import argparse
import json
import sys
from pathlib import Path

# ── Label Rules ──────────────────────────────────────────────
LABEL_RULES = [
    # (label, file_globs, description)
    ("area:frontend", ["src/ui/**", "src/components/**", "*.jsx", "*.tsx", "*.vue", "*.svelte", "frontend/**", "public/**", "*.css", "*.scss"], "Frontend/UI changes"),
    ("area:backend", ["src/api/**", "src/service/**", "src/server/**", "*.py", "*.go", "*.rs", "backend/**", "routes/**", "handlers/**"], "Backend/API changes"),
    ("area:database", ["migrations/**", "alembic/**", "*.sql", "models/**", "db/**", "src/db/**"], "Database schema or migration"),
    ("area:infra", ["*.yml", "*.yaml", "Dockerfile*", "docker-compose*", ".github/**", "terraform/**", "kubernetes/**", "infra/**", "deploy/**"], "Infrastructure/CI/Deploy"),
    ("area:docs", ["docs/**", "*.md", "README*", "CHANGELOG*", "CONTRIBUTING*"], "Documentation only"),
    ("area:tests", ["tests/**", "test/**", "spec/**", "*_test.*", "*_spec.*", "test_*", "conftest.py"], "Test changes"),
    ("area:security", ["auth/**", "login/**", "permission/**", "security/**", "encryption/**", "oauth/**"], "Auth/Security surface"),
    ("area:deps", ["package.json", "package-lock.json", "requirements*.txt", "Pipfile*", "poetry.lock", "pyproject.toml", "Cargo.lock", "go.mod", "go.sum", "Gemfile*"], "Dependency changes"),
]

SIZE_RULES = [
    ("size:xs", 0, 20, "Trivial — under 20 lines"),
    ("size:s", 20, 80, "Small — 20-80 lines"),
    ("size:m", 80, 250, "Medium — 80-250 lines"),
    ("size:l", 250, 600, "Large — 250-600 lines, consider splitting"),
    ("size:xl", 600, float("inf"), "Extra large — should be split"),
]

CONTENT_LABELS = [
    ("breaking", ["BREAKING CHANGE", "breaking change", "breaking-change"], "Breaking change — major version bump"),
    ("hotfix", ["hotfix", "SEV0", "SEV1", "production fix", "紧急修复"], "Hotfix for production"),
    ("wip", ["WIP:", "WIP ", "[WIP]", "DO NOT MERGE", "draft"], "Work in progress"),
    ("ai-generated", ["agent review", "agent-generated", "AI-assisted", "co-authored-by: hermes"], "AI/agent generated or reviewed"),
]

REVIEWER_RULES = [
    # (label trigger, suggested reviewer role, rationale)
    ("area:security", "security-lead", "Security surface changes require security lead review"),
    ("area:database", "dba", "Schema changes require DBA review"),
    ("area:infra", "devops", "Infrastructure changes require DevOps review"),
    ("area:backend", "backend-lead", "Backend changes — backend lead reviews"),
    ("area:frontend", "frontend-lead", "Frontend changes — frontend lead reviews"),
    ("size:l", "tech-lead", "Large PRs require tech lead oversight"),
    ("size:xl", "tech-lead", "Extra-large PRs require tech lead oversight"),
    ("breaking", "tech-lead", "Breaking changes require tech lead approval"),
]

CI_CHECKS = [
    # (label trigger, CI check name, description)
    ("area:backend", "backend-tests", "Run backend test suite"),
    ("area:frontend", "frontend-tests", "Run frontend test suite"),
    ("area:database", "db-migration-check", "Validate migration safety"),
    ("area:security", "security-scan", "Run security enforcer + dependency audit"),
    ("area:infra", "infra-validation", "Validate infra configs"),
    ("area:tests", "test-suite", "Run full test suite"),
    ("size:l", "perf-benchmark", "Run performance benchmarks"),
    ("size:xl", "perf-benchmark", "Run performance benchmarks"),
    ("breaking", "integration-tests", "Run full integration suite"),
]


def parse_diff_stats(diff_stats: str) -> int:
    """Parse '+120,-45' style diff stats into total line count."""
    try:
        parts = diff_stats.replace("+", "").split(",")
        added = int(parts[0]) if parts[0] else 0
        removed = int(parts[1].replace("-", "")) if len(parts) > 1 else 0
        return added + removed
    except (ValueError, IndexError):
        return 0


def match_glob(file_path: str, pattern: str) -> bool:
    """Simple glob matching: ** matches any depth, * matches within one path segment."""
    # Normalize paths
    fp = file_path.lstrip("/")
    
    if pattern.endswith("/**"):
        prefix = pattern[:-3]
        return fp.startswith(prefix) or fp == prefix.rstrip("/")
    
    if "**" in pattern:
        # Double-star wildcard: match any intermediate dirs
        parts = pattern.split("**")
        if len(parts) == 2:
            prefix, suffix = parts
            return fp.startswith(prefix) and fp.endswith(suffix)
    
    # Simple suffix match for extension patterns
    if pattern.startswith("*."):
        return fp.endswith(pattern[1:])
    
    # Prefix match for directory patterns
    if pattern.endswith("/*"):
        prefix = pattern[:-2]
        return fp.startswith(prefix + "/") or fp == prefix
    
    # Exact match
    return fp == pattern


def classify_changed_files(files: list[str]) -> list[str]:
    """Map changed files to labels based on glob rules."""
    labels = []
    for label, globs, _desc in LABEL_RULES:
        for f in files:
            for g in globs:
                if match_glob(f, g):
                    labels.append(label)
                    break
            if label in labels:
                break
    return sorted(set(labels))


def classify_size(total_lines: int) -> list[str]:
    """Map total line count to size label."""
    for label, lo, hi, _desc in SIZE_RULES:
        if lo <= total_lines < hi:
            return [label]
    return ["size:xl"]


def classify_content(pr_body: str) -> list[str]:
    """Scan PR body for content-based labels."""
    labels = []
    body_lower = pr_body.lower()
    for label, keywords, _desc in CONTENT_LABELS:
        for kw in keywords:
            if kw.lower() in body_lower:
                labels.append(label)
                break
    return labels


def suggest_reviewers(labels: list[str]) -> list[dict]:
    """Suggest reviewers based on PR labels."""
    reviewers = []
    seen = set()
    for label_trigger, role, rationale in REVIEWER_RULES:
        if label_trigger in labels and role not in seen:
            reviewers.append({"role": role, "reason": rationale})
            seen.add(role)
    return reviewers


def suggest_ci_checks(labels: list[str]) -> list[dict]:
    """Suggest CI checks based on PR labels."""
    checks = []
    seen = set()
    for label_trigger, check_name, description in CI_CHECKS:
        if label_trigger in labels and check_name not in seen:
            checks.append({"check": check_name, "description": description})
            seen.add(check_name)
    return checks


def main():
    parser = argparse.ArgumentParser(description="Auto-label PRs and suggest reviewers")
    parser.add_argument("--pr-body", default="", help="PR body text")
    parser.add_argument("--pr-body-file", help="Read PR body from file")
    parser.add_argument("--changed-files", default="", help="Comma-separated changed file paths")
    parser.add_argument("--changed-files-file", help="Read changed files from file (one per line)")
    parser.add_argument("--diff-stats", default="", help="Diff stats in '+N,-M' format")
    parser.add_argument("--format", choices=["json", "text"], default="json", help="Output format")
    parser.add_argument("--gh-action", action="store_true", help="Output in GitHub Actions format")
    args = parser.parse_args()

    # Read inputs
    pr_body = args.pr_body
    if args.pr_body_file:
        pr_body = Path(args.pr_body_file).read_text()

    changed_files = [f.strip() for f in args.changed_files.split(",") if f.strip()]
    if args.changed_files_file:
        changed_files = [l.strip() for l in Path(args.changed_files_file).read_text().splitlines() if l.strip()]

    total_lines = parse_diff_stats(args.diff_stats)

    # Classify
    file_labels = classify_changed_files(changed_files)
    size_labels = classify_size(total_lines)
    content_labels = classify_content(pr_body)
    all_labels = sorted(set(file_labels + size_labels + content_labels))

    # Suggestions
    reviewers = suggest_reviewers(all_labels)
    ci_checks = suggest_ci_checks(all_labels)

    result = {
        "labels": all_labels,
        "file_labels": file_labels,
        "size_labels": size_labels,
        "content_labels": content_labels,
        "total_lines": total_lines,
        "suggested_reviewers": reviewers,
        "suggested_ci_checks": ci_checks,
    }

    if args.format == "json":
        if args.gh_action:
            # GitHub Actions output format
            for label in all_labels:
                print(f"::add-label::{label}")
            for rev in reviewers:
                print(f"::add-reviewer::{rev['role']}")
        else:
            print(json.dumps(result, indent=2))
    else:
        print(f"Labels: {', '.join(all_labels) if all_labels else '(none)'}")
        print(f"  File-based:  {', '.join(file_labels) if file_labels else '(none)'}")
        print(f"  Size-based:  {', '.join(size_labels) if size_labels else '(none)'}")
        print(f"  Content:     {', '.join(content_labels) if content_labels else '(none)'}")
        print(f"  Total lines: {total_lines}")
        print()
        print("Suggested Reviewers:")
        for rev in reviewers:
            print(f"  - {rev['role']}: {rev['reason']}")
        if not reviewers:
            print("  (none)")
        print()
        print("Suggested CI Checks:")
        for check in ci_checks:
            print(f"  - {check['check']}: {check['description']}")
        if not ci_checks:
            print("  (none)")


if __name__ == "__main__":
    main()
