# Acceptance Probes — Risk-Triggered

Probes are not a checklist to complete. Each row fires only when the change actually hits its
trigger; run at most **five** probes per review, and only a probe that maps to an acceptance
criterion or a declared high-risk surface may produce a **blocking** finding.

## How to select

1. Recover accepted criteria and original sources; keep assumptions separate. Identify affected business invariants across components as well as reviewed files.
2. Read the trigger column by affected invariant, not just diff filenames. For changed state, permissions, persistence or retries, choose one counterexample most likely to falsify correctness; execute it or cite an applicable already executed test rather than duplicate it.
3. Record the AC/invariant, command or execution reference, actual observation, revision and result/gap. Probes you did not run are not
   "unchecked obligations" — record `not triggered` with the reason (e.g. "no affected network/retry invariant").
4. Anything a probe suggests beyond the acceptance criteria is a **follow-up**, not a FAIL.

## Trigger table

| Trigger in the change | Probe | Blocking when |
|---|---|---|
| network/socket call | timeout + retry bound, resource cleanup on failure | an AC promises bounded latency, or the path can hang/leak |
| SQL / query builder | parameterization, no string-composed SQL | any user-controlled input reaches the query |
| concurrency, locks, shared state | idempotency, lock ordering, partial-write visibility | an AC covers concurrent use or data integrity |
| schema/data migration | dry-run on a copy, verified rollback | any production data path is touched |
| file/path input | traversal and symlink containment | a user-controlled path reaches the filesystem |
| new dependency or version bump | license, pinning, supply-chain surface | the AC or a security surface requires it |
| error paths added/changed | return values checked, errors surfaced not swallowed | the failure is user-visible business behaviour |
| resource allocation (files, connections, pools) | cleanup on success and on error | leaks would break an AC under sustained use |
| config/default change | backward compatibility with existing configs | existing deployments could change behaviour silently |
| state / permission / persistence / retry invariant | one strongest invalid-transition, unauthorized-actor, partial-save or repeated-side-effect counterexample; reuse applicable executed test | an accepted invariant or concrete security/data constraint is violated |
| user-facing journey / HTTP boundary | one executed whole journey with terminal business-state readback and overall AC/owner; starting state, success recognition and error recovery (or documented gap) | the AC depends on an integrated journey |
| generator/installer/synchronizer | `acceptance-boundary-probes.md` (rollback, containment, launcher execution) | the AC is lifecycle correctness |
| AI/model-mediated output | deterministic fixture plus a quality check | the AC depends on model output |
| logging/observability change | no secrets or PII in logs, enough context to debug | the AC covers operability |

## What stays unconditional

These are never optional and are already enforced elsewhere — do not re-run them as probes:

- acceptance criteria mapped to concrete evidence (dual-review acceptance step);
- runtime execution of the changed path (independent-review evidence class d);
- lint/type/secret/dependency checks (dual-review quality step 2a).

## Do not

- Turn a passing review into a list of "you could also…" demands for the implementer.
- Open new scope because a probe was cheap to run. New scope needs new authority.
- Mark a probe `FAIL` when its trigger was absent; record `not triggered` instead.
- Apply probes to unrelated invariants just to be thorough. An unchanged component participating in the affected journey is not unrelated merely because it is absent from the diff.
- Treat screenshots/trace, static coverage or a TODO/CRUD smoke as business terminal-state proof or commercial delivery.
