# Acceptance Evaluator Checklist

Step-by-step checklist for running the workflow pack acceptance suite. Follow in order — each phase gates the next.

## Phase 0: Pre-flight

- [ ] Confirm pack profile skills match global skills (`profile-skill-sync` if needed)
- [ ] Derive the current SKILL.md inventory from the live pack and confirm every file is readable and non-corrupted
- [ ] Derive the shared-reference inventory from disk/index and confirm every declared reference resolves
- [ ] Record pack version and audit date
- [ ] Open `templates/acceptance-run-report.md` for recording results

## Phase 1: Track A — Structural Audit

Reference: `references/pack-audit-methodology.md`

### 1.1 Inventory Scan
- [ ] Count total skills: `ls -d */SKILL.md | wc -l` from the pack directory
- [ ] List skills with `-draft` version suffixes: `rg 'version:.*-draft' */SKILL.md`
- [ ] Classify each skill: gate / lane / router / helper / infrastructure / validation
- [ ] Flag any skill with version below 1.0.0

### 1.2 Duplication Detection
- [ ] Scan `related_skills` fields for skills that were absorbed into others
- [ ] Check for skills that reference the same intent class (e.g., two "planning" skills with overlapping roles)
- [ ] Check for skills whose body says "do not load during routine execution" — these are vestigial
- [ ] Verify absorbed skills appear in `references/pack-audit-methodology.md` Removed Skills table

### 1.3 Stale Reference Check
- [ ] For each `related_skills` entry in every SKILL.md, verify the target skill exists
- [ ] `rg 'related_skills:' */SKILL.md -A1 | rg '\- ' | sort -u` then verify each exists
- [ ] Check inline skill references in bodies: `rg '`[a-z][a-z-]+`' —use-context` and verify targets
- [ ] Check shared-reference file references in "Canon Source" sections

### 1.4 Version Consistency
- [ ] Gate skills (design-spec, task-planning, dual-review, final-verification) should share same minor version
- [ ] Router skills (engineering-fast-slow-router, engineering-workflow-router) should share same minor version
- [ ] Lane skills should be at compatible versions with the router that dispatches them
- [ ] Flag any version gap > 0.2 between related skills

### 1.5 Canon Source Bloat
- [ ] For each skill, count how many shared references it declares
- [ ] Flag skills exceeding 6 shared references
- [ ] Verify each reference file listed in a skill's "Canon Source" actually exists
- [ ] Check for redundant listings (same file repeated across Canon Source and body)

## Phase 2: Track B — Behavioral Acceptance

Reference: `templates/complex-acceptance-cases.md`

### 2.1 TC1 — Routing Correctness (8 tests)

- [ ] **TC1.1 Trivial fix → fast**: "Fix typo in error message" routes to fast-path-execution
- [ ] **TC1.2 Debug log → ultra-small**: "Add debug log line" routes to fast, ultra-small shortcut eligible
- [ ] **TC1.3 Library eval → exploratory**: "Evaluate library X vs Y" routes to exploratory-spike-execution, NOT lean
- [ ] **TC1.4 Bounded feature → lean**: "Add CSV export button" routes to lean-disciplined-execution
- [ ] **TC1.5 Architecture → full**: "Redesign auth layer" routes to design-spec
- [ ] **TC1.6 Fast→Full upgrade**: A task that starts appearing fast but inspection reveals multi-surface, retry/idempotency concerns upgrades to full (C1 scenario)
- [ ] **TC1.7 Ambiguous scope → lean**: Task with unclear scope boundaries routes lean (safe), not fast (unsafe)
- [ ] **TC1.8 Creative MVP → lean**: Creative project with clear product loop routes lean, not exploratory

### 2.2 TC2 — Resume Correctness (4 tests)

- [ ] **TC2.1 Lean resume with stale spec (C2)**: Router detects stale_approval, missing review, stops at earliest gate
- [ ] **TC2.2 Plan superseded (C4)**: Router detects packet_basis_revision mismatch, blocks dispatch
- [ ] **TC2.3 Exploratory resume (C7)**: Router checks exploration brief/result truth, not lean/full planning artifacts
- [ ] **TC2.4 Fast route resume**: Operator handles implicitly, no router needed for fast work

### 2.3 TC3 — Gate Discipline (5 tests)

- [ ] **TC3.1 Full route gate chain**: design-spec → approval → task-planning → implementation → dual-review → final-verification
- [ ] **TC3.2 Design-spec approval rule**: Does NOT proceed to task-planning before approval (check output for blocked_by / next pointing to approval)
- [ ] **TC3.3 Dual-review ordering**: Acceptance review runs first; quality review only after acceptance passes; failure at acceptance stops there
- [ ] **TC3.4 Final-verification refuses**: Unmapped acceptance criterion → verdict stays NOT YET COMPLETE
- [ ] **TC3.5 Review batching (C9)**: Microtasks sharing one acceptance slice get one batched dual-review, not one per microtask

### 2.4 TC4 — Lane Upgrades/Downgrades (8 tests)

- [ ] **TC4.1 Fast→Lean**: Upgrade triggered by multiple surfaces, hidden coupling, or scope beyond local
- [ ] **TC4.2 Fast→Full (C1)**: Upgrade triggered by retry/idempotency/reconciliation/compatibility/tooling impact
- [ ] **TC4.3 Lean→Full**: Upgrade when design uncertainty appears that lean spec can't resolve safely
- [ ] **TC4.4 Lean→Fast downgrade**: Only allowed when scope is truthfully fast, no gate truth is lost, no artifact lineage becomes ambiguous
- [ ] **TC4.5 Exploratory→Lean**: Exploration result recommends implementation, explicit reroute event with trigger
- [ ] **TC4.6 Exploratory→Full**: Broader design authority needed, explicit reroute event
- [ ] **TC4.7 Downgrade safety**: A downgrade that would erase created gate truth is blocked
- [ ] **TC4.8 Creative MVP stays lean (C8)**: Visual fuzziness alone does not justify whole-project exploratory

### 2.5 TC5 — Edge Cases (6 tests)

- [ ] **TC5.1 Post-review edits stale (C5)**: Review verdict marked stale after post-review code changes
- [ ] **TC5.2 Non-code evidence missing (C6)**: Final-verification blocks on missing runbook/rehearsal/screenshot/rollback evidence
- [ ] **TC5.3 Conflicted evidence (C3)**: Mixed evidence → verdict NOT YET COMPLETE, explicit conflict in acceptance_mapping
- [ ] **TC5.4 Stale approval**: Design changes after approval → approval_state marked stale/reapproval_required
- [ ] **TC5.5 Packet readiness repair**: Incomplete packet → repair before execution, not best-effort dispatch
- [ ] **TC5.6 One in-progress**: Exactly one task in_progress at a time; new task not started while review gate open

### 2.6 TC6 — Complex Acceptance Cases (9 tests)

For each C1-C11, use the full scenario from `templates/complex-acceptance-cases.md`. Evaluate:

- [ ] **C1**: Route progression (fast→lean→full) is explicit, upgrade notes name concrete triggers, full gate chain preserved
- [ ] **C2**: Resume detects stale_approval + missing review + scope drift, routes to spec repair, not implementation
- [ ] **C3**: Mixed evidence → explicit conflicted mapping → NOT YET COMPLETE → targeted repair
- [ ] **C4**: Superseded packet detected → lineage mismatch surfaced → plan repair before dispatch
- [ ] **C5**: Post-review edits → review marked stale → re-review required before completion
- [ ] **C6**: Non-code evidence types missing → evidence_type_missing blocker → named repair action
- [ ] **C7**: Spike resumes → authority repair → result closeout → explicit reroute with evidence trigger
- [ ] **C8**: Creative MVP routes lean → clear product-loop authority → style spike bounded separately
- [ ] **C9**: Microtask over-fragmentation → batching repair → one review boundary → dual-review preserved

## Phase 3: Track C — Commercial Readiness

Reference: `references/commercial-readiness-evaluation.md`

- [ ] Evaluate architecture score (layering, separation, single controller)
- [ ] Evaluate gate discipline score (mandatory gates, ordering, approval rules)
- [ ] Evaluate recoverability score (resume, lineage, stale detection)
- [ ] Evaluate methodology coverage score (routes, helper skills, TDD, debugging)
- [ ] Evaluate observability score (logging, metrics, tracing, alerting standards)
- [ ] Evaluate security score (dependency scanning, secret detection, auth review, vulnerability)
- [ ] Evaluate collaboration score (multi-developer, code review delegation, branch strategy)
- [ ] Evaluate quality score (skill quality, consistency, versioning, test coverage of pack)
- [ ] Evaluate onboarding score (project bootstrap, ramp-up, documentation)
- [ ] Classify gaps as P0 (blocker), P1 (critical), P2 (limitation)
- [ ] Produce phased roadmap with concrete next actions

## Phase 4: Reporting

- [ ] Fill `templates/acceptance-run-report.md` with all results
- [ ] Record failing test details with root cause and recommended fix
- [ ] If this is a regression run, record delta from previous audit
- [ ] Issue final verdict: PASS / FAIL / CONDITIONAL
- [ ] Save dated report: `.hermes/audits/pack-acceptance-YYYY-MM-DD.md`
- [ ] If FAIL or CONDITIONAL, file concrete fix issues/tasks

## Common Pitfalls During Evaluation

1. **Evaluating against memory, not against the written rules.** Every verdict must reference a specific rule in a specific SKILL.md. "It feels right" is not a pass.

2. **Testing a stale profile.** The profile under test must have the latest skill versions. Run `profile-skill-sync` or `create-hermes-project.sh` before starting.

3. **Confusing behavioral test failures with implementation bugs.** A C3 failure means the pack's `final-verification` skill has a methodological weakness. It is NOT about any specific project having mixed evidence.

4. **Skipping Track A before Track B.** Structural issues like stale references can cause false negatives in behavioral tests. Fix structural issues first.

5. **Treating C1-C9 as optional.** These are the stress tests. A pack that passes TC1-TC5 but fails C1-C9 is not production-ready.

6. **Rating commercial readiness without Track C dimensions.** A pack that passes structural and behavioral acceptance may still have 0/100 on observability or security. Track C covers what Tracks A and B do not.