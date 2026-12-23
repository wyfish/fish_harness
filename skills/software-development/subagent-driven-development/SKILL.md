---
name: subagent-driven-development
description: "Execute plans with independent delegate_task workers, 2-stage review."
version: 3.13.4
author: Hermes Agent (adapted from obra/superpowers)
license: MIT
metadata:
  hermes:
    tags: [delegation, subagent, implementation, workflow, parallel]
    related_skills: [claw-inspired-operator]
---

# Subagent-Driven Development

## Role

Use this when execution should be delegated task-by-task to fresh workers.

This is not an execution entry.
If broad pack execution should continue, defer to `claw-inspired-operator`.

## Runtime Delegation Boundary

Use the actual `delegate_task` schema/runtime policy for this session. Children have isolated contexts/terminal sessions and receive only supplied goal/context; they cannot ask the user interactively. Nesting is permitted only while runtime depth remains; an explicitly leaf/max-depth worker cannot re-delegate. Do not claim every subagent is universally leaf or request nonexistent role/background parameters.

Runtime may return joined results or background delivery between parent turns. If background delivery requires ending the turn, finish independent non-conflicting work and hand off; do not poll child transcripts. Parent interruption/session termination can cancel children: this is not a durable async service. No new async layer is provided here.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `shared-packet-minimums.md`
## Enter When

Use for:
- approved plans with bounded independent tasks
- task-by-task delegated implementation
- work that benefits from isolated worker contexts and explicit review packets

Do not use when no plan or task boundary exists yet. Repair planning truth first.

## Required State

Minimum dispatch packet follows the shared packet minimums.
Local additions only:
- in-scope / out-of-scope boundary
- constraints
- definition of done
- dispatch boundary: what the worker may decide locally vs escalate
- expected evidence handoff

Minimum controller-visible state:
- route
- phase
- active
- blocking_gate
- review_status
- evidence_status
- next
- packet_readiness

If packet or controller state is not recoverable enough for truthful dispatch, use the shared packet-repair canon with:
- `blocking_gate: dispatch packet`
- `next: repair packet or plan before delegation continues`

## Delegation Contract

### 1. Preflight
Allowed actions:
- confirm task boundary is current versus repo/workspace state
- confirm required files, commands, and checks are known
- confirm no unsafe overlap with another in-flight task

Exit condition:
- worker can execute without inferring hidden scope from transcript history

### 2. Implementation Dispatch
Allowed actions:
- send one fresh worker with the explicit task packet
- require bounded implementation and explicit evidence return

Exit condition:
- implementation evidence is returned or the task is explicitly blocked

### 3. Review Dispatch
Allowed actions:
- run spec/acceptance review first when required
- run quality review after acceptance passes
- rerun the blocked review stage after fixes

Exit condition:
- review gate has explicit pass/fail truth for the task

### 4. Outcome Normalization
Allowed actions:
- reconcile worker claims, checks, and review verdicts into one canonical task outcome
- update `todo` and controller-visible state

Exit condition:
- next is explicit and recoverable for a later session or controller

## Output

During routine execution, emit only packet state, verdicts, checks, and `next` unless expanded explanation is required to preserve truthful recovery.

Use the shared base outcome fields in `workflow-shared-references/references/shared-outcome-schema.md`.
Expose only the minimal operator delta needed to preserve task, route/phase context, packet fidelity, implementation status, acceptance/quality truth, required checks, evidence handoff, and next.

## Decision Rules

- Do not dispatch implementation before packet preflight passes.
- Workers may act only inside the stated task boundary.
- If acceptance, scope, or checks are unclear, repair the packet instead of asking the worker to improvise.
- If implementation, checks, and reviews disagree, do not mark the task complete until reconciled.
- Only one implementation task should normally be in progress unless independence is explicitly established.

## Failure-Class Routing

- spec gap -> repair spec or task packet, then redispatch
- implementation defect -> fix the narrowest confirmed cause, then rerun blocked checks/review
- verification failure -> rerun the blocked verification step with current code state confirmed
- environment/setup issue -> repair environment or runner, then redispatch or rerun checks
- task packet ambiguity -> repair the packet before more delegation
- unexpected scope expansion -> route back to planning before continuing implementation
- timeout -> NO VERDICT; narrow/split before one retry; repeated failure requires repair/escalation, not invented timeout controls
- stall -> subagent stopped producing output. Check environment, retry with same scope. Apply retry policy below.
- retry budget exhausted -> stop, report actual failed attempts and repair/escalate; do not loop unless root cause/scope has materially changed

## Authorized Parallel Work and Progress

- Keep one authorized writer per project root when authorization is session-bound. Verify authorization for each explicitly isolated workspace before claiming parallel implementation has begun; integrate through the project writer. Never replace another active session's authorization or switch tools after refusal.
- Distinguish dispatched, authorized, modified, tested, deployed and accepted. Running status proves only liveness; disappearance proves neither success nor failure. Ground progress in returned execution results and actual artifacts rather than stale summaries.
- A coordinator blocked in a joined child call may not consume steering until the call returns. Redirect the active implementer when possible. After interruption, inspect completed child results and existing changes before restarting, because source edits may have landed despite an incomplete summary.
- Isolate HOME, TMPDIR and PLAYWRIGHT_BROWSERS_PATH before browser installation. A separate Python environment does not stop Playwright from deleting or replacing browsers in the user's shared cache; prefer an adequate existing executable without installation.

## Retry & Timeout Policy

The parent coordinates retries with actual runtime limits and the active review/implementation packet. Review timeout is NO VERDICT; narrow/split before one retry. Stalled children are managed with available delegate control actions, not nonexistent Phase 2a/circuit-breaker services. A checkpoint/log is advisory; confirm live status before redispatch to avoid duplicate writers.

## Human Oversight Pattern

When subagent work requires human sign-off before integration (auth, payment, data-mutating paths, >200-line changes), add an oversight gate between review and outcome normalization:

### Human Oversight Trigger Conditions

Insert human review when ANY of these hold:
- Task touches auth, payment, billing, or PII surfaces
- Task introduces a new external dependency or API integration
- Reviewed change surface exceeds 200 lines
- Subagent was given ambiguous acceptance criteria and exercised judgment
- Task is the first contribution from a new delegation pattern

### Oversight Packet (attach to review artifact)

```text
Human Sign-off: <task_id>
==========================
Subagent: dispatched with task packet <ref>
Implementation: <summary of what was done>
Agent dual-review: PASS (acceptance ✓, quality ✓)
Changed surface: N files, +X/-Y lines
Human reviewer: <name or role>
Sign-off criteria:
  [ ] Security surface reviewed (auth, input validation, secrets)
  [ ] Business logic aligns with acceptance criteria
  [ ] No scope creep beyond task boundary
  [ ] Error states and edge cases handled
Decision: APPROVE / REJECT / NEEDS REWORK
```

### Parallel Oversight for Batch Delegation

When dispatching multiple subagents in parallel, a single human overseer can batch-sign-off:
1. Subagents return implementation evidence → independent review and dual-review are dispatched to distinct eligible reviewers by the parent
2. Overseer reviews all completed tasks as one batch
3. Batch verdict: all pass → merge batch; any fail → rework only failed tasks
4. Re-dispatched rework tasks inherit original task boundary — no scope expansion

### When NOT to Require Human Oversight

Skip human review when ALL hold:
- Task is purely mechanical (rename, format, dependency bump)
- No auth/payment/PII surfaces touched
- Changed surface < 50 lines
- Agent dual-review PASS with clean automated checks
- Task boundary is trivial and unambiguous

## Cross-Session Persistence

Subagent work can span multiple sessions. The artifacts in `.hermes/state/tasks/` serve as the persistence layer:

### Checkpoint Pattern

Subagents should write incremental progress to `.hermes/state/tasks/<task_id>_checkpoint.json`:
```json
{
  "task_id": "T1",
  "status": "in_progress",
  "last_heartbeat": "2026-07-31T10:30:00Z",
  "files_touched": ["src/api.py:42", "tests/test_api.py:15"],
  "tests_passing": 3,
  "tests_total": 5,
  "completed_acceptance_criteria": ["AC1", "AC2"],
  "pending_acceptance_criteria": ["AC3"]
}
```

### Resume After Session Interruption

1. Read task JSON: `"complete"` is an implementation checkpoint/self-report, not proof of independent review, dual-review or lane exit; validate current scope/authority/candidate/evidence and pending gates
2. If status is missing or not `"complete"`, check checkpoint JSON
3. Check actual runtime child status; a recent timestamp is advisory, not liveness proof
4. Old/missing heartbeat alone does not prove orphaning; reconcile/stop any live writer before redispatch
5. On re-dispatch, include checkpoint data in `context` so the new subagent resumes from known state

### Integration with autonomous-multi-agent

When used within `autonomous-multi-agent`, orphan detection is manual: the archived
heartbeat scripts are NOT active (see the 2026-08-20 triage in `autonomous-multi-agent/SKILL.md`).
The coordinator applies the resume procedure above between waves; for live fan-out
regression coverage, run the recipe in `autonomous-multi-agent/references/live-e2e-acceptance.md`.

### Result Caching

To avoid re-dispatching identical tasks, maintain a cache in `.hermes/state/cache/`:

Cache reuse is conditional on actual full candidate fingerprint (not HEAD), plan/packet revision, acceptance/scope, tools/environment, command evidence contents and current review coverage. Read/resolve evidence and parent-check before reuse; a source edit, untracked file or changed command/output invalidates prior evidence. No general implementation-cache service or automatic HEAD-based acceptance is provided. Green's schema-2 cache keys bind content/candidate/command/workspace/environment, but all on-disk caches are advisory hints only and never authorize skipping replay. Every workspace report is reread and actually replayed on every invocation, including matching schema-2 keys. Only already-executed results within one invocation may be reused; legacy caches cannot grant acceptance. No new secret, signing key or identity authentication is introduced. Preserve candidate-local state exclusions exactly as canonical fingerprint does.

## Pitfalls

1. **Sending vague "implement this" delegations without a task packet.** A subagent without an explicit packet will improvise scope, invent acceptance criteria, and produce unverifiable results. Every delegation must include the shared packet minimums: acceptance basis, scope, checks, done definition.

2. **Letting the implementer self-review.** The subagent that wrote the code cannot also be the reviewer. The delegation contract requires separate implementation and review dispatches. Self-review is not dual-review.

3. **Continuing to the next task while the current review gate is still open.** A task is not complete until dual-review passes. Dispatching the next task before the current review closes creates a pileup of unreviewed work that's expensive to untangle.

## Do Not

Do not:
- send vague “implement this” delegations without a task packet
- let workers redefine scope silently
- skip the required review ordering
- let implementer self-review substitute for an actual review gate
- continue to the next task while the current review gate is still open
- use transcript history as the only source of controller truth

## References

Detailed packet examples, review packet examples, preflight checks, and recovery heuristics live in:
- `references/subagent-playbook.md`
- `references/task-packet-template.md`
- `references/review-packet-template.md`
- `references/subagent-outcome-template.md`
- `../team-coordination/references/subagent-progress-spec.md` — Partial progress artifact specification

## Handoff

After all task outcomes are canonical and complete, continue into the surrounding `final-verification` gate before any overall completion claim.
