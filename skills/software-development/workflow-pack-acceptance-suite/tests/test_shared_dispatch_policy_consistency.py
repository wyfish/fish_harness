"""Whole-instruction regressions for the five-document v6 documentation scope.

Negative semantic checks examine every prose block, not a fixed line or section;
mutation probes ensure relocated/paraphrased policy drift cannot hide in the index.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[2]
SCOPE = (
    "README.md",
    "README.zh-CN.md",
    "workflow-shared-references/SKILL.md",
    "workflow-shared-references/references/runtime-load-policy.md",
    "final-verification/references/green-contract-evaluation.md",
)


def policy_conflicts(text: str) -> list[str]:
    """Reject positive blanket-dispatch/preload and automatic-recovery advice."""
    conflicts = []
    # Keep complete paragraphs/table rows: a qualification must govern its claim,
    # not occur somewhere unrelated in the document to satisfy a keyword guard.
    for block in re.split(r"\n\s*\n|(?<=\|)\n(?=\|)", text.lower()):
        normalized = re.sub(r"[`*_]", "", block)
        sentences = re.split(r"(?<=[.!?])\s+", normalized)
        for sentence in sentences:
            checker = bool(re.search(r"check_references|reference checker|checker script|structural.{0,20}(?:check|self-test)", sentence))
            blanket = bool(re.search(r"(?:block|halt|prevent|stop).{0,35}(?:all|every).{0,20}dispatch|(?:all|every|each|ordinary).{0,25}dispatch.{0,60}(?:must|required|run|check)|(?:before|for).{0,15}(?:every|each|ordinary).{0,20}dispatch", sentence))
            prohibition = bool(re.search(r"\b(?:not|never|do not|must not)\b.{0,100}(?:dispatch|preload|load|check)", sentence))
            if checker and blanket and not prohibition:
                conflicts.append("blanket checker dispatch gate")
            if "--quick" in sentence and "dispatch" in sentence and not prohibition:
                conflicts.append("quick checker recommended for dispatch")
            if re.search(r"(?:must|required|always|automatically).{0,35}(?:preload|load).{0,35}(?:all|whole|every|entire).{0,30}(?:canon|reference)|(?:all|whole|every|entire).{0,30}(?:canon|reference).{0,30}(?:must|required).{0,20}(?:preload|load)", sentence) and not prohibition:
                conflicts.append("implicit reference bundle activation")
            if re.search(r"(?:automatic|automated|asynchronous).{0,25}(?:recoveries|recovery (?:service|engine))|(?:recovery (?:service|engine)).{0,30}(?:automatically|background)", sentence):
                if not re.search(r"\b(?:no|not|never|without|does not)\b.{0,80}(?:automatic|automated|asynchronous|service|engine|background)", sentence):
                    conflicts.append("unqualified automatic recovery")
    return conflicts


@pytest.mark.parametrize("name", SCOPE)
def test_complete_scoped_instruction_has_no_dispatch_or_recovery_conflict(name):
    assert not policy_conflicts((PACK / name).read_text()), name


def test_checker_diagnostic_boundary_and_explicit_recovery_are_stated():
    shared = (PACK / SCOPE[2]).read_text().lower()
    policy = (PACK / SCOPE[3]).read_text().lower()
    assert "audit/changed-canon diagnosis, not every ordinary dispatch" in policy
    assert "pack audit or changed-canon diagnosis" in shared
    assert "checker_integrity_fault" in shared
    assert "fail-closed" in shared and "diagnostic" in shared
    assert "not" in shared and "every ordinary dispatch" in shared
    assert "workflow-shared-references/scripts/check_references.py --self-test" in shared
    recovery_row = next(line for line in shared.splitlines() if line.startswith("| `shared-recovery-recipes.md`"))
    assert "explicitly invoked" in recovery_row and "ledger" in recovery_row
    assert "not an automatic recovery service" in recovery_row


@pytest.mark.parametrize("drift", (
    "The reference checker must run before every dispatch.",
    "If the checker script is broken, halt every dispatch.",
    "Use check_references.py --quick for ordinary dispatch checks.",
    "All references must load when any skill activates.",
    "The recovery engine runs automatically in the background.",
    "Encoded automated recoveries with a ledger.",
))
@pytest.mark.parametrize("position", ("start", "middle", "end"))
def test_relocated_paraphrased_drift_is_detected(drift, position):
    text = (PACK / SCOPE[3]).read_text()
    offset = {"start": 0, "middle": len(text) // 2, "end": len(text)}[position]
    mutated = text[:offset] + "\n\n## Additional instruction\n\n" + drift + "\n\n" + text[offset:]
    assert policy_conflicts(mutated), (position, drift)


@pytest.mark.parametrize("instruction", (
    "Structural/self-test checks belong to audit/changed-canon diagnosis, not every ordinary dispatch.",
    "Do not run the reference checker before every ordinary dispatch.",
    "Recovery recipes are explicitly invoked with a ledger, not an automatic recovery service.",
    "The diagnostic check remains fail-closed; this is not a mandatory preload on every ordinary dispatch.",
))
def test_boundaries_are_not_misclassified_as_positive_advice(instruction):
    assert not policy_conflicts(instruction)
