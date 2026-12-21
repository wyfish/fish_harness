"""Provider-usage-backed context accounting (Hermes-style token accounting).

Character estimates are only a fallback: when a provider reports real prompt
usage we anchor compaction decisions on the provider's count and add a positive
delta for messages added since that response.  Per-session snapshots persist
under ``<home>/context_usage/<session_id>.json`` (0600) for context reports.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _as_int(value) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def extract_usage(usage: dict | None) -> dict:
    """Normalize OpenAI- and Anthropic-style usage payloads into disjoint buckets."""
    raw = usage if isinstance(usage, dict) else {}
    details = raw.get("prompt_tokens_details") or raw.get("input_tokens_details") or {}
    if not isinstance(details, dict):
        details = {}
    completion_details = raw.get("completion_tokens_details") or raw.get("output_tokens_details") or {}
    if not isinstance(completion_details, dict):
        completion_details = {}
    prompt = _as_int(raw.get("prompt_tokens", raw.get("input_tokens", 0)))
    completion = _as_int(raw.get("completion_tokens", raw.get("output_tokens", 0)))
    cached = _as_int(details.get("cached_tokens", details.get("cache_read_input_tokens", 0)))
    if not cached:
        cached = _as_int(raw.get("cache_read_input_tokens", raw.get("cached_tokens", 0)))
    cache_write = _as_int(details.get("cache_creation_input_tokens",
                                      raw.get("cache_creation_input_tokens",
                                              raw.get("cache_write_tokens", 0))))
    reasoning = _as_int(completion_details.get("reasoning_tokens",
                                               details.get("reasoning_tokens",
                                                           raw.get("reasoning_tokens", 0))))
    total = _as_int(raw.get("total_tokens", 0))
    if not total and (prompt or completion):
        total = prompt + completion
    # Disjoint buckets: cached input is a subset of prompt; uncached is the rest.
    uncached = max(0, prompt - cached)
    return {"prompt_tokens": prompt, "completion_tokens": completion,
            "total_tokens": total, "cached_tokens": cached,
            "uncached_input_tokens": uncached,
            "cache_read_tokens": cached,
            "cache_write_tokens": cache_write,
            "output_tokens": completion,
            "reasoning_tokens": reasoning,
            "buckets_total_tokens": uncached + cached + cache_write + completion}


@dataclass
class ContextUsageTracker:
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cached_tokens: int = 0
    calls: int = 0
    source: str = "estimate"
    estimate_at_response: int = 0
    updated_at: str = ""
    reported_prompt_tokens: int = 0
    reported_total_tokens: int = 0
    uncached_input_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    buckets_total_tokens: int = 0

    def update_from_response(self, usage: dict | None, estimated_prompt_tokens: int = 0) -> bool:
        norm = extract_usage(usage)
        if not norm["prompt_tokens"] and not norm["total_tokens"]:
            return False
        prompt = norm["prompt_tokens"] or max(0, norm["total_tokens"] - norm["completion_tokens"])
        self.prompt_tokens = prompt
        self.completion_tokens = norm["completion_tokens"]
        self.total_tokens = norm["total_tokens"] or prompt + self.completion_tokens
        self.cached_tokens = norm["cached_tokens"]
        self.uncached_input_tokens = norm["uncached_input_tokens"]
        self.cache_read_tokens = norm["cache_read_tokens"]
        self.cache_write_tokens = norm["cache_write_tokens"]
        self.output_tokens = norm["output_tokens"]
        self.reasoning_tokens = norm["reasoning_tokens"]
        self.buckets_total_tokens = norm["buckets_total_tokens"]
        self.reported_prompt_tokens = self.prompt_tokens
        self.reported_total_tokens = self.total_tokens
        self.calls += 1
        self.source = "provider"
        self.estimate_at_response = max(0, int(estimated_prompt_tokens or 0))
        self.updated_at = _now()
        return True

    def current_tokens(self, estimated_now: int) -> int:
        """Provider-anchored prompt tokens plus positive growth since that call."""
        estimated_now = max(0, int(estimated_now or 0))
        if self.source == "provider" and self.prompt_tokens > 0:
            delta = max(0, estimated_now - self.estimate_at_response)
            return self.prompt_tokens + delta
        return estimated_now

    def ratio(self, window: int, estimated_now: int) -> float:
        window = int(window or 0)
        if window <= 0:
            return 0.0
        return round(self.current_tokens(estimated_now) / window, 4)

    def reset_after_compaction(self, tokens_after: int = 0) -> None:
        """Drop the stale provider anchor after the transcript was rewritten."""
        self.source = "estimate"
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_tokens = 0
        self.uncached_input_tokens = 0
        self.cache_read_tokens = 0
        self.cache_write_tokens = 0
        self.output_tokens = 0
        self.reasoning_tokens = 0
        self.buckets_total_tokens = 0
        self.estimate_at_response = max(0, int(tokens_after or 0))
        self.updated_at = _now()

    def snapshot(self) -> dict:
        return {
            "model": self.model,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "cached_tokens": self.cached_tokens,
            "calls": self.calls,
            "source": self.source,
            "estimate_at_response": self.estimate_at_response,
            "reported_prompt_tokens": self.reported_prompt_tokens,
            "reported_total_tokens": self.reported_total_tokens,
            "uncached_input_tokens": self.uncached_input_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "cache_write_tokens": self.cache_write_tokens,
            "output_tokens": self.output_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "buckets_total_tokens": self.buckets_total_tokens,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_snapshot(cls, data: dict | None) -> "ContextUsageTracker":
        data = data if isinstance(data, dict) else {}
        return cls(
            model=str(data.get("model") or ""),
            prompt_tokens=_as_int(data.get("prompt_tokens")),
            completion_tokens=_as_int(data.get("completion_tokens")),
            total_tokens=_as_int(data.get("total_tokens")),
            cached_tokens=_as_int(data.get("cached_tokens")),
            calls=_as_int(data.get("calls")),
            source=str(data.get("source") or "estimate"),
            estimate_at_response=_as_int(data.get("estimate_at_response")),
            updated_at=str(data.get("updated_at") or ""),
            reported_prompt_tokens=_as_int(data.get("reported_prompt_tokens")),
            reported_total_tokens=_as_int(data.get("reported_total_tokens")),
            uncached_input_tokens=_as_int(data.get("uncached_input_tokens")),
            cache_read_tokens=_as_int(data.get("cache_read_tokens")),
            cache_write_tokens=_as_int(data.get("cache_write_tokens")),
            output_tokens=_as_int(data.get("output_tokens")),
            reasoning_tokens=_as_int(data.get("reasoning_tokens")),
            buckets_total_tokens=_as_int(data.get("buckets_total_tokens")),
        )


class ContextUsageStore:
    """Small per-session JSON store for the latest usage snapshot."""

    def __init__(self, root: str | pathlib.Path):
        self.root = pathlib.Path(root)

    def _path(self, session_id: str) -> pathlib.Path:
        if not isinstance(session_id, str) or not session_id or not _SAFE_ID.fullmatch(session_id) \
                or ".." in session_id:
            raise ValueError(f"invalid session id: {session_id!r}")
        return self.root / f"{session_id}.json"

    def load(self, session_id: str) -> ContextUsageTracker:
        path = self._path(session_id)
        if not path.is_file():
            return ContextUsageTracker()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ContextUsageTracker()
        return ContextUsageTracker.from_snapshot(data)

    def save(self, session_id: str, tracker: ContextUsageTracker) -> pathlib.Path:
        path = self._path(session_id)
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(tracker.snapshot(), fh, ensure_ascii=False, indent=2)
        finally:
            os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        return path
