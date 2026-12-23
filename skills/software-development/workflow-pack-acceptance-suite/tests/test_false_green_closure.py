"""Close the remaining false-green paths found by this cycle's acceptance review.

Three independent defects, one slice: the implementation stage still honoured a
self-filled skip waiver, a deleted CHANGELOG was reported as git-current, and an
inventory header whose punctuation drifted off the recognised grammar was neither
rewritten nor reported.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]
SCRIPTS = PACK / "workflow-shared-references/scripts"
STATS = {
    "skills": 67,
    "scripts_total": 42,
    "shared_refs": 20,
    "shared_refs_total": 21,
    "version": "3.11.3",
    "templates": 16,
    "version_groups": {"3.11.3": ["skill"]},
}


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _validator():
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    return _load(SCRIPTS / "lane_contract_validator.py", "lane_contract_validator_closure")


def test_self_filled_waiver_cannot_enter_implementation(tmp_path):
    validator = _validator()
    (tmp_path / "tdd.json").write_text(
        '{"status": "SKIPPED", "waiver": {"reason": "self written exception", '
        '"approved_by": "self"}}'
    )

    assert validator.tdd_valid(tmp_path, "standard", "implementation") is False


def test_missing_changelog_is_unknown_not_current(tmp_path):
    freshness = _load(PACK / "scripts/changelog_freshness.py", "changelog_freshness_closure")
    repo = tmp_path / "repo"
    repo.mkdir()
    git = ("git", "-C", str(repo))
    subprocess.run((*git, "init", "-q"), check=True)
    subprocess.run((*git, "config", "user.email", "review@example.invalid"), check=True)
    subprocess.run((*git, "config", "user.name", "reviewer"), check=True)
    (repo / "CHANGELOG.md").write_text("# Changelog\n\n- entry\n")
    (repo / "src.py").write_text("value = 1\n")
    subprocess.run((*git, "add", "."), check=True)
    subprocess.run((*git, "commit", "-q", "-m", "add changelog and source"), check=True)
    (repo / "CHANGELOG.md").unlink()
    subprocess.run((*git, "add", "-A"), check=True)
    subprocess.run((*git, "commit", "-q", "-m", "delete changelog"), check=True)
    (repo / "src.py").write_text("value = 2\n")
    subprocess.run((*git, "add", "src.py"), check=True)
    subprocess.run((*git, "commit", "-q", "-m", "change source"), check=True)

    assert freshness.git_freshness(repo) == "UNKNOWN"


def test_unrecognised_inventory_header_is_reported_not_skipped():
    sync = _load(PACK / "scripts/sync-external-docs.py", "sync_external_docs_closure")
    content = (
        "> **\u5b9e\u6d4b\u5e93\u5b58**\uff1a`skills=67 scripts=42 shared_refs=20 "
        "(Markdown; including JSON=21) version=3.11.3`\n"
        "> **\u5b9e\u6d4b\u5e93\u5b58**\uff08\u624b\u5199\uff09\uff1a`skills=61 scripts=35 shared_refs=12 version=3.2.2`\n"
    )

    stale = sync.stale_current_prose(content, STATS)

    assert any(item.startswith("UNRECOGNIZED") for item in stale), stale
