# Exploration Result: <title>

## Result

```text
[exploration-result]
hypothesis: <what was tested>
experiment_run: <what was actually executed>
observed_result: <key evidence or behavior>
decision: <keep | discard | inconclusive>
implications:
- <what this means for design, implementation, or scope>
- <what this rules in or out>
next_recommendation: <promote to lean | promote to full | run one follow-up spike | stop>
reroute_readiness: <ready | not_ready>
follow_up_question: <new narrower exploratory question if continuing | none>
```

Rules:
- report observed result, not hoped-for result
- if inconclusive, state the limiting factor explicitly
- if promoting to lean/full, say why exploration is no longer the main task
- if `reroute_readiness: ready` but exploration continues, `follow_up_question` must name the new narrower question instead of restating the already-answered primary question
