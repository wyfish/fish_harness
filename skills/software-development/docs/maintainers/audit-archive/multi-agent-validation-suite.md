# Multi-Agent Validation Suite

This is the repeatable validation contract for the eight Python control-plane
helpers in `autonomous-multi-agent/scripts/`.

## Truth boundary

The suite validates deterministic control-plane behavior: DAG resolution,
pre-dispatch overlap blocking, JSONL state exchange, advisory locks, task-size
recommendations, positive and negative cross-task checks, retry exhaustion,
persisted partial degradation and handoff artifacts, reviewer/verifier artifact
separation, stale-basis detection, and recovery-risk prediction.

It does **not** spawn Hermes agents, prove nested delegation, provide a durable
scheduler, select a model per task, or eliminate the Coordinator single point
of failure. Live Agent claims require a separate dated execution trace.

## Location and command

```bash
python3 autonomous-multi-agent/tests/run_validation.py
python3 autonomous-multi-agent/tests/run_validation.py --json
```

Requirements: Python 3.10+ and this skill pack. The harness is self-contained,
uses temporary project state, does not use the network, and returns non-zero if
any assertion fails.

## Validated scripts

| Script | Repeatable checks |
|---|---|
| `dependency_resolver.py` | valid DAG, two-phase scheduling, cycle rejection |
| `pre_dispatch_validator.py` | disjoint surfaces pass; same-file parallel work blocks |
| `message_bus.py` | started/progress/complete events and status reconstruction |
| `runtime_conflict_detector.py` | acquire, conflicting acquire rejection, release |
| `dynamic_orchestrator.py` | task-size recommendation |
| `cross_task_validator.py` | clean contract and incompatible-signature blocker |
| `graceful_degradation.py` | timeout evaluation, retry exhaustion, persisted split |
| `intelligent_recovery.py` | risk prediction and persisted escalation/handoff |

Current harness: **22 assertions across 8 scripts**. The count must be derived
from actual execution output, not copied into a release claim without rerunning.

## Evidence classes

1. **Control-plane CI evidence:** output of `run_validation.py`; repeatable.
2. **Recorded scenario trace:** examples under
   `team-coordination/references/multi-agent-validation-trace.md`; illustrative,
   not a substitute for current execution.
3. **Live Hermes Agent evidence:** actual `delegate_task` handles, completion
   statuses, review outputs and runtime constraints; environment-specific and
   required for claims about real concurrent Agent operation under the live
   `delegation.max_concurrent_children` limit.

Never cite a `/tmp/.../run_validation.py` path or a deleted generated harness as
current evidence.
