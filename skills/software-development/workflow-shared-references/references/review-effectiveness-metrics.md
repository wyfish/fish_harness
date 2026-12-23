# Review Effectiveness Metrics

A review process is only "substance-focused" if you can show it. These metrics exist so tuning
is a measurement, not a feeling — the same reason the commit gate was cut from twelve items to
five: each surviving check had to earn its cost.

## Collect

```bash
python3.11 workflow-shared-references/scripts/review_metrics.py --state-dir <repo>/.hermes/state --json
```

Per change it reports: review artifacts and rounds per role, superseded reviews and authorized
replacements (restaged events), blocking vs non-blocking findings and their share, and the
gate span from lane event to verification. `implementation_span_hours` is reported as `null`
unless something records it — the tool never estimates it.

## Targets (tuning signals, never gates)

| Metric | Target | Why |
|---|---|---|
| blocking findings share | ≥ 0.60 | findings should be business/AC defects, not style |
| max review rounds per role | ≤ 2 | a change is not re-reviewed repeatedly inside one role |
| restaged events | ≤ 1 | scope-scoped staleness stops unrelated edits from restaging |
| gate span | ≤ 50% of implementation span | review overhead stays a fraction of delivery |

A miss is a prompt to inspect the change, not an automatic failure: a genuinely risky change can
legitimately show three rounds. Report misses in the change notes; do not silently re-tune the
thresholds.

## Reading the numbers

- **share near 0 with many non-blocking findings** — reviews are auditing style while the AC is
  already satisfied. Trim probe selection; check that findings were graded before the verdict.
- **many restaged events** — either real scope churn (the spec moved) or a review whose
  `covered_files` is wrong. Fix the scope declaration before adding process.
- **gate span climbing while implementation is flat** — the chain is being re-run, not extended.
  Check for redundant re-derivation: reviewers re-running shared suites, or final verification
  repeating prior evidence instead of replaying it once.
- **rounds > 2 in one role** — the packet was too large or acceptance was interpretive; split the
  acceptance basis rather than iterating.

## Do not

- Use a green metric to skip a gate, an AC mapping, or runtime evidence.
- Compare scores across projects with different risk profiles.
- Store a score in a candidate-hashed document; keep snapshots in state evidence.
