"""E5 regression: localized semantic segments and real root-doc references.

This is a bounded coverage guard, not a general translation-equivalence engine.
Historical archives are deliberately outside its controlled README surface.
"""
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

import pytest
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[2]
DOCS = ("README.md", "README.zh-CN.md")


def section(text: str, heading: str) -> str:
    """Extract a heading's body so unrelated mentions cannot satisfy coverage."""
    match = re.search(rf"^{re.escape(heading)}\n(.*?)(?=^#{{1,3}} |\Z)", text, re.M | re.S)
    assert match, f"semantic segment missing: {heading}"
    return match.group(1)


def paragraph(text: str, label: str) -> str:
    match = re.search(rf"^\*\*{re.escape(label)}[：:]\*\* (.+)$", text, re.M)
    assert match, f"semantic paragraph missing: {label}"
    return match.group(1)


def inventory_row(text: str, skill: str) -> str:
    match = re.search(rf"^\| `{re.escape(skill)}` \| [^|]+ \| (.+) \|$", text, re.M)
    assert match, f"inventory row missing: {skill}"
    return match.group(1)


@pytest.mark.parametrize("name", DOCS)
def test_exploratory_modes_have_localized_semantic_segments(name: str) -> None:
    text = (ROOT / name).read_text()
    zh = name.endswith("zh-CN.md")
    segment = section(text, "### Exploratory 路径" if zh else "### Exploratory")
    # Both formal-brief and explicitly selected lightweight modes, not a waiver
    # inferred from a topic elsewhere or a No-Brief mention in a different doc.
    for token in ("brief", "No-Brief Mode", "keep/discard/next", "closeout"):
        assert token in segment, f"{name}: exploratory semantic segment lacks {token}"
    for token in (("完整探索模式", "显式", "仅记录主题", "轻量") if zh else
                  ("Full exploratory mode", "explicit", "only the topic", "lightweight")):
        assert token in segment, f"{name}: mode boundary lacks {token}"
    assert "final-verification" in segment
    assert ("而不是" if zh else "not") in segment


@pytest.mark.parametrize("name", DOCS)
def test_build_artifact_semantics_match_real_cleanup_cli(name: str) -> None:
    text = (ROOT / name).read_text()
    zh = name.endswith("zh-CN.md")
    segment = paragraph(text, "构建产物" if zh else "Build artifacts")
    for token in ("dist/", ".gitignore", "scripts/cleanup-artifacts.sh", "__pycache__/",
                  "*.pyc", ".pytest_cache/", "--apply"):
        assert token in segment, f"{name}: build artifact paragraph lacks {token}"
    assert ("默认仅预览" if zh else "dry-run by default") in segment
    # Prose must follow the actual CLI, not invent an automatic removal policy.
    cli = (ROOT / "scripts/cleanup-artifacts.sh").read_text()
    assert 'APPLY=false' in cli and '"--apply"' in cli
    assert "dist/" in (ROOT / ".gitignore").read_text().splitlines()


@pytest.mark.parametrize("name", DOCS)
def test_language_coverage_limits_are_in_one_semantic_paragraph(name: str) -> None:
    zh = name.endswith("zh-CN.md")
    segment = paragraph((ROOT / name).read_text(), "语言覆盖" if zh else "Language coverage")
    for token in ("Java", "java-ecosystem", "spring-*", "Python", "Node/TypeScript",
                  "Go", "Rust", "C#/.NET"):
        assert token in segment, f"{name}: language boundary lacks {token}"
    for token in (("四个", "各有一个技能", "四份按需引用", "前端和移动端", "单个技能",
                   "暂无专用技能", "真实使用需求", "最小可行", "需求驱动") if zh else
                  ("four", "one skill plus four on-demand references", "frontend and mobile",
                   "single skills", "no dedicated skills yet", "real usage demand",
                   "minimal-viable", "demand-driven")):
        assert token in segment, f"{name}: ecosystem limit lacks {token}"


@pytest.mark.parametrize("name", DOCS)
@pytest.mark.parametrize("skill,en,zh", [
    ("subagent-driven-development", ("explicit packets", "two-stage review", "human oversight", "result caching"),
     ("显式 packet", "两阶段 review", "人工 oversight", "结果缓存")),
    ("ci-cd-integration", ("GitHub Actions", "GitLab CI", "pre-commit hooks", "pack audit CI"),
     ("GitHub Actions", "GitLab CI", "pre-commit hooks", "pack 审计 CI")),
])
def test_inventory_capabilities_are_present_in_the_correct_row(name, skill, en, zh) -> None:
    row = inventory_row((ROOT / name).read_text(), skill)
    for token in (zh if name.endswith("zh-CN.md") else en):
        assert token in row, f"{name}: {skill} semantic row lacks {token}"


def declared_references(text: str) -> set[str]:
    """Check explicit backticked local doc/script refs, not generated AGENTS.md."""
    refs = set(re.findall(r"`([^`\n]+\.(?:md|json|sh))`", text))
    # AGENTS.md describes the portable generated output, not a local document.
    refs.discard("AGENTS.md")
    return refs


@pytest.mark.parametrize("name", DOCS)
def test_root_readme_links_and_declared_documents_resolve(name: str) -> None:
    text = (ROOT / name).read_text()
    refs = declared_references(text)
    parser = MarkdownIt("commonmark").enable("table")
    for token in parser.parse(text):
        for child in token.children or []:
            if child.type in ("link_open", "image"):
                ref = child.attrGet("href" if child.type == "link_open" else "src")
                assert isinstance(ref, str), f"{name}: malformed Markdown reference"
                refs.add(ref)
    missing = []
    for ref in sorted(refs):
        parsed = urlsplit(ref)
        assert not (parsed.scheme or parsed.netloc), (
            f"{name}: new remote reference needs a real network check: {ref}"
        )
        path = ROOT / unquote(parsed.path) if parsed.path else ROOT / name
        if not path.is_file():
            missing.append(ref)
        elif parsed.fragment:
            headings = re.findall(r"^#{1,6} (.+)$", path.read_text(), re.M)
            anchors = {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in headings}
            assert unquote(parsed.fragment) in anchors, f"{name}: unresolved fragment {ref}"
    assert not missing, f"{name}: unresolved declared local references: {missing}"
    assert "codex-kimi-hermes-defaults.md" not in refs


def root_entry_conflicts(text: str) -> list[str]:
    """Bounded guards for previously reproduced root entry/canon drift."""
    conflicts = []
    if re.search(r"(?:has|有)\s*(?:six|6|六)(?:\s+routes|条路径)", text, re.I):
        conflicts.append("obsolete six-route model")
    if re.search(r"Primary entry points\s*:", text, re.I):
        conflicts.append("competing primary entries")
    if re.search(r"Bypass deliberately with\s+`git commit --no-verify`", text, re.I):
        conflicts.append("unqualified hook bypass")
    return conflicts


@pytest.mark.parametrize("name", ("INSTALL.md", "INSTALL.zh-CN.md", "DESCRIPTION.md",
                                  "workflow-pack-acceptance-suite/references/root-doc-audit-checklist.md"))
def test_controlled_root_entry_and_route_projection(name):
    import json
    text = (ROOT / name).read_text()
    assert not root_entry_conflicts(text)
    assert "route-contracts.json" in text
    if name.startswith("INSTALL"):
        routes = json.loads((ROOT / "workflow-shared-references/references/route-contracts.json").read_text())["routes"]
        assert len(routes) == 8
        assert all(f"`{route}`" in text for route in routes)
        assert "--delete" in text and "--delete" not in "\n".join(bash_blocks(text))
        assert "no-verify" in text and "waiver" in text
        assert "session" in text and "native" in text
        assert text.count("./scripts/run-pack-audit.sh") == 1
        assert "python3 autonomous-multi-agent/tests/run_validation.py" not in text


@pytest.mark.parametrize("drift", (
    "The current runtime model has six routes:",
    "当前运行模型有六条路径：",
    "Primary entry points:",
    "Bypass deliberately with `git commit --no-verify`.",
))
def test_old_root_drift_is_rejected_wherever_relocated(drift):
    for name in ("INSTALL.md", "INSTALL.zh-CN.md", "DESCRIPTION.md"):
        text = (ROOT / name).read_text()
        for offset in (0, len(text) // 2, len(text)):
            assert root_entry_conflicts(text[:offset] + "\n\n" + drift + "\n\n" + text[offset:])


def bash_blocks(text: str) -> list[str]:
    return re.findall(r"```bash\n(.*?)\n```", text, re.S)


def test_install_copy_and_backup_shell_are_bilingual_equivalent():
    def commands(name):
        return ["\n".join(line for line in block.splitlines()
                          if not line.lstrip().startswith("#"))
                for block in bash_blocks((ROOT / name).read_text())[:2]]
    assert commands("INSTALL.md") == commands("INSTALL.zh-CN.md")


@pytest.mark.parametrize("name", ("INSTALL.md", "INSTALL.zh-CN.md"))
def test_documented_first_copy_backup_and_manual_rollback(tmp_path, name):
    """Execute only isolated fixtures, never real HOME/profile installation."""
    import os
    import subprocess
    import shutil
    assert shutil.which("rsync"), "documented rsync prerequisite is missing"
    copy, backup = bash_blocks((ROOT / name).read_text())[:2]
    env = {k: v for k, v in os.environ.items() if k not in ("SOURCE", "TARGET", "BACKUP")}
    env["HOME"] = str(tmp_path)
    source = tmp_path / "source space 中文"
    source.mkdir()
    (source / "SKILL.md").write_text("new pack\n")
    (source / "current.txt").write_text("new content\n")
    target = tmp_path / "approved install 中文"
    saved = tmp_path / "saved dirty tree 中文"

    def run(command, **values):
        return subprocess.run(["bash", "-c", command], env={**env, **values},
                              cwd=tmp_path, capture_output=True, text=True)

    # Missing TARGET/source and existing targets fail closed without overwriting.
    assert run(copy, SOURCE=str(source)).returncode != 0
    assert not target.exists()
    assert run(copy, SOURCE=str(tmp_path / "missing"), TARGET=str(target)).returncode != 0
    assert not target.exists()
    assert run(copy, SOURCE=str(source), TARGET=str(target)).returncode == 0
    assert (target / "SKILL.md").read_bytes() == (source / "SKILL.md").read_bytes()
    (target / "SKILL.md").write_text("local customization\n")
    (target / "obsolete.txt").write_text("old managed sentinel\n")
    assert run(copy, SOURCE=str(source), TARGET=str(target)).returncode != 0
    assert (target / "SKILL.md").read_text() == "local customization\n"
    assert (target / "obsolete.txt").is_file()
    assert run(backup, TARGET=str(target), BACKUP="relative").returncode != 0
    saved.mkdir()
    assert run(backup, TARGET=str(target), BACKUP=str(saved)).returncode != 0
    saved.rmdir()
    assert run(backup, TARGET=str(target), BACKUP=str(saved)).returncode == 0
    assert (saved / "SKILL.md").read_text() == "local customization\n"
    assert (saved / "obsolete.txt").is_file() and not target.exists()
    assert run(copy, SOURCE=str(source), TARGET=str(target)).returncode == 0
    assert not (target / "obsolete.txt").exists()
    assert (saved / "obsolete.txt").is_file()
    # Manual rollback: quarantine, verify absent, restore exact backup path.
    quarantine = tmp_path / "quarantine new tree"
    target.rename(quarantine)
    assert not target.exists()
    assert run('mv "$BACKUP" "$TARGET"', TARGET=str(target), BACKUP=str(saved)).returncode == 0
    assert (target / "SKILL.md").read_text() == "local customization\n"
    assert (target / "obsolete.txt").is_file()
    assert (quarantine / "SKILL.md").read_bytes() == (source / "SKILL.md").read_bytes()
    # Reject dangling target links and recursive copies into the source tree.
    link = tmp_path / "dangling target"
    link.symlink_to(tmp_path / "absent")
    assert run(copy, SOURCE=str(source), TARGET=str(link)).returncode != 0
    nested = source / "recursive target"
    assert run(copy, SOURCE=str(source), TARGET=str(nested)).returncode != 0
    assert not nested.exists()


PACK_CI_SOURCES = (
    '.github/workflows/software-skill-pack-audit.yml',
    'ci-cd-integration/templates/software-skill-pack-audit.yml',
    'ci-cd-integration/templates/pack-ci-workflow.md',
)


def pack_ci_workflow(name):
    import yaml
    text = (ROOT / name).read_text()
    if name.endswith('.md'):
        match = re.search(r'```yaml\n(.*?)\n```', text, re.S)
        assert match, f'{name}: missing workflow excerpt'
        text = match.group(1)
    return yaml.safe_load(text)


@pytest.mark.parametrize('name', PACK_CI_SOURCES)
def test_configured_pack_ci_installs_bilingual_test_dependencies(name):
    import shlex
    workflow = pack_ci_workflow(name)
    steps = workflow['jobs']['audit']['steps']
    install = next(step['run'] for step in steps if 'pip install' in step.get('run', ''))
    assert {'pyyaml', 'pytest', 'markdown-it-py'} <= set(shlex.split(install))


@pytest.mark.parametrize('name', PACK_CI_SOURCES)
def test_configured_pack_ci_uses_one_owning_runner_and_matrix_python(tmp_path, name):
    """Exercise only workflow wiring and actual selection prefix, not the audit."""
    import os
    import subprocess
    import sys
    workflow = pack_ci_workflow(name)
    steps = workflow['jobs']['audit']['steps']
    commands = '\n'.join(step.get('run', '') for step in steps)
    assert commands.count('./scripts/run-pack-audit.sh') == 1
    for owned in ('run_validation.py', 'comprehensive_suite.py', 'check_capability_matrix.py', '-m pytest'):
        assert owned not in commands
    runner = (ROOT / 'scripts/run-pack-audit.sh').read_text()
    # Compilation is distinct only while the current runner does not own it.
    if 'compileall' in runner:
        assert 'compileall' not in commands
    audit = next(step['run'] for step in steps if './scripts/run-pack-audit.sh' in step.get('run', ''))
    # Select only interpreter discovery, not the new audit/check dispatch.
    selection_end = runner.index('if [ "$CHECK_ONLY"')
    selection = runner[runner.index('# pack-support.yaml'):selection_end]
    scripts = tmp_path / 'scripts'
    scripts.mkdir()
    probe = scripts / 'run-pack-audit.sh'
    probe.write_text('#!/usr/bin/env bash\nset -euo pipefail\n' + selection +
                     '\n"$PYTHON" -c \'import sys; print("MATRIX_PROBE=" + str(sys.version_info[:2]))\'\n')
    probe.chmod(0o755)
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    (bin_dir / 'python').symlink_to(sys.executable)
    # A preferred competing interpreter must not steal the configured matrix job.
    competitor = bin_dir / 'python3.13'
    competitor.write_text('#!/usr/bin/env bash\necho WRONG_MATRIX\nexit 0\n')
    competitor.chmod(0o755)
    env = {**os.environ, 'PATH': str(bin_dir) + os.pathsep + os.environ['PATH'],
           'RUNNER_TEMP': str(tmp_path), 'PYTHONDONTWRITEBYTECODE': '1'}
    result = subprocess.run(['bash', '-e', '-o', 'pipefail', '-c', audit],
                            cwd=tmp_path, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'WRONG_MATRIX' not in result.stderr
    assert f'MATRIX_PROBE={sys.version_info[:2]}' in result.stdout


@pytest.mark.parametrize('name', PACK_CI_SOURCES[1:])
def test_ci_template_technical_steps_match_maintained_workflow(name):
    def technical(workflow):
        return [step['run'] for step in workflow['jobs']['audit']['steps']
                if 'run' in step and step.get('name') != 'Legal release surface']
    assert technical(pack_ci_workflow(name)) == technical(pack_ci_workflow(PACK_CI_SOURCES[0]))


def test_ci_skill_projects_configured_runner_ownership():
    text = (ROOT / 'ci-cd-integration/SKILL.md').read_text()
    projection = section(text, '## Workflow-Pack Audit CI Template')
    assert 'Separate steps retain only distinct responsibilities: Python compilation, the Multi-Agent' not in projection
    assert 'configured CI' in projection
    assert 'not a hosted run' in projection
    assert 'Do not append' in projection
    assert 'matrix interpreter' in projection
    assert 'markdown-it-py' in projection
