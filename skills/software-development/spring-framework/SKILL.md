---
name: spring-framework
description: "Spring Boot: layered arch, validation, caching, logging, MapStruct."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [java, spring, spring-boot, validation, caching, logging, kotlin, mapstruct, assertj]
    related_skills: [spring-security, spring-data, java-ecosystem, error-handling-patterns, performance-testing]
---

# Spring Framework

## Role

Spring Boot core patterns: layered architecture, bean validation, caching, structured logging, Kotlin coroutines, MapStruct DTO mapping, AssertJ fluent assertions. For security, load `spring-security`. For data access, load `spring-data`. For microservices, load `spring-cloud`.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Designing Spring Boot application structure
- Implementing validation (@Valid, custom validators)
- Setting up caching (Caffeine/Redis)
- Configuring structured logging (Logback JSON/MDC)
- Using Kotlin coroutines with Spring
- Mapping DTOs with MapStruct
- Writing assertions with AssertJ

---

## Spring Boot Patterns

### Layered Architecture

```
Controller → validates, maps DTOs, HTTP (thin — no business logic)
Service    → business logic, transactions, orchestration
Repository → data access (JPA/MyBatis/JdbcTemplate)
Domain     → entities, value objects, domain exceptions (POJOs)
```

### Exception Handling

```java
@RestControllerAdvice
public class GlobalExceptionHandler {
    @ExceptionHandler(OrderNotFoundException.class)
    @ResponseStatus(NOT_FOUND)
    public ErrorResponse handleNotFound(OrderNotFoundException ex) {
        return new ErrorResponse("ORDER_NOT_FOUND", ex.getMessage());
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    @ResponseStatus(BAD_REQUEST)
    public ErrorResponse handleValidation(MethodArgumentNotValidException ex) {
        var details = ex.getBindingResult().getFieldErrors().stream()
            .map(e -> new FieldError(e.getField(), e.getDefaultMessage()))
            .toList();
        return new ErrorResponse("VALIDATION_ERROR", "Invalid input", details);
    }

    @ExceptionHandler(Exception.class)
    @ResponseStatus(INTERNAL_SERVER_ERROR)
    public ErrorResponse handleUnknown(Exception ex) {
        log.error("Unhandled exception", ex);
        return new ErrorResponse("INTERNAL_ERROR", "An unexpected error occurred");
    }
}
```

---

## Bean Validation

```java
public record CreateOrderRequest(
    @NotBlank String productId,
    @Min(1) @Max(999) int quantity,
    @Email String email,
    @Future LocalDate deliveryDate
) {}

// Custom validator
@Constraint(validatedBy = ValidShippingAddressValidator.class)
@Target(FIELD) @Retention(RUNTIME)
public @interface ValidShippingAddress {
    String message() default "Invalid shipping address";
}
```

**Rules:**
- Jakarta Bean Validation 3.0 annotations on DTOs/records.
- Custom validators with `@Constraint` for domain-specific rules.
- `@Validated` on controller class for method-level validation groups.

---

## Caching

```java
@Configuration
@EnableCaching
public class CacheConfig {
    @Bean
    public CacheManager cacheManager() {
        return new CaffeineCacheManager("products", "orders") {{
            setCaffeine(Caffeine.newBuilder()
                .expireAfterWrite(10, TimeUnit.MINUTES)
                .maximumSize(10_000));
        }};
    }
}

@Service
public class ProductService {
    @Cacheable(value = "products", key = "#id")
    public Product getProduct(Long id) { return repo.findById(id).orElseThrow(); }

    @CacheEvict(value = "products", key = "#id")
    public Product updateProduct(Long id, UpdateProductRequest req) { ... }

    @CachePut(value = "products", key = "#result.id")
    public Product createProduct(CreateProductRequest req) { ... }
}
```

**Cache selection:** Caffeine (local) for single-instance. Redis (`spring-boot-starter-data-redis`) for distributed.

**Pitfall:** `@Cacheable` on methods called from within the same class bypasses the proxy — extract to a separate `@Component`.

---

## Structured Logging (SLF4J + Logback)

```xml
<!-- logback-spring.xml -->
<appender name="JSON" class="ch.qos.logback.core.ConsoleAppender">
    <encoder class="net.logstash.logback.encoder.LogstashEncoder"/>
</appender>
```

```java
@Component
public class RequestLoggingFilter extends OncePerRequestFilter {
    protected void doFilterInternal(HttpServletRequest req, HttpServletResponse res, FilterChain chain) {
        MDC.put("requestId", UUID.randomUUID().toString());
        MDC.put("userId", SecurityContextHolder.getContext().getAuthentication() != null
            ? SecurityContextHolder.getContext().getAuthentication().getName() : "anonymous");
        try { chain.doFilter(req, res); }
        finally { MDC.clear(); }
    }
}
```

**Rules:** JSON format for production (ELK/Splunk). MDC context: `requestId`, `userId`, `traceId`. Never log secrets at INFO level.

---

## Kotlin Coroutines

```kotlin
// Structured concurrency
suspend fun processBatch(items: List<Item>) = coroutineScope {
    items.map { async { processOne(it) } }.awaitAll()
}

// Suspend function in Spring controller
@RestController
class OrderController(@Autowired val service: OrderService) {
    @GetMapping("/api/v1/orders")
    suspend fun list(): List<Order> = service.findAll()
}
```

**Rules:** `coroutineScope` for structured concurrency. `Dispatchers.IO` for I/O; `Dispatchers.Default` for CPU. Never `GlobalScope`.

---

## MapStruct (DTO Mapping)

```java
@Mapper(componentModel = "spring")
public interface OrderMapper {
    @Mapping(target = "customerName", source = "customer.name")
    @Mapping(target = "itemCount", expression = "java(order.getItems().size())")
    OrderResponse toResponse(Order order);
    List<OrderResponse> toResponseList(List<Order> orders);
}
```

**Rules:** `componentModel = "spring"` for DI. Generated code never committed. Complex mappings use `expression`.

---

## AssertJ (Fluent Assertions)

```java
assertThat(orders)
    .hasSize(3)
    .extracting(Order::getStatus)
    .containsExactly("PENDING", "CONFIRMED", "SHIPPED");

assertThatThrownBy(() -> service.create(invalidRequest))
    .isInstanceOf(ValidationException.class)
    .hasMessageContaining("quantity");
```

---

## Review Checklist

- [ ] Controller thin — no business logic
- [ ] `@Transactional` on Services; constructor injection
- [ ] Global `@RestControllerAdvice`
- [ ] Structured logging with MDC context
- [ ] Caching for read-heavy endpoints
- [ ] Bean validation annotations on all DTOs
- [ ] MapStruct for entity↔DTO mapping

## Pitfalls

1. **`@Transactional` on controllers.** Place in service layer.
2. **Field injection.** Always constructor injection.
3. **`@Cacheable` self-invocation.** Extract to separate component.
4. **MDC leak across threads.** `MDC.clear()` in `finally` block.
5. **Kotlin `GlobalScope`.** Leaks coroutines.

## Do Not

- Inject with `@Autowired` on fields (use constructor)
- Hardcode secrets in `application.yml`
- Use `BeanUtils.copyProperties` when MapStruct is available
- Return stack traces in API error responses
