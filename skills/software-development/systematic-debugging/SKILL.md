---
name: systematic-debugging
description: "Compact bug recovery: reproduce, hypothesize, narrowest fix."
version: 3.13.4
author: Hermes Agent (adapted from obra/superpowers)
license: MIT
metadata:
  hermes:
    tags: [debugging, troubleshooting, problem-solving, root-cause, investigation]
    related_skills: [inspecting-hermes-desktop-dom, language-debuggers]
---

# Systematic Debugging

## Role

Recovery helper for bugs, failing tests, and unexpected behavior.
Not an execution entry.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `shared-packet-minimums.md`
## Enter When

**Related:** When breakpoint-level debugging tools are needed (pdb, debugpy, node inspect), also load `language-debuggers` for language-specific tooling.

- test failures
- runtime or integration bugs
- build failures
- performance regressions
- unexpected behavior with unevidenced cause

## Debug Packet

Follow the shared packet minimums.
Local additions only:
- reproduction command or steps, if known
- active hypothesis, or explicit note that none exists yet

If incomplete, use the shared packet-repair canon with:
- `blocking_gate: investigation packet`
- `next: repair debugging packet before further investigation`

## Loop

1. reproduce the failure and capture the actual symptom
2. investigate the relevant boundary and gather minimal isolating evidence
3. test one hypothesis at a time
4. record a diagnosis closeout: confirmed root cause (or inconclusive/no-change decision), evidence, severity, and explicit next route
5. stop investigation; if a change is needed, hand off to the separately authorized implementation lane

## Investigation Boundary

When `systematic-debugging` is entered through the `investigation` route, it is **diagnosis-only**. Do not edit production code, implement a fix, or claim implementation completion in this lane. A confirmed cause closes investigation and produces a handoff to `fast`, `lean`, `full`, or `hotfix`; the target lane owns any implementation, review, and verification gates.

Outside the investigation route, this skill remains a debugging helper for an already-authorized implementation lane. In that context, follow the owning lane's change controls after root-cause evidence exists.

## Decision Rules

- no fixes before root-cause evidence
- in the `investigation` route, no production-code edits before the separate implementation-lane handoff
- if reproduction is unstable, block on reproduction rather than guessing
- if evidence sources disagree, mark outcome conflicted and repair the packet
- if approved behavior is unclear, repair the spec or task packet before encoding regression checks
- repeated failed fix attempts should escalate as likely scope or architecture issues

## Examples

**For the `investigation` route:** use this skill only to reproduce, isolate, and close out a diagnosis. Hand off the confirmed implementation to `fast`, `lean`, `full`, or `hotfix`; do not apply the example's fix steps inside investigation.

**Bug: intermittent 500 error on checkout**

```
1. REPRODUCE:
   curl -X POST https://api.example.com/checkout -d '{"items":[...]}'
   # 200 OK on first 5 attempts, 500 on 6th attempt.
   # Symptoms: error log shows "RuntimeError: dictionary changed size during iteration"

2. HYPOTHESIS:
   Concurrent requests are modifying the same cart dict while iterating.

3. INVESTIGATE:
   # Add breakpoint in checkout handler
   import pdb; pdb.set_trace()
   # At pause: len(list(cart.items())) = 3
   # But cart dict shows 4 keys — one was added during iteration.

4. ROOT CAUSE:
   A webhook callback modifies `cart` dict asynchronously while the checkout
   endpoint iterates over it.

5. FIX:
   # Copy the dict before iterating: items = dict(cart)
   # Or use a lock: with cart_lock: ...

6. VERIFY:
   # Run 100 concurrent checkout requests
   for i in {1..100}; do curl -X POST ... & done; wait
   # Zero 500 errors. Regression test added.
```

**Bug: test passes locally, fails in CI**

```
1. REPRODUCE IN CI CONTEXT:
   # Run the exact CI command locally
   pytest tests/test_payment.py -v --tb=long
   # Passes locally. ✓ Local reproduction doesn't reproduce.

2. INVESTIGATE ENVIRONMENT:
   # CI uses ubuntu-latest, local is macOS
   # Check for OS-specific behavior
   # File path: CI uses /home/runner/, local uses /Users/...

3. HYPOTHESIS:
   Test uses hardcoded path separators → fails on Linux "/" vs macOS "/".
   Evidence: test reads from "data\\orders.csv" (Windows-style backslash).

4. FIX:
   Use os.path.join() or pathlib.Path instead of string paths.

5. VERIFY:
   pytest tests/test_payment.py -v
   # Passes. Re-run CI: green.
```

## Output

Use the shared base outcome schema.
Add only the debugging-local delta: reproduction/hypothesis state, failure classification, and repair next.

## Pitfalls

1. **Fixing the symptom before tracing the cause.** A null check that silences the error without understanding why the value was null is not a fix — it's a suppression. The next developer will encounter the real bug in a different form.

2. **Testing multiple hypotheses simultaneously.** Changing three things and observing that "it works now" tells you nothing about which change was the fix. One hypothesis, one change, one verification. Repeat.

3. **Trusting log output without verifying the code path.** Logs can be misleading — they show what WAS logged, not what actually happened. Always verify by inspecting the code at the suspected failure point, not just by reading log output.

## Do Not

- fix symptoms before tracing cause
- bundle multiple speculative fixes into one attempt
- treat logs alone as truth without code or state inspection
