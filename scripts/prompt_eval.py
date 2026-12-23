"""Deterministic prompt governance evaluation.

Verifies prompt registry versions, required summary prompt headings/rules,
pinned-constraint guidance, section ordering and cache-stable rendering.
Exit 0 only when all checks pass.
"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fish_harness.prompt import PromptBuilder, default_sections  # noqa: E402
from fish_harness.prompts import (pinned_constraints_block, prompt_text,  # noqa: E402
                                   prompt_versions, summary_system_prompt)


def run_prompt_eval() -> dict:
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    versions = prompt_versions()
    for name in ("identity", "guidelines", "summary_system", "summary_system_with_instructions",
                 "pinned_constraints", "subagent_result_contract"):
        check(f"version.{name}", bool(versions.get(name)), str(versions.get(name)))
    check("identity.contains_harness", "fish_harness" in prompt_text("identity"))
    check("guidelines.mentions_tools", "read_file" in prompt_text("guidelines"))
    summary = summary_system_prompt()
    headings = ("## Goal", "## Constraints & Preferences", "## Decisions", "## Files & Paths",
                "## Commands & Results", "## Errors & Fixes", "## Open Tasks",
                "## Verbatim User Requests")
    for heading in headings:
        check(f"summary.heading.{heading}", heading in summary)
    check("summary.merge_rule", "never drop facts" in summary)
    check("summary.no_invention_rule", "Never invent facts" in summary)
    with_instructions = summary_system_prompt("focus on API compatibility")
    check("summary.instructions_injected", "Additional instructions: focus on API compatibility"
          in with_instructions)
    pinned = pinned_constraints_block(["必须保留 API 兼容", "Acceptance: all tests must pass"])
    check("pinned.contains_facts", "必须保留 API 兼容" in pinned and "Acceptance" in pinned)
    contract = prompt_text("subagent_result_contract")
    check("subagent.contract_json", "```json" in contract and "verification" in contract)
    sections = default_sections(cwd="/tmp/project", model="test-model",
                                memory_snapshot="mem", skills_index="skills",
                                project_instructions="AGENTS instructions",
                                git_status="## git status", repo_map="repo map")
    names = [section.name for section in sections]
    check("sections.identity_first", names[0] == "identity", ",".join(names))
    check("sections.environment_second", names[1] == "environment")
    check("sections.include_memory_and_project",
          "memory" in names and "project_instructions" in names)
    priorities = [section.priority for section in sorted(sections, key=lambda s: s.priority)]
    check("sections.priorities_sorted", priorities == sorted(priorities))
    builder = PromptBuilder()
    for section in sections:
        builder.add(section.name, section.content, section.priority)
    first = builder.render({"cwd": "/tmp/project", "model": "test-model"})
    second = builder.render({"cwd": "/tmp/project", "model": "test-model"})
    check("render.cache_stable", first == second)
    check("render.uses_variables", "/tmp/project" in first and "test-model" in first)
    return {"passed": all(item["ok"] for item in checks), "checks": checks}


def main() -> int:
    result = run_prompt_eval()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
