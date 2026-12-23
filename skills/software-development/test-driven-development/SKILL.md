---
name: test-driven-development
description: "Compact TDD: derive tests, RED → GREEN, refactor."
version: 3.13.4
author: Hermes Agent (adapted from obra/superpowers)
license: MIT
metadata:
  hermes:
    tags: [testing, tdd, development, quality, red-green-refactor]
    related_skills: [dual-review, e2e-testing]
---

# Test-Driven Development

## Role

Helper for feature, bugfix, and behavior-change implementation.
Not an execution entry.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `shared-packet-minimums.md`
## Enter When

- new features
- bug fixes
- behavior changes
- refactoring that must preserve behavior

Exceptions require explicit waiver or truthful not-applicable reason.

## Iron Law

No production code without a failing test first.
If implementation started before RED existed, the TDD claim is not valid yet.

## TDD Packet

Follow the shared packet minimums.
Local additions only:
- current code state, or explicit note that implementation has not started
- test command or runner, if known

If incomplete, use the shared packet-repair canon with:
- `blocking_gate: TDD packet`
- `next: repair TDD packet before RED/GREEN work continues`

## Loop

1. RED: write one minimal test and observe the expected failure
2. GREEN: write the smallest production change that makes the test pass
3. REFACTOR: improve structure only after GREEN while keeping behavior unchanged

### Stage Evidence

Implementation entry accepts `tdd.json` with `status: RED`, a verified `red_ref`, and an explicit non-placeholder `green_command` argv list. Run and observe RED before changing production code; a GREEN plan is not an executed GREEN result.

`red_ref` and `green_ref` name JSON runner records relative to the state directory. Each record carries `command` (argv list), `cwd` (existing absolute directory), integer `exit_code`, `output_ref` (relative output artifact), and `output_sha256`. RED requires a positive failing exit; GREEN requires exit 0. Output must be substantive, nonempty and hash-matched; references cannot escape the state directory. RED and GREEN use the same cwd; an explicit `green_command` argv is required for RED/GREEN/PASS and must match the GREEN record's command. These checks verify trusted-runner local provenance, not platform identity or independently authenticate execution.

Use `final-verification/scripts/green_contract_validator.py`'s
`record_tdd_execution(command, root, state, phase="RED"|"GREEN", source_files=[...],
task_ref="task.json", plan_ref="plan.json", red_ref="red.json")` with explicit
candidate-relative production/test files and state-relative task/plan refs. Use a
new explicit external packet state directory for a new pair; preserve exact
approved spec/plan copies and run implementation readiness with that `--state-dir`
and the real `--candidate-root`. A missing TDD in the default root state is not a
source permission denial; repair the packet with your own observed RED and planned
GREEN argv, never borrow execution/signature facts or overwrite parent root TDD.
Prior records are not overwritten. The runner
collects supported test API results, retains phase source bytes, and records
content digests before/after execution. RED must be a collected assertion failure,
not syntax/collection/setup/environment failure. GREEN binds the retained RED
record hash, exact task/plan/argv/cwd/test set and unchanged test bytes; its scoped
before=after hashes must still equal current source. Production hashes may change
between RED and GREEN. Changed test/argv/task/plan needs a new RED pair or an
applicable approved waiver, not a retouched record. Dependency contexts bind the
current route canon/validators/runner by content (not mtime); legacy GREEN without
this lineage is STALE and needs new execution. Historical RED is never replayed
against the repaired production tree.

Release/exit still require `status: GREEN` or `PASS` with valid executed RED and GREEN records, or an explicit applicable structured waiver. RED alone never closes TDD. Existing-code test fixtures may use explicit fixture waivers; placeholder strings are not execution evidence. Refactor waivers additionally require `behavior_preserving: true` and `no_api_change: true`. The validator never executes commands from evidence records.

## Output

Use the shared base outcome schema.
Add only the TDD-local delta: RED/GREEN/REFACTOR state and any blocking gate.

## Examples

**Feature: add email validation to user registration**

```
RED:   def test_rejects_invalid_email():
           with pytest.raises(ValidationError):
               register_user(email="not-an-email")

       # Run: FAIL — ValidationError not raised. No validation exists yet. ✓ RED.

GREEN: def register_user(email):
           if "@" not in email:
               raise ValidationError("Invalid email")
           ...

       # Run: PASS. ✓ GREEN.

REFACTOR:
       # Use email-validator library instead of "@" check
       # Add regex for RFC 5322 compliance
       # Test still passes. ✓ REFACTOR.
```

**Bugfix: null pointer when user has no shipping address**

```
RED:   def test_order_without_shipping_address():
           user = User(shipping_address=None)
           order = create_order(user, items=[...])
           assert order.status == "pending"
           # Fails with AttributeError: 'NoneType' has no attribute 'zip_code'

GREEN: shipping = user.shipping_address
       if shipping is None:
           raise MissingAddressError("Shipping address required")
       ...

REFACTOR:
       # Extract address validation to validate_shipping_address()
       # Use in both create_order and update_order paths
```

## Pitfalls

1. **Writing the test after the implementation and calling it TDD.** The iron law is RED before GREEN. If the test passes on the first run (because the implementation already exists), the TDD claim is invalid. You tested existing code; you didn't drive development with tests.

2. **Testing only the happy path.** The most valuable tests are the ones that fail — edge cases, error conditions, boundary values. A test suite with 100% pass rate and zero edge case coverage is incomplete, not passing.

3. **Skipping REFACTOR because "it works."** GREEN means the behavior is correct, not that the code is clean. REFACTOR is a mandatory step, not optional. Duplicated logic, unclear names, and tangled dependencies that survive into GREEN must be cleaned in REFACTOR.

## Do Not

- count a passing-first test as RED evidence
- change tests to fit broken code unless approved behavior changed
- bundle unrelated refactors into GREEN
