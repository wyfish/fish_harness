# External-Readiness and AI Acceptance Upgrade Pattern

Use this reference when a software-development workflow pack is already structurally healthy and commercially usable, but needs stronger real-world adoption and AI/LLM product evidence.

This pattern is class-level: it applies to workflow packs, not just one release.

## Enter When

- Structural and hardening audits already pass.
- Core behavioral acceptance already passed, but new AI/LLM branches were added later.
- The pack has internal validation evidence but lacks external-adoption protocol.
- LLM evaluation guidance exists, but does not yet include project-specific fixtures.

## Upgrade Sequence

1. Create a pre-change backup.
2. Add external blind-test protocol:
   - blind-test plan
   - run-report template
   - feedback-fix guide
   - optional simulated seed run clearly labeled as not a substitute for a real participant
3. Add AI/LLM behavioral acceptance extension:
   - TC7-style cases for prompt/model/tool/eval/data/release boundaries
   - run-report template
   - maintainer report with pass/fail evidence
4. Add project-specific eval fixtures:
   - routing golden set
   - tool-call/groundedness golden set
   - safety/secret/prompt-injection golden set
   - deterministic harness that can run in CI without model credentials
5. Patch the relevant umbrella skills, not one-off narrow skills:
   - `workflow-pack-acceptance-suite` for acceptance tracks and last-known results
   - `llm-evaluation` for eval fixtures and harness pointers
   - `project-bootstrap` for onboarding/blind-test feedback loops
6. Bump versions consistently across the pack.
7. Add release notes, migration notes, and maintainer acceptance report.
8. Run all deterministic validation:
   - generic eval harness
   - project-specific eval harness
   - pack audit
9. Keep detailed run records in `docs/maintainers/`; keep SKILL.md summaries compact.

## Evidence Checklist

- `./scripts/run-pack-audit.sh` returns structural PASS and hardening PASS.
- All SKILL.md versions are in one intended version group.
- New support files are referenced from their umbrella SKILL.md.
- The external blind-test seed is explicitly labeled if simulated.
- AI acceptance cases distinguish methodology validation from real model scoring.
- Project-specific eval harness avoids real secrets and uses `[REDACTED]` in expected safety behavior.

## Pitfalls

1. Do not claim a simulated blind test is real external user evidence. It is only a seed-run validation of the protocol.
2. Do not create a narrow skill for each release or eval fixture. Add references/templates/scripts under the class-level umbrella.
3. Do not let Last Known Results bloat the runtime skill. Move full records to `docs/maintainers/`.
4. In deterministic eval harnesses, `must_not_include` checks are literal substring checks. Candidate outputs should use safe positive wording rather than negating forbidden phrases.
5. Do not claim live model quality from a deterministic fixture. It proves harness shape and routing/safety expectations; live model invocation is a separate integration step.

## Verification Commands

```bash
cd /path/to/software-development
./scripts/run-pack-audit.sh

cd llm-evaluation
python3 scripts/run_sample_eval.py --golden references/sample-golden-set.jsonl --mode candidate --report /tmp/llm-eval-candidate.md
python3 scripts/run_hermes_eval.py \
  --golden references/hermes-routing-golden-set.jsonl \
  --golden references/tool-call-golden-set.jsonl \
  --golden references/safety-golden-set.jsonl \
  --report /tmp/hermes-agent-eval.md
```
