---
name: spring-cloud
description: "Spring Cloud: discovery, config, gateway, circuit breaker, Feign."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [java, spring-cloud, microservices, resilience4j, openfeign, webflux, graphql, cqrs, event-sourcing, batch, quarkus]
    related_skills: [spring-security, spring-data, ci-cd-integration, e2e-testing]
---

# Spring Cloud

## Role

Spring Cloud microservices patterns: service discovery, centralized config, API gateway, circuit breaker (Resilience4j), declarative HTTP clients (OpenFeign), reactive (WebFlux), GraphQL, event sourcing/CQRS (Axon), batch processing, and Quarkus alternative.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Building microservices with Spring Cloud
- Setting up service discovery (Eureka/Consul)
- Configuring centralized config server
- Adding circuit breakers to external service calls
- Using OpenFeign for declarative HTTP clients
- Writing reactive endpoints with WebFlux
- Implementing GraphQL APIs
- Designing event-sourced architectures
- Creating batch processing jobs

---

## Service Discovery + Config Server

```yaml
spring:
  application.name: order-service
  cloud.config.uri: ${CONFIG_SERVER_URL:http://localhost:8888}
eureka.client.serviceUrl.defaultZone: ${EUREKA_URL:http://localhost:8761/eureka}
```

**Architecture:** Config Server (git-backed) → Services pull config. Eureka → Services register + heartbeat. Gateway → Routes via Eureka discovery.

---

## Circuit Breaker (Resilience4j)

```java
@CircuitBreaker(name = "inventoryService", fallbackMethod = "inventoryFallback")
@GetMapping("/api/v1/products/{id}/availability")
public Availability checkAvailability(@PathVariable Long id) {
    return restTemplate.getForObject(
        "http://inventory-service/api/v1/stock/" + id, Availability.class);
}

public Availability inventoryFallback(Long id, Exception ex) {
    return new Availability(id, 0, "UNAVAILABLE");
}
```

```yaml
resilience4j.circuitbreaker.instances.inventoryService:
  slidingWindowSize: 10
  failureRateThreshold: 50
  waitDurationInOpenState: 30s
```

**Circuit states:** CLOSED (normal) → OPEN (short-circuited) → HALF_OPEN (testing) → CLOSED/OPEN.

**Fallback strategies:** cached value > default/safe value > error with flag > throw.

---

## OpenFeign (Declarative HTTP Clients)

```java
@FeignClient(name = "payment-service",
             fallbackFactory = PaymentClientFallbackFactory.class)
public interface PaymentClient {
    @PostMapping("/api/v1/payments")
    PaymentResponse charge(@RequestBody PaymentRequest request);
}
```

**Rules:** `fallbackFactory` (not `fallback`) for exception access. Connect timeout 5s, read 30s. Request logging at HEADERS level.

---

## Reactive (WebFlux + R2DBC)

```java
@GetMapping("/api/v1/orders")
public Flux<Order> list() { return repo.findAll(); }

@PostMapping("/api/v1/orders")
@ResponseStatus(CREATED)
public Mono<Order> create(@Valid @RequestBody Mono<CreateOrderRequest> req) {
    return req.flatMap(r -> repo.save(new Order(r.productId(), r.quantity())));
}
```

**When to use:** High-concurrency I/O (>1000 req/s), streaming data. **When NOT:** CPU-bound, simple CRUD, JPA-based (use R2DBC).

---

## Spring GraphQL

```java
@QueryMapping
public List<Order> orders(@Argument OrderStatus status) {
    return service.findByStatus(status);
}

@MutationMapping
public Order createOrder(@Argument CreateOrderInput input) { ... }

// N+1 prevention
@BatchMapping
public Map<Order, List<OrderItem>> items(List<Order> orders) {
    return service.loadItems(orders);
}
```

**Rules:** `@BatchMapping` for all relations. Query depth/complexity limits: max 10 / 200.

---

## Event Sourcing & CQRS (Axon Framework)

```java
@Aggregate
public class OrderAggregate {
    @AggregateIdentifier private String orderId;

    @CommandHandler
    public OrderAggregate(CreateOrderCommand cmd) {
        apply(new OrderCreatedEvent(cmd.orderId(), cmd.productId(), cmd.quantity()));
    }
}
```

| Pattern | When | Complexity |
|---------|------|------------|
| Transactional outbox | Guarantee event publication | Medium |
| CQRS | Separate read/write models | High |
| Event sourcing | Full audit trail | Very High |
| Saga | Distributed transactions | High |

**Rules:** Start with transactional outbox. Event schema versioning from day one. Snapshot every 100 events.

---

## Spring Batch

```java
@Bean
public Step exportStep(JobRepository repo, PlatformTransactionManager tx, ...) {
    return new StepBuilder("exportStep", repo)
        .<Order, OrderCsv>chunk(100, tx)
        .reader(reader).processor(processor).writer(writer)
        .faultTolerant()
        .skip(ValidationException.class).skipLimit(10)
        .retry(TransientDataAccessException.class).retryLimit(3)
        .build();
}
```

**Rules:** Chunk 50-200 for DB; 10-50 for API. Idempotent processor. Job parameters for re-run safety.

---

## Quarkus (Spring Alternative)

```java
@Path("/api/v1/orders")
public class OrderResource {
    @Inject OrderService service;
    @GET public List<Order> list() { return service.findAll(); }
}
```

| Criterion | Spring Boot | Quarkus | Micronaut |
|-----------|------------|---------|-----------|
| Startup | ~2-5s | ~0.5s native | ~1s |
| Memory | ~200MB+ | ~50MB native | ~80MB |
| Ecosystem | Best | Growing | Smaller |

**When Quarkus:** Serverless/Kubernetes cold-start critical. **Default:** Spring Boot.

---

## Microservices Checklist

- [ ] Circuit breaker on ALL external service calls
- [ ] Fallback methods for every circuit breaker
- [ ] Service discovery health checks
- [ ] Config server with git backend
- [ ] API Gateway rate limiting
- [ ] OpenFeign with `fallbackFactory`
- [ ] Reactive only where concurrency demands it
- [ ] Event schema versioning from day one
- [ ] Batch jobs idempotent and restartable

## Pitfalls

1. **No circuit breaker on external calls.** Cascading failure.
2. **`fallback` instead of `fallbackFactory`.** Can't log failure cause.
3. **WebFlux for simple CRUD.** Unnecessary complexity.
4. **Event sourcing without snapshotting.** Replay grows unbounded.
5. **Batch jobs without idempotency.** Restart re-processes data.

## Do Not

- Call external services without a circuit breaker
- Use WebFlux for CPU-bound or simple CRUD
- Skip event schema versioning
- Run batch jobs without `faultTolerant()` config
