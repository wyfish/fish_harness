from __future__ import annotations

import importlib.util
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]
SCRIPT = PACK / "scripts/sync-external-docs.py"


def _module():
    spec = importlib.util.spec_from_file_location("sync_external_docs_fullwidth", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_fullwidth_chinese_inventory_separator_is_updated_and_checked():
    module = _module()
    stats = {
        "skills": 67,
        "scripts_total": 42,
        "shared_refs": 20,
        "shared_refs_total": 21,
        "version": "3.11.3",
        "templates": 16,
        "version_groups": {"3.11.3": ["skill"]},
    }
    source = "> **实测库存**：`skills=67 scripts=41 shared_refs=20 (Markdown; including JSON=21) version=3.11.3`\n"

    updated, changes = module.update_training(source, stats)

    assert updated == "> **实测库存**：`skills=67 scripts=42 shared_refs=20 (Markdown; including JSON=21) version=3.11.3`\n"
    assert changes
    assert module.stale_current_prose(source, stats)
    assert module.stale_current_prose(updated, stats) == []
