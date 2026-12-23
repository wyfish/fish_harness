"""The maintained training skill map must exactly cover the current pack."""
from __future__ import annotations

import re
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]
# The maintained training manual carries the machine-checked inventory in its
# Appendix D. (The historical software-development-skills-training.md is gone;
# the manual is the surviving external document.)
TRAINING = Path.home() / "ai_tools/training/software-development-training-manual.zh-CN.md"
SECTION_HEADING = "## 附录 D：技能地图"


def test_training_skill_map_matches_current_inventory() -> None:
    actual = {"software-development"} | {p.parent.name for p in PACK.glob("*/SKILL.md")}
    text = TRAINING.read_text()
    section = text.split(SECTION_HEADING, 1)[1].split("\n---", 1)[0]
    listed = re.findall(r"(?m)^\s*\d+\.\s+([a-z][a-z0-9-]+)", section)
    assert len(listed) == len(set(listed))
    assert set(listed) == actual
