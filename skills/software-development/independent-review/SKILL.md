---
name: independent-review
description: Run delegate_task subagent code reviews for lean/full.
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, review, independent, subagent, evidence]
    related_skills: [claw-inspired-operator, dual-review, subagent-driven-development]
---

# Independent Review

## Role

Mandatory pre-gate for lean/full routes. Dispatches `delegate_task` subagents to produce ALL FOUR implementation evidence classes BEFORE dual-review. This is NOT optional — lean requires 1 independent reviewer, full requires 2 (cross-audit). The same agent that implemented the work CANNOT self-review.

**Route contract:**
- **lean:** 1 subagent, 1 dispatch → produces (a)(b)(c)(d) **plus** the acceptance and quality verdicts for the same packet → PASS → verification
- **full:** 2 subagents — reviewer 1 derives (a)(b)(c)(d); reviewer 2 audits reviewer 1's evidence (replays a command, hunts AC coverage gaps, checks for fabricated or unreproducible output) instead of re-deriving the same surface → PASS → `dual-review`. JSON `independent_distinct` keeps their identities distinct from each other and the implementer; either may issue separate acceptance/quality verdicts and review other approved boundaries. Each boundary retains exact two-independent/acceptance/quality cardinality and globally unique review IDs; approval authority and final verifier stay separate from implementer and all reviewers.
- **fast:** independent review SKIPPED (self-verification permitted)

Lean's single packet is the whole point of the lane: one delegate returning one report that the parent persists as the independent, acceptance and quality artifacts (same `reviewer_id`, distinct `review_id`s). Do not spawn three separate reviewers for a lean change. The reviewer identity must still differ from `plan.json.implementer_id`.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- Lean or full route implementation is complete
- Before entering `dual-review` — this gate MUST pass first
- NOT for fast-route tasks (skip independent/dual/final skills; inline self-verification only)

## Subagent Scope and Time Budget

Keep every delegated review packet small enough to finish predictably. One packet covers one coherent acceptance slice and, at most:

- **≤6 material acceptance criteria**
- **≤15 changed files** in one component or tightly coupled local surface
- **one narrow compile/syntax/lint/type-check command**
- **one focused runtime probe** plus at most 2 supporting inspection commands
- **240 seconds** of reviewer execution time (one narrow compile, one focused runtime probe)

If any limit is exceeded: split by acceptance slice, component, or risk surface before dispatch. For full routes, the two reviewers have a sequential data dependency: reviewer 1 first produces the (a)(b)(c)(d) report; only after that report exists does reviewer 2 audit its evidence (targeted replay of named commands, AC coverage gaps, fabricated or unreproducible output, and residual risks). Reviewer 2 reuses applicable reviewer 1 execution references instead of re-deriving the whole surface. Do not require simultaneous dispatch: that would require auditing evidence that does not yet exist. Each entry gets a distinct `primary_scope`; the machine gate rejects equal normalized primary scopes. Reviewer 2's scope is the **evidence audit** of reviewer 1, which is naturally distinct and roughly half the cost of a second full derivation.

**Timeout = NO VERDICT.** Retry once with narrowed packet. Second timeout → escalate for human verification; do not keep splitting/re-dispatching the same exhausted evidence gap. A genuinely different acceptance slice retains its own budget.

## Evidence Requirements (a)(b)(c)(d)

Every independent reviewer MUST produce ALL FOUR:

### (a) Grep — Static Code → AC Traceability
Read the original request/issue/confirmation and the accepted plan's complete `acceptance_criteria` (`id`, `text`, `source_ref`) before mapping criteria. Check omissions and changed meaning; separate assumptions from accepted intent. Nonregistry reviews cover the full accepted set; a registered boundary covers its accepted slice, and the root registry must still retain the complete accepted set. A reviewer-declared smaller set cannot certify completeness. Map every applicable acceptance criterion to concrete grep-able evidence with line numbers:
```text
AC1: "Users can export CSV" → src/export/csv.py:15 (export_csv function)
AC2: "Columns configurable"  → src/export/csv.py:42 (column_config param)
```

### (b) Compile — Code Passes Build

Compile applies only when the actual reviewed/undeclared changed surface needs a build. Ordinary and replacement docs-only reviews use the same exemption; a source change mislabeled docs is not exempt. Runtime evidence remains required.

```bash
python -m py_compile src/export/csv.py   # Python
npm run build                             # Node/TS
./gradlew compileJava                     # Java
```

### (c) Logic — Code Correctness Analysis
Read the code. Verify edge cases, error handling, state transitions, boundary conditions. Report gaps with line numbers.

### (d) Runtime — Behavioral Verification
Execute the changed code path with real or explicitly synthetic data and verify its observable business outcome. For changed state, permissions, persistence, or retry behavior, execute or reference one applicable existing test of the strongest counterexample to the affected invariant, even when the invariant crosses unchanged files. Retain command, observed outcome, revision and gaps. Critical journeys read back the terminal business state and retain one whole-journey AC/owner across review slices. A subagent self-report or locally written JSON alone is not platform attestation; parent replay plus candidate/content binding supplies checkable local evidence. Static coverage is not behavioral PASS; local behavior is not commercial delivery.

### Minimum Runtime Verification (EVERY task)

Each independent review subagent MUST include at minimum:

```bash
# 1. Execute the changed function with real or synthetic data
python -c "from src.export import csv; print(csv.export([{'id':1,'name':'test'}]))"

# 2. If API endpoint changed, curl it (or use httpx/requests in script)
curl -s -X POST http://localhost:8000/api/v1/export -d '{"format":"csv"}'

# 3. Run the specific test files for changed code (not the whole suite)
pytest tests/test_export.py -v --tb=short
```

### Evidence Acceptance

Reject missing/fabricated output, unresolved refs, nonzero commands, stale candidate, placeholders or incorrect scope/identity. Equal outputs or many passing tests are not by themselves proof of collusion/fabrication. Inspect command/input/candidate binding and parent replay instead.

Probe data may be real or synthetic — say so plainly ("ran with a synthetic fixture row"); that is honest evidence, not a placeholder. What the gate rejects is a claim with no execution reference, not the word `synthetic`.

For compile/runtime include `execution_refs.compile` and `.runtime` (or typed `evidence.<kind>.ref`) pointing to state-relative runner JSON: `command` argv list, integer `exit_code: 0`, actual `candidate_fingerprint`, `output_ref`, `output_sha256` matching stored command output bytes. Record substantive grep/logic summaries and actual raw compile/runtime output; examples are templates, never observed results. JSON contract: `workflow-shared-references/references/route-contracts.json`.

## Parent Spot-Check Replay (MANDATORY — anti-fabrication)

Subagent evidence is a SELF-REPORT, not a verified fact. After every independent review subagent returns its (a)(b)(c)(d) evidence, the PARENT agent MUST spot-check at least one claim by re-running it verbatim before accepting the verdict:

1. Pick ONE (d) runtime command (or one (b) compile command) from the subagent's evidence.
2. Re-run that exact command in the parent's own terminal.
3. If the exit code and the reported business-relevant figures agree (test counts, per-AC verdicts, computed values) → that evidence class is verified. Elapsed times, temporary paths, unordered-output ordering and other run-to-run noise are not evidence and must not be compared byte-for-byte.
4. If the exit code or those figures diverge, or the command cannot be reproduced → downgrade that evidence class to NO VERDICT and re-dispatch (or reject). Fabricated or unreproducible output remains a hard failure.

This spot-check remains a parent protocol obligation: the machine gate checks local record/content binding, not that every independent claim or R2→R1 replay actually occurred. 父代理仍须真实重放；当前机器校验摘要不证明独立命令已执行，不新增 replay 机制。 This is cheap (one command, not a full re-run) and converts "trusting the subagent" into "verifying the subagent." It closes the exact failure mode where a subagent produces plausible-looking fabricated stdout. This spot-check is part of the review gate — do not hand off to dual-review without recording it.

## Design Fidelity Check (full-route MANDATORY)

Before independent review on full-route implementations, cross-reference the approved design against actual implementation:

1. Locate design spec (`docs/design/*.md` or plan's `based_on`)
2. Enumerate every deliverable: files, components, endpoints, routes, UI elements
3. Verify each exists on disk, imports resolve, routes register, endpoints respond
4. Cross-check plan `done` field with `search_files`/`grep` — never self-report
5. Report gaps: any missing deliverable = `FAIL`. Block until resolved or design amended.

## Spec Fidelity Check (lean-route MANDATORY)

Lean routes use a lighter spec stub, which makes scope creep the primary risk. Before independent review on lean-route implementations, cross-reference the lean spec stub against actual implementation:

1. Locate the lean spec stub (objective + acceptance basis + explicit constraints).
2. Verify every acceptance item in the stub is covered by the implementation.
3. Verify the implementation did NOT silently exceed the stub's scope boundary (out-of-spec change = scope creep).
4. Report gaps: uncovered acceptance item OR out-of-spec change = `FAIL`. Block until resolved or the stub is updated and re-approved.

This is the lean analog of Design Fidelity — lighter (checks only the stub's few fields) but catches the #1 lean failure mode: quietly growing beyond the bounded spec.

## Candidate Fingerprint

Before dispatching reviewers, freeze the candidate. Use the SAME canonical fingerprint algorithm the gate enforcer checks at final-verification (a whole-tree hash over candidate files, excluding `.git`, caches, and the state dir):

```bash
python3 workflow-shared-references/scripts/gate_enforcer.py --fingerprint \
  --candidate-root <repo-root> --state-dir <repo-root>/.hermes/state
```

Store the returned hash verbatim as `candidate_fingerprint` in every review artifact. Do NOT hand-roll a fingerprint from `git rev-parse HEAD` + `git diff | shasum` — the gate enforcer's `actual_candidate_ok` check compares against the whole-tree hash, so a divergent algorithm makes every verdict `STALE`/rejected even when nothing changed.

Record the reviewed scope alongside it so later edits are graded, not blanket-invalidated:

```bash
python3 workflow-shared-references/scripts/gate_enforcer.py --fingerprint \
  --scope-files <every reviewed candidate-relative file> --candidate-root <repo-root>
```

Store the result as `scope_fingerprint` and list the same files in `covered_files`. A later edit inside those files → STALE → re-review that surface. An edit outside them (docs, an unrelated module, a test fixture) does **not** restage the review: re-run final verification only, which is where the whole-tree fingerprint is enforced. Both algorithms come from the same script — never hand-roll a hash.

## L1.5 Tool-Guard Check

```bash
python3 scripts/tool-guard.py status
```
No lane_event → route back to `claw-inspired-operator`.

## Output

```text
independent_review: PASS | FAIL | NO VERDICT
reviewer_mode: <lean-single-packet | full-derive + full-evidence-audit>
reviewer_count: <1|2>
evidence:
  grep:   <PASS|FAIL> — <line refs>
  compile: <PASS|FAIL>
  logic:   <PASS|FAIL> — <gaps>
  runtime: <PASS|FAIL> — <command + output>
per_ac_verdict: <AC id → met|not_met|unknown + one-line evidence pointer>
residual_risks: <1-3 concrete risks, or none>
acceptance_verdict: PASS | FAIL — <criteria mapped>
quality_verdict:    PASS | FAIL — <automated + manual>
design_fidelity: <PASS|FAIL|N/A>
covered_files: <reviewed scope; the gate stamps both fingerprints>
blocking_findings: <count — must be 0 to PASS>
nonblocking_followups: <count + one line>
next: <verification | fix + re-review>
```

Do not hand-copy hashes: after writing `covered_files`, run
`gate_enforcer.py --stamp-review .hermes/state/reviews/<id>.json`, which fills
`candidate_fingerprint` and `scope_fingerprint` from the current tree at review time.

For the machine gate, persist this as `.hermes/state/reviews/<id>.json`
following the exact JSON schema in
`dual-review/templates/review-packet-template.md` (Machine-enforced JSON schema
section): `review_type: "independent"`, `verdict: "PASS"`, `reviewer_id`,
`per_ac_verdict`, `residual_risks`, `covered_files`, substantive `evidence.{grep,logic,runtime}`
(plus `compile` only when a reviewed file, or an undeclared changed file, needs a build step; no placeholders), resolved execution refs for the evidence rows that apply, optional
`acceptance_criteria_count` ≤6 and `changed_files_count` ≤15, and — for `full`
route — a distinct `primary_scope` per independent reviewer. Hand-rolled
summaries without a valid review JSON do not clear `gate_enforcer.py`.

## Handoff

For three consecutive failures to obtain valid evidence for the same item, including the initial collection, stop automated collection and mark 待人工验证 / HUMAN VERIFICATION REQUIRED. This is not PASS: keep required gaps unknown/unsatisfied and block downstream acceptance. Budgets follow the item across tools, agents, gates and restarts; narrower timeout limits still apply. Persist real attempt/output refs, failure reasons and concrete human verification steps; record only actual human results. Follow `workflow-shared-references/references/shared-recovery-recipes.md` for early stops and bounded resume, preserving history. 连续三次无有效证明转人工，禁止换代理、换会话反复自证。

After PASS, hand `independent_evidence_refs` to `dual-review`:
- dual-review's Acceptance Review consumes refs (does NOT re-run the matrix)
- If independent review returns FAIL → fix → re-run independent review
- Do NOT enter dual-review until independent review PASSes

## Cross-Session Persistence

Independent review subagents write findings to `.hermes/state/reviews/<task_id>.json`. If the parent session is interrupted before dual-review consumes these findings:

1. On resume, `engineering-workflow-router` detects missing dual-review coverage
2. Check `.hermes/state/reviews/<task_id>.json` for existing independent review evidence
3. If present and canonical whole-tree fingerprint, scope, authority, execution refs and parent replay are all still current: reuse evidence
4. If fingerprint mismatch or evidence missing: resume the earliest unresolved gate with the same-item collection budget intact; re-dispatch only when that budget and the shared recovery resume rule permit it. Unchanged exhausted gaps remain pending human verification.

This prevents losing subagent work when sessions are interrupted between gates.

## Pitfalls

1. **Skipping (d) runtime verification.** grep+compile+logic pass while code returns wrong values.
2. **Timeout treated as PASS.** NO VERDICT. Retry with narrowed scope.
3. **Parallel reviewers on mutable worktree.** Freeze candidate fingerprint. Change during review = STALE.
4. **Self-review by implementing agent.** Same-model review shares blind spots. Always delegate_task.
5. **Batched reviews blurring evidence.** Each packet = one coherent acceptance slice.

## Do Not

- Enter dual-review before independent review passes
- Let the implementer self-review
- Skip (d) runtime verification
- Treat timeout as PASS
- Dispatch >15 files or >240s expected runtime per packet
- Fail a review on a non-blocking (style/coverage/wording) observation
- Re-run a scope that did not change; invalidate a review for drift outside its covered_files
