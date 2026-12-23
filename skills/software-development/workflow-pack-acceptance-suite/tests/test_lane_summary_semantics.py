"""Lane entry skills must expose the machine-required review chain."""
from __future__ import annotations

from pathlib import Path

PACK = Path(__file__).resolve().parents[2]


def test_lean_primary_flow_names_independent_review_and_independent_final() -> None:
    text = (PACK / "lean-disciplined-execution" / "SKILL.md").read_text().lower()
    flow = text.split("## required flow", 1)[1].split("## lean compact mode", 1)[0]
    assert "independent reviewer" in flow
    assert all(term in flow for term in ("grep", "compile", "logic", "runtime"))
    assert "independent subagent" in flow and "final-verification" in flow


def test_full_shortcut_names_independent_reviews_and_independent_final() -> None:
    text = (PACK / "design-spec" / "SKILL.md").read_text().lower()
    assert "two independent cross-reviews" in text
    assert "independent final-verification" in text
