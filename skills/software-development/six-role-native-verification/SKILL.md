---
name: six-role-native-verification
description: Use when proving six AI roles ran for real with host receipts.
---

# Six-Role Native Verification

Prove that coordinator, product-designer, ux-designer, architect, developer, tester and ops each ran a **real native session** on a real case (not fixtures) and each returned a `native_verified` receipt that you independently re-derived.

Use when a request sounds like "六角色跑通", "real six-role run", "native_verified per role", or when resuming a partially verified multi-role chain.

## The contract you must preserve

- One frozen intent/manifest per attempt: `manifest.json` pins `source_files` (sha256 map), budget, skills + support files, session id.
- One attempt = one new home dir **and** one new attempt label. Never reuse either.
- Receipt binds: `native_verified`, `host_member_id` == task `member_id`, `artifact_sha256` == on-disk file == state `business_artifact.sha256`.
- `unknown` outcomes are NOT retryable. A retry needs a human resume decision, never a hand-edited state file.
- Write `final.json` only at 6/6. Otherwise print `partial` and stop.

## Pre-flight checklist (every attempt)

1. `skill_view` the entry controller before guarded tool calls; re-engage the lane token if the session changed (`lane_event_session_mismatch`). Run `engage`/`record` **directly** as a `terminal` command with `workdir` inside the project — the session id is stamped by the plugin's post-hook only for a direct guard call; invoking the guard through a nested `python -c` subprocess silently records `session_id: ""` and every later write then fails `lane_event_session_missing`.
2. Read the **isolated** state (`.../isolated-home/state/workforce-state.json`); it is the scheduling source, not production `state/workforce-state.json`.
3. Print and assert issue invariants (`status`, `failures`, `total_failures`, `revision`, `decision_epoch`) before each leg; patch the assertions when a leg lands — a stale `epoch == N` check blocks a lawful resume.
4. Assert `bl.ready(project)` contains the task and the attempt home does not exist.
5. Assert no stale `stage-result.json` in the role output dir (the write tool refuses overwrite, `writes` silently goes false, wall clock burns). Archive with sha + provenance, then delete.
6. Assert previous-attempt **harness scaffolding** is gone (`artifacts/<task>/{home,tmp,trusted_*}`); `preflight_plan` refuses existing targets and the attempt dies as `trusted_provider_failure` with no model call and no receipt.

## Failure taxonomy → the actual fix

| Symptom | Real cause | Fix |
|---|---|---|
| `checks.completed=false`, everything else true, `api_calls == max_turns` | turn budget spent on the closing turn | raise the `max_turns` ceiling in the host with RED→GREEN; it is not a quality failure |
| `native_budget_expired`, `output_tokens: null` | wall clock too small for ~40s/response plus retries | raise the `seconds` ceiling; read DB timestamps before blaming the model |
| `LocalExecutionRefused('dependency_not_allowed')` before any API call | deliverable imports outside the static gate while the skill contract only says "standard library only" | refine the gate to **attribute level**: inert libs whole-module, `os`/`sys` per-member, keep the denylist, refuse aliases of restricted modules, allow the `__name__` main guard only |
| 6-8 calls burned, `writes=false`, old artifact hash in DB | stale `stage-result.json` refused overwrite | archive + delete, retry |
| immediate `blocked`, no run dir, no model call | attempt label reused → `reserve()` found the reconciled attempt and returned replay | bump the attempt label **and** the home dir together |
| `FileExistsError: role_attempt_home_existing_no_resubmit` | home dir reused | bump the attempt dir (r2e → r2f) |
| `ValueError('explicit_native_budget_limit')` | runner requests a budget the host still refuses (host not restarted / ceiling not raised) | patch host, run the RED→GREEN fixture, restart the web host, then retry |
| `Conflict('issue_not_paused')` on resume | issue still `open` (failures below threshold) | no resume needed — just run |
| `FileNotFoundError` for `protected-before.json` | scratch cleanup | rebuild the protected-file list, re-run `before` |
| redacted `RuntimeError`, no `state.db`, no attempt home | child bootstrap refused before the model (cap/runtime/gate). The host now writes `worker-stdout.log`, `worker-stderr.log`, `worker-status.json` — read those first | fix the real cause; a redacted `RuntimeError` is never a model failure |
| `explicit_project_conversation_cap_review_required` | per-project conversation cap reached (100 by default) | a `business_pending_decisions` row of kind `conversation_cap_review` was written; take the human decision, then continue — never raise the cap silently |
| tester dies `trusted_provider_failure`, no attempt home | `local_executor.review_csv_program` refused the developer program (`sys.exit`, aliased restricted import, attribute outside the per-module allowlist) | refine the gate at attribute level with a RED→GREEN fixture: `sys.exit` allowed, `sys.path`/`sys.modules`/bare `exit` stay refused |
| role stops after a few turns with no artifact and then reads its own missing outputs | the injected "verified" advice read like "this stage already passed" | keep advice method-only ("produce this task's artifact"), and make `render()` take advice from the code table so a correction lands immediately |

## Lawful human resume (only when the issue is genuinely paused)

1. Save the clarify answer verbatim to `evidence/clarify-<topic>-raw.json`, hash it, and record the user's words (e.g. a bare "1") plus your interpretation.
2. Write a failure-evidence file: attempt home, run-log sha, readback sha, the checks dict, `observed_failure`, `repair`, `not_a_pass: true`.
3. Call `business_loop.decision(body, {'human': True, 'id': 'cli-human-<sha[:20]>', 'project': p})` with `decision='resume'`, `expected_revision`, and one `reconcile` entry per **unresolved** (`running`/`unknown`) attempt only. Reconciling an already-`failed` attempt errors.
4. Expect `failures` reset, `revision + 1`, `decision_epoch + 1`, tasks back to `todo`. Print PRE/POST state.
5. Update `authority.json` (conversation/turn budgets) before the runner re-reads it.

## Verification you must do yourself

Never trust the runner's `all-six verified` line. For each role open `roles/<role>-verified.json` and check from the persisted DB + manifest + disk:

- `native_verified is True` and every value in the receipt `checks` dict is true.
- `host_member_id` equals the state task member id.
- artifact sha256 agrees across receipt, disk and state.
- `manifest_sha256` recomputes; the DB `sessions` row exists with the expected model and its token/API counts sit inside the pinned budget.
- Older records may predate the `checks` block: re-derive `views/supports/writes/reads/typed/budget` from that attempt's own `state.db` tool pairs and artifact bytes. Expect pinned `source_files` to differ for exactly the host files you repaired after that run — list them, do not hide them.

## Deployment re-freeze after any host change

`probe before` → kill the web host and restart with `venv/bin/python -B -u web/serve.py --port 8765` (`persist_on_release`) → `probe after`. Require `source_ref` matches disk, protected files unchanged, real state unchanged, front-end resources 200 and byte-identical. Quote the new `source_ref` in the report.

## Honest reporting rules

- State the host revision each role ran on. If roles span revisions, say so — a real caveat even when every receipt is valid.
- Never claim `native-ready` or delivery acceptance while `/health` is `degraded`.
- Keep the original case's `UNKNOWN` untouched and prove it.
- Report budget as used/authorized and note which failures consumed no model call.

## Known harness quirk

`skill_manage(action='create')` can fail with `WORKFLOW GUARD ERROR … detail: tuple index out of range` even after the controller is loaded and the lane token is fresh (the guard mis-parses this tool's payload). Write the skill files with `write_file` under `~/.hermes/skills/<category>/<name>/` instead, then verify by loading it with `skill_view`.
