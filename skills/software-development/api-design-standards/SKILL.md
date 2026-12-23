---
name: api-design-standards
description: "Use when designing REST, GraphQL, or gRPC APIs."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [api, design, rest, graphql, grpc, standards]
    related_skills: [design-spec, contract-testing, documentation-standards, dual-review]
---

# API Design Standards

## Role

API design conventions for REST, GraphQL, and gRPC APIs. Use when designing new endpoints, reviewing API changes, or establishing project-wide API standards. Complements `design-spec` (architecture decisions) and `contract-testing` (integration boundaries).

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- Designing a new API (REST, GraphQL, or gRPC)
- Reviewing API changes during dual-review
- Establishing API conventions for a new project
- Deciding between REST vs GraphQL vs gRPC

## REST API Conventions

### URL Design

```
GET    /api/v1/users              # List
GET    /api/v1/users/:id          # Read
POST   /api/v1/users              # Create
PUT    /api/v1/users/:id          # Full update
PATCH  /api/v1/users/:id          # Partial update
DELETE /api/v1/users/:id          # Delete
GET    /api/v1/users/:id/orders   # Nested (max 2 levels)
```

**Rules:** plural nouns (no verbs), kebab-case, max 2 nesting levels.

### Versioning

URL-based: `/api/v1/`, `/api/v2/`. Breaking changes → new version. Adding optional fields or new endpoints is non-breaking.

### Status Codes

| Code | Use |
|------|-----|
| 200 | Success (GET, PUT, PATCH) |
| 201 | Created (POST) |
| 204 | No content (DELETE) |
| 400 | Bad request / validation |
| 401 | Unauthenticated |
| 403 | Forbidden |
| 404 | Not found |
| 409 | Conflict |
| 422 | Unprocessable |
| 429 | Rate limited |

### Error Envelope

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Invalid input",
    "details": [{"field": "email", "reason": "must be valid"}],
    "request_id": "req_abc123"
  }
}
```

### Pagination

Cursor-based for large datasets; page-based otherwise. Always include `has_more` or `total_pages`.

### Filtering & Sorting

```bash
GET /api/v1/orders?status=pending&sort=-created_at
GET /api/v1/users?q=john&fields=id,name,email
```

## GraphQL Conventions

- Types: PascalCase, Fields: camelCase, Enums: UPPER_SNAKE_CASE
- Mutations: verbNoun (`createOrder`)
- Relay-style pagination (Connection/Edge/PageInfo)

## gRPC Conventions

- Service: PascalCase + `Service`, Methods: verbNoun
- Request/Response: MethodName + `Request`/`Response`
- Use `google.rpc.Status` for errors

## Decision Matrix

| Criterion | REST | GraphQL | gRPC |
|-----------|------|---------|------|
| Public API | Best | Good | Poor |
| Mobile | Good | Best | Poor |
| Service-to-service | Good | Overkill | Best |
| Caching | Best | Hard | None |

Default: REST for public, gRPC for internal, GraphQL for flexible mobile queries.

## API Review Checklist

- [ ] Plural nouns, no verbs in URLs
- [ ] Consistent error envelope
- [ ] Pagination on all list endpoints
- [ ] Versioning strategy documented
- [ ] Idempotency key for POST/PUT
- [ ] Rate limits documented
- [ ] Deprecated fields have sunset dates

## Pitfalls

1. **Using verbs in URLs** — use HTTP methods, not `/getUsers`.
2. **No pagination** — 10,000-item responses break clients.
3. **Inconsistent error formats** — one shape across all endpoints.
4. **Hiding breaking changes** — adding a required field IS breaking.

## Do Not

- Use verbs in URLs
- Expose internal IDs without enumeration risk checks
- Ship an API without versioning strategy
