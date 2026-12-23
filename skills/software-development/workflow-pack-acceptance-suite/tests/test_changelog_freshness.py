import importlib.util
import os
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]


def _module():
    path = PACK / "scripts/changelog_freshness.py"
    assert path.is_file(), "CHANGELOG freshness helper is missing"
    spec = importlib.util.spec_from_file_location("changelog_freshness", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _file(root, name, mtime):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("fixture\n")
    os.utime(path, (mtime, mtime))
    return path


def test_non_skill_pack_files_drive_freshness_and_generated_files_do_not(tmp_path):
    helper = _module()
    root = tmp_path / "pack"
    root.mkdir()
    _file(root, "skill/SKILL.md", 100)
    _file(root, "scripts/source.py", 200)
    _file(root, "CHANGELOG.md", 100)
    _file(root, "archive/old.md", 500)
    _file(root, ".hermes/state/transient.json", 600)
    _file(root, "scripts/__pycache__/source.pyc", 700)

    latest = helper.latest_pack_mtime(root)
    assert latest == 200
    assert helper.freshness_state(100, latest, 200 + 86400) == "GRACE"
    assert helper.freshness_state(100, latest, 200 + 8 * 86400) == "STALE"
    assert helper.freshness_state(250, latest, 300) == "CURRENT"
