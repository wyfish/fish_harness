"""Versioned prompt template registry for core harness prompts.

The registry is the single place to bump prompt versions; every turn records
its prompt template versions and a snapshot hash (see AgentLoop
``prompt_built`` events and ``prompt_snapshots/``) so prompt changes are
auditable and reproducible.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

_VAR = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


@dataclass(frozen=True)
class PromptTemplate:
    name: str
    version: str
    text: str

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()

    def render(self, variables: dict | None = None) -> str:
        variables = variables or {}

        def _replace(match):
            key = match.group(1)
            if key not in variables:
                raise KeyError(f"unknown prompt variable: {key}")
            return str(variables[key])

        return _VAR.sub(_replace, self.text)


_SUMMARY_RULES = (
    "Rules:\n"
    "- Copy the user's requests verbatim into 'Verbatim User Requests' when they carry requirements.\n"
    "- Keep exact file paths, commands, tool names and error messages.\n"
    "- Separate verified facts (observed in tool output) from unverified hypotheses; label both explicitly.\n"
    "- Merge any existing summary; never drop facts it already contains.\n"
    "- Never invent facts that are not present in the transcript.\n"
    "- Be concise; omit filler and duplicated tool output.\n"
)

_SUMMARY_HEADINGS = (
    "Use exactly these section headings:\n"
    "## Goal\n"
    "## Constraints & Preferences\n"
    "## Decisions\n"
    "## Files & Paths\n"
    "## Commands & Results\n"
    "## Errors & Fixes\n"
    "## Open Tasks\n"
    "## Verbatim User Requests\n\n"
)

PROMPT_REGISTRY: dict[str, PromptTemplate] = {
    "identity": PromptTemplate(
        "identity", "1",
        "You are fish_harness, a careful coding agent. Work from evidence, "
        "use tools to inspect before editing, and keep changes minimal."),
    "guidelines": PromptTemplate(
        "guidelines", "1",
        "Prefer read_file/glob/grep before editing; use apply_patch or edit_file "
        "for changes; run tests to verify; ask when approval is required."),
    "summary_system": PromptTemplate(
        "summary_system", "2",
        "You compress conversation history for a coding agent. Produce a dense markdown summary "
        "of the segment so work can continue without the original messages.\n\n"
        + _SUMMARY_HEADINGS + _SUMMARY_RULES),
    "summary_system_with_instructions": PromptTemplate(
        "summary_system_with_instructions", "1",
        "You compress conversation history for a coding agent. Produce a dense markdown summary "
        "of the segment so work can continue without the original messages.\n\n"
        + _SUMMARY_HEADINGS + _SUMMARY_RULES
        + "\nAdditional instructions: {{instructions}}\n"),
    "pinned_constraints": PromptTemplate(
        "pinned_constraints", "1",
        "Preserve these pinned constraints and acceptance criteria verbatim in the summary:\n"
        "{{facts}}"),
    "subagent_result_contract": PromptTemplate(
        "subagent_result_contract", "1",
        "When done, end your reply with a fenced json block:\n"
        "```json\n{\"summary\": \"one line result\", \"files\": [\"path\"], "
        "\"decisions\": [\"decision\"], \"todos\": [\"follow-up\"], "
        "\"verification\": [\"check run\"]}\n```\n"
        "Omit empty fields; the parent receives this structured result."),
}


def get_prompt(name: str) -> PromptTemplate:
    if name not in PROMPT_REGISTRY:
        raise KeyError(f"unknown prompt template: {name}")
    return PROMPT_REGISTRY[name]


def prompt_text(name: str, variables: dict | None = None) -> str:
    return get_prompt(name).render(variables)


def prompt_versions() -> dict[str, str]:
    return {name: template.version for name, template in sorted(PROMPT_REGISTRY.items())}


def summary_system_prompt(instructions: str = "") -> str:
    if instructions:
        return prompt_text("summary_system_with_instructions", {"instructions": instructions})
    return prompt_text("summary_system")


def pinned_constraints_block(facts: list[str]) -> str:
    if not facts:
        return ""
    lines = "\n".join(f"- {fact}" for fact in facts)
    return prompt_text("pinned_constraints", {"facts": lines})
