## Route upgrade lineage canon

When route or planning authority changes materially, exactly one artifact chain remains canonical for execution authority.

Rules:
- `fast` packet or summary may authorize only fast execution while the route remains `fast`
- when route upgrades from `fast` to `lean`, the current lean spec/plan authority supersedes prior fast execution authority
- when route upgrades from `lean` to `full`, the approved design artifact supersedes prior lean execution authority until planning truth is rebuilt from that design
- when replanning materially changes task boundaries, the latest canonical plan revision supersedes older plan revisions and any execution packets based on them become `superseded_packet` until explicitly revalidated
- superseded artifacts may remain as historical evidence, but they are not current execution authority
- a future resume must be able to recover, preferably from canonical fields alone: current canonical artifact, current canonical revision, what it superseded, and whether any older review or execution packet still requires remap or revalidation

Minimum lineage truth when supersession matters:
- `canonical_artifact: <fast packet | lean spec | plan | design>`
- `canonical_revision: <current revision or pointer>`
- `supersedes: <prior artifact/revision or none>`
- `authority_status: <current | superseded | evidence-only>`

Execution consequence:
- do not continue implementation, review carry-forward, or verification mapping from a superseded artifact unless explicit remap or revalidation restores authority truth

## Authority and approval source canon

Use authority and approval fields when a future session, reviewer, or auditor must know who or what authorized the current route, design, plan, or release.

Fields:
- `authority_source: <user_request | issue_authority | approved_design | accepted_plan | project_policy | incident_commander | release_owner | prior_canonical_artifact>`
- `authority_revision: <message id | issue id | spec revision | plan revision | commit | policy version | none>`
- `approval_source: <explicit_user_approval | issue_authority | prior_accepted_plan | delegated_project_policy | incident_commander | release_owner | not_required_for_fast>`
- `approval_state: <current | stale | not_required>`

Rules:
- use `not_required_for_fast` only while the task remains truthfully fast and no prior stricter gate has created approval obligations
- use `explicit_user_approval` when the user explicitly says to proceed, approves a spec, or accepts a task plan
- use `issue_authority` when an issue, ticket, or PR description provides stable accepted scope and acceptance criteria
- use `prior_accepted_plan` only when the plan still matches current scope, code revision, and acceptance basis
- use `delegated_project_policy` only when a documented project/team policy grants standing approval for this class of change
- if the authorized artifact is materially edited, set `approval_state: stale` before planning or broad continuation
- surface these fields only when they affect gate truth, resume truth, auditability, or commercial evidence; do not add them ceremonially to ultra-small fast output

## Acceptance lineage naming canon

Use acceptance and coverage naming consistently so review and verification can stay compact without ambiguity.

Rules:
- `acceptance_slice_id` names the canonical acceptance slice at spec or planning authority level
- `acceptance_slice_ref` points to that slice from a downstream task, review, or verification artifact
- use `acceptance_slice_id` when defining or normalizing the slice; use `acceptance_slice_ref` when reusing an already-defined slice
- `reviewed_scope` names the exact boundary a review verdict covers; it is a review-boundary label, not a restatement of full acceptance
- `verified_scope` names the exact boundary final verification is claiming about; it is a verification-boundary label, not a replay of task-plan or review prose
- when one acceptance slice flows through task, review, and verification unchanged, keep the same slice identifier and reuse it by reference instead of renaming it per gate
- do not use `reviewed_scope` or `verified_scope` as substitutes for missing acceptance lineage when an `acceptance_slice_ref` can preserve that truth more compactly

## Resume stress escalation hard rule

Do not use the compact block when any of the following are true:
- `approval_state: stale` or `reapproval required`
- required review coverage is missing, stale, conflicted, or remap-required
- `packet_basis_revision` does not match the canonical spec/plan revision
- `reviewed_revision` does not match the current revision for the claimed reviewed scope
- acceptance-to-evidence mapping is conflicted, unknown, or insufficient for the active gate
- artifact lineage, supersession, or canonical authority cannot be recovered from the compact block alone

In those cases, use the smallest shared stress/resume or gate-specific expansion that restores resume truth without transcript archaeology.

## Resume conflict value canon

Prefer the smallest truthful canonical values that preserve repair semantics across resume, review, and verification.

Rules:
- `resume_state` may use `gate_repair_required` or `conflicted` as the default compact canon
- when the active problem is cross-artifact disagreement, scope mismatch, stale approval plus divergent implementation, or other multi-signal inconsistency, `resume_state: conflicted` is preferred over composing a longer prose explanation
- `canonical_outcome` is optional and should appear only when the current canonical state cannot be recovered safely from artifact/revision fields alone
- preferred `canonical_outcome` values are:
  - `aligned`
  - `needs_reconciliation`
  - `implementation_recommended`
- `evidence_status` may use `sufficient`, `insufficient`, or `conflicted`
- `approval_state` may use `current`, `stale`, or `not_required`
- surface `approval_state` whenever approval truth is resume-critical and a smaller block would otherwise hide stale approval state
- prefer `approval_state: stale` when prior approval existed but can no longer safely authorize continuation
- prefer `approval_state: stale` when a fresh user/design decision is needed before the next lawful gate can proceed
- prefer `evidence_status: insufficient` when some evidence exists but it is not enough to support the active gate verdict
- prefer `conflicted` when evidence points in multiple directions but adequacy is not the main problem
- prefer `conflicted` when evidence directly disagrees about the same acceptance or completion claim

## Exploratory reroute-ready hold canon

Use a compact exploratory hold state when exploratory work has already answered the primary question strongly enough to justify implementation, but reroute authority has not yet been exercised.

Rules:
- if the primary exploratory question is answered and the result recommends implementation, do not continue to present the main question as still unresolved
- in this state, keep `route: exploratory` only as a temporary hold, not as proof that exploratory uncertainty remains the main unresolved issue
- prefer `canonical_outcome: implementation_recommended` when the exploration result already justifies a move to `lean` or `full`
- prefer `blocked_by: user_decision_hold` when the user is deliberately delaying reroute despite adequate exploratory evidence
- prefer `next: approve lean/full reroute` or `next: define a new bounded follow-up exploratory question`
- any continued exploratory work after this point must be framed as a new or narrower follow-up question, not as repetition of the already-answered primary question

## Routing domain escalation canon

Use this marker when the router keeps a bounded lane for work whose domain has no dedicated skill.

Fields:
- `domain_escalation: <unknown | cross_domain | none>`

Rules:
- `unknown` accompanies a `lean` route whose domain skill does not exist yet: the spec-lite plus task decomposition carry the bounded work, and no unrelated domain skill is force-loaded
- escalate to `full` with `design-spec` when the unknown domain turns out to carry architecture, migration, security, or release impact; record the unresolved domain as a readiness risk instead of leaving `unknown` in place
- `cross_domain` marks work that genuinely spans two or more domain skills; keep one canonical plan and one review boundary
- never let `domain_escalation` stand in for classification: the route predicates in `route-contracts.json` still decide the lane, and this marker is informational state that resume and review read
- no validator enforces this field, so a resume that contradicts it must repair the state rather than assume the marker was checked
