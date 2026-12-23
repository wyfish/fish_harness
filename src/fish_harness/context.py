"""Staged context engine: head/tail protection, tool pruning and rolling summaries.

Borrows from Hermes' context compressor and Claude Code compaction:

* keep the current request and recent tail within a token budget;
* prune old tool outputs into deterministic stubs before summarizing;
* summarize the middle with a structured, rolling prompt that preserves the
  previous summary, verbatim user requests, file paths and tool usage;
* fall back to a deterministic digest when the model is unavailable;
* never split a ``tool_call``/``tool_result`` pair across the boundary.

The legacy all-at-once compaction in :mod:`compaction` stays available for
callers that do not opt into ``context_engine="staged"``.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace

from .compaction import estimate_tokens
from .context_ledger import ensure_anchors, extract_anchors
from .context_summary import sanitize_summary, validate_summary_structure
from .types import Message

SUMMARY_PREFIX = "[compaction summary]"

_PATH_SLASH_RE = re.compile(r"(?<![\w/.:-])(?:~?/)?(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+(?:\.[A-Za-z0-9]{1,8})?")
_FILE_EXT_RE = re.compile(r"(?<![\w/.-])[A-Za-z0-9_-]+\.(?:py|md|json|toml|ya?ml|swift|sh|txt|ts|tsx|js|sql|cfg|ini)")


DEFAULT_MODEL_WINDOWS = {
    "gpt-4o": 128000,
    "gpt-4.1": 1047576,
    "o3": 200000,
    "o4-mini": 200000,
    "claude-sonnet": 200000,
    "claude-opus": 200000,
    "claude-haiku": 200000,
    "gemini-2.5-pro": 1048576,
    "gemini-2.5-flash": 1048576,
    "deepseek-chat": 128000,
    "deepseek-reasoner": 128000,
}


def resolve_context_window(config: dict | None = None, model: str | None = None) -> int:
    """Resolve the effective context window: catalog -> config -> cap.

    Priority: known model catalog entry (exact, else longest substring key),
    overridden by ``model_context_windows``; falls back to ``context_window``.
    ``effective_context_window`` (> 0) caps the result so 1M-window models can
    still compact early.
    """
    cfg = config or {}
    model_name = str(model or cfg.get("model") or cfg.get("default_model") or "")
    table = dict(DEFAULT_MODEL_WINDOWS)
    for key, value in (cfg.get("model_context_windows") or {}).items():
        try:
            table[str(key)] = int(value)
        except (TypeError, ValueError):
            continue
    chosen = 0
    if model_name:
        if model_name in table:
            chosen = int(table[model_name])
        else:
            matches = [key for key in table if key and key in model_name]
            if matches:
                chosen = int(table[max(matches, key=len)])
    if not chosen:
        try:
            chosen = int(cfg.get("context_window") or 0)
        except (TypeError, ValueError):
            chosen = 0
    try:
        cap = int(cfg.get("effective_context_window") or 0)
    except (TypeError, ValueError):
        cap = 0
    if cap > 0:
        chosen = min(chosen, cap) if chosen > 0 else cap
    return chosen or 128000


def resolve_route_policy(config: dict | None, provider: str = "", model: str = "") -> dict:
    """Resolve per-provider/model compaction policy (headroom, output reserve, retain)."""
    cfg = config or {}
    chosen = {}
    for item in cfg.get("route_policies") or []:
        if not isinstance(item, dict):
            continue
        if str(item.get("provider") or "") == str(provider or "") and \
                str(item.get("model") or "") == str(model or ""):
            chosen = dict(item)
            break
    merged = dict(cfg)
    merged.update(chosen)
    if cfg.get("use_model_catalog"):
        from .model_catalog import resolve_model_limits
        window = int(resolve_model_limits(provider, model,
                                          override_window=cfg.get("context_window_override"),
                                          default_window=merged.get("context_window") or 128000)
                     .get("context_window") or 128000)
    else:
        window = int(merged.get("context_window") or chosen.get("context_window") or 128000)
    output_reserve = int(merged.get("output_reserve_tokens") or 0)
    headroom = int(merged.get("headroom_tokens") or 0)
    try:
        threshold_ratio = float(merged.get("threshold_ratio",
                                           merged.get("auto_compact_threshold", 0.8)))
    except (TypeError, ValueError):
        threshold_ratio = 0.8
    try:
        retain_ratio = float(merged.get("retain_ratio", merged.get("context_tail_ratio", 0.25)))
    except (TypeError, ValueError):
        retain_ratio = 0.25
    retain_tokens = chosen.get("retain_tokens")
    if retain_tokens is None:
        retain_tokens = int(max(0, window - output_reserve) * retain_ratio)
    else:
        retain_tokens = int(retain_tokens)
    return {"provider": str(provider or ""), "model": str(model or ""),
            "context_window": window, "output_reserve_tokens": output_reserve,
            "headroom_tokens": headroom, "threshold_ratio": threshold_ratio,
            "retain_ratio": retain_ratio, "retain_tokens": retain_tokens,
            "summary_provider": str(chosen.get("summarization_provider")
                                    or chosen.get("summary_provider") or ""),
            "summary_model": str(chosen.get("summarization_model")
                                 or chosen.get("summary_model") or "")}


def resolve_threshold_tokens(policy: dict | None, window: int | None = None,
                             output_reserve: int | None = None) -> int:
    policy = policy or {}
    window = int(window if window is not None else policy.get("context_window") or 128000)
    output = int(output_reserve if output_reserve is not None
                 else policy.get("output_reserve_tokens") or 0)
    headroom = int(policy.get("headroom_tokens") or 0)
    try:
        ratio = float(policy.get("threshold_ratio", policy.get("threshold", 0.8)))
    except (TypeError, ValueError):
        ratio = 0.8
    raw = window * ratio
    if headroom or output:
        return max(32, int(min(raw, window - output - headroom)))
    return int(raw)


def resolve_compaction_budget(config: dict | None, provider: str = "", model: str = "") -> dict:
    """Single source of truth for window/threshold/tail budget.

    Used by auto-compaction, manual compaction, post-tool pruning, warnings and
    the staged compactor so every decision shares the same numbers.
    """
    route = resolve_route_policy(config, provider, model)
    window = int(route.get("context_window") or 128000)
    output_reserve = int(route.get("output_reserve_tokens") or 0)
    threshold_tokens = resolve_threshold_tokens(route, window, output_reserve)
    try:
        threshold_ratio = float(route.get("threshold_ratio") or 0.8)
    except (TypeError, ValueError):
        threshold_ratio = 0.8
    retain_tokens = int(route.get("retain_tokens") or 0)
    if retain_tokens <= 0:
        retain_tokens = max(64, int(max(0, window - output_reserve) * float(route.get("retain_ratio") or 0.25)))
    return {
        "provider": str(provider or ""),
        "model": str(model or ""),
        "context_window": window,
        "output_reserve_tokens": output_reserve,
        "headroom_tokens": int(route.get("headroom_tokens") or 0),
        "threshold_ratio": threshold_ratio,
        "threshold_tokens": int(threshold_tokens),
        "retain_tokens": int(retain_tokens),
        "summary_provider": str(route.get("summary_provider") or ""),
        "summary_model": str(route.get("summary_model") or ""),
    }


@dataclass
class ContextPolicy:
    context_window: int = 128000
    threshold: float = 0.8
    tail_budget_ratio: float = 0.25
    min_tail_messages: int = 2
    prune_tool_min_chars: int = 400
    prune_keep_recent_tools: int = 2
    max_summary_chars: int = 6000
    max_input_chars: int = 24000
    max_compactions_per_turn: int = 1
    min_reduction: float = 0.10
    typed_summary_input: bool = False
    protect_skill_outputs: bool = True
    post_tool_prune_threshold: float = 0.75
    summary_timeout_seconds: float = 0.0
    idle_compaction_seconds: float = 0.0
    prune_head_chars: int = 0
    prune_tail_chars: int = 0
    cache_stable_prefix: int = 0
    summary_schema_required: bool = False
    summary_required_sections: list = None
    summary_anchor_index: bool = True

    @classmethod
    def from_config(cls, config: dict | None) -> "ContextPolicy":
        config = config or {}
        policy = cls()
        policy.context_window = resolve_context_window(config)
        for key, attr in (("compaction_min_reduction", "min_reduction"),):
            if config.get(key) is not None:
                try:
                    setattr(policy, attr, float(config[key]))
                except (TypeError, ValueError):
                    pass
        if config.get("auto_compact_threshold") is not None:
            try:
                policy.threshold = float(config["auto_compact_threshold"])
            except (TypeError, ValueError):
                pass
        for key, attr in (("context_tail_ratio", "tail_budget_ratio"),
                          ("prune_tool_min_chars", "prune_tool_min_chars"),
                          ("prune_keep_recent_tools", "prune_keep_recent_tools"),
                          ("max_summary_chars", "max_summary_chars"),
                          ("max_input_chars", "max_input_chars"),
                          ("prune_head_chars", "prune_head_chars"),
                          ("prune_tail_chars", "prune_tail_chars"),
                          ("cache_stable_prefix", "cache_stable_prefix"),
                          ("max_compactions_per_turn", "max_compactions_per_turn")):
            if config.get(key) is not None:
                try:
                    value = config[key]
                    setattr(policy, attr, int(value) if attr != "tail_budget_ratio" else float(value))
                except (TypeError, ValueError):
                    pass
        if config.get("min_tail_messages") is not None:
            try:
                policy.min_tail_messages = int(config["min_tail_messages"])
            except (TypeError, ValueError):
                pass
        for key, attr in (("typed_summary_input", "typed_summary_input"),
                          ("summary_schema_required", "summary_schema_required"),
                          ("summary_anchor_index", "summary_anchor_index"),
                          ("protect_skill_outputs", "protect_skill_outputs")):
            if config.get(key) is not None:
                value = config[key]
                if isinstance(value, str):
                    value = value.strip().lower() in ("1", "true", "yes", "on")
                setattr(policy, attr, bool(value))
        required_sections = config.get("summary_required_sections")
        if isinstance(required_sections, (list, tuple)):
            policy.summary_required_sections = [str(item) for item in required_sections]
        elif isinstance(required_sections, str) and required_sections.strip():
            policy.summary_required_sections = [item.strip() for item in required_sections.split(",") if item.strip()]
        else:
            policy.summary_required_sections = []
        for key, attr in (("post_tool_prune_threshold", "post_tool_prune_threshold"),
                          ("summary_timeout_seconds", "summary_timeout_seconds"),
                          ("idle_compaction_seconds", "idle_compaction_seconds")):
            if config.get(key) is not None:
                try:
                    setattr(policy, attr, float(config[key]))
                except (TypeError, ValueError):
                    pass
        return policy

    def tail_budget_tokens(self) -> int:
        return max(64, int(self.context_window * self.tail_budget_ratio))

    def to_dict(self) -> dict:
        return {
            "context_window": self.context_window,
            "threshold": self.threshold,
            "tail_budget_ratio": self.tail_budget_ratio,
            "tail_budget_tokens": self.tail_budget_tokens(),
            "min_tail_messages": self.min_tail_messages,
            "prune_tool_min_chars": self.prune_tool_min_chars,
            "prune_keep_recent_tools": self.prune_keep_recent_tools,
            "max_summary_chars": self.max_summary_chars,
            "max_input_chars": self.max_input_chars,
            "max_compactions_per_turn": self.max_compactions_per_turn,
            "min_reduction": self.min_reduction,
            "typed_summary_input": self.typed_summary_input,
            "protect_skill_outputs": self.protect_skill_outputs,
            "post_tool_prune_threshold": self.post_tool_prune_threshold,
            "summary_timeout_seconds": self.summary_timeout_seconds,
            "idle_compaction_seconds": self.idle_compaction_seconds,
            "prune_head_chars": self.prune_head_chars,
            "prune_tail_chars": self.prune_tail_chars,
            "cache_stable_prefix": self.cache_stable_prefix,
            "summary_schema_required": self.summary_schema_required,
            "summary_required_sections": list(self.summary_required_sections or []),
            "summary_anchor_index": self.summary_anchor_index,
        }


def is_summary_message(message: Message) -> bool:
    return (getattr(message, "role", "") == "user"
            and str(getattr(message, "content", "")).startswith(SUMMARY_PREFIX))


def strip_summary(content: str) -> str:
    if content.startswith(SUMMARY_PREFIX):
        return content[len(SUMMARY_PREFIX):].lstrip("\n")
    return content


@dataclass
class CompactionOutcome:
    summary: str = ""
    tail: list = None
    summarized_messages: int = 0
    pruned_tool_results: int = 0
    tokens_before: int = 0
    tokens_after: int = 0
    boundary: bool = False
    merged_previous: bool = False
    forgotten_seqs: list = None
    summary_attempts: list = None
    summary_route: str = ""
    summary_fallback: bool = False
    summary_fallback_reason: str = ""
    deterministic_fallback: bool = False
    typed_input: bool = False
    archived_tool_outputs: list = None
    summary_truncated: bool = False
    summary_finish_reason: str = ""
    ledger_verified: int = 0
    tools_sent: bool = False
    cache_alignment: bool = False
    summary_schema_ok: bool = True
    summary_sanitized: bool = False
    cancelled: bool = False
    anchor_total: int = 0
    anchors_retained: int = 0

    def __post_init__(self):
        if self.tail is None:
            self.tail = []
        if self.forgotten_seqs is None:
            self.forgotten_seqs = []
        if self.summary_attempts is None:
            self.summary_attempts = []
        if self.archived_tool_outputs is None:
            self.archived_tool_outputs = []


@dataclass
class SummaryOutcome:
    summary: str = ""
    attempts: list = None
    route: str = ""
    fallback_used: bool = False
    fallback_reason: str = ""
    deterministic: bool = False
    truncated: bool = False
    finish_reason: str = ""
    tools_sent: bool = False
    cache_alignment: bool = False
    schema_ok: bool = True
    sanitized: bool = False
    cancelled: bool = False

    def __post_init__(self):
        if self.attempts is None:
            self.attempts = []


def _cost(message: Message) -> int:
    return estimate_tokens([message])


def split_tail(messages, budget_tokens: int, min_messages: int = 2):
    """Split ``messages`` into (older, tail) with ``tail`` ending at the newest message.

    The newest message (normally the current user request) is always retained.
    A tool result at the start of the tail pulls its originating assistant
    message in with it so the model never sees an orphan tool message.
    """
    messages = list(messages)
    if not messages:
        return [], []
    selected: list[Message] = []
    used = 0
    index = len(messages) - 1
    while index >= 0:
        message = messages[index]
        if is_summary_message(message):
            break
        cost = _cost(message)
        if selected and len(selected) >= max(1, min_messages) and used + cost > budget_tokens:
            break
        selected.insert(0, message)
        used += cost
        index -= 1
    while selected and selected[0].role == "tool" and index >= 0:
        previous = messages[index]
        if is_summary_message(previous):
            break
        selected.insert(0, previous)
        index -= 1
    older = messages[: len(messages) - len(selected)]
    return older, selected


_PRUNED_STUB_RE = re.compile(r"^\[pruned [^\]]+ output:")


def _already_pruned(content: str) -> bool:
    text = str(content or "")
    return bool(_PRUNED_STUB_RE.match(text)) or "output demoted at compaction" in text


def prune_tool_outputs_with_meta(messages, min_chars: int = 400, keep_recent: int = 2, *,
                                 archive=None, session_id: str = "",
                                 protect_skills: bool = True,
                                 head_chars: int = 0, tail_chars: int = 0,
                                 cache_stable_prefix: int = 0):
    """Replace older long tool outputs with deterministic stubs.

    The most recent ``keep_recent`` tool messages and ``skill_view`` bodies stay
    intact (skill safety).  Pruned stubs carry a recovery pointer to the raw
    append-only session events (via ``session_search``) and, when supplied, an
    optional ``archive(message)`` callback reference.  Returns ``(out, count,
    archived)``; inputs are not mutated.
    """
    messages = list(messages)
    tool_positions = [i for i, m in enumerate(messages) if m.role == "tool"]
    protected = set(tool_positions[-keep_recent:]) if keep_recent > 0 else set()
    if cache_stable_prefix and cache_stable_prefix > 0:
        protected.update(i for i in range(min(len(messages), int(cache_stable_prefix))))
    if protect_skills:
        protected.update(i for i, m in enumerate(messages)
                         if m.role == "tool" and (m.name or "") == "skill_view")
    out: list[Message] = []
    pruned = 0
    archived: list[dict] = []
    for i, message in enumerate(messages):
        if (message.role == "tool" and i not in protected
                and not _already_pruned(message.content)
                and len(message.content) >= max(1, int(min_chars))):
            name = message.name or "tool"
            head_len = int(head_chars) if int(head_chars or 0) > 0 else 160
            tail_len = max(0, int(tail_chars or 0))
            head = message.content[:max(1, head_len)].strip().replace("\n", " ")
            tail = (message.content[-tail_len:].strip().replace("\n", " ")
                    if tail_len > 0 else "")
            stub = f"[pruned {name} output: {len(message.content)} chars; head: {head}]"
            saved = re.search(r"\[output saved to ([^\s]+)", message.content)
            meta: dict = {"seq": getattr(message, "seq", None), "name": name,
                          "chars": len(message.content)}
            ref = ""
            if archive is not None:
                try:
                    ref_value = archive(message)
                    if isinstance(ref_value, dict):
                        ref = str(ref_value.get("ref") or ref_value.get("path") or "")
                        meta.update(ref_value)
                    elif ref_value:
                        ref = str(ref_value)
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    ref = ""
            details = []
            if saved:
                details.append(f"saved: {saved.group(1)}")
                meta["saved"] = saved.group(1)
            if ref:
                details.append(f"archive: {ref}")
                meta["ref"] = ref
            if session_id:
                details.append(
                    f"recover with session_search(session_id='{session_id}', "
                    f"role_filter='tool', detail='full')")
            middle = "; middle pruned" if tail_len > 0 else ""
            tail_text = f"; tail: {tail}" if tail_len > 0 else ""
            if details:
                stub = (f"[pruned {name} output: {len(message.content)} chars; "
                        + "; ".join(details) + middle + f"; head: {head}" + tail_text + "]")
            elif tail_len > 0:
                stub = (f"[pruned {name} output: {len(message.content)} chars; "
                        f"head: {head}" + middle + tail_text + "]")
            if meta.get("seq") is not None or ref:
                archived.append(meta)
            out.append(replace(message, content=stub))
            pruned += 1
        else:
            out.append(message)
    return out, pruned, archived


def prune_tool_outputs(messages, min_chars: int = 400, keep_recent: int = 2, *,
                       archive=None, session_id: str = "",
                       protect_skills: bool = True, head_chars: int = 0,
                       tail_chars: int = 0, cache_stable_prefix: int = 0):
    """Backward-compatible ``(out, count)`` wrapper around the metadata variant."""
    out, pruned, _ = prune_tool_outputs_with_meta(
        messages, min_chars=min_chars, keep_recent=keep_recent, archive=archive,
        session_id=session_id, protect_skills=protect_skills,
        head_chars=head_chars, tail_chars=tail_chars,
        cache_stable_prefix=cache_stable_prefix)
    return out, pruned


def collect_verbatim_user_requests(messages, limit: int = 8, per_item_chars: int = 400) -> list[str]:
    seen: list[str] = []
    for message in messages:
        if message.role != "user" or is_summary_message(message):
            continue
        text = (message.content or "").strip()
        if not text:
            continue
        text = text[:per_item_chars]
        if text not in seen:
            seen.append(text)
    if limit > 0:
        seen = seen[-limit:]
    return seen


def collect_paths(messages, limit: int = 30) -> list[str]:
    found: list[str] = []
    for message in messages:
        chunks = [message.content or ""]
        for call in message.tool_calls:
            try:
                chunks.append(json.dumps(call.arguments, ensure_ascii=False))
            except (TypeError, ValueError):
                pass
        for chunk in chunks:
            for match in _PATH_SLASH_RE.findall(chunk):
                if "://" in match or match.startswith("/proc"):
                    continue
                if match not in found:
                    found.append(match)
            for match in _FILE_EXT_RE.findall(chunk):
                if match not in found:
                    found.append(match)
    return found[:limit]


def collect_tool_names(messages) -> list[str]:
    names: list[str] = []
    for message in messages:
        for call in message.tool_calls:
            if call.name and call.name not in names:
                names.append(call.name)
        if message.role == "tool" and message.name and message.name not in names:
            names.append(message.name)
    return names


def _render_tool_calls(message: Message) -> str:
    parts = []
    for call in message.tool_calls:
        try:
            args = json.dumps(call.arguments, ensure_ascii=False)
        except (TypeError, ValueError):
            args = str(call.arguments)
        parts.append(f"{call.name}({args})")
    return ", ".join(parts)


def collect_skill_names(messages) -> list[str]:
    """Return skills whose ``skill_view`` output is being compacted away."""
    names: list[str] = []
    for message in messages:
        for call in getattr(message, "tool_calls", []) or []:
            if call.name != "skill_view":
                continue
            args = call.arguments if isinstance(call.arguments, dict) else {}
            name = str(args.get("name") or "").strip()
            if name and name not in names:
                names.append(name)
    return names


def skill_safety_marker(skill_names) -> str:
    names = [n for n in (skill_names or []) if n]
    if not names:
        return ""
    joined = ", ".join(names)
    return ("Skill Safety Rule: the full bodies of these previously loaded skills were "
            f"compacted away: {joined}. Call skill_view(name=<skill>) again before relying "
            "on their instructions.")


def _summary_system_prompt(instructions: str = "") -> str:
    from .prompts import summary_system_prompt
    return summary_system_prompt(instructions)


def _summary_instruction(older, instructions: str = "", current_request: str = "",
                         contract_text: str = "") -> str:
    """Shared anchor/instruction block used by legacy and typed prompts."""
    existing_summary = ""
    body: list[Message] = []
    for message in older:
        if is_summary_message(message):
            existing_summary = strip_summary(message.content).strip()
            continue
        body.append(message)
    parts: list[str] = []
    if existing_summary:
        parts.append("Existing summary to merge (do not lose facts):\n" + existing_summary)
    if contract_text:
        parts.append("Conversation segment to compress:\n" + contract_text)
    requests = collect_verbatim_user_requests(older)
    if requests:
        parts.append("Verbatim user requests (preserve exactly):\n" + "\n".join(f"- {item}" for item in requests))
    paths = collect_paths(older)
    tools = collect_tool_names(older)
    anchors: list[str] = []
    if paths:
        anchors.append("Files/paths mentioned: " + ", ".join(paths))
    if tools:
        anchors.append("Tools used: " + ", ".join(tools))
    if anchors:
        parts.append("Anchors:\n" + "\n".join(anchors))
    if current_request:
        parts.append("Current request (kept verbatim in tail):\n" + current_request)
    if instructions:
        parts.append("Additional instructions: " + instructions)
    marker = skill_safety_marker(collect_skill_names(older))
    if marker:
        parts.append(marker)
    return "\n\n".join(parts)


def build_summary_messages(older, instructions: str = "", max_input_chars: int = 24000,
                           current_request: str = "") -> list[dict]:
    existing_summary = ""
    body: list[Message] = []
    for message in older:
        if is_summary_message(message):
            existing_summary = strip_summary(message.content).strip()
            continue
        body.append(message)

    from .prompts import summary_system_prompt
    system = summary_system_prompt(instructions)

    lines: list[str] = []
    for message in body:
        if message.role == "assistant" and message.tool_calls:
            calls = _render_tool_calls(message)
            lines.append(f"assistant -> {calls} {message.content}".strip())
        elif message.role == "tool":
            lines.append(f"tool[{message.name or 'tool'}]: {message.content}")
        else:
            lines.append(f"{message.role}: {message.content}")
    transcript = "\n".join(lines)
    if len(transcript) > max_input_chars:
        transcript = transcript[:max_input_chars] + "\n[transcript truncated]"

    parts: list[str] = []
    if existing_summary:
        parts.append("Existing summary to merge (do not lose facts):\n" + existing_summary)
    parts.append("Conversation segment to compress:\n" + transcript)
    requests = collect_verbatim_user_requests(older)
    if requests:
        parts.append("Verbatim user requests (preserve exactly):\n" + "\n".join(f"- {item}" for item in requests))
    paths = collect_paths(older)
    tools = collect_tool_names(older)
    anchors: list[str] = []
    if paths:
        anchors.append("Files/paths mentioned: " + ", ".join(paths))
    if tools:
        anchors.append("Tools used: " + ", ".join(tools))
    if anchors:
        parts.append("Anchors:\n" + "\n".join(anchors))
    if current_request:
        parts.append("Current request (kept verbatim in tail):\n" + current_request)
    if instructions:
        parts.append("Additional instructions: " + instructions)
    return [{"role": "system", "content": system}, {"role": "user", "content": "\n\n".join(parts)}]


def _typed_messages(older) -> list[dict]:
    """Convert older history to real role-typed messages with tool pairing repair."""
    body: list[Message] = [m for m in older if not is_summary_message(m)]
    by_call: dict[str, tuple[int, Message]] = {}
    for index, message in enumerate(body):
        if message.role == "tool" and message.tool_call_id:
            by_call.setdefault(message.tool_call_id, (index, message))
    consumed: set[int] = set()
    out: list[dict] = []
    for index, message in enumerate(body):
        if index in consumed:
            continue
        if message.role == "assistant" and message.tool_calls:
            row: dict = {"role": "assistant", "content": message.content or ""}
            row["tool_calls"] = [
                {"id": call.id, "type": "function",
                 "function": {"name": call.name,
                              "arguments": json.dumps(call.arguments, ensure_ascii=False)}}
                for call in message.tool_calls]
            out.append(row)
            for call in message.tool_calls:
                found = by_call.get(call.id)
                if found is not None:
                    consumed.add(found[0])
                    content = found[1].content or ""
                else:
                    content = "[tool result omitted during compaction]"
                out.append({"role": "tool", "tool_call_id": call.id,
                            "name": call.name, "content": content})
        elif message.role == "tool":
            # Orphan tool output without an originating call: drop rather than
            # promote it to a user/assistant role.
            continue
        elif message.role in ("user", "assistant", "system"):
            out.append({"role": message.role, "content": message.content or ""})
    return out


def _shrink_typed_messages(messages: list[dict], max_input_chars: int) -> tuple[list[dict], bool]:
    """Drop oldest transcript rows, then trim contents, to fit the input budget.

    Drops are grouped so an ``assistant(tool_calls)`` row and every ``tool``
    row answering it are dropped together; the transcript must never begin
    with an orphan ``tool`` row (providers reject that sequence).
    """
    if max_input_chars <= 0:
        return messages, False
    def size(rows):
        return sum(len(json.dumps(row, ensure_ascii=False)) for row in rows)
    units: list[list[dict]] = []
    for row in messages:
        copy = dict(row)
        if row.get("role") == "assistant" and row.get("tool_calls"):
            units.append([copy])
        elif row.get("role") == "tool":
            if units and units[-1][0].get("role") == "assistant" and units[-1][0].get("tool_calls"):
                units[-1].append(copy)
            else:
                units.append([copy])  # orphan tool rows are dropped below
        else:
            units.append([copy])
    # Drop orphan-only leading units (defensive; _typed_messages shouldn't emit them).
    while units and units[0][0].get("role") == "tool":
        units.pop(0)
    truncated = False
    while len(units) > 1 and size([r for unit in units for r in unit]) > max_input_chars:
        units.pop(0)
        truncated = True
    rows = [r for unit in units for r in unit]
    if size(rows) > max_input_chars:
        excess = size(rows) - max_input_chars
        for row in rows:
            text = str(row.get("content") or "")
            if excess <= 0 or not text:
                continue
            cut = min(len(text), max(32, excess))
            row["content"] = text[:-cut]
            excess -= cut
            truncated = True
    return rows, truncated


def build_typed_summary_messages(older, instructions: str = "", max_input_chars: int = 24000,
                                 current_request: str = "") -> list[dict]:
    """Role-typed summarizer input (Hermes-style anti-forgery transcript).

    Tool output stays in ``role=tool``; only genuine user turns are ``role=user``.
    The first user message carries the same anchors/instructions as the legacy
    builder so existing callers and tests can inspect ``messages[1]``.
    """
    body = [m for m in older if not is_summary_message(m)]
    transcript = _typed_messages(body)
    budget = max(200, int(max_input_chars or 0))
    transcript, truncated = _shrink_typed_messages(transcript, budget)
    instruction = _summary_instruction(older, instructions=instructions,
                                       current_request=current_request)
    if truncated:
        instruction += "\n\n[transcript truncated]"
    messages = [
        {"role": "system", "content": _summary_system_prompt(instructions)},
        {"role": "user", "content": instruction},
        *transcript,
        {"role": "user", "content": "Produce the structured compaction summary now."},
    ]
    return messages


def build_cache_aligned_summary_messages(older, system_prompt: str, instructions: str = "",
                                         max_input_chars: int = 24000,
                                         current_request: str = "") -> list[dict]:
    """Replay the conversation's own system prompt + typed history, then append
    the checkpoint compaction instruction as the final user message (KV-cache aligned)."""
    body = [m for m in older if not is_summary_message(m)]
    transcript = _typed_messages(body)
    transcript, truncated = _shrink_typed_messages(transcript, max(200, int(max_input_chars or 0)))
    instruction = (
        "You are performing a CONTEXT CHECKPOINT COMPACTION. Create a handoff summary for "
        "another LLM that will resume the task.\n"
        "Include: Current progress and key decisions; Important context, constraints, or "
        "user preferences; What remains to be done; Critical data, examples, or references.\n"
        "Use these section headings when useful: Goal, Constraints & Preferences, Decisions, "
        "Files & Paths, Commands & Results, Errors & Fixes, Open Tasks, Verbatim User Requests.\n"
        "Output only the checkpoint text; do not call any tool. Merge an earlier "
        "<compacted-summary> if present.\n\n"
        + _summary_instruction(older, instructions=instructions,
                               current_request=current_request))
    if truncated:
        instruction += "\n\n[transcript truncated]"
    return [{"role": "system", "content": system_prompt}, *transcript,
            {"role": "user", "content": instruction}]


def _deterministic_digest(older, instructions: str = "", current_request: str = "") -> str:
    lines = ["Summary of earlier conversation (deterministic fallback):"]
    if current_request:
        lines.append("Current request (kept verbatim in tail):\n" + current_request[:300])
    tools = collect_tool_names(older)
    if tools:
        lines.append("Tools: " + ", ".join(tools))
    paths = collect_paths(older)
    if paths:
        lines.append("Files: " + ", ".join(paths[:20]))
    saved_paths: list[str] = []
    for message in older:
        for pattern in (r"\[output saved to ([^\s\]]+)", r"saved: ([^\s;\]]+)"):
            for match in re.finditer(pattern, message.content or ""):
                if match.group(1) not in saved_paths:
                    saved_paths.append(match.group(1))
    if saved_paths:
        lines.append("Artifacts: " + ", ".join(saved_paths[:20]))
    requests = collect_verbatim_user_requests(older, limit=4, per_item_chars=120)
    if requests:
        lines.append("User requests:")
        lines.extend(f"- {item}" for item in requests)
    rendered: list[str] = []
    for message in older[-6:]:
        if is_summary_message(message):
            rendered.append("earlier summary: " + strip_summary(message.content).strip()[:200])
        elif message.role == "assistant" and message.tool_calls:
            rendered.append(f"assistant -> {render_tool_calls_short(message)} {message.content[:120]}".strip())
        elif message.role == "tool":
            rendered.append(f"tool[{message.name or 'tool'}]: {message.content[:160]}")
        else:
            rendered.append(f"{message.role}: {message.content[:160]}")
    tail = "\n".join(rendered)[-350:]
    if tail:
        lines.append("Recent context:\n" + tail)
    if instructions:
        lines.append(f"[{instructions}]")
    return "\n".join(lines)


def render_tool_calls_short(message: Message) -> str:
    return _render_tool_calls(message)[:200]


def _cap_summary(summary: str, max_chars: int, instructions: str = "") -> str:
    if max_chars <= 0 or len(summary) <= max_chars:
        return summary
    suffix = f"\n[{instructions}]" if instructions else ""
    body = summary
    if suffix and body.endswith(suffix):
        body = body[:-len(suffix)]
    elif suffix and f"[{instructions}]" in body:
        body = body.replace(f"\n[{instructions}]", "").replace(f"[{instructions}]", "")
    marker = "\n[summary truncated]"
    budget = max_chars - len(marker) - len(suffix)
    if budget <= 0:
        return body[:max(0, max_chars - len(marker))].rstrip() + marker
    return body[:budget].rstrip() + marker + suffix


def _build_summary_prompt(older, *, typed_input: bool, instructions: str,
                          max_input_chars: int, current_request: str,
                          system_prompt: str = "", cache_aligned: bool = False) -> list[dict]:
    if cache_aligned and system_prompt:
        return build_cache_aligned_summary_messages(
            older, system_prompt, instructions=instructions,
            max_input_chars=max_input_chars, current_request=current_request)
    if typed_input:
        return build_typed_summary_messages(older, instructions=instructions,
                                            max_input_chars=max_input_chars,
                                            current_request=current_request)
    return build_summary_messages(older, instructions=instructions,
                                  max_input_chars=max_input_chars,
                                  current_request=current_request)


def summarize_older_detailed(older, provider=None, instructions: str = "",
                             max_summary_chars: int = 6000, max_input_chars: int = 24000,
                             current_request: str = "", *, typed_input: bool = False,
                             router=None, system_prompt: str = "",
                             cache_aligned: bool = False, tools=None,
                             send_tools: bool = False,
                             required_sections=None, schema_strict: bool = False,
                             strip_tool_markers: bool = False,
                             cancel_event=None, prompt_instructions: str | None = None,
                             prompt_char_budget: int = 0) -> SummaryOutcome:
    """Summarize older history with telemetry, typed input and route resilience."""
    outcome = SummaryOutcome()
    summary = ""
    build_instructions = instructions if prompt_instructions is None else prompt_instructions
    budget = int(prompt_char_budget or max_summary_chars or 0)
    if budget > 0:
        target = max(120, int(budget * 0.75))
        build_instructions = (
            (build_instructions + "\n" if build_instructions else "")
            + f"Length budget: keep the ENTIRE summary under {budget} characters "
              f"(aim for about {target}). Omit empty headings and shorten quotes if needed "
              "to stay within this budget."
        )
    if cancel_event is not None and cancel_event.is_set():
        outcome.cancelled = True
        return outcome
    if router is not None:
        def builder(chars: int):
            return _build_summary_prompt(older, typed_input=typed_input,
                                         instructions=build_instructions,
                                         max_input_chars=chars,
                                         current_request=current_request,
                                         system_prompt=system_prompt,
                                         cache_aligned=cache_aligned)
        result = router.complete(builder, max_input_chars=max_input_chars,
                                 tools=tools, send_tools=send_tools,
                                 cancel_event=cancel_event)
        if getattr(result, "cancelled", False):
            outcome.cancelled = True
            outcome.attempts = [attempt.to_dict() for attempt in result.attempts]
            outcome.route = result.route
            outcome.fallback_used = True
            outcome.fallback_reason = "cancelled"
            return outcome
        summary = (result.text or "").strip()
        outcome.attempts = [attempt.to_dict() for attempt in result.attempts]
        outcome.route = result.route
        outcome.fallback_used = result.fallback_used
        outcome.fallback_reason = result.fallback_reason
        outcome.finish_reason = str(getattr(result, "finish_reason", "") or "")
        outcome.tools_sent = bool(getattr(result, "tools_sent", False))
        outcome.cache_alignment = bool(getattr(result, "cache_alignment", False))
        outcome.deterministic = not bool(summary)
    elif provider is not None:
        from .context_resilience import SummaryCancelled, call_with_timeout

        def _invoke(prompt_messages, tool_payload):
            try:
                import inspect as _inspect
                accepts = "cancel_event" in _inspect.signature(provider.complete).parameters
            except (AttributeError, TypeError, ValueError):
                accepts = False
            if accepts:
                fn = lambda: provider.complete(prompt_messages, tool_payload,
                                               cancel_event=cancel_event)
            else:
                fn = lambda: provider.complete(prompt_messages, tool_payload)
            return call_with_timeout(fn, 0.0, cancel_event=cancel_event)

        prompt = _build_summary_prompt(older, typed_input=typed_input,
                                       instructions=build_instructions,
                                       max_input_chars=max_input_chars,
                                       current_request=current_request,
                                       system_prompt=system_prompt,
                                       cache_aligned=cache_aligned)
        try:
            supports_tools = bool(getattr(provider, "supports_tools", False))
            tool_payload = list(tools or []) if (send_tools and tools and supports_tools) else []
            response = _invoke(prompt, tool_payload)
            outcome.tools_sent = bool(tool_payload)
            outcome.cache_alignment = bool(
                send_tools and (not tools or (outcome.tools_sent and bool(
                    getattr(provider, "supports_tool_choice_none", False)))))
            if isinstance(response, dict):
                raw_text = response.get("text", "")
                finish_reason = str(response.get("finish_reason") or "")
            else:
                raw_text = getattr(response, "text", "")
                finish_reason = str(getattr(response, "finish_reason", "") or "")
            summary = str(raw_text or "").strip()
            outcome.finish_reason = finish_reason
            if summary:
                outcome.route = getattr(provider, "name", "") or type(provider).__name__
                outcome.attempts = [{"route": outcome.route, "ok": True, "kind": "ok",
                                     "chars": len(summary)}]
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
            if isinstance(exc, SummaryCancelled) or (cancel_event is not None
                                                     and cancel_event.is_set()):
                outcome.cancelled = True
                outcome.attempts = [{"route": getattr(provider, "name", "") or type(provider).__name__,
                                     "ok": False, "kind": "cancelled", "error": "cancelled"}]
                return outcome
            retry_chars = max(1000, max_input_chars // 2)
            if retry_chars < max_input_chars:
                try:
                    retry_prompt = _build_summary_prompt(
                        older, typed_input=typed_input, instructions=build_instructions,
                        max_input_chars=retry_chars, current_request=current_request,
                        system_prompt=system_prompt, cache_aligned=cache_aligned)
                    response = _invoke(retry_prompt, tool_payload)
                    if isinstance(response, dict):
                        summary = str(response.get("text", "") or "").strip()
                    else:
                        summary = (getattr(response, "text", "") or "").strip()
                    if summary:
                        outcome.attempts = [
                            {"route": getattr(provider, "name", "") or type(provider).__name__,
                             "ok": False, "kind": "error", "error": f"{type(exc).__name__}: {exc}"},
                            {"route": getattr(provider, "name", "") or type(provider).__name__,
                             "ok": True, "kind": "ok", "chars": len(summary)}]
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as retry_exc:
                    if isinstance(retry_exc, SummaryCancelled) or (
                            cancel_event is not None and cancel_event.is_set()):
                        outcome.cancelled = True
                        return outcome
                    summary = ""
            else:
                summary = ""
    if not summary:
        summary = _deterministic_digest(older, instructions=instructions,
                                        current_request=current_request)
        outcome.deterministic = True
    sanitized = sanitize_summary(summary, strip_tool_markers=strip_tool_markers)
    if sanitized.get("redacted"):
        outcome.sanitized = True
    summary = sanitized.get("text", summary)
    structure = validate_summary_structure(summary, required_sections)
    if schema_strict and sanitized.get("tool_calls"):
        structure["ok"] = False
    outcome.schema_ok = bool(structure.get("ok"))
    marker = skill_safety_marker(collect_skill_names(older))
    if marker and marker not in summary:
        summary = (summary + "\n\n" + marker).strip()
    if instructions and f"[{instructions}]" not in summary:
        summary = f"{summary}\n[{instructions}]"
    pre_cap = summary
    capped = _cap_summary(summary, max_summary_chars, instructions)
    truncated = bool(
        (max_summary_chars and len(pre_cap) > max_summary_chars)
        or ("[summary truncated]" in capped and "[summary truncated]" not in pre_cap)
        or outcome.finish_reason.lower() in ("length", "max_tokens", "max-tokens"))
    outcome.truncated = truncated
    outcome.summary = capped
    return outcome


def summarize_older(older, provider=None, instructions: str = "", max_summary_chars: int = 6000,
                    max_input_chars: int = 24000, current_request: str = "",
                    *, typed_input: bool = False, router=None) -> str:
    return summarize_older_detailed(
        older, provider=provider, instructions=instructions,
        max_summary_chars=max_summary_chars, max_input_chars=max_input_chars,
        current_request=current_request, typed_input=typed_input, router=router).summary


def staged_compact(messages, provider=None, policy: ContextPolicy | None = None,
                   instructions: str = "", tail_override_tokens: int | None = None, *,
                   session_id: str = "", archive=None, router=None,
                   typed_input: bool | None = None, system_prompt: str = "",
                   tools=None, cache_aligned_summary: bool = False,
                   ledger=None, tail_budget_tokens: int | None = None,
                   cancel_event=None) -> CompactionOutcome:
    policy = policy or ContextPolicy()
    messages = list(messages)
    tokens_before = estimate_tokens(messages)
    budget = policy.tail_budget_tokens()
    if tail_override_tokens is not None:
        budget = max(32, int(tail_override_tokens))
    elif tail_budget_tokens is not None:
        budget = max(32, int(tail_budget_tokens))
    older, tail = split_tail(messages, budget, policy.min_tail_messages)
    if not older or (len(older) == 1 and is_summary_message(older[0]) and not tail):
        return CompactionOutcome(summary="", tail=tail or messages, summarized_messages=0,
                                 pruned_tool_results=0, tokens_before=tokens_before,
                                 tokens_after=tokens_before, boundary=False, merged_previous=False)
    if len(older) == 1 and is_summary_message(older[0]) and not any(
            not is_summary_message(m) for m in tail):
        return CompactionOutcome(summary="", tail=tail, summarized_messages=0, pruned_tool_results=0,
                                 tokens_before=tokens_before, tokens_after=tokens_before,
                                 boundary=False, merged_previous=False)
    merged_previous = any(is_summary_message(m) for m in older)
    pruned_older, pruned, archived = prune_tool_outputs_with_meta(
        older, min_chars=policy.prune_tool_min_chars,
        keep_recent=policy.prune_keep_recent_tools,
        archive=archive, session_id=session_id,
        protect_skills=policy.protect_skill_outputs,
        head_chars=policy.prune_head_chars, tail_chars=policy.prune_tail_chars,
        cache_stable_prefix=policy.cache_stable_prefix)
    current_request = ""
    for message in reversed(tail):
        if message.role == "user" and not is_summary_message(message):
            current_request = message.content[:400]
            break
    use_typed = policy.typed_summary_input if typed_input is None else bool(typed_input)
    summary_instructions = instructions
    if ledger is not None:
        pinned_facts = list(ledger.pinned())[:40]
        if pinned_facts:
            from .context_ledger import _visible_text
            lines = "\n".join(f"- {_visible_text(fact)}" for fact in pinned_facts)
            summary_instructions = (summary_instructions + "\n\n"
                                    "Preserve these pinned constraints and acceptance criteria verbatim "
                                    "in the summary:\n" + lines).strip()
    older_chars = sum(len(str(m.content or "")) + sum(
        len(str(getattr(call, "arguments", "") or "")) for call in (m.tool_calls or []))
        for m in pruned_older)
    prompt_budget = int(policy.max_summary_chars or 0)
    if older_chars > 0:
        proportional = max(300, int(older_chars * 0.45))
        prompt_budget = min(prompt_budget, proportional) if prompt_budget else proportional
    summary_outcome = summarize_older_detailed(
        pruned_older, provider=provider, instructions=instructions,
        prompt_instructions=summary_instructions,
        max_summary_chars=policy.max_summary_chars,
        max_input_chars=policy.max_input_chars,
        current_request=current_request, typed_input=use_typed, router=router,
        system_prompt=system_prompt, cache_aligned=cache_aligned_summary,
        tools=tools, send_tools=cache_aligned_summary,
        required_sections=policy.summary_required_sections or [],
        schema_strict=policy.summary_schema_required,
        strip_tool_markers=policy.summary_schema_required,
        cancel_event=cancel_event, prompt_char_budget=prompt_budget)
    if summary_outcome.cancelled:
        return CompactionOutcome(summary="", tail=tail, summarized_messages=0,
                                 pruned_tool_results=pruned, tokens_before=tokens_before,
                                 tokens_after=tokens_before, boundary=False,
                                 merged_previous=False, cancelled=True,
                                 summary_attempts=list(summary_outcome.attempts or []),
                                 summary_route=summary_outcome.route,
                                 summary_fallback=True,
                                 summary_fallback_reason="cancelled")
    summary = summary_outcome.summary
    ledger_verified = 0
    anchor_total = 0
    anchors_retained = 0
    if ledger is not None or getattr(policy, "summary_anchor_index", True):
        anchors = extract_anchors(older) if getattr(policy, "summary_anchor_index", True) else []
        anchor_total = len(anchors)
        if ledger is not None:
            # Ledger re-injection must never turn a valid model summary into a
            # "truncated" fail-closed rejection; it is budgeted into whatever
            # space remains under max_summary_chars instead.
            base = _cap_summary(summary, policy.max_summary_chars, instructions)
            if base != summary:
                summary = base
                summary_outcome.truncated = True
            remaining = max(0, int(policy.max_summary_chars or 0) - len(summary)) if policy.max_summary_chars else None
            summary = ledger.ensure_pinned(summary, max_extra_chars=remaining)
            if policy.max_summary_chars and len(summary) > policy.max_summary_chars:
                summary = summary[:policy.max_summary_chars]
            summary_outcome.summary = summary
            ledger_verified = len([f for f in ledger.pinned() if f.text in summary])
            remaining = max(0, int(policy.max_summary_chars or 0) - len(summary)) if policy.max_summary_chars else None
        else:
            remaining = None
        if anchors:
            summary = ensure_anchors(summary, anchors, max_extra_chars=remaining)
            if policy.max_summary_chars and len(summary) > policy.max_summary_chars:
                summary = summary[:policy.max_summary_chars]
            summary_outcome.summary = summary
            anchors_retained = sum(1 for anchor in anchors if anchor in summary)
    summary_message = Message(role="user", content=SUMMARY_PREFIX + "\n" + summary)
    tokens_after = estimate_tokens([summary_message]) + estimate_tokens(tail)
    summarized = sum(1 for m in older if not is_summary_message(m))
    forgotten_seqs = [m.seq for m in older if not is_summary_message(m) and getattr(m, "seq", None) is not None]
    return CompactionOutcome(summary=summary, tail=tail, summarized_messages=summarized,
                             pruned_tool_results=pruned, tokens_before=tokens_before,
                             tokens_after=tokens_after, boundary=True,
                             merged_previous=merged_previous, forgotten_seqs=forgotten_seqs,
                             summary_attempts=summary_outcome.attempts,
                             summary_route=summary_outcome.route,
                             summary_fallback=summary_outcome.fallback_used,
                             summary_fallback_reason=summary_outcome.fallback_reason,
                             deterministic_fallback=summary_outcome.deterministic,
                             typed_input=use_typed,
                             archived_tool_outputs=archived,
                             summary_truncated=summary_outcome.truncated,
                             summary_finish_reason=summary_outcome.finish_reason,
                             ledger_verified=ledger_verified,
                             tools_sent=summary_outcome.tools_sent,
                             cache_alignment=summary_outcome.cache_alignment,
                             summary_schema_ok=summary_outcome.schema_ok,
                             summary_sanitized=summary_outcome.sanitized,
                             anchor_total=anchor_total,
                             anchors_retained=anchors_retained)


_CATEGORY_BY_SECTION = {
    "identity": "system", "environment": "system", "guidelines": "system",
    "persona": "system", "system": "system",
    "skills": "skills", "memory": "memory",
    "project_instructions": "project", "project": "project",
    "git_status": "git", "repo_map": "repo_map", "goal": "goal",
}
_CATEGORY_LABELS = {
    "system": "系统提示", "skills": "技能索引", "memory": "记忆",
    "project": "项目指令", "git": "Git 状态", "repo_map": "仓库地图",
    "goal": "持久目标", "tools": "工具定义", "history": "会话历史",
    "other": "其它",
}


def context_report(history, sections=None, prompt_text: str = "", skills_index: str = "",
                   memory_snapshot: str = "", policy: ContextPolicy | None = None,
                   last_compaction: dict | None = None, tools=None,
                   usage: dict | None = None, events=None) -> dict:
    policy = policy or ContextPolicy()
    history = list(history or [])
    sections = list(sections or [])
    try:
        from . import context_meter as _meter
    except Exception:  # pragma: no cover - defensive
        _meter = None

    def _tokens(value) -> int:
        if _meter is not None:
            return _meter.estimate_text_tokens(value)
        return max(1, len(str(value or "")) // 4) if value else 0

    prompt_tokens = 0
    if sections:
        section_rows = [{"name": name, "chars": len(content),
                         "tokens": max(1, _tokens(content))} for name, content in sections]
        prompt_chars = sum(row["chars"] for row in section_rows)
        prompt_tokens = sum(row["tokens"] for row in section_rows)
    else:
        prompt_chars = len(prompt_text or "")
        section_rows = []
        prompt_tokens = _tokens(prompt_text) if prompt_chars else 0
    def _message_tokens(message) -> int:
        if _meter is not None:
            try:
                content = getattr(message, "content", "") or ""
                total = _meter.estimate_text_tokens(content)
                calls = getattr(message, "tool_calls", None) or []
                if calls:
                    payload = json.dumps(
                        [{"id": getattr(c, "id", ""), "name": getattr(c, "name", ""),
                          "arguments": getattr(c, "arguments", {})} for c in calls],
                        ensure_ascii=False)
                    total += _meter.estimate_text_tokens(payload)
                if total or getattr(message, "role", "") in ("assistant", "tool"):
                    total += 4
                return total
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        return estimate_tokens([message])

    history_tokens = sum(_message_tokens(message) for message in history)
    total = prompt_tokens + history_tokens
    window = int(policy.context_window or 0)
    ratio = round(total / window, 4) if window else 0.0

    categories = {}
    for row in section_rows:
        category = _CATEGORY_BY_SECTION.get(row["name"], "other")
        bucket = categories.setdefault(category, {"chars": 0, "tokens": 0, "sections": []})
        bucket["chars"] += row["chars"]
        bucket["tokens"] += row["tokens"]
        bucket["sections"].append(row["name"])
    tool_chars = 0
    if tools:
        try:
            tool_chars = len(json.dumps(tools, ensure_ascii=False))
        except (TypeError, ValueError):
            tool_chars = 0
    if tool_chars:
        bucket = categories.setdefault("tools", {"chars": 0, "tokens": 0, "sections": []})
        bucket["chars"] += tool_chars
        bucket["tokens"] += max(1, _tokens(json.dumps(tools, ensure_ascii=False)))
        bucket["sections"].append("tools")
    categories["history"] = {"chars": sum(len(getattr(m, "content", "") or "") for m in history),
                             "tokens": history_tokens, "sections": ["history"]}
    category_rows = []
    for category_id, bucket in categories.items():
        category_rows.append({
            "id": category_id,
            "label": _CATEGORY_LABELS.get(category_id, category_id),
            "chars": bucket["chars"],
            "tokens": bucket["tokens"],
            "sections": bucket["sections"],
        })
    category_rows.sort(key=lambda item: (-item["tokens"], item["id"]))
    usage_snapshot = dict(usage or {})
    tokens_source = str(usage_snapshot.get("source") or "estimate")
    threshold_tokens = int(window * policy.threshold) if window else 0
    timeline = []
    active_starts = set()
    degraded_count = 0
    for event in list(events or []):
        etype = getattr(event, "type", "")
        data = getattr(event, "data", {}) or {}
        if etype == "compaction/start":
            active_starts.add(str(data.get("compaction_id") or getattr(event, "seq", "")))
        elif etype == "compaction/end":
            active_starts.discard(str(data.get("compaction_id") or ""))
        elif etype == "compaction":
            row = {"compaction_id": data.get("compaction_id", ""),
                   "trigger": data.get("trigger", data.get("auto_reason", "manual")),
                   "tokens_before": data.get("tokens_before"),
                   "tokens_after": data.get("tokens_after"),
                   "degraded": bool(data.get("degraded")),
                   "summary_chars": len(str(data.get("summary") or "")),
                   "error": None}
            timeline.append(row)
            if row["degraded"]:
                degraded_count += 1
        elif etype == "compaction_blocked":
            timeline.append({"compaction_id": data.get("compaction_id", ""),
                             "trigger": data.get("trigger", data.get("auto_reason", "")),
                             "tokens_before": None, "tokens_after": None,
                             "degraded": False, "summary_chars": 0,
                             "error": data.get("reason", "blocked")})
    health = {"orphan_start_count": len(active_starts),
              "degraded_count": degraded_count,
              "compaction_count": len(timeline)}
    from .context_metrics import compute_context_metrics
    metrics = compute_context_metrics(events)
    return {
        "policy": policy.to_dict(),
        "history_messages": len(history),
        "history_tokens": history_tokens,
        "prompt_chars": prompt_chars,
        "prompt_tokens": prompt_tokens,
        "sections": section_rows,
        "categories": category_rows,
        "skills_index_chars": len(skills_index or ""),
        "memory_snapshot_chars": len(memory_snapshot or ""),
        "last_compaction": last_compaction,
        "total_tokens": total,
        "current_tokens": total,
        "context_window": window,
        "ratio": ratio,
        "threshold_tokens": threshold_tokens,
        "remaining_tokens": max(0, window - total) if window else 0,
        "usage": usage_snapshot,
        "tokens_source": tokens_source,
        "compaction_timeline": timeline,
        "health": health,
        "metrics": metrics,
    }
