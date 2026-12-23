---
name: engineering-workflow-router
description: Route new or resumed work into fast/exploratory/lean/full lanes.
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, routing, classification, resume]
    related_skills: [fast-path-execution, exploratory-spike-execution, lean-disciplined-execution, design-spec]
---

# Engineering Workflow Router

## Role

Classify new work and resume existing work in all eight routes. The operator dispatches here; this router is not an execution controller. Select exactly one of the eight registered routes: `fast`, `exploratory`, `investigation`, `lean`, `full`, `hotfix`, `ai_release`, `audit`. Exactly one primary route is selected; additive implementation/AI/incident obligations are preserved.

## Canon Source

`workflow-shared-references/references/route-contracts.json`: classification policy, stages, modes and gate/exit truth. On genuine ambiguity only, read `workflow-shared-references/references/route-boundary-casebook.md`.

Classify in seconds, not by litigation. The table below is the whole decision procedure; three counterexamples cover the cases that used to trigger long debates:

| Signal | Route | Why not the neighbour |
|---|---|---|
| one prompt template edited in a release that ships AI behaviour | ai_release + implementation obligations | not lean: acceptance is probabilistic |
| one private variable renamed, single file | fast ultra-small | not lean: no acceptance risk, reversible |
| a known N+1 query with an obvious index fix | lean | not investigation: root cause is already known |

Default upward only when a *predicate* fails (unknown risk, unknown scope, high-risk surface), never because a case "feels important". Stop classifying once the route is selected; reclassify only on a material scope change.

## Enter When

New software work needs classification, or any recorded route resumes after interruption, drift, changed scope or a blocked gate.

## Mode Selection

New/unrouted → Classification. Previously routed fast/exploratory/investigation/lean/full/hotfix/ai_release/audit → Resume. Do not classify from the last capability name or bypass resume for fast.

## Classification

Apply JSON precedence and **complete predicates**, not first-keyword matching:

| Order | Route | Predicate and handoff |
|---|---|---|
| 1 | hotfix | Confirmed active SEV0/SEV1, mitigation underway, owner-authorized urgent narrow fix. `incident-response` confirms/stabilizes first; `hotfix-execution` implements. Unknown root cause needs incident diagnosis, not guessed hotfix authority. |
| 2 | ai_release | Production AI behavior change whose acceptance is probabilistic/model-mediated. `ai-product-release`; internal experiment is exploratory, deterministic code follows remaining predicates. |
| 3 | audit | Bounded read-only assessment; report/evidence/findings/handoff, no implementation authority. Select relevant audit capability after scope. |
| 4 | investigation | Concrete unknown root cause; diagnosis/report is the goal. `systematic-debugging`; accepted fixes become separately classified work. |
| 5 | exploratory | Learning/feasibility/runtime experiment is the goal, not production implementation. `exploratory-spike-execution`. Clear MVP loop with open styling remains lean. |
| 6 | fast | Narrow/local low-risk obvious outcome, cheaply reversible, ≤50 diff lines/≤3 files, no prohibited surface or hidden coupling; permission enforcer must confirm assessed semantics. `fast-path-execution`. |
| 7 | lean | Bounded non-trivial acceptance slice without broad architecture, contested authority or sequencing tradeoffs. `lean-disciplined-execution`. Canonical max_files=15 still applies to refactors. |
| 8 | full | Broad/multi-component, architecture/compatibility/security/migration tradeoffs, material authority/design gap or non-trivial sequencing. `design-spec` → `task-planning`. |

Fast predicate must fail when evidence/risk/scope is unknown; do not default unknowns to low risk. Lean predicate excludes full complexity, so precedence cannot swallow architecture work. File count constrains eligibility but never proves semantics.

### Outcome and Risk Basis

Classify from the business outcome and actual failure impact, with minimum sufficient evidence for acceptance and stop or rollback conditions for unsafe results, permission loss or drift. Reference existing authority/task evidence, not new report fields or a scoring system. Unknown impact is never safe by default; names, `.md` suffixes and copy/file counts do not prove semantic eligibility.

Distinguish modifying a tool from using a validated tool: the latter still needs target behavior, propagation and permissions assessed. Once classification has sufficient evidence, stop classifying; finish execution only at its lawful exit with registered gates satisfied. Reuse unchanged bound evidence rather than repeating checks solely for a phase change; required stage, permission, drift/freshness checks and lean/full independence remain intact.

### Mode and Overlay

- Fast `normal`: minimum L1. `ultra`: single-goal/single behavior unit, one conclusive local check, minimum L0; no default/config behavior change, ops signal, retry/fallback/idempotency, billing/migration, interpretive acceptance or hidden coupling. If ultra fails, assess normal fast separately rather than automatically leaving fast.
- `refactor`: explicit behavior-preserving/no-API-change authority plus structural acceptance, existing tests and a structured TDD waiver if applicable. Never silently skip spec/plan/independent/dual/final gates. Public API rename/deprecation is not pure refactor. Twenty-file restructuring exceeds lean's 15-file ceiling: full, or genuinely separately authorized bounded tasks — not artificial gate evasion.
- Hotfix production AI change (`production_ai_behavior_change: true`) retains AI eval, safety, data and rollout checks; urgency does not waive them. AI release preserves any needed implementation lane spec/plan/review obligations. No overlay erases previous authority, reviews or safety conditions.
- Sufficient explicit user/design authority is accepted without repetitive approval prompts. Scope/authority changes require repair; waiver must name the applicable rule, reason, accountable acceptance, limits and remediation as supported by that gate.

### Stage Checks

`lane_contract_validator.py --lane <route> --stage classification --git-diff [--mode <mode>]` checks present entry scope, not future deliverables. Before implementation use `--stage implementation`; before production release `--stage release`; before exit `--stage exit`. Their artifact requirements come from JSON. Unknown Git discovery fails bounded inference; include untracked/binary changes, never assume empty diff means zero scope.

## Resume Diagnosis — All Eight Routes

Read canonical artifact/revision, supersession, user/design approval, mode/waiver, plan/packet lineage, candidate identity, coverage, exact evidence and route-specific blockers. Check current truth, not checkpoint/HEAD alone. Then select the earliest unresolved gate:

| Route | Recover at |
|---|---|
| fast | eligibility/normal-ultra authority → fresh engagement if needed → bound local verification |
| exploratory | brief/no-brief authority → experiment/result evidence → keep/discard/next |
| investigation | diagnostic authority → evidence/report → separately authorized handoff |
| lean | spec-lite/approval → plan → independent-review → dual-review → final-verification |
| full | design/approval → plan/TDD-or-waiver → two independent reviews → dual-review → final-verification |
| hotfix | incident confirmation/owner/mitigation → brief/waiver → fix/review → L2 closeout → deployment/rollback with L4 verification (or explicit deferral) → 24h obligation |
| ai_release | eval → safety GO → data PASS/registered skip → rollout/monitoring → L4 |
| audit | read-only scope → evidence/findings → report → handoff; do not implement findings implicitly |

Missing/stale review starts at the corresponding review prerequisite, not dual-review by default; final evidence cannot borrow old candidate truth. Daily log/session search is optional context only when useful, not a mandatory extra call. Upgrades/downgrades preserve obligations and supersede old authority explicitly; terminal lane history requires a lawful new lane, not append-through termination.

## Output

Minimal selected route + classification evidence/state delta: `route`, `phase`, `active`, `blocked_by`, `next`. On resume-critical conflict also expose canonical artifact/revision, authority/approval state, superseded artifact and reviewed/current revision. Do not explain every rejected route.

## Pitfalls

1. Applying fast before diagnosis/exploration, or lean before actual full complexity.
2. Treating all refactors as lean regardless of file ceiling/API changes.
3. Resuming only four lanes or trusting a checkpoint COMPLETE/current HEAD as fresh exit evidence.
4. Requiring spec/plan/eval artifacts before classification can create them.
5. Incident severity bypassing router, or production AI release replacing deterministic implementation review.

## Do Not

- act as top-level controller or create a competing route canon
- classify already-routed work as new, erase obligations or resume from momentum
- preload shared bundles/helpers or repeat the canonical dispatch validation chain
- infer approval, waiver, mode or semantic eligibility from file names
- claim future gates satisfied because implementation is complete
