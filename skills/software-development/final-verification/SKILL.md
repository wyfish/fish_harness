---
name: final-verification
description: "Final gate: map accepted scope to evidence, truthful verdict."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, verification, completion]
    related_skills: [incident-response, e2e-testing, llm-evaluation, data-quality-review]
---

# Final Verification

## Role

Selected final completion gate for lean/full/hotfix/ai_release. Fast uses inline verification; exploratory/investigation/audit use registered closeout/report gates. Unique minimum levels and gate truth: `workflow-shared-references/references/route-contracts.json`.

This gate closes the candidate; it does not perform another implementation review. It consumes the current Independent, Acceptance, and Quality verdicts produced by `independent-review` and the `dual-review` gate, validates their cardinality, identity, freshness, candidate binding, and coverage, then evaluates the Green Contract and archive ordering. Final verification binds only delivery ACs, necessary regression, risks, accepted scope, and candidate evidence; it does not re-judge implementation preferences (naming, style, structure, and version governance belong to pack maintenance).

Lean/full plans MUST declare `implementer_id`, and final evidence MUST declare a non-empty, distinct `verifier_id`. On full, JSON `independent_distinct` allows the same two independent reviewers to issue separate acceptance/quality verdicts and cover other approved boundaries; it never merges per-boundary role cardinality or artifact IDs. The two independent identities still differ from each other and the implementer; approval authority and final verifier differ from implementer and all reviewers. Missing identity is a gate failure, not a legacy compatibility waiver. `primary_scope` is a stable nonempty, non-placeholder scope ID, not an evidence paragraph: short IDs are valid, while normalized duplicates remain invalid. Grep/logic/runtime evidence retains its substantive-content minimum. Other routes follow their registered identity contract.

**Verification mode by route:**
- **lean:** `verification_mode: "parent-script"` is allowed and is the default. The parent uses the native final owner below and retains its review spot-check; no extra direct Green/compliance run is required to recreate reports. `verifier_id` must differ from the implementer and reviewers.
- **full/hotfix/ai_release:** this gate MUST run via `delegate_task` — a separate subagent independent of the implementing agent (shared blind spots). The verification subagent MUST run the required scripts; hand-written verdicts that skip script execution are prohibited.

Fast normal L1/ultra L0 self-verifies inline and does not enter this skill.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `compact-output-policy.md`, `shared-fast-ultra-small-block.md`, `shared-do-not-rules.md`

Skill-local detail (load on demand): `references/frozen-candidate-protocol.md`, `references/green-contract-evaluation.md`, `references/archive-ledger-guide.md`, `references/l4-waiver-protocol.md`, `references/adversarial-and-special-acceptance.md`.

## Enter When

- completion is about to be claimed for `lean`, `full`, `hotfix` or `ai_release` work
- all route-required implementation and review work is done
- **For lean:** `parent-script` mode with the parent replaying the Green inputs (see Role).
- **For full/hotfix/ai_release:** executed via `delegate_task` (separate subagent) per the Route Contract.

## Verification Readiness

Confirm the shared dispatch-readiness minimum for verification entry: verified scope, acceptance basis, required review coverage, and evidence path are all known (or explicitly unavailable/gapped). Otherwise keep `NOT YET COMPLETE` and repair readiness first.

**Frozen candidate protocol:** zero-write review window over the reviewed scope, evidence isolation, review discipline (`PASS`/`FAIL`/`STALE`/`NO VERDICT`), literal acceptance clauses, parent-side identity recompute. Key rules: store all review output outside the candidate (pack self-audits use `~/.hermes/state/software-development/`); a change inside the reviewed `covered_files` is `STALE`; a change outside it is tolerated and re-bound here; cache dirs (`.git`, `__pycache__`, `.pytest_cache`, `dist`) never affect the fingerprint, but other build output does. Full detail: `references/frozen-candidate-protocol.md`.

## Verify

Confirm:
- delivered scope still matches the approved route, spec, and plan
- required review coverage exists (lean: one packet covering independent + acceptance + quality; full: two independent reviewers, the second auditing the first, plus acceptance + quality)
- required artifacts exist or are truthfully summarized; skipped/unavailable checks disclosed; residual risk stated truthfully
- feature/bugfix/behavior-change tasks followed TDD or carry an explicit waiver / not-applicable reason
- the complete accepted AC set and its original source references are recovered from the approved plan/request, not only a reviewer's self-declared matrix; assumptions remain separate. Verify the accepted `per_ac_verdict` from independent-review is complete and current — every recovered criterion mapped to evidence or explicitly marked unsatisfied/unknown — instead of re-mapping AC→evidence from scratch
- E2E/browser evidence exists when acceptance depends on an integrated user journey, real HTTP frontend/backend boundary, or deployed workflow; read back the business terminal state, retain the overall journey AC/owner across slices, and record user starting state, success recognition and error recovery
- changed state/permission/persistence/retry invariants have one decisive executed counterexample or an applicable existing execution reference, with observation/gap; select by affected invariant rather than only diff files
- static specification coverage, executed behavior and commercial/deployed delivery are separate claims; TODO/CRUD smoke or an internal score proves only its disclosed scope
- non-code tasks are verified with the right evidence type from the shared evidence taxonomy
- superseded/merged scopes do not borrow stale review coverage without explicit remapping
- post-review edits do not inherit prior PASS verdicts: edits inside a review's `covered_files`/`scope_fingerprint` force re-review of that surface, while drift outside it is graded by the whole-tree fingerprint here
- every accepted review is either whole-tree-current or scope-stable (the gate reports tolerated drift as a warning)
- candidate identity is checked against the review artifact (whole-tree fingerprint from `gate_enforcer.py --fingerprint`) immediately before any verdict-dependent side effect
- when two independent reviews must each provide named evidence classes (grep, compile, logic, runtime), verify all classes per reviewer — not aggregate coverage
- recovery attempts (if any) are disclosed with their ledger entries
- acceptance mapping cites the accepted matrix and current evidence references; do not re-run grep/compile/logic/runtime merely to recreate prior review work

**Binding economy.** A freeze is one canonical whole-tree fingerprint plus the route's declared scope. Do not construct a second truth out of per-file hash lists: verify (1) the fingerprint still equals the frozen value, and (2) nothing outside the reviewed scope changed, using `git status --porcelain` against the recorded baseline. Per-file hashes are optional evidence, never an additional gate.

**Environment adjudication.** The canonical pack audit owner is the [pack audit runner](../scripts/run-pack-audit.sh); it isolates a temporary directory under the runtime-allowed `TMPDIR` (default `$HOME/.hermes/cache/scratch`), disables Python bytecode and keeps pytest cache/basetemp outside the candidate/evidence tree. In this runtime explicitly use `/Users/yuwang/.hermes/cache/scratch`, not OS `/tmp`. Retain the actual interpreter, command/cwd and environment with raw output. Reproduce suspected environment causes in the current runner's allowed isolation before classifying them; neither an OS-temp prescription nor a changed temp root makes a failed business/security/data assertion non-blocking. Preserve historical failures and disclose differences; do not rewrite them.

**Replay context.** Actual final replay inherits a JSON `HERMES_FINAL_GREEN_REPLAY_ACTIVE` binding canonical absolute candidate root + state directory. Same candidate with the same/overlapping verification state is rejected at both gate and replay entry; disjoint fixtures remain usable, even when default candidate root is CWD. Nested independent replay restores its previous marker. Legacy `1`, malformed/missing/unknown keys or noncanonical paths fail closed. The environment is application-modifiable; this cooperative recursion guard is not a sandbox, platform identity or security guarantee.

**State directory convention.** Lane artifacts (`plan.json`, `tasks/`, `reviews/`, `verification.json`, `green/`) may live in any `--state-dir`. The authorization token is a per-project artifact, not a per-lane one: `tool-guard.py record` writes exactly one `lane_event.json` at `<candidate_root>/.hermes/state/`. `gate_enforcer.py` resolves it from that canonical location when the `--state-dir` has none of its own, so the same lane reproduces its aggregate verdict whether its artifacts sit in a global task directory or under the project state dir.

**Bound the rounds.** Allow one re-verification per distinct environmental cause, subject to the shared same-item budget: three consecutive failures to obtain valid evidence (including the initial attempt) stop automated collection and require 待人工验证 / HUMAN VERIFICATION REQUIRED. Count across tools, agents, gates and restarts; renaming causes cannot restart it. This is not PASS or completion: retain required gaps as `NOT YET COMPLETE`, disclose attempt/output refs, reasons and concrete human checks. Record a human result only after actual verification and only within existing evidence requirements. Use `workflow-shared-references/references/shared-recovery-recipes.md` for earlier stops and resume after a real relevant change or explicit human instruction; retain history. A blocker must name the delivery AC or a concrete safety/data constraint plus the evidence gap; otherwise it is a follow-up. Never loop verifier rounds to re-derive the same evidence. 同一证据连续三次无效即转人工并注明，不循环证明提供不了的依据。

Fast ultra L0 remains outside this gate. Use compact verification when scope is stable, coverage fresh, criteria small and explicit, and no stale lineage/remap/skipped-check/recovery would be hidden.

## Green Contract

Before a COMPLETE verdict, evaluate the work against its required green level — a hierarchical evidence threshold beyond simple AC mapping.

**Native final owner:** use existing `gate_enforcer.py --route <route> --candidate-root <root> --state-dir <state> --outputs <same-state> --verifier-id <actual-verifier> --json`. It executes the required Green validator and gates once, then emits verification, gate-results and gate-compliance from that same result. Do not separately invoke Green, exit-validator or compliance just to recreate those reports. 终验只调用既有原生 owner 一次产三报告；不再背靠背调用包装器。Independent archive/CI calls still recheck current evidence; disk PASS/cache never authorizes skipping them. Direct `scripts/green_contract_validator.py` remains available for diagnosis. UNSATISFIED keeps `NOT YET COMPLETE`. Supply state-relative evidence via `verification.json.green_contract_inputs`; the native owner invokes the validator. For direct diagnostic use only, validator CLI accepts `--candidate-root`, `--state-dir`, `--lane-id`, `--test-output <structured-json>` and relevant `--workspace-evidence`, `--baseline`/`--regression` (L3+), `--base-branch` and `--recovery-ledger` (L4). `--xml` supplies supplementary counts, not runner provenance or sufficient historical identity. `--tool-guard` requires the script path. Structured runner evidence binds actual argv/cwd, whole-candidate fingerprint, current dependencies, retained output and machine test identities. Package/cross-check cwd may be a declared safe subdirectory inside the candidate; reject escape, symlink and excluded state/archive/cache/build paths. The accepted full workspace command still discovers from the candidate root. All on-disk caches, including schema-2 content/candidate/command/workspace/environment keys, are advisory hints only and never authorize skipping replay. Every workspace report is reread and actually replayed on every invocation; only already-executed results within that invocation may be reused. Legacy caches cannot grant acceptance. No new secret, signing key or identity authentication is introduced by this cache boundary. Output includes `fix_suggestions`. Execution/caching behavior and the non-English test-runner signature limitation: `references/green-contract-evaluation.md`.

**Card construction (implemented inputs, not a report-count shortcut).** `--test-output` runner JSON carries `command` argv, safe absolute `cwd`, `exit_code: 0`, captured `output`, current `candidate_fingerprint`, `fingerprint_version`, `dependency_context`, and machine test IDs/outcomes/sources. Preserve raw bytes and their own digest; replay compares native machine test identities/results/sources/counts, not exact stdout. Legacy `output_normalization: "runner-elapsed-v1"` metadata does not relax machine-result validation. L3 baseline/current records also retain distinct `execution_id`, timezone-bearing `started_at`/`completed_at`, `output_ref` and raw-byte `output_sha256`. Baseline completion must precede every current/workspace execution; same path/ID or a copied current record fails. Genuine retained legacy execution companions may supply historical identity without rewriting history.

L2's `package_scope` and L3's `workspace_evidence`/`cross_package_checks` come from accepted `plan.verification_scope`, not evidence self-report: packages declare `id`, full supported runner `command`, safe `cwd`, cwd-relative `test_root`; workspace declares full root-discovery `command`/`cwd`; cross checks declare `id`, accepted `ac_ids`, supported `command` and optional safe `cwd`. Actual reports must match command/cwd and cover independently collected passing identities. Pytest directory discovery or unittest `discover` with default `test*.py` is full scope; selected modules/nodeids/filters are not. At least one workspace report is needed, plus actual reports for any differently configured required cross commands; two repeated subsets cannot manufacture L3. Identical primary/workspace runner inputs execute once within one evaluation while every retained report is independently validated. Each separate evaluate/final/archive invocation replays afresh. Historical regression retains every required prior test/business ID, including failed counterexamples, and requires them all to pass now; deletion of an old failure cannot earn Green. Original failures/dependency differences remain disclosed, not rewritten or re-signed as current. `verification.json` then carries `status` COMPLETE, `verdict` SATISFIED, `observed_level` equal to or above the route level, `required_level`, `candidate_fingerprint`, `lane_id`, `verifier_id` (must differ from `implementer_id`), `dependency_context`, and `green_contract_inputs` — whose only accepted keys are `test_output_path`, `workspace_evidence`, `regression_baseline`, `base_branch`, `recovery_ledger_path`, `locale`, `xml_path`, `tool_guard_path`, `regression_check`, `required`, `fast_lane`, `candidate_root`, `state_dir`, `lane_id`. The baseline key is `regression_baseline`, not `baseline`; an unknown key fails the whole check with "Unknown final Green inputs". Keep generated artifacts and pytest `--basetemp` in runtime-allowed scratch outside the candidate and evidence directories, not an in-pack state/temp path.

### Green Levels

| Level | Name | Required For | Evidence Required |
|-------|------|-------------|-------------------|
| L0 | `targeted` | Ultra-small fast | One narrow local validation covering the change |
| L1 | `targeted_tests` | Normal fast (inline only) | Specific test(s) covering the changed behavior |
| L2 | `package` | Standard lean | All tests in affected package/module pass |
| L3 | `workspace` | Full; multi-package/architecture evidence | Full workspace tests; regression vs baseline; cross-package integration |
| L4 | `merge_ready` | Production release, deploy of an incident fix, security, compliance, customer-facing | L3 + base branch fresh, recovery context recorded, known flakes blocked |

**Requirements:** actual locally replayable evidence, not platform-authenticated identity; real reproducible test provenance (not "ran manually"); L3+ regression check vs baseline; L4 base-branch freshness, recovery ledger in evidence, known flakes disclosed/quarantined. Evaluation block + verdict rule: `references/green-contract-evaluation.md`.

## Archive Step

After the independent verifier has persisted the lawful exit verdict, the controller performs the separate archive transition to preserve change context. Do not archive inside the verification subagent's closure-only phase. Custom disclosed-limitation statuses are archive-eligible only when the acceptance basis permits them, all code compatibility/security ACs pass, the green contract is SATISFIED, and the limitation is outside the claimed boundary (not release sign-off).

Before archiving: confirm the candidate's whole-tree fingerprint (via `gate_enforcer.py --fingerprint`) still equals the value already bound in `verification.json` (final verification froze the candidate) — this detects any drift between verification and archive, it does not re-do verification; abort on drift, validator failure, or blocking P0/P1; preserve the pre-archive fingerprint as candidate identity. After: verify the returned path exists; do not misclassify archive-ledger writes as candidate drift.

```bash
python3 workflow-shared-references/scripts/archive_ledger.py record \
  --change-id <change-name> \
  --route <fast|exploratory|investigation|lean|full|hotfix|ai_release|audit> \
  --candidate-root <absolute-candidate-root> \
  --evidence <absolute-state-dir> \
  --archive <absolute-candidate-root>/.hermes/archive
```

Archive requires nonempty evidence plus actual gate and Green replay. `verification.json` binds COMPLETE/SATISFIED/candidate_fingerprint/lane_id and `green_contract_inputs` with state-relative test_output_path, workspace_evidence, regression_baseline and applicable recovery_ledger_path/base_branch. Required level comes from route canon, not a lower self-declared level. Receipt binds candidate/lane/evidence digests with atomic publication; it is integrity metadata, not authenticated identity. Legacy archives remain list/show-readable but cannot authorize watchdog until explicitly revalidated. For watchdog-authorizing receipts use the canonical project `.hermes/archive/<entry>` directory; canonical fingerprint excludes only this registered workflow archive. Arbitrary external archives remain records and do not authorize the project's watchdog. Read back the exact published target before claiming publication succeeded. A valid receipt alone does not prove watchdog authorization: external state must retain the already-validated canonical `lane_event.json`; this archive copies its evidence directory, not an omitted fallback token. 归档 receipt 不等于 watchdog 授权；外置证据须保留已验证的原授权记录，不重新签发或刷新历史。

Record contents, `list`/`show` commands: `references/archive-ledger-guide.md`. Skip archive only for ultra-small fast-path (L0) single-trivial-change evidence.

### Level Selection

- Fast normal → inline L1; eligible ultra → inline L0 (no final-verification skill)
- Lean, non-critical → L2
- **Full → minimum L3.** Native route verification uses the registered level; an `observed_level: L4` label cannot upgrade an actual L3 result. Production release additionally needs its applicable release checks; FULL exit alone does not enforce or prove deployment/L4. FULL 开发出口不等于生产 L4，不新增发布门禁或处理机制。
- Release, security, compliance, customer-facing → L4
- Hotfix: the fix closes at L2; the **deploy** carries L4 (`deploy_verification_level`). Either verify production at L4 before deploy, or set `deployment.l4_deferred: true` and let the tracked 24h regression obligation carry the L4 bar — an incident must not wait on a full workspace run to stop the bleeding.

### L4 GO-WITH-CONDITIONS (Waiver)

When L4 is UNSATISFIED but the release must proceed, use documented risk acceptance (not a PASS): unsatisfied requirement documented, residual risk bounded, named accountable owner, remediation ≤7 days → `COMPLETE-WITH-CONDITIONS` (expired waiver reverts to `NOT YET COMPLETE`). Never waive: security review gaps, data integrity risks, customer data exposure, missing test provenance on auth/payment/data-mutating paths. Full packet: `references/l4-waiver-protocol.md`.

## Persistence Rule

Apply the artifact persistence canon before issuing a verdict. Missing/stale/conflicted/superseded/lineage-invalid/broken artifacts → keep `NOT YET COMPLETE` until repaired.

## Output

Shared base outcome schema + final-verification delta (acceptance-to-evidence mapping, review-coverage truth, verdict, residual risk). Commercial/audit-facing work: `templates/evidence-matrix-template.md`. P0 release-integrity acceptance (installer lifecycle, CI gates, JSON exit semantics, deterministic harnesses): `references/p0-release-integrity-acceptance.md`. Short read-only portable/generator acceptance: `references/short-readonly-portable-generator-acceptance.md`. Adversarial/special acceptance (malformed evidence, generator maturity, public-release docs, dirty-candidate finalization): `references/adversarial-and-special-acceptance.md`.

## Pitfalls

1. **Counting a passing test suite as complete verification.** Tests check the code you wrote; verification checks whether you wrote the right thing.
2. **Accepting "I tested it manually" as evidence.** Manual testing isn't reproducible/auditable. Every AC needs concrete evidence: test output, screenshot, log, command output, or documented observation.
3. **Hiding skipped/unavailable checks.** A truthful `NOT YET COMPLETE` with a known gap beats a dishonest `COMPLETE`.
4. **Verifying only code tasks.** Runbook execution, deploy rehearsal, screenshots, and operational confirmation are real ACs. Match evidence type to criterion type.
5. **Letting an old review count as current.** A reviewed revision ≠ current revision inside the reviewed scope means the review is stale. Check the scope, not just existence — and do not re-run reviews for drift outside it.
6. **Non-English provenance false-negative ≠ hand-wave the gate.** The validator's test-runner signatures are English-oriented; extend it or use a structured adapter — never convert manual inspection into a fabricated machine PASS.
7. **Re-verifying only to satisfy ceremony.** If the scope is unchanged and the Green replay passes, the gate is satisfied; do not re-run the same suites or re-derive prior evidence to look thorough.

## Do Not

- claim COMPLETE without mapping every acceptance criterion to concrete evidence
- treat a green test suite as sufficient final-verification evidence by itself
- reuse stale review coverage after post-review edits
- hide skipped, unavailable, or failed checks in a completion verdict
- verify only code tasks while ignoring required docs, runbook, deploy, screenshot, or operational evidence
