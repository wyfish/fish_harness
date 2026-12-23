"""Ordered prompt sections with strict ``{{variable}}`` resolution.

Mirrors DeepSeek Harness' prompt-section assembly (unknown variables fail the
request) and Claude Code's layered project memory (AGENTS.md -> FISH.md).
"""
from __future__ import annotations

import pathlib
import re
import subprocess
from dataclasses import dataclass

_VAR = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


class PromptError(Exception):
    pass


def resolve_variables(text: str, variables: dict) -> str:
    def _replace(match):
        name = match.group(1)
        if name not in variables:
            raise PromptError(f"unknown prompt variable: {name}")
        return str(variables[name])

    return _VAR.sub(_replace, text)


@dataclass
class PromptSection:
    name: str
    content: str
    priority: int = 50
    resolve: bool = True


class PromptBuilder:
    def __init__(self):
        self._sections: list[PromptSection] = []

    def add(self, name: str, content: str, priority: int = 50,
            resolve: bool = True) -> PromptSection:
        section = PromptSection(name, content, priority, resolve)
        self._sections.append(section)
        return section

    def render(self, variables: dict) -> str:
        ordered = sorted(enumerate(self._sections), key=lambda pair: (pair[1].priority, pair[0]))
        parts = [resolve_variables(section.content, variables) if section.resolve else section.content
                 for _, section in ordered if section.content]
        return "\n\n".join(parts)


def project_instructions(root: str | pathlib.Path) -> str:
    root_path = pathlib.Path(root)
    parts = []
    for name in ("FISH.md", "AGENTS.md"):
        path = root_path / name
        if path.is_file():
            try:
                parts.append(f"# {name}\n" + path.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
    return "\n\n".join(parts)


def git_status_snapshot(root, max_chars: int = 1500) -> str:
    """Fresh git status/branch snapshot for prompt injection; empty when unavailable."""
    try:
        proc = subprocess.run(["git", "-C", str(root), "status", "--short", "--branch"],
                              capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return ""
    if proc.returncode != 0:
        return ""
    output = (proc.stdout or "").strip()
    if not output:
        return ""
    if len(output) > max_chars:
        output = output[:max_chars] + "\n...[truncated]"
    return "## git status\n```\n" + output + "\n```"


def default_sections(cwd: str = ".", model: str = "", memory_snapshot: str = "",
                     skills_index: str = "", project_instructions: str = "",
                     git_status: str = "", repo_map: str = "", goal: str = "",
                     **kwargs) -> list[PromptSection]:
    from .prompts import prompt_text
    sections = [
        PromptSection("identity", prompt_text("identity"), 10),
        PromptSection("environment", f"Working directory: {cwd}\nModel: {model}", 20),
        PromptSection("guidelines", prompt_text("guidelines"), 30),
    ]
    # Repository/user-provided content is NOT a template: resolve=False keeps
    # literal ``{{...}}`` text (docs, code samples) from failing the turn.
    if goal:
        sections.append(PromptSection("goal", goal, 15, resolve=False))
    if git_status:
        sections.append(PromptSection("git_status", git_status, 35, resolve=False))
    if repo_map:
        sections.append(PromptSection("repo_map", repo_map, 37, resolve=False))
    if memory_snapshot:
        sections.append(PromptSection("memory", memory_snapshot, 40, resolve=False))
    if skills_index:
        sections.append(PromptSection("skills", skills_index, 50, resolve=False))
    if project_instructions:
        sections.append(PromptSection("project_instructions", project_instructions, 60, resolve=False))
    return sections
