---
name: e2e-testing
description: "End-to-end validation: user journeys, browser flows, cross-service."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [testing, e2e, playwright, cypress, browser, regression, user-journey]
    related_skills: [test-driven-development, dual-review, final-verification, ci-cd-integration, observability-standards, incident-response]
---

# E2E Testing

## Role

End-to-end testing guide for complete user journeys and integrated system behavior. Use it when unit, integration, or contract tests are insufficient because the acceptance criterion depends on the system working across UI, API, persistence, authentication, third-party mocks, queues, or multiple services.

This skill complements `test-driven-development`; it does not replace lower-level tests. Prefer the test pyramid: unit tests for logic, contract tests for service boundaries, integration tests for component wiring, and E2E tests for high-value user paths.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `shared-packet-minimums.md`, `shared-do-not-rules.md`
## Enter When

- Acceptance criteria describe a user journey or browser-visible behavior
- Frontend and backend must be verified through real HTTP rather than mocks
- Authentication, permissions, checkout, onboarding, upload/download, or other critical flows need regression coverage
- A production incident or recurring bug shows that lower-level tests missed a workflow break
- Final verification needs screenshot, trace, video, browser console, or full-flow evidence
- CI/CD requires a smoke test that exercises the deployed artifact

Do not use E2E tests for every edge case. Push edge cases down to unit/integration tests unless the edge case is specifically about cross-boundary behavior.

## E2E Packet

Follow the shared packet minimums. Local additions:

```text
E2E Test Packet
journey: <user-visible path or integrated workflow; whole-journey AC and accountable owner across component slices>
entry_point: <URL, command, deployed env, or service boundary; user's starting state>
success_check: <user-visible recognition plus business terminal-state readback>
error_recovery: <one relevant error and how the user can recover/continue, or reason not applicable>
actors: <anonymous user, authenticated user, admin, worker, etc.>
test_data: <fixtures, seed data, account, reset strategy>
environment: <local, preview, staging, production smoke>
tool: <Playwright | Cypress | Selenium | API runner | other>
evidence: <trace, screenshot, video, logs, command output>
flake_policy: <retry allowed? quarantine? blocking?>
```

If test data, environment, or acceptance basis is missing, repair the packet before writing broad tests.

## Test Selection Rules

Create E2E tests for:
- one happy path per critical user journey
- permission/auth boundaries visible only through integrated flow
- cross-service or frontend/backend contract assumptions not covered elsewhere
- regression tests for incidents or bugs that escaped lower layers
- deployment smoke checks for production-critical paths

Do not create E2E tests for:
- pure validation edge cases better covered by unit tests
- every UI copy or styling variation
- logic that can be deterministically tested below the browser
- unstable third-party behavior without a controlled mock or sandbox

## Playwright Baseline

Prefer Playwright when no project convention exists.

Install:

```bash
npm init playwright@latest
npx playwright install --with-deps
```

Run:

```bash
npx playwright test
npx playwright test tests/e2e/checkout.spec.ts --headed
npx playwright test --trace on
npx playwright show-report
```

Illustrative test shape, **not executed here**. Bind `./fixtures/checkout` to the application's own isolated authenticated account, seeded item/amount/currency, and `readOrder` that actually reads persisted order state through its public API (not a mocked confirmation response). Bind the order-ID selector and terminal status to that application's contract; these names do not assert an API exists.

```ts
import { expect } from '@playwright/test';
import { test } from './fixtures/checkout'; // application-specific fixture binding

test('user can complete checkout', async ({ page, readOrder, checkoutFixture }) => {
  await page.goto('/');
  await page.getByRole('link', { name: 'Products' }).click();
  await page.getByRole('button', { name: 'Add to cart' }).first().click();
  await page.getByRole('link', { name: 'Cart' }).click();
  await expect(page.getByText('1 item')).toBeVisible();
  await page.getByRole('button', { name: 'Checkout' }).click();
  await expect(page.getByText('Order confirmed')).toBeVisible();
  const orderId = (await page.getByTestId('order-id').innerText()).trim();
  expect(orderId).not.toBe('');
  const expected = {
    id: orderId, status: checkoutFixture.expectedTerminalStatus,
    totalMinor: checkoutFixture.totalMinor, currency: checkoutFixture.currency,
  };
  expect(await readOrder(orderId)).toMatchObject(expected);
  await page.reload(); // later request must retain the same business result
  await expect(page.getByTestId('order-id')).toHaveText(orderId);
  expect(await readOrder(orderId)).toMatchObject(expected);
});
```

Selector rule:
- Prefer user-facing selectors: role, label, text, alt text.
- Use `data-testid` only when the UI has no stable accessible target.
- Do not select by generated class names, nth-child chains, or layout-specific DOM unless no alternative exists.

## Environment and Data Control

E2E tests are only trustworthy when the environment is controlled.

Minimum controls:
- deterministic seed or fixture setup
- cleanup between tests or isolated test accounts
- explicit base URL and target environment
- network dependencies mocked or sandboxed when they are not the test target
- no test relies on execution order
- parallelism is safe or explicitly disabled

Data reset options:
- API fixture endpoint for tests
- database transaction or truncate between runs
- unique test namespace per run
- disposable preview environment
- sandbox third-party accounts

Never point destructive E2E tests at production without explicit approval and read-only or sandbox guarantees.

## Evidence Capture

For review and final verification, capture the strongest practical evidence:

- command output with pass/fail count
- screenshot for visual/user-facing acceptance
- trace/video for flaky or complex flows
- browser console/network errors when relevant
- server logs or correlation IDs for cross-service flows
- deployed URL or commit/revision tested

Evidence must identify the environment and revision. For state/permissions/persistence/retry changes, execute or cite one strongest counterexample to the affected invariant; detailed cases may stay in lower-level tests. A whole journey retains its AC/owner despite component splits. Record a few UX task observations (starting state, recognized success, error and recovery), with actual result or explicit NOT RUN/gap. Screenshots/traces are supporting artifacts, not proof of completion by themselves. Static coverage is not behavioral PASS, and a local smoke does not establish commercial delivery or complex payment/authorization/concurrency correctness. A local passing E2E test does not prove staging or production unless the tested target is named.

## Flake Triage

Treat flakiness as a defect, not a normal test state.

Triage order:
1. Reproduce with trace/video enabled.
2. Check selector stability and accessibility targets.
3. Replace arbitrary sleeps with event-based waits or assertions.
4. Stabilize test data and environment reset.
5. Identify real product race conditions separately from test bugs.
6. Quarantine only with an owner, issue, and expiry date.

Retry policy:
- Retries may reduce CI noise, but a test that only passes on retry is not strong verification evidence.
- Final verification must disclose flaky, retried, skipped, or quarantined E2E tests.

## CI Integration

Use `ci-cd-integration` for pipeline wiring. Minimum CI shape:

```yaml
- install dependencies
- install browsers if needed
- start app or target preview URL
- wait for readiness endpoint
- run e2e smoke suite
- upload report, traces, screenshots, and videos as artifacts on failure
```

Keep CI E2E suites tiered:
- smoke: fast, critical paths, every PR
- regression: broader suite, main branch or nightly
- release: production-like env before deploy or after deploy smoke

## Output

Use the shared base outcome schema. Add E2E-local delta:

```text
E2E Testing Outcome
journey: <flow>
environment: <local|preview|staging|prod-smoke>
revision: <commit/deploy id if known>
command: <exact command>
result: PASS | FAIL | FLAKY | NOT RUN
artifacts: <screenshots/traces/videos/report paths>
coverage: <acceptance criteria or user paths covered>
gaps: <skipped paths, unstable deps, missing data control>
next: <narrowest next action>
```

## Pitfalls

1. **Using E2E tests as a substitute for lower-level tests.** E2E tests are slower and harder to debug. Cover detailed logic with unit/integration tests; keep E2E focused on cross-boundary user truth.

2. **Testing against uncontrolled data.** A test that passes only when a shared staging account happens to have the right state is not deterministic. Seed or isolate test data.

3. **Hiding flakiness behind retries.** Retries can be pragmatic in CI, but they do not make a test reliable. Disclose retries and fix the underlying wait, selector, environment, or product race.

4. **Selecting by brittle DOM structure.** CSS classes, nth-child selectors, and layout-dependent paths break on harmless UI changes. Prefer role/label/text or stable test IDs.

5. **Forgetting to attach evidence.** E2E tests are often used for final verification; without command output, screenshots, traces, or target environment, the evidence is not auditable.

## Do Not

- add broad E2E coverage for behavior that unit or integration tests can verify more cheaply
- run destructive tests against production without explicit approval and sandbox guarantees
- claim final verification from local E2E results when the acceptance target is staging or production
- ignore browser console or network errors hidden behind a passing assertion
- quarantine flaky tests without an owner, issue, and expiry date
> Cross-cutting rules (completion-evidence, static-vs-runtime): see [shared-do-not-rules.md](../workflow-shared-references/references/shared-do-not-rules.md) (§4, §5).
