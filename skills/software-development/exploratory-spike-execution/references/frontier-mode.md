# Frontier Mode: What to Spike Next

When spikes already exist and the user asks what to spike next, look for these risk patterns.

## Discovery Patterns

### Integration Risks
Two validated spikes that touch the same resource but were tested independently.
Example: Spikes 001 (WebSocket streaming) and 003 (database write path) both touch the message broker — tested in isolation, never together.

### Data Handoffs
Spike A's output was assumed compatible with spike B's input, but this was never proven.
Example: Spike 002 produces JSON; spike 004 consumes it — but nobody tested whether spike 002's schema matches spike 004's expectations.

### Gaps in the Vision
Capabilities that were assumed in the architecture but never proven feasible.
Example: The design assumes real-time sync, but no spike tested whether the chosen library can sustain the required throughput.

### Alternative Approaches
Different angles for spikes that returned PARTIAL or INVALIDATED. What other approach might work?
Example: Spike 003 returned PARTIAL (works but only for <100 records). What if we used batch processing instead of streaming?

## Proposal Format

Propose 2-4 candidates as Given/When/Then, ordered by the risk most likely to kill the idea:

| # | Spike | Validates (Given/When/Then) | Risk | Why Now |
|---|-------|----------------------------|------|---------|
| 005 | ws-db-transaction | Given a WebSocket message and concurrent DB write, when both complete, then either both succeed or both rollback | High | Spikes 001+003 were tested independently |

Let the user pick. Do not propose spikes for already-settled questions.