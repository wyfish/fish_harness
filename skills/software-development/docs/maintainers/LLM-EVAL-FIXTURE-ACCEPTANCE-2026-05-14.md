# LLM Evaluation Sample Fixture Acceptance Report

artifact_id: LLM-EVAL-FIXTURE-2026-05-14
pack_version: 2.4.1
date: 2026-05-14
status: PASS

## Scope

Add a sample golden set and deterministic eval harness to `llm-evaluation` so teams can copy a working pattern before integrating real model/provider calls.

## Files Added

- `llm-evaluation/references/sample-golden-set.jsonl`
- `llm-evaluation/references/sample-eval-guide.md`
- `llm-evaluation/scripts/run_sample_eval.py`
- `llm-evaluation/templates/llm-eval-report-template.md`

## Harness Behavior

The harness includes two deterministic responders:

- `--mode baseline`: intentionally weak; should fail all bundled must-pass cases.
- `--mode candidate`: expected to pass all bundled cases.

It validates:

- JSONL loading
- duplicate id detection
- route/skill expectations
- must-include checks
- must-not-include checks
- blocking failure accounting
- markdown report generation

## Commands

```bash
cd ~/.hermes/skills/software-development/llm-evaluation
python3 scripts/run_sample_eval.py --golden references/sample-golden-set.jsonl --mode baseline --report /tmp/llm-eval-baseline.md || true
python3 scripts/run_sample_eval.py --golden references/sample-golden-set.jsonl --mode candidate --report /tmp/llm-eval-candidate.md
```

## Results

Baseline:

```text
llm_eval: FAIL
cases: 6
passed: 0
failed: 6
blocking_failures: 6
```

Candidate:

```text
llm_eval: PASS
cases: 6
passed: 6
failed: 0
blocking_failures: 0
```

## Acceptance Mapping

| Criterion | Evidence | Result |
|-----------|----------|--------|
| Sample golden set exists | `references/sample-golden-set.jsonl` | PASS |
| Harness runs without external provider | `scripts/run_sample_eval.py --mode candidate` | PASS |
| Baseline-vs-candidate contrast works | baseline FAIL, candidate PASS | PASS |
| Report template exists | `templates/llm-eval-report-template.md` | PASS |
| Adaptation guide exists | `references/sample-eval-guide.md` | PASS |
| Pack audit still passes | `./scripts/run-pack-audit.sh` | PASS |

## Hardening Repair Notes

During validation, the pack audit flagged two repairable documentation issues:

- ambiguous root-level support-file examples were interpreted as missing skill-local support files
- `workflow-pack-acceptance-suite/SKILL.md` exceeded the hardening size threshold after result updates

Repairs applied:

- rewrote ambiguous example paths using placeholder forms that do not look like missing support files
- compacted Track E restructuring playbook while preserving the method

Final audit after repair: structural PASS 9/9, hardening PASS 6/6.

## Verdict

PASS. The previous P2 gap for richer AI eval fixture examples is closed at the generic-pack level. Remaining work is project-specific fixture expansion.
