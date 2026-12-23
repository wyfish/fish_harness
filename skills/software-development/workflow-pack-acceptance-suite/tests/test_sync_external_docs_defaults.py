from __future__ import annotations

import importlib.util
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]
SCRIPT = PACK / "scripts/sync-external-docs.py"
EXPECTED_NAMES = {
    "software-development-training-manual.md",
    "software-development-training-manual.zh-CN.md",
    "software-development-quickstart.md",
    "software-development-quickstart.zh-CN.md",
}


def _module():
    spec = importlib.util.spec_from_file_location("sync_external_docs", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _stats():
    return {
        "skills": 67,
        "templates": 16,
        "scripts_total": 42,
        "shared_refs": 20,
        "shared_refs_total": 21,
        "version": "3.11.3",
        "version_groups": {"3.11.3": ["skill"]},
    }


def test_default_targets_are_current_bilingual_manuals_and_quickstarts():
    module = _module()
    defaults = set(getattr(module, "DEFAULT_TRAINING_DOCS", ()) + getattr(module, "DEFAULT_WORKFLOW_DOCS", ()))
    assert {path.name for path in defaults} == EXPECTED_NAMES
    assert all(path.is_file() for path in defaults)
    assert all("/software-development/" not in str(path) for path in defaults)


def test_inventory_sync_updates_english_and_chinese_metric_lines():
    module = _module()
    stale = "> **Measured inventory**: `skills=67 scripts=41 shared_refs=20 (Markdown; including JSON=21) version=3.11.3`\n"
    for updater in (module.update_training, module.update_workflow):
        updated, changes = updater(stale, _stats())
        assert "skills=67 scripts=42 shared_refs=20 (Markdown; including JSON=21) version=3.11.3" in updated
        assert changes
        assert module.stale_current_prose(updated, _stats()) == []

    stale_zh = "> **实测库存**: `skills=67 scripts=41 shared_refs=20 (Markdown; including JSON=21) version=3.11.3`\n"
    for updater in (module.update_training, module.update_workflow):
        updated, changes = updater(stale_zh, _stats())
        assert "scripts=42" in updated
        assert changes
        assert module.stale_current_prose(updated, _stats()) == []
