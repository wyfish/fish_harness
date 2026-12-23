# Hotfix Brief Template

Copy and fill in from the incident packet. Keep it minimal — the incident owner should be able to fill this in under 3 minutes.

```text
Hotfix Brief: <incident_id>
============================
incident: <link to incident packet or severity + description>
root_cause: <confirmed cause from systematic-debugging>
fix: <one-sentence description of the narrowest change>
surface: <exact file(s), one behavior unit>
risk: <what could go wrong with the fix>
rollback: <exact command or flag — must be <5 min to execute>
acceptance: <how to verify the fix resolves the incident symptom>
post_fix_test_due: <timestamp, within 24h of fix completion>
owner: <incident owner>
```

## Example

```text
Hotfix Brief: INC-2025-0615-001
================================
# Started 10:30 UTC after deploy v3.0.0.
root_cause: NullPointerException in PaymentProcessor.validateAddress() — address is null (new validation path in v3.0.0)
fix: Add null guard before address validation: `if (shipping_address == null) throw MissingAddressError`
surface: src/main/java/com/example/payment/PaymentValidator.java:42-48
risk: Low — the null guard returns the same error type the old code used. No new error paths.
rollback: `git revert <commit> && deploy` or feature-flag off: `payment.v2_validation=false`
acceptance: POST /checkout with null shipping_address → returns 400 MissingAddressError (not 500). All other checkout paths unchanged.
post_fix_test_due: 2025-06-16T14:00Z
owner: @alice
```