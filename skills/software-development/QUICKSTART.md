# 5-Minute Quickstart

## Enter once

```text
Load software-development; it delegates to the sole controller claw-inspired-operator.
Task: <requirement, scope, acceptance; include existing approval>
```

The entry is a signpost, the operator the sole controller, and `engineering-workflow-router` classifies/resumes all eight routes. Reuse sufficient existing authority. Pause only for real gaps, changed authority, blockers or truthful gate stops.

## Route guide

| Goal | Route | Lawful exit |
|---|---|---|
| Obvious local low-risk edit | fast | Normal inline L1 / eligible ultra inline L0; no independent/dual/final skill |
| Feasibility/learning | exploratory | Time-boxed evidence + keep/discard/next; explicit no-brief supported |
| Unknown root cause, diagnosis goal | investigation | Evidence, diagnosis, handoff/no-change decision |
| Read-only assessment | audit | scope/evidence/findings/handoff report |
| Bounded non-trivial implementation | lean | Short spec + plan → implement → 1 independent review → dual → independent final L2+ |
| Broad/architecture/material tradeoffs | full | Approved design + plan → implement → 2 independent cross-reviews → dual → independent final L3+ |
| Confirmed urgent SEV0/SEV1 fix | hotfix | Stabilize/authorize → narrow fix/review/deploy/L4 → 24h regression obligation |
| Production AI behavior change | ai_release | eval → safety → data → rollout → L4; preserve implementation gates |

Button text/config edits are not automatically fast/ultra: assessed semantics, risk and checks determine eligibility. TDD is the behavior-change default; waivers require explicit applicable records.

## Contract and evidence boundaries

Machine truth: `workflow-shared-references/references/route-contracts.json`. Apply complete predicates in precedence hotfix → ai_release → audit → investigation → exploratory → fast → lean → full. All eight routes resume through the same router.

Checks are staged: `classification` assesses present scope/authority without future spec/plan/eval evidence; `implementation`, `release`, and `exit` require only their registered stage evidence. Normal fast uses inline L1 / eligible ultra inline L0; neither loads independent-review, dual-review or final-verification. Lean/full preserve independent review (one/two reviewers), acceptance + quality dual-review, and a separately delegated final-verification (L2+/L3+).

Before source writes, follow the controller's **Tool Guard — Before Modification** (`claw-inspired-operator/SKILL.md`): actual `engage → record`, current root/session authority and fail-closed checks. Separately authorized external state-only review/verification evidence writes do not authorize source changes: reviewers/verifiers keep the candidate frozen and do not engage/record or compete for the implementer's source token. A refused evidence write is BLOCKED/NO VERDICT, not permission to switch tools or alter the guard/platform. A signed no-verify waiver is required for hook bypass; `--force` is not recovery. Local tokens/hashes do not prove native session binding or skill loading.

Events, recovery and archive tools are explicitly invoked local controls, not an asynchronous recovery service. Archive receipts bind checked evidence/digests and candidate lineage; a manifest alone is not acceptance. Load only the next needed reference; run expensive shared checks once and reuse fresh artifacts. CI de-duplication is not a measured token-billing reduction.

Current optimization candidate: implementation in progress, exact-candidate independent sign-off pending. Historical scores/tests are not current acceptance. See `workflow-pack-acceptance-suite/references/last-known-acceptance-status.md` and `METHODOLOGY.md`.

## Delivery readiness

- **Verify:** freeze current GREEN, accepted package/workspace/cross evidence and authentic historical baseline; full retains five canonical gates, two independent reviewers, acceptance/quality verdicts and independent L3. The independent verifier supplies replayable input metadata in verification.json (status INPUTS is not execution), plus their actual identity. Existing gate_enforcer.py with `--route full --candidate-root <absolute-root> --state-dir <state> --outputs <same-state> --verifier-id <actual-verifier> --json` executes native Green/gates once and emits verification.json, gate-results.json and gate-compliance.json. Only a valid actual result becomes COMPLETE. Outputs target bound external evidence or the canonical state, never source files/another state; evidence-write readiness remains required.
- **Compliance binding:** gate_compliance.py accepts `--candidate-root <absolute-root>` and optional `--lane-id`; only canonical `<root>/.hermes/state` supports root fallback. External state never guesses cwd; conflicting root/state/route/lane fails before execution. Its standalone invocation checks natively; do not append it or exit-validator after native final outputs solely to reproduce reports. The three-report invocation projects its own in-process result, not disk PASS/cache.
- **Archive:** only after exact-candidate verification PASS and archive-write readiness, invoke independent archive replay and read back its exact record/manifest. A new invocation replays natively; old receipts cannot skip it.
- **Commit → release:** require current verification/archive lineage, explicitly authorized Git/index scope and fresh high-impact root/session permission; verify the actual commit ID. Release additionally needs explicit target/intent, applicable release checks and terminal target readback. Missing permissions or lane events keep that stage BLOCKED; verified/archived is not committed/released. No guard, token, slim or hook bypass repairs readiness.

## Resume and advanced use

- Resume: say “continue the previous task”; inspect candidate, authority, mode/waiver and evidence freshness, then return to the earliest unresolved gate.
- Plan only: request Plan-Only through the entry; do not implement.
- Debug: provide symptoms/reproduction and whether diagnosis-only is wanted.
- Review: request bounded read-only assessment through the entry; findings do not authorize fixes.
- Parallel work: request `autonomous-multi-agent` through the entry. The parent decomposes/dispatches/collects/verifies within active runtime concurrency/depth; it is not a durable unattended service.
- Profile discovery/isolation: follow `INSTALL.md`; do not modify another profile without authority or paste secrets into chat.

Full reference: `README.md`; installation: `INSTALL.md`.
