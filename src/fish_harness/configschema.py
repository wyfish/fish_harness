"""Typed configuration schema for the desktop Config page (Hermes-style)."""
from __future__ import annotations

from . import settings
from .config import DEFAULTS
from .context import resolve_context_window

GROUPS = [
    {
        "id": "model",
        "title": "Model & Context",
        "description": "Default model, provider selection and context window / compaction thresholds.",
        "fields": [
            ("model", "Default model", "Model id sent to the active provider.", "text", ""),
            ("provider", "Provider", "Provider id: mock, echo, openai or a configured provider name.",
             "text", ""),
            ("context_window", "Context window", "Model context window in tokens (catalog overrides when known).",
             "number", 128000),
            ("effective_context_window", "Effective window cap",
             "Upper bound for compaction; 0 disables the cap (useful for 1M models).", "number", 0),
            ("auto_compact_threshold", "Auto-compact threshold",
             "Compact when estimated tokens reach this fraction of the window.", "number", 0.8),
            ("compaction_min_reduction", "Min compaction reduction",
             "Below this token reduction a compaction counts as thrashing.", "number", 0.10),
            ("context_tail_ratio", "Tail budget ratio",
             "Fraction of the window kept verbatim as the recent tail.", "number", 0.25),
            ("repo_map_tokens", "Repo map tokens",
             "Token budget for the Python symbol map prompt section; 0 disables it.", "number", 400),
            ("include_git_status", "Include git status",
             "Inject a fresh git status snapshot at session start and compaction boundaries.", "bool", True),
            ("memory_refresh_on_compact", "Reload memory on compact",
             "Reload MEMORY.md/USER.md from disk when a compaction boundary rebuilds the prompt.",
             "bool", True),
        ],
    },
    {
        "id": "compaction",
        "title": "Compaction",
        "description": "Summary size limits, per-turn limits and focused compaction instructions.",
        "fields": [
            ("max_summary_chars", "Max summary chars", "Hard cap for a generated summary.", "number", 6000),
            ("max_input_chars", "Max summary input chars",
             "Transcript chars sent to the summarizer; halves once on retry.", "number", 24000),
            ("max_compactions_per_turn", "Max compactions per turn",
             "Auto-compaction attempts allowed in one turn.", "number", 1),
            ("compact_instructions", "Compact instructions",
             "Extra instructions appended to every compaction prompt (like CLAUDE.md Compact Instructions).",
             "textarea", ""),
        ],
    },
    {
        "id": "memory",
        "title": "Memory & Skills",
        "description": "Memory budgets and skill curator lifecycle.",
        "fields": [
            ("memory_budgets.memory", "Memory budget (chars)", "Budget for MEMORY.md entries.", "number", 2200),
            ("memory_budgets.user", "User budget (chars)", "Budget for USER.md entries.", "number", 1375),
            ("curator.stale_after_days", "Stale after days", "Idle days before a managed skill becomes stale.",
             "number", 14),
            ("curator.archive_after_days", "Archive after days",
             "Idle days before a managed skill is archived (recoverable).", "number", 30),
            ("curator.interval_hours", "Curator interval (hours)",
             "Minimum hours between curator runs.", "number", 168),
        ],
    },
    {
        "id": "tools",
        "title": "Tools & Safety",
        "description": "Permissions, loop limits and tool output handling.",
        "fields": [
            ("permission_mode", "Permission mode", "Default write permission policy.", "select",
             "workspace-write", ["read-only", "workspace-write", "danger-full-access"]),
            ("approval_policy", "Approval policy", "When approval is required.", "select",
             "on-request", ["on-request", "never"]),
            ("max_steps", "Max steps", "Maximum model steps in one turn.", "number", 50),
            ("max_output_chars", "Max output chars", "Hard truncation limit for tool output.", "number", 12000),
            ("spill_tool_outputs", "Spill large outputs", "Write large successful outputs to artifact files.",
             "bool", True),
            ("artifact_threshold_chars", "Artifact threshold (chars)",
             "Outputs above this size spill to an artifact file.", "number", 8000),
            ("artifact_head_chars", "Artifact head chars", "Head kept inline when an output spills.",
             "number", 1500),
        ],
    },
    {
        "id": "agent",
        "title": "Agent & Delegation",
        "description": "Subagent fan-out limits.",
        "fields": [
            ("max_spawn_depth", "Max spawn depth", "Maximum nested delegation depth.", "number", 3),
            ("max_parallel_subagents", "Max parallel subagents", "Concurrent subagent workers.", "number", 8),
        ],
    },
]

_MISSING = object()


def _default_for(key: str, fallback):
    value = settings.dotted_get(DEFAULTS, key, _MISSING)
    return fallback if value is _MISSING else value


def build_config_schema(raw_values: dict | None, effective_values: dict | None) -> dict:
    raw = raw_values or {}
    effective = effective_values or {}
    groups = []
    for group in GROUPS:
        fields = []
        for spec in group["fields"]:
            key, label, description, field_type, default = spec[:5]
            options = spec[5] if len(spec) > 5 else None
            fallback = _default_for(key, default)
            value = settings.dotted_get(effective, key, fallback)
            present = settings.dotted_get(raw, key, _MISSING) is not _MISSING
            field = {
                "key": key,
                "label": label,
                "description": description,
                "type": field_type,
                "default": fallback,
                "value": value,
                "modified": bool(present),
                "group": group["id"],
            }
            if options is not None:
                field["options"] = options
            fields.append(field)
        groups.append({"id": group["id"], "title": group["title"],
                       "description": group["description"], "fields": fields})
    resolved_window = resolve_context_window(effective)
    return {
        "groups": groups,
        "values": raw,
        "effective": {
            "context_window": resolved_window,
            "model": effective.get("model"),
            "provider": effective.get("provider"),
            "permission_mode": effective.get("permission_mode"),
            "approval_policy": effective.get("approval_policy"),
        },
    }
