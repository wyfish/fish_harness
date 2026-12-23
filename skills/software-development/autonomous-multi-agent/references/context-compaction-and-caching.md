# Context Compaction, Result Caching & Task State Machine

## Context Compaction (MANDATORY before Phase 2 dispatch)

```bash
python3 autonomous-multi-agent/scripts/context_compactor.py check \
    --plan-file .hermes/state/plan.json \
    --history-file .hermes/state/messages.jsonl --model <model> --log
```

- The default trigger is 80% of a **static estimated** window. `context_window_source` distinguishes `static_estimate` from unknown-model `fallback_estimate`; `effective_context_window_verified` is false. Character-based estimates, guessed windows and omitted context are not actual provider usage/effective limits.
- If `needs_compaction` is true, use compact lane context when loaded skill text dominates, or the message archive below when history dominates. Preserve current route/gate/authority, not just a task count.
- `check --log` logs the need, not proof that compaction happened. If still over threshold, reduce concurrency or split waves; never discard gate truth for headroom.

### Lossless archive and restore

```bash
python3 autonomous-multi-agent/scripts/context_compactor.py compact \
    --history-file .hermes/state/messages.jsonl --keep-last 10 \
    --canonical-state-file .hermes/state/current-lane.json \
    --output .hermes/state/compacted-messages.json
```

Use an actual canonical JSON object for `--canonical-state-file` (example path is not auto-generated). It must retain approval/authority artifact + revision, supersession, whole-tree candidate, FAIL reviews, blockers, coverage/execution refs, route/stage/mode and next. The utility preserves supplied data verbatim; it does not authenticate approval, infer missing fields or use an LLM to extract authoritative truth. If those facts exist only in old messages, they remain in the full archive; read them before a gate decision.

Before replacing any messages, the CLI writes a new unique archive beside the history (`compaction/<uuid>.json`), or to a caller-supplied new `--archive-file`. Archive is created exclusively (existing destinations are never overwritten), mode 0600, flushed/fsynced with directory fsync and exact readback. It contains full restored history (`messages`), the exact current input (`input_messages`), the replaced prefix (`archived_messages`), current `canonical_state` and preceding `state_history`. A hash-bound pointer and opaque canonical state are retained in the note. SHA256 is integrity only, not identity attestation.

- Python API keeps the old three positional arguments; optional keyword-only `archive_path`/`canonical_state` opt into archival. Without safe persistence, or with `summarizer_note=False`/`--no-note`, it returns **unchanged lossless history**, not a lossy placeholder. Do not assume fewer messages after a successful call.
- `keep_last_n=0` archives all history and keeps the recovery note; negative/non-integer/bool values are rejected. Strict JSONL or JSON arrays (including previous CLI output) are accepted; malformed/missing files and malformed message objects fail without writing output.
- Restore using `restore_context(compacted_messages)` from the script module; the helper reads and hash-checks archives, expands replaced prefixes and retains the current tail. Repeated compression flattens earlier history into the new archive, so deleting an older archive does not break the new full snapshot. Missing/tampered/legacy lossy placeholders block a new lossy round by returning the input unchanged; explicit restore raises rather than inventing history.
- Keep referenced archives for the full workflow lifetime, outside disposable/TTL evidence if needed. An archive deleted after compression cannot be reconstructed from its hash or note. Persist canonical gate state separately and revalidate current evidence after restart; a historical snapshot is not current authorization.

### Pack versus Hermes native compression

This local pack utility only processes supplied files/messages. It does **not** replace, configure or automatically hook Hermes native `/compress`, gateway session hygiene, context engines or provider prompt caching. Native summarization/recovery behavior is runtime/version dependent; see [official compression docs](https://hermes-agent.nousresearch.com/docs/developer-guide/context-compression-and-caching) and [configuration](https://hermes-agent.nousresearch.com/docs/user-guide/configuration). Pack tests prove local archive behavior, not live Hermes compaction fidelity, provider costs or long-running agents.

## Result Caching

Caches in `.hermes/state/cache/` are advisory hints, never accepted task/review/gate truth. A `cache_key`, matching HEAD, nonempty report or task COMPLETE cannot justify copying an old task as freshly complete or skipping required dispatch/review/verification.

Revalidate all of: canonical **whole-tree candidate fingerprint** (including tracked/untracked content as defined by canon, not HEAD or task file list alone), approved plan/packet/acceptance revision, exact argv/cwd and command/output content hashes + exit result, workspace/environment/toolchain, and complete required gate/AC/review coverage. Candidate drift, changed environment/command/output/coverage, TTL expiry, restart or legacy/unbound entries require fresh validation; renewing timestamps is not freshness.

Green schema-2 keys bind content/candidate/command/workspace/environment, but persistent entries **never skip replay**. On every invocation reread each exact report/output target, preflight refs, actually replay bound authorized commands, compare output/exit results and recheck candidate before/after replay. Only results already executed for the same binding within one invocation may be reused. Do not add a general cache daemon, signing secret or unsafe command runner. This is distinct from provider prompt caching.

## Resume after compression/cache loss

Run `engineering-workflow-router` Resume Mode at the **earliest unresolved gate**, following the canonical `route-contracts.json` gate order, not the last checkpoint/HEAD/COMPLETE. Restore exact authority/approval revision, candidate, FAIL history, blockers and next; revalidate freshness and coverage before deciding what remains resolved. Missing or stale independent review returns to the corresponding independent-review prerequisite, **not directly dual-review**; lean/full then require dual-review and separate final-verification. Earlier missing design/approval/plan/TDD obligations come first. Do not project an archive, cached PASS or implementation checkpoint onto later gates. See `shared-recovery-recipes.md` for authorized controller recovery and evidence recording.

## Task State Machine

```
NOT_STARTED ──dispatch──▶ IN_PROGRESS ──complete──▶ COMPLETE
                                │
                                ├──timeout──▶ STALLED ──retry──▶ IN_PROGRESS
                                │                  │
                                │                  └──exhausted──▶ FAILED
                                │
                                └──error──▶ FAILED ──escalate──▶ coordinator
```

| State | Meaning | Trigger |
|-------|---------|---------|
| `NOT_STARTED` | Task queued, not yet dispatched | Phase 2 dispatch |
| `IN_PROGRESS` | Subagent working | Dispatch acknowledged |
| `STALLED` | No output for 5+ minutes | Heartbeat timeout |
| `COMPLETE` | Subagent returned `status: "complete"` | Completion JSON written |
| `FAILED` | All retries exhausted or unrecoverable error | Circuit breaker exhaustion |

**Valid transitions:** NOT_STARTED→IN_PROGRESS, IN_PROGRESS→COMPLETE, IN_PROGRESS→STALLED, STALLED→IN_PROGRESS, STALLED→FAILED, IN_PROGRESS→FAILED.

**Invalid transitions (blocked):** COMPLETE→anything (terminal), FAILED→IN_PROGRESS (must re-create), NOT_STARTED→COMPLETE (no evidence), STALLED→COMPLETE (must re-verify).

## Historical Script Triage

> **2026-08-20 triage:** the orchestration script layer was cut from 20 to 7
> retained scripts (see `Scripts (7)` in the skill index). Deleted: message_bus, state_store,
> durable_coordinator, migrate_to_store, goal_evaluator, cross_task_validator,
> setup_watchdog. Archived to skill-local scripts/archive/: dynamic_orchestrator,
> coordinator_heartbeat, graceful_degradation, intelligent_recovery,
> runtime_conflict_detector, handoff_validator. Rationale: those scripts assumed
> a pack-owned async long-running multi-process runtime; Hermes result delivery
> is runtime/session-dependent and parent-coordinated, so the retained set (plan quality +
> validation + logging + batching) is what adds real value. The archived
> implementations remain in scripts/archive/ for reference; they are not
> exercised by the pack audit.
