"""I1: filesystem inventory and metric-only external sync; no maturity renewal."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[2]


def load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, PACK / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def inventory():
    return load_script("check-inventory-counts")


@pytest.fixture
def sync():
    return load_script("sync-external-docs")


@pytest.fixture
def pack(tmp_path: Path) -> Path:
    def put(relative: str, content: str = "") -> None:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    put("SKILL.md", "---\nversion: 1.2.3\npack_scripts: 2\n---\n"
        "2 skills (1 sub-skills plus this root entry), 20 shared reference documents.\n")
    put("workflow-shared-references/SKILL.md", "---\nversion: 1.2.3\n---\n")
    put("scripts/root.py")
    put("workflow-shared-references/scripts/tool.py")
    for index in range(19):
        put(f"workflow-shared-references/references/ref-{index}.md")
    put("workflow-shared-references/references/route-contracts.json", "{}")
    put("pack-support.yaml", "pack_version: 1.2.3\n")
    put("workflow-shared-references/capability-matrix.json", '{"pack_version": "1.2.3"}')
    put("workflow-shared-references/references/skill-index.md",
        "all 2 skills in the software-development workflow pack (v1.2.3)\n")
    for name in ("README.md", "README.zh-CN.md"):
        put(name, "| `workflow-shared-references` | 1.2.3 |\n")
    return tmp_path


def test_reference_contract_distinguishes_markdown_from_json(inventory, sync, pack):
    stats = sync.count_pack(pack)
    assert inventory.count_shared_refs(pack) == stats["shared_refs"] == 20
    assert inventory.count_shared_refs(pack, include_json=True) == stats["shared_refs_total"] == 21


def test_only_root_and_immediate_skill_manifests_are_inventory(inventory, sync, pack):
    nested = pack / "archive/old/SKILL.md"
    nested.parent.mkdir(parents=True)
    nested.write_text("---\nversion: 0.0.0\n---\n")
    assert inventory.count_skills(pack) == sync.count_pack(pack)["skills"] == 2


@pytest.mark.parametrize("directory", ["archive", "orphans", ".archive"])
def test_archival_manifests_and_assets_are_not_active_inventory(
    inventory, sync, pack, monkeypatch, capsys, directory
):
    # An immediate SKILL.md must not turn a reserved archive into an active skill.
    for relative, content in {
        "SKILL.md": "---\nversion: 0.0.0\n---\n",
        "scripts/old.py": "",
        "templates/old.md": "",
        "nested/SKILL.md": "---\nversion: 0.0.0\n---\n",
        "nested/scripts/old.py": "",
    }.items():
        path = pack / directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    stats = sync.count_pack(pack)
    assert inventory.skill_manifests(pack) == [
        pack / "SKILL.md", pack / "workflow-shared-references/SKILL.md"
    ]
    assert inventory.count_skills(pack) == stats["skills"] == 2
    assert inventory.count_scripts(pack) == stats["scripts_total"] == 2
    assert stats["templates"] == 0
    assert stats["version_groups"] == {
        "1.2.3": ["workflow-shared-references", "software-development"]
    }
    monkeypatch.setattr(inventory, "PACK", pack)
    assert inventory.main() == 0
    assert "PASS" in capsys.readouterr().out


def test_archive_like_active_names_are_not_over_excluded(inventory, sync, pack):
    path = pack / "archive-tools/SKILL.md"
    path.parent.mkdir()
    path.write_text("---\nversion: 1.2.3\n---\n")
    assert inventory.count_skills(pack) == sync.count_pack(pack)["skills"] == 3


def test_non_skill_scripts_do_not_count(inventory, sync, pack):
    orphan = pack / "archive/scripts/old.py"
    orphan.parent.mkdir(parents=True)
    orphan.write_text("")
    assert inventory.count_scripts(pack) == sync.count_pack(pack)["scripts_total"] == 2


def test_missing_skill_fails_inventory(inventory, sync, pack, monkeypatch, capsys):
    (pack / "workflow-shared-references/SKILL.md").unlink()
    monkeypatch.setattr(inventory, "PACK", pack)
    assert inventory.main() == 1
    assert "skills clause says 2, actual 1" in capsys.readouterr().out
    assert sync.count_pack(pack)["skills"] == 1


def test_added_script_fails_inventory_and_updates_sync(inventory, sync, pack, monkeypatch, capsys):
    (pack / "scripts/new.py").write_text("")
    monkeypatch.setattr(inventory, "PACK", pack)
    assert inventory.main() == 1
    assert "pack_scripts frontmatter says 2, actual 3" in capsys.readouterr().out
    stats = sync.count_pack(pack)
    assert stats["scripts_total"] == 3
    updated, changes = sync.update_workflow("| 可执行脚本 | 2 |", stats)
    assert updated == "| 可执行脚本 | 3 |" and changes


def test_skill_version_drift_fails_inventory(inventory, sync, pack, monkeypatch, capsys):
    (pack / "workflow-shared-references/SKILL.md").write_text("---\nversion: 1.2.4\n---\n")
    monkeypatch.setattr(inventory, "PACK", pack)
    assert inventory.main() == 1
    assert "version" in capsys.readouterr().out.lower()
    assert sync.count_pack(pack)["version_groups"] == {
        "1.2.4": ["workflow-shared-references"], "1.2.3": ["software-development"]}


def test_external_inventory_and_version_stale_prose(sync, pack):
    stats = sync.count_pack(pack)
    text = "当前分类共有 99 skills\n共享规范索引：21 个引用文件\nSoftware Development Skills（v9.9.9"
    assert len(sync.stale_current_prose(text, stats)) == 3
    assert not sync.stale_current_prose("当前分类共有 2 skills\n共享规范索引：20 个 Markdown 引用文件", stats)


@pytest.mark.parametrize("updater,text", [
    ("update_training", "内部工程方法成熟度：12/100。\n商业成熟度分层：受控客户交付13/100；公开规模化商业产品14/100。\n多 Agent 协作：15/100，旧记录"),
    ("update_workflow", "| 内部工程方法成熟度 | 12/100 |\n| 受控客户交付能力 | 13/100 |\n| 公开规模化商业产品 | 14/100 |\n| 多 Agent 协作 | 15/100 |"),
    ("update_training", "内部工程方法成熟度：unknown/pending。\n商业成熟度分层：unknown/pending。\n多 Agent 协作：unknown/pending"),
    ("update_workflow", "| 内部工程方法成熟度 | unknown/pending |\n| 多 Agent 协作 | unknown/pending |"),
])
def test_metric_sync_never_renews_maturity_or_history(sync, pack, updater, text):
    # A dated record and an unsigned current score alike remain outside the
    # count/version updater's authority; absent signed evidence stays unknown.
    original = "## 2026-08-17 historical assessment\n" + text
    assert getattr(sync, updater)(original, sync.count_pack(pack)) == (original, [])


def test_count_and_version_updates_continue_without_maturity_rewrite(sync, pack):
    stats = sync.count_pack(pack)
    text = "当前 Software Development Skills（v9.9.9，99 skills，99 个可执行脚本，99 个共享引用）\n内部工程方法成熟度：unknown/pending。"
    updated, changes = sync.update_training(text, stats)
    assert "v1.2.3，2 skills，2 个可执行脚本，20 个共享引用" in updated
    assert "内部工程方法成熟度：unknown/pending。" in updated
    assert len(changes) == 1


@pytest.mark.parametrize("relative,text", [
    ("pack-support.yaml", "pack_version: 9.9.9\n"),
    ("workflow-shared-references/capability-matrix.json", '{"pack_version":"9.9.9"}'),
    ("workflow-shared-references/references/skill-index.md", "all 2 skills in the software-development workflow pack (v9.9.9)\n"),
    ("README.md", "| `workflow-shared-references` | 9.9.9 |\n"),
    ("README.zh-CN.md", "| `workflow-shared-references` | 1.2.3 |\n| `workflow-shared-references` | 1.2.3 |\n"),
])
def test_single_inventory_owner_covers_all_canonical_sources(inventory, pack, monkeypatch, relative, text):
    (pack / relative).write_text(text)
    monkeypatch.setattr(inventory, "PACK", pack)
    assert inventory.main() == 1


def test_missing_canonical_version_source_fails_inventory(inventory, pack, monkeypatch):
    (pack / "pack-support.yaml").unlink()
    monkeypatch.setattr(inventory, "PACK", pack)
    assert inventory.main() == 1

