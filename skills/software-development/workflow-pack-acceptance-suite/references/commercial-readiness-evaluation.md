# Commercial Readiness Evaluation Framework

Evaluate a software-development skill pack across 9 dimensions. Each dimension receives a 0-100 score and gap classification (P0/P1/P2). Produces a phased roadmap for reaching commercial readiness.

## Quick Reference

| Score | Meaning |
|-------|---------|
| 90-100 | Commercial-grade. No material gaps. |
| 75-89 | Near commercial. Minor gaps, can ship with caveats. |
| 50-74 | Production-capable for internal teams. Not yet commercial. |
| 25-49 | Development-grade. Needs significant work. |
| 0-24 | Missing or placeholder. |

| Priority | Definition |
|----------|------------|
| P0 | Blocker — cannot ship to external teams without this |
| P1 | Critical gap — severely weakens commercial value |
| P2 | Limitation — restricts scale or specific use cases |

---

## Dimension 1: Architecture (weight: 15%)

Evaluate structural integrity of the pack.

**Sub-dimensions:**
- Controller singularity: Is there exactly one execution controller?
- Router separation: Are new-work routing and resume routing cleanly separated?
- Lane clarity: Are execution lanes (fast/exploratory/investigation/lean/full/hotfix/ai_release/audit) distinct and non-overlapping?
- Gate chain: Is the gate progression (spec→plan→review→verify) mandatory and ordered?
- Shared canon: Is there a single source of truth for shared definitions?

**Scoring:**
- 90-100: Single controller, separated routers, distinct lanes, mandatory gates, shared canon with no field divergence
- 75-89: Minor structural issues (one lane with ambiguous entry conditions, shared canon slightly stale)
- 50-74: Multiple controllers or routers with overlapping roles, lanes that blur
- 25-49: Contradictory rules across skills, no shared canon
- 0-24: No discernible architecture

---

## Dimension 2: Gate Discipline (weight: 15%)

Evaluate whether mandatory gates are actually enforced.

**Sub-dimensions:**
- Approval gate: Does design-spec block progression until approval?
- Dual review ordering: Acceptance review first, quality review second?
- Final verification rigor: Does it refuse unmapped acceptance criteria?
- TDD enforcement: Is RED-before-GREEN required for behavior-changing work?
- Review freshness: Are post-review edits detected and review marked stale?

**Scoring:**
- 90-100: All gates enforced with explicit pass/fail, stale detection, waiver rules
- 75-89: Gates exist but some edge cases allow skipping (ultra-small shortcut missing review)
- 50-74: Gates are advisory rather than mandatory
- 25-49: Gates exist only as conventions, not enforced in flow
- 0-24: No gates

---

## Dimension 3: Recoverability (weight: 10%)

Evaluate ability to resume work after interruption.

**Sub-dimensions:**
- Artifact persistence: Are design specs, plans, review outcomes persisted?
- Resume routing: Does the resume router find the earliest unresolved gate?
- Stale detection: Are stale approvals, superseded packets, and stale reviews detected?
- Lineage tracking: Can you trace back from current revision to canonical artifact?
- Conflict resolution: Can mixed evidence and conflicted state be surfaced?

**Scoring:**
- 90-100: Full artifact chain recoverable, stale/conflict detection comprehensive, resume router functional
- 75-89: Most artifacts recoverable, stale detection covers major cases, resume works for happy paths
- 50-74: Artifacts exist but lineage is fuzzy, stale detection partial
- 25-49: Artifacts are session-only, no resume support
- 0-24: No persistence

---

## Dimension 4: Methodology Coverage (weight: 15%)

Evaluate breadth of covered development activities.

**Sub-dimensions:**
- Execution lanes: Are fast/exploratory/investigation/lean/full/hotfix/ai_release/audit all implemented?
- Testing: TDD covered? Performance/load testing? E2E testing? Contract testing?
- Debugging: Systematic debugging covered? Language-specific debuggers?
- Code review: Pre-commit review? Security-focused review? Reviewer delegation?
- Planning: Both lightweight and full planning?
- Spike/exploration: Time-boxed experiments with keep/discard decisions?

**Scoring:**
- 90-100: All lanes, comprehensive testing (unit + integration + E2E + perf), multi-language debuggers, security review
- 75-89: All lanes, TDD, systematic debugging, code review — but missing E2E/perf/security review depth
- 50-74: Core lanes present, basic TDD and debugging, but gaps in testing methodology
- 25-49: Partial lane coverage, minimal testing guidance
- 0-24: Single lane, no testing methodology

---

## Dimension 5: Observability (weight: 10%)

Evaluate guidance for production operation.

**Sub-dimensions:**
- Logging standards: Structured logging, log levels, correlation IDs?
- Metrics: What to measure, where to emit, alert thresholds?
- Tracing: Distributed tracing conventions?
- Alerting: Alert definitions, runbooks, escalation paths?
- Health checks: Liveness/readiness probe standards?

**Scoring:**
- 90-100: Comprehensive logging/metrics/tracing/alerting standards
- 75-89: Logging and basic metrics covered, gaps in tracing or alerting
- 50-74: Logging conventions only
- 25-49: Brief mentions without standards
- 0-24: No observability guidance

---

## Dimension 6: Security (weight: 10%)

Evaluate security review and vulnerability management.

**Sub-dimensions:**
- Dependency scanning: pip-audit, npm audit, or equivalent integration?
- Secret detection: Pre-commit secret scanning?
- Input validation: Injection prevention checklist?
- Auth review: Authentication/authorization surface review?
- Vulnerability triage: Severity classification and remediation SLAs?

**Scoring:**
- 90-100: Automated dependency scanning, secret detection, injection checklist, auth review, triage process
- 75-89: Dependency scanning and basic input validation covered, but missing auth review or triage
- 50-74: Security mentioned in code review but no automated tooling or checklists
- 25-49: Brief mention without concrete steps
- 0-24: No security guidance

---

## Dimension 7: Collaboration (weight: 10%)

Evaluate support for multi-developer workflows.

**Sub-dimensions:**
- Branch strategy: Git workflow conventions?
- Code review delegation: Can human reviewers be integrated?
- Task ownership: Can tasks be assigned across team members?
- Conflict resolution: Merge conflict handling guidance?
- Parallel work: Can independent tasks run concurrently?

**Scoring:**
- 90-100: Branch strategy, human review delegation, task ownership, merge conventions, parallel execution
- 75-89: Subagent delegation exists, but human review and branch strategy missing
- 50-74: Single-agent assumption but subagent delegation covers parallel work
- 25-49: Single-agent only, no parallelization
- 0-24: No multi-developer awareness

---

## Dimension 8: Quality (weight: 10%)

Evaluate the pack's own quality and maintainability.

**Sub-dimensions:**
- Version consistency: Are related skills at compatible versions?
- Documentation: Are all skills self-documenting with clear "When to Use"?
- Duplication: Are there duplicate skills or overlapping responsibilities?
- Self-testing: Does the pack have acceptance tests for itself?
- File integrity: Are all SKILL.md and reference files intact and valid?

**Scoring:**
- 90-100: Consistent versions, no duplicates, self-documenting, self-tested, all files intact
- 75-89: Minor version skew, one duplicate, mostly self-documenting, self-testing exists
- 50-74: Significant version gaps, some duplicates, self-testing partial
- 25-49: Many drafts, stale refs, broken files
- 0-24: Heavily corrupted, untestable

---

## Dimension 9: Onboarding (weight: 5%)

Evaluate ease of adoption by a new team or developer.

**Sub-dimensions:**
- Project bootstrap: Can a new project be initialized with the pack?
- Ramp-up path: Is there a clear first skill to load?
- Dependency clarity: Are required tools and environments documented?
- Example projects: Are there worked examples or validation exercises?
- Skill discoverability: Can a new user find the right skill for their task?

**Scoring:**
- 90-100: Bootstrap skill, worked examples, clear dependency docs, discoverable skill names
- 75-89: Bootstrap partially automated, examples exist, skill names are descriptive
- 50-74: No bootstrap, but skill names are descriptive and examples exist
- 25-49: Skill names are technical, no examples
- 0-24: Opaque, no entry point

---

## Composite Score

```
Raw = (Architecture × 0.15) + (Gate_Discipline × 0.15) + (Recoverability × 0.10)
    + (Methodology × 0.15) + (Observability × 0.10) + (Security × 0.10)
    + (Collaboration × 0.10) + (Quality × 0.10) + (Onboarding × 0.05)

Commercial Readiness Score = round(Raw)
```

---

## Gap Classification Rules

### P0 — Blocker
A dimension scores below 50 AND the gap would prevent external teams from using the pack safely:
- Security below 50: no dependency scanning or auth review → unsafe to ship
- Architecture below 50: multiple controllers or contradictory rules → unusable
- Gate Discipline below 50: gates are advisory → quality cannot be guaranteed
- Quality below 25: broken/corrupted files → pack cannot be loaded

### P1 — Critical Gap
A dimension scores below 75 AND the gap would severely limit commercial value:
- Observability below 50: no production monitoring standards
- Methodology below 50: missing entire execution lanes or testing categories
- Collaboration below 50: single-developer only, no team support
- Recoverability below 50: cannot resume interrupted work

### P2 — Limitation
A dimension scores below 90 but above 50, or covers specialized scenarios:
- Onboarding below 75: no bootstrap, but pack is still usable
- Specific security checklist items missing while scanning exists
- Performance testing missing while unit/integration testing is comprehensive
- E2E testing missing while TDD is strong

---

## Phased Roadmap Template

### Phase 1: Blockers (P0) — ~1-2 weeks
Fix everything blocking commercial use. Ship when complete.

### Phase 2: Production-Ready (P1) — ~2-4 weeks
Close critical gaps. Ship when complete for commercial use with caveats.

### Phase 3: Scale (P2) — ~4-8 weeks
Close limitations. Ship when complete for broad commercial use.

### Phase 4: Enterprise — ~8-12 weeks
Push remaining dimensions to 90+. Ship when complete for enterprise use.

---

## Evaluation Output Template

```text
Commercial Readiness: <score>/100
==================================
Dimension            Score   Weight   Weighted
Architecture          ??     0.15     ?.??
Gate Discipline       ??     0.15     ?.??
Recoverability        ??     0.10     ?.??
Methodology           ??     0.15     ?.??
Observability         ??     0.10     ?.??
Security              ??     0.10     ?.??
Collaboration         ??     0.10     ?.??
Quality               ??     0.10     ?.??
Onboarding            ??     0.05     ?.??
----------------------------------------------
Composite Score:      ??.??

P0 Blockers:
  1. <gap> — <affected dimension> score <value>/100
  2. ...

P1 Critical Gaps:
  1. <gap> — <affected dimension> score <value>/100
  2. ...

P2 Limitations:
  1. <gap> — <affected dimension> score <value>/100
  2. ...

Phase Recommendation: <1 | 2 | 3 | 4>
Next Actions:
  - [ ] <concrete fix 1>
  - [ ] <concrete fix 2>
  - [ ] <concrete fix 3>
```