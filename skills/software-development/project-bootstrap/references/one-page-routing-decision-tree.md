# One-Page Routing Decision Tree

Use this when a new user asks, "Which skill should I load?" The preferred answer is still: load `claw-inspired-operator`; this page explains the routing outcome.

```text
What are you doing?

1. Starting or onboarding a project?
   -> project-bootstrap, then claw-inspired-operator

2. New implementation work?
   a. Local typo/config/one-surface trivial bug with cheap validation?
      -> fast-path-execution
   b. Bounded feature or bugfix with clear acceptance?
      -> lean-disciplined-execution
   c. Architecture/API/schema/security-sensitive/high-cost change?
      -> design-spec -> task-planning -> dual-review -> final-verification
   d. Unsure feasibility or comparing options?
      -> exploratory-spike-execution

3. Resuming prior work?
   a. Prior route was fast and still fast-eligible?
      -> fast-path-execution via operator readiness check
   b. Prior route was exploratory/lean/full?
      -> engineering-workflow-router

4. Debugging a failure?
   -> systematic-debugging
   -> language-debuggers only when step-through/runtime tooling is needed

5. Testing integrated user behavior?
   a. Unit/integration logic?
      -> test-driven-development
   b. Browser/user journey/API-to-UI/cross-service flow?
      -> e2e-testing
   c. Service contract/API schema compatibility?
      -> contract-testing
   d. Load/SLO/performance?
      -> performance-testing

6. Production or operational work?
   a. Active outage/customer impact?
      -> incident-response first
   b. Release/deploy/version/rollback?
      -> release-management
   c. Logging/metrics/tracing/alerts?
      -> observability-standards
   d. CI/pre-commit/pipeline?
      -> ci-cd-integration

7. Security/compliance/data?
   a. Vulnerability/secrets/auth/injection review?
      -> security-review
   b. SOC2/GDPR/HIPAA/evidence audit?
      -> compliance-audit
   c. Schema migration/backfill/data change?
      -> database-migration

8. AI/LLM product work?
   a. Prompt/model behavior, golden set, evaluator quality?
      -> llm-evaluation
   b. Model/provider/prompt release, fallback, rollback, safety gate?
      -> ai-product-release
   c. Dataset/labeling/schema/privacy/leakage quality?
      -> data-quality-review

9. Still not sure?
   -> claw-inspired-operator
```

Rule of thumb: if the answer changes risk, user behavior, production operations, security, data, or release posture, do not force it through fast mode.
