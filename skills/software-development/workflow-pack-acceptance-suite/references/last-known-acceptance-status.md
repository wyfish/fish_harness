# Last Known Acceptance Status

pack_version: 3.13.2
audit_date: 2026-10-13 (last full acceptance audit; later dated entries below are per-release records, not a re-audit)
auditor: Hermes Agent
pack_path: ~/.hermes/skills/software-development/

## 2026-11-27 entry-controller audit repair — route: full, 17 files

- Scope: fixes for the audit in `/Users/yuwang/ai_tools/controller-audit-2026-11-27.md`, 17 files. Hotfix closeout prose aligned to canon (fix closes at L2, deploy carries L4 or an explicit deferred 24h obligation) in `incident-response/SKILL.md`, `hotfix-execution/SKILL.md`, `project-bootstrap/references/interactive-onboarding-wizard.md`, `engineering-workflow-router/SKILL.md`, `workflow-shared-references/references/compact-lane-context.md`, `README.md`, `README.zh-CN.md`, and — written through the pack-maintenance path because the L1.5 guard protects the controller surface — `claw-inspired-operator/SKILL.md`, `references/lane-contracts.md`, `references/dispatch-flowchart.md`. The controller repairs were applied by `~/.hermes/cache/scratch/apply_controller_doc_fixes.py`, which verifies every anchor and is all-or-nothing; their text was then re-read against the handoff and the canon (`route-contracts.json` hotfix `verification_level: L2`, `deploy_verification_level: L4`).
- Code: `lane_contract_validator.py` diff discovery now takes `--candidate-root` (a clean cwd can no longer report `PASS files=0` for a changed tree elsewhere) and forbidden-surface matching is path-token based with a declared benign-word set (`auth` no longer matches `author.py`; `AuthService.ts`, `oauth2.py`, `authentication.py` still match). Regression tests added in `workflow-pack-acceptance-suite/tests/test_route_contract_enforcement.py`.
- Guard harness: `test_guard_optimization.py` AST fixture now injects the module-level `UTC` name, so `test_all_decision_fields_signed` executes instead of raising `NameError`.
- Canon: `domain_escalation` registered in `pack-field-canon.md`; grep-audit pollution pitfall recorded as `audit-pitfalls.md` #37.
- Review-driven repairs (applied to this same 17-file candidate; every item below was re-reviewed at the final frozen fingerprint reported by the independent verifier, so no bullet claims a verdict):
  - (a) blocking: `hotfix-execution/SKILL.md` had two spots that pushed L4-only inputs onto the L2 fix contract — the green-contract step ("the targeted suite plus recovery context") and Machine Exit Evidence ("requires explicit bound Green/recovery inputs"). Both now state L2 = every test in the affected package/module passes with candidate-bound evidence, and assign base-branch freshness, recovery context and flake quarantine to the deploy (`deployment.production_verified` or explicit `l4_deferred`), explicitly noting their absence at L2 is not a gap.
  - (b) security narrowing: the `auth` benign-word set no longer excludes `authority`/`authorities` (they are the auth model in Java/Spring candidates), so `Authority.java` and `authorities.yml` are refused again, and a CLI-level regression test proves the contract's `forbidden_surfaces` still reach `_surface_match` through `validate_lane`.
  - (c) accuracy: `audit-pitfalls.md` #37 now labels its `.hermes` census a dated observation; `compact-lane-context.md` says "dual-review then fix closed at L2" instead of "review at L2", and its baseline clause says the baseline rule applies at L3 and above only; the header `audit_date` is annotated as the last full acceptance audit.
  - (d) attribution: the controller-directory repair changed closeout prose in `references/lane-contracts.md` and `references/dispatch-flowchart.md`; `claw-inspired-operator/SKILL.md` was edited there for the bounded-lane `--candidate-root` readiness bullet only, because its L2/L4 sentences were already correct. All three went through the anchor-verified pack-maintenance script, never a tool write.
  - Findings this candidate deliberately does not fix — including the controller hotfix chain's missing `hotfix-execution` gate, the unpinned benign-word membership, host-bound test paths and the QUICKSTART drift — are listed as open items in `.hermes/state/cycles/20261127-controller-audit/follow-ups.md`.
- Counts at this entry: 67 skills / 44 scripts / 22 Markdown refs (23 incl. JSON) at v3.13.2. No version bump and no CHANGELOG heading in this commit (same shape as the earlier `fix(gate):` commit), so the CHANGELOG freshness control reports GRACE/STALE advisory rather than CURRENT.
- Route: `full`, because the candidate is 17 files and `lean` refuses more than 15 (`lane_contract_validator.py --lane lean --stage implementation --git-diff` returned `FAIL: Too many files: 17 (max 15 for lean lane)`). The review registry therefore declares two boundaries (tooling 6 files / documentation 11 files) inside the 15-file packet budget. Cycle artifacts — spec, plan, task records, RED/GREEN lineage, reviewer evidence and the final Green replay — live under `.hermes/state`, not in this file; this entry records implementation facts and at-most-what-was-observed claims only.
- This entry claims no review verdict, no verification level and no live E2E re-proof by itself. The pre-existing `patches/tests` failures (L1.5 patch no longer applying to current upstream `model_tools.py`) and the 3 `test_guard_optimization` failures observed at audit time are outside this scope; the latter are fixed here, the former are untouched by user decision.
- Earlier entries in this file state `<=5 files / <=3 material AC` packet budgets. Those numbers are historical: since v3.12.0 the enforced budgets are `route-contracts.json` `max_covered_files=15` and `max_material_criteria=6`.

## 2026-11-22 project commit gate removed — implemented, review pending

- Scope: the pack no longer ships or installs a git commit hook. `templates/project-pre-commit-hook.sh` deleted; `--install-hook` removed from pack/mirror `gate_enforcer.py` and from portable `gate-enforce.py`; `create-hermes-project.sh --with-gates` now installs only the `AGENTS.md` L0 block plus `gates-installed.json`, never reading, backing up or replacing `.git/hooks`; nine locally installed template/legacy hooks were removed with `pre-commit.pack-gate-bak-<UTC>` copies kept beside them. L1.5 write-before authorization (including its hook-dodge detection), explicit/CI gate enforcement, the pack's own self-audit hook and the L3 watchdog are unchanged.
- Executed evidence (this working tree): `scripts/run-pack-audit.sh` → structural 9/9, hardening 8/8, internal integrity 5/5, references 0 broken, templates 0 mismatch, inventory 67 skills / 42 scripts / 20 Markdown refs (21 incl. JSON) at v3.11.3, pytest `1237 passed, 212 subtests passed`, control plane 11/11 + 28/28, adversarial probe PASS, no build artifacts; the LIVE-E2E control is re-proved separately after this record is written, so this entry does not claim it. Portable `scripts/test_suite.py --quick` 109/109; `create-hermes-project/test-smoke.sh` 55 passed / 0 failed (gate section now asserts no hook, record covers `AGENTS.md` only, atomic rollback, foreign hook byte-identical); `scripts/sync-external-docs.py --check` PASS on all four maintained documents.
- Classification: implementation + local verification only. Independent review, dual review and final verification are pending; no acceptance, version bump or release claim is made, and the removed project hooks are reversible from their backups.

## 2026-10-13 rework registry preparation — implemented_pending / UNFROZEN

- Current candidate remains implemented_pending, not accepted or released. Original frozen review is REJECTED; new exact-candidate independent review, dual-review and independent final verification are pending.
- Observed prior parent outputs: main pytest `970 passed, 147 subtests passed`, but the main audit exit was nonzero with LIVE-E2E STALE; portable regression `360 passed, 33 subtests passed`. These are observation snapshots, not final acceptance. Runner `159` total / `23` E2E are registrations, not execution signatures; the suite owner still writes `test_suite.py`, so parent must refresh afterward.
- Current portable `AGENTS.md`: 4,948 UTF-8 bytes. Portable ultra L0 conservatively remains UNKNOWN without fresh conclusive model-independent behavior evidence; normal fast remains L1. Main registered ultra semantics are a separate consumer, not proof of portable L0 support.
- Short local subprocess chain was exercised against current shared execution refs (three targeted tests); archive/restart/FAIL retention and simulated seven-hour TTL do not prove actual provider switching, native fan-out or multi-hour stability. Actual provider and long-duration evidence remain UNKNOWN. Original V1 AC are unchanged: any criterion requiring unavailable live evidence receives NO VERDICT; longer provider/live validation is a non-goal pending user decision, not an implicit waiver.
- Review packets target <=240s, <=5 files, <=3 material AC; delta union and the 92-file staged index hash must be checked again after the last owner write. Evidence and handoff: `/Users/yuwang/.hermes/cache/scratch/dev-pack-repair-20261013/rework/registry-sync/`.

## 2026-10-13 I1 accuracy repair — implemented, pending exact-candidate review

- State: repair implemented; exact frozen-candidate independent review, dual-review and independent final verification are pending. Current maturity remains unknown/pending without exact current signed evidence. No current candidate PASS or release claim.
- Removed the fixed maturity-score update path from `sync-external-docs.py`; structured count/version synchronization remains active and dated assessment records are unchanged. Inventory uses root plus immediate non-hidden skill manifests and rejects their version drift; shared-reference prose is Markdown-only (20), with machine JSON included only in the diagnostic total (21).
- Targeted TDD evidence: six expected RED failures, then 12 targeted tests passed. These are narrow repair tests, not complete pack acceptance. Logs: `/Users/yuwang/.hermes/cache/scratch/dev-pack-repair-20261013/inventory/`; later edits require re-binding exact-candidate evidence.
- Current read-only snapshot: portable `AGENTS.md` is 4,948 UTF-8 bytes and contains explicit next-required-only lazy loading. This replaces the stale current-state 19,642-byte observation; it does not prove live model/provider/host compatibility. Live compatibility and public provenance/attestation remain unknown/unproven.

## 2026-10-13 controlled prose sync — pending exact-candidate review

- Two packets (three files each): external training/workflow docs plus generator prose; main/portable CHANGELOG plus this status record. Scope excludes historical mirrors, other profiles, runtime modification, versions and dist.
- Checks are narrow documentation/syntax evidence only; exact-candidate independent review, dual-review and independent final verification remain pending. No current candidate PASS or release claim.
- The portable AGENTS.md size observation was superseded by the I1 read-only snapshot above (4,948 UTF-8 bytes with explicit next-required-only lazy loading). Neither packet edited that entry. Real model/provider/host input-limit compatibility remains unknown.
- Evidence log: /Users/yuwang/.hermes/cache/scratch/controlled-prose-sync-2026-10-13.log. Later source edits invalidate candidate-bound evidence; parent must bind final review to the current complete candidate.

## 2026-10-09 optimization candidate — implementation in progress

- This dirty working-tree candidate is under implementation; exact-candidate independent review, dual-review and independent final verification are pending. No current PASS, new maturity score, long-run stability or release claim is signed here.
- Scope: route-contract stages/modes, schema-2 authorization and TTL, lazy loading, candidate/evidence integrity, explicit local lifecycle/recovery/archive controls, and controlled documentation/CI de-duplication.
- Documentation consistency checks are narrow evidence, not full-runner or live-E2E acceptance. Later edits invalidate earlier candidate-bound verdicts. Parent closeout must bind the final candidate and real command results.
- Local metadata identities, HMACs/output hashes and archive receipts establish local integrity, not platform attestation or public supply-chain provenance.
- The dated entries below are historical records. Their totals and scores are not the current candidate's verification or capability maturity.

## 2026-10-08 v3.11.3 control-plane release (committed)

- Version surfaces unified at `3.11.3` across all 67 `SKILL.md` manifests,
  `pack-support.yaml`, `capability-matrix.json`, `skill-index.md`, both README
  inventories, and `portable-dev-methodology` `source_pack` (203 occurrences in
  72 files). Dated historical records and `.hermes/state` audit evidence were
  deliberately left untouched.
- Rationale: the portable pack's release-consistency test hard-binds its own
  version to `source_pack`, so the two accumulated portable fixes (model-table
  refresh `cc1d77f`, DeepSeek id correction `479be86`) could not be published
  under a truthful source attribution until this bump.
- Defect fixed in the same release: `autonomous-multi-agent/tests/test_control_plane_tier1.py`
  wrote its fixture plan to a hardcoded `/tmp/ctl_dc`, so two tests passed only
  when an earlier run had left that directory behind. Both now use pytest
  `tmp_path`; the suite is hermetic and parallel-safe.
- Audit evidence for this candidate is recorded in
  `docs/release/V3.11.3-RELEASE-GATE-RECORD.md`.

## 2026-09-11 v3.11.2 control-plane release candidate (uncommitted)

- All 67 current `SKILL.md` manifests, present-tense inventory/version metadata, pack support declaration, capability matrix, portable source attribution, and skill index were reconciled at `3.11.2`; dated historical entries remain unchanged.
- Full pack audit passed on Python 3.11: structural 9/9, hardening 8/8, integrity 5/5, `193 passed, 73 subtests passed`, control-plane validation 11/11, comprehensive suite 28/28, and fresh candidate-bound live E2E evidence.
- Version consistency is now fail-closed in the pack audit, integrity audit, capability-matrix validator, and phase-2 regression suite; README inventories also reject duplicate or missing current sub-skill rows.
- Controlled external documentation was intentionally not modified from this canonical-root-only release candidate; `sync-external-docs.py --check` reports external drift and must be reconciled by the separately authorized external-root workflow.

## 2026-09-01 full-suite hands-on review + P0/P1/P2 fix session (commit 19b5f9a + this)

Auditor ran everything hands-on (glm-5.3 model; no subagent substitution for
controls — subagents only for the live-E2E fan-out itself): run-pack-audit.sh
found 3 FAILs 5 days after the 08-27 ALL-PASS baseline. Root cause: the 08-28
sessions left a 73-file batch (Canon Source format migration on 60 skills,
entry slimming, watchdog enhancement, new scripts) uncommitted, un-merged to
the source repo, and un-audited. Findings fixed same session:

- P0-1: watchdog overdue-obligation alerts were silently swallowed (clean=true,
  exit 0) and run_watchdog() prints polluted --json output. Fixed + 5-scenario
  probe (overdue/empty/resolved/human/corrupt-JSON).
- P0-2: L3 alert delivery was broken — the lianghua_chanlun watchdog cron
  detected 2 real unauthorized commits at 11:30 but deliver=local + no_agent
  meant nobody ever saw it. Wrapper now fires a macOS desktop notification;
  overdue obligations count as violations. Also found: those commits used a
  stale (>6h) lane_event; L2 hook not installed on that project; git commit
  bypasses L1.5 by design (it intercepts tool writes, not commits).
- P1-1: check_references.py was blind to the new compact Canon Source format
  (60/65 skills invisible). Parser fixed, bare-filename resolution added,
  operator skill-local ref prefixes restored. 0 broken, self-test PASS.
- P1-2: shared-reference count drift 19 → 20 (skill-index.md added 08-28).
- P1-3: dual-repo fork merged — installed copy carried 2 unpushed commits +
  73-file uncommitted batch vs the source repo. Content-mirrored both ways;
  both trees identical, both audits ALL CONTROLS PASS.
- P2: track_post_fix_obligation.py got a 21-test lifecycle suite incl. the
  watchdog integration contract (same file/schema/status vocabulary).
- Version integrity: 65 SKILL.md + READMEs bumped 3.11.0 → 3.11.1.

Cross-model enforcement evidence gathered during this audit: L1.5 guard
(written by earlier deepseek sessions) blocked this glm-5.3 session's probe
writes twice (shell redirect + write_file without lane_event); gate_enforcer
fail-closed probe valid=false on NOT YET COMPLETE; live-E2E fingerprint
binding correctly invalidated stale evidence and forced re-proof.

Verdict by dimension (2026-09-01): engineering PASS (chain proven live across
models; but repo-merge discipline failed between 08-28 and 09-01 — the pack
now requires commit+audit in the same session); multi-agent PASS for local
control plane (live fan-out re-certified, deleg_1fd36763); accuracy PASS
(parser restored, counts synced); consistency PASS (dual-tree identical,
external docs in sync); long-run gate adherence CONDITIONAL — L0/L1/L1.5 held
across models and sessions, L2 depends on per-project hook installation,
L3 detection works but its delivery channel required this fix.

## 2026-08-27 full-suite hands-on review + review-schema documentation (commit b89c8d2 + this)

Auditor ran everything hands-on (no subagent substitution for controls;
subagents only used for the live fan-out recipe itself): `run-pack-audit.sh`
ALL CONTROLS PASS — structural 9/9, hardening 8/8, internal-integrity 5/5,
references 0 broken, templates 0 mismatch, inventory 65/39/19 exact, pytest
179 + 73 subtests, control-plane 11/11 + comprehensive 28/28, adversarial
probe PASS, version-currency PASS, audit runtime ~8.5s. External sync:
sync-external-docs --check PASS; portable-dev-pack test_suite --e2e 152/152 +
sync-counts 0 drift; create-hermes-project.sh SCRIPT_VERSION=3.11.0 aligned.

Adversarial gate tests (hands-on): L1.5 HMAC tamper/forgery/future-timestamp
all blocked; stale lane_event blocked; L2 fabricated stale test evidence
FAIL-blocked, fresh evidence PASS. Two real live-E2E fan-outs re-run same day
after candidate-fingerprint drift correctly invalidated the prior verdict
(the guard enforced re-proof); both tasks parent-verified (rerun exit 0,
changed_files overlap empty). HTTP 429 rate limits hit subagents twice —
honest note: retries succeeded, but batch fan-out under provider rate limits
is a real operational constraint, not a pack defect.

Findings fixed same session:
- P2: 10 domain skills (v3.11.0 additions) descriptions 90-109 chars → all
  trimmed ≤89 (64/64); audit gap noted (length unchecked — presence-only).
- P3: verification.json schema documented in final-verification checklist;
  review-packet machine-enforced JSON schema documented in
  dual-review/templates/review-packet-template.md (fields, substantive-
  evidence rule, id-not-path refs, evidence-outside-reviews rule, exact
  per-route cardinality table, identity rules); independent-review SKILL.md
  output section now points to the JSON schema (prose format alone does not
  clear gate_enforcer); dual-review SKILL.md persists-verdict pointer added.
- Documentation sufficiency proven empirically: lean AND full candidates
  constructed from the docs alone pass gate_enforcer first try (prior gap:
  6 rounds of trial-and-error were needed before documentation).

Residual observations (accepted, not blocking): pack self-maintenance
pre-commit treats tool-guard failure as allowed (intentional for pack's own
repo; project template hard-blocks); review evidence files must stay outside
reviews/ dir (documented now).

Verdict by dimension (2026-08-27): engineering PASS+ (enforcement chain
proven live twice in one day); multi-agent PASS for local control plane
(4 capabilities honestly NOT_PROVIDED); efficiency PASS (entry chain ~10K
tokens, all skills <15KB, audit 8.5s); accuracy PASS+ after doc fixes;
consistency PASS (dispatch 41 rows match skills; gates consistent at 4
positions); scalability PASS (12 domain skills added with zero audit regressions);
over-design CONTROLLED (orchestration layer already pruned 19→7 in 08-20).

## 2026-08-23 full multi-dimension audit (post live-E2E fix commit e57fe1d)

Auditor re-ran every pack-local control hands-on (no subagent substitution):
`run-pack-audit.sh` ALL CONTROLS PASS — structural 9/9, hardening 8/8,
internal-integrity 5/5, references 0 broken, templates 0 mismatch, inventory
53/35/19 exact, version drift none, hygiene clean, version-currency PASS,
pytest 176 + 73 subtests, control-plane run_validation 11/11 +
comprehensive_suite 28/28, live-e2e verdict FRESH (0 days,
`.hermes/state/reviews/live-e2e-2026-08-23.json`). External sync:
`sync-external-docs.py --check` PASS (training + workflow docs); portable-dev-pack
test_suite --e2e PASS + sync-counts no drift (27/9/16/17, 152 tests);
create-hermes-project.sh SCRIPT_VERSION=3.10.2 aligned. Git committed: e57fe1d
(live-E2E freshness probe + stale coordinator ref fixes; pre-commit self-audit PASS).

Verdict by dimension: architecture PASS (single controller, 8 lanes, 5-gate
chain consistent, shared canon 20/20); gate discipline PASS (L0-L3 chain
consistent; L1.5 guard confirmed live-blocking stale lane_event during audit);
recoverability PASS; methodology coverage PASS; observability PASS (doc-level
standards; production evidence is delivery/commercial scope); security PASS
(methodology-level; dependency-scan/secret-detection are documented checklists,
not mandatory CI — commercial gap); collaboration/multi-agent PASS for local
control plane only (distributed runtime honestly not claimed); quality PASS
(53 skills <15KB, 53/53 frontmatter valid, external docs in sync); onboarding
PASS (bilingual QUICKSTART + project bootstrap aligned). No new P0/P1/P2 found.

## 2026-08-23 runtime depth bump (max_spawn_depth 2 → 3)

`delegation.max_spawn_depth` raised to 3 in `~/.hermes/config.yaml` (user
directed). Verified live: 父(0) → L1 orchestrator → L2 orchestrator → leaf(3)
chain completed — the level-1 orchestrator successfully delegated to its own
sub-orchestrator/leaf and cross-checked the leaf artifact via terminal
(deleg_2f5f6bae transcript; `/tmp/depth3_test/leaf_out.txt` = `depth3-ok`).
The multi-agent skill docs describe depth generically ("bounded by
`delegation.max_spawn_depth`") so no pack doc change is required. Note: deeper
trees multiply API cost (~42K input tokens for a single 3-level probe); use
tree-shaped decomposition only when a domain boundary genuinely needs it.

## 2026-08-20 post-audit triage (orchestration script layer)

The orchestration script layer in `autonomous-multi-agent/scripts/` was reduced
from 19 functional scripts to 7 (plus 6 archived under `scripts/archive/` and 7
deleted). Rationale: the removed scripts assumed an async long-running
multi-process runtime that Hermes `delegate_task` (synchronous, parent-coordinated)
does not provide. Retained: plan_guardrail, pre_dispatch_validator,
dependency_resolver, review_batcher, context_compactor, daily_log,
plan-md-to-json. Control-plane checks re-baselined to 52 (28 comprehensive +
11 validation + 13 auxiliary); full pytest suite 176 passed + 73 subtests.
The test numbers below in older release notes are historical records of their
audit date, not current totals.

## Historical scope-separated assessment snapshot (not current candidate status)

Internal method quality, controlled customer delivery, public commercial product
maturity, and Multi-Agent runtime capability are different claims. Internal test
scores do not prove customer adoption, legal clearance, support operations, or
public-scale product maturity.

| Track | Historical conservative assessment |
|---|---|
| Engineering method | 90/100 — mature internal workflow method; exact-candidate independent sign-off remains separate |
| Controlled delivery | 80/100 — suitable for maintainer-supported pilots and controlled delivery |
| Public commercial product | 41/100 — not ready for public self-service release |
| Multi-Agent collaboration | 79/100 — strong local control plane; not a durable distributed runtime |

Historical 96.8/97.4 scores measured methodology architecture and gate
completeness. They remain historical changelog evidence only and are not current
commercial-product scores. The root skill intentionally carries no single
`pack_score` metadata value.

## 3.10.2 release (2026-08-17)

Scope-separated scores unchanged (engineering method 90 / controlled delivery 80 /
public commercial 41 / multi-agent 79). This release did not re-score; it added
two governance references from a five-perspective review (completeness /
efficiency / engineering / multi-agent / multi-language).

- P1-a: `skill-vs-reference-boundary.md` — governance rule for skill split vs
  reference layering (resolves the four-coexisting-depth-models inconsistency:
  Java 5+0, Python/Node 1+4, frontend 1+1, mobile 1+0).
- P1-b: `live-e2e-acceptance.md` — repeatable live fan-out acceptance recipe,
  plus a real 2-subagent verification (binary_search + quick_sort, disjoint file
  surfaces, parent re-run exit 0; subagents self-recovered through L1.5).
- Fixed `pack-support.yaml` `pack_version` drift (3.3.0 → 3.10.2), first flagged
  in the v3.6.0 harness-engineering review and never picked up by any audit.

Structural audit 9/9 + hardening 8/8 + guard 30/30 + integrity 5/5 + pytest 190 +
73 subtests + multi-agent 31+81 all pass.

## 3.10.1 release (2026-08-17)

Scope-separated scores unchanged (engineering method 90 / controlled delivery 80 /
public commercial 41 / multi-agent 79). This release did not re-score; it fixed
dangling cross-references, added a prose dangling-reference scan, completed the
multi-agent dispatch language entries, honestly downgraded the durable-failover
claim, and fixed create-hermes-project.sh to sync the delegation block.

- P1/P2/P3: dangling `hermes-agent-skill-authoring` refs fixed; dispatch-table
  language/platform entries completed; README language-coverage note added
- P4: internal-integrity-audit CHECK 2 prose dangling-reference scan (fail-closed probe)
- Multi-agent: wave dispatch documented; inert model/model_tier/priority fields removed
- durable-failover claim honestly downgraded (death-detection + recovery planning)
- create-hermes-project.sh syncs delegation block (SCRIPT_VERSION 3.10.1)

Structural audit 9/9 + hardening 8/8 + guard 30/30 all pass.

## 3.10.0 release (2026-08-15)

Scope-separated scores unchanged (engineering method 90 / controlled delivery 80 /
public commercial 41 / multi-agent 79). This release did not re-score; it performed
a token-efficiency tightening driven by a dedicated review.

- 42 descriptions trimmed (avg 191→72 chars, ≤89 max, frontmatter YAML all valid)
- 10 related_skills lists de-duplicated (claw-inspired-operator 35→5)
- 3 oversized skills slimmed via reference extraction (observability -27%,
  portable-dev-methodology -28%, task-planning -9%); 4 new on-demand references
- fast lane inlines self-verification (no separate final-verification load);
  dispatch table补全 portable-dev-methodology (fixes island/unreachable)

Structural audit 9/9 + hardening 8/8 + guard 30/30 + p0-closeout 11/11 all pass.

## 3.9.0 release (2026-08-15)

Scope-separated scores unchanged (engineering method 90 / controlled delivery 80 /
public commercial 41 / multi-agent 79). This release did not re-score; it fixed a
write-lock recovery path, slimmed 5 oversized skills, and deepened the Python +
Node/TS ecosystems.

- Fixed the stale lane_event (>6h) recovery chicken-and-egg: `tool-guard.py` now
  runs on Python 3.9 (`from __future__ import annotations`), and the real re-issue
  path (non-project workdir + `--cwd`) is documented in `claw-inspired-operator` +
  `troubleshooting-guide`.
- Slimmed 5 SKILL.md files that exceeded the 15KB threshold (autonomous-multi-agent
  23.1K→10.4K, frontend-standards 18.5K→10.5K, claw-inspired-operator 15.7K→10.7K,
  fast-path-execution 15.4K→7.4K, final-verification 15.2K→10.5K). All 53 skills
  now under 15KB (max 14.3K, avg 8.9K, huge: []).
- Fixed `commercial-hardening-audit.py` missing_support to strip markdown `#anchor`.
- Deepened Python ecosystem (4 references: pytest-advanced, type-system-mastery,
  packaging-release, asyncio-deep) and Node/TS ecosystem (4 references: testing-node,
  typescript-deep, build-deploy-publish, async-runtime).
- Verified: run-pack-audit.sh ALL CONTROLS PASS, guard-tests 30/30, p0-closeout
  11/11, pytest 190+73, multi-agent 31+81, portable test_suite --e2e PASS,
  sync-external-docs --check PASS, portable sync-counts no drift.

## 3.8.0 post-consolidation cleanup (2026-08-14, same cycle)

Motivated by an independent architecture review that flagged the multi-agent
layer as "名大于实" (design running ahead of verification) and a count-drift
problem. This cleanup retires over-designed scripts and repositions the skill
honestly.

- Removed 3 over-designed scripts with zero runtime consumers and zero (or
  now-removed) test coverage:
  - `org_graph.py` (569 lines) — generated an org-graph YAML no runtime read.
  - `model_tier_cost_calculator.py` (262 lines) — computed costs for a
    heterogeneous-staffing pipeline that never spawns agents.
  - `control_plane.py` (293 lines) — claimed "enforced at gate boundaries by
    gate-enforce.py" but its control-plane.yaml had no consumer; the claim was
    false (gate-enforce never read it).
  - Also removed `_self_review.py` (orphaned, had a SyntaxError on line 28,
    reported stale "pytest 93/93").
- Repositioned `autonomous-multi-agent` from "fully autonomous / Zero manual
  terminal switching / spawns parallel implementers" to honest "control-plane +
  single-level delegate_task dispatch (spawn depth 1)". Prerequisites lowered
  from ≥2 to ≥1 concurrent children.
- Added 42 regression tests (`test_auxiliary_scripts.py`) covering the 7
  previously-untested scripts: context_compactor, goal_evaluator, review_batcher,
  setup_watchdog, durable_coordinator, migrate_to_store, state_store.
- Functional Python tools 50 → 48; multi-agent scripts 22 → 19.
- Verified single-level live dispatch: delegate_task spawned a leaf worker that
  implemented + ran binary_search with 3/3 assertions passing in 9.6s
  (transcript: cache/delegation/live/deleg_2e34f37b/).

## 3.8.0 consolidation (2026-08-14)

- Removed 4 deprecated skills (engineering-fast-slow-router, ai-release-safety,
  git-revert-workflow, simplify-code); all functional references (dispatch
  tables, route contract, gate enforcer, related_skills, README inventory,
  training skill map) updated to the absorbing skills. Skill count 57 -> 53.
- Fixed 3 pack-local pytest failures (inspecting-hermes-desktop-dom inventory
  sync + skill count). Full suite now: 190 passed + 73 subtests.
- Collapsed pack-field-canon.md field enums to 2-3 core values with an explicit
  minimalism rule (complex states carried in prose, not enum expansion).
- Added a zero-ceremony ultra-small path to the fast lane (classify -> record
  lane_event -> edit -> validate -> self-verify).
- Track scores below are unchanged from the 3.2.3 snapshot; this consolidation
  did not re-score them.

## Historical verified P0 closeout snapshot

- Portable installer has schema-v1 ownership, installed checksums, transactional
  update/rollback, user-modification protection, and fail-closed unsafe-manifest
  handling.
- `create-hermes-project.sh` v3.2.1 performs manifest-owned full skill refresh,
  preserves profile-only custom skills, protects collisions and user changes,
  creates mode-600 `.env`, and restores exact fresh/update pre-run state on
  injected failure.
- Required CI and JSON paths propagate failures; lifecycle and smoke suites run
  the real paths rather than helper-only subsets.
- LICENSE, NOTICE, THIRD_PARTY_NOTICES, SECURITY, release notes, migration notes,
  and release-gate records exist in the maintained source and distributions.
- The deterministic Multi-Agent control-plane harness covers 154 checks (81
  comprehensive + 31 validation + 42 auxiliary-script regressions) and
  explicitly excludes live Agent spawning and durable Coordinator failover.
  Live dispatch is single-level (runtime delegation.max_spawn_depth=1); the
  control-plane scripts validate/orchestrate the loop but do not spawn agents.
- Main and portable source trees use local Git repositories, annotated local
  tags, tar archives, and SHA-256 records. These establish local artifact
  identity only.

## Verification procedure (not a current signed baseline)

This file is a checklist and historical assessment, not a self-signing PASS.
Scores above are conservative assessment snapshots and must not be accepted
without runtime evidence bound to the exact candidate fingerprint.

Re-run rather than trusting historical totals:

```bash
cd ~/ai_tools/portable-dev-pack
python3 scripts/test_suite.py --e2e --json
python3 scripts/sync-counts.py

cd ~/.hermes/skills/software-development
python3.11 scripts/p0-closeout-acceptance.py
./scripts/run-pack-audit.sh
python3.11 scripts/sync-external-docs.py --check
```

The pack-local runner executes structural/hardening, internal integrity,
reference self-test and full reference validation, template consistency, the
pack pytest suite, and BOTH multi-agent control-plane harnesses
(run_validation.py + comprehensive_suite.py) exactly once. Do not repeat those harnesses or the live-E2E freshness control after the runner. The adjacent
commands cover distinct P0 and maintained-external-document scopes. External sync checks counts/version only; require a separate present-tense prose/route/CLI sweep before acceptance.

A release-candidate PASS additionally requires clean Git trees, `HEAD` equal to
the annotated tag commit, archives rebuilt from that exact tag, SHA-256
verification, mirror equality, and independent review against the exact commit.

## Still blocking public commercial release

- No protected remote repository, hosted required-CI run, artifact signature,
  SBOM, or provenance/attestation has been demonstrated.
- No monitored product security/support channel or lifecycle/SLA/EOL commitment
  has been demonstrated.
- Real non-maintainer customer pilots must replace simulated or maintainer-only
  evidence.
- macOS/Linux, Python, shell, Hermes, and adapter compatibility claims need an
  executed and published matrix.
- Per-task model selection, durable Agent scheduling, automatic Coordinator
  failover, and cross-machine orchestration remain runtime roadmap items.
- Live delegation limits and optional API fields must be discovered from the
  active Hermes runtime rather than inferred from historical defaults.
- Unit economics, support cost, adoption, retention, and upgrade-success metrics
  are not yet available.

Local tags, archives, checksums, and passing internal tests do not waive these
public-release blockers.
