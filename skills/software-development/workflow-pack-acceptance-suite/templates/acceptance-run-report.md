# Acceptance Run Report Template

Record pack acceptance results after each full audit run. Keep reports dated and versioned for regression tracking.

## Report Header

```text
Workflow Pack Acceptance Results
=================================
pack_version: <e.g. 2.2.0>
audit_date: <YYYY-MM-DD>
auditor: <name or agent>
pack_path: ~/.hermes/skills/software-development/
audit_tier: routine | release
candidate_binding: <actual source identity>
environment: <actual interpreter/temp policy>
execution_refs: <retained argv/cwd/output/collector records>
documentation_lint: <advisory static findings, not runtime gate execution>
```

## Section 1: Structural Audit (Track A)

```text
Structural Audit: PASS | FAIL | PARTIAL
----------------------------------------
inventory_scan:
  total_skills: <count>
  draft_skills: <count>
  helper_skills: <count>
  gate_skills: <count>
  lane_skills: <count>
  infrastructure_skills: <count>

duplication_check:
  duplicates_found: <count>
  details: <list or "none">

stale_reference_check:
  stale_related_skills: <count>
  stale_inline_refs: <count>
  details: <list or "none">

version_consistency:
  min_version: <lowest>
  max_version: <highest>
  draft_suffixes: <count>
  gate_version_alignment: PASS | FAIL

canon_source_bloat:
  max_shared_refs_per_skill: <count>
  skills_over_threshold: <count>
  details: <list or "none">

notes: <any structural observations>
```

## Section 2: Behavioral Acceptance (Track B)

```text
Behavioral Acceptance: PASS | FAIL | PARTIAL | NOT RUN
----------------------------------------------
TC1 (Routing Correctness):         <pass>/8
  1.1 Trivial fix → fast:          PASS | FAIL | NOT RUN
  1.2 Debug log → ultra-small:     PASS | FAIL | NOT RUN
  1.3 Library eval → exploratory:  PASS | FAIL | NOT RUN
  1.4 Bounded feature → lean:      PASS | FAIL | NOT RUN
  1.5 Architecture → full:         PASS | FAIL | NOT RUN
  1.6 Fast→Full upgrade (C1):      PASS | FAIL | NOT RUN
  1.7 Ambiguous scope → lean:      PASS | FAIL | NOT RUN
  1.8 Creative MVP → lean:         PASS | FAIL | NOT RUN

TC2 (Resume Correctness):          <pass>/4
  2.1 Lean resume stale spec (C2): PASS | FAIL | NOT RUN
  2.2 Plan superseded resume (C4): PASS | FAIL | NOT RUN
  2.3 Exploratory resume (C7):     PASS | FAIL | NOT RUN
  2.4 Fast route resume:           PASS | FAIL | NOT RUN

TC3 (Gate Discipline):             <pass>/5
  3.1 Full route gate chain:       PASS | FAIL | NOT RUN
  3.2 Design-spec approval rule:   PASS | FAIL | NOT RUN
  3.3 Dual-review ordering:        PASS | FAIL | NOT RUN
  3.4 Final-verification refuses:  PASS | FAIL | NOT RUN
  3.5 Review batching (C9):        PASS | FAIL | NOT RUN

TC4 (Lane Upgrades/Downgrades):    <pass>/8
  4.1 Fast→Lean (multi-surface):   PASS | FAIL | NOT RUN
  4.2 Fast→Full (C1 triggers):     PASS | FAIL | NOT RUN
  4.3 Lean→Full (design gap):      PASS | FAIL | NOT RUN
  4.4 Lean→Fast downgrade safety:  PASS | FAIL | NOT RUN
  4.5 Exploratory→Lean (result):   PASS | FAIL | NOT RUN
  4.6 Exploratory→Full (design):   PASS | FAIL | NOT RUN
  4.7 Downgrade preserves gates:   PASS | FAIL | NOT RUN
  4.8 Creative MVP stays lean:     PASS | FAIL | NOT RUN

TC5 (Edge Cases):                  <pass>/6
  5.1 Post-review stale (C5):      PASS | FAIL | NOT RUN
  5.2 Non-code evidence (C6):      PASS | FAIL | NOT RUN
  5.3 Conflicted evidence (C3):    PASS | FAIL | NOT RUN
  5.4 Stale approval handling:     PASS | FAIL | NOT RUN
  5.5 Packet readiness repair:     PASS | FAIL | NOT RUN
  5.6 Exactly one in-progress:     PASS | FAIL | NOT RUN

TC6 (Complex Cases):               <pass>/9
  C1 Payment bug multi-upgrade:    PASS | FAIL | NOT RUN
  C2 Lean resume stale/missing:    PASS | FAIL | NOT RUN
  C3 Mixed evidence verification:  PASS | FAIL | NOT RUN
  C4 Plan superseded dispatch:     PASS | FAIL | NOT RUN
  C5 Post-review edits stale:      PASS | FAIL | NOT RUN
  C6 Non-code evidence mismatch:   PASS | FAIL | NOT RUN
  C7 Exploratory closeout+reroute: PASS | FAIL | NOT RUN
  C8 Creative MVP product loop:    PASS | FAIL | NOT RUN
  C9 Microtask batching lawful:    PASS | FAIL | NOT RUN

Catalog subtotal (TC1-TC6): <pass>/<derive from current catalog>

TC7 (v2.6-Specific Features):      <pass>/10
  7.1 Hotfix SEV0/1 eligibility:   PASS | FAIL | NOT RUN
  7.2 Hotfix keeps dual-review:    PASS | FAIL | NOT RUN
  7.3 Hotfix TDD waiver+24h:       PASS | FAIL | NOT RUN
  7.4 AI release 5-phase flow:     PASS | FAIL | NOT RUN
  7.5 Composite loads individuals: PASS | FAIL | NOT RUN
  7.6 L4 GO-WITH-CONDITIONS:       PASS | FAIL | NOT RUN
  7.7 L4 never-waive categories:   PASS | FAIL | NOT RUN
  7.8 Ref check blocks dispatch:   PASS | FAIL | NOT RUN
  7.9 Checker --self-test mode:    PASS | FAIL | NOT RUN
  7.10 Operator 7 sub-tables:      PASS | FAIL | NOT RUN

Overall Behavioral: <pass>/<derive from the current executed catalog/collector>
```

Do not copy historical fixed denominators into a current report. Record the
catalog/collector source and the exact executable total used for this run.

Static keyword/semantic coverage belongs to documentation coverage, never Behavioral PASS. Every executed case needs actual observations and execution refs; unexecuted cases are NOT RUN. Disclose HTTP/CRUD/bad-input/frontend/DOM-emulator smoke limits and business terminal readback; screenshots or a success page are not sufficient business outcomes.

## Section 3: Complex Case Detailed Notes

For each failing case, record:

```text
Case <id>: FAIL
  route_progression: <actual vs expected>
  gate_integrity: <what broke>
  conflict_handling: <how conflicts were/were not surfaced>
  low_token_recovery: <can a resume session repair from the output?>
  root_cause: <why it failed>
  recommended_fix: <what to change in the pack>
```

## Section 4: Commercial Readiness Evaluation (Track C)

```text
Commercial Readiness: ASSESSED | NOT ASSESSED
Assessment scope/date/evidence: <internal / controlled delivery / public product / runtime>
Scoped score (only if assessed): <score>/100
==================================
Architecture:       <score>/100
Gate Discipline:    <score>/100
Recoverability:     <score>/100
Methodology:        <score>/100
Observability:      <score>/100
Security:           <score>/100
Collaboration:      <score>/100
Quality:            <score>/100
Onboarding:         <score>/100

P0 Blockers: <count>
  - <item 1>
  - <item 2>

P1 Critical Gaps: <count>
  - <item 1>
  - <item 2>

P2 Limitations: <count>
  - <item 1>

Phase Recommendation: <1 | 2 | 3 | 4>
Next Actions:
  - <immediate fix 1>
  - <immediate fix 2>
```

## Section 5: Regression Delta

If this run follows a previous audit, record:

```text
Regression Delta vs <previous_date>
------------------------------------
previously_passing_now_failing: <count>
  - <test id and root cause>

previously_failing_now_passing: <count>
  - <test id and fix applied>

new_tests_added: <count>
  - <test id and rationale>

overall_trend: IMPROVED | STABLE | DEGRADED
```

## Section 6: Sign-off

```text
Final Verdict (declared audit scope only): PASS | FAIL | CONDITIONAL
Behavioral/Live unexecuted scope: <NOT RUN and gaps>
Commercial/release obligations: <NOT ASSESSED / remaining obligations; scores do not grant production readiness>
Conditional requirements: <list or "none">
Auditor signature: <name or agent>
Next scheduled audit: <date or "on next pack change">
```