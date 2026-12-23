---
name: dual-review
description: "Mandatory task-level review gate after independent review passes."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, review, gate]
    related_skills: [independent-review, final-verification, security-review]
---

# Dual Review

## Role

This is the mandatory task-level review gate. A task or lawful review batch is not complete until this gate passes.

**For lean/full routes:** the review packet from `independent-review` MUST PASS before this gate passes. `independent-review` produces (a) grep, (b) compile, (c) logic, and (d) runtime evidence via `delegate_task` subagents. This gate consumes that evidence — it does NOT re-run the four-part matrix.

**Lean runs one packet.** One reviewer dispatch carries the independent evidence plus the acceptance and quality verdicts; the reviewer identity must differ from the implementer, and the roles may share one reviewer. Full keeps two independent reviewer identities distinct from each other and the implementer; either may also issue the separate acceptance and quality verdicts, and the same reviewers may cover other approved boundaries. Its second reviewer audits the first reviewer's evidence instead of re-deriving the same surface.

All automated code quality review runs through the quality review step here.

## Findings Are Graded, Not Binary

Only a blocking finding can fail this gate. Grade every finding before writing a verdict:

| Class | Examples | Effect |
|---|---|---|
| blocking | acceptance criterion unsatisfied, defect on a high-risk surface (auth/payment/data/security), data loss or corruption, behaviour change outside approved scope; must name a business AC or a specific security/data constraint and provide evidence proving the gap | FAIL, fix, then re-review the changed surface |
| non-blocking | style, readability, naming, duplication, maintainability suggestion, coverage improvement, documentation wording | record as follow-up in the same verdict; never stages the candidate, never blocks |

Record both counts in the review artifact (`blocking_findings`, `nonblocking_findings`). A PASS with `blocking_findings: 0` and non-blocking follow-ups is a complete review — do not iterate on prose, formatting, or optional improvements while a business criterion is already satisfied. Machine canon: `workflow-shared-references/references/route-contracts.json` → `review_finding_policy`.
Implementation-preference opinions that cite neither an AC nor a specific security/data constraint, or lack gap evidence, are non-blocking by definition; authorization, evidence authenticity, and reviewer identity independence remain independent process blockers and are not downgraded by this rule.

**Full-route verdicts.** Two independent reviewers stay mandatory, with distinct identities and distinct primary scopes. Preserve separate acceptance and quality verdicts under JSON `independent_distinct`: either independent reviewer may issue them and cover other approved boundaries without inventing role identities. Each boundary still requires exactly two independent, one acceptance and one quality artifact; review IDs remain globally unique, approval authority and final verifier remain separate from implementer and reviewers.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- `independent-review` has PASSed on lean/full, or the selected hotfix/audit capability explicitly enters here; fast never enters this gate
- bounded task implementation is done, or a lawful review batch boundary has been reached
- independent review evidence is ready for consumption

## Review Readiness

Before acceptance or quality review, confirm:
- authority basis for the reviewed scope is known
- reviewed boundary and revision are known
- `independent_evidence_refs` are current (lean/full); other registered routes follow their specific evidence contract
- the reviewed `covered_files` are unchanged since independent review (a whole-tree change outside that scope does not require re-review)

**Route boundary:** Fast does not load this skill; it self-verifies inline (normal L1 / ultra L0). Lean/full use independent evidence before this gate; hotfix retains acceptance+quality without adding an independent-review requirement. Audit may use review as a read-only capability, not an implementation exit gate. AI composite review is phase-embedded, not an extra gate load. Cardinality/roles: `workflow-shared-references/references/route-contracts.json`.

**Specialty review loading:** When the changed surface touches security-sensitive paths (auth, payment, PII), also load `security-review`. When it touches database schemas, also load `database-migration`. When it touches user journeys or HTTP boundaries, also load `e2e-testing`. When it touches API contracts, also load `contract-testing`. These supplement dual-review, not replace it.

## Review Order

### 1. Acceptance Review

- did the task satisfy the approved objective and acceptance criteria, checked against the original source rather than only the implementer's translation? Keep assumptions explicit.
- on lean/full, obtain the complete accepted AC set from `plan.acceptance_criteria` with recoverable sources and independent approval; registered slices must aggregate to that full set. Other routes retain their own registered acceptance contract, not a new hotfix AC gate.
- build an acceptance matrix citing current `independent_evidence_refs` for each material criterion
- run only gap/conflict checks: missing evidence, contradictory evidence, newly discovered high-risk boundaries
- report explicit per-criterion PASS/FAIL with concrete source/test line numbers
- any uncovered or contradicted acceptance invariant prevents an overall PASS

If acceptance fails on a **blocking** finding, stop there. Do not proceed to quality review. Non-blocking observations never stop the gate; carry them into the verdict as follow-ups.

Probe selection is risk-triggered, not exhaustive: for state/permission/persistence/retry changes choose one strongest counterexample by the affected invariant, not just diff filenames, and reuse an applicable executed test when sufficient. Retain the observation or explicit gap. A critical journey needs terminal-state readback plus its overall AC/owner; user-facing observations name starting state, success recognition and error recovery. Load `references/general-acceptance-probes.md` and run only applicable rows (at most five). A probe that maps to no acceptance criterion and no declared high-risk surface may not fail the gate. Generator/installer-specific probes stay in `references/acceptance-boundary-probes.md`.

### 2. Quality Review (Automated + Manual)

**2a. Automated Checks**

```bash
bash dual-review/scripts/run-automated-checks.sh --files "<changed files>" --json
```

Run once for the declared files; JSON stays on stdout and tool diagnostics on stderr — retain both. 文件可用逗号或空白分隔（不支持含空白/逗号的路径）；只运行一次，保留 stdout JSON 与 stderr 原始诊断。Focused checks use ruff, mypy/pyright, rg and syntax checks; full-root secret scans may use gitleaks. Dependency audit remains environment-wide, not a per-file guarantee. Missing tools are `NOT_RUN`, not verified PASS; rg execution errors fail. If unavailable, run applicable checks manually and disclose gaps.

**2b. Manual Review Surface**
Do NOT re-read the code from scratch on lean/full routes. Independent Review's (c) logic evidence already covers correctness (edge cases, error handling, state transitions, boundary conditions). Consume that (c) output and add only the incremental axes independent review does not cover: simplicity (clearer/smaller way?), coupling (hidden dependencies?), consistency (project conventions?), risk (security/maintainability concerns after acceptance?). For a registered non-independent route/capability, walk its scoped code directly across all four axes.

**2c. Quality Verdict**
Combine automated and manual findings into explicit PASS or FAIL.

## Verdict Rule

Both acceptance and quality reviews must produce explicit PASS/FAIL outcomes. No vague "looks good" substitute.

**PASS requires zero blocking findings and a business verdict per criterion.** The independent
review carries `per_ac_verdict` (every material criterion marked met, with a pointer) and
`residual_risks` (what could still break, or an explicit none). A criterion marked `not_met` or
`unknown` cannot pass, so acceptance cannot be waved through by a summary sentence.

**PASS requires zero blocking findings.** Non-blocking findings are listed as follow-ups and do not block. Never convert a non-blocking style/coverage/wording observation into FAIL: that restages the candidate and the whole review chain for no business gain.

Persist each review as `.hermes/state/reviews/<id>.json` using the
machine-enforced schema in `templates/review-packet-template.md`
(Machine-enforced JSON schema section). Lean/full gates consume exactly one
active acceptance review and one active quality review; `gate_enforcer.py`
rejects prose-only verdicts and rejects a PASS with `blocking_findings > 0`.

**Compact review mode** (registered review boundary ≤15 changed files, no new deps; not the fast lane): map each criterion to evidence with one line; run lint + syntax only; single PASS/FAIL with brief citation.

Review coverage applies only to the reviewed scope and reviewed revision. Post-review edits inside the reviewed files → verdict is stale → re-review that surface. Edits outside the reviewed `covered_files` do not restage it: whole-tree drift is tolerated and reported as a gate warning, while the final gate still validates the whole-tree fingerprint (the route contract's scope-scoped staleness policy).

## Review Batch Rule

Batching allowed only for microtasks inside one bounded change set. One batched acceptance + one batched quality review when: microtasks share one acceptance basis, change set is coherent, evidence attributable at batch boundary, verdict truthful on resume and final verification. Preserve: `reviewed_batch_id`, included microtasks, reviewed scope/revision, both verdicts, next.

Do not batch when independent pass/fail truth would be lost. Split when exceeds independent-review subagent limits.

## Output

```text
dual_review: PASS | FAIL
acceptance: PASS | FAIL — <criteria mapped>
quality:    PASS | FAIL — automated + manual
blocking_findings: <n>   (must be 0 for PASS)
nonblocking_followups: <n> — <one-line list>
reviewed_scope: <covered files | boundary>
stale_after_edit: <yes|no — in-scope edits only>
next: <final-verification | fix + re-review>
```

## Parallel Cleanup Mode

Use when user explicitly requests code cleanup ("simplify my changes", "clean up"). Dispatches three focused subagent reviewers in parallel — reuse, quality, efficiency — against the same diff.

### Phase 1 — Capture diff
```bash
git diff                    # default
git diff --staged           # staged only
git diff HEAD~1             # last commit
```

### Phase 2 — Launch three reviewers via delegate_task batch
- **Reuse:** find duplicated functionality; point to existing utilities with file:line
- **Quality:** redundant state, parameter sprawl, leaky abstractions, stringly-typed code
- **Efficiency:** redundant computation, N+1 patterns, missed concurrency, hot-path bloat

Give every reviewer the complete diff + absolute repo path. Require file:line evidence.

### Phase 3 — Aggregate and apply
1. Merge + dedupe findings. 2. Discard false positives. 3. Resolve conflicts: correctness > reuse > micro-perf. 4. Apply surviving fixes. 5. Run targeted tests — revert if broken. 6. Summarize.

**Do NOT auto-run.** Costs 3 subagents' tokens. Invoke only on explicit user request.

## Pitfalls

1. **Running quality before acceptance.** If code doesn't satisfy AC, quality answer is irrelevant. Acceptance first.
2. **Treating test pass as acceptance.** Tests verify behavior; acceptance verifies it's the RIGHT behavior.
3. **PASS verdict surviving in-scope edits.** Code in `covered_files` changed after review → verdict stale → re-review that surface.
4. **Fuzzy "looks good" instead of PASS/FAIL.** Every review produces explicit verdict with evidence.
5. **Batching tasks with independent AC.** If task A could PASS while B should FAIL, don't batch.
6. **Automated checks substituting for manual review.** Lint/test pass ≠ code is correct, simple, well-designed.
7. **Preserving verdict after in-scope code changes.** Any edit inside the reviewed scope → stale → rerun review.
8. **Failing the gate on a non-blocking finding.** Style, naming, duplication, coverage suggestions and prose wording are follow-ups; failing on them buys re-review cycles instead of business value.
9. **Running the whole probe catalogue.** Unconditional 37-point sweeps bury the acceptance mapping; run only triggered probes (≤5) and only triggered probes may fail.

> **Extended pitfall set:** `../references/extended-pitfalls.md#dual-review`

## Do Not

- treat fuzzy approval as review completion
- let automated checks substitute for manual review judgment
- collapse this gate into workflow completion without explicit verdicts
- enter dual-review before independent-review passes on lean/full routes
