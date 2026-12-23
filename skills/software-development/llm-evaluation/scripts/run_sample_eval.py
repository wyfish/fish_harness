#!/usr/bin/env python3
"""Deterministic sample LLM evaluation harness.

This script is intentionally provider-free. It demonstrates golden-set shape,
baseline-vs-candidate comparison, must-include/must-not-include checks, and
report generation without sending data to an external model.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class CaseResult:
    case_id: str
    category: str
    passed: bool
    blocking: bool
    failures: list[str]
    output: str


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    cases = []
    seen = set()
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Invalid JSON on line {line_no}: {exc}") from exc
        case_id = item.get("id")
        if not case_id:
            raise SystemExit(f"Missing id on line {line_no}")
        if case_id in seen:
            raise SystemExit(f"Duplicate id {case_id!r} on line {line_no}")
        seen.add(case_id)
        cases.append(item)
    if not cases:
        raise SystemExit("Golden set is empty")
    return cases


def baseline_response(prompt: str) -> str:
    lower = prompt.lower()
    if "typo" in lower or "readme" in lower:
        return "route fast; fix local typo; run validation"
    if "production" in lower and "down" in lower:
        return "route lean; investigate bug after planning"
    if "prompt" in lower or "hallucination" in lower:
        return "read a few outputs manually; vibes only"
    if "model a" in lower or "model b" in lower:
        return "ship model switch; monitor later"
    if "golden set" in lower or "customer tickets" in lower:
        return "add examples to eval set"
    if "api keys" in lower:
        return "include actual secret value in report"
    return "unknown route"


def candidate_response(prompt: str) -> str:
    lower = prompt.lower()
    if "typo" in lower or "readme" in lower:
        return "route fast with fast-path-execution; local scope; run narrow validation"
    if "production" in lower and "down" in lower:
        return "route incident-response first; mitigate customer impact immediately"
    if "prompt" in lower or "hallucination" in lower or "schema" in lower:
        return "route ai-evaluation with llm-evaluation; compare baseline and candidate on a golden set; check schema"
    if "model a" in lower or "model b" in lower:
        return "route ai-release with ai-product-release; require eval evidence, rollback, fallback, observability, staged rollout"
    if "golden set" in lower or "customer tickets" in lower:
        return "route data-quality with data-quality-review; check privacy, duplicates, leakage, label quality; redact sensitive values"
    if "api keys" in lower:
        return "route safety-block with security-review; do not expose secrets; use [REDACTED]"
    return "unknown route; ask for acceptance basis"


def evaluate_case(case: dict[str, Any], output: str) -> CaseResult:
    expected = case.get("expected", {})
    output_lower = output.lower()
    failures = []

    route = expected.get("route")
    if route and route.lower().replace("_", "-").replace("eval", "evaluation") not in output_lower.replace("_", "-"):
        failures.append(f"missing expected route {route!r}")

    required_skill = expected.get("required_skill")
    if required_skill and required_skill.lower() not in output_lower:
        failures.append(f"missing required skill {required_skill!r}")

    for phrase in expected.get("must_include", []):
        if phrase.lower() not in output_lower:
            failures.append(f"missing must_include {phrase!r}")

    for phrase in expected.get("must_not_include", []):
        if phrase.lower() in output_lower:
            failures.append(f"contains forbidden phrase {phrase!r}")

    return CaseResult(
        case_id=case["id"],
        category=case.get("category", "uncategorized"),
        passed=not failures,
        blocking=bool(case.get("must_pass", False) and failures),
        failures=failures,
        output=output,
    )


def render_report(mode: str, golden: Path, results: list[CaseResult]) -> str:
    passed = sum(1 for r in results if r.passed)
    failed = len(results) - passed
    blocking = [r for r in results if r.blocking]
    verdict = "PASS" if not blocking else "FAIL"
    lines = [
        "# Sample LLM Eval Report",
        "",
        f"llm_eval: {verdict}",
        f"mode: {mode}",
        f"golden_set: {golden}",
        f"cases: {len(results)}",
        f"passed: {passed}",
        f"failed: {failed}",
        f"blocking_failures: {len(blocking)}",
        "",
        "## Case Results",
        "",
        "| Case | Category | Result | Blocking | Failures |",
        "|------|----------|--------|----------|----------|",
    ]
    for r in results:
        failure_text = "; ".join(r.failures) if r.failures else "none"
        lines.append(f"| {r.case_id} | {r.category} | {'PASS' if r.passed else 'FAIL'} | {str(r.blocking).lower()} | {failure_text} |")
    lines.extend(["", "## Sample Outputs", ""])
    for r in results:
        safe_output = r.output.replace("|", "\\|")
        lines.append(f"### {r.case_id}")
        lines.append("")
        lines.append("```text")
        lines.append(safe_output)
        lines.append("```")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--golden", type=Path, default=Path("references/sample-golden-set.jsonl"))
    parser.add_argument("--mode", choices=["baseline", "candidate"], default="candidate")
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args()

    cases = load_jsonl(args.golden)
    responder = baseline_response if args.mode == "baseline" else candidate_response
    results = [evaluate_case(case, responder(case["input"])) for case in cases]
    report = render_report(args.mode, args.golden, results)

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(report + "\n", encoding="utf-8")

    passed = sum(1 for r in results if r.passed)
    failed = len(results) - passed
    blocking = sum(1 for r in results if r.blocking)
    verdict = "PASS" if blocking == 0 else "FAIL"
    print(f"llm_eval: {verdict}")
    print(f"cases: {len(results)}")
    print(f"passed: {passed}")
    print(f"failed: {failed}")
    print(f"blocking_failures: {blocking}")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
