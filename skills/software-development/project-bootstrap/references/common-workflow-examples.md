# Common Workflow Examples

Use these examples for onboarding and training. They illustrate the control flow; the live controller remains `claw-inspired-operator`.

## "I want to add a small feature"

```text
1. Load claw-inspired-operator.
2. Say: "Add a CSV export button to the orders page."
3. Operator routes via engineering-workflow-router → lean.
4. Operator loads lean-disciplined-execution.
5. Lean creates spec-lite stub → task stub when acceptance is explicit.
6. Implement with TDD unless waived with reason.
7. Operator runs dual-review.
8. Operator runs final-verification.
9. Done only after evidence maps to acceptance.
```

## "We found a bug in production"

```text
1. If customer impact is active, load incident-response first.
2. Mitigate or stabilize before normal feature routing.
3. For the fix, load systematic-debugging.
4. Reproduce → hypothesize → isolate root cause.
5. Route the fix through engineering-workflow-router.
6. Implement with TDD: RED reproduces bug, GREEN fixes it.
7. Run required review and final-verification.
```

## "I need to evaluate whether we should use library X"

```text
1. Load claw-inspired-operator.
2. Say: "Evaluate whether we should use library X for streaming CSV."
3. Router classifies exploratory.
4. Operator loads exploratory-spike-execution.
5. Create exploration brief: hypothesis, approach, timebox, evidence target, decision rule.
6. Run the spike and capture evidence.
7. Close with VALIDATED / PARTIAL / INVALIDATED.
8. Stop or reroute to lean/full.
```

## "We need to add a new API with database changes"

```text
1. Load claw-inspired-operator.
2. Router usually classifies full because API + DB affects architecture/sequence/risk.
3. Load design-spec and approve the design.
4. Load task-planning and split into bounded tasks.
5. For database tasks, load database-migration.
6. For contract/API compatibility, load contract-testing when consumers exist.
7. Implement with TDD.
8. Run dual-review per task or lawful review batch.
9. Run final-verification with evidence matrix.
```

## "Production is down"

```text
1. Load incident-response immediately.
2. Classify severity and assign incident owner.
3. Mitigate first: rollback, feature flag, failover, pause job, or isolate writes.
4. Communicate status with next-update time.
5. Monitor recovery evidence before resolving.
6. Write postmortem/action items for SEV0/SEV1 or repeated SEV2.
```

## "I discovered a secret in the codebase"

```text
1. Load security-review immediately.
2. Run secret detection, e.g. gitleaks detect --source .
3. If found: stop, rotate credential, remove from git history, verify purge.
4. Resume review only after the secret is invalidated and removed.
```
