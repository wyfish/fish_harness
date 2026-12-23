"""Regression tests for inventory, CI, sync portability, and Python support truth."""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml


PACK = Path(__file__).resolve().parents[2]
SYNC = PACK / "scripts" / "sync-external-docs.py"


def _skill_names() -> set[str]:
    names = {p.parent.name for p in PACK.glob("*/SKILL.md")}
    names.add("software-development")
    return names


def _inventory_names(path: Path) -> list[str]:
    return re.findall(r"^\| `([^`]+)` \|", path.read_text(), re.MULTILINE)


def test_readme_inventories_match_all_current_skills() -> None:
    # The tables enumerate 66 sub-skills; the root entry is documented outside
    # the table and is counted by _skill_names() for pack-wide current totals.
    expected = {p.parent.name for p in PACK.glob("*/SKILL.md")}
    for relative in ("README.md", "README.zh-CN.md"):
        names = _inventory_names(PACK / relative)
        assert len(names) == len(set(names)), f"{relative} has duplicate inventory rows"
        assert set(names) == expected, f"{relative} does not match current sub-skill manifests"
    assert "software-migration-auditing" in expected


def test_current_docs_use_actual_skill_count_and_next_candidate_version() -> None:
    count = len(_skill_names())
    assert count >= 42  # pack grows over time; lower bound guards against accidental deletions
    for relative in ("SKILL.md", "INSTALL.md", "INSTALL.zh-CN.md"):
        text = (PACK / relative).read_text()
        assert re.search(rf"\b{count}\b|{count}个", text)
        assert "41 skills" not in text
        assert "共有41个" not in text
    root = yaml.safe_load((PACK / "SKILL.md").read_text().split("---", 2)[1])
    # The root version must match the newest CHANGELOG entry (guards against
    # a CHANGELOG bump that never propagates to frontmatter, seen 2026-09-01).
    release = re.search(r"^## \[(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?)\]",
                        (PACK / "CHANGELOG.md").read_text(), re.MULTILINE)
    assert release is not None, "CHANGELOG has no semantic release header"
    newest = release.group(1)
    assert root["version"] == newest, f"root {root['version']} != CHANGELOG {newest}"


def _frontmatter(path: Path) -> dict[str, object]:
    return yaml.safe_load(path.read_text().split("---", 2)[1])


def _root_version() -> str:
    return str(_frontmatter(PACK / "SKILL.md")["version"])


def test_canonical_version_sources_are_uniform() -> None:
    """All present-tense release metadata must derive from root SKILL.md."""
    expected = _root_version()
    # Historical workflow evidence is not the current inventory. Keep every
    # other manifest (including unexpected current or hidden surfaces) visible.
    manifests = sorted(path for path in PACK.rglob("SKILL.md")
                       if path.relative_to(PACK).parts[:2] != (".hermes", "archive"))
    assert len(manifests) == 67, f"expected 67 current manifests, found {len(manifests)}"
    mismatches = {
        str(path.relative_to(PACK)): str(_frontmatter(path).get("version"))
        for path in manifests
        if str(_frontmatter(path).get("version")) != expected
    }
    assert not mismatches, f"SKILL.md version drift from {expected}: {mismatches}"

    support = yaml.safe_load((PACK / "pack-support.yaml").read_text())
    assert str(support["pack_version"]) == expected

    matrix = json.loads((PACK / "workflow-shared-references/capability-matrix.json").read_text())
    assert str(matrix["pack_version"]) == expected

    index = (PACK / "workflow-shared-references/references/skill-index.md").read_text()
    assert f"all 67 skills in the software-development workflow pack (v{expected})" in index

    portable = _frontmatter(PACK / "portable-dev-methodology/SKILL.md")
    assert portable["metadata"]["hermes"]["source_pack"] == f"software-development v{expected}"

    for relative in ("README.md", "README.zh-CN.md"):
        stale_rows = [
            line for line in (PACK / relative).read_text().splitlines()
            if re.match(r"^\| `[^`]+` \| \d+\.\d+\.\d+ \|", line) and f"| {expected} |" not in line
        ]
        assert not stale_rows, f"{relative} has stale inventory version rows: {stale_rows}"


def test_ci_runs_pytest_audit_and_python_matrix() -> None:
    workflow = yaml.safe_load((PACK / ".github/workflows/software-skill-pack-audit.yml").read_text())
    job = workflow["jobs"]["audit"]
    matrix = job["strategy"]["matrix"]["python-version"]
    assert matrix == ["3.10", "3.11", "3.12", "3.13"]
    support = yaml.safe_load((PACK / "pack-support.yaml").read_text())
    assert matrix == support["python"]["target_matrix"]
    assert job["strategy"]["matrix"]["os"] == support["platforms"]["target_ci_matrix"]
    commands = "\n".join(str(step.get("run", "")) for step in job["steps"])
    assert "pytest" in commands
    assert "run-pack-audit.sh" in commands
    # The canonical runner owns the harness; CI must not execute it twice.
    assert "run_validation.py" not in commands
    runner = (PACK / "scripts/run-pack-audit.sh").read_text()
    assert "run_validation.py" in runner


def test_pack_declares_python_310_plus_and_scripts_load_on_supported_runtimes() -> None:
    support = yaml.safe_load((PACK / "pack-support.yaml").read_text())
    assert support["python"]["minimum"] == "3.10"
    assert support["python"]["target_matrix"] == ["3.10", "3.11", "3.12", "3.13"]
    assert support["platforms"]["target_ci_matrix"] == ["ubuntu-22.04", "macos-14"]
    scripts = [
        PACK / "workflow-shared-references/scripts/lane_contract_validator.py",
        PACK / "security-review/scripts/security_enforcer.py",
        PACK / "team-coordination/scripts/review_notifier.py",
        PACK / "team-coordination/scripts/team_dashboard.py",
        PACK / "team-coordination/scripts/distributed_lock.py",
    ]
    for script in scripts:
        result = subprocess.run([sys.executable, str(script), "--help"], text=True, capture_output=True)
        assert result.returncode in (0, 2), result.stderr
        assert "TypeError: unsupported operand type" not in result.stderr


def test_sync_script_accepts_explicit_paths_and_catches_prose_drift(tmp_path: Path) -> None:
    training = tmp_path / "training.md"
    workflow = tmp_path / "workflow.md"
    training.write_text("当前 Software Development Skills（v3.2.1，42 skills，32 个可执行脚本，16 个共享引用）\n还有 41 skills\n")
    workflow.write_text("Hermes Software Development Skills（v3.2.1，42 skills）\n")
    result = subprocess.run([
        sys.executable, str(SYNC), "--check", "--pack-dir", str(PACK),
        "--training-doc", str(training), "--workflow-doc", str(workflow),
    ], text=True, capture_output=True)
    assert result.returncode == 1
    assert "stale prose" in (result.stdout + result.stderr).lower()


def test_sync_script_detects_stale_current_version_claims(tmp_path: Path) -> None:
    # Counts are correct; ONLY the present-tense version claim is stale, so the
    # detection is attributable to the version-freshness patterns alone.
    training = tmp_path / "training.md"
    workflow = tmp_path / "workflow.md"
    training.write_text("当前 Software Development Skills（v3.2.1，42 skills）的价值\n")
    workflow.write_text("| 版本 | v3.2.1（当前候选；各未修改子技能保留其内容版本） |\n")
    result = subprocess.run([
        sys.executable, str(SYNC), "--check", "--pack-dir", str(PACK),
        "--training-doc", str(training), "--workflow-doc", str(workflow),
    ], text=True, capture_output=True)
    assert result.returncode == 1
    assert "stale prose" in (result.stdout + result.stderr).lower()
    current_version = yaml.safe_load((PACK / "SKILL.md").read_text().split("---", 2)[1])["version"]
    actual_count = len(_skill_names())
    fresh = tmp_path / "fresh.md"
    fresh.write_text(f"当前 Software Development Skills（v{current_version}，{actual_count} skills）的价值\n")
    ok = subprocess.run([
        sys.executable, str(SYNC), "--check", "--pack-dir", str(PACK),
        "--training-doc", str(fresh), "--workflow-doc", str(fresh),
    ], text=True, capture_output=True)
    assert ok.returncode == 0
