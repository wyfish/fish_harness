# Workflow Enforcement Maturity Audit

Use when reviewing a project/profile generator that claims an engineering workflow is available, automatic, mandatory, or enforced.

## Five-level classification

Classify every control independently:

1. **installed** — files/configuration were copied or created.
2. **discoverable** — the runtime can enumerate or resolve the control from the target profile/project.
3. **executable** — its script/tool entry point can run successfully in the target environment.
4. **enabled** — it is wired into the normal path: hook installed, mandate actually injected, scheduler active, or operator automatically entered.
5. **enforced** — a negative bypass attempt is blocked or reliably detected; prose and empty scaffolding do not qualify.

Never infer a later level from an earlier one. A copied skill pack is not automatically loaded; an executable enforcer is not an installed hook; a watchdog script is not an active watchdog.

## Required runtime probes

Inspect actual target state, not only source docs or historical evidence:

- **Entry/operator:** enumerate target-profile skills, resolve the root entry and operator, and execute the pack's reference/integrity checker.
- **L0 project/session policy:** inspect the actual auto-loaded `AGENTS.md` content. Mere file existence is insufficient; it must contain the workflow mandate claimed.
- **L1 memory mandate:** inspect the target profile's live memory/config injection source. Exclude matches found only in copied documentation, request dumps, caches, or old session transcripts.
- **L2 gate-enforcer:** where the control is claimed, run `gate_enforcer.py` from CI or explicitly against the candidate, and require nonzero/blocking behavior on a negative fixture. The pack ships no git commit hook, so any repository `.git/hooks/pre-commit` is user- or third-party-installed: classify it as such, never as shipped enforcement.
- **L3 watchdog:** inspect the live scheduler record. Require `enabled`, recurring schedule, correct project `workdir`/state path, and a successful representative run. A disabled, one-shot, failed, or workdir-less job is not enabled or enforced.
- **Behavioral gates:** distinguish instructions saying independent review/final verification "MUST" occur from durable evidence that the calls and required scripts actually ran for the candidate revision.

Prefer isolated HOME/temp projects for generator tests. Preserve the user's real profiles, hooks, cron jobs, and repository state.

## Verdict rule

Separate these questions:

- **Implementation/compatibility:** do new-project and legacy-project paths work?
- **Capability:** is the workflow installed, discoverable, and executable?
- **Automatic compliance:** is it enabled and enforced against bypass?
- **Acceptance completeness:** did every AC, including independent evidence requirements, pass on the exact candidate?

If the user asks **“能否完整自动遵守 / is complete automatic compliance guaranteed?”**, answer **NO / FAIL** whenever any required enforcement layer is not enabled and bypass-tested. Correctly disclosing that L0–L3 are not auto-enabled is honest scope documentation, but it does not convert the answer to PASS.

A repository may therefore have:

- new-project compatibility: PASS;
- legacy-project compatibility: PASS;
- workflow capability: PASS through executable;
- complete automatic compliance: FAIL;
- overall acceptance: FAIL if complete automatic compliance is an AC;
- overall acceptance: `COMPLETE-WITH-DISCLOSED-LIMITATION` only when the accepted AC explicitly requires capability plus truthful reporting of enforcement maturity, rather than complete automatic enforcement. This is candidate-scope completion, not release sign-off.

Do not collapse capability and enforcement into one result. If an AC asks whether enforcement layers are installed **or explicitly reported**, map it as `capability PASS / complete automatic enforcement FAIL (disclosed)` rather than falsely claiming full enforcement.

Treat workspace/pack structural scores separately from the candidate's code verdict. A known, pre-existing global skill island may be disclosed as out of scope only when evidence proves the candidate did not introduce or modify it. Preserve the exact score (for example `7/9`); never round, normalize, or report it as `9/9` merely because candidate-scoped checks passed.

## Reporting shape

Provide:

1. explicit overall `PASS` or `FAIL` first;
2. AC-by-AC implementation and test line mapping;
3. real syntax/compile commands and exit results;
4. logic review of ownership, preservation, rollback, fail-closed behavior, and exit propagation;
5. real runtime matrix for new and legacy projects;
6. an `installed → discoverable → executable → enabled → enforced` table;
7. direct answer to the user's natural-language question;
8. P0/P1 findings and evidence gaps.

Do not let an aggregate green test suite, a previous review artifact, or boundary disclosure override a failed required acceptance criterion.