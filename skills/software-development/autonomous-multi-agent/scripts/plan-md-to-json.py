#!/usr/bin/env python3
"""plan-md-to-json.py — Convert a structured plan.md into plan.json.

Parses the pack's conventional task-plan markdown (### T<n> headers with
objective/files/checks/tdd/done/next bullets plus a "## 依赖与并行" section)
into the plan.json schema consumed by plan_guardrail.py, pre_dispatch_validator.py,
and dependency_resolver.py.

Usage:
  python3 plan-md-to-json.py <plan.md> -o <plan.json>
  python3 plan-md-to-json.py <plan.md> --stdout
  python3 plan-md-to-json.py <plan.md> -o <plan.json> --route full --revision 3

Exit codes:
  0  success (plan.json written or printed)
  1  parse/validation failure (no partial JSON is ever written)

Schema produced (each task):
  id, objective, files[], depends_on[], parallel_eligible (bool),
  tdd_status, acceptance (from done line), done_definition

Dependency inference (in priority order):
  1. explicit "next: T<n>" / "next: T1+T2" fields
  2. "## 依赖与并行" section lines like "T4 依赖 T1+T2+T3"
  3. "depends_on:" YAML-ish line inside a task block
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


TASK_HEADING = re.compile(r"^#{3,4}\s+(T\d+)\b.*$")
DEPEND_SECTION = re.compile(r"^##\s*依赖.*并行|^##\s*Dependencies", re.IGNORECASE)
DEPEND_LINE = re.compile(
    r"^\s*[*-]?\s*(T\d+)\s*(?:依赖|depends\s+on|→|->)\s*([T\d+\s,，、]+).*$",
    re.IGNORECASE,
)
NEXT_FIELD = re.compile(r"^-\s*next\s*:\s*(.+)$", re.IGNORECASE)
KEY_FIELD = re.compile(
    r"^-\s*(type|objective|files|checks|tdd|done|acceptance|depends_on)\s*:\s*(.+)$",
    re.IGNORECASE,
)


def parse_plan(md_text: str) -> dict:
    """Parse plan.md text into a plan dict with tasks[]."""
    lines = md_text.splitlines()
    tasks: list[dict] = []
    current: dict | None = None
    in_depend_section = False
    depend_rules: dict[str, list[str]] = {}
    route = "lean"
    revision: str | None = None
    lane_id: str | None = None

    for raw in lines:
        line = raw.rstrip()
        stripped = line.strip()

        # route / lane-id / revision from YAML-ish preamble
        # (may be inside a blockquote line like "> route: full · lane-id: X")
        preamble = stripped.lstrip(">").strip()
        # blockquote combining route + lane-id on one line: "route: full · lane-id: X"
        if not current and re.match(r"^route\s*:", preamble, re.IGNORECASE) and re.search(r"[·•,，]", preamble):
            for seg in re.split(r"\s*[·•,，]\s*", preamble):
                m = re.match(r"^route\s*:\s*(\S+)", seg, re.IGNORECASE)
                if m:
                    route = m.group(1).lower()
                m = re.match(r"^lane[-_]?id\s*:\s*(\S+)", seg, re.IGNORECASE)
                if m:
                    lane_id = m.group(1)
                m = re.match(r"^revision\s*:\s*(?:v)?(\d+)", seg, re.IGNORECASE)
                if m:
                    revision = m.group(1)
            continue
        m = re.match(r"^route\s*:\s*(\S+)", preamble, re.IGNORECASE)
        if m and not current:
            route = m.group(1).lower()
            continue
        m = re.match(r"^lane[-_]?id\s*:\s*(\S+)", preamble, re.IGNORECASE)
        if m and not current:
            lane_id = m.group(1)
            continue
        m = re.match(r"^revision\s*:\s*(?:v)?(\d+)", preamble, re.IGNORECASE)
        if m and not current:
            revision = m.group(1)
            continue
        # revision inside a parenthetical in a blockquote: "（revision v6，五次评审 PASS）"
        if not current and revision is None:
            m = re.search(r"revision\s+v?(\d+)", stripped, re.IGNORECASE)
            if m and m.group(1):
                revision = m.group(1)

        # Dependencies section header
        if DEPEND_SECTION.match(stripped):
            in_depend_section = True
            continue
        if in_depend_section and stripped.startswith("## "):
            in_depend_section = False
        if in_depend_section:
            m = DEPEND_LINE.match(stripped)
            if m:
                deps = re.findall(r"T\d+", m.group(2))
                depend_rules[m.group(1)] = deps
            continue

        # Task heading
        m = TASK_HEADING.match(stripped)
        if m:
            if current:
                tasks.append(current)
            current = {
                "id": m.group(1),
                "objective": "",
                "files": [],
                "depends_on": [],
                "parallel_eligible": True,
                "tdd_status": "",
                "acceptance": "",
                "done_definition": "",
                "next": [],
            }
            continue

        if current is None:
            continue

        # next: field
        m = NEXT_FIELD.match(stripped)
        if m:
            current["next"] = re.findall(r"T\d+", m.group(1))
            continue

        # key: value fields
        m = KEY_FIELD.match(stripped)
        if m:
            key, value = m.group(1).lower(), m.group(2).strip()
            if key == "files":
                current["files"] = _split_list(value)
            elif key == "depends_on":
                current["depends_on"] = re.findall(r"T\d+", value)
            elif key in ("objective", "acceptance"):
                current[key] = value
            elif key == "done":
                current["done_definition"] = value
                if not current["acceptance"]:
                    current["acceptance"] = value
            elif key == "tdd":
                # normalize known multi-word states: "not applicable" -> not_applicable
                # strip parenthetical reasons first: "waived（web 层…）" -> "waived"
                tdd_clean = re.sub(r"[（(][^）)]*[）)]", "", value).strip().lower()
                tdd_norm = tdd_clean.replace(" ", "_")
                if tdd_norm.startswith("not_applicable"):
                    tdd_norm = "not_applicable"
                elif tdd_norm.startswith("not"):
                    tdd_norm = "not_applicable"
                current["tdd_status"] = tdd_norm
            continue

        # continuation lines (indented under a bullet) append to objective
        if (
            current["objective"]
            and not stripped.startswith("#")
            and not stripped.startswith("- ")
            and stripped
        ):
            current["objective"] += " " + stripped

    if current:
        tasks.append(current)

    if not tasks:
        raise ValueError("no task headings (### T<n>) found in plan.md")

    # Resolve dependencies — authority order:
    #   1. explicit depends_on: field inside the task block
    #   2. "## 依赖与并行" section rules (authoritative when present)
    #   3. next-fields as fallback ONLY when no section rules exist
    #      (reversed: "T1 next: T2" => T2 depends on T1)
    section_has = {tid for tid in depend_rules}
    for t in tasks:
        if not t["depends_on"] and t["id"] in section_has:
            t["depends_on"] = list(depend_rules[t["id"]])
    if not section_has:
        # no section rules at all — fall back to reversed next-field hints
        next_dependents: dict[str, list[str]] = {}
        task_ids = {task["id"] for task in tasks}
        for t in tasks:
            for nxt in t.get("next", []):
                if nxt in task_ids:
                    next_dependents.setdefault(nxt, []).append(t["id"])
        for t in tasks:
            if not t["depends_on"] and t["id"] in next_dependents:
                t["depends_on"] = list(next_dependents[t["id"]])

    # Deterministic parallel_eligible: any dependency => sequential; else parallel
    for t in tasks:
        t["parallel_eligible"] = not t["depends_on"]

    # Clean transient fields
    for t in tasks:
        t.pop("next", None)

    plan: dict = {
        "route": route,
        "tasks": tasks,
    }
    if revision:
        plan["plan_revision"] = int(revision)
    if lane_id:
        plan["lane_id"] = lane_id
    return plan


def _split_list(value: str) -> list[str]:
    """Extract file paths from a files: line.

    Prefers backtick-quoted paths (`` `path/to/file.py` ``), falling back to
    separator-splitting when no backticks exist. A trailing parenthetical note
    like ``（新增）`` after a path is dropped. `+` is never a separator.
    """
    value = value.strip()
    if not value:
        return []
    out: list[str] = []
    # strip parenthetical alternatives/notes before extracting paths:
    # "`qfq_resync.py`（或独立 `detect_adj.py`）" -> "`qfq_resync.py`"
    value = re.sub(r"[（(][^）)]*[）)]", "", value).strip()
    backticked = re.findall(r"`([^`]+)`", value)
    if backticked:
        for p in backticked:
            p = p.strip()
            if p and p not in out:
                out.append(p)
        return out
    parts = re.split(r"[\s,、，]+", value)
    for p in parts:
        p = p.strip().strip("`").strip()
        # drop parenthetical notes like （新增） or (new)
        p = re.sub(r"[（(][^）)]*[）)]$", "", p).strip()
        # keep only path-looking tokens (contain / . or *); discard prose like
        # "远程部署", "+", "验证脚本" that a files: line should not carry
        if "/" not in p and "." not in p and "*" not in p:
            continue
        if p and p not in out:
            out.append(p)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Convert structured plan.md into plan.json (pack control-plane schema)"
    )
    ap.add_argument("plan_md", help="path to plan.md")
    ap.add_argument("-o", "--output", help="output plan.json path (default: stdout)")
    ap.add_argument("--stdout", action="store_true", help="print JSON to stdout")
    ap.add_argument("--route", help="override route (default: from md or 'lean')")
    ap.add_argument("--revision", type=int, help="override plan_revision")
    ap.add_argument("--lane-id", help="override lane_id")
    args = ap.parse_args()

    md_path = Path(args.plan_md)
    if not md_path.is_file():
        print(f"ERROR: plan.md not found: {md_path}", file=sys.stderr)
        return 1

    try:
        plan = parse_plan(md_path.read_text(encoding="utf-8"))
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.route:
        plan["route"] = args.route
    if args.revision is not None:
        plan["plan_revision"] = args.revision
    if args.lane_id:
        plan["lane_id"] = args.lane_id

    text = json.dumps(plan, ensure_ascii=False, indent=2) + "\n"

    if args.output:
        out = Path(args.output)
        try:
            out.write_text(text, encoding="utf-8")
        except OSError as exc:
            print(f"ERROR: cannot write {out}: {exc}", file=sys.stderr)
            return 1
        print(f"OK: wrote {out} ({len(plan['tasks'])} tasks, route={plan['route']})")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
