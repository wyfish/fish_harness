# Compact Output Policy

This reference standardizes how much workflow prose the pack should emit. It reduces token cost while preserving gate truth, evidence truth, and safe resume.

## Principle

Use the smallest output that still lets a future session know:

- what route/lane is active
- what authority or acceptance basis applies
- what evidence exists
- what gate is passed, blocked, stale, or next
- what residual risk or skipped check remains

Compact output changes prose volume only. It never removes required gates.

## Levels

| Level | Name | Use When | Minimum Output |
|-------|------|----------|----------------|
| L0 | Ultra-small | Single local fast task, one narrow validation, no meaningful ambiguity | route, target, change, validation evidence, verdict, next |
| L1 | Normal compact | Bounded lean/full task with stable acceptance and conventional evidence | route, phase, task id, acceptance basis, changed surface, checks, review/verification verdict, next |
| L2 | Audit/full evidence | Release, security, compliance, incident, migration, public/customer-facing work, or disputed evidence | full acceptance-to-evidence matrix, review coverage, skipped checks, residual risks, owner/next |

## Selection Rules

Default to L1 for ordinary engineering work, but do not explain workflow topology unless the user asks or a route/gate changes. For normal completion/status replies, report only the action taken, evidence, verdict, residual risk, and next step.
Use L0 only when all ultra-small or fast shortcut criteria hold.
Use L2 when any of these are true:

- external customer, release, incident, compliance, security, database migration, or production operational impact
- final verification needs non-code evidence such as screenshots, logs, runbook execution, rollback rehearsal, or operational confirmation
- evidence is mixed, missing, stale, conflicted, or disputed
- multiple agents/people need handoff or audit trail
- user explicitly asks for full detail

## Required Fields by Level

### L0 Ultra-small

```text
route: fast
scope: <single local target>
change: <one-line description>
validation: <command/evidence or not run with reason>
verdict: COMPLETE | NOT YET COMPLETE
next: <done | narrow repair>
```

### L1 Normal compact

```text
route: <fast|lean|full>
phase: <execution|review|verification|blocked>
task: <id or boundary>
acceptance_basis: <spec/issue/user request>
evidence: <commands/files/results>
review: <PASS|FAIL|STALE|NOT RUN>
verification: <COMPLETE|NOT YET COMPLETE>
next: <narrowest lawful next action>
```

### L2 Audit/full evidence

Use the local template for the relevant skill, such as:

- `final-verification/templates/evidence-matrix-template.md`
- `security-review/templates/security-review-evidence-template.md`
- `compliance-audit/templates/commercial-evidence-pack-template.md`
- `release-management/templates/release-gate-record-template.md`

## Default User-Facing Output Rule

When the user did not ask for methodology, avoid pack jargon and omit route explanations unless they materially affect the next action. Expand only for:
- route selection, upgrade, downgrade, or resume conflict
- approval, authority, review, or evidence blockers
- skipped/unavailable checks
- security, compliance, release, incident, migration, or customer-facing risk
- explicit user request for detailed reasoning

## Anti-Compression Rules

Never compress away:

- a failed, skipped, unavailable, or flaky check
- stale review or stale acceptance basis
- route upgrade/downgrade reason
- unresolved approval or authority gap
- non-code evidence required by acceptance
- production/customer/security/compliance risk
- exact command output when it is the only evidence

## Resume Safety

If compact output would force a future session to infer what happened from transcript memory, it is too compact. Add the missing field or link to a persisted artifact.

## Continuation Protocol (Session Compaction)

When a session is compacted (summary replaces older messages) and work resumes, the compacted session's continuation message must follow these rules.

### Continuation Message Template

```text
This session continues from a previous conversation that ran out of context.
The summary below covers the earlier conversation.

<compact summary of prior work>

Recent messages before compaction are preserved verbatim below.
Continue the conversation from where it left off. Do not acknowledge the summary.
Do not recap what was happening. Do not preface with continuation text.
Resume directly at the next lawful gate.
```

### Continuation Rules

1. **Direct resume**: after compaction, the next agent turn must continue execution directly — do not restate the summary, do not ask "what should I do next", do not re-route unless the summary reveals a gate truth change.
2. **Preserved tail**: the last `preserve_recent_messages` (default 4) messages before compaction are kept verbatim below the summary — they anchor the resuming agent in the exact state of the conversation.
3. **Gate truth preservation**: the summary must include the current `route`, `phase`, `active`, `blocked_by`, `next`, and any stale/conflict state — enough for a resuming agent to enter the correct gate without replaying history.
4. **Compaction trigger**: compact when estimated token count exceeds threshold (default 10,000 tokens in compactable messages). Do not compact sessions with fewer than `preserve_recent_messages * 2` messages — there is nothing meaningful to summarize.
5. **Anti-compression override**: the continuation protocol does NOT override the anti-compression rules above. If compacting would hide a blocker, stale truth, or evidence gap, the session must not be compacted — it must be escalated to the user for explicit continuation.
