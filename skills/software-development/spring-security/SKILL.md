---
name: spring-security
description: "Spring Security: SecurityFilterChain, @PreAuthorize, JWT, OAuth2."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [java, spring-security, jwt, oauth2, cors, csrf, authentication, authorization]
    related_skills: [java-ecosystem, security-review, contract-testing]
---

# Spring Security

## Role

Spring Security patterns: filter chain configuration, method-level authorization, JWT/OAuth2 authentication, CORS/CSRF hardening, multi-tenant security, and security testing.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Configuring Spring Security for APIs or web apps
- Implementing JWT or OAuth2 Resource Server
- Designing method-level `@PreAuthorize` rules
- Hardening CORS and CSRF policies
- Building multi-tenant security architectures
- Writing security tests (`@WithMockUser`, `@WithUserDetails`)
- Reviewing security-sensitive Java code

---

## Security Configuration (Stateless API)

```java
@Configuration
@EnableWebSecurity
@EnableMethodSecurity
public class SecurityConfig {
    @Bean
    public SecurityFilterChain filterChain(HttpSecurity http) throws Exception {
        return http
            .csrf(AbstractHttpConfigurer::disable)
            .sessionManagement(s -> s.sessionCreationPolicy(STATELESS))
            .authorizeHttpRequests(auth -> auth
                .requestMatchers("/api/v1/public/**").permitAll()
                .requestMatchers("/api/v1/admin/**").hasRole("ADMIN")
                .anyRequest().authenticated()
            )
            .oauth2ResourceServer(oauth2 -> oauth2.jwt(Customizer.withDefaults()))
            .build();
    }
}
```

**Stateful vs Stateless:** Use stateless for APIs. Stateful only for server-rendered apps with sessions.

---

## Method-Level Security

```java
@Service
public class OrderService {
    @PreAuthorize("hasRole('ADMIN') or @orderAuthorization.isOwner(#orderId)")
    public Order getOrder(Long orderId) { ... }

    @PreAuthorize("hasRole('USER')")
    public Order createOrder(CreateOrderRequest req) { ... }

    @PostFilter("filterObject.customerId == principal.customerId")
    public List<Order> getAllOrders() { ... }
}

@Component("orderAuthorization")
public class OrderAuthorization {
    public boolean isOwner(Long orderId) {
        var auth = SecurityContextHolder.getContext().getAuthentication();
        return orderRepository.findById(orderId)
            .map(o -> o.getOwnerId().equals(auth.getName()))
            .orElse(false);
    }
}
```

| Expression | Meaning |
|---|---|
| `hasRole('ADMIN')` | Role check |
| `hasAuthority('SCOPE_read')` | OAuth2 scope |
| `@beanName.method(#param)` | Custom authorization |
| `authentication.principal` | Principal object |

---

## JWT Authentication

```java
@Bean
public SecurityFilterChain jwtFilterChain(HttpSecurity http) throws Exception {
    return http
        .oauth2ResourceServer(oauth2 -> oauth2.jwt(jwt -> jwt
            .jwtAuthenticationConverter(jwtConverter())))
        .build();
}
```

```yaml
spring:
  security:
    oauth2:
      resourceserver:
        jwt:
          issuer-uri: ${AUTH_SERVER_URL}
          jwk-set-uri: ${AUTH_SERVER_URL}/.well-known/jwks.json
```

**JWT Pitfalls:**
1. `issuer-uri` trailing slash mismatch → 401.
2. Always use `jwk-set-uri` for key rotation — never hardcode a single public key.
3. Validate custom claims in `jwtAuthenticationConverter`, not in every controller.

---

## OAuth2 Resource Server

```yaml
spring:
  security:
    oauth2:
      resourceserver:
        jwt:
          issuer-uri: https://auth.example.com/realms/my-realm
```

**Multi-tenant — resolve tenant from JWT claim:**
```java
converter.setJwtGrantedAuthoritiesConverter(jwt -> {
    var tenantId = jwt.getClaimAsString("tenant_id");
    var roles = jwt.getClaimAsStringList("roles");
    return roles.stream()
        .map(role -> new SimpleGrantedAuthority(tenantId + "_" + role))
        .collect(Collectors.toSet());
});
```

---

## CORS Configuration

```java
@Bean
public CorsConfigurationSource corsConfigurationSource() {
    var config = new CorsConfiguration();
    config.setAllowedOrigins(List.of("https://app.example.com"));
    config.setAllowedMethods(List.of("GET", "POST", "PUT", "DELETE", "OPTIONS"));
    config.setAllowedHeaders(List.of("Authorization", "Content-Type"));
    config.setAllowCredentials(true);
    config.setMaxAge(3600L);
    var source = new UrlBasedCorsConfigurationSource();
    source.registerCorsConfiguration("/api/**", config);
    return source;
}
```

**Rules:** Never `allowedOrigins("*")` with `allowCredentials(true)`. `exposedHeaders` for headers browser JS can read.

---

## CSRF Protection

```java
// Stateless API: DISABLE — tokens don't use cookies
http.csrf(AbstractHttpConfigurer::disable);
```

CSRF attack vector only applies to cookie-based sessions. Stateless JWT APIs are immune.

---

## Security Testing

```java
@WebMvcTest(OrderController.class)
@Import(SecurityConfig.class)
class OrderControllerSecurityTest {
    @Autowired MockMvc mvc;

    @Test @WithMockUser(roles = "USER")
    void shouldAllowUserToViewOrders() throws Exception {
        mvc.perform(get("/api/v1/orders")).andExpect(status().isOk());
    }

    @Test @WithMockUser(roles = "USER")
    void shouldRejectUserFromAdminEndpoint() throws Exception {
        mvc.perform(get("/api/v1/admin/users")).andExpect(status().isForbidden());
    }

    @Test
    void shouldRejectUnauthenticatedRequests() throws Exception {
        mvc.perform(get("/api/v1/orders")).andExpect(status().isUnauthorized());
    }
}
```

---

## Security Checklist

- [ ] `SecurityFilterChain` with explicit rules
- [ ] `@PreAuthorize` on all non-public service methods
- [ ] JWT issuer-uri validated; JWK rotation via `jwk-set-uri`
- [ ] CORS: explicit `allowedOrigins`, NOT `"*"`
- [ ] CSRF: disabled only for stateless APIs (document reason)
- [ ] BCrypt work factor ≥ 10
- [ ] Negative security tests: unauthenticated→401, unauthorized→403

## Pitfalls

1. **`csrf().disable()` without documenting WHY.**
2. **`permitAll()` on too-broad patterns.**
3. **Hardcoding JWT secrets in application.yml.**
4. **Missing negative security tests.**
5. **JWT without issuer validation — any JWT accepted.**

## Do Not

- Use `permitAll()` on `"/**"`
- Trust client-provided user IDs in `@PreAuthorize`
- Disable CSRF without stateless rationale
- Skip negative security tests (401/403)
