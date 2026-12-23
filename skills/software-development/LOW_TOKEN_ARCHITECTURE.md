# Low-Token Architecture

This pack aims to reduce repeated context by demand-driven loading, not merely shorter prose. No measured token-billing reduction is claimed.
It minimizes repeated workflow truth by assigning each layer one job and one canonical scope. It is not an asynchronous recovery service; runtime dispatch remains the executor.

## Design Goal

Preserve only the smallest truthful state needed for:
- lawful routing
- safe resume
- review and verification integrity
- artifact lineage and authority recovery

Do not spend tokens repeating stable context, paraphrasing user authority, or restating shared schema inside multiple skills.

## Authority and evidence boundary

Use `METHODOLOGY.md` for the stage/evidence explanation and
`workflow-shared-references/references/route-contracts.json` for machine truth.
The controller owns actual engagement, fail-closed authorization, signed waivers,
native-session limitations and route exits. Read only its next-needed reference;
this architecture document is not an alternate authorization or gate policy.
Candidate hashes/receipts and shorter files are not independent acceptance.

## Measurement, usage and price boundary

File UTF-8 bytes are a compression aid, not model tokens, provider usage or money.
The old 6,764-byte duplication baseline is historical; it proves no savings.
Keep **estimated** usage separate from **actual** provider-reported usage. A
currency estimate needs currency, a dated effective price source and applicable
input/output/cache rates; do not infer a bill from characters or an unused price.
A configured cost limit is not a hard provider token/currency cap unless real
blocking behavior is demonstrated. Local estimates do not establish that cap.

For a before/after comparison, use paired equivalent tasks and acceptance checks,
the same declared model/provider/settings and recorded usage source. Include all
retries, failed attempts, review rework and quality outcomes, not only the final
successful call. Record price provenance and uncertainty alongside usage.
Missing usage, effective pricing, retry/rework or quality data means **UNKNOWN**,
not zero cost or a saving. This document introduces no telemetry interface.

## Layer Responsibilities

### 1. Shared references
Shared references are the canonical source for reusable workflow truth.
They own:
- canonical field meanings
- shared status shapes
- outcome base-plus-delta structure
- pack-level guardrails
- lineage and supersession truth

Files:
- `workflow-shared-references/references/pack-field-canon.md`
- `workflow-shared-references/references/shared-status-templates.md`
- `workflow-shared-references/references/shared-outcome-schema.md`
- `workflow-shared-references/references/shared-workflow-guardrails.md`

Rule:
If a fact or field shape recurs across multiple skills, it belongs here first.

### 2. Operator and routers
The operator and routers decide route, next gate, and minimal resumable state.
They do not duplicate shared schema.
They should emit only the smallest routing or phase delta needed to continue safely.

Typical output:
- route
- phase
- active
- blocked_by
- next

Rule:
Operator/router text should classify and hand off, not re-explain the whole workflow.

### 3. Lane and gate skills
Lane and gate skills define local method and local truth only.
They may add gate-specific deltas, but should rely on shared references for common fields and compression rules.

They own things like:
- entry conditions
- local decision rules
- gate-local delta semantics
- lawful escalation conditions

They do not own:
- full outcome schema
- general low-token policy restatements
- duplicated shared status logic

Rule:
A skill should say what is unique about this gate, not repeat what is globally true.

### 4. Templates and artifacts
Templates capture artifact-local detail.
They may be more explicit than runtime status or outcome blocks, but they should still avoid restating shared schema rules.

They own:
- packet shape
- checklist shape
- review artifact capture
- verification mapping detail

Rule:
Templates may hold detailed evidence tables or packet fields, but shared references still own canonical meanings.

## Compression Model

The pack uses four compression principles:

1. Canonical truth appears once
- shared fields and shared escalation logic live in shared references
- other layers reference them instead of re-describing them

2. Default to base plus delta
- outcome reporting starts from shared base fields
- each gate adds only the local delta required for truthful handoff

3. Prefer targeted repair over replacement
- repair only missing, stale, conflicting, or non-dispatchable truth
- do not regenerate a second normalized artifact when canonical input already exists

4. Keep detail in the artifact, not in controller chatter
- detailed acceptance mapping stays in verification artifacts
- detailed review content stays in review packets
- status and outcome layers keep only resume-grade truth

## Why This Is Low-Token

These mechanisms target repeated context and maintenance duplication; they are not a token-billing benchmark. Sources of avoidable expansion include:
- repeated restatement of workflow rules
- duplicated field lists across skills
- paraphrasing user-provided authority into controller-authored prose
- replaying artifact detail inside status or outcome summaries
- replacing targeted repair with full rewritten summaries

Intended effects (not a measured cost claim):
- fewer repeated tokens
- smaller resumable outputs
- lower maintenance duplication
- less drift between shared rules and local skills

## Authoring Rules For Future Changes

When adding or editing a skill or template:

1. Check shared references first
- if the field, rule, or compression logic already exists there, reference it instead of restating it

2. Keep skill text gate-local
- add only local method, local decision rules, and local delta semantics

3. Keep templates artifact-local
- include detail only if the artifact itself needs it for review, verification, or resume truth

4. Do not create a second canon
- never let a skill become a parallel source for shared outcome fields, status escalation, or pack-wide guardrails

5. Expand only for truth preservation
- if a shorter block preserves lawful routing, resumability, evidence truth, and lineage truth, prefer the shorter block

## Failure Smells

A change is probably breaking the low-token architecture if it does any of these:
- repeats shared outcome fields inside multiple skills
- restates shared status escalation rules in local prose
- rewrites user-provided authority into a second planner/controller version without new truth
- duplicates artifact detail in status or outcome output
- adds broad narrative explanation where a small delta or canonical field would suffice

## Short Test

The pack remains low-token if all are true:
- shared truth still has one canonical home
- each skill still keeps only local delta and method
- templates still hold artifact detail without becoming a second schema layer
- status and outcome outputs still preserve resume truth with the smallest lawful shape
