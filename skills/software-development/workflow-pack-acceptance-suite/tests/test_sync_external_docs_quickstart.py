from __future__ import annotations

import importlib.util
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]
SCRIPT = PACK / "scripts/sync-external-docs.py"

STATS = {
    "skills": 67,
    "scripts_total": 42,
    "shared_refs": 20,
    "shared_refs_total": 21,
    "version": "3.11.3",
    "templates": 16,
    "version_groups": {"3.11.3": ["skill"]},
}

EN_SOURCE = (
    "> **Measured inventory**: `python3.11 scripts/check-inventory-counts.py` \u2192 "
    "`skills=67 scripts=41 shared_refs=20 (Markdown; including JSON=21) version=3.11.3`. "
    "Inventory is not activation, enforcement or acceptance.\n"
)
ZH_SOURCE = (
    "> **\u5b9e\u6d4b\u5e93\u5b58**\uff1a`python3.11 scripts/check-inventory-counts.py` \u2192 "
    "`skills=67 scripts=41 shared_refs=20 (Markdown; including JSON=21) version=3.11.3`\u3002"
    "\u5e93\u5b58\u4e0d\u4ee3\u8868\u6fc0\u6d3b\u3002\n"
)


def _module():
    spec = importlib.util.spec_from_file_location("sync_external_docs_quickstart", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_quickstart_command_output_inventory_is_updated_and_checked():
    module = _module()
    updated, changes = module.update_training(EN_SOURCE, STATS)

    assert "scripts=42" in updated
    assert updated.startswith(
        "> **Measured inventory**: `python3.11 scripts/check-inventory-counts.py` \u2192 `skills=67 scripts=42 "
    )
    assert updated.endswith("Inventory is not activation, enforcement or acceptance.\n")
    assert changes
    assert module.stale_current_prose(EN_SOURCE, STATS)
    assert module.stale_current_prose(updated, STATS) == []


def test_quickstart_chinese_command_output_inventory_is_updated_and_checked():
    module = _module()
    updated, changes = module.update_workflow(ZH_SOURCE, STATS)

    assert "> **\u5b9e\u6d4b\u5e93\u5b58**\uff1a`python3.11 scripts/check-inventory-counts.py` \u2192 `skills=67 scripts=42" in updated
    assert updated.endswith("\u5e93\u5b58\u4e0d\u4ee3\u8868\u6fc0\u6d3b\u3002\n")
    assert changes
    assert module.stale_current_prose(ZH_SOURCE, STATS)
    assert module.stale_current_prose(updated, STATS) == []
