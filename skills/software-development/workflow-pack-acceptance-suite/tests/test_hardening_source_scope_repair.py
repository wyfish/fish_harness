"""Source-scope regressions: retain evidence but scan all actual skill sources."""
import ast
import subprocess
import sys
from pathlib import Path

import pytest

from test_commercial_hardening_audit import AUDIT, make_pack


EVIDENCE_DIRS = (
    ".hermes", ".state", ".git", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".ruff_cache",
)


def run_audit(pack):
    result = subprocess.run(
        [sys.executable, str(AUDIT), str(pack)],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode in (0, 1), result.stderr
    return result


def suspicious(result):
    line = next(line for line in result.stdout.splitlines() if line.startswith("suspicious:"))
    return ast.literal_eval(line.split(":", 1)[1].strip())


@pytest.mark.parametrize("directory", EVIDENCE_DIRS)
def test_canonical_evidence_and_cache_dirs_not_source(tmp_path, directory):
    pack = tmp_path / "pack"
    make_pack(pack, "references/inside.md")
    path = pack / "demo" / directory / "historical-fixture.md"
    path.parent.mkdir(parents=True)
    content = "File unchanged " + "since last read: archived fixture evidence"
    path.write_text(content)
    result = run_audit(pack)
    assert suspicious(result) == [], result.stdout
    assert path.read_text() == content  # exclusion must never remove history


@pytest.mark.parametrize("directory", ("references", "scripts", "tests", ".github", "cache"))
def test_actual_skill_sources_still_flagged(tmp_path, directory):
    pack = tmp_path / "pack"
    make_pack(pack, "references/inside.md")
    path = pack / "demo" / directory / "poisoned.md"
    path.parent.mkdir(parents=True)
    path.write_text("File unchanged " + "since last read: actual source corruption")
    result = run_audit(pack)
    assert result.returncode == 1
    assert str(path.relative_to(pack)) in {entry[0] for entry in suspicious(result)}


def test_actual_skill_entry_with_corruption_still_flagged(tmp_path):
    pack = tmp_path / "pack"
    make_pack(pack, "references/inside.md")
    path = pack / "demo" / "SKILL.md"
    path.write_text("File unchanged " + "since last read\n" + path.read_text())
    result = run_audit(pack)
    assert result.returncode == 1
    assert "demo/SKILL.md" in {entry[0] for entry in suspicious(result)}


def test_similarly_named_evidence_directory_is_still_source(tmp_path):
    pack = tmp_path / "pack"
    make_pack(pack, "references/inside.md")
    path = pack / "demo" / ".hermes-source" / "poisoned.md"
    path.parent.mkdir()
    path.write_text("File unchanged " + "since last read: actual source corruption")
    assert str(path.relative_to(pack)) in {entry[0] for entry in suspicious(run_audit(pack))}


def test_tiny_source_markdown_still_flagged(tmp_path):
    pack = tmp_path / "pack"
    make_pack(pack, "references/inside.md")
    path = pack / "demo" / "tiny.md"
    path.write_text("stub")
    assert ("demo/tiny.md", 4) in suspicious(run_audit(pack))


def test_local_missing_support_cannot_be_called_external(tmp_path):
    pack = tmp_path / "pack"
    make_pack(pack, "scripts/test_suite.py")
    with (pack / "demo" / "SKILL.md").open("a") as stream:
        stream.write("\nThis mentions an external portable pack.\n")
    result = run_audit(pack)
    assert "('demo', 'scripts/test_suite.py')" in result.stdout
    assert result.returncode == 1


def test_explicit_external_path_not_local_support(tmp_path):
    pack = tmp_path / "pack"
    make_pack(pack, "~/ai_tools/portable-dev-pack/scripts/test_suite.py")
    result = run_audit(pack)
    assert "missing_support: []" in result.stdout, result.stdout
