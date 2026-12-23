---
name: data-quality-review
description: "Review datasets, labeling, corpora, or eval sets for quality."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [data, quality, ai, datasets, privacy, evaluation]
    related_skills: [llm-evaluation, security-review, compliance-audit, database-migration, final-verification]
---

# Data Quality Review

## Role

Data quality review for datasets, labels, retrieval corpora, evaluation sets, analytics events, and ML/AI data pipelines. Use it before data changes drive model behavior, evaluation verdicts, customer-facing recommendations, or business decisions.

This skill complements `database-migration`, `security-review`, and `compliance-audit`; it focuses on data correctness, representativeness, privacy, leakage, and auditability.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `compact-output-policy.md`, `shared-packet-minimums.md`
## Enter When

- Creating or changing eval sets, golden datasets, retrieval corpora, training data, labeling guidelines, or analytics events
- A model/prompt evaluation depends on dataset quality
- Importing, migrating, backfilling, deduplicating, or transforming data used for product decisions
- Reviewing data for privacy, PII, leakage, bias, or representativeness risk
- Investigating regressions caused by data drift, schema drift, or bad labels

Do not use this for ordinary code-only changes with no data, evaluation, retrieval, analytics, or privacy impact.

## Data Review Packet

```text
Data Quality Review Packet
data_asset: <dataset/table/corpus/eval set/event stream>
owner: <team/person>
purpose: <training|eval|retrieval|analytics|product decision|migration>
source: <origin and collection method>
schema: <fields, required/optional, version>
volume: <rows/docs/events and sampling window>
privacy_classification: <none|internal|PII|sensitive|regulated>
quality_checks: <completeness, duplicates, labels, drift, leakage, bias, consistency>
acceptance_thresholds: <pass/fail thresholds>
evidence: <queries, scripts, reports, sample review>
```

If source, purpose, privacy classification, or acceptance thresholds are missing, repair the packet before claiming data readiness.

## Review Checklist

Check the minimum viable surface first:

1. Purpose: the data asset has a named use and owner.
2. Schema: fields, types, required values, and version are documented.
3. Completeness: missing/null rates are measured for critical fields.
4. Validity: formats, ranges, enums, and referential assumptions are checked.
5. Duplicates: duplicate or near-duplicate rate is measured where relevant.
6. Label quality: labeling guidelines and disagreement/error sampling exist.
7. Representativeness: sample covers important segments, languages, regions, and edge cases.
8. Leakage: eval/test data does not leak answers, labels, secrets, or training-only artifacts.
9. Privacy: PII/sensitive data is minimized, redacted, consented, or approved.
10. Drift: schema/data distribution changes are compared to prior baseline when available.
11. Auditability: source, transform, version, and approval path are reproducible.

## Common Checks

Use project-native tools where possible. Examples:

```bash
python scripts/check_dataset.py data/eval/*.jsonl
python -m pytest tests/data_quality/
sqlfluff lint models/
dbt test
python scripts/sample_labels.py --dataset data/eval.jsonl --n 50
```

For small JSONL eval sets, minimum checks should include:
- valid JSON per line
- required keys present
- no empty prompt/expected fields
- no duplicate ids
- no obvious secrets or raw credentials
- expected output/rubric present

## Verdict Rules

Use `PASS` only when thresholds are met and privacy/source risks are acceptable.
Use `PASS-WITH-CONDITIONS` when non-blocking issues have owners and expiry.
Use `FAIL` when the data could materially mislead evaluation, product behavior, safety, or compliance.
Use `INCONCLUSIVE` when sampling, source, or thresholds are insufficient.

## Output

Use L1 output for ordinary internal data reviews and L2 output for production, compliance, customer, training, or release-blocking data.

```text
data_quality_review: PASS | PASS-WITH-CONDITIONS | FAIL | INCONCLUSIVE
data_asset:
purpose:
privacy_classification:
checks_run:
thresholds:
findings:
evidence:
conditions_or_blockers:
next:
```

## Pitfalls

1. **Treating eval data as neutral.** Golden sets encode product priorities and blind spots. Review representativeness and edge cases explicitly.

2. **Skipping privacy classification.** Data that looks harmless can contain PII, secrets, customer text, or regulated fields. Classify before copying or committing samples.

3. **Using contaminated eval data.** If examples were tuned against, copied from training, or edited after seeing failures, the eval verdict is biased. Version and separate sets.

4. **Only checking schema, not semantics.** A dataset can be valid JSON but wrong, mislabeled, duplicated, or unrepresentative. Sample manually when labels or meaning matter.

5. **No owner for conditional data issues.** PASS-WITH-CONDITIONS without owner and expiry becomes silent debt. Every condition needs owner, due date, and verification plan.

## Do Not

- use unreviewed data as release-blocking eval evidence
- commit raw secrets, credentials, or unnecessary PII in datasets or reports
- claim data quality from schema validation alone when labels or semantics matter
- change eval sets after seeing candidate results without rerunning baseline and candidate
- let conditional data-quality exceptions persist without owner and expiry
