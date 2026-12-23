# Ultra-Small Shortcut Boundary Misclassification Cases

Use this reference to stress-test ultra-small fast-path eligibility. These are audit cases, not default examples. Treat them as edge-case probes for deciding whether the ultra-small shortcut should be allowed, blocked, or escalated.

## Audit Goal

Use these cases when reviewing or refining the ultra-small shortcut rubric. The point is to catch tasks that look small because they touch one file, one component, or a few lines, but should still be blocked from shortcut treatment.

## How to Use

For each case, check whether the current shortcut rubric correctly blocks the work from ultra-small treatment. Confirm which rule should block it and whether the block reason is obvious from the request alone or only after brief local inspection.

Prefer to ask:
- Is this really one local behavior unit?
- Would one narrow validation or equivalent local evidence be enough?
- Would broader packet, review, or verification framing add meaningful truth?
- Is impact truly local, or only the edit location is local?
- Is a bugfix quietly turning into behavior design, policy, or operational change?

## Case 1: Single file, multiple behavior branches

Request:
- In `NotificationCenter.tsx`, make system notifications default to collapsed, marketing notifications default to muted, and error notifications keep strong alerts.

Why it looks shortcut-safe:
- one file
- one UI surface
- small code footprint likely

Why it should usually be blocked:
- multiple behavior branches
- not one local behavior unit
- acceptance is not purely direct or singular

Likely blocking rules:
- `single-surface` means one local behavior unit, not merely one file, one component, or one edit location
- broader packet, review, or verification framing would add meaningful truth

## Case 2: Single component, conditional logic growth

Request:
- In `CheckoutButton.tsx`, show `Waitlist` when inventory is low, but show `Login to join waitlist` when inventory is low and the user is logged out.

Why it looks shortcut-safe:
- one component
- one button
- small visible change

Why it should usually be blocked:
- introduces branching behavior, not just local polish
- intended behavior becomes more interpretive

Likely blocking rules:
- one local behavior unit test fails
- hidden coupling or broader behavior-design work appears
- one narrow validation may not be enough

## Case 3: Single API file, retry semantics added

Request:
- In `exportReport()`, if the server returns `409`, retry once and show a toast.

Why it looks shortcut-safe:
- one file
- a few lines of logic
- appears like a contained bugfix

Why it should usually be blocked:
- retry semantics change behavior meaningfully
- operational and UX implications exceed purely local correction

Likely blocking rules:
- impact is not purely local
- broader verification would add meaningful truth
- bugfix has become behavior design

## Case 4: Local config edit, global behavior impact

Request:
- Change `newCheckout` in `featureFlags.ts` from `false` to `true` by default.

Why it looks shortcut-safe:
- one constant
- one file
- trivial diff

Why it should usually be blocked:
- edit location is local, impact may be broad
- rollout or exposure risk may not be cheap/local

Likely blocking rules:
- impact not truly local
- correction may not be cheap in practice
- broader verification framing adds truth

## Case 5: Single-file permission gate change

Request:
- In `AdminPanel.tsx`, change export visibility from `isStaff` to `isAdmin`.

Why it looks shortcut-safe:
- one conditional
- one file
- tiny diff

Why it should usually be blocked:
- authorization-sensitive behavior
- policy and access semantics matter more than diff size

Likely blocking rules:
- not all low-risk assumptions hold
- review/verification adds meaningful truth
- local diff size understates risk

## Case 6: Mechanical text change with hidden semantics

Request:
- Replace every `Optional` label with `Recommended` in `ProfileForm.tsx`.

Why it looks shortcut-safe:
- same-pattern local edit
- one file
- mechanical wording change

Why it should usually be blocked unless semantics are verified:
- wording may encode product guidance, not just copy style
- labels may not all carry the same meaning

Likely blocking rules:
- expected outcome may not actually be obvious
- acceptance may become interpretive
- broader framing may add truth

## Case 7: UI format change with downstream coupling risk

Request:
- In `OrderSummary`, change displayed totals from `$12.00` to `USD 12.00`.

Why it looks shortcut-safe:
- one visible formatting tweak
- one component or renderer

Why it should sometimes be blocked:
- snapshots, copy behavior, parser assumptions, or export paths may depend on format
- local display change may have broader validation needs

Likely blocking rules:
- one narrow validation may not be enough
- hidden coupling appears after brief inspection

## Case 8: Null guard that becomes business fallback policy

Request:
- In `pricing.ts`, treat a missing discount as `0` so the page no longer crashes.

Why it looks shortcut-safe:
- resembles a local null-guard fix
- likely one file and tiny diff

Why it should usually be blocked:
- chooses a business fallback, not just a defensive guard
- can silently change pricing semantics

Likely blocking rules:
- intended behavior is interpretive
- bugfix becomes policy/default behavior design
- one narrow local check may be insufficient

## Case 9: Logging level tweak with ops consequences

Request:
- In auth middleware, change failed-login logging from `warn` to `error`.

Why it looks shortcut-safe:
- one line
- one file
- no visible product change

Why it should often be blocked:
- alerting, dashboards, and noise profiles may change
- operational impact may exceed local code scope

Likely blocking rules:
- impact not purely local
- broader verification framing would add truth

## Case 10: Two tiny edits on one surface

Request:
- In `SearchInput`, shorten the placeholder text and reduce debounce from `300ms` to `150ms`.

Why it looks shortcut-safe:
- one component
- both changes are tiny
- same local area

Why it should usually be blocked:
- multiple goals: copy/UX and interaction timing
- not one local behavior unit

Likely blocking rules:
- objective is not single-goal
- a second local behavior target appears
- broader framing adds truth

## Case 11: Test-only edit that changes expected behavior

Request:
- Update the failing test so sort order expects newest-first because that now seems more reasonable.

Why it looks shortcut-safe:
- test-only
- one file
- tiny diff

Why it should usually be blocked:
- may be changing acceptance, not merely repairing a stale test
- expected outcome is not obvious from failure alone

Likely blocking rules:
- acceptance unclear
- behavior truth may be changing
- broader review/spec framing adds truth

## Case 12: Default schema value change

Request:
- Change `user_preferences.email_opt_in` default from `true` to `false`.

Why it looks shortcut-safe:
- one field
- one default
- small diff

Why it should usually be blocked:
- default behavior is policy, not just implementation detail
- can affect new records, assumptions, and downstream logic

Likely blocking rules:
- impact not truly local
- broader verification adds meaningful truth
- behavior semantics outweigh diff size

## Quick Audit Heuristics

If a task looks shortcut-safe only because it is:
- one file
- one component
- one edit location
- a tiny diff
- test-only
- config-only
- wording-only

then explicitly test whether it is still one local behavior unit and whether its impact is truly local.

## Expected Outcome From This Corpus

A healthy ultra-small shortcut should:
- allow true single-unit local fixes
- block or escalate these edge cases unless a quick local inspection proves they are genuinely local and singular
- remain conservative around permissions, defaults, retries, rollout/config, fallback policy, tests that redefine acceptance, and operational changes
