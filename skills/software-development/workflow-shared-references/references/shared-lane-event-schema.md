# Shared Lane Event Schema

Type-safe lane event definitions for the software-development workflow pack. Inspired by claw-code's typed lane events, this schema provides structured phase transitions, provenance labels, lane identity, and failure classification — replacing ad-hoc `blocked_by` strings with machine-consumable event types.

## Lane Event Types

16 typed lane events covering the full lane lifecycle:

| Event | Phase | Meaning |
|-------|-------|---------|
| `lane.started` | routing | Work routed to a lane; lane identity established |
| `lane.ready` | routing | Dispatch-readiness confirmed; execution can begin |
| `lane.blocked` | execution | Execution halted by an unresolved gate or fault |
| `lane.red` | execution | Test/validation failure observed |
| `lane.green` | execution | Test/validation passed at current green level |
| `lane.commit.created` | execution | Implementation committed locally |
| `lane.pr.opened` | review | Pull request / review boundary opened |
| `lane.merge.ready` | review | Review gate passed; merge is lawful |
| `lane.finished` | verification | All gates passed; work complete |
| `lane.failed` | any | Unrecoverable failure; lane cannot continue |
| `lane.reconciled` | resume | Conflicted resume state resolved |
| `lane.superseded` | any | Current route/artifact superseded by newer authority |
| `lane.closed` | any | Lane intentionally terminated (closeout / discard) |
| `lane.upgraded` | routing | Route upgraded (e.g., fast→lean→full) |
| `lane.downgraded` | routing | Route downgraded with preserved gate truth |
| `branch.stale_against_main` | verification | Base branch behind upstream; merge-forward needed |

## Lane Identity

Captured at `lane.started` and preserved through all events:

- `lane_id`: unique lane identifier
- `session_title`: stable title
- `workspace`: repo/worktree path
- `purpose`: lane/session purpose
- `route`: fast | exploratory | investigation | lean | full | hotfix | ai_release | audit
- `started_at`: ISO timestamp

## Event Provenance

Every event carries one of these provenance labels:

| Provenance | Meaning |
|------------|---------|
| `live_lane` | Event from an active, real lane |
| `test` | Event from synthetic test / acceptance suite |
| `healthcheck` | Event from automated health probe |
| `replay` | Event reconstructed from log/transcript replay |
| `transport` | Event originated at the transport/bridge layer |

## Lane Failure Classification

When `lane.blocked` or `lane.failed` fires, classify with the narrowest label:

| Failure Class | Example |
|---------------|---------|
| `authority_gap` | Missing/stale/conflicted spec or design authority |
| `approval_stale` | Approval no longer covers current revision |
| `trust_gate` | Permission/trust prompt unresolved |
| `packet_stale` | Task packet basis no longer matches current plan |
| `review_stale` | Post-review edits invalidated review verdict |
| `evidence_missing` | Required evidence type unavailable |
| `evidence_mismatch` | Evidence type doesn't match acceptance criterion type |
| `environment` | Workspace, tooling, or target environment not ready |
| `branch_divergence` | Branch behind upstream; stale base |
| `compile_red` | Build/compilation failure |
| `test_red` | Test/validation failure |
| `mcp_handshake` | MCP server handshake failure |
| `provider_failure` | Model provider / API failure |
| `tool_runtime` | Tool execution runtime error |

## Two Distinct Records

Authorization token `lane_event.json` is issued by `tool-guard.py engage → record`, `version: "2"`; all canonical authorization fields are HMAC-signed. Legacy tokens require fresh issuance, not schema relabeling. It binds local root/route/task/time/session and engagement, **not platform skill-loading or identity attestation**.

Lifecycle JSONL from `lane_event.py` uses numeric `schema_version: 2`, `event_id`, per-lane `sequence`, `event`, `phase`, `fault_class`, `provenance`, `route`, `lane_id`, `timestamp`, optional `idempotency_key`, `blocked_ref`, `candidate_fingerprint`. These events do not authorize modifications or prove all route gates passed. Emit only actual state transitions with explicit lane ID; the CLI's unknown default is not good lineage.

`lane_event.py emit --event <type> --lane-id <id> --route <route> --candidate-fingerprint <actual-hash> [--idempotency-key <stable-key>] [--blocked-ref <current-blocked-event-id>]`. Event log uses its configured/default path; do not invent a --state-dir option. Appends are synchronous and locked, not an async reducer/service.

## Event Ordering

1. Sequence is recomputed per lane from locked current history; invalid JSONL blocks append.
2. Stable idempotency key reuses equal transition payload; conflicting reuse rejects. This is producer retry dedup, not fingerprint authorization.
3. finished/failed/closed/superseded are terminal; equal terminal duplicate is idempotent, conflicting duplicate rejects. Current implementation permits a final lane.closed after another terminal state; other transitions reject. Start a new lawful lane for new work.
4. Reconciled must reference the current blocked row's event_id and follow that current blocked transition. Legacy blocked rows lacking event_id cannot silently reconcile; preserve history and explicitly migrate or start current lineage.
5. candidate_fingerprint is lineage metadata; do not treat it as authenticated identity or successful verification.

## Usage In Status Templates

Prefer the lane event name as the `active` field value in compact status blocks. The `blocked_by` field should use the narrowest `LaneFailureClass` label.

## Integration

This schema is the canonical source for `active` values and `blocked_by` labels in `shared-status-templates.md`. When adding a new event type here, update the status templates if the event changes the recommended compact/resume block fields.