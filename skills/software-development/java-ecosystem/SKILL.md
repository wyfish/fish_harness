---
name: java-ecosystem
description: "Use when building Java with Gradle, Maven, JUnit, Spring."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [java, kotlin, gradle, maven, junit, spring]
    related_skills: [spring-framework, spring-security, spring-data, spring-cloud]
---

# Java Ecosystem

## Role

Java/Kotlin ecosystem foundations: Gradle/Maven build, project structure, JUnit test pyramid, JVM tuning, and review checklist. For Spring specifics, load the specialized sub-skills:

| Need | Load |
|------|------|
| Spring Boot core, validation, caching, logging, MapStruct, AssertJ | `spring-framework` |
| Spring Security, JWT, OAuth2, CORS/CSRF, security testing | `spring-security` |
| JPA, optimistic locking, read/write splitting, QueryDSL, Flyway | `spring-data` |
| Microservices, Resilience4j, OpenFeign, WebFlux, GraphQL, Batch | `spring-cloud` |

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Setting up Java/Kotlin project with Gradle or Maven
- Designing/test architecture decisions
- Tuning JVM performance
- Reviewing Java code during dual-review

---

## Build: Gradle vs Maven

| Criterion | Gradle (Kotlin DSL) | Maven |
|-----------|---------------------|-------|
| Speed | Fast (incremental, cache, parallel) | Slower |
| Config | Code (Kotlin/Groovy) | XML |
| Multi-module | First-class | Good |
| Plugin ecosystem | Large | Very large |

**Default:** Gradle + Kotlin DSL. Maven for legacy shops.

> **Version currency:** pinned versions in examples (Spring Boot, Gradle plugins,
> JDK) are snapshots from when this skill was last updated. Always check for the
> latest stable release before adopting them in a new project.

### Gradle Performance
```kotlin
// gradle.properties
org.gradle.parallel=true
org.gradle.caching=true
org.gradle.jvmargs=-Xmx2g -XX:MaxMetaspaceSize=512m
org.gradle.daemon=true
```

### Maven Wrapper
```bash
mvn wrapper:wrapper -Dmaven=3.9.9
./mvnw clean verify  # no local Maven required
```
Committed files: `.mvn/wrapper/maven-wrapper.jar`, `mvnw`, `mvnw.cmd`.

---

## Project Structure

```
src/main/java/com/example/
├── feature/order/
│   ├── OrderController.java
│   ├── OrderService.java
│   ├── OrderRepository.java
│   └── dto/
├── common/
│   ├── config/
│   ├── exception/       # @RestControllerAdvice
│   └── logging/         # MDC filters
└── Application.java

src/test/java/com/example/
├── feature/order/
│   ├── OrderControllerTest.java       # @WebMvcTest
│   ├── OrderServiceTest.java          # @ExtendWith(MockitoExtension)
│   ├── OrderRepositoryTest.java       # @DataJpaTest + Testcontainers
│   └── OrderIntegrationTest.java      # @SpringBootTest
└── archunit/                           # Architecture tests
```

---

## Testing Deep-Dive

### Test Pyramid

```
E2E           @SpringBootTest(webEnvironment=RANDOM_PORT)       slow, few
Integration   @SpringBootTest + TestRestTemplate/MockMvc        medium
Slice         @WebMvcTest / @DataJpaTest / @JsonTest             fast
Unit          MockitoExtension + pure JUnit                      fastest
```

### Unit — Service
```java
@ExtendWith(MockitoExtension.class)
class OrderServiceTest {
    @Mock OrderRepository repo;
    @Mock PaymentGateway payment;
    @InjectMocks OrderService service;

    @Test
    void shouldCreateOrderAndChargePayment() {
        when(repo.save(any())).thenReturn(mockOrder);
        when(payment.charge(any())).thenReturn(new PaymentResult("OK"));
        var result = service.create(new CreateOrderRequest("item-1", 2));
        assertThat(result.status()).isEqualTo("CONFIRMED");
        verify(payment).charge(argThat(c -> c.amount().compareTo(BigDecimal.TEN) > 0));
    }
}
```

### Slice — Controller (@WebMvcTest)
```java
@WebMvcTest(OrderController.class)
class OrderControllerTest {
    @Autowired MockMvc mvc;
    @MockBean OrderService service;

    @Test @WithMockUser(roles = "USER")
    void shouldReturnOrderList() throws Exception {
        when(service.list(any())).thenReturn(List.of(mockOrder));
        mvc.perform(get("/api/v1/orders").param("status", "PENDING"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$[0].status").value("PENDING"));
    }
}
```

### Slice — Repository (@DataJpaTest + Testcontainers)
```java
@DataJpaTest @Testcontainers
@AutoConfigureTestDatabase(replace = NONE)
class OrderRepositoryTest {
    @Container
    static PostgreSQLContainer<?> postgres = new PostgreSQLContainer<>("postgres:16");

    @DynamicPropertySource
    static void props(DynamicPropertyRegistry r) {
        r.add("spring.datasource.url", postgres::getJdbcUrl);
    }

    @Autowired OrderRepository repo;
    @Autowired TestEntityManager em;

    @Test
    void shouldFindOrdersByStatus() {
        em.persist(new Order("PENDING"));
        em.persist(new Order("CONFIRMED"));
        em.flush();
        assertThat(repo.findByStatus("PENDING")).hasSize(1);
    }
}
```

### Architecture Tests (ArchUnit)
```java
@Test
void servicesShouldNotDependOnControllers() {
    noClasses().that().resideInAPackage("..service..")
        .should().dependOnClassesThat().resideInAPackage("..controller..")
        .check(classes);
}
```

---

## Gradle Setup
```kotlin
plugins {
    java
    id("org.springframework.boot") version "3.3.0"
    id("io.spring.dependency-management") version "1.1.5"
    id("org.flywaydb.flyway") version "10.15.0"
}
java { toolchain { languageVersion = JavaLanguageVersion.of(21) } }
dependencies {
    implementation("org.springframework.boot:spring-boot-starter-web")
    implementation("org.springframework.boot:spring-boot-starter-data-jpa")
    implementation("org.springframework.boot:spring-boot-starter-security")
    implementation("org.springframework.boot:spring-boot-starter-validation")
    implementation("org.flywaydb:flyway-core")
    implementation("org.flywaydb:flyway-database-postgresql")
    runtimeOnly("org.postgresql:postgresql")
    testImplementation("org.springframework.boot:spring-boot-starter-test")
    testImplementation("org.springframework.security:spring-security-test")
    testImplementation("org.testcontainers:postgresql")
    testImplementation("com.tngtech.archunit:archunit-junit5:1.3.0")
}
tasks.withType<Test> { useJUnitPlatform() }
```

---

## JVM Tuning

```bash
java -jar app.jar \
  -Xms2g -Xmx2g \                          # fixed heap
  -XX:+UseG1GC \                            # G1 for 4-32GB heaps
  -XX:MaxGCPauseMillis=200 \
  -XX:+HeapDumpOnOutOfMemoryError \
  -XX:HeapDumpPath=/var/log/app/heapdump.hprof \
  -XX:+ExitOnOutOfMemoryError \             # k8s will restart
  -Djava.security.egd=file:/dev/./urandom
```

**GC selection:** G1 for 4-32GB. ZGC for <1ms pause (Java 21+). ParallelGC for batch.

---

## Review Checklist

- [ ] Controller thin — no business logic, no direct Repository calls
- [ ] `@Transactional` on Services; constructor injection everywhere
- [ ] Tests: unit (Mockito) + slice (@WebMvcTest/@DataJpaTest) + integration (@SpringBootTest)
- [ ] Database: Flyway/Liquibase migrations, no ddl-auto=update
- [ ] Security: method-level @PreAuthorize, stateless sessions, JWT/OAuth2
- [ ] JPA: @EntityGraph/@Query fetch joins for N+1 prevention
- [ ] Global @RestControllerAdvice — no bare exceptions to clients
- [ ] Connection pool tuned per environment (dev=10, prod=20)
- [ ] Circuit breaker on external service calls

## Pitfalls

1. **`@Transactional` on controllers.** Transactions in service layer.
2. **Auto-DDL in production.** `ddl-auto=update` → schema corruption. Flyway only.
3. **Field injection.** Hard to test, hides dependencies. Constructor injection.
4. **N+1 queries.** EAGER fetching + loops. Use `JOIN FETCH` or `@EntityGraph`.
5. **No connection pool tuning.** Default HikariCP=10 is dev-only.
6. **Bare exceptions to clients.** Stack traces leak internals.

## Do Not

- Use `ddl-auto=update` in production
- Inject with `@Autowired` on fields
- Load eager entity graphs without explicit fetch join
- Return stack traces in API error responses
- Call external services without circuit breaker
- Hardcode secrets in `application.yml`
