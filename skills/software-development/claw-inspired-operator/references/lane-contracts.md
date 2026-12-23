# Lane Contracts — JSON Projection

Unique machine truth: `workflow-shared-references/references/route-contracts.json`. This projection uses its route names, ordered gates, review counts and minimum levels. Markdown explanation cannot loosen checks. Classification precedence/resume and modes also live there.

## Stages and Authority

- classification: current scope/route eligibility; no future spec/plan/eval required.
- implementation: relevant spec/plan/incident brief and structured TDD waiver as applicable.
- release: eval/safety/data outputs for AI (including hotfix AI overlay), prior authority and deployment readiness.
- exit: explicit per-gate checks and candidate-bound evidence; task COMPLETE is not gate completion.
- Sufficient current user authority is canonical. Persist mode/approval/waiver; scope changes require repair, not repeated approval by habit.

## fast

Local, low-risk ≤50 diff lines/≤3 files with assessed acceptance/coupling. Normal L1; eligible ultra L0 forbids default changes and ops signals. permission_enforcer --auto conservatively denies semantic unknowns; controller assessment supplies explicit facts. No independent/dual/final gate load. Exit requires fast-verification.json, SATISFIED, correct mode/level, actual fingerprint and execution_ref.

**Ordered canonical gates:** `fast-path-execution`
**Independent reviewers:** 0; **dual roles:** none; **minimum final level:** L1.
**Exit:** inline self-verification SATISFIED at L1+ (L0 for ultra-small trivial change)

## exploratory

Bounded uncertainty reduction (canonical timebox/file ceiling). Full brief or explicit no-brief authority; exploratory-closeout.json requires experiment/result evidence, observed result/reason and timezone-aware ordered started_at/ended_at, never future-ended. Full-brief closeout additionally requires experiment/next/verdict; supplied execution_ref must validate. At or beyond the timebox, only INCONCLUSIVE with shortfall and explicit next/stop, never keep; no-brief does not waive evidence/time checks. Production implementation is separately classified and authorized, not an exploration closeout claim. 超时探索只能不确定收口，不能凭 keep 宣称验收。

**Ordered canonical gates:** `exploratory-spike-execution`
**Independent reviewers:** 0; **dual roles:** none; **minimum final level:** route-specific closeout.
**Exit:** explicit keep/discard/next decision with evidence

## investigation

Diagnosis-only; concrete unknown cause, evidence, finding/report and implementation handoff or no-change decision. investigation-closeout.json is required at exit, not before classification. Active serious incidents stabilize through incident-response before a fix is classified.

**Ordered canonical gates:** `systematic-debugging`
**Independent reviewers:** 0; **dual roles:** none; **minimum final level:** route-specific closeout.
**Exit:** diagnosis closeout with evidence and explicit implementation handoff or no-change decision

## lean

Bounded non-trivial scope, max_files=15. Spec-lite (or spec), plan and current acceptance authority precede implementation. One independent reviewer supplies all four classes; acceptance+quality consumes refs; separate delegated final verification. Refactor keeps structural acceptance/spec/plan and all review gates; TDD exception is structured, not assumed. Twenty-file refactor exceeds this ceiling.

**Ordered canonical gates:** `spec` → `plan` → `independent-review` → `dual-review` → `final-verification`
**Independent reviewers:** 1; **dual roles:** acceptance, quality; **minimum final level:** L2.
**Exit:** independent review PASS + dual-review PASS + final-verification SATISFIED at L2+

## full

Broad/architecture/authority/sequencing complexity. Approved design/spec → plan → TDD or applicable structured waiver → implementation → two distinct-primary-scope reviewers with cross-audit → acceptance+quality → separate delegated final verification. Spec-shortcut may compress deliberation with sufficient authority, not remove gates.

**Ordered canonical gates:** `design-spec` → `task-planning` → `independent-review` → `dual-review` → `final-verification`
**Independent reviewers:** 2; **dual roles:** acceptance, quality; **minimum final level:** L3.
**Exit:** all gates PASS + final-verification SATISFIED at L3+

## hotfix

Confirmed active SEV0/1, owner-authorized, mitigation underway and urgent narrow fix; router remains mandatory. incident.json binds ID/severity/confirmation/mitigation/owner, incident-brief.md supplies acceptance/rollback, explicit TDD waiver plus 24h obligation. dual-review remains; deployment.json binds DEPLOYED/fingerprint/deployment_ref/rollback_ref/execution_ref. regression-obligation.json has owner/task_ref/created_at/due_at≤24h and unexpired TRACKED or COMPLETE+execution_ref. The fix closes at L2; L4 belongs to the deploy (`deployment.production_verified`, or an explicit `l4_deferred` carried by the tracked 24h obligation), not to fix evidence and not to incident resolution. production_ai_behavior_change overlays all AI phase checks.

**Ordered canonical gates:** `incident-response` → `hotfix-execution` → `dual-review` → `final-verification`
**Independent reviewers:** 0; **dual roles:** acceptance, quality; **minimum final level:** L2 (L4 on the deploy).
**Exit:** dual-review PASS + final-verification SATISFIED at L2 + deploy verified at L4 (or explicit deferral) + 24h test obligation

## ai_release

Production probabilistic/model-mediated behavior: eval PASS/GO with execution_ref → safety explicit GO/PASS → data PASS or structured PASS-WITH-CONDITIONS (reason, accepted_by, remediation, due_at), or release-packet.json.data_quality={status:SKIPPED, reason:<nonempty>, no_data_artifacts_changed:true} → staged-rollout.json VERIFIED/fingerprint/rollout_ref/monitoring_ref/rollback_ref/execution_ref → L4. NO-GO/FAIL blocks. Preserve required implementation spec/plan/reviews; composite phases do not replace them. Ordering is a controller obligation, not timestamp reconstruction by validators.

**Ordered canonical gates:** `llm-evaluation` → `safety-gate` → `data-quality-review` → `staged-rollout` → `final-verification`
**Independent reviewers:** 0; **dual roles:** none; **minimum final level:** L4.
**Exit:** eval PASS + safety PASS + data quality PASS + rollout verified + final-verification SATISFIED at L4

## audit

Bounded read-only scope with report/findings/handoff. audit-report.json or registered Markdown headings Scope/Evidence/Findings/Handoff, all substantive; invalid JSON is not hidden by Markdown fallback. Exit requires a scope-bound source baseline: audit-scope.json candidate_root/paths/source_fingerprints_before (or the supported exact single-source report baseline). Scoped file edits/additions/deletions and symlink redirection fail; report scope must agree. Registered report/state/scratch exclusions and uncontrolled paths are not whole-tree protection. Report writes belong outside audited source. This is exit read-only detection, not OS write prevention or authenticated baseline identity. Accepted findings create separately classified implementation; no implementation permission from report delivery. 审计只读是退出时范围比对，不是 OS 写保护，报告不授权实现。

**Ordered canonical gates:** `audit-report`
**Independent reviewers:** 0; **dual roles:** none; **minimum final level:** route-specific closeout.
**Exit:** evidence-backed audit report with findings and handoff; no implementation authorization

## Execution References and Assurance

Compile/runtime review evidence needs `execution_refs.compile/runtime` or typed `evidence.<kind>.ref`. Resolve state-relative runner JSON: command nonempty argv list, integer exit_code=0, exact candidate_fingerprint, output_ref and output_sha256 matching real output bytes. Include substantive class summaries; identity/primary scope and parent spot-check still matter. Prose PASS, existence-only refs, or task flags are insufficient.

Local runner records/signatures/caches validate structure, content and candidate binding, not platform identity authentication or independently fetched deployment truth. Safety/data Markdown remains weaker declarative evidence; prefer structured bound evidence. TDD refs/waivers and refactor semantic claims do not themselves prove historical execution. State these limits rather than call them attestation.

## Additive Safety and Recovery

Exact overlays `doc-only`, `ops-change`, `perf-only`, `data-mutation` currently have `allowed_routes=[lean, full]`. They inherit the primary route's gates, review counts, stage readiness and Green minimum; neither fast nor audit becomes an implementation shortcut. Documentation adapts evidence but executable records remain required; skipping TDD needs the applicable structured waiver. Registry obligations are controller requirements, not automatic domain enforcement. 四种 overlay 继承主 route，不减门禁；模式注册不证明领域安全检查已执行。

Final-verification consumes `verification.json.green_contract_inputs`, state-relative executable test/workspace/baseline/recovery refs as applicable, and actually replays Green at the canonical required level. Stored COMPLETE/SATISFIED, lowered level or changed root/state/lane cannot substitute; `HERMES_FINAL_GREEN_REPLAY_ACTIVE` rejects recursive gate replay. 最终通过必须真实 Green 重放，不能只写 SATISFIED，也不能递归调用门禁自证。

Data mutation: dry-run, backup/rollback and before/after integrity evidence. Production ops: blast radius, baseline, canary/monitoring and rollback. Performance: measured baseline and same-workload comparison. Load relevant domain canon only at the boundary that needs it; these safety obligations do not become automatically enforced merely by being documented.

All eight lanes resume via router at earliest unresolved gate; preserve approvals, mode, waiver, scope and lineage. Forbidden fast surface/inconclusive evidence → reassess lean/full. Exploration/investigation/audit implementation is new authorized work, not a downgrade. Hotfix de-escalation preserves deployment/regression/AI obligations. Candidate edits invalidate reviews and final caches.

## Pitfalls

- Refactor mode does not waive the lean file ceiling, API boundary or review gates.
- Fast normal is not ultra; failing ultra does not automatically deny normal.
- Exit per-gate results come from `gate_checks`, never repeated task completion.
- Structured waiver is not unconditional PASS; disclose unsupported/expired/unresolved conditions.

## Do Not

- duplicate machine contract truth in an independently maintained table
- drop existing obligations while rerouting or resuming
- interpret local integrity metadata as platform attestation or release signoff
