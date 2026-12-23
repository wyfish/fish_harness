# Changelog

## [Unreleased] — Business-first acceptance and evidence optimization

- Bound same-item proof collection to three consecutive unsuccessful attempts including the initial attempt, across tools/agents/gates/restarts. Stop and label HUMAN VERIFICATION REQUIRED / 待人工验证 with actual failure history and concrete human checks; pending is not PASS or a waiver. Preserve earlier safety/permission stops and stricter budgets; no automatic retry engine, schema change or release claim is added. 连续三次无法取证即转人工并注明，不循环自证，不伪造人工结果。

- Correct the local audit-reuse fingerprint boundary: root `.hermes/` operational files are excluded from both worktree and index, while other ignored source remains binding. Global Green/review fingerprints are unchanged. 修复辅助提交说明误计入审计指纹导致干净提交被阻断。
- Repair the configured CI interpreter-only probe boundary after check-only dispatch was added; normalize macOS alias paths in isolated guard fixtures and point existing external-document checks at the actual `ai_tools/training` location. Preserve failed full-audit history; targeted repairs never promote it to aggregate PASS.
- Replace the pack-only pre-commit full rerun with current audit-result checking. The existing runner records RUNNING/aggregate PASS/FAILED for the exact candidate; --check validates the record, environment/tier and actual staged content without executing controls. Missing/stale/interrupted or partial staging blocks; no automatic rerun, new service, key, FULL gate or release claim. 提交只核对有效整套审计，不再重复全测。

- Generate one native FULL exit-owner command instead of exit-validator plus compliance; other routes retain their existing exit validator once. Mode readiness reuses the existing canonical resolver in the owner and removes duplicated mode predicates from the validator. Native final outputs remain one replay/three reports and independent archive replay stays fresh. 收尾去重复调用，不增加 gate、角色、缓存或处理层。
- Repair focused quality-file parsing, rg error classification and raw diagnostic retention within the existing script; combine its documentation into one focused JSON invocation. Unify ordinary/registry reviewer exclusions and reject declared Green levels above the actual native result; no production L4 mechanism is added.

- Add explicit compliance candidate-root/state/route/lane binding with safe canonical-state compatibility; external evidence no longer guesses cwd and conflicting bindings fail before execution.
- Extend the existing gate owner with additive --outputs/--verifier-id: one invocation executes actual native Green/gates and projects verification, gate-results and gate-compliance reports from the same result. Keep two-value replay compatibility, fresh independent final/archive replay, five full gates, two reviewers, dual verdicts and L3; no disk-PASS cache or new executor.
- Clarify bilingual source-write versus authorized external evidence-only permissions and verify/archive/commit/release readiness. Refusals stay BLOCKED, evidence writers do not compete for source tokens, and no guard/platform change, version bump or release sign-off is implied.
- Bind lean/full review completeness to the independently accepted plan's full AC set and recoverable sources; validate exact IDs/counts and prevent registry scope narrowing. Keep assumptions distinct from accepted requirements.
- Derive Green package/workspace/cross-check scope from accepted plan commands and independent collection/passing identities. Require real earlier baseline execution identity and preserve prior passing IDs; disclose historical failures/dependency differences without rewriting records.
- Reuse identical runner inputs only within one evaluation while validating every retained report; independent evaluate/final/archive calls replay afresh. Allow safe candidate subproject cwd and share ordinary/replacement docs-only compile adaptation without exempting runtime or disguised source changes.
- Split canonical audits into routine and release tiers; retain candidate-bound Live release obligations, one inventory/version owner and advisory wording lint. Use runtime-allowed isolated scratch rather than prescribing OS temp.
- Update existing rules/templates with one affected-invariant counterexample, whole-journey AC/owner and business terminal-state readback, plus UX starting state/success/error recovery. Keep static coverage, executed behavior and commercial delivery claims separate; checkout example needs application-specific fixture/API binding and is not an executed result.
- Migrate retained integration fixtures without removing rollback/eval/data or evidence-forgery negatives. No version bump, publication, test-PASS declaration or release sign-off is made by this entry.


## [3.13.4] - 2026-12-02 — L1.5 enforcement moves to a plugin; version drift closed

- The L1.5 runtime guard is no longer a `model_tools.py` core patch. Upstream `c81362cc59`
  split that file into `tools/schemas.py` + `tools/calls.py`, so the four registered patches
  apply in neither direction; the guard logic now ships as the `l15-workflow-guard` Hermes
  plugin (`pre_tool_call` + `post_tool_call` hooks, `$HERMES_HOME/plugins/l15-workflow-guard`).
  `patches/` stays as historical evidence and `verify-patch-replay.sh` fails at step 3b by design.
- Guard suites now resolve the carrier instead of assuming core: `patches/tests/*` load the
  plugin's `guard.py` (176 passed), and `test_guard_optimization.py` reads the three native
  lane-event validators from the same carrier (27 passed). The retired "install onto clean
  origin/main" test asserts the installer's fail-closed refusal instead.
- `post_tool_call` now attests the controller for a *deduplicated* `skill_view` (the response
  carries no `skill_dir`); without that, a session that had already loaded the controller could
  never clear `lane_event_controller_not_loaded`.
- Portable fixture sync: `portable-dev-pack/scripts/tests/test_review_evidence_repair.py` now
  emits `blocking_findings`, `per_ac_verdict` and `residual_risks`, matching the canonical
  grading contract its own validator enforces. This un-breaks the resume-repair regression.
- Version sources were left at 3.13.2 while the 3.13.3 entry shipped; all 67 manifests,
  `pack-support.yaml`, `capability-matrix.json`, `skill-index.md`, the portable
  `source_pack` pin and both README inventories now agree with the newest entry.
- Review-ceremony simplification: full's `reviewer_identity_rule` moves `all_distinct` →
  `independent_distinct` — the two independent reviewers stay identity- and scope-distinct, but
  one may also issue the acceptance and quality verdicts (no more minting two extra role
  identities). `gate_enforcer.py` gains `identity_rule_errors()`; `route-contracts.json` and the
  `dual-review` / `independent-review` / `final-verification` docs follow.
- Evidence binding is conclusion-level: the parent re-checks exit code and business figures, not
  byte-identical stdout; timestamp/path/output-order noise is no longer a hard fail, while forgery
  and non-reproducibility still are. Freeze binding is one canonical whole-tree fingerprint plus a
  `git status` overrun check — per-file sha256 enumeration is optional evidence, not a second gate.
- L3 workspace evidence pins the canonical audit environment (`run-pack-audit.sh`, system TMPDIR,
  `--basetemp` outside `.hermes/state`); non-canonical-env reds are non-blocking. Review re-runs are
  capped at one per environment cause; a block must name an AC or a concrete safety/data constraint.
- Maintenance: `run-pack-audit.sh` forces a canonical TMPDIR and an out-of-state `--basetemp` (the
  suite is TMPDIR-independent); `gate_enforcer` resolves the lane-event dir from
  `candidate_root/.hermes/state` as a fallback; `final-verification` documents the state-directory
  convention.

## [3.13.3] - 2026-11-27 — slim cannot replace review routes; evidence gate closes full bypass

- `route-contracts.json` now declares `slim_allowed`: false for full/lean/hotfix/ai_release,
  true for fast/exploratory/investigation/audit.
- `precommit-slim.py` reads that fact and fails closed when a review route tries to use
  the five-check commit gate; a full route label plus five checks is no longer accepted.
- `gate_enforcer.py` no longer delegates a review route to slim even when
  `.hermes/state/precommit-mode.json` says `{"mode":"slim"}`; it runs the full contract.
- Project commit gate can call the pack enforcer for review routes; the local gate in the
  lianghua project now has an explicit route gate.
- Regression tests: full route must fail under slim, enforcer must not print a five-check
  pass for full, and route contracts must declare the allowed/forbidden split.
- Known limitation: controller attestation is still session-scoped; the runtime TTL and
  `--force`/`--rotate` switches need operator-environment pack maintenance to change.

## [3.13.2] - 2026-11-26 — record the testing lesson from 3.13.0

- Acceptance-suite pitfall 5: a rule added to the gate must be tested through `check_gates`, not only
  through the internal validator that implements it. 3.13.0's docs-only exemption passed its own test
  and was still blocked (or bypassed) by the real gate; the test had simply stopped one layer too low.

Documentation only; no behaviour change.

## [3.13.1] - 2026-11-26 — the 3.13.0 review contract, actually enforced

An independent review of 3.13.0 returned FAIL with four blocking findings; all were real and are fixed:

- The compile exemption only filtered the evidence dict: `_check_review_packet` still demanded a
  compile execution record for every independent review, so a docs-only change was blocked at the gate
  (the shipped test stopped at `_review_valid`). Execution refs now follow the same surface rule.
- The exemption was self-certified. It is now checked against the real git diff: if an undeclared
  changed file needs a build step, compile evidence is required no matter what `covered_files` says.
- `per_ac_verdict` was not bound to the criteria: judging an invented AC id satisfied it. The verdict
  keys must now equal the declared `material_ac_ids`/`covered_ac_ids`.
- The documented `residual_risks: none` form was rejected by the validator. Explicit `none` (string or
  single-element list) is now accepted.
- Canon is consumed, not decorative: the business fields come from `route-contracts.json
  review_business_fields` instead of hardcoded names. Four end-to-end tests now drive `check_gates`,
  not just the schema check.

Known limits, stated: `--stamp-review` cannot hash typed `asset:` tokens (those boundaries still bind
the whole-tree fingerprint), and hotfix runs with zero independent reviews, so `per_ac_verdict` grading
applies to lean/full only.

## [3.13.0] - 2026-11-26 — the review asks for business judgement, not hash copying

Reviewers now spend their effort on whether the change is right, and the gate stops asking them to
perform bookkeeping:

- **Scope instead of hashes.** A review declares `covered_files`; `gate_enforcer.py --stamp-review
  <reviews/x.json>` fills `candidate_fingerprint` and `scope_fingerprint` from the current tree at
  review time. Hand-copied hashes and the mismatch rework they caused are gone; whole-tree binding
  still applies at final verification.
- **Per-criterion verdicts.** Independent reviews carry `per_ac_verdict` (every material criterion
  marked `met` with a pointer; `not_met` or `unknown` cannot PASS) and `residual_risks` (1-3 concrete
  risks, or an explicit none). Acceptance can no longer be waved through by a summary sentence.
- **Evidence follows the change surface.** `compile` is required only when a reviewed file has a build
  step, so a docs-only change is never forced to invent a build row or an `n/a` one; `grep`, `logic`
  and `runtime` keep their roles, with `runtime` still mandatory for any behavioural claim.
- The packet template is split into a business block first and a mechanism appendix the gate stamps,
  and `dual-review` / `independent-review` state the new obligations.

Verification: full suite plus new tests for stamping, surface-conditional compile evidence, per-AC
`not_met`/`unknown` rejection, missing business fields and vague residual risks.

## [3.12.0] - 2026-11-26 — reviews graded and scoped; lean is one packet

The review chain no longer optimises form. Six changes, each machine-enforced or documented with
its residual limit:

- **Findings are graded (blocking vs non-blocking).** `review_finding_policy` in
  `workflow-shared-references/references/route-contracts.json` names four blocking classes
  (acceptance criterion unsatisfied, high-risk-surface defect, data/security defect,
  out-of-scope behaviour change) and four non-blocking classes (style/readability,
  maintainability suggestion, coverage improvement, documentation wording).
  `gate_enforcer._blocking_findings_ok` rejects a PASS with `blocking_findings > 0` and accepts a
  PASS that carries only `nonblocking_findings`; those are follow-ups, not re-work triggers.
  Before this change the whole pack had no severity grading in the review chain — any observation
  could fail a gate.
- **Staleness is scoped.** Reviews may declare `covered_files` + `scope_fingerprint`
  (`compute_scope_fingerprint`, CLI `--fingerprint --scope-files`). An edit inside that scope
  restages the review; drift outside it is accepted and surfaced as a gate warning. The whole-tree
  fingerprint is still enforced once, at final verification (`staleness_policy`). Previously any
  byte change anywhere restaged every review.
- **Lean runs one packet.** `reviewer_identity_rule: implementer_distinct` lets one reviewer hold
  the independent, acceptance and quality verdicts of one packet (`review_packet_mode: single`),
  and lean may author `verification.json` with `verification_mode: parent-script` because the gate
  re-executes the Green inputs. Full keeps `all_distinct` and gains
  `second_reviewer_mode: evidence_audit` — the second reviewer audits the first reviewer's
  evidence instead of re-deriving the same surface. Lean's artifact set drops from eleven state
  files and four reviewer identities to four artifacts and one reviewer plus the parent.
- **Hotfix closes at L2, deploys at L4.** `verification_level` is L2 for the fix;
  `deploy_verification_level: L4` is enforced by a new `deploy_level` check that accepts either
  `deployment.production_verified: true` or an explicit `deployment.l4_deferred: true` bound to
  the existing 24 h regression obligation. An outage no longer waits on a full workspace run.
- **Validator false-negatives removed.** `_substantive_evidence` no longer rejects honest probe
  wording (`synthetic`, `fixture only`); a soft word (`ok`/`n/a`/`done`) is only a placeholder when the
  evidence is nothing but that word plus its class — `compile ok (py_compile exit 0, 3 files)` passes
  while bare `compile ok` still fails. `placeholder`/`todo`/`tbd` tokens and claims of non-execution
  are still rejected. The packet budget
  ceiling moved from 10 to 15 covered files so a legal lean change (≤15 files) no longer needs an
  artificial boundary split. Registry approval is derived from `plan.approved_by` by default; an
  `approval_ref` document and `review_registry_sha256` plumbing are optional and required only for
  external scope assets.
- **Ceremony cut from the prose.** `dual-review/references/review-completeness-checklist.md`
  deleted (its content duplicated the gate and contradicted the canonical fingerprint — it told
  reviewers to hash `HEAD + git status + diff`, which the enforcer rejects). The 37-item
  unconditional probe catalogue became a risk-triggered table (≤5 probes, only triggered probes
  may block). The router gained a three-counterexample decision aid, and the acceptance suite
  documents routine / release / periodic audit tiers instead of implying every edit needs
  Tracks A–G. New `scripts/review_metrics.py` + `references/review-effectiveness-metrics.md`
  report blocking share, review rounds, restaged events and gate span per change.

Two independent reviews of this candidate returned FAIL with three blocking findings each; all were
repaired before commit: a declared `covered_files` entry must now be an existing regular candidate file
(a typo or deleted path can no longer be "stable forever") and may not be smaller than the declared
`changed_files_count`; boundary packets are re-validated against the real `candidate_root` instead of
`Path.cwd()`; `blocking_findings` must be declared on lean/full/hotfix reviews instead of being
omittable; `parent-script` verification is accepted only for routes that list it in
`verification_modes_allowed` (hotfix/ai_release/full now reject it); and `nonblocking_findings` is
type-checked. Eight regression tests pin those repairs. **Known limit, stated rather than hidden:** a
reviewer can still declare a deliberately small-but-real scope and thereby survive real in-scope drift;
that is self-reported evidence at the same trust level as the review itself, and the gate emits the
`scope-stable` warning so the tolerance is visible.

Verification for this entry: `1003 → 1029` pack tests include new coverage in
`workflow-pack-acceptance-suite/tests/test_review_optimization.py` (severity, scope staleness, ghost
scope rejection, cwd-independent boundary binding, class-word evidence matrix, mandatory grading field,
verification-mode allowlist, lean single packet, derived approval, hotfix deploy deferral,
`--scope-files`) and `test_review_metrics.py`. Behaviour-changing tests were updated deliberately:
role-identity distinctness now applies to full routes (lean allows role sharing), the budget
ceiling is 15, and the hotfix fixture closes at L2 with a deferred L4 obligation. `claw-inspired-operator/SKILL.md`
was updated through the documented pack-maintenance path (`HERMES_WORKFLOW_GUARD_ALLOW_PACK_EDIT=1`)
to close the ≤3/≤5 projection gap recorded in 2026-11-15. No acceptance or release claim: exact
candidate independent review, live E2E and final verification are recorded separately.


## 2026-10-13 rework registry preparation — implemented_pending / UNFROZEN

- Current candidate remains implemented_pending, not accepted or released. Original frozen review is REJECTED; new exact-candidate independent review, dual-review and independent final verification are pending.
- Observed prior parent outputs: main pytest `970 passed, 147 subtests passed`, but the main audit exit was nonzero with LIVE-E2E STALE; portable regression `360 passed, 33 subtests passed`. These are observation snapshots, not final acceptance. Runner `159` total / `23` E2E are registrations, not execution signatures; the suite owner still writes `test_suite.py`, so parent must refresh afterward.
- Current portable `AGENTS.md`: 4,948 UTF-8 bytes. Portable ultra L0 conservatively remains UNKNOWN without fresh conclusive model-independent behavior evidence; normal fast remains L1. Main registered ultra semantics are a separate consumer, not proof of portable L0 support.
- Short local subprocess chain was exercised against current shared execution refs (three targeted tests); archive/restart/FAIL retention and simulated seven-hour TTL do not prove actual provider switching, native fan-out or multi-hour stability. Actual provider and long-duration evidence remain UNKNOWN. Original V1 AC are unchanged: any criterion requiring unavailable live evidence receives NO VERDICT; longer provider/live validation is a non-goal pending user decision, not an implicit waiver.
- Review packets target <=240s, <=5 files, <=3 material AC; delta union and the 92-file staged index hash must be checked again after the last owner write. Evidence and handoff: `/Users/yuwang/.hermes/cache/scratch/dev-pack-repair-20261013/rework/registry-sync/`.

## Unreleased — workflow contract and drift hardening

- 2026-11-25 commit-gate slim mode (two independent reviews returned FAIL; defects repaired): projects that still want a commit-time gate can opt into five checks instead of the twelve-artifact packet. `scripts/precommit-slim.py` implements them — tests fresh (artifact newer than the changed sources), build passed (`build-evidence.json`), production probed (`prod-verification.json`: timezone-aware, within 24 h and not future-dated), authorization/scope (route-labelled `lane_event` validated by the guard + route `max_files`, with the state directory excluded from the change surface), change notes (`commit-notes.md` / `spec-lite.md` / `spec.md`, first compliant candidate, must state rollback). `workflow-shared-references/scripts/gate_enforcer.py` delegates to it when `<state>/precommit-mode.json` is `{"mode": "slim"}`, and deleting that file restores that route's own full contract, so CI stays on the complete gate. Round-1 review repairs, all executed: git failing to list changes now fails closed instead of degrading to "0 changed files, all green"; a missing guard script, a naive or future `checked_at`, a deleted `frontend/src/**` file and any slim-branch exception now produce readable FAIL rows instead of tracebacks; `output_ref` must resolve inside the state directory; the notes check falls through to the next candidate file. Documented in `workflow-shared-references/references/commit-gate-slim.md` with the exact state-file shapes and the honest limits — the production check records a human-written fact with a machine-checked timestamp, `.git/hooks` never appears in a git change list so hook protection stays with L1.5, and `max_files` is only declared for fast/exploratory/lean. Regression coverage added in `workflow-pack-acceptance-suite/tests/test_precommit_slim_gate.py`. No version change, no acceptance or release claim; the three review roles and final Green replay remain the CI / high-risk bar.

- 2026-11-22 project-side commit gate removed (implementation candidate, review pending): the pack no longer ships or installs a git commit hook. `templates/project-pre-commit-hook.sh` is deleted, `workflow-shared-references/scripts/gate_enforcer.py` no longer accepts `--install-hook`, and the portable `gate-enforce.py` drops the same option. What remains is L1.5 write-before authorization (unchanged, including its hook-dodge detection), explicit/CI `gate_enforcer.py` invocation, the caller's own CI wiring, and the L3 watchdog. Pack references, the portable en/zh methodology/README/QUICKSTART/ENTERPRISE/CI template, the external quickstart and training documents and the create-hermes-project generator now all state that no commit hook is shipped. Locally installed template and legacy hooks were deleted from the nine projects that carried them, each preserved beside the hook as `pre-commit.pack-gate-bak-<UTC>`; the pack repository's own self-audit hook (`scripts/pre-commit-hook.sh`) is retained. No version change, no acceptance or release claim.

- 2026-11-15 review-packet budget doubled (implementation candidate, review pending): `review_boundary_contract` now allows ≤6 material acceptance criteria and ≤10 covered files per independent-review packet (previously 3 / 5). The 240-second reviewer budget, route cardinality, AC partition and boundary-coverage rules are unchanged. `gate_enforcer.py` now reads both limits from the manifest instead of duplicating literals, so canon and enforcer can no longer drift, and the boundary-budget error states the canonical values. Tests assert both sides of the new ceiling (6/10 accepted; 7 AC or 11 files rejected) and a new projection test fails if the packet schema, the asset-budget prose or the portable enforcer disagrees with canon. Round-2 repair after independent review returned FAIL: the packet-schema field lines (`<1-6`/`<1-10`, `≤ 6`/`≤ 10`), the `independent-review` dispatch limit, the canon `scope_assets.budget` sentence, the portable machine enforcer (`shared_defs.py` bounds, packaged E2E now rejects 7 AC / 11 files) and the three `tools/*.md` adapters were still at 3/5 and are now aligned. Round-3 hardening after the second review: a boundary-registry budget test at the canonical limit and one file over it (`test_boundary_coverage_budget_follows_canon`, mutation-verified — reverting that path to hardcoded 5/3 now fails the suite), and the projection test also pins `gate_enforcer.py` to the manifest keys so it can no longer claim coverage it does not have. `claw-inspired-operator/SKILL.md` still projects ≤3/≤5 because it is a protected guard artifact and needs `HERMES_WORKFLOW_GUARD_ALLOW_PACK_EDIT=1` in the operator environment; that projection is recorded as a known gap, not claimed consistency. No version change, no acceptance or release claim.

- 2026-11-11 false-green closure (implementation candidate, review pending): this cycle's acceptance review returned FAIL on two real gaps, and the repair tightens rather than documents them away. Implementation-stage TDD now accepts a structured skip waiver only for overlay modes that declare `tdd_skip_requires_structured_waiver`; in the default mode a hand-filled waiver no longer substitutes for RED, while doc-only/ops-change/perf-only/data-mutation/refactor keep their documented path. `changelog_freshness.py` returns `UNKNOWN` instead of a confident `CURRENT` when `CHANGELOG.md` is deleted, and the external-document synchronizer now reports `UNRECOGNIZED` for an inventory header whose punctuation drifts off the grammar instead of silently reporting the document in sync. RED→GREEN recorded as `.hermes/state/cycles/20261111-sync-repair/red.json` and `green.json` (the earlier packet-local attempts are kept, as history rather than evidence, under `superseded/`); one pre-existing test row (implementation-stage waiver acceptance) was updated because the tightened behaviour intentionally invalidates it, and a new test asserts the overlay modes still work.

- 2026-11-11 external-document synchronizer repair (implementation candidate, review pending): the default targets now name the four maintained documents (`software-development-{training-manual,quickstart}` and their `.zh-CN` counterparts) instead of two retired files, and one shared header grammar drives both rewriting and staleness detection. Two silent false-PASS paths are closed — a Chinese header using the full-width colon, and the quickstarts' command-output header that embeds `check-inventory-counts.py` before the values. Prose that still described the script as covering retired filenames was corrected in all four documents, and the obsolete "INSTALL.zh-CN.md says six routes" warning was removed after verifying the file now lists all eight. RED→GREEN pairs are recorded in `tdd-external-doc-sync-{retry,fullwidth,quickstart-retry}`; `--check` now passes truthfully. No version change, no acceptance or release claim.

- 2026-11-11 portable distribution count check: `scripts/sync-counts.py` listed two external documents that no longer exist and skipped missing targets silently, so its external-doc check passed on nothing. The four maintained documents belong to the canonical pack and are governed by that pack's synchronizer, so the portable list is now empty with the reason recorded; portable counts and manifest drift remain clean.

- 2026-10-13 I1 inventory accuracy repair implemented, pending exact-candidate review: removed fixed 90/80/41/79 maturity rewriting from the count/version synchronizer; unsigned maturity stays unknown/pending and historical assessments are not renewed. Inventory now shares the root/immediate-skill scope, rejects manifest version drift, and explicitly distinguishes 20 Markdown references from 21 including machine JSON. RED reproduced six failures; the targeted regression subsequently passed. No acceptance/release claim, version change or dist update.

- 2026-10-13 controlled prose synchronization: the two declared external docs and create-hermes-project generated flow now describe audit baseline detection, expired-exploration INCONCLUSIVE, exact lean/full overlays, lossless canonical-history restoration, advisory persistent caches and real Green replay. No versions, historical records or dist artifacts changed; exact-candidate review/dual/final remain pending. The subsequent I1 read-only snapshot observes portable AGENTS.md at 4,948 UTF-8 bytes with explicit next-required-only lazy loading; the earlier 19,642-byte observation is stale for current status. Real model/provider/host input-limit compatibility remains unknown without current execution evidence.

- Aligned bounded route/recovery/final prose to current repair behavior: scoped audit exit compares source baselines (not OS write protection); exploration requires evidence and legal time bounds, with timeout INCONCLUSIVE/shortfall/next and no keep; doc-only/ops-change/perf-only/data-mutation inherit lean/full gates through allowed_routes; final closure actually replays Green and rejects recursive gate replay, rather than trusting SATISFIED declarations. 文档对齐不代表候选最终全绿或发布；未改历史验收、版本或提交状态。

- Kept eight lanes while separating classification, implementation, release and exit requirements; explicit per-gate compliance replaces generic task-complete projection. Fast discovery includes untracked/binary changes and fails closed on unknown Git state.
- Bound local review execution references, Green replay/cache and archive receipts to actual candidate/content/environment. Added locked event sequencing, terminal/idempotency checks and structured recovery lineage. Local evidence is not platform attestation.
- Corrected cache/recovery boundaries: all on-disk caches (including matching schema-2 keys) are advisory hints only and never authorize skipping replay; workspace reports replay on every invocation. Recovery refs require explicit current lane/candidate, real argv/candidate-root cwd and output-backed replay; reconciliation requires the immediately previous lane.blocked ref. No new secret, signing key or identity authentication was added. The old positive recovery fixture now adds only its explicit lane_id, preserving actual argv/output.
- Bounded archive/watchdog input processing: metadata 16 MiB, evidence 256 MiB per file / 1 GiB per tree / 10,000 files, streamed in at most 64 KiB chunks; JSON nesting over depth 100, nonregular inputs and symlink paths fail closed. Watchdog state/receipt scans also cap counts at 10,000. These are processing budgets, not disk hard quotas, inode immutability or same-user isolation; receipts remain local integrity metadata, not identity authentication. 归档/watchdog 输入预算不等于磁盘硬配额或身份认证；异常输入失败关闭。
- Migrated authorization to strictly signed schema 2; supplied exact-preimage clean/legacy/current installer validation and fail-closed unknown-custom handling. Active processes must restart to load changed runtime code.
- Reduced entry/controller/router prose and removed duplicate CI harness invocation; synchronized bounded review, archive ordering and maintained external/generator explanations. No measured token-cost or long-run stability improvement is claimed.
- Verification and release status: implementation candidate only; exact frozen-candidate independent review, live fan-out, final verification and commit evidence are recorded separately. Historical acceptance records are not renewed by these changes.

## [3.11.3] - 2026-10-08

### Changed — 版本 bump 至 3.11.3（为 portable 归因与产物重建铺路）

- 全部 67 个 `SKILL.md`、`pack-support.yaml`、`capability-matrix.json`、
  `skill-index.md`、中英 README 清单与 `portable-dev-methodology` 的
  `source_pack` 统一升至 `3.11.3`（203 处 / 72 文件）。历史发布记录
  （`docs/release/*`）与 `.hermes/state` 审计证据保持不变。
- 动机：portable pack 的 release 一致性测试把自身版本与 `source_pack` 硬绑定。
  portable 侧已累积两次未发布的模型数据修正（`cc1d77f` 模型表刷新、
  `479be86` DeepSeek model id 更正），需要以同一版本号重建 `dist/` 产物对外发布；
  源 pack 先 bump，portable 才能以真实归因跟随，而不是伪造 `source_pack` 版本。

### Fixed — 控制面测试对 `/tmp` 残留的隐式依赖（P2）

- `autonomous-multi-agent/tests/test_control_plane_tier1.py` 的
  `test_dispatch_check_pass` 与 `test_dispatch_check_fail_on_overlap` 把 fixture plan
  写入硬编码 `/tmp/ctl_dc`，只有在上一次运行恰好留下该目录时才通过；macOS 清理 `/tmp`
  后稳定 `FileNotFoundError` 失败（本次 bump 期间实测复现）。两处改用 pytest `tmp_path`
  fixture，消除跨运行状态依赖并可在并行下安全执行。
- 验证：`python3.11 -m pytest -q` → `193 passed, 73 subtests passed`（修复前 2 failed）。

### Notes — 本地环境前置

- `patches/tests`（L1.5 守卫单元 + 集成）需要 `ruamel.yaml`（经 `hermes_yaml` 间接导入）。
  本机 python3.11 原先缺失，导致 pytest 收集阶段直接报错、审计的 pytest 控制恒失败；
  已安装 `ruamel.yaml`（0.19.1）后 59 项守卫测试可正常收集并通过。这是环境补齐，
  不是 pack 内容变更。

## [3.11.2] - 2026-09-11

### Changed — control-plane release metadata reconciliation

- Unified all 67 current `SKILL.md` frontmatter versions, both current skill inventories, portable source attribution, pack-support metadata, capability matrix, and canonical skill index at `3.11.2`.
- Reconciled legacy current metadata drift from `3.11.0` in `pack-support.yaml`, `capability-matrix.json`, and the skill-index header without rewriting historical release evidence.
- Strengthened release controls so the audit, integrity checker, capability-matrix validator, and regression tests fail closed when canonical version sources disagree.

## [3.11.1] - 2026-09-01

### Changed — 2026-09-08 补充批次（lane 扩容 + 入口守恒修复，发布后落地未单独发版）

- **执行通道扩容 6→8**：新增 investigation（systematic-debugging，只诊断不实现，根因未知问题）与 audit（只读审查）两条 lane。entry lane 表、pack_lanes、router、lane contracts、dispatch table/flowchart 同步更新。
- **入口守恒修复（审计驱动）**：09-07 入口瘦身误删 entry 中的 independent review 关键词与 (a)(b)(c)(d) 证据契约，internal-integrity-audit CHECK 3b/4 FAIL。已紧凑恢复；entry↔operator 门禁链一致性恢复 PASS。
- **L1.5 project_root 绑定**：`tool-guard.py record` 写入的 lane event 携带 project_root；运行时守卫（model_tools.py）校验目标项目根与 lane event/profile 声明一致，跨项目写入被拒（`profile_project_root_mismatch`）。守卫测试 +2（mismatch/missing 均拦截），集成测试改为 hermetic（stub load_config）。
- **Inventory**：pack_scripts 40→41（github/ 技能脚本入库）；inventory clause 格式与 check-inventory-counts.py 检查器重新对齐。
- **调度表**：operator dispatch table 收录 github、codebase-inspection（消除 unreachable islands）。
- **Live E2E 重证明**：deleg_2e4ffeed / deleg_7325f7a8 双子代理扇出（binary_search + quick_sort），父会话复核 exit 0/exit 0、changed_files 零重叠；verdict 绑定当日候选指纹。
- 全量审计：run-pack-audit.sh ALL CONTROLS PASS（structural 9/9、hardening 8/8、integrity 5/5、28/28 控制面测试、LIVE-E2E FRESH）。

### Fixed — apply-l15-patches.sh 幂等性缺口（P2）

`apply-l15-patches.sh` 在守卫已安装（`model_tools.py` 含 `_evaluate_l15_guard`）时重复
运行会 `git apply --check` 失败并误报 "Dry-run: FAIL — patch may not apply cleanly"
（exit 1），真实状态是"已应用"而非"无法应用"。新增幂等守卫：apply 前先检测守卫标记，
已存在则输出 "Already applied … skipping" 并 exit 0；未应用仍走原 dry-run + apply 逻辑。
`patches/README.md` 同步说明幂等行为。

验证：场景 A 干净 HEAD 首次 apply exit 0 / 场景 B 已应用重跑 exit 0 / 场景 C 非 git 目录
fail-closed exit 1 / 场景 D 目录不存在 exit 1；`run-guard-tests.sh`（单元 27 + 集成 30）
全绿；`verify-patch-replay.sh` 5 项检查 PATCH_REPLAY_OK；`bash -n` 语法通过。

### Fixed — 2026-09-01 全量评审修复批次（P0×2 + P1×3 + P2）

评审动机：08-27 基线声称 ALL CONTROLS PASS，但 5 天后 run-pack-audit 出现 3 项 FAIL。
根因是 08-28 两个会话做了大规模变更（60 个 skill Canon Source 格式迁移、入口瘦身 -40%、
fast-lane 契约修正、watchdog 增强、新脚本）却未提交、未同步源仓库、未跑审计——
"改完不审计、改完不合流"流程断裂的活案例。

- **P0-1 watchdog 过期义务静默放行**：`workflow-watchdog.py` 检测到过期 hotfix 24h 义务
  仅打印警告但 `clean` 仍为 true（exit 0）——报警被吞。且 `run_watchdog()` 内的 print
  污染 `--json` 输出（JSON 前混入人读文本，解析必败）。修复：义务违规纳入结构化字段
  `overdue_obligations_count`，`clean` 同时考虑未授权提交与过期义务，JSON 输出纯净。
  5 场景探针实测（过期/空/已解决/人读/损坏 JSON）。
- **P0-2 L3 报警送达断裂**：lianghua_chanlun 的 watchdog cron（deliver=local + no_agent）
  在 09-01 11:30 检测到 2 个未授权提交（stale lane_event 下 3 连提交，L2 hook 未装、
  git commit 不经 L1.5），但报警只写入无人读取的 local 记录——检测有效、送达无效。
  修复：wrapper 违规时发射 macOS 桌面通知；过期义务计入违规。
- **P1-1 check_references 对新格式失明**：08-28 把 60 个 skill 的 Canon Source 改为
  "Additional dependencies: 裸文件名" 格式后，解析器（只认 "Depends on:"）对 60/65
  skill 失明，self-test FAIL。修复：解析器支持新格式 + 裸文件名解析到
  workflow-shared-references/references/ + 恢复 operator skill-local 引用的
  references/ 前缀。0 broken / self-test PASS。
- **P1-2 计数漂移**：skill-index.md（08-28 新增）使共享引用 19→20，硬编码计数未更新。
  修复：根 SKILL.md + 外部训练文档 prose + 结构化表全部同步。
- **P1-3 双仓库分叉合流**：安装副本独有 2 提交（b89c8d2/4b8fcf5）+ 73 文件未提交变更
  从未合入源仓库。全部内容镜像合流至 ai_tools/software-development 并提交；安装副本
  git 历史同步，两树内容一致，审计双 PASS。
- **P2 track_post_fix_obligation.py 测试覆盖**：新增 21 测试的生命周期套件（record →
  list → check → resolve + watchdog 集成契约：同文件名/同 schema/同状态词表）。
- **版本完整性**：08-28 批次与本次修复统一 bump 至 3.11.1（65 SKILL.md + README×2 +
  验收状态）。CHANGELOG 补记 08-28 令牌优化批次的入库事实。

验证：`run-pack-audit.sh` ALL CONTROLS PASS（结构 9/9、加固 8/8、完整性 5/5、引用 0
broken、清单 65/40/20 精确、pytest 179+73、控制面 11/11+28/28、adversarial PASS、
LIVE-E2E FRESH 绑定新指纹）；`sync-external-docs --check` PASS；live-E2E 重认证
（deleg_1fd36763 双子代理扇出，父代理亲复跑双 exit 0、changed_files 零重叠）；
watchdog 5 场景探针全过；tracker 21 测试全过。

## [3.11.0] - 2026-08-25

### Added — P1/P2/P3 domain routing helpers

- Added four P1 domain skills: `cloud-infrastructure`, `testing-strategy`, `event-driven-systems`, and `llm-engineering`.
- Added four P2 domain skills: `data-engineering`, `package-supply-chain`, `domain-modeling`, and `database-performance`.
- Added four P3 domain skills: `embedded-iot`, `game-development`, `desktop-development`, and `browser-extension`.
- Extended the operator Domain Fallback table and synchronized English/Chinese inventory, installation, training, and workflow documents.
- Refreshed candidate-bound live multi-agent E2E evidence after the domain expansion; the portable pack remains a separate v3.10.2 artifact.

### Changed — 2026-08-28 token-optimization batch (first landed in the installed copy; merged into this source repo 2026-09-01)

Entry SKILL.md slimmed 13,940 → ~8,400 chars (-40%); full entry chain 33,397 → 27,792
chars (-17%); fast chain 22,406 → 16,801 chars (-25%). 60 skills migrated to the
compact Canon Source format ("Global canon … + Additional dependencies: bare
filenames") with the new `skill-index.md` shared reference. Fast-lane contract
corrected (fast self-verifies inline at L1, no separate final-verification load;
route-contracts.json updated). Watchdog gained hotfix 24h post-fix obligation
tracking (new `hotfix-execution/scripts/track_post_fix_obligation.py`).
permission_enforcer.py gained `--auto` mode. check_references.py gained
`--fallback` basic inventory mode. tool-guard.py status gained lane_event age
display with `TOOL_GUARD_MAX_AGE_HOURS`. run-pack-audit.sh gained CHANGELOG
freshness advisory. shared-do-not-rules.md "Applies to" coverage expanded.


## [3.10.2] - 2026-08-23 (multi-agent review fixes)

### Fixed — 多Agent能力评审修复（P1 live-E2E 回归缺口 + P2 陈旧引用）

- **P2 陈旧引用**：`subagent-driven-development/SKILL.md` Cross-Session Persistence 段删除对已归档 `coordinator_heartbeat.py` 的"自动孤儿检测"表述，改为如实说明归档后孤儿检测为手动（coordinator 在 wave 间应用 resume 程序）。`team-coordination/references/coordinator-handoff-protocol.md` 的 "Automatic Failover / Durable Coordinator Failover" 两节标记 ARCHIVED（脚本已于 2026-08-20 归档，勿再安装其 cron），保留为历史设计记录并指向手动 Per-Phase Recovery Playbook。
- **P1 live-E2E 回归触发点**：`autonomous-multi-agent/tests/run_validation.py` 新增 `--live-e2e` 探针——打印控制面测试不覆盖真实 fan-out 的提醒，检查最近一次 `live-e2e-*.json` verdict 的新鲜度（缺失或 >30 天 exit 3 ADVISORY-STALE）。`scripts/run-pack-audit.sh` 新增 advisory 控制项接入该探针（exit 3 不阻断审计）。
- 本次修复同时执行了一次真实 live fan-out E2E（deleg_bc999ee7：binary_search + quick_sort 两并发子代理，文件面零重叠，父代理复跑两文件均 "All assertions passed" exit 0），verdict 记录于 `.hermes/state/reviews/live-e2e-2026-08-23.json`。pack 审计全绿（ALL CONTROLS PASS，live-e2e FRESH）。

## [3.10.2] - 2026-08-17

### Added — 技能拆分 vs reference 分层治理准则（P1-a 评审落地）

针对「完备性/效率/工程化/多Agent/多语言」五视角完整评审发现的架构一致性缺口实施：

- 新增 `workflow-shared-references/references/skill-vs-reference-boundary.md`：统一「何时拆独立技能（独立路由意图 + 独立 gate 语义 + 自足体量 + 独立加载）vs 何时加 on-demand reference（同入口深度 + 按需加载 + 不改 gate）」的决策准则。消除四种并存深度模式的无准则状态（Java 5 技能/0 refs、Python/Node 各 1 技能/4 refs、frontend 1+1、mobile 1+0），为 Go/Rust/C#/.NET 等新生态提供明确决策依据。
- `workflow-shared-references/SKILL.md` Reference Files 表登记该准则（shared_refs 18→19）。

### Added — live 多Agent E2E 验收 recipe（P1-b 评审落地）

针对「控制面 154 测试全绿 ≠ 运行时真能多 Agent 协作」的残余鸿沟实施：

- 新增 `autonomous-multi-agent/references/live-e2e-acceptance.md`：可重复的 live fan-out 验收 recipe（并发派发 → 文件面交叉检查 → 父代理复跑验证），作为控制面测试与运行时 spawning 之间的桥梁。
- `autonomous-multi-agent/SKILL.md` References 段登记。
- 真实 live E2E 验证（2 并发子代理 deleg_955795f8，binary_search 88.6s + quick_sort 118.3s）：两子代理均被 L1.5 正确拦截后自恢复（entry → operator → `tool-guard.py record` → 解锁），文件面零重叠，父代理复跑两文件 exit 0（"All assertions passed"）。该自恢复路径已沉淀为 recipe Pitfall 6。

### Changed

- 版本 3.10.1 → 3.10.2（全量 53 技能统一）。

## [3.10.1] - 2026-08-17

### Fixed — 悬空引用 + 派发表语言条目补全（P1/P2/P3 评审优化）

针对完整评审（完备性/效率/工程化/多Agent/多语言）发现的问题实施：

- 修复悬空引用 `hermes-agent-skill-authoring`（该技能已从 pack 移除并并入全局 `hermes-agent`）：`dispatch-table.md` 与 `pack-architecture-overview.md` 改为指向全局 `hermes-agent`；`commercial-hardening-audit.py` 的 canon 豁免集移除该陈旧名。
- `dispatch-table.md` 新增 Language / Platform 段，补全 5 条语言生态条目（python-ecosystem / node-backend / java-ecosystem / frontend-standards / mobile-development），对齐操作员内联派发表。
- `README.md` 新增 Language coverage 说明：Java 最深，Python/Node 各 1+4 refs，Go/Rust/C#/.NET 等无专门技能属有意延后、按需扩展。
- 清理 `__pycache__` 等构建产物（86 个，2.98MB）；`.gitignore` 与 tool-guard `SKIP_PATTERNS` 已覆盖，无需改动。

### Added — internal-integrity-audit 散文悬空引用扫描（P4 审计盲区修复）

评审发现 CHECK 2 "cross-reference staleness" 只扫结构化字段（`related_skills` + `skill_view(name=...)`），不扫派发表/架构文档里的散文式反引号引用——悬空引用 `hermes-agent-skill-authoring` 因此漏报。

- `internal-integrity-audit.py` CHECK 2 新增散文扫描：仅扫 6 个导航表面（入口/操作员 SKILL.md、dispatch-table.md、pack-architecture-overview.md、README.md、README.zh-CN.md），匹配 `[a-z][a-z0-9-]+`（含连字符）形态的反引号 token，命中非 pack 技能且非豁免者即 FAIL。
- 豁免集 `PROSE_EXEMPTIONS`：`hermes-agent`（全局技能指针）及 README "Removed:" 行的 3 个已移除技能名（writing-plans / low-token-execution-mode / todo-validation-method-pack）。只扫导航表面而非全部 170+ 引用，避免第三方包/ARIA 属性/代码示例误报。
- 验证：真实 pack 回归 PASS（0 stale）+ fail-closed 探针（注入假引用 `totally-fake-skill-xyz` → 立即 FAIL 且 exit=1）。

### Changed — 多Agent能力落地：波次派发文档化 + 异构模型字段诚实化

- 移除 `dependency_resolver.py` 异构模型 staffing 残留：`MODEL_TIERS`/`DEFAULT_MODEL_TIER`/`resolve_model_tier()` 及 Task 的 `model`/`model_tier`/`priority` 字段（消费者 `model_tier_cost_calculator.py` 已于 3.8.0 删除，字段彻底 inert）。
- 移除 `plan_guardrail.py` 的 `check_model_tiers`（guardrail 检查 8→7），消除对 inert 字段的"名大于实"校验。
- `SKILL.md`：任务 schema 删除 `model`/`model_tier`/`priority`；Phase 2 新增波次派发（task 数 > `delegation.max_concurrent_children` 时用 `dependency_resolver.py schedule` 分波）；Honest scope 改为引用可配置的 `max_spawn_depth`（≥2 启用嵌套），不再硬编码"this environment: 1"。
- 配套运行时建议（用户侧 config.yaml，非 pack 提交）：`delegation.max_concurrent_children` 5→8、`max_spawn_depth` 1→2。

### Changed — durable failover 声明诚实化（场景3 诚实降级版）

- `durable_coordinator.py` docstring/description："automatic failover" → "death-detection and recovery planning"；修正 TAKEOVER 描述（原"resumes pipeline"是假声明，实际只写恢复计划，不自动 resume）。
- `SKILL.md` + `README.md` + `README.zh-CN.md`：摘要里的 "durable Coordinator (lease-lock failover)" / "auto-failover" / "自动故障转移" 改为诚实的"死亡检测 + 恢复计划（人或 cron 触发，非自动）"；README 同时清除上一轮已删除的 model selection / priority scheduling 陈旧描述。
- `coordinator-handoff-protocol.md`：修正不存在的 `--auto-failover` flag（实为 `coordinator_heartbeat.py check --auto-takeover`），"Automatic Failover" 段标记 SUPERSEDED。
- `cross-session-persistence.md`：补充真·自动恢复的正确路径（Hermes Kanban dispatcher 或 resume cron）。

### Fixed — create-hermes-project.sh 同步 delegation 块（外部引导脚本）

`hermes profile create`（clean）不 materialize delegation 块，新 profile 静默回落内置默认（`max_concurrent_children=3`、`max_spawn_depth=1`、`subagent_auto_approve=false`），而非用户全局 delegation 策略（8/2）。引导脚本现已在 clean 模式整体同步 delegation 块（深度/并发/orchestrator/auto-approve/child timeout）到新 profile；clone 模式保留源 profile 的 delegation。SCRIPT_VERSION 3.10.0 → 3.10.1。

## [3.10.0] - 2026-08-15

### Changed — 专项 token 收紧（评审驱动的定向优化）

针对 Token 消耗合理性与工程化执行效率的专项评审后实施。全包 53 SKILL.md 存量 474K → ~455K 字符，max 14.3K → 12.8K，avg 8.9K → 8.6K；fast lane 单次执行少加载 1 个技能（5→4，约 12.4K → 10.3K tokens）。

- description 精简：42 个超长 description 平均 191 → 72 字符（前 57 字符 self-contained，触发词前置），YAML 全部合法。
- related_skills 精简：10 个技能的元数据去冗余（claw-inspired-operator 35→5 等）。
- 代码块下沉：observability-standards 14.1K→10.2K（-27%）、portable-dev-methodology 14.0K→10.1K（-28%）、task-planning 13.2K→11.9K（-9%）；新增 4 个 on-demand reference（code-examples、tool-adapter-strengthening-pattern、keep-in-sync-table、plan-only-mode）。
- fast lane 内联 fast-verification：fast-path-execution 自包含 L0/L1 验证（green_contract_validator.py --fast-lane + archive skip 条件），fast 不再单独加载 final-verification。

### Fixed — dispatch table 补全

claw-inspired-operator 的 Skill Dispatch 精简表漏了 portable-dev-methodology（完整 dispatch-table.md 第 88 行有），related_skills 精简后该技能变成审计孤岛（island/unreachable）。补全 "New project / export methodology" 行，structural audit 恢复 9/9。

## [3.9.0] - 2026-08-15

### Fixed — stale lane_event 恢复路径 + tool-guard 3.9 兼容

实测发现 lane_event 过期（>6h）后项目写锁死，且文档写的恢复命令走不通（鸡生蛋）：

- `tool-guard.py` 用 `X | None` 注解（3.10+ 语法），本机 `python3`=3.9.6 直接 TypeError → 加 `from __future__ import annotations` 兼容 3.9。
- R7 只读白名单把「从项目 cwd 运行的 `record` 命令自身」拦掉 → 文档化真实恢复路径（非项目 workdir + python3.10+ + `--cwd`），写入 claw-inspired-operator Tool-guard 段 + troubleshooting-guide 新增 "lane_event stale / write-locked" 条目。
- 计数漂移同步到磁盘真实值：functional tools 47→48、pytest 150→190。

### Changed — 5 个超重技能瘦身（details 下沉 references/）

将 5 个超过 15KB 阈值的 SKILL.md 的详细实现下沉到 on-demand references，SKILL.md 只保留心智模型 + 决策表 + 门禁 + 索引。全包 53 技能全部降到 15KB 以下（max 14.3K、avg 8.9K、huge: []）。

- autonomous-multi-agent 23.1K→10.4K（-55%）：subagent-protocol / typed-edges-and-guardrail / context-compaction-and-caching 下沉
- frontend-standards 18.5K→10.5K（-43%）：全部代码示例 → code-examples.md
- claw-inspired-operator 15.7K→10.7K（-32%）：合并 Canon Source/Global Canon，压缩 readiness + pitfalls
- fast-path-execution 15.4K→7.4K（-52%）：permission-enforcer 12-check 表 + slash-activation 下沉
- final-verification 15.2K→10.5K（-31%）：合并 Verify 清单

### Fixed — hardening audit 支持 markdown 锚点

`commercial-hardening-audit.py` 的 missing_support 检查不识别 `references/x.md#section` 锚点，把合法引用误判为缺失支持文件。加 `#anchor` 剥离。

### Added — Python 生态深度补齐（4 个 reference）

python-ecosystem 从单 8.2KB SKILL.md 补齐到 31.9KB 深度，与 Java 生态（34.6KB）对齐。

- references/pytest-advanced.md（6.3K）：fixture 作用域 / factory-as-fixture / parametrize / 插件 / mock 策略 / 异步测试
- references/type-system-mastery.md（6.0K）：Protocol / 协变逆变 / overload / TypeGuard / ParamSpec / TypedDict / 递归类型
- references/packaging-release.md（4.3K）：构建后端 / 版本管理 / PyPI 发布 / 锁文件 / 发布 checklist
- references/asyncio-deep.md（6.1K）：TaskGroup / 超时取消 / 并发原语 / 背压 / offloading / AnyIO

### Added — Node/JS/TS 生态深度补齐（4 个 reference）

node-backend 补齐测试、TS 类型、构建、异步运行时四个方向（此前完全空白或仅一句）。

- references/testing-node.md（5.0K）：Vitest/Jest / mock / supertest / testcontainers / fake timers / 覆盖率
- references/typescript-deep.md（6.1K）：条件/映射/模板字面量类型 / infer / satisfies / 收窄 / z.infer
- references/build-deploy-publish.md（4.6K）：tsup/esbuild/SWC / ESM-CJS 双包 / monorepo / npm 发布
- references/async-runtime.md（5.8K）：事件循环 / Streams 背压 / worker threads / 错误处理 / 优雅关闭

## [3.8.0] - 2026-08-14

### Changed — Entry-token fee reduction (档1去重 + 档2prose瘦身)

强制入口费从 ~8.5K tokens 降到 ~6.7K（-21%），纯去重 + prose 下沉，不动任何强制逻辑。

- **4 层强制链表格去重**: root 与 operator 各内联一份精简表，权威版本就在
  `workflow-shared-references/references/anti-fabrication-enforcement.md`。两处均改为一行指针。
- **dispatch 表去重**: root Step 2 的 31 行内联映射表 → 8 行核心表 + 指针到 operator 的 dispatch-table reference。
- **root Pitfalls 合并下沉**: 5/7（"too trivial"/"教学示例"同义）合并为一条；8/9/10（pack 维护类）下沉为一行指针（权威版在 operator Pitfall 9 + audit-pitfalls.md）。
- **operator Pitfalls 下沉**: 7/8（(a)(b)(c)(d) 完整说明 + final-verification 自审）精简为指针，权威版在 independent-review / final-verification 技能。保留 (a)grep/(b)compile/(c)logic 关键词以通过 internal-integrity 证据类型检查。

### Changed — Multi-agent skill slimming (details下沉)

将 autonomous-multi-agent SKILL.md 的三个"详细协议"块下沉到 on-demand references，
SKILL.md 只保留主流程骨架 + 指针（603 行 → 418 行，31.0K → 23.1K，省 ~26%）。

- Batch Review Mode（84行）→ `references/phase-4-batch-review.md`
- Goal-Driven Continuation Loop（48行）→ `references/phase-6-goal-continuation.md`
- Cross-Session Persistence（80行）→ `references/cross-session-persistence.md`

内容零丢失（逐段搬移），引用完整性 0 broken，190 tests 全过。

### Changed — Multi-agent honest-scope cleanup

独立架构评审指出多 Agent 层「名大于实」（设计跑在验证前面）并发现计数漂移。本次收尾删除过度设计脚本并诚实化定位。

- **删除 3 个零消费者、零测试的过度设计脚本**:
  - `org_graph.py` (569行) — 生成无人读取的 org-graph YAML
  - `model_tier_cost_calculator.py` (262行) — 为「不 spawn agent 的异构 staffing」算成本
  - `control_plane.py` (293行) — 声称「gate-enforce.py 强制」但其 YAML 无消费者，声明为假
  - 附带删除 `_self_review.py`（孤儿 + 第28行 SyntaxError + 报过时 "pytest 93/93"）
- **诚实化 `autonomous-multi-agent` 定位**: 从「fully autonomous / Zero manual terminal switching / spawns parallel implementers」改为「control-plane + 单层 delegate_task dispatch（spawn depth 1）」。前置条件从 ≥2 降到 ≥1 并发子代理。
- **补 42 项回归测试** (`test_auxiliary_scripts.py`): 覆盖 7 个此前零测试的脚本 context_compactor/goal_evaluator/review_batcher/setup_watchdog/durable_coordinator/migrate_to_store/state_store。
- 功能 Python 工具 50→48；多 Agent 脚本 22→19。
- 实测单层 live dispatch: delegate_task 派发 leaf worker 实现并跑通 binary_search，3/3 断言通过（9.6s）。

### Added — L1.5 门禁深度加固（R6/R7/R9）

基于红队对抗测试（`references/red-team-gate-bypass.md`）的完整加固，堵 6 类真实绕过。

- **R6 HMAC-SHA256 签名**: `lane_event.json` 携带 HMAC 签名，密钥在 `~/.hermes/state/workflow_guard.key`（600 权限）或 `HERMES_WORKFLOW_GUARD_SECRET`。守卫验签，缺失/不匹配即阻断，堵「自铸 lane_event」（P0-1）。
- **R7 只读终端白名单**: 无有效令牌时，terminal 命令若非「可证明只读」且写目标不落在受管项目，把运行时 cwd 的受管项目视为潜在写目标并拦，堵 `python3 script.py`/`make`/`npm install`/`git checkout` 等静态黑名单漏掉的间接写。
- **R9 文件系统权限闸**（`tool-guard.py lock/unlock`）: 项目代码文件 chmod 去写位（444），OS 层拒绝写，是唯一「静态分析被绕过时仍生效」的一层。

### Changed — 拦截工具扩展

- 拦截工具 7→11: 新增 `browser_click`, `browser_type`, `browser_press`, `process(write/submit)`
- 终端写检测 18→30+ 模式: R1 cd-aware 解析、R2 hermes 白名单化、R3 fail-closed、R4/R5 令牌时效/route 校验
- 绕过开关永久禁用: `HERMES_WORKFLOW_GUARD=0` 不再生效

### Fixed — 两个真实绕过缺陷

- **R7 gap 修复**: `python3 /tmp/writer.py` 脚本间接写此前被放行（脚本路径被 generic fallback 误判为「写目标」导致 R7 失效）。修复后正确拦截。
- **关键字参数检测缺口**: execute_code 内嵌写检测漏掉 `write_file(path=...)`/`patch(path=...)`/`open(file=..., mode=...)` 关键字形式。修复后正确检测。

### Added — 守卫测试资产固化

- `patches/tests/test_guard_unit.py` + `test_guard_integration.py`: 直接驱动生产代码（非复制胶水）
- `patches/run-guard-tests.sh`: 一键运行守卫单元 + 集成测试
- `patches/verify-patch-replay.sh`: 验证 patch 可从干净基线重放（5 项检查）
- `patches/README.md`: 完整文档（12 项增强 + 边界声明 + 可重放验证 + 守卫测试）

## [3.7.0] - 2026-08-12

### Added — DeerFlow-Inspired Optimizations

基于 ByteDance DeerFlow 2.0 (79.8K stars) 的 5 项设计模式借鉴。

- **P0 — Session Goals + Auto-Continuation** (`goal_evaluator.py`, 373行): `/goal` 设置完成条件，每次 final-verification 后自动评估，未达成时自动 spawn 修复子代理。安全帽：最多 8 次 continuations，连续无进展 2 次停止。5 种 verdict：satisfied / missing_evidence / needs_user_input / run_failed / goal_not_met_yet。
- **P1a — Skill Allowed-Tools Policy**: SKILL.md frontmatter 新增 `allowed-tools` 字段，3 个示例技能已配置 (fast-path, security-review, exploratory-spike)。子代理派发时按技能声明的工具白名单限制。
- **P1b — Context Compaction 动态触发** (`context_compactor.py`, 317行): Phase 2 前自动检查 token 估算，超 80% 阈值时切换 compact-lane 模板或触发消息压缩。支持多模型窗口大小 (GPT-4o/Claude/Gemini/DeepSeek)。
- **P2a — Typed Blocker 评估** (`green_contract_validator.py`): 6 种 blocker 类型 (passed/missing_evidence/needs_user_input/run_failed/external_wait/goal_not_met)，每种有对应的 recovery lane 和 action。
- **P2b — Per-Turn Slash Activation**: fast-path-execution 文档新增 `/skill-name` 单轮激活模式。

### Changed — L1.5 Guard Hardening

- **终端写检测**: 6→18 种模式 (新增 touch, mkdir, ln, curl, wget, tar, zip, git clone, pip, npm, heredoc, 行内 Python subprocess/Path.write_text/with open)
- **绕过开关永久禁用**: `HERMES_WORKFLOW_GUARD=0` 不再生效
- **未初始化项目拦截**: git 仓库无 `.hermes/state/` 时阻止写入并引导初始化
- **Patches 保存**: `patches/` 目录含 432 行 git diff + apply 脚本，Hermes 更新后可恢复

### Changed — Anti-Bypass

- 拦截工具 4→7 (新增 delegate_task, skill_manage, cronjob)
- lane_event 含 task_hash + 6h 时效检查
- Plan guardrail 注入防御：6 regex + 4 语义启发式

### Added — Expert Review Remediation

- `verify_test_evidence()` 添加到 gate_enforcer.py (L2)
- L3 workflow-watchdog.py 创建
- review_batcher.py 可执行脚本 (check/batch/estimate)
- 18 个新 pytest 测试 (test_harness_engineering.py)
- anti-fabrication-enforcement.md: 3-layer→4-layer
- daily_log auto_record + Resume context 注入
- check_references 扩至全量 inventory 覆盖

### Changed

- pack_scripts: 41→50 (累计新增 9 个脚本)
- 外部文档同步: training doc + workflow doc 更新
- 3 deprecated 技能保留为合法 redirect stub
- 元数据 body 文本统一 (20 coordination scripts, 93 tests, 18 refs)

## [3.6.0] - 2026-08-11

### Added — Harness Engineering P0+P1

基于 awesome-harness-engineering 和 OpenAI Agents SDK / DeerFlow / Nexent 的 harness 工程优化。

- **P0a — Handoff Validation (runtime edge enforcement):**
  - `handoff_validator.py` (新, 274行): `validate_output`(schema+precondition), `strip_boilerplate`, `extract_contract` hooks
  - `dependency_resolver.py`: Edge 新增 `on_handoff` + `output_filter` 字段
  - CLI: check(单边验证), filter(输出过滤), handoff(全计划验证)

- **P0b — Input Guardrail (pre-spawn plan quality):**
  - `plan_guardrail.py` (新, 268行): 6项检查 — cycles, file overlap, orphans, AC completeness, model tiers, handoff hooks
  - BLOCKER级: cycles, overlap, handoff hook validity; WARNING级: orphans, AC, tiers

- **P1a — Control Plane (centralized policy enforcement):**
  - `control_plane.py` (新, 302行): YAML声明的约束/反馈循环/策略
  - 4条内置约束: production write block, auth surface human approval, skill change audit, version bump sync
  - 3条反馈循环: consecutive lean failures→promote, reviewer false positive→warn, stale cache→invalidate
  - CLI: generate, validate, check, dump, policy

- **P1b — Daily Work Log (two-tier memory):**
  - `daily_log.py` (新, 202行): JSONL record/load/query/summarize/cleanup
  - 双层记忆: session_search (临时) → daily log (同日上下文) → memory (永久)
  - 30天自动保留

- **create-hermes-project.sh**: 新增 daily/ 目录 + control-plane.yaml 自动初始化; Typical flow 增加 guardrail + handoff 步骤
- **portable-dev-pack**: AGENTS.md 新增 5 个方法论章节 (Model Tier / Typed Edges / Plan Guardrail / Handoff / Daily Log)

### Changed
- `SKILL.md`: pack_scripts 37→41→45; 版本 3.4.2→3.5.0→3.6.0
- 外部文档: training doc + workflow doc 同步更新 (版本 + 脚本计数)

## [3.5.0] - 2026-08-11

### Added — java-ecosystem Split + Multi-Agent State Persistence

- **java-ecosystem 拆分为 5 个独立技能:**
  - `java-ecosystem` (精简版, 836→~190 行): Gradle/Maven, 测试金字塔, JVM 调优
  - `spring-framework` (新, 237 行): Spring Boot 核心, 验证, 缓存, 日志, MapStruct, AssertJ
  - `spring-security` (新, 232 行): SecurityFilterChain, JWT, OAuth2, CORS/CSRF, 安全测试
  - `spring-data` (新, 208 行): JPA N+1, @Version 乐观锁, 读写分离, QueryDSL, Flyway
  - `spring-cloud` (新, 221 行): 微服务, Resilience4j, OpenFeign, WebFlux, GraphQL, CQRS
- **Multi-Agent 状态持久化后端** (`state_store.py`):
  - SQLite 默认后端: task_states, dag_edges, checkpoints, cache_entries, locks 5 表
  - Redis 可选后端: 相同 API, 分布式就绪 (HERMES_STATE_BACKEND=redis://host:port)
  - 锁机制: acquire→renew→release, TTL 过期自动释放
  - 26 项单元测试全部通过
- **迁移脚本** (`migrate_to_store.py`): 旧 JSON → SQLite 自动导入, 幂等, `.migrated` 标记
- **coordinator_heartbeat.py**: `_get_in_flight_tasks()` store-aware, 回退到 flat JSON
- 技能总数: 52 → 56

### Added — Graph Engineering v3.5.0 (P0+P1+P2)

基于 awesome-graph-engineering (562 resources, 9 design layers) 的 agent 图工程优化。

- **P0 — 异构模型人员配置 (Model Tier Staffing):**
  - `dependency_resolver.py`: Task 新增 `model`, `model_tier`, `priority`, `role` 字段 + `resolve_model_tier()` 自动推断
  - `model_tier_cost_calculator.py` (新, 244行): `estimate`/`compare`/`validate` 三命令, 基于 Fable 5 + Heterogeneous Swarms 成本算术
  - `SKILL.md`: 新增 "Model Tier Staffing Strategy" 章节; planner/reviewer→frontier, implementer/verifier→mid, scout→scout
  - 典型 4-task pipeline: $2.63→$1.84 (↓30%, 实际运行估计↓55-65%)

- **P1 — 类型化边 (Typed Edges):**
  - `dependency_resolver.py`: `Edge` dataclass (schema/precondition/on_failure/on_partial) + `resolve_typed_edges()` + `validate_typed_edges()`
  - 5 种失败策略: `block`, `skip_nonblocking`, `fallback_to_default`, `escalate`, `retry`
  - `skip_nonblocking` + 下游依赖 → 验证器拦截
  - `SKILL.md`: plan.json `edges` 数组 schema 文档

- **P2 — 显式组织图 (Org-Graph Artifact):**
  - `org_graph.py` (新, 511行): `generate`/`validate`/`visualize`/`audit`/`diff` 五命令
  - 8 角色, 8 类型化边, 6 gate, 6 lane, small-world 反馈边 (reviewer→planner)
  - ASCII + Mermaid 可视化; git-diff 可追踪
  - `SKILL.md`: 新增 "Explicit Org-Graph" 章节

- **测试覆盖:** 75 存量测试 0 回归; 独立审查 6/6 ACs PASS; 绿色合约 L3 SATISFIED

### Changed
- `dispatch-table.md`: 新增 4 条 Spring 子技能映射
- `SKILL.md`, `INSTALL.md`, `INSTALL.zh-CN.md`: 52 → 56 技能计数
- `README.md`, `README.zh-CN.md`: inventory 表新增 4 个 Spring 技能
- `software-development-skills-training.md`: 新增技能 48-51

## [3.3.0] - 2026-07-29

### Added — Multi-Agent Runtime Hardening (P0+P1 from roadmap)

- **Blocker event scanner** (`message_bus.py scan`): Proactive scan of all task
  buses for unresolved blockers. Returns non-zero exit when blockers found,
  design for cron watchdog integration. Includes stale heartbeat detection
  (Coordinator liveness check) and age-threshold filtering.
- **Coordinator heartbeat + auto-handoff** (`coordinator_heartbeat.py`):
  Three commands — `emit` (regular liveness signals), `check` (silence
  detection with configurable threshold), `handoff` (force takeover signal).
  Supports auto-handoff when silence exceeds threshold.
- **Git-diff verification** (`pre_dispatch_validator.py --git-diff`):
  Cross-checks plan-declared file surfaces against actual `git diff` output.
  Catches plan drift where files are modified but not claimed by any task.
- **Dynamic parallelism adjustment** (`dynamic_orchestrator.py adjust-parallelism`):
  Recommends increasing/decreasing max_concurrent based on actual completion
  speeds and bus contention signals (stalled/blocked event counts).
- **Dependency ready notification** (`dynamic_orchestrator.py notify-dep-ready`):
  When a dependency task completes, writes notification artifacts to
  `.hermes/state/notifications/` so waiting subagents can discover readiness
  without polling bus files.

### Changed

- Multi-agent validation suite expanded from 22 to 31 control-plane assertions
  (9 new tests covering all P0+P1 improvements).

### Fixed

- `adjust_parallelism` early-return path now includes all required fields
  (`stalled_count`, `blocked_count`, `previous_max`).


- Deleted residual `dogfood/` directory (SKILL.md v1.0.0 + 2 support files) that
  remained in the pack after the v3.2.2 documented move-out. It was flagged by
  pack audit as an untracked, unlisted, and unreachable skill.
- Deleted residual `docs/dogfooding/` directory (2 orphan reference files).

### Added

- Added `.gitignore` to the pack root (covers `__pycache__/`, `.pytest_cache/`,
  `*.pyc`, `dist/`).

### Fixed

- Unified all 42 skills (41 sub-skills + root entry) to a single version `3.2.3`.
  The prior version fragmentation (30 at 3.1.0, 1 at 3.2.1, 10 at 3.2.2) was
  correct by intent (only changed skills were bumped) but confusing for users.
  All skills are now at the same version; future releases may return to
  per-skill bumping only when the overhead of full unification is warranted.
- Removed stale `docs/dogfooding/dogfooding-notes.md` reference from README.md
  and README.zh-CN.md "Additional documents" lists.
- Pack inventory accurately reflects 42 skills (41 sub-skills + root entry)
  with no residual or orphan directories.


- Added a pack-repository `pre-commit` hook (versioned at
  `scripts/pre-commit-hook.sh`, installed into `.git/hooks/`) so the pack applies
  its own L2 gate-enforcement discipline to itself.
- Added retroactive `docs/release/V3.2.1-RELEASE-NOTES.md` and
  `V3.2.1-RELEASE-GATE-RECORD.md`, completing the v3.2.1 artifact chain.
- Added `docs/maintainers/workflow-feedback-log.md` placeholder referenced by
  `workflow-pack-acceptance-suite/references/usage-feedback-telemetry-model.md`.

### Removed

- Moved `dogfood` out of the pack to the standalone skill `~/.hermes/skills/dogfood`.
  It was untracked, unlisted in README/CHANGELOG, unreachable from the operator
  dispatch, and missing Canon Source plus the four mandatory sections, which
  failed structural (6/9) and hardening (7/8) audits, 3 pytest cases, and
  external-document sync. Pack inventory returns to 42 skills.

### Fixed

- Separated Independent-only primary-scope metadata from Acceptance/Quality
  template fields, eliminating the remaining template-consistency false positive.
- Made `scripts/run-pack-audit.sh` the single pack-local audit orchestrator,
  running each distinct checker once plus the pack pytest suite; maintained
  verification, installation, and CI surfaces now call the runner instead of
  repeating its checks.
- Rewrote `PUBLIC-RUNTIME-SURFACE.md`: removed the duplicate `task-planning`
  classification and added the hotfix/ai_release lane skills.
- Added `software-migration-auditing` to the operator dispatch table and
  `related_skills` so installer/uninstall audits route through the controller.
- Made `scripts/run-pack-audit.sh` aggregate every control's result before a
  single final verdict (fail-fast no longer hides later checks) and select a
  Python 3.10+ interpreter explicitly per `pack-support.yaml`.
- Clarified inventory counting conventions in the root `SKILL.md`: 42 skills
  (41 sub-skills + root entry); 16 shared reference documents plus 1
  machine-readable route contract.
- Hardened `scripts/sync-external-docs.py` stale-prose detection with
  present-tense version-freshness patterns plus a regression test, after
  independent release-candidate review exposed a false PASS over three stale
  v3.2.1 current-version claims in the maintained external documents
  (corrected to v3.2.2).
- Bumped the pack to v3.2.2: root entry, pack-support matrix, and the eight
  content-changed skills (ci-cd-integration, claw-inspired-operator,
  dual-review, final-verification, portable-dev-methodology,
  profile-skill-sync, workflow-pack-acceptance-suite,
  workflow-shared-references); README EN/ZH inventory tables and maintained
  external documents synchronized.
- Slimmed the five `huge` (>15,000-byte) skills below the pack's own size
  threshold by extracting detail into per-skill references loaded on demand
  (content migrated, not deleted): portable-dev-methodology (40.1→14.1KB),
  workflow-pack-acceptance-suite (28.5→11.1KB), final-verification
  (26.7→14.9KB), claw-inspired-operator (17.6→15.0KB), root entry
  (18.4→14.9KB). Structural audit `huge` list is now empty.

## [3.2.1] - 2026-07-22

### Added

- Added `software-migration-auditing`, bringing the current inventory to 42 skills.
- Added a canonical machine-readable route contract, support matrix, and negative
  regression tests for route, review, verification, inventory, CI, and sync behavior.
- Added Python 3.10–3.13 and Ubuntu/macOS CI matrices.

### Fixed

- Made L0–L4 verification enforcement fail closed and bound review evidence to
  the exact final-verification candidate fingerprint.
- Made independent review explicit in Lean and Full route contracts and rejected
  placeholder evidence instead of treating file existence as PASS.
- Replaced hard-coded user paths in external-document synchronization with CLI
  path overrides and current-state prose drift detection.
- Unified current inventory/version claims at 42 skills and v3.2.1.
- Replayed declared test and workspace commands and required replayed output to
  match captured evidence before Green Contract provenance can pass.
- Kept the machine route manifest's Lean/Full `gates` list aligned with the
  documented five gates; implementation remains a phase rather than a sixth gate.
- Made the compliance reporter derive the candidate root from `.hermes/state`
  so candidate-fingerprint checks are stable outside the project working directory.
- Renamed compatibility declarations from ambiguous `tested`/`ci_tested` fields
  to target matrices and added direct contract tests against the CI workflow.
- Removed stale Hermes delegation assumptions about a fixed concurrency of three
  and universally available per-task toolset controls.
- Added a non-crashing `--help` path for the commercial hardening audit CLI.
- Hardened review evidence semantics against generic `compile PASS` and
  prefixed placeholder text, restricted review roles to the canonical schema,
  and made conditional completion require a valid, unexpired L4 waiver.
- Replaced fixed multi-Agent concurrency and unconditional task-toolset claims
  with live Hermes runtime discovery in the pack and maintained training guide.
- Completed the L4 waiver schema with the documented unsatisfied-requirement
  enum and rationale, and added malformed workspace argv regression coverage.
- Synchronized every maintained Lean/Full summary with Independent Review and
  independent Final Verification, and repaired training-guide section numbering.
- Made the Lean lane's own required-flow summary and the Full design shortcut
  explicitly name their independent review and independent verification gates,
  with a dedicated semantic regression test.

### Validation scope

- Local evidence proves the exact working-tree candidate only. Hosted required CI,
  signed artifacts, SBOM/provenance, customer pilots, support commitments, and
  public commercial readiness remain separate external obligations.

## [3.2.0] - 2026-07-14

### Added — P0 product and multi-Agent hardening

- Added LICENSE, NOTICE and THIRD_PARTY_NOTICES release artifacts.
- Replaced stale installation and release documentation with the canonical
  root entry, six routes and five gates.
- Added a repeatable 22-assertion control-plane harness for all eight
  autonomous-multi-agent scripts; historical traces are now explicitly
  illustrative rather than current runtime proof.
- Hardened the Portable Pack installer lifecycle, CI fail-closed behavior,
  security disclosure and legal release surface.

### Fixed — Full consistency audit

- Repaired the hotfix route contract so the operator explicitly names `final-verification` (L4).
- Fixed root-entry counting and canonical-version selection in `sync-external-docs.py`; public metrics now report 41 skills, v3.2.0, and 31 functional Python scripts without counting the shell launcher.
- Fixed `check_references.py` to parse the operator's compact `Depends on:` form and include the root entry skill; checker self-test now passes.
- Fixed `check_templates.py` to include the root entry skill.
- Removed cross-pack template-path and hardcoded-user-path false positives from active skill prose.
- Synchronized README/README.zh-CN entry instructions and the six v3.2.0 skill inventory rows.
- Synchronized portable pack script versions to v3.2.0 and strengthened version-content tests.
- Corrected portable README script counts from 26 to 27 and expanded prose-count coverage.

### Validation

- Structural audit: PASS 9/9; hardening audit: PASS 8/8.
- Internal gate/enforcement integrity audit: PASS 5/5.
- Reference checker self-test: PASS; 41 skills, 0 broken references.
- Template consistency: 41 skills, 0 mismatches.
- Portable pack: 135/135 script checks + 14/14 E2E = 149/149.

## [3.1.0] - 2026-06-08

### Added — Team Collaboration & Multi-Agent Hardening (2026-06-11)

- **`team-coordination/scripts/distributed_lock.py`** (200 lines): TTL-based advisory file lock for multi-developer coordination. acquire/release/status/list/cleanup with automatic expiry.
- **`team-coordination/scripts/team_dashboard.py`** (250 lines): Real-time dashboard generator. Reads .hermes/state/ artifacts for live task status, review queue, active locks. Supports --json, --markdown, --watch.
- **`team-coordination/scripts/review_notifier.py`** (180 lines): Pending human review checker. Alerts on reviews waiting >4h. Supports --slack, --json, --since filters.
- **`team-coordination/scripts/sla_tracker.py`** (300 lines): SLA/SLO compliance tracker. Tracks review latency, merge latency, task velocity, blocker resolution against configurable thresholds.
- **`autonomous-multi-agent/references/recovery-strategy-seeds.json`**: 12 pre-seeded recovery strategies across 6 failure classes for cold-start coverage.
- **`team-coordination/references/async-task-pattern.md`**: Cross-session async task execution via cron jobs. Pattern for pipelines that outlive a single session.

### Changed

- **team-coordination:** Added Scripts section documenting 5 scripts. Reference section updated with new artifacts and async-task-pattern.
- **autonomous-multi-agent:** Pitfall 5 updated with recovery-strategy-seeds.json reference. References section updated with seeds + async-task-pattern.
- **observability-standards:** Added Team SLA Tracking section with sla_tracker.py integration.
- **design-spec:** Added `references/brownfield-legacy-guide.md` — brownfield/legacy adaptation patterns, DB migration joint gate, characterization tests, Strangler Fig.
- **database-migration:** Added Joint Gate section referencing brownfield-legacy-guide.md for migration+code change coordination.
- **sla_tracker.py:** Added `collect` command for auto-collecting SLA metrics from git merge history.
- **intelligent_recovery.py:** `get_strategy_history()` now loads `recovery-strategy-seeds.json` on cold start (12 pre-seeded strategies).

### Added — Lane Contract Validator + Gate Enforcer (2026-06-11)

- **`workflow-shared-references/scripts/lane_contract_validator.py`** (300 lines): Machine-enforces lane entry/exit conditions. Validates diff size, forbidden surfaces, required artifacts, incident severity, LLM eval evidence per lane. Supports --json, --git-diff.
- **`workflow-shared-references/scripts/gate_enforcer.py`** (300 lines): Pre-commit hook that blocks commits if workflow gates are not satisfied. Scans .hermes/state/ for task completion, review verdicts, verification status, blocked tasks. Installable via --install-hook.
- **`design-spec/references/brownfield-legacy-guide.md`**: Brownfield/legacy adaptation — delta specs, characterization tests, Strangler Fig pattern, DB migration joint gate checklist, risk escalation rules, lane-specific migration constraints.
- **SLA auto-collection:** `sla_tracker.py collect` extracts merge latency and task velocity from git log.
- **Recovery cold-start:** `intelligent_recovery.py` auto-loads seed strategies when history is empty.

### Added — Archive Ledger, Gate Compliance, OpenSpec Borrowings (v3.1)

- **`workflow-shared-references/scripts/archive_ledger.py`** (218 lines): Change archive ledger. Records completed change context (specs, plans, reviews, evidence) to timestamped archive directory. Supports record/list/show with --json output. Integrated into final-verification as mandatory archive step.
- **`workflow-shared-references/scripts/gate_compliance.py`** (203 lines): Gate compliance auto-reporter. Scans task execution trail and reports mandatory gate pass/fail/missing per lane. Supports --route, --evidence, --json, --ci modes. Integrated into operator readiness rule.
- **`design-spec/templates/delta-spec-template.md`**: Delta spec format for brownfield changes — ADDED/MODIFIED/REMOVED requirements with scenarios.
- **`observability-standards/templates/slo-template.md`**: SLO/SLI definition template with error budgets, burn rate alerts, implementation examples.
- **`observability-standards/templates/dashboard-template.md`**: Grafana + Datadog dashboard JSON templates (9 panels).
- **`observability-standards/templates/alert-runbook-template.md`**: Production alert runbook with 5-min first response, diagnosis, mitigation, escalation.
- **`project-bootstrap/templates/project-context-template.yaml`**: Project context template (tech stack, conventions, constraints) auto-injected by operator.
- **`claw-inspired-operator/references/dispatch-flowchart.md`**: Mermaid flowchart of eight-route dispatch architecture.
- **`claw-inspired-operator/references/lane-contracts.md`**: Formalized entry/exit conditions for all eight routes.

### Changed

- **Architecture (95→97):** Added visual dispatch flowchart + formalized lane contracts with machine-checkable entry/exit/upgrade conditions.
- **Gate Discipline (95→97):** Documented checker --self-test protocol in operator. Added gate_compliance.py for automated per-lane gate verification.
- **Observability (94→96):** Added SLO/SLI, Dashboard, and Runbook templates — filling the gap between concepts and production-ready artifacts.
- **final-verification:** Added mandatory archive step after COMPLETE verdict.
- **design-spec:** Added delta spec format (ADDED/MODIFIED/REMOVED) for brownfield changes.
- **exploratory-spike-execution:** Added no-brief mode for lightweight exploration without formal brief.
- **claw-inspired-operator:** Added project context injection from .hermes/state/context.yaml.
- **project-bootstrap:** Added context.yaml generation in project setup.
- **create-hermes-project.sh:** v2.2.0 → v3.1.0. Added .hermes/archive/ directory + context.yaml initialization.
- README.zh-CN.md: Synced from v2.7.0 to v3.0.0.
- CHANGELOG.md: Added v2.8.0, v2.9.0, v3.0.0 entries.
- workflow-shared-references: Fixed SKILL.md count (40→39).

### Fixed

- claw-inspired-operator: check_templates.py false positive on `ai-product-release` field.
- workflow-shared-references: Pitfall 4 SKILL.md count updated from 40 to 39.
- profile-skill-sync: Stale version references (v2.5.1→v2.6.0) updated to current (v2.9.0→v3.0.0).
- autonomous-multi-agent: create-hermes-project.sh prerequisite version (v2.2.0+ → v3.1.0+).
- autonomous-multi-agent/references: Heterogeneous toolsets version tag updated to v3.0.0+.
- hotfix-execution template: Example version data updated from v2.3.0 to v3.0.0.

## [3.0.0] - 2026-06-04

### Added — Cross-Task Semantic Validation, Intelligent Recovery, Dynamic Orchestration

- **`autonomous-multi-agent/scripts/cross_task_validator.py`** (24KB): Cross-task semantic validation. 4 categories — API contract mismatches (multi-language: Python FastAPI/Flask, JS Express, TS Next, Go Gin), type consistency drift, behavioral invariant divergence, semantic conflicts. Added as Phase 3a between Collect and Review.
- **`autonomous-multi-agent/scripts/intelligent_recovery.py`** (25KB): Three subsystems — predictive failure detection (5 heuristic signals: velocity_collapse, error_storm, scope_creep, silent_death, persistent_failure), auto-rollback (git checkout + rm untracked + test cleanup), structured escalation (context package + retry history + bus events + recommended actions), strategy learning from recovery_history.jsonl. Added as Phase 2e.
- **`autonomous-multi-agent/scripts/dynamic_orchestrator.py`** (22KB): Four subsystems — bidirectional channel (Coordinator↔subagent inbox), dynamic dependency discovery (runtime signal + circular detection), shared artifact cache (API schemas/types/contracts), adaptive task sizing (historical completion analysis). Added as Phase 1b.
- **Multi-agent composite: 88→96 (+8)**: Orchestration 90→97, Parallel Safety 90→96, State Sharing 88→95, Failure Recovery 86→95, Dependency Mgmt 88→95, Human Oversight 86→93, Validation 85→96.

### Changed

- All 39 skills + entry point unified to v3.0.0 (hermes-s6-container-supervision excluded — island, not part of pack).
- `autonomous-multi-agent/SKILL.md`: 429→11,563B. Full pipeline expanded to 9 phases with improved pitfall coverage.
- Low-token refactor: 4 skills split (autonomous-multi-agent 42.9→10.9KB, hermes-agent-skill-authoring 17.5→5.6KB, claw-inspired-operator 13.0→5.8KB, workflow-pack-acceptance-suite 13.8→5.0KB). Max SKILL.md now 14.0KB, avg 8.4KB.
- `task-planning/SKILL.md`: Largest at 14,074B — compliant with pack size limits.

### Fixed

- `cross_task_validator.py` tuple-unpacking crash: `check_api_contracts()` now uses `for key, info` instead of `for (method, path), info` since endpoint keys are strings not tuples.
- Multi-agent cross-task semantic validation prevents integration bugs from reaching review phase.
- Dynamic orchestrator deadlock: `check-deps` now runs AFTER all subagents declare dependencies, not mid-phase.
- Predictive recovery cold-start: strategy learning documented as needing ≥5 entries per failure class.

## [2.9.0] - 2026-06-03

### Added — Real-Time Message Bus & Graceful Degradation

- **`autonomous-multi-agent/scripts/message_bus.py`**: JSONL event bus with 8 event types (started/progress/file_touch/blocker/warning/heartbeat/complete/failed). Coordinator reads with offset-based incremental tail. Phase 2c.
- **`autonomous-multi-agent/scripts/graceful_degradation.py`**: 5-tier strategy (RETRY_SAME → RETRY_REDUCED → SPLIT → SKIP_NONBLOCKING → ESCALATE). Auto-classification from failure class × attempt count. Per-phase can-proceed signaling. Phase 2d.
- **Multi-agent composite: 86→88 (+2)**: State Sharing 86→88, Failure Recovery 82→86, Human Oversight 84→86.

### Changed

- All 39 skills + entry point bumped to v2.9.0.
- `autonomous-multi-agent/SKILL.md`: Phase 2c + 2d sections integrated.
- Scripts: 14→16 (+message_bus.py, +graceful_degradation.py).

### Fixed

- Silent subagent failures: message bus heartbeat events (every 30s) expose stalled agents before timeout.
- Graceful degradation prevents single-task failure from aborting entire pipeline.

## [2.8.0] - 2026-06-03

### Added — DAG Resolver, Runtime Conflict Detection, PR Auto-Label, SLA Tracker

- **`autonomous-multi-agent/scripts/dependency_resolver.py`**: DAG-based dependency resolver. Topological sort for phase layout optimization, cycle detection, cross-phase dependency validation. `validate` and `schedule` subcommands.
- **`autonomous-multi-agent/scripts/runtime_conflict_detector.py`**: 4-layer runtime conflict detection — static (pre-flight), lock-based (advisory file locks), progress-based (bus polling), post-hoc (changed_files cross-check). Phase 2b.
- **`team-coordination/scripts/pr_auto_label.py`**: Automated PR labeling from task metadata — route, type, priority, review status.
- **SLA Tracker**: Per-phase timeout/stall SLA tracking with violation alerts.
- **Multi-agent composite: 84→86 (+2)**: Orchestration 88→90, Parallel Safety 88→90.

### Changed

- All 39 skills + entry point bumped to v2.8.0.
- `autonomous-multi-agent/SKILL.md`: Phase 1a (DAG resolution) + Phase 2b (runtime conflict) sections integrated.
- Scripts: 14→16 (+dependency_resolver.py, +runtime_conflict_detector.py, +pr_auto_label.py; -1 merged).
- Pre-dispatch validation now complemented by runtime conflict detection for in-flight overlap.

### Fixed

- Dependency chain validation: cycle detection prevents deadlocked task graphs.
- Runtime conflict detection catches file overlaps that emerge during parallel execution, not just pre-flight static analysis.

## [2.7.0] - 2026-06-03

### Added — Multi-Agent Resilience & Heterogeneous Dispatch

- **`autonomous-multi-agent/scripts/pre_dispatch_validator.py`**: 4-type conflict detection (file_overlap BLOCKER, db_table_overlap BLOCKER, api_contract WARNING, fixture_overlap WARNING). JSON + human-readable output, phase filtering. Integrated as MANDATORY step before every delegate_task call.
- **`team-coordination/references/coordinator-handoff-protocol.md`**: 6-step coordinator recovery procedure with lineage tracking, 4 conflict resolution rules, and emergency takeover protocol.
- **`team-coordination/references/subagent-progress-spec.md`**: Standardized `_progress.json` format — 13 fields, 6 write triggers, Coordinator consumption patterns for stall diagnosis and handoff.
- **Heterogeneous Agent Dispatch**: Per-task toolsets override in plan.json. 7-category assignment table. Default fallback `["terminal","file","web"]`.
- **Timeout, Retry & Circuit Breaker** (Phase 2a): 15min per-task deadline, 5min stall detection, 3-attempt exponential backoff (0s→30s→120s), 5-class failure diagnosis taxonomy, per-phase circuit breaker (CLOSED→HALF_OPEN→OPEN), retry budget tracking (`_retry.json`).
- **`QUICKSTART.md`**: English 5-minute quick start guide.
- **`team-coordination` GitHub PR Review Integration**: State machine (agent review→PR→human review→merge), gh CLI workflow, PR checklist template, stale review detection.

### Changed

- `autonomous-multi-agent/SKILL.md`: 244→429 lines (+185). Phase 2a resilience policy, pre-dispatch validation, heterogeneous dispatch, progress writing, 10 pitfalls (+4 new).
- `subagent-driven-development/SKILL.md`: 197→224 lines (+27). Failure-Class Routing extended with timeout/stall/retry-exhausted, Retry & Timeout Policy section, progress spec reference.
- `team-coordination/SKILL.md`: 179→181 lines (+2). Quick Reference gains coordinator-handoff-protocol + subagent-progress-spec entries. SPOF pitfall updated with handoff requirements.
- Scripts: 13→14 (+pre_dispatch_validator.py).
- All 40 skill versions: 2.6.1 → 2.7.0.

### Fixed

- Multi-agent Parallel Safety: 70→85 (+15) — pre-dispatch conflict detection + timeout prevents stalled agents blocking parallelism.
- Multi-agent Failure Recovery: 40→83 (+43) — timeout, exponential backoff, circuit breaker, coordinator handoff protocol, progress artifacts.
- Multi-agent Orchestration: 85→90 (+5) — heterogeneous agent dispatch with per-task toolsets.
- Commercial Readiness: 93.0→94.3 — recoverability strengthened by subagent resilience improvements.

## [2.6.1] - 2026-06-03

### Added

- `scripts/sync-external-docs.py`: External documentation auto-sync script. Counts pack state (skills, templates, scripts, refs, version) and updates metric lines in training doc and workflow doc. Dry-run by default, `--apply` to write.
- `workflow-shared-references/scripts/check_templates.py`: Template field consistency checker. Scans skill SKILL.md output fields and verifies every template contains them. Catches field drift (missing enums, stale blocker labels) before silent output gaps.
- `team-coordination/templates/team-dashboard-template.md`: Cross-team async visibility dashboard. Active tasks, gate status, blockers, evidence readiness, review pipeline, daily standup, sprint summary.
- `project-bootstrap/references/interactive-onboarding-wizard.md`: Self-guided Q&A routing flow. 7 paths (bug fix, small feature, full feature, exploration, hotfix, AI release, team) with decision matrices.
- `project-bootstrap/references/end-to-end-case-walkthroughs.md`: Three complete artifact-level walkthroughs: bug fix (fast, 20 min), new feature (lean, 3h), AI model switch (ai_release, 3d).
- `team-coordination/references/`: 7 extracted reference files for branching, task ownership, human review, merge conflicts, parallel workstreams, human-agent review integration, and multi-agent coordination.
- TC8 multi-agent test cases (6 sub-tests): parallel dispatch, file conflict detection, subagent failure handling, max concurrent children boundary, dependency chain, coordinator resume after interruption.
- Low-token output guidance in `fast-path-execution` and `exploratory-spike-execution` — all 4 execution lanes now reference `compact-output-policy.md`.
- Profile force-sync mode in `profile-skill-sync` — single-line bash overwrite for all profiles or a single profile.

### Changed

- **team-coordination slimmed**: 16,860B → 6,851B (-59%). Long-form conventions extracted to 7 `references/` files; SKILL.md retains core rules, quick reference table, and pack integration matrix.
- Templates: 37 → 38 (+team-dashboard-template).
- Scripts: 11 → 13 (+sync-external-docs.py, +check_templates.py).
- Acceptance suite TC count: 50 → 56 sub-tests (+TC8 multi-agent).
- `profile-skill-sync` stale count fixed: "38 skills" → "39 skills".

### Fixed

- Training doc template count drift: "39 模板" → "37 模板" (then → "38 模板" after dashboard template added).
- `task-plan-template.md`: Added missing `e2e` task type to enum.
- `evidence-matrix-template.md`: Added canonical blocker labels (`evidence_type_missing`, `non_code_evidence_missing`, `next`).

## [2.6.0] - 2026-05-23

### Added

- `hotfix-execution`: Fifth execution lane for SEV0/SEV1 production incident fixes. Skips design/planning/TDD, keeps dual-review + L4 green contract + 24h regression test obligation. Enters from and hands back to `incident-response`.
- `ai-product-release`: Composite AI/LLM release path. Five phases: evaluate → gate → data quality → staged rollout → verify. Orchestrates `llm-evaluation`, `ai-release-safety`, `data-quality-review`, `release-management`, `observability-standards`, and `final-verification` in governed sequence.
- `scripts/check_references.py` (workflow-shared-references): Reference integrity checker. Scans all Canon Source declarations, verifies files exist. Supports `--self-test`, `--quick`, `--json`. Operator blocks dispatch on reference faults.
- `scripts/observability_enforcer.py` (observability-standards): Programmatic observability validation at L0/L1/L2 levels. Checks structured logging, health endpoints, metrics, alert definitions, trace propagation.
- `scripts/security_enforcer.py` (security-review): Built-in security checker with zero external dependencies. Regex-based detection for secrets, injection, auth bypass, and config issues.
- `final-verification` L4 GO-WITH-CONDITIONS waiver protocol: Named owner, timestamp, 7-day remediation. Security/data-integrity/customer-data risks never waivable. Expired waivers revert to NOT YET COMPLETE.
- `team-coordination` Multi-Agent Coordination section: Agent role assignment (Coordinator/Implementer/Reviewer/Verifier), parallel lane coordination, state sharing artifacts, conflict resolution matrix, Coordinator SPOF mitigation.
- `task-planning` multi-agent fields: owner, parallel_eligible, depends_on, reviewer. Plan persistence path aligned between Plan-Only and multi-agent modes.

### Changed

- `claw-inspired-operator`: Dispatch table restructured from 35 flat rows into 7 semantic sub-tables (Routing, Lanes, Gates, Development, AI/LLM, Infrastructure, Maintenance). Added ai_release route contract.
- All 39 skills unified to version 2.6.0 (zero version drift).
- `security-review`: Review flow now includes built-in `security_enforcer.py` as pre-commit gate.
- `observability-standards`: Added Observability Enforcer section with L0/L1/L2 programmatic checks.

### Fixed

- Shared-reference SPOF: `check_references.py` + operator readiness rule catches missing/corrupted references before dispatch.
- Missing hotfix lane: SEV0/SEV1 incidents now have a dedicated execution lane with proper gate contracts.
- AI/LLM product path gap: Three individual AI skills now complemented by `ai-product-release` composite orchestrator.
- L4 green contract no-waiver dead end: GO-WITH-CONDITIONS protocol allows documented risk acceptance with binding remediation deadlines.

## [2.5.1] - 2026-05-15 (patch)

### Changed

- `fast-path-execution`: Added 12-item negative blocking checklist to the Ultra-Small Shortcut section. The shortcut now requires passing both positive criteria (5 items) AND avoiding all negative triggers (12 items) — auth, retry, defaults, logging, multi-goal, test-assertion redefinition, pricing, fallback policies, rollout, inconclusive evidence, interpretive acceptance, hidden coupling. This converts the abstract "single-surface" concept into mechanical yes/no checks, reducing model misclassification risk. Edge cases still documented in `ultra-small-boundary-misclassification-cases.md` for ambiguous situations.

## [2.5.1] - 2026-05-14

### Added

- `llm-evaluation/scripts/run_hermes_eval.py` now supports optional live OpenAI-compatible chat completions via `--mode live`.
- Live mode supports `--base-url`, `--api-key-env`, `--model`, `--temperature`, `--max-tokens`, `--timeout`, `--retries`, `--system-prompt`, and `--include-expected` for provider smoke tests.
- `llm-evaluation/references/hermes-agent-eval-guide.md` now documents deterministic and live model runs.

### Validation

- Deterministic Hermes/Agent eval: PASS 13/13.
- CLI help check: PASS.
- Structural Audit: PASS 9/9.
- Hardening Audit: PASS 6/6.

## [2.5.0] - 2026-05-14

### Added

- External blind-test protocol:
  - `docs/maintainers/EXTERNAL-BLIND-TEST-PLAN.md`
  - `docs/maintainers/EXTERNAL-BLIND-TEST-RUN-TEMPLATE.md`
  - `docs/maintainers/EXTERNAL-BLIND-TEST-RUN-2026-05-14-SIMULATED-SEED.md`
  - `project-bootstrap/references/blind-test-feedback-fixes.md`
- Track B-AI / TC7 acceptance suite:
  - `workflow-pack-acceptance-suite/templates/ai-llm-acceptance-cases.md`
  - `workflow-pack-acceptance-suite/templates/ai-llm-acceptance-run-report.md`
  - `docs/maintainers/AI-LLM-ACCEPTANCE-RUN-2026-05-14-v2.5.0.md`
- Hermes/Agent project-specific eval fixtures:
  - `llm-evaluation/references/hermes-routing-golden-set.jsonl`
  - `llm-evaluation/references/tool-call-golden-set.jsonl`
  - `llm-evaluation/references/safety-golden-set.jsonl`
  - `llm-evaluation/references/hermes-agent-eval-guide.md`
  - `llm-evaluation/scripts/run_hermes_eval.py`

### Validation

- Track B-AI TC7: PASS 8/8.
- Hermes/Agent deterministic eval: PASS 13/13.
- Generic sample eval candidate: PASS 6/6.
- Structural Audit: PASS 9/9.
- Hardening Audit: PASS 6/6.

## [2.4.1] - 2026-05-14

### Added

- Added a provider-free sample LLM evaluation fixture bundle:
  - `llm-evaluation/references/sample-golden-set.jsonl`
  - `llm-evaluation/references/sample-eval-guide.md`
  - `llm-evaluation/scripts/run_sample_eval.py`
  - `llm-evaluation/templates/llm-eval-report-template.md`

### Changed

- Bumped all 34 software-development skills to `2.4.1`.
- Documented the sample evaluation harness in `llm-evaluation/SKILL.md`.

### Validation

- Sample baseline run: FAIL as expected, 0/6 pass.
- Sample candidate run: PASS, 6/6 pass.
- Structural Audit: PASS 9/9.
- Hardening Audit: PASS 6/6.

## [2.4.0] - 2026-05-14

### Added

- Installed repository-local CI audit workflow:
  - `.github/workflows/software-skill-pack-audit.yml`
  - `scripts/run-pack-audit.sh`
  - `docs/ci-audit-workflow.md`
- Added onboarding and routing aids:
  - `project-bootstrap/references/first-week-adoption-demo.md`
  - `project-bootstrap/references/one-page-routing-decision-tree.md`
- Added compact output policy:
  - `workflow-shared-references/references/compact-output-policy.md`
- Added AI/LLM product-specialist skills:
  - `llm-evaluation`
  - `ai-release-safety`
  - `data-quality-review`

### Changed

- Bumped all 34 software-development skills to `2.4.0`.
- Integrated AI/LLM and data-quality routes into `claw-inspired-operator`, `project-bootstrap`, `task-planning`, `final-verification`, release, security, and observability links.
- Moved onboarding decision-tree detail into references to keep `project-bootstrap` below oversized-skill thresholds.
- Indexed `compact-output-policy.md` in `workflow-shared-references`.

### Validation

- Structural Audit: PASS 9/9
- Hardening Audit: PASS 6/6
- skills: 34
- versions: `{'2.4.0': 34}`
- Commercial Readiness: 97.10/100 target band

## [2.3.0] - 2026-05-14

### Added

- Added first-class commercial hardening artifacts for broad team adoption:
  - `project-bootstrap/templates/commercial-adoption-checklist.md`
  - `project-bootstrap/templates/team-rollout-playbook.md`
- Added auditable evidence artifacts:
  - `final-verification/templates/evidence-matrix-template.md`
  - `compliance-audit/templates/commercial-evidence-pack-template.md`
  - `security-review/templates/security-review-evidence-template.md`
  - `release-management/templates/release-gate-record-template.md`
- Added multi-session/team-state coordination protocol:
  - `team-coordination/references/multi-session-state-protocol.md`
- Added workflow-pack CI self-audit template:
  - `ci-cd-integration/templates/software-skill-pack-audit.yml`
- Added commercial hardening playbook reference:
  - `workflow-pack-acceptance-suite/references/commercial-hardening-to-95.md`
- Added v2.3.0 acceptance run report:
  - `docs/maintainers/PACK-ACCEPTANCE-RUN-2026-05-14-v2.3.0.md`

### Changed

- Bumped all 31 software-development skills from `2.2.0` to `2.3.0`.
- Updated `workflow-pack-acceptance-suite` Last Known Results to the v2.3.0 acceptance snapshot.
- Tightened `claw-inspired-operator` resume routing:
  - resumed exploratory/lean/full work enters `engineering-workflow-router`
  - resumed fast work enters `fast-path-execution` through operator readiness checks
  - fast resumes escalate to lean/full only when fast eligibility no longer holds
- Strengthened release, security, compliance, and final verification auditability through template references and related-skill links.

### Fixed

- Fixed Track B TC2.4 methodology conflict: previous operator wording routed all resumed work through `engineering-workflow-router`, while that router only accepts exploratory/lean/full. Fast resume now has an explicit lawful path.

### Validation

- Structural Audit: PASS 9/9
- Hardening Audit: PASS 6/6
- Track B Behavioral Acceptance: PASS 40/40 after TC2.4 repair
- Commercial Readiness: 95.30/100

### Migration Notes

- No skill names were removed or renamed.
- Existing projects using v2.2.0 can upgrade in place.
- If a project profile vendors this pack, re-sync the profile so all 31 `SKILL.md` files and new support templates are copied together.
- Teams with custom resume instructions should align them with the v2.3.0 fast-resume rule.
