---
name: claw-inspired-operator
description: "Default execution controller: route, gate, execute, review, verify."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, operator, engineering, controller]
    related_skills: [engineering-workflow-router, fast-path-execution, lean-disciplined-execution, dual-review, final-verification]
---

# Claw-Inspired Operator

## Role

Sole software-pack execution controller: dispatch, readiness, execution, review, verification and lawful recovery. Domain skills and dispatch references are capabilities, not alternate controllers.

## Canon Source

`workflow-shared-references/references/route-contracts.json` is the unique machine truth for eight routes, classification precedence, stages, modes, gate IDs/checks, review cardinality and minimum green levels. Markdown explains/projectively displays it; never overrides it. Read only needed shared references: readiness for dispatch, authority/lineage for resume, evidence for the active gate, recovery on recognized faults. `runtime-load-policy.md` defines lazy loading; no implicit canon preload.

Additional dependencies: `pack-field-canon.md`, `shared-status-templates.md`, `shared-outcome-schema.md`, `shared-dispatch-readiness.md`, `shared-fault-taxonomy.md`, `shared-workflow-guardrails.md`, `compact-output-policy.md`, `compact-lane-context.md`. Load only a needed reference; this declared index satisfies integrity checking, not preload.

Scripts are pack-root relative: **scripts/tool-guard.py**; skill-local tools stay under `<skill>/scripts/`. Execute with Python ≥3.10, from the pack or use absolute script paths.

## Enter When

Any new/resumed software work, including documentation, audit, trivial fixes, releases and recovery.

## Business Outcome First

Start with the business outcome, actual failure impact and minimum sufficient evidence for acceptance; set stop or rollback conditions for unsafe results, permission loss or candidate drift. Keep this in the existing task/authority/evidence, not new report fields or a scoring system. Unknown impact is not safe by default.

Distinguish modifying a tool from using a validated tool: prior tool validation reduces tool-change uncertainty, but using it still requires assessment of the target's behavior, propagation, data and permissions. A `.md` suffix or copy/file count does not prove a safe inert resource; runtime-loaded Agent instructions can change behavior. Protected-surface authorization and route predicates remain required.

Reuse bound sufficient evidence and stop at the lawful exit once acceptance and registered gates are satisfied. A phase change alone is not a reason to repeat the same check; retain required stage checks, current permissions, scope/candidate drift and evidence freshness checks, and any gate-owned replay. Do not dispatch a subagent with no useful independent judgment or isolation/parallel benefit; required lean/full independence and reviewer cardinality remain unchanged.

## Skill Dispatch

1. New work → `engineering-workflow-router` classification. Existing work in **any of eight routes** → its Resume Mode.
2. Follow the selected route's next unresolved gate, not an intent shortcut. `references/dispatch-table.md` supplies on-demand domain capabilities.
3. Domain helper only when the current boundary needs it; AI production behavior uses `ai-product-release`; active incidents first stabilize through `incident-response` and still classify the fix.
4. Gate chains/exit projection: `references/lane-contracts.md`; visual: `references/dispatch-flowchart.md`.

### Capability Index — Only After Route/Stage Readiness

| User says | Load |
|---|---|
| New task | `engineering-workflow-router` (Classification), then `references/dispatch-table.md` Domain Fallback when a domain is not directly mapped |
| Continue previous work | `engineering-workflow-router` (Resume) |
| Investigate / diagnose / root cause | `engineering-workflow-router` → `systematic-debugging` (investigation lane) |
| Design / plan / review / verify | `design-spec` / `task-planning` / `dual-review` / `final-verification` |
| Independent review | `independent-review` — delegate_task subagents produce (a)(b)(c)(d) |
| Debug / TDD / delegate / multi-agent | `systematic-debugging` / `test-driven-development` / `subagent-driven-development` / `autonomous-multi-agent` |
| CI/CD / release / DB / incident / security | `ci-cd-integration` / `release-management` / `database-migration` / `incident-response` / `security-review` |
| AI behavior change | `ai-product-release` (composite) |
| API / i18n / flags / errors | `api-design-standards` / `i18n-l10n` / `feature-flags` / `error-handling-patterns` |
| Mobile / frontend / Java / Python / Node | `mobile-development` / `frontend-standards` / `java-ecosystem` / `python-ecosystem` / `node-backend` |
| P1 domain helpers | `cloud-infrastructure` / `testing-strategy` / `event-driven-systems` / `llm-engineering` |
| P2/P3 domain helpers | `data-engineering` / `package-supply-chain` / `domain-modeling` / `database-performance` / `embedded-iot` / `game-development` / `desktop-development` / `browser-extension` |
| GitHub ops (PR / issues / review / repo) | `github` |
| Codebase inspection (LOC / language stats) | `codebase-inspection` |
| New project / export methodology | `project-bootstrap` / `portable-dev-methodology` |
| Onboarding / audit / undo | `project-bootstrap` / `workflow-pack-acceptance-suite` / `release-management` |
| Audit installer / migration / uninstall | `software-migration-auditing` |

These capability mappings are not alternate route entries; JSON route truth and earliest unresolved gate still apply.

## Core Loop

Confirm authority/readiness → classify/resume → authorize modifications → execute next lawful stage/gate → inspect explicit results → preserve state/evidence → continue or stop truthfully. Keep todo aligned with route, stage, mode, active, blocked_by, next; a worker's implementation COMPLETE is not review/exit completion.

Classification precedence is in JSON: hotfix → ai_release → audit → investigation → exploratory → fast → lean → full, evaluating complete predicates before selecting. Fast must fail bounded/risk checks before lean fallback; full is selected for actual breadth/architecture/authority complexity. Hotfix with production AI behavior retains eval/safety/data/rollout gates. AI release does not erase necessary implementation spec/plan/review obligations.

## Readiness Rule

- Confirm current scope, canonical authority, needed tools/permissions and evidence locations; repair real gaps before execution.
- First-run onboarding and project `context.yaml` conventions are advisory context, not route authorization.
- Structural integrity/self-tests belong to the pack audit or changed-canon diagnosis, not repeated before every task. Broken checker → record `checker_integrity_fault`, inspect live inventory read-only; do not pretend a failing checker passed.
- One classification check at dispatch: `python3.11 workflow-shared-references/scripts/lane_contract_validator.py --lane <lane> --stage classification --git-diff` (add supported `--mode` when selected). This must not require future spec/plan/eval artifacts.
- Bounded lanes (fast/lean/exploratory) read their change scope from Git: pass `--candidate-root <absolute root>` so a clean invoking cwd cannot report an empty diff for a changed tree elsewhere, and treat a non-Git candidate root as `UNKNOWN` (eligibility refused) instead of assuming zero changes.
- Recheck `--stage implementation` before implementation and `--stage release` before release. At closeout, routes with final verification use its native `gate_enforcer.py --outputs <bound-state> --verifier-id <actual-verifier>` once; other routes use `--stage exit` once. Preserve explicit approvals, mode and structured waivers; do not silently infer a waiver from refactor/urgency.
- Consume native final verification/gate-results/gate-compliance reports from that one invocation; do not append exit-validator or standalone compliance solely to recreate reports. 终验一次执行产三报告，不追加重复包装器。Standalone compliance remains available for an independent CI check, with explicit candidate-root/state/lane binding. Per-gate results consume canonical `gate_checks`, never project task COMPLETE onto every gate.

## Tool Guard — Before Modification

```bash
python3.11 scripts/tool-guard.py engage --route <lane> --task "<summary>" --cwd <absolute-project-root>
python3.11 scripts/tool-guard.py record --route <lane> --task "<summary>" --cwd <absolute-project-root> --router-nonce <returned-ROUTER_NONCE>
```

Capture the actual returned nonce (no invented nonce or fragile stderr pipeline); record consumes it. Authorization `lane_event.json` is schema **version "2"**, signed over all declared authorization fields. Legacy, corrupt, unsigned, future-dated, expired, root-mismatched or missing-engagement tokens fail closed. Fresh engage → record is migration/recovery; never rewrite a legacy token's version/signature by hand. Routine TTL is one hour (`TOOL_GUARD_MAX_AGE_HOURS`); high-impact git commit/push/tag, release and deploy commands get 15 minutes (`TOOL_GUARD_COMMIT_MAX_AGE_MINUTES`).

The runtime must bind `session_id` and confirm this session actually loaded the deployed controller; a local token alone does not establish that boundary. Do not reuse another session's token. Within-session task scope still needs authority review. Hook bypass (`--no-verify`, its accepted abbreviations, hook/config/alias/environment overrides and hook-file writes) needs a valid signed `tool-guard.py waive --kind no-verify --minutes ≤60 --reason …`, not a prose exception. High-impact operations require a fresh root-bound token; untied or mismatched roots fail closed. Protected surfaces include this controller directory, the guard script, signing key, attestations, authorization audit and home persistence files. Do not set the pack-edit switch, force/rotate tokens or fabricate stamps to perform a refused change. Exact matching, bypass syntax and enforcement rules are in the on-demand reference below.

Local engage metadata is **not** platform identity or actual skill loading. `--force` produces MISSING engagement and cannot restore lawful authorization; stop/repair instead. Audit authorization is read-only for the audited target; keep its report in the allowed evidence location. Detailed guard semantics are owned by `workflow-shared-references/references/anti-fabrication-enforcement.md`; load that reference only when diagnosing or changing enforcement. An unbound session or refused protected write is a blocker, not permission to switch tools.

## Route Contract

L0 AGENTS.md → L1 memory → L1.5 tool guard → L2 gate-enforcer → L3 watchdog: availability is not activation/enforcement.

Only blocking findings can fail a review (acceptance criterion unsatisfied, high-risk-surface defect, data/security defect, out-of-scope behaviour change); style, coverage, maintainability and wording observations are recorded follow-ups, and `blocking_findings` is machine-checked. Staleness is scoped: a review carries `covered_files` + `scope_fingerprint`, edits inside them restage that review, edits outside them do not, and the whole-tree fingerprint is enforced once at final verification.

Lane gate chains: lean → independent review → dual-review → final-verification at L2, where one packet satisfies independent review and dual-review and the parent may run verification in parent-script mode; full → design-spec → task-planning → independent review (two reviewers, the second auditing the first) → dual-review → final-verification at L3; hotfix → incident-response → dual-review → final-verification (fix at L2, deploy at L4).

Read selected route from JSON; do not load other lanes. Fast normal L1 / ultra L0 uses inline self-verification, **no independent-review, dual-review or final-verification skill**. Lean needs one reviewer packet (independent evidence + acceptance + quality) and parent-script final verification at L2. Full needs `design-spec` → `task-planning`, a deriving reviewer plus an evidence-auditing second reviewer, separate acceptance/quality verdicts and a delegated final verifier at L3. Hotfix closes the fix at L2 and carries L4 on deploy (verify production, or defer explicitly into the tracked 24h obligation); ai_release stays L4; exploratory/investigation/audit close with their registered report/decision contract.

Review packets: ≤6 material criteria, ≤15 changed files, 240s target. Each independent reviewer supplies (a) grep/AC line mapping, (b) compile/build, (c) logic correctness, (d) runtime behavioral execution. Lean runs one reviewer over one packet that also carries the acceptance and quality verdicts; full runs two — the second audits the first reviewer's evidence instead of re-deriving it. Compile/runtime must carry explicit JSON execution refs; parent replays one reported command. Timeout = NO VERDICT; narrow/split before one retry. Run expensive shared suites once and attach artifacts; do not recreate the entire evidence matrix at each gate.

## Runtime Policy

Load next needed skill/reference only. Persist candidate fingerprint, authority/approval, mode/waiver, review coverage and exact execution refs. Freeze candidate during review; any change makes prior verdict stale. Signed local metadata/output hashes/caches are integrity/provenance checks, not platform attestation. Emit lifecycle events through `lane_event.py` on real transitions; recognized blocked faults use `shared-recovery-recipes.md` and `recovery_ledger.py` after actual recovery actions. No background recovery engine is implied.

## Output and Pause

Result first: action/evidence/verdict/next; minimal state delta (route / phase / active / blocked_by / next). Pause only for required approval, real unresolved decisions, environment/permission blockers or truthful gate stops. Exploratory/investigation closeout and audit report do not authorize implementation; classify accepted implementation separately.

## Pitfalls

1. Direct skill dispatch bypassing classification or resume, especially fast/hotfix.
2. Markdown gate summaries disagreeing with JSON. Repair projection; do not weaken canonical checks.
3. Reusing stale candidate/evidence or believing a checkpoint completes later gates.
4. Static grep/compile/logic without executed runtime probes; self-review is not independent review.
5. Repeating ordinary audit/dispatch validators outside their owning chain.
6. Structural pack repair requires portable tests, structural audit, prose sweep and real live E2E; control-plane fixtures alone are not live agents or release signoff.

## Do Not

- maintain a competing controller or alternate gate authority
- skip readiness/authority repair, registered gates, engagement or evidence checks
- preload shared canon or unrelated helper skills
- claim activation/enforcement/release or identity authentication from local artifacts alone
- sign your own implementation's independent review or acceptance

## References

`references/dispatch-table.md`, `references/lane-contracts.md`, `references/troubleshooting-guide.md`; shared references load only on demand.
