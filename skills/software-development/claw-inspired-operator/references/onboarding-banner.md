# First-Run Onboarding Banner — claw-inspired-operator

Show only when first-run context is useful. Do not create `.hermes/state/.onboarded`
on a read-only diagnosis/audit or as part of showing a banner. Writing that marker
requires explicit applicable write authority, real `engage → record` and current
root/session readiness; refusal is a blocker. The marker proves no gate or native
enforcement. Do not request authorization mechanically when existing authority is
sufficient, or turn a simple explanation request into an exploratory project.

```text
Hermes Software Development Pack

software-development delegates to the sole controller claw-inspired-operator.
It classifies/resumes the request, loads the next needed capability and follows
that route's actual gates; it does not promise design→final for every task.

Examples (classification still depends on real scope/risk/authority):
  "Add a dark mode toggle"    → bounded implementation, often lean
  "How does the auth work?"   → explanation/readiness; diagnose if root cause is unknown
  "Fix this typo"             → assess fast eligibility, then inline verification
  "The payment API is broken" → assess incident/diagnosis; hotfix only for confirmed
                                 authorized SEV0/SEV1 mitigation and narrow fix

State the desired outcome, scope, acceptance and any existing approval.
```

Route/stage/exit truth: `workflow-shared-references/references/route-contracts.json`.
Read `workflow-shared-references/references/runtime-load-policy.md` only when the
loading boundary is needed; neither reference is a preload bundle.
