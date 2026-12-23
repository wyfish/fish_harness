"""Independent context section budgets and deterministic shedding ladder."""
from __future__ import annotations

DEFAULT_BUDGETS = {
    "identity": 4000,
    "project": 6000,
    "memory": 4000,
    "skills_index": 6000,
    "repo_map": 8000,
    "git_status": 2000,
}
# Lowest priority shed first.
SHED_ORDER = ("repo_map", "git_status", "skills_index", "memory", "project", "identity")


def apply_section_budgets(sections, config: dict | None = None) -> dict:
    """Trim/drop lower-priority sections before touching conversation history.

    ``sections`` is a list of (name, text) or (priority, name, text) or dicts.
    Returns {"sections": [...], "trimmed": [...], "dropped": [...], "tokens_saved": int}.
    """
    aliases = {"skills": "skills_index", "project_instructions": "project",
               "persona": "identity"}
    cfg = config or {}
    budgets = dict(DEFAULT_BUDGETS)
    custom = cfg.get("section_budgets") or {}
    if isinstance(custom, dict):
        budgets.update({str(k): max(0, int(v)) for k, v in custom.items()})
    rows = []
    for section in sections or []:
        if isinstance(section, dict):
            name = str(section.get("name") or "")
            text = str(section.get("text") or section.get("content") or "")
        elif len(section) == 3:
            _priority, name, text = section
        else:
            name, text = section
        rows.append({"name": str(name), "key": aliases.get(str(name), str(name)),
                     "text": str(text)})

    def token_estimate(text: str) -> int:
        try:
            from .context_meter import estimate_text_tokens
            return estimate_text_tokens(text)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            return max(1, (len(text) + 3) // 4)

    trimmed, dropped, out = [], [], []
    total_budget = int(cfg.get("sections_total_budget_chars") or 0)
    total_chars = sum(len(row["text"]) for row in rows)
    for row in rows:
        name = row["name"]
        limit = int(budgets.get(row["key"], cfg.get("section_default_budget_chars", 8000)))
        text = row["text"]
        if limit <= 0:
            dropped.append(name)
            out.append({"name": name, "text": ""})
            continue
        if len(text) > limit:
            trimmed.append({"name": name, "before": len(text), "after": limit})
            text = text[:max(0, limit - 24)] + "\n[section trimmed]"
        out.append({"name": name, "text": text})
    if total_budget > 0:
        def current_total():
            return sum(len(r["text"]) for r in out)
        for name in SHED_ORDER:
            if current_total() <= total_budget:
                break
            for row in out:
                if aliases.get(row["name"], row["name"]) == name and row["text"]:
                    if row["name"] not in dropped:
                        dropped.append(row["name"])
                    row["text"] = ""
                    break
    before_chars = total_chars
    after_chars = sum(len(r["text"]) for r in out)
    return {"sections": out, "trimmed": trimmed, "dropped": dropped,
            "chars_saved": max(0, before_chars - after_chars),
            "tokens_saved": max(0, (before_chars - after_chars) // 4)}
