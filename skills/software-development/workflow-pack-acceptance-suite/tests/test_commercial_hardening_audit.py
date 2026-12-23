"""Focused regressions for commercial-hardening support-path validation.

Verifies the hardening audit's support-file checks:
  - a skill referencing a non-existent local support file is flagged (missing_support)
  - a skill referencing a path that escapes the pack via ``../`` is flagged (unsafe_support)
  - the root SKILL.md's own support references are honored (not false-flagged)

NOTE: these were originally written as module-level asserts (not pytest functions),
which pytest does not collect — the file ran green standalone but never inside the
pack gate. Converted to proper pytest tests so `pytest` + `run-pack-audit.sh` collect it.
"""
from pathlib import Path
import subprocess
import sys
from typing import Optional

AUDIT = Path(__file__).resolve().parents[1] / "scripts" / "commercial-hardening-audit.py"


def make_pack(root: Path, reference: str, root_reference: Optional[str] = None) -> None:
    (root / "demo").mkdir(parents=True)
    (root / "workflow-shared-references" / "references").mkdir(parents=True)
    (root / "claw-inspired-operator").mkdir()
    (root / "demo" / "SKILL.md").write_text(
        "---\nname: demo\nversion: 1.0.0\nmetadata:\n  hermes:\n    related_skills: []\n---\n"
        "# Demo\n\n## Role\nDemo role long enough.\n\n## Canon Source\nShared canon.\n\n"
        "## Enter When\nFor focused regression tests.\n\n## Pitfalls\nAvoid unsafe paths.\n\n"
        f"## Do Not\nUse `{reference}`.\n"
    )
    (root / "claw-inspired-operator" / "SKILL.md").write_text(
        "---\nname: claw-inspired-operator\nversion: 1.0.0\nmetadata:\n  hermes:\n    related_skills: [demo]\n---\n"
        "# Operator\n\n## Role\nOperator role long enough.\n\n## Canon Source\nShared canon.\n\n"
        "## Enter When\nFor regression tests only.\n\n## Pitfalls\nAvoid drift here.\n\n"
        "## Do Not\nSkip checks in tests.\n"
    )
    shared = root / "workflow-shared-references" / "SKILL.md"
    shared.write_text(
        "---\nname: workflow-shared-references\nversion: 1.0.0\nmetadata:\n  hermes:\n    related_skills: []\n---\n"
        "# Shared\n\n## Role\nShared role long enough.\n\n## Enter When\nFor tests only.\n\n"
        "## Pitfalls\nAvoid drift here.\n\n## Do Not\nSkip checks in tests.\n"
    )
    if root_reference:
        (root / "SKILL.md").write_text(
            "---\nname: software-development\nversion: 1.0.0\nmetadata:\n  hermes:\n    related_skills: [claw-inspired-operator]\n---\n"
            "# Root\n\n## Role\nRoot role long enough.\n\n## Enter When\nFor tests only.\n\n"
            "## Pitfalls\nAvoid root drift here.\n\n"
            f"## Do Not\nSkip `{root_reference}` checks.\n"
        )


def run_case(reference: str, outside_exists: bool, root_reference: Optional[str] = None) -> subprocess.CompletedProcess:
    import tempfile
    with tempfile.TemporaryDirectory() as raw:
        base = Path(raw)
        pack = base / "pack"
        make_pack(pack, reference, root_reference)
        if root_reference:
            (pack / root_reference).parent.mkdir(parents=True, exist_ok=True)
            (pack / root_reference).write_text("root support")
        if outside_exists:
            (base / "escape.md").write_text("outside")
        return subprocess.run(
            [sys.executable, str(AUDIT), str(pack)],
            text=True,
            capture_output=True,
            timeout=30,
        )


def test_missing_support_flagged():
    result = run_case("references/inside.md", outside_exists=False)
    assert result.returncode != 0, result.stdout
    assert "('demo', 'references/inside.md')" in result.stdout, result.stdout


def test_root_support_not_false_flagged():
    result = run_case("references/inside.md", outside_exists=False, root_reference="references/root.md")
    assert "('software-development', 'references/root.md')" not in result.stdout, result.stdout


def test_path_traversal_flagged_as_unsafe():
    result = run_case("references/../../../escape.md", outside_exists=True)
    assert result.returncode != 0, result.stdout
    assert "unsafe_support" in result.stdout, result.stdout
