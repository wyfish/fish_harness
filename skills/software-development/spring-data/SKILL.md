---
name: spring-data
description: "Advanced JPA: N+1 detection, locking, read/write split, projections."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [java, spring-data, jpa, querydsl, flyway, projections, locking, datasource]
    related_skills: [java-ecosystem, database-migration, performance-testing]
---

# Spring Data

## Role

Advanced JPA and data access patterns: N+1 detection and prevention, optimistic locking, read/write splitting, multiple datasources, projections, QueryDSL dynamic queries, Specification pattern, and Flyway migration integration.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Debugging N+1 query problems in Spring Data JPA
- Implementing optimistic locking with `@Version`
- Setting up read/write database splitting
- Configuring multiple datasources
- Designing type-safe dynamic queries with QueryDSL
- Using Specification for composable query predicates
- Integrating Flyway with Spring Boot

---

## N+1 Detection and Fix

```java
// BAD: N+1 — 1 query for orders + N queries for items
List<Order> orders = repo.findAll();
orders.forEach(o -> o.getItems().size());

// GOOD: Fetch join
@Query("SELECT DISTINCT o FROM Order o LEFT JOIN FETCH o.items")
List<Order> findAllWithItems();

// GOOD: EntityGraph
@EntityGraph(attributePaths = {"items", "items.product"})
List<Order> findAll();
```

**Detection:** `spring.jpa.show-sql=true` + look for repeated SELECTs. Production: JDBC logging + APM.

**Fix priority:** JOIN FETCH (explicit) → @EntityGraph (declarative) → @BatchSize (mitigation).

---

## Optimistic Locking (@Version)

```java
@Entity
public class Order {
    @Version
    private Long version;  // auto-incremented on every update
}

@Service
public class OrderService {
    @Transactional
    @Retryable(retryFor = OptimisticLockingFailureException.class, maxAttempts = 3)
    public Order confirmOrder(Long orderId) {
        Order order = repo.findById(orderId).orElseThrow();
        order.setStatus(OrderStatus.CONFIRMED);
        return repo.save(order);  // version mismatch → exception → retry
    }
}
```

**Rules:** Every entity with concurrent write risk MUST have `@Version`. HTTP 409 for client-facing APIs.

---

## Read/Write Splitting

```java
public class ReadWriteRoutingDataSource extends AbstractRoutingDataSource {
    @Override
    protected Object determineCurrentLookupKey() {
        return TransactionSynchronizationManager.isCurrentTransactionReadOnly()
            ? DataSourceType.READ : DataSourceType.WRITE;
    }
}
```

```yaml
app:
  datasource:
    write:
      url: jdbc:postgresql://primary.db:5432/app
    read:
      url: jdbc:postgresql://replica.db:5432/app
```

**Rules:** `@Transactional(readOnly=true)` → auto-routes to read replica. Accept eventual consistency for reads.

---

## Multiple Datasources

```java
@Bean @Primary
@ConfigurationProperties("app.datasource.orders")
public DataSource ordersDataSource() { return DataSourceBuilder.create().build(); }

@Bean
@ConfigurationProperties("app.datasource.analytics")
public DataSource analyticsDataSource() { return DataSourceBuilder.create().build(); }
```

**Rules:** One `@Primary` datasource. Separate `@EntityScan` + `@EnableJpaRepositories` per datasource. `@Transactional("ordersTransactionManager")` for qualifier.

---

## Projections (avoid loading full entities)

```java
// DTO projection — only loads needed columns
public record OrderSummary(Long id, String status, BigDecimal total) {}

@Query("SELECT new com.example.OrderSummary(o.id, o.status, o.total) FROM Order o")
List<OrderSummary> findSummaries();

// Interface projection — Spring Data auto-maps
public interface OrderProjection {
    Long getId();
    String getStatus();
    @Value("#{target.customer.name}")
    String getCustomerName();
}
```

**Rules:** DTO projections up to 10x faster. Never load full `@Entity` when only 2-3 fields needed.

---

## QueryDSL (Type-Safe Dynamic Queries)

```java
public List<Order> search(OrderFilter filter) {
    QOrder order = QOrder.order;
    var query = new JPAQueryFactory(em).selectFrom(order);
    if (filter.getStatus() != null) query.where(order.status.eq(filter.getStatus()));
    if (filter.getMinTotal() != null) query.where(order.total.goe(filter.getMinTotal()));
    return query.orderBy(order.createdAt.desc()).fetch();
}
```

**When QueryDSL over Specification:** complex boolean logic, subqueries, joins.

---

## Specification Pattern

```java
public static Specification<Order> hasStatus(OrderStatus status) {
    return (root, query, cb) -> status == null ? null : cb.equal(root.get("status"), status);
}

Specification<Order> spec = Specification.where(hasStatus(PENDING))
    .and(totalGreaterThan(new BigDecimal("100")));
List<Order> orders = repo.findAll(spec);
```

---

## Flyway + JPA

```yaml
spring:
  jpa.hibernate.ddl-auto: validate  # never "update"
  flyway.enabled: true
```

**Rules:** `ddl-auto=validate` in production. Flyway migrations version-controlled. Never delete applied migration files.

---

## Review Checklist

- [ ] `@Version` on all entities with concurrent write risk
- [ ] `JOIN FETCH` or `@EntityGraph` for EAGER relations
- [ ] Projections for read-heavy endpoints
- [ ] `ddl-auto=validate` in production
- [ ] Read/write splitting with `@Transactional(readOnly=true)`
- [ ] Connection pool tuned per environment

## Pitfalls

1. **`ddl-auto=update` in production.** Schema corruption.
2. **EAGER fetching on `@ManyToOne`.** Default JPA → N+1.
3. **Missing `@Version`.** Silent data loss on concurrent edits.
4. **Multi-datasource without transaction manager qualifier.**

## Do Not

- Use `ddl-auto=update` outside disposable local dev
- Load full entities for list endpoints — use projections
- Skip `@Version` on entities with concurrent modification
- Delete Flyway migration files after applying
