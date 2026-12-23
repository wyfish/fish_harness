# Multi-Session State Protocol

Use this protocol when multiple agents, humans, or sessions may touch the same project or `.hermes/state/` artifacts.

## State Directory Layout

```text
.hermes/state/
  workflow-state.md          # current route, spec, plan, review, verification status
  locks/                     # active short-lived artifact locks
  decisions/                 # approved specs, ADR links, major decisions
  reviews/                   # dual-review and human review summaries
  evidence/                  # final-verification matrices and artifacts
  incidents/                 # incident packets and postmortems
```

## Lock Record

Create a lock before editing a shared artifact or high-conflict code surface.

```text
Lock Record
lock_id: LOCK-<YYYYMMDD-HHMMSS>-<owner>
owner: <person/agent/session>
created_at: <timestamp + timezone>
expires_at: <timestamp + timezone, usually <= 2h>
scope:
  - <artifact path or code surface>
intent: <what will be changed>
basis: <spec/plan/task/review id>
status: active | released | expired | superseded
```

Store as `.hermes/state/locks/<lock_id>.md`.

## Lock Rules

- Lock only the narrowest artifact or surface.
- Locks expire; do not create open-ended locks.
- A lock is advisory for planning and mandatory for state artifacts.
- If a lock is expired, a new owner may supersede it but must record the supersession.
- Do not override an active lock without explicit human/team approval.

## Conflict Detection

Before starting work:

- Read `.hermes/state/workflow-state.md` if present.
- Check `.hermes/state/locks/` for active locks.
- Check git status and recent commits on intended files.
- Check open PRs or task board entries touching the same surface.
- Check whether current spec/plan/review basis is stale.

## Handoff Record

When handing off work, write:

```text
Handoff
from: <owner/session>
to: <owner/session or unassigned>
time: <timestamp + timezone>
current_route: <fast|exploratory|investigation|lean|full|hotfix|ai_release|audit>
current_artifacts: <spec, plan, review, evidence paths>
completed: <what is done>
in_progress: <what is half-done>
blocked_by: <none or blocker>
next_safe_action: <one narrow next step>
locks_released: <yes/no + paths>
```

## Resume Rules

A new session may resume only after:

- artifact basis is known,
- locks are clear or superseded with evidence,
- uncommitted changes are understood,
- review freshness is checked,
- final verification gaps are preserved.

If any are unknown, route to `engineering-workflow-router` for resume diagnosis instead of continuing implementation.

## Conflict Resolution

When two sessions conflict:

1. Stop new edits on the conflicted surface.
2. Identify authoritative artifact by newest approved lineage, not newest timestamp alone.
3. Preserve both versions before merging or discarding.
4. Re-run affected checks after merge.
5. Mark stale review/evidence invalid when the merged result differs from reviewed revision.
6. Update workflow-state with the resolution.

## Do Not

- edit `.hermes/state/` artifacts concurrently without a lock
- treat transcript memory as authoritative state
- silently overwrite another session's spec, plan, review, or evidence file
- keep locks open after handoff or completion
- claim final verification while artifact conflicts remain unresolved
