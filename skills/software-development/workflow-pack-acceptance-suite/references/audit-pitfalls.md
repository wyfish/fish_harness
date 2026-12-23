# Audit Pitfalls & Edge Cases

## 5. Drift in Last Known Results

After any structural change, re-run Track A and update the status snapshot immediately.

## 6. Root-level support files misread as per-skill support

Document pack-level files with `./scripts/`, `./docs/`, or `.github/workflows/` prefixes.

## 7. Result-block bloat after every improvement

Keep the SKILL.md summary compact; move detailed records to `docs/maintainers/` or `references/`.

## 8. Audit PASS ≠ fully consistent

The structural audit validates SKILL.md files — frontmatter, versions, cross-references, shared-ref integrity. It does NOT validate root-level documentation (README.md, QUICKSTART, prompt-presets). After any bulk version upgrade: (a) README inventory table matches, (b) Removed list accurate, (c) quick-start guides reference existing skills, (d) no hardcoded external paths. A clean audit + stale README = misleading green dashboard.

## 9. Template-skill field drift

When a skill adds new output fields (task type enums, blocker labels, evidence handoff fields), templates lag behind. Run `./scripts/run-pack-audit.sh` for full pack verification; use `check_templates.py` directly only for focused diagnosis.

## 10. External entry SKILL.md version drift

`sync-external-docs.py` checks training/workflow docs — NOT `ai_tools/software-development/SKILL.md`. After version bump, manually verify external entry SKILL.md matches. Full procedure: `references/version-bump-runbook.md`.

## 11. ai_tools sync after every pack edit

The user maintains a portable copy under `ai_tools/software-development/`. After any SKILL.md edit or new reference file, sync changed files. `sync-external-docs.py` handles training/workflow docs but not individual skill files. Use `rsync` or manual copy.

## 12. sync-external-docs.py false negative on conclusion line

The regex `\d+ 个可执行脚本` misses `\d+ 可执行脚本` (without 个). After `--apply`, manually grep conclusion line. Fix: `\d+ (?:个)?可执行脚本`.

## 13. Multi-agent score inflation from script count

Adding scripts doesn't automatically improve scores. Each script must concretely improve a specific dimension. Run multi-agent capability audit before updating composite.

## 14. Version score drift across external docs

Composite score appears in last-known-acceptance-status.md plus the four maintained external documents. After a re-score they must agree. `sync-external-docs.py` validates the measured-inventory header (skills/scripts/shared_refs/version) but NOT score values — grep "综合评分" across every location by hand.

## 15. Cross-task validator silent crash

When `cross_task_validator.py` is updated, verify `check_api_contracts()` iterates `all_endpoints` keys correctly. Keys are strings (`"GET:/api/v1/users"`), not 2-tuples. `for (method, path), info in all_endpoints.items()` crashes with `ValueError`. Fix: `for key, info in all_endpoints.items()`.

## 16. README bilingual version drift

`sync-external-docs.py` checks training/workflow docs but does NOT verify README.md and README.zh-CN.md are at the same version. After any version bump: `grep -c '<version>' README.md` should equal `grep -c '<version>' README.zh-CN.md`. Found in production — README.zh-CN stuck at v2.7.0 while README.md was v3.0.0. Fix: bulk sed replace.

## 17. CHANGELOG gap after multi-version skip

When the pack jumps multiple versions (e.g., from v2.7.0 to v3.0.0 without intermediate CHANGELOG entries), the changelog appears complete at the top entry but is missing records. Run `grep '## \[' CHANGELOG.md` — the sequence must be continuous from current version down to the earliest. If v2.8.0 and v2.9.0 entries are missing, reconstruct from `last-known-acceptance-status.md` score trajectory and change logs.

## 18. Hardcoded count staleness in shared-references pitfalls

`workflow-shared-references/SKILL.md` Pitfall 4 contains exact counts: "should show N". When skills are added/removed, these numbers go stale. During audit, verify `find . -name "SKILL.md" | wc -l` matches the pitfall count. If the pitfall says 40 but actual is 39, fix the pitfall — otherwise future operators running the manual fallback path will get confused.

## 19. check_templates.py backtick+colon false positive

Pattern 1 of `check_templates.py` matches `` `field-name`: description `` and treats it as an output field. When SKILL.md text uses backtick-quoted identifiers followed by colons in prose (not output schemas), the checker flags them as missing from templates. This has bitten `claw-inspired-operator` (`ai-product-release`) and `project-bootstrap` (`tech_stack`, `conventions`, `constraints`, `context_rules`). Fix: replace `` `field`: `` with `**field** —` or `` `field` (note) `` to avoid Pattern 1 without losing readability. After any SKILL.md edit that introduces new backtick+colon patterns, re-run `check_templates.py` before claiming 0 Mismatches.

## 20. create-hermes-project.sh out of sync with pack features

When new pack features introduce project-level artifacts (directories like `archive/`, state files like `context.yaml`, new lifecycle steps), the bootstrap script needs updating in three places: (a) `setup_multi_agent_state()` — create the new directories/files, (b) `write_readme()` — document the new artifacts and their role in the project flow, (c) `print_plan()` — list the new paths so dry-run output is accurate. After any pack feature that creates new project-level artifacts: `grep -n "setup_multi_agent_state\|write_readme\|print_plan" create-hermes-project.sh` and check all three functions. Script version (`SCRIPT_VERSION`) should be bumped to match the pack's effective version.

## 21. Canonical runner followed by duplicate constituents

`./scripts/run-pack-audit.sh` owns structural/hardening, internal integrity, reference self-test/full check, template consistency, pack pytest, AND both pack-local Multi-Agent control-plane harnesses (`run_validation.py` + `comprehensive_suite.py`). Maintained runbooks, CI templates, installation docs, and acceptance protocols must call that runner once rather than immediately re-running any constituent. Keep distinct controls—compileall, P0/release checks, portable-pack tests, and controlled external-doc checks—outside the runner and label their separate scope. NOTE: the Multi-Agent harness was originally listed as a "keep outside" control, which left `comprehensive_suite.py` in NO automated gate and hid 5 real failures behind a green runner — see Pitfall 30.

## Extended catalog (migrated from SKILL.md, 2026-07-28)

5. **README version drift between EN and zh-CN.** The sync-external-docs.py script checks `ai_tools/` docs but does NOT verify that README.md and README.zh-CN.md are at the same version. After any version bump, manually verify: `grep -c '3\\.1\\.0' README.md` should equal `grep -c '3\\.1\\.0' README.zh-CN.md`. This was found in production — README.zh-CN was stuck at v2.7.0 while README.md was v3.0.0.
6. **CHANGELOG completeness after version bumps.** Run `grep '## \\[' CHANGELOG.md | head -1` — the top entry should match the current pack version. If CHANGELOG stops at an older version, entries for intermediate releases are missing.
7. **Hardcoded counts in shared-references pitfalls.** `workflow-shared-references/SKILL.md` Pitfall 4 mentions exact SKILL.md and reference file counts. When the pack changes size (skills added/removed), these counts go stale. Verify during audit.
8. **Template false-positive field detection.** `check_templates.py` Pattern 1 matches backtick+colon in text. Skill names in dispatch tables or route contracts trigger false positives. Fix by rewriting as `` `skill-name` (description) `` or `**skill-name** — description`. This pattern emerged with `ai-product-release` and `project-bootstrap` fields.

9. **Context.yaml drift between profile and global.** When the pack adds new context fields (e.g., v3.1 added no-brief mode, archive support), profile-level context.yaml files created by older versions of create-hermes-project.sh may lack the new sections. Run `context-check.py` (portable-dev-pack) or manually verify `.hermes/state/context.yaml` against the current template. Re-running `create-hermes-project.sh` syncs context.yaml but does NOT overwrite user-filled values.

10. **Audit script blind spot: root SKILL.md.** `commercial-hardening-audit.py` iterates subdirectories of the pack root but does not pick up the root `SKILL.md` (the entry point). This causes the root entry to be absent from `all_names`, making references to `software-development` appear as stale references even though the root SKILL.md is a valid pack skill. **Fix:** after the directory iteration loop, add a block to detect and load the root `SKILL.md` into the `skills` dict with key `software-development`. Also add it to the `exempt` set used by island/unreachable checks. Without this fix, the root entry point is invisible to stale-reference detection, island analysis, and version grouping.

11. **Audit scripts can have their own bugs — trust but verify findings.** `commercial-hardening-audit.py` originally only scanned subdirectories for SKILL.md files, missing the root entry point at `software-development/SKILL.md`. This caused `portable-dev-methodology`'s legitimate reference to `software-development` (the pack root) to be flagged as stale. Rule: when a stale-reference finding doesn't make semantic sense — e.g., a skill referencing `software-development` which exists — inspect the audit script's collection logic BEFORE modifying skills. The fix was adding root SKILL.md detection to the script. Same principle applies to any checker: if the output contradicts domain knowledge, the checker may be wrong.

12. **Orphaned skills at old versions after pack upgrade.** When the pack is upgraded (e.g., v3.0.0 → v3.1.0), newly-added or long-untouched skills can remain at v1.0.0. The version unification fix follows a repeatable sequence documented in `references/version-unification-checklist.md`: bump version → add missing sections (Role, Canon Source, Enter When, Do Not) → fix stale related_skills → update dispatch-table.md → update entry SKILL.md → update README.md + README.zh-CN.md → update CHANGELOG if needed → re-audit. Missing any step causes the next audit to fail on that step.

13. **Cross-documentation prose drift — bounded automation needs a semantic sweep.** `sync-external-docs.py` updates structured metric lines and detects selected current-state prose patterns, but it cannot prove arbitrary prose semantics. After any metric change, run a targeted manual sweep across the explicitly maintained external surfaces:

```bash
# Find stale prose numbers (exclude CHANGELOG + audit history)
cd ~/.hermes/skills/software-development
grep -rn '38 skills\|39 skills\|old-script-count\|old-score' --include='*.md' . \
  | grep -v CHANGELOG | grep -v last-known-acceptance \
  | grep -v score-improvement | grep -v audit-pitfalls

# Also sweep ai_tools/ external docs (example paths; adjust to your environment)
grep -rn 'old-count\|old-score' ~/ai_tools/*.md

# Also sweep portable-dev-pack
grep -rn 'old-count\|old-score' ~/ai_tools/portable-dev-pack/*.md
```

This session found 11 prose instances across 8 files after a 25→31 script count change.
The portable pack (`ai_tools/portable-dev-pack/`) requires separate manual sync — it's not
covered by `sync-external-docs.py` at all. Check `portable-dev-methodology` for the sync procedure.

14. **Support-file checker cannot distinguish cross-pack references.** The
    hardening audit's support-file-absence check uses regex
    `` `((?:references|templates|scripts|assets)/[^`\s]+)` `` to find local
    support file references and verify they exist on disk. It checks
    `{skill_dir}/{ref}` — it has no concept of cross-package references.
    When a skill (e.g., `portable-dev-methodology`) documents templates that
    live in an external package (e.g., portable-dev-pack), backtick-enclosed
    relative template paths produce false positives and cause the hardening
    audit to FAIL. When a support-file-absence finding does not make
    semantic sense (the file exists, just in another package), check
    whether the reference is cross-package. The fix is to remove backtick
    path formatting from cross-package references and use prose descriptions
    instead. The audit script does not need patching for this — it's
    correctly flagging a local path that doesn't exist locally; the skill
    authoring convention is what needs to change.

15. **Hardcoded user paths in grep/code examples trigger the path detector.**
    The hardening audit's `hardcoded_paths` check flags any line matching
    `/Users/xxx/` or `/home/xxx/` as a potential hardcoded user path. When
    writing grep examples, diagnostic commands, or setup instructions in
    audit documentation, use `~/` instead of `/Users/<name>/` or
    `/home/<name>/`. Also add a comment like "(example paths; adjust to your
    environment)" — the detector excludes lines containing "example". The
    2026-06-16 audit found 2 instances in Pitfall 12 (prose-drift grep
    examples); both were fixed by replacing `/Users/yuwang/` with `~/`.

16. **Enforcement architecture upgrade (3→4 layer) requires re-audit.** When
    the enforcement architecture changes — e.g., v3.2.0 added L0 AGENTS.md
    as session-start enforcement above the existing L1 memory mandate —
    the acceptance suite must verify: (a) operator and entry skill both
    reference the new layer count (3→4), (b) the AGENTS.md or equivalent
    file exists at the enforcement path and contains the directive,
    (c) portable pack AGENTS.md/METHODOLOGY/README are synchronized with
    the new layer description. After v3.2.0's upgrade, the audit confirmed
    operator and entry skill correctly updated but noted that portable
    pack's `gate-check.py` still only has 4 artifact-based gates (spec,
    plan, review, verify) — it does not detect the behavioral independent
    review gate. This is expected (see Pitfall 16).

17. **Independent review gate is behavioral, not file-artifact based.** The
    v3.2.0 independent review gate (`delegate_task` subagent review after
    implementation) is enforced by the operator's Route Contract — the model
    must call `delegate_task` before proceeding to `dual-review`. The portable
    pack's `gate-check.py` and `gate-enforce.py` scan `.state/` for file
    artifacts and do NOT currently have an `independent_review` gate check.
    This is a known design gap: the behavioral gate has no file-artifact
    equivalent. When auditing the pack after an independent-review-gate
    change, verify that the Route Contract in (a) the operator skill,
    (b) the entry skill, and (c) the portable pack AGENTS.md/METHODOLOGY
    all reference the independent review step. Do NOT expect gate-check.py
    to detect it — runtime enforcement via `delegate_task` call is the
    mechanism, not a `.state/` artifact scan.

18. **Subagent cross-audit findings require parent verification — false positives are real.** The v3.2.0 independent review gate uses `delegate_task` subagents for cross-audit (1 for lean, 2 for full). Subagents are "independent" but share the same model limitations and can misread files, misinterpret grep output, or report failures that don't exist on disk. In the v3.2.0 full-route cross-audit, subagent B reported 2 FAILs: CHANGELOG.md "missing v3.2.0 entry" (it was on line 3) and AGENTS.md "no version" (by design, AGENTS.md is a methodology doc without version tags). Both were false positives. **Rule:** after any subagent-based audit, the parent MUST manually re-verify every FAIL finding before acting on it. Treat subagent findings as investigative leads, not final verdicts. The cross-audit deduplication step (comparing subagent A vs B findings) helps surface disagreements — identical findings from both subagents are more likely to be real, but sole-source findings from one subagent need manual confirmation. This mirrors the claw-inspired-operator Pitfall #7 about self-review blind spots but applies to subagent review too.

19. **External scripts must be checked when gate chain changes.** When adding a new gate (v3.2.0 independent review) or changing the enforcement architecture (3→4 layer), review `create-hermes-project.sh` for any "typical flow" or workflow description blocks that reference the old gate chain. The script's README template had a 6-step flow (Operator→Coordinator→Implementers→Reviewer→Verifier→Archive) that skipped the new independent review step. Fixed by adding step 4 (Independent Reviewer) and renumbering 5→7. Check command: `grep -n 'Typical flow\|gate chain\|implement.*review' create-hermes-project.sh`.

20. **Portable-dev-pack AGENTS.md lacks explicit version number.** The
    portable-dev-pack's README.md (line 3), README.zh-CN.md (line 3),
    METHODOLOGY.md (line 4), and METHODOLOGY.zh-CN.md (line 3) all declare
    their version in the first few lines. AGENTS.md (281 lines) has no
    VERSION/version/PACK_VERSION string. When conducting a doc-correctness
    audit, verify all 5 portable docs: `grep -n '3\.[0-9]\.[0-9]' AGENTS.md
    README.md README.zh-CN.md METHODOLOGY.md METHODOLOGY.zh-CN.md`. If
    AGENTS.md has zero hits, add a version line below its title.

21. **Reference checker grammar must match Canon Source prose.**
    The checker must accept both `This skill depends on:` and the operator's
    compact `Depends on:` form. A parser that accepts only one form makes
    `--self-test` report a false "no deps" failure. The v3.2.0 consistency
    audit repaired this parser and added the root entry skill to full-check
    totals. Keep the exit-2 manual fallback for genuine checker failures, but
    do not document a reproducible parser bug as expected steady state.

22. **Broad structural audit ≠ deep gate/enforcement integrity audit.**
    `commercial-hardening-audit.py` and `structural-audit-script.md` cover
    version spread, pitfall coverage, section completeness, reference islands,
    and file sizes — but they do NOT verify: (a) that the 5-gate chain
    (Spec→Plan→IndependentReview→DualReview→FinalVerification) is identically
    specified in entry, operator, dual-review, and final-verification,
    (b) that independent review evidence requirements `(a)(b)(c)(d)` appear
    in all key definition positions, or (c) that L0-L3 enforcement layer
    descriptions are consistent between entry and operator. After any gate
    definition change, enforcement architecture upgrade, or evidence-scope
    expansion, run the canonical `./scripts/run-pack-audit.sh`; it invokes both
    the broad structural audit and `internal-integrity-audit.py --ci` exactly
    once. The checks remain complementary without requiring duplicate orchestration.

23. **METHODOLOGY.md Gate Reference section is a consistent blind spot after gate additions.** When a new gate is added (v3.2.0 Independent Review, v3.1.0 gate renumbering), the lane chain descriptions in METHODOLOGY.md (Lean: L49, Full: L61) are typically updated, but the **Gate Reference section** (EN: ~L92-113, ZH: ~L91-112) is often missed. The lane descriptions embed gates inline; the Gate Reference section lists them standalone with subsections. After any gate count change, verify METHODOLOGY.md's Gate Reference section has the right count:
    ```bash
    grep -c '^### ' METHODOLOGY.md     # Count subsections in Gate Reference
    grep -c '^### ' METHODOLOGY.zh-CN.md
    ```
    The v3.2.0 subagent-B audit found both METHODOLOGY.md and METHODOLOGY.zh-CN.md Gate Reference sections listing only 4 gates (missing Independent Review) — while the lane chain descriptions above them correctly included "independent review". This is a structural section gap, not a prose count drift.

24. **CHANGELOG.md independent review entry omits (d) runtime behavioral verification.** The v3.2.0 CHANGELOG entry (L7-10) documents the independent review gate's required evidence as (a) grep line numbers, (b) compile verification, (c) logic correctness analysis — but omits (d) runtime behavioral verification. Meanwhile AGENTS.md (L37), README.md (L244), and the workflow doc (L470) all include all four. After adding a gate that requires multi-part evidence, verify that CHANGELOG.md's evidence scope matches the normative source (AGENTS.md):
    ```bash
    grep -c '(d)' CHANGELOG.md          # expect >=1 for v3.2.0+
    grep 'runtime\|behavioral' CHANGELOG.md  # expect match
    ```

25. **Full 6-dimension external doc consistency audit.** After any structural pack change, an external doc consistency audit should verify all 6 dimensions across ALL external .md files. See `references/external-doc-consistency-audit-checklist.md` for the complete checklist. The subagent-B v3.2.0 audit used this pattern and caught 3 FAILs across 3 files that sync-external-docs.py would not detect.

26. **Internal quality score ≠ public-product commercial readiness.** A pack can pass every structural, gate, and portable test while still lacking real external users, immutable releases, legal artifacts, uninstall, product support policy, compatibility/EOL commitments, and unit-economics telemetry. Score internal enterprise use, controlled customer delivery, and public self-service commercialization separately. Apply `references/productization-and-multi-agent-reality-check.md` before publishing a commercial-readiness claim.

27. **Installer smoke tests must verify requested side effects, not only exit 0.** Test documented argument order exactly and assert that every requested adapter/file was installed. A parser may stop at the positional project path, silently ignore trailing options, and still return success. Exercise fresh install, update/migrate, backup restoration, and post-install tests in a temporary project.

28. **Multi-agent design evidence is not runtime enforcement.** Classify each capability as platform-native, executable helper, or prose protocol. Validate actual concurrency, spawn depth, parent-interruption durability, per-task model selection, and isolation. Historical trace documents or a claimed test count do not replace a maintained, rerunnable harness checked into the pack and executed in CI.

29. **An uninstalled gate is not enforced, and artifact presence is not artifact truth.** For generated projects, test the default fresh state and the documented explicit/CI gate invocation — the pack ships no project commit hook, so a repository hook is operator/third-party-installed and is tested as such. A commit-time checker an operator wires themselves can still fail open if it accepts zero task files, zero review files, generic hand-written PASS JSON, or substring status matching such as treating `NOT YET COMPLETE` as complete. Require exact terminal-state enums, non-empty route-required collections, typed independent-review provenance (reviewer identity plus grep/compile/logic/runtime evidence), and verification provenance tied to the validator invocation. Then make a real negative invocation of the gate (repeat it through an actual commit only when an external hook is present). Also attempt archive creation before successful verification; archive success proves ordering is behavioral rather than enforced. Detailed probes: `references/generated-project-enforcement-audit.md`.

30. **Every pack-LOCAL test harness must be wired into the canonical runner — a green "ALL CONTROLS PASS" hides unwired suites.** Pitfall 21 says to keep the "Multi-Agent harness" OUTSIDE `run-pack-audit.sh`. That guidance is only correct for *external-distribution* checks (portable-dev-pack tests, `ai_tools/` external docs, P0/release/legal checks) — it must NOT apply to pack-local test harnesses. In v3.8.0, two pack-local multi-agent control-plane suites (`autonomous-multi-agent/tests/run_validation.py` 31 checks and `comprehensive_suite.py` 81 tests) were NOT wired into `run-pack-audit.sh`, and `comprehensive_suite.py` was not in CI either — so it ran in NO automated gate. Result: 5 real failures (`disjoint_preflight`, `pd_clean`, `pd_json`, `pd_phase_filter` from a `_resolve_python()` regression + `bus_scan_alert_on_future` from a hardcoded-date time bomb) hid behind "PACK AUDIT: ALL CONTROLS PASS" for the whole v3.8.0 cycle. **Rule:** after adding or splitting ANY pack-local test harness, immediately add it to `run-pack-audit.sh` (and mirror in `.github/workflows/software-skill-pack-audit.yml`). The runner's own docstring says "Runs every pack-local control exactly once" — a pack-local harness left out violates that contract. Verification: `grep -c 'run "' scripts/run-pack-audit.sh` should equal the number of distinct pack-local controls, and every `tests/*.py` under the pack should be reachable from the runner or CI.

31. **"No tests" and "orphaned script" are different defects — and `grep <filename>` misses import-based tests.** Three distinct signals must be checked separately before declaring a script dead code: (a) *direct test coverage* — a `tests/*.py` that either `import`-loads the module (`spec_from_file_location` + `exec_module`) or subprocess-invokes it; (b) *consumer count* — other scripts that `subprocess`/`import` it (e.g. `pre_dispatch_validator` calls `plan_guardrail` + `handoff_validator`; `coordinator_heartbeat` calls `state_store` + `durable_coordinator`); (c) *orchestration wiring* — the SKILL.md main flow (Phase 1–6) or a references/ phase doc that invokes it. In the v3.8.1 review, `grep <filename>` falsely reported "13 untested scripts" because it missed 4 scripts already covered by import-based tests in `test_harness_engineering.py`. And after deleting the 4 truly-orphaned scripts (zero consumer + zero test + functionality dependent on a runtime that doesn't exist here), the remaining scripts split into: 8 "hot" scripts invoked by the main flow, 6 "cold" scripts only referenced in on-demand phase docs, and 5 with library consumers. "Cold" ≠ orphaned (they have tests + docs), but their count should be tracked because they inflate SKILL.md size without contributing to the hot path. **Rule:** classify every script on (test?, consumer?, orchestration-wiring?) before any delete decision; never rely on filename grep alone.

32. **Inventory-count drift recurs because no control compares prose claims against on-disk truth.** The root SKILL.md hardcodes inventory numbers (`pack_scripts: N`, "N skills (N-1 sub-skills…)", "N functional Python tools", "N shared reference documents"). These drifted repeatedly (56/53 skills, 50/47/48 scripts, 16/18 refs) because `commercial-hardening-audit.py` and `internal-integrity-audit.py` validate frontmatter/versions/cross-refs/gates but NEVER compare a prose count against `find` truth. `sync-external-docs.py` only catches structured-table lines, not arbitrary prose. **Fix (v3.8.0+):** `scripts/check-inventory-counts.py` computes the on-disk counts and asserts every hardcoded occurrence matches; it is wired into `run-pack-audit.sh`. **Caveat:** the checker itself is a functional script, so adding it bumps `pack_scripts` by 1 — run it after writing it and update the counts it reports (the check will correctly flag its own addition). External `ai_tools/*.md` prose still needs a manual sweep after every count change (`sync-external-docs.py --apply` covers structured lines only).

33. **A file named `test_*.py` is NOT necessarily collected by pytest — module-level asserts are invisible.** pytest collects test *functions* (and unittest classes), not module-level `assert` statements. `workflow-pack-acceptance-suite/tests/test_commercial_hardening_audit.py` was written as a standalone script (bare `assert`s at module top level); `pytest --collect-only` reported "no tests collected" and `run-pack-audit.sh` never invoked it, so its 3 support-path/traversal regressions ran green only when someone manually executed the file — never inside the pack gate. This is the same class of defect as Pitfall 30 (unwired harness hiding behind green), but subtler: the filename *looks* wired. **Rule:** after adding ANY `test_*.py`, immediately run `pytest <file> --collect-only -q` and confirm a non-zero "N tests collected". If it reports 0, either rewrite as pytest functions (wrap logic in `def test_*()` using `tmp_path`/`monkeypatch` fixtures) or, if it genuinely must stay a script, invoke it explicitly from `run-pack-audit.sh`. Also periodically run the sweep: `for f in $(find . -name 'test_*.py'); do pytest "$f" --collect-only -q | tail -1; done` and flag every "0 tests collected".

34. **Slimming a SKILL.md by shortening a shared-reference path triggers a false `check_templates` mismatch.** `check_templates.py` extracts "output fields" from backtick-quoted strings in Output/Format/Evidence/etc. sections (Pattern 3), then filters out any string containing `/`. A full-path citation like `workflow-shared-references/references/compact-output-policy.md` is correctly ignored, but the shorthand `` `compact-output-policy.md` `` (no `/`) is mistaken for a template field and reported `missing` by every template. The same shorthand also triggered `commercial-hardening-audit.py`'s `missing_support` on `references/x.md#section` anchors (fixed v3.8.0 to strip `#anchor`). **Rule:** when slimming a skill, ALWAYS cite shared references with their full `workflow-shared-references/references/<file>.md` path (or the full skill-local `references/<file>.md` path), never a bare filename — this keeps both `/`-based filters correct and preserves the precision of `#section` links. After slimming, run `check_templates.py` and `commercial-hardening-audit.py` directly (not just the green banner) to catch path-shortening regressions.

35. **related_skills 精简破坏 pack 图连通性（island/unreachable），必须同步补全 dispatch table。** `commercial-hardening-audit.py` 用 related_skills 图做 island 检测（每个技能需至少一条入边）和 unreachable 检测（从 operator BFS：起点 = op_related ∪ dispatch_skills）。claw-inspired-operator 的 related_skills（35 个）原本是 portable-dev-methodology 等「叶子技能」的唯一入边；当 token 收紧把它精简到 5 个时，portable-dev-methodology 变 island + unreachable，structural audit 从 9/9 掉到 7/9。根因：operator 的 SKILL.md 精简 dispatch table 漏了 portable-dev-methodology 一行（完整 `references/dispatch-table.md` 第 88 行有 "Export to portable pack"），之前一直被 related_skills 的入边掩盖。**Rule:** 精简 related_skills 前，先确认每个被移除的边有替代入边（operator dispatch table 或其它技能的 related_skills）；operator 的 SKILL.md 精简 dispatch table 必须覆盖完整 dispatch-table.md 的所有入口。修复后重跑 structural audit 确认 `islands: []` 与 `unreachable: []`。

36. **`pack-support.yaml` 的 `pack_version` 是审计盲区；`sync-external-docs.py` 不覆盖格式漂移 prose 与「（当前版本）」版本表。** (a) `pack_version: 3.3.0` 从 v3.6.0 起就与 root `version` 漂移（HARNESS-ENGINEERING-REVIEW-v3.6.0.md line 144 明确记录过），但直到 v3.10.2 才修——因为没有任何测试/审计读取该字段：`test_pack_consistency_phase2.py` 只校验 `pack-support.yaml` 的 `python.target_matrix` 与 `platforms.target_ci_matrix`，`run-pack-audit.sh` 只读 python minimum。版本 bump 须手动同步 `pack_version`（或在 check-inventory-counts.py 加断言）。 (b) `sync-external-docs.py` 的 structured 正则严格要求「48 个可执行脚本」带「个」；外部文档 prose 一旦手工漂移成「48 可执行脚本」（缺「个」），正则不匹配 → 该行既不被替换、也不被 stale 检测捕获；且版本表「v3.10.1（当前版本）」不在 stale 正则（只匹配「当前候选」）内。**Rule:** 修 stale prose 时先对齐 sync 正则格式，并手动 sweep「（当前版本）」这类非结构化措辞；不要假设 `sync-external-docs.py --apply` 会修所有 drift。

37. **手写 grep 型审计会被包内 `.hermes/` 历史副本污染，产生假漂移。** `.hermes/state/` 保存了历史 cycle 的 `red-source/`、`green-source/`、`superseded/` 源码副本（2026-11-27 的观测快照约 1.3k 文件 / 8.6MB，含十余份 `lane_contract_validator.py`；数字随 cycle 增长，按日期读，不要当不变量）。对 pack 根做 `grep -rn` 会命中这些副本，让人以为 canon 仍有旧逻辑/旧文案。脚本级审计不受影响：`commercial-hardening-audit.py` 与 `changelog_freshness.py` 都显式排除 `.hermes`。**Rule:** 手工 grep 判定 canon 现状时，排除 `--exclude-dir=.hermes --exclude-dir=archive --exclude-dir=docs`；把命中路径逐条确认在受控源内，再下结论。反过来，若某条"漂移"只出现在 `.hermes`/`archive`/`docs` 下，应判为历史记录而非当前漂移。
