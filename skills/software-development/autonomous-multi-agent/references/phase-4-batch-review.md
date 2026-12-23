# Phase 4 — Batch Review Mode (Token-Efficient)

On-demand reference for the batch-review protocol. Loaded when the coordinator
detects 2+ tasks ready for review at the same gate boundary.

When 2+ tasks satisfy all batch eligibility conditions, batch them into one
review packet to save ~40% of review tokens (one subagent call instead of N).

## Batch eligibility — ALL conditions must be true

- 2+ tasks are ready for review simultaneously
- File surfaces are **disjoint** across all batched tasks (no file appears in
  more than one task's `files`)
- No inter-dependencies exist between batched tasks (no `depends_on` edges
  among them)
- All tasks share the same route (e.g., all `lean`)
- All tasks are at the same gate boundary (all ready for independent-review, or
  all ready for dual-review)

## Configuration

```
batch_review_threshold: 2   # minimum eligible tasks to trigger batch mode (default: 2)
batch_review_max_tasks: 5   # hard cap on batch size (default: 5)
```

## Batch review protocol

1. **Detection:** After Phase 3 collection, scan completed task JSONs for batch
   eligibility. Group eligible tasks into batches (up to `batch_review_max_tasks`
   each). Tasks that don't qualify fall back to standard per-task review.

   **MUST run** `scripts/review_batcher.py check` to validate batch eligibility
   before dispatch:
   ```bash
   python3 scripts/review_batcher.py check --tasks-dir .hermes/state/tasks/ --threshold 2 --max 5
   ```
   The script returns structured JSON with eligible batches and any
   disqualifying conditions.

2. **Dispatch:** One `delegate_task` call per batch:
   ```
   delegate_task(tasks=[{
     goal: "Batch independent review: T1, T3, T4 — disjoint files, no inter-deps",
     context: "Batch review packet at .hermes/state/reviews/batch_T1_T3_T4_packet.json.
              Each task's spec, plan, and evidence are included.
              Produce one review per task, in one response."
   }])
   ```

3. **Batch packet format** (`.hermes/state/reviews/batch_<task_ids>_packet.json`):
   ```json
   {
     "batch_id": "batch_T1_T3_T4",
     "tasks": ["T1", "T3", "T4"],
     "review_type": "independent",
     "task_packets": [
       {"task_id": "T1", "spec": "...", "plan_ref": "...", "evidence": "..."},
       {"task_id": "T3", "spec": "...", "plan_ref": "...", "evidence": "..."},
       {"task_id": "T4", "spec": "...", "plan_ref": "...", "evidence": "..."}
     ]
   }
   ```

4. **Reviewer output:** One subagent produces per-task verdicts in a single response:
   ```json
   {
     "batch_id": "batch_T1_T3_T4",
     "reviews": [
       {"task_id": "T1", "verdict": "PASS", "evidence": {...}},
       {"task_id": "T3", "verdict": "PASS", "evidence": {...}},
       {"task_id": "T4", "verdict": "PASS", "evidence": {...}}
     ]
   }
   ```

5. **Post-collection:** Split batch review output into individual
   `.hermes/state/reviews/<task_id>.json` files. Each task gets its own review
   artifact for lineage and audit.

## Token savings (empirical)

| Batch Size | Per-Task Tokens | Batch Tokens | Savings |
|-----------|----------------|-------------|---------|
| 1 (no batch) | ~8K | ~8K | 0% |
| 2 tasks | ~16K | ~9.6K | ~40% |
| 3 tasks | ~24K | ~13K | ~46% |
| 5 tasks | ~40K | ~20K | ~50% |

Savings come from: shared context preamble (route contracts, gate definitions,
evidence classes), shared skill loading overhead, and single subagent spawn
cost. Diminishing returns beyond 3-4 tasks as per-task evidence still requires
proportional context.

## Batch guardrails

- Do NOT batch tasks that share files — reviewer must see the whole change
  surface to assess conflicts
- Do NOT batch tasks with inter-dependencies — T2's review may depend on T1's
  outcome
- Do NOT batch independent-review with dual-review — they require different
  evidence focus
- Do NOT batch across different routes — review depth differs per route
- If any batched task receives FAIL, re-review unbundled tasks individually to
  isolate the issue
