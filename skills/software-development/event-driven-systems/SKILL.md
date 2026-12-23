---
name: event-driven-systems
description: "Event-driven systems, queues, webhooks, delivery guarantees."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [events, messaging, kafka, rabbitmq, nats, webhooks, async]
    related_skills: [api-design-standards, design-spec, error-handling-patterns, observability-standards, contract-testing]
---

# Event-Driven Systems

## Role

Design and review event-driven services, message brokers, asynchronous jobs, and webhook integrations. Preserve explicit delivery, ordering, replay, idempotency, and compatibility behavior.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Adding or changing Kafka, RabbitMQ, NATS, queue, stream, or event-bus behavior
- Designing webhook delivery, retry, signature, or subscription lifecycle
- Changing event schemas, consumers, producers, or asynchronous workflows

## Route Guidance

- Contract/topology/partitioning change → `lean` or `full` via `design-spec`.
- Small consumer/producer behavior change with stable contract → `lean`.
- Use `api-design-standards` for public schemas and `contract-testing` for consumer/provider compatibility.
- Use `error-handling-patterns` for retry/circuit-breaker behavior and `observability-standards` for lag, delivery, and dead-letter signals.

## Minimum Event Contract

Every changed event or message should define:

- event type, version, producer, consumer, and ownership
- key/partition/order semantics
- delivery guarantee and duplicate behavior
- idempotency key and deduplication window
- retry/backoff, dead-letter, poison-message handling
- replay/backfill behavior and migration compatibility
- schema evolution and rollout/rollback sequence

## Verification Checklist

- [ ] Producer and consumer contracts are versioned
- [ ] Duplicate, out-of-order, delayed, and replayed messages are tested
- [ ] Retry does not amplify side effects
- [ ] Dead-letter handling and operator recovery are defined
- [ ] Observability covers publish, consume, lag, failure, and redelivery
- [ ] Compatibility is tested before producer rollout
- [ ] Rollback does not strand or corrupt messages

## Pitfalls

- At-least-once delivery requires idempotency; retries alone are unsafe.
- Schema compatibility must include old consumers and replayed messages.
- Publish success does not prove downstream business completion.

## Do Not

- assume at-least-once delivery behaves like exactly-once
- add retries without idempotency and backoff
- change an event schema without consumer compatibility evidence
- treat a queue publish success as proof of downstream business completion
