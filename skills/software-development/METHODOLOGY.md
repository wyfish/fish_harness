# Workflow Methodology

## Authority and scope

`software-development` is the entry signpost; `claw-inspired-operator` is the sole execution controller. `engineering-workflow-router` classifies new work and resumes all eight routes. Domain skills provide capabilities, not competing entry points.

The machine authority is [route-contracts.json](workflow-shared-references/references/route-contracts.json). Its stages, gates, checks, modes and exit requirements override explanatory Markdown. Apply complete predicates in this order: hotfix → ai_release → audit → investigation → exploratory → fast → lean → full. Preserve incident/AI overlays and necessary implementation obligations.

## Progressive evidence

- `classification`: assess current authority, scope, risk and mode. Do not demand a future spec, plan, evaluation or release report.
- `implementation`: require the selected route's implementation authority/artifacts before modifying implementation.
- `release`: require applicable production evidence before deployment.
- `exit`: inspect actual gate results and candidate-bound closeout evidence. A task/checkpoint marked COMPLETE does not clear other gates.

Normal fast uses inline L1 verification; eligible ultra uses inline L0. Neither loads independent-review, dual-review or the final-verification skill. Lean requires one independent reviewer, acceptance/quality dual-review and separately delegated final verification at L2+. Full requires two distinct-scope independent cross-reviews, dual-review and separately delegated final verification at L3+. Hotfix and ai_release retain L4 production obligations. Exploratory and investigation close out with evidence/decision; audit delivers a read-only findings/handoff report. These outputs do not authorize implementation.

TDD is the behavior-change default. A behavior-preserving refactor is not an automatic waiver. Record applicable structured waiver/authority rather than silently dropping gates. Existing sufficient user authority is canonical; ask again only for a material gap/change.

## Local enforcement and evidence

Before project writes, follow the controller's **Tool Guard — Before Modification** (`claw-inspired-operator/SKILL.md`): actual `engage → record`, current root/session authority and fail-closed checks. A signed no-verify waiver is required for hook bypass; `--force` is not recovery. Local tokens/hashes do not prove native session binding or skill loading. Exact guard semantics are in the controller's on-demand enforcement reference.

This establishes local metadata integrity, not platform-authenticated identity or proof of skill loading. Likewise, execution/output hashes, candidate fingerprints, result caches and archive receipts do not prove platform attestation. Resolve execution references and replay reported commands. Freeze review candidates; later edits stale their verdicts.

Lifecycle events and recovery ledgers are explicitly invoked local tools. A recognized fault triggers a documented recovery action, recording and rerunning the blocked gate—not an autonomous background service. Archive publication must check bound gate/verification evidence, Green Contract replay, evidence digests and candidate stability; do not claim an unfinished owner implementation satisfies that contract. A manifest alone is not acceptance or a signed release.

## Demand-driven execution

Load only the selected lane and next required gate/reference. Keep detailed evidence in artifacts and emit minimal resumable state (`route`, `phase`, `active`, `blocked_by`, `next`). Run shared expensive suites once and reference current artifacts; repeat only for missing/conflicting/stale evidence or a required new check.

The canonical pack-local audit runner owns its constituent controls, including both Multi-Agent harnesses and the live-E2E freshness check. Do not invoke those again after that runner in CI. Portable, P0/release and controlled-external prose checks have distinct scopes. De-duplication and lazy loading are engineering mechanisms, not a measured token-billing reduction.

## Candidate status

See [last-known acceptance status](workflow-pack-acceptance-suite/references/last-known-acceptance-status.md). The optimization candidate is under implementation and awaits exact-candidate independent sign-off. Historical tests/scores/release notes are dated snapshots, not current acceptance, long-run stability, remote CI or commercial maturity.
