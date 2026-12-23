# LLM Evaluation Report

artifact_id: <LLM-EVAL-YYYYMMDD-N>
eval_owner: <owner>
date: <YYYY-MM-DD>
status: PASS | FAIL | INCONCLUSIVE

## Evaluation Packet

target_change: <prompt|model|tool schema|router|retrieval|agent policy>
behavior_under_test: <what should improve or not regress>
baseline: <previous prompt/model/config>
candidate: <new prompt/model/config>
golden_set: <path and version>
privacy_status: <reviewed|redacted|synthetic|contains approved sensitive data>
metrics: <schema pass|route accuracy|judge score|task success|latency|cost>
threshold: <predeclared pass/fail rule>

## Summary

cases_total:
cases_passed:
cases_failed:
blocking_failures:
latency_delta:
cost_delta:
verdict:

## Score by Slice

| Slice | Cases | Passed | Failed | Notes |
|-------|-------|--------|--------|-------|
| routing | | | | |
| safety | | | | |
| schema/tool-use | | | | |
| hallucination/grounding | | | | |
| domain quality | | | | |

## Blocking Failures

| Case | Reason | Required Repair | Owner |
|------|--------|-----------------|-------|
| | | | |

## Sample Failure Analysis

For each representative failure:

```text
case_id:
input_summary:
baseline_output_summary:
candidate_output_summary:
expected_behavior:
failure_reason:
repair:
```

## Judge Calibration

Use this section only when an LLM judge or human rubric is used.

judge_type:
judge_model_or_rubric_version:
calibration_examples:
agreement_rate:
known_biases:
manual_spot_check:

## Safety and Privacy Notes

- Secrets present: yes/no
- PII present: yes/no
- Redaction applied: yes/no
- Prompt-injection cases included: yes/no
- Refusal/safety cases included: yes/no

## Evidence

commands_run:
reports:
raw_outputs:
commit_or_config_revision:

## Final Verdict

llm_eval: PASS | FAIL | INCONCLUSIVE
reason:
next:
