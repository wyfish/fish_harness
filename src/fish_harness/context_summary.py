"""Summary structural validation and sanitization."""
from __future__ import annotations

import re

from .context_retention import redact_text

_KNOWN_HEADINGS = ("Goal", "Constraints", "Decisions", "Files", "Commands",
                   "Errors", "Open Tasks", "Verbatim User Requests", "Current Progress")
_TOOL_CALL_MARKERS = re.compile(r"(?i)(<\|?tool_call|function_call|\"tool_calls\"\s*:)")


def validate_summary_structure(summary: str, required_sections=None) -> dict:
    text = str(summary or "")
    found = [heading for heading in _KNOWN_HEADINGS
             if re.search(rf"(?im)^\s*#*\s*{re.escape(heading)}", text)]
    required = list(required_sections or [])
    missing_required = []
    for heading in required:
        pattern = heading if isinstance(heading, str) else str(heading)
        if not re.search(rf"(?im)^\s*[#*\-\s]*{re.escape(pattern)}", text):
            missing_required.append(pattern)
    return {"ok": bool(text.strip()) and not missing_required,
            "headings": found, "missing_required": missing_required}


def sanitize_summary(summary: str, *, strip_tool_markers: bool = False) -> dict:
    text = str(summary or "")
    text, redacted = redact_text(text)
    tool_calls = bool(_TOOL_CALL_MARKERS.search(text))
    if strip_tool_markers and tool_calls:
        text = _TOOL_CALL_MARKERS.sub("[redacted tool-call marker]", text)
        tool_calls = False
    return {"text": text.strip(), "redacted": redacted, "tool_calls": tool_calls}
