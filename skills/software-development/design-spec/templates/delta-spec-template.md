# Delta Spec Template

Use this format in `design-spec` for changes that modify existing behavior.
For greenfield (new) work, use the standard spec format instead.

Copy and fill in the sections that apply to your change. Delete unused sections.

---

# Delta Spec: <change-name>

## Context

- **Base spec:** `openspec/specs/<domain>/spec.md` (or equivalent)
- **What's changing:** <one-sentence summary>
- **Why:** <reason for the change>

---

## ADDED Requirements

<!-- New behavior being introduced. Each requirement MUST have at least one scenario. -->

### Requirement: <requirement-name>

The system SHALL <describe new behavior>.

#### Scenario: <scenario-name>

- GIVEN <precondition>
- WHEN <trigger>
- THEN <expected outcome>
- AND <additional outcome>

<!-- Add more scenarios as needed -->

---

## MODIFIED Requirements

<!-- Existing behavior being changed. Reference the original requirement. -->

### Requirement: <existing-requirement-name>

**Before:** <previous behavior>
**After:** <new behavior>

#### Scenario: <scenario-name>

- GIVEN <precondition>
- WHEN <trigger>
- THEN <expected outcome>  <!-- changed from: <old outcome> -->

---

## REMOVED Requirements

<!-- Behavior being deprecated or removed. Explain why and migration path. -->

### Requirement: <removed-requirement-name>

**Reason for removal:** <why this is no longer needed>

**Migration:** <how users should adapt, or "None — no migration needed">

---

## Unchanged (Out of Scope)

<!-- Explicitly list what this change does NOT touch, to prevent scope creep. -->

- <behavior that stays the same>
- <related feature that is intentionally not changed>

---

## Acceptance Criteria (Delta)

- [ ] ADDED requirements have implementation evidence
- [ ] MODIFIED requirements show old→new behavior transition
- [ ] REMOVED requirements have migration plan executed (if applicable)
- [ ] Unchanged behavior verified (regression tests pass on related areas)
- [ ] All scenarios have concrete, reproducible evidence
