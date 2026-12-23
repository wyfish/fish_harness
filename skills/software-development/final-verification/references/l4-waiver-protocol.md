# L4 GO-WITH-CONDITIONS Waiver Protocol — final-verification

Migrated from SKILL.md (2026-07-28).

### L4 GO-WITH-CONDITIONS (Waiver Protocol)

When L4 green contract is UNSATISFIED but the release must proceed (e.g., SEV0 hotfix, regulatory deadline, pre-approved risk), use GO-WITH-CONDITIONS instead of blocking at NOT YET COMPLETE. This is a **documented risk acceptance**, not a PASS.

**Enter GO-WITH-CONDITIONS only when ALL are true:**
- The unsatisfied requirement is documented and understood
- The residual risk is explicitly stated and bounded
- An accountable owner accepts the risk (named, with timestamp)
- A remediation plan exists with a concrete due date (max 7 days)
- The waiver does not hide security, data-integrity, or customer-data-risk gaps — those can never be waived

**GO-WITH-CONDITIONS packet:**

```text
l4_waiver:
  requirement_unsatisfied: <base_freshness | flakes_blocked | recovery_context | test_provenance>
  reason: <why the requirement cannot be met now>
  residual_risk: <what could go wrong because of this gap>
  accepted_by: <name, role>
  accepted_at: <timestamp>
  remediation: <concrete action>
  remediation_due: <timestamp, max 7 days from now>
  re_verify_required: yes | no
```

**After GO-WITH-CONDITIONS:**
- The completion verdict becomes `COMPLETE-WITH-CONDITIONS`
- The waiver is attached to the verification evidence
- If remediation is not completed by the due date, the waiver expires and the completion reverts to `NOT YET COMPLETE`
- Expired waivers block further releases on the same surface until resolved

**Never waive (always block at NOT YET COMPLETE):**
- Security review gaps (auth bypass, secret exposure, injection)
- Data integrity risks (corruption, loss, unrecoverable state)
- Customer data exposure (PII leak, privacy violation)
- Missing test provenance on auth/payment/data-mutating paths

