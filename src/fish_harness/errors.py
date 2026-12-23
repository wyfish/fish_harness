"""Error taxonomy: stable codes, categories, retryability and user-facing text."""
from __future__ import annotations

import re

_PATTERNS = (
    ("cancelled", "cancelled", False, r"request cancelled|cancelled|interrupted"),
    ("context_overflow", "context", True,
     r"context[_ ]length|maximum context|too many tokens|context overflow|prompt is too long"),
    ("rate_limited", "provider", True, r"\b429\b|rate limit|too many requests"),
    ("auth_error", "provider", False, r"\b401\b|\b403\b|unauthorized|invalid api key|authentication"),
    ("provider_timeout", "network", True, r"timed out|timeout|time out|deadline exceeded"),
    ("provider_unreachable", "network", True,
     r"connection refused|connection reset|name or service not known|temporary failure|network is unreachable|ssl"),
    ("provider_error", "provider", True, r"provider http 5\d\d|provider request failed|upstream"),
    ("budget_exceeded", "budget", False, r"budget exceeded|session_budget|daily_budget|agent budget"),
    ("permission_denied", "permission", False, r"denied:|permission denied|not allowed|forbidden"),
    ("tool_error", "tool", False, r"^tool|tool .* failed|unknown tool|missing required argument|invalid tool arguments"),
    ("mcp_error", "mcp", True, r"mcp|json-rpc"),
    ("compaction_error", "context", True, r"compaction|summary_truncated|summary_invalid_schema|deterministic_fallback"),
)


def redact_text(text, limit: int = 500) -> str:
    """Redact credentials from free-form error text (bounded length)."""
    cleaned = str(text or "")
    try:
        from .tools import redact as _redact
        cleaned = _redact(cleaned)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
        pass
    cleaned = re.sub(r"(?i)\b(bearer)\s+[A-Za-z0-9._\-]{8,}", r"\1 REDACTED", cleaned)
    cleaned = re.sub(r"(?i)(api[_-]?key|token|secret|password)\s*[=:]\s*['\"]?[A-Za-z0-9._\-]{8,}",
                     r"\1=REDACTED", cleaned)
    return cleaned[:limit]


def classify_error(error) -> dict:
    """Classify an exception or error string into a stable error taxonomy row."""
    if isinstance(error, BaseException):
        name = type(error).__name__
        technical = f"{name}: {error}"[:500]
        status = getattr(error, "status", None)
    else:
        name = ""
        technical = str(error or "")[:500]
        status = None
    text = f"{name} {technical}".strip()
    lowered = text.lower()
    try:
        from .tools import redact as _redact
        technical = _redact(technical)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
        pass
    if status is not None:
        try:
            code = int(status)
        except (TypeError, ValueError):
            code = 0
        if code in (401, 403):
            return {"code": "auth_error", "category": "provider", "retryable": False,
                    "user_message": "Provider authentication failed. Check the API key and base URL.",
                    "technical": technical}
        if code == 429:
            return {"code": "rate_limited", "category": "provider", "retryable": True,
                    "user_message": "Provider rate limit reached. Retry shortly or switch provider.",
                    "technical": technical}
        if code in (408, 409, 425, 500, 502, 503, 504):
            return {"code": "provider_error", "category": "provider", "retryable": True,
                    "user_message": "Provider returned a transient error. Please retry.",
                    "technical": technical}
        if 400 <= code < 500:
            return {"code": "provider_rejected", "category": "provider", "retryable": False,
                    "user_message": "Provider rejected the request. Check model and request parameters.",
                    "technical": technical}
    for code, category, retryable, pattern in _PATTERNS:
        if re.search(pattern, lowered, re.I):
            messages = {
                "cancelled": "Request was cancelled.",
                "context_overflow": "Conversation exceeded the model context window; compaction or a larger model is needed.",
                "rate_limited": "Provider rate limit reached. Retry shortly or switch provider.",
                "auth_error": "Provider authentication failed. Check the API key and base URL.",
                "provider_timeout": "The provider did not respond in time. Please retry.",
                "provider_unreachable": "Could not reach the provider endpoint. Check network/proxy settings.",
                "provider_error": "Provider returned an error. Please retry or switch provider.",
                "budget_exceeded": "Cost budget exceeded. Raise the budget or start a new session.",
                "permission_denied": "Action denied by permissions or approval policy.",
                "tool_error": "Tool invocation failed; inspect the tool error details.",
                "mcp_error": "MCP server error; check server status and logs.",
                "compaction_error": "Context compaction failed; history was preserved.",
            }
            return {"code": code, "category": category, "retryable": retryable,
                    "user_message": messages.get(code, "Request failed."),
                    "technical": technical}
    return {"code": "unknown_error", "category": "internal", "retryable": False,
            "user_message": "Unexpected error. See technical details.", "technical": technical}
