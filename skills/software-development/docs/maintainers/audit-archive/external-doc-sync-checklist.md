# External Documentation Sync Checklist

The structural audit (Track A) validates SKILL.md files and pack-internal root docs
(README, QUICKSTART, etc.) via `references/root-doc-audit-checklist.md`. However, this
pack also has external reference/training documents that sit outside `~/.hermes/skills/`
but reference pack state metrics (version, skill count, script count, template count,
version groups, etc.). After any material pack change — version bump, skill add/merge/delete,
script add — these external docs need manual verification.

## Known External Docs

| Document | Location | What to check |
|----------|----------|---------------|
| Pack workflow doc | `~/ai_tools/hermes-software-development-skills-workflow.md` | Section 九: 当前状态 — all metric rows (技能总数, 可执行脚本, 执行模板, 版本组, 共享引用) |
| Pack training doc | `~/ai_tools/software-development-training-manual.zh-CN.md` | Appendix D `## 附录 D：技能地图` — numbered inventory must equal the live pack exactly (`workflow-pack-acceptance-suite/tests/test_external_skill_map.py`); English twin: `software-development-training-manual.md` Appendix D | 

## Sync Protocol

After any pack change (version bump, skill add/merge/delete):

1. **Count current state** from the pack itself:
   ```bash
   find . -name "SKILL.md" -not -path "*/archive/*" | wc -l   # skill count
   find . \( -name "*.py" -o -name "*.sh" \) -not -path "*/archive/*" | wc -l   # script count
   find . -path "*/templates/*" -not -path "*/archive/*" | wc -l   # template count
   find . -name "SKILL.md" -exec grep -h "^version:" {} \; | sort -u   # version groups
   ```

2. **For each external doc**, read it and scan for stale numbers matching these patterns. Common stale signals:
   - `38 skills` (pack now has 39)
   - `7 个可执行脚本` (now 11)
   - `32 模板` (now 33)
   - `v2.5.1` or `v2.5.1 × 34` in version-group lines (all skills unified at v2.6.0)
   - Any numbered skill list where numbering jumps or has gaps (section 2.x in training doc)

3. **Patch stale values** using targeted find-and-replace. For structural renumbering (e.g., a skill was inserted into the middle of a numbered list), the safest approach is a bulk replacement of the entire list section.

## Pitfalls

1. **Don't trust the last sync.** External docs don't auto-update during pack restructures. If the training doc still says "38 skills 7 scripts," it was written before the last skill/script addition and is silently wrong.

2. **Numbering cascade.** Adding a skill to the middle of a section (e.g., inserting `autonomous-multi-agent` into section 2.4) shifts every subsequent skill number. Fix ALL sections after the insertion point, not just the inserted one.

3. **Version-group lines are the most commonly stale.** "v2.6.0 × 4, v2.5.1 × 34" gets out of date the moment the last v2.5.1 skill is upgraded. Replace with "全部 N skills 统一升级至 vX.Y.Z" when unified.

3a. **sync-external-docs.py regex: 个 is optional in Chinese number expressions.** The script regex for the conclusion line uses `\d+ 个可执行脚本` but the training doc uses `\d+ 可执行脚本` (without 个). Both forms are valid Chinese. When the regex misses, the conclusion line stays stale after --apply. Fix: use `\d+ (?:个)?可执行脚本` (make 个 optional with a non-capturing group). Without this fix, --apply will report "already in sync" while L1305 still carries the old version/script-count — a silent false negative.

4. **Quoted skill/script/template counts drift independently.**

5. **SKILL.md wc -l in fallback commands.** External docs often reproduce the `find . -name "SKILL.md" | wc -l` fallback from `workflow-shared-references` pitfalls. Each external copy must be updated independently when the pack count changes.

6. **Composite score drift between acceptance status and external docs.** After any re-scoring: (a) update `last-known-acceptance-status.md` first, (b) grep for `综合评分` in both `hermes-software-development-skills-workflow.md` and `software-development-skills-training.md`, (c) confirm all three carry the same value. The sync script validates version strings and script counts but not score values — this is a manual verification gate.