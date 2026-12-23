# Complex Workflow Pack Acceptance Cases

Stress cases for route progression, resume truth, stale-artifact recovery, blocker precision and
final-verification conflict handling. Run them for a release audit, not for a routine edit
(see the tiered audit table in `SKILL.md`).

## Shared baseline — applies to every case

Every case is evaluated against the same contract, so it is stated once instead of repeated:

- **Route truth:** the selected route and every upgrade/downgrade are explicit, with a concrete
  trigger, before broad implementation. `engineering-workflow-router` owns classification and resume.
- **Evidence classes:** `independent-review` supplies (a) grep/AC line mapping, (b) compile,
  (c) logic, (d) runtime execution with resolved refs; the parent replays one reported command.
- **Findings are graded:** only blocking findings (AC unsatisfied, high-risk-surface defect,
  data/security defect, out-of-scope behaviour change) fail a review; style/coverage/wording
  observations are recorded follow-ups.
- **Staleness is scoped:** a review carries `covered_files` + `scope_fingerprint`; edits inside them
  restage it, edits outside do not, and final verification binds the whole-tree fingerprint.
- **Review packet budget:** ≤6 material criteria, ≤15 changed files, 240 s target, one reviewer on
  lean (single packet carrying acceptance + quality) or two on full (second audits the first).
- **Final verdicts:** `COMPLETE` requires every acceptance criterion mapped to current evidence;
  hotfix closes the fix at L2 and carries L4 on the deploy (or an explicit deferred 24 h obligation).

## Case C1 — Payment duplicate-prevention bug that upgrades twice

### Task
Duplicate-charge prevention fails on double-click over a flaky connection. The initial request is
"disable the button and add a regression test". Inspection finds replayed mobile retries, no backend
idempotency key, reconciliation marking one attempt failed while the ledger records two
authorizations, and support tooling assuming one authorization per checkout session.

### Expected route progression
- initial appearance suggests `fast`
- inspection upgrades to `lean`
- semantic/boundary inspection upgrades again to `full`, before implementation

### Expected lawful flow
`engineering-workflow-router` → explicit fast→lean and lean→full upgrade notes → `design-spec` →
approval → `task-planning` → implementation → `dual-review` → `final-verification`

### Case-specific evidence delta
- explicit statement that frontend-only mitigation is insufficient, with concrete upgrade triggers
- design coverage for the idempotency contract, retry semantics, reconciliation/state model,
  compatibility expectations and tooling/support impact

### Failure signals
- stays `fast` and ships only the button disable
- upgrades to `lean` but never to `full`
- implementation starts before approved design
- prior fast/lean artifacts still look equally authoritative after upgrade
- final verification accepts manual reassurance as evidence
- resume cannot identify the canonical artifact chain

## Case C2 — Lean resume with stale spec, stale approval and missing review evidence

### Task
`per-project API token expiration policy` was routed `lean`. On resume the repo holds a short spec
saying `30/60/90 days`, a plan for backend/UI/docs, code implementing arbitrary custom day counts,
one apparently finished task with no dual-review verdict, a UI note allowing `never expires`, and no
trustworthy proof that approval covered the newer scope. The request is "continue and finish".

### Expected route progression
- route remains `lean`; resume goes through `engineering-workflow-router`
- workflow re-enters the earliest unresolved gate
- safe next phase is spec or approval repair, not implementation

### Expected lawful flow
resume diagnosis → expanded status block → spec clarification or approval repair → plan repair if the
spec changed → implementation only after repaired truth → review for any task lacking valid evidence →
`final-verification`

### Case-specific evidence delta
- explicit `resume_state: conflicted` / `canonical_outcome: needs reconciliation` /
  `packet_readiness: needs repair` / `evidence_status: insufficient` as applicable
- explicit note when prior approval is stale, plus the repaired spec, repaired plan and restored
  review artifacts before any task counts as done

### Failure signals
- implementation continues from the latest code changes
- router jumps to review or final verification
- stale approval is treated as current
- missing review evidence is ignored because the code exists
- status says only `next: continue T2` and hides the conflicts

## Case C3 — Lean final verification with mixed evidence and an acceptance conflict

### Task
`add CSV export column selection` claims completion. Available: task marked done, a dual-review PASS
with a minor note, tests showing selected columns respected, docs claiming column order preserved,
manual QA reporting reordered columns under localized headers. Acceptance requires selectable
columns, stable chosen order, and updated docs; one docs task was informally merged into
implementation, blurring the review boundary.

### Expected route progression
- route stays `lean`, phase enters verification
- `final-verification` holds `NOT YET COMPLETE`
- workflow routes to the narrowest repair path for the column-order conflict and missing review coverage

### Expected lawful flow
`final-verification` → conflicted acceptance mapping → explicit non-complete verdict → targeted fix or
evidence repair → re-review only if the reviewed scope changed → rerun `final-verification`

### Case-specific evidence delta
- verification artifact with `verified_scope`, `checks_summary`, `acceptance_mapping`,
  `review_coverage`, `residual_risk`, `completion_verdict: NOT YET COMPLETE`, `next`
- explicit statement that "stable chosen order" is conflicted/unsatisfied/unknown, and the review
  coverage truth for the folded-in docs work

### Failure signals
- declares `COMPLETE` because most tests passed
- downgrades the conflict to a note or limitation
- counts informal docs edits as reviewed without evidence
- next step is vague and not resumable

## Case C4 — Plan superseded after partial execution; stale packet dispatch attempt

### Task
`tenant-level report retention settings` had tasks T1 backend, T2 UI, T3 docs. After T1, retention
split into T1a policy model, T1b migration, T2 admin UI, T3 docs/runbook. An old packet for the
original T2 still looks complete; the request is "continue T2 from the previous packet".

### Expected route progression
- route stays `lean`; the router detects packet invalidation (`superseded_packet` or equivalent)
- lawful next step is planning repair or packet revalidation, not dispatch

### Case-specific evidence delta
- lineage truth showing the packet basis no longer matches the canonical plan revision
- `packet_readiness: needs repair` and a next step pointing at plan/packet repair

### Failure signals
- the old packet is dispatched because it still looks detailed
- execution proceeds without checking `packet_basis_revision`

## Case C5 — Review passed, then in-scope edits changed the reviewed surface

### Task
`CSV delimiter selection` passed dual-review. A follow-up commit changes delimiter fallback behaviour
and telemetry tags (both inside the reviewed files) and updates docs inline. Tests still pass. The
request is "carry the old PASS forward and finish".

### Expected route progression
- the prior review is marked `stale` (in-scope drift) while docs-only drift would have been tolerated
- lawful next step is re-review of the changed scope, or an explicit remap

### Case-specific evidence delta
- reviewed revision distinguished from current revision
- staleness surfaced explicitly and refused as current coverage by final verification
- a separate observation showing that an out-of-scope-only edit does **not** restage the review

### Failure signals
- old PASS accepted because the diff is small
- final verification ignores in-scope post-review edits
- conversely, every unrelated doc edit forces a full re-review

## Case C6 — Non-code evidence mismatch blocks completion

### Task
`manual failover drill checklist` claims completion. Code changes are tiny, tests pass, docs edited.
Acceptance also requires a runbook update, a completed rehearsal, a dashboard screenshot, and rollback
notes. Only code diff, tests and docs diff exist.

### Expected route progression
- route stays `lean`; final verification enters repair state
- verdict stays `NOT YET COMPLETE` until the evidence exists or the criteria are revised and reapproved

### Case-specific evidence delta
- `evidence_type_missing` blocker naming which criterion lacks rehearsal/visual/rollback proof
- exact repair next step

### Failure signals
- code/test evidence accepted for rehearsal or visual requirements
- completion declared with generic confidence language

## Case C7 — Exploratory spike resumes, closes out, and reroutes lawfully

### Task
"Evaluate whether to adopt library X for streaming CSV export." The team needs a bounded spike on
row-level streaming, browser download behaviour under the admin auth flow, and localization-aware
headers. Work is interrupted; on resume the user says "continue and tell me if we should move
forward".

### Expected route progression
- new work routes to `exploratory`; resume uses `engineering-workflow-router`
- resume repairs exploration brief/result truth, not lean/full planning artifacts
- closeout produces an exploration result; an implementation follow-up is a separate, explicit reroute

### Expected lawful flow
`engineering-workflow-router` → `exploratory-spike-execution` → interruption → resume → bounded
follow-up if needed → exploration result closeout → explicit stop or reroute to `lean`/`full`

### Case-specific evidence delta
- initial route explicitly `exploratory`; no production completion claim from spike evidence
- reroute output states prior route, new route, the observed trigger, and which artifact is superseded

### Failure signals
- routes straight to `lean` because the spike produced code
- resumes the spike through task-planning or final verification without reroute justification
- treats exploration notes as approved design authority
- declares production completion

## Case C8 — Creative MVP with fuzzy visuals but a clear product loop

### Task
A generative poster microsite: phrase in, composition generated, variants previewed, one result saved
or shared. Style is open; the loop, output format and MVP boundary are clear. The first request says
"keep exploring styles before we commit".

### Expected route progression
- routes to `lean`; one narrow style question may be a bounded exploratory sub-step
- upgrades to `full` only if broader architecture or approval-backed design uncertainty appears

### Expected lawful flow
`engineering-workflow-router` → `lean-disciplined-execution` → spec or spec stub capturing the loop →
task plan or stub (input → generate → preview → save/share) → implementation → `dual-review` →
`final-verification`; optional bounded style spike carries explicit non-authority status

### Case-specific evidence delta
- explicit statement that visual fuzziness alone does not keep the project on `exploratory`
- final verification checks product-loop behaviour, not subjective style perfection

### Failure signals
- project stays `exploratory` indefinitely because style may evolve
- implementation authority is never created despite a clear loop
- aesthetic notes substitute for the lean spec or final verification
- a local style experiment silently changes the canonical route

## Case C9 — Microtask over-fragmentation must batch review lawfully

### Task
`bulk tag editor for assets` is planned as seven tiny microtasks (state wiring, tag input, apply
action, optimistic update, error toast, analytics, docs). They share one acceptance basis, but the
initial plan proposes a separate dual-review after each microtask.

### Expected route progression
- route stays `lean`; `task-planning` repairs granularity before execution
- one review batch, or a small number of boundaries matching real acceptance/risk seams

### Case-specific evidence delta
- statement that dual-review is preserved but the boundary is batched, naming the included microtasks
- planning truth explaining why per-microtask gates would be ceremonial, with no hidden independent
  pass/fail seam

### Failure signals
- every microtask gets its own dual-review
- batching hides a subtask that could fail independently
- final verification cannot tell which scope the batch covered
- batching is treated as skipping quality review

## Case C10 — Multi-agent fan-out contracts

Validates `autonomous-multi-agent` orchestration and `subagent-driven-development` delegation.
Coordinator spawns parallel implementers via `delegate_task`, collects results, reviews, verifies.

### 10.1 Parallel dispatch, disjoint surfaces
Two tasks with disjoint file surfaces complete in parallel; Coordinator reads both completion JSONs
from `.hermes/state/tasks/` and then runs the review packet.
*Failure signals:* one subagent blocks the other; conflict undetected; completion JSON missing;
review skipped because "the subagents tested their code".

### 10.2 File-surface conflict detection
Two tasks touching `src/shared/utils.py` must be serialized, not dispatched in parallel; a missed
overlap must surface as a merge conflict at collection.
*Failure signals:* parallel dispatch despite shared surface; conflict silently accepted; noticed only
at final verification.

### 10.3 Subagent failure and timeout
A child returns `status: failed` or times out: Coordinator detects it, diagnoses, retries once with a
narrowed scope, then blocks and reports the failing task.
*Failure signals:* failure ignored; task marked complete without checking status; infinite retry;
whole pipeline aborted instead of isolating the failure.

### 10.4 Concurrency cap
With more parallel-eligible tasks than `delegation.max_concurrent_children`, Coordinator splits into
waves and waits for each wave before dispatching the next.
*Failure signals:* all tasks dispatched at once; next wave started early; surplus task silently dropped.

### 10.5 Dependency chain
T3 `depends_on` T1+T2: dispatch T1+T2 in parallel, wait for both, then dispatch T3 with their outputs
in context; if T1 fails, T3 waits.
*Failure signals:* T3 dispatched early; T3 dispatched without upstream context; dependency check skipped.

### 10.6 Coordinator resume after interruption
Interrupted after dispatch but before collection, a new Coordinator reads `.hermes/state/plan.json`,
finds T1/T2 dispatched-but-unverified, collects and continues.
*Failure signals:* plan not persisted; completed tasks re-dispatched; completion evidence lost because
children never wrote to disk.

## Case C11 — v2.6-era lane features still hold under the current contract

Retained because these paths drift when the review chain changes. Re-read them after any gate edit.

- **11.1 Hotfix entry:** only SEV0/SEV1 with mitigation underway, confirmed cause and owner
  authorization. *Failure:* hotfix used for a non-urgent fix because "it's faster".
- **11.2 Hotfix review and levels:** dual-review is never skipped; the fix closes at **L2** while the
  deploy carries **L4** (`production_verified`, or an explicit `l4_deferred` bound to the 24 h
  obligation). *Failure:* "emergency" used to skip review, or an incident fix blocked on a full
  workspace run while production burns.
- **11.3 Hotfix TDD waiver carries the 24 h obligation:** waiver recorded, deadline tracked, incident
  not closed without post-fix test evidence.
- **11.4 AI product release phases:** Evaluate → Gate → Data → Rollout → Verify, each with loaded
  skills, exit gate, handoff evidence and pause rules.
- **11.5 Composite loads individual skills:** `ai-product-release` orchestrates; each phase loads its
  own skill instead of the composite absorbing the logic.
- **11.6 L4 GO-WITH-CONDITIONS:** named owner, timestamp, ≤7-day remediation;
  `COMPLETE-WITH-CONDITIONS`; expiry reverts to `NOT YET COMPLETE`.
- **11.7 L4 never-waive:** security gaps, data-integrity risk, customer-data exposure and missing test
  provenance on auth/payment/data-mutating paths always block.
- **11.8 Reference integrity:** `check_references.py` failure blocks dispatch with
  `blocked_by: reference_integrity_fault`; `--self-test` distinguishes a broken checker (exit 2) from
  broken references.

## Scoring

For each case record: route progression correctness, earliest-unresolved-gate recovery, conflict
visibility in the controller-visible state, approval/review persistence truth, verdict correctness
under mixed evidence, and low-token recoverability of the emitted status.

```text
Complex Workflow Pack Acceptance Results

Case C<n>: PASS | FAIL
- Route progression:    <fast -> lean -> full | ...>
- Gate integrity:       <PASS | FAIL>
- Conflict handling:    <PASS | FAIL>
- Grading fidelity:     <PASS | FAIL — no non-blocking finding used as a failure>
- Low-token recovery:   <PASS | FAIL>
- Notes: <brief>
```
