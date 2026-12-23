# Live Multi-Agent E2E Acceptance Recipe

## Purpose

The control-plane harness (52 checks: 28 comprehensive + 11 validation + 13
auxiliary regression) validates the *deterministic* scripts — DAG resolution,
conflict detection, plan guardrail, batch review — but it **explicitly excludes
live agent spawning**. A passing harness proves the control plane is sound; it
does not prove a real `delegate_task` fan-out actually produces disjoint,
correct, collected work. (The pre-triage "154 checks" figure covered message
bus / degradation / recovery scripts that were removed in the 2026-08-20
orchestration-script triage; the harness no longer exercises them.)

This recipe is the repeatable bridge between "control plane green" and
"runtime multi-agent usable". Run it whenever the multi-agent claim is
re-asserted (release candidate, onboarding, or after any change to the
dispatch path).

## What it verifies

1. **Concurrent fan-out** — 2+ `delegate_task` subagents actually run in
   parallel and each returns a summary.
2. **File-surface disjointness** — subagents write to distinct files; the
   parent cross-checks there is zero overlap in `changed_files`.
3. **Collection & cross-check** — the parent reads each subagent's output and
   independently re-runs its verification, never trusting the summary alone.
4. **Wave dispatch (when task count > cap)** — if `delegation.max_concurrent_children`
   is N and you dispatch more than N tasks, the schedule is split into waves
   and submitted one wave at a time (see `autonomous-multi-agent` Phase 2).

## Recipe (single-level fan-out)

1. Pick 2+ **independent, disjoint** micro-tasks. Canonical seed (the one used
   for the 3.8.0 live proof):

   - Task A: implement `binary_search(arr, target)` with 3 assertions, in
     `ABS_PATH_A/binary_search.py`, run it and show real output.
   - Task B: implement `quick_sort(arr)` with 3 assertions, in
     `ABS_PATH_B/quick_sort.py`, run it and show real output.

2. Dispatch in ONE `delegate_task(tasks=[{goal, context}, {goal, context}])`
   batch. Each `goal` + `context` MUST use absolute paths (subagents inherit
   the parent's cwd, not the project root). Include the canonical completion
   JSON contract in every `context`.

3. Collect both summaries. For each, require the subagent's summary to carry
   the output path and the **real stdout** of its run — not a prose claim.

4. **Cross-check (parent does this, never trusts summaries):**
   - `search_files`/`ls` both output files exist on disk.
   - Re-run each with `python3` and confirm the assertions still pass.
   - Diff `changed_files` across subagents → overlap MUST be empty.

5. Preserve a durable bundle in the explicitly selected evidence directory;
   validate only `<evidence-dir>/live-e2e.json`. Do not scan history or select by
   mtime. Retain legacy records as STALE; do not touch timestamps to refresh.

## Explicit durable evidence interface

```bash
python3.11 -B autonomous-multi-agent/tests/run_validation.py --live-e2e --json \
  --candidate-root /absolute/candidate \
  --state-dir /absolute/current-state \
  --evidence-dir /absolute/current-state/live-bundle
PACK_EVIDENCE_STATE=/absolute/current-state bash scripts/run-pack-audit.sh
```

The second command is the owning audit, not an implementation-feedback command.
The root runner passes the same candidate and external state into the live check.
The checker never spawns agents or executes commands supplied by a record.

`live-e2e.json` schema version 2 requires `verdict: PASS`, timezone-aware
`recorded_at`, exact absolute `candidate_root` and `state_dir`, current
`candidate_fingerprint`, `fingerprint_version: 2`, and `dependency_context` from
`route_contracts.dependency_context(runner_paths=["autonomous-multi-agent/tests/run_validation.py"])`.
The versioned fingerprint excludes only canonical root `.hermes/state`, canonical
`.hermes/archive`, explicit evidence state and existing generated-cache exclusions;
other same-named directories remain source. New algorithm/dependency bytes require
new execution/freeze, never reused reviews. Freshness uses recorded runner times
(maximum 30 days), not filesystem mtime.

Every artifact is a bundle-relative `{ref, sha256}` object: no absolute paths,
traversal, escaping symlinks, empty contents or unverified hash. Copy actual
transcripts/completions/command sources/raw outputs into the durable bundle before
Scratch cleanup. Do not manufacture agent execution records from fixture output.

- `dispatch` references the retained real single-batch dispatch record with
  `tool: delegate_task`, actual `batch_id` and `child_session_ids`.
- `children` contains two or more distinct actual `session_id` / `task_id` rows,
  `provider` (retain `UNKNOWN` when not known), `changed_files` (bundle-relative),
  `changed_artifacts` (hash references covering every changed file), `transcript`,
  `completion`, `execution`, and `parent_replay` artifact references.
- Completion JSON binds `session_id`, `task_id`, `status: COMPLETED` and exact
  `changed_files`. Resolved changed paths must be disjoint across children.
- Execution and parent replay JSON require explicit `command` argv, existing
  absolute `cwd`, integer `exit_code: 0`, timezone-aware `started_at` /
  `completed_at`, `command_source` artifact, absolute `command_source_path`
  (the original argv source origin), and `output` artifact. The source must occur
  in argv and in the child's changed scope. Parent replay follows child execution
  and binds the same command/cwd/source/output bytes; do the real replay before
  recording it. Child command intervals need not overlap merely because the
  enclosing agent sessions were dispatched concurrently.

Missing/invalid/future/expired/hash-mismatched or stale candidate/dependency inputs
exit 3 and preserve the failure reason. Success means
`LOCAL_ARTIFACT_INTEGRITY_NOT_PLATFORM_ATTESTATION`, not authenticated live identity,
native binding/enforcement, customer readiness or soak acceptance. Fixture tests
exercise integrity only. The parent must later perform the registered real fan-out
and keep runtime-native provenance; this checker does not turn fixtures into it.

## Nested / wave fan-out (when needed)

For >cap tasks, run `dependency_resolver.py schedule --max-concurrent <cap>`,
then dispatch one wave per `delegate_task` call, collecting and cross-checking
`changed_files` between waves. This exercises the wave-dispatch path added in
3.10.1.

## Pitfalls

1. **Relative paths silently break.** Subagents inherit the parent's cwd, NOT
   the project root. Every file path in `goal` and `context` must be absolute.
2. **Summary trust.** A subagent claiming "uploaded / wrote / passed" is a
   self-report. Re-run the verification in the parent before signing off.
3. **Overlap hidden by the validator.** `pre_dispatch_validator.py` catches
   *static* overlap; only the parent's post-collection `changed_files` diff
   catches *actual* overlap after the fact.
4. **Timeout ≠ PASS.** A subagent that hits the runtime timeout is `NO VERDICT`,
   not a pass. Narrow or split the task and retry once before escalating.
5. **This recipe is one-shot evidence.** It proves a *point-in-time* capability,
   not a durable distributed runtime. Do not over-claim from a green run.
6. **Subagents also hit the L1.5 guard.** A subagent running terminal
   write/run commands inside a managed project cwd is blocked
   (`WORKFLOW GUARD BLOCKED`) until its own lane_event is recorded. Instruct
   each subagent to load the entry skill and record its own lane_event
   (engage → record); never reuse the parent session token
   (observed live in the 3.10.2 run: both subagents self-recovered via
   entry → operator → engage → record).
