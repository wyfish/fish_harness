---
name: contract-testing
description: "API contract testing between services (Pact, OpenAPI schema)."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [contract-testing, pact, api, integration, schema, microservice]
    related_skills: [test-driven-development, ci-cd-integration, dual-review]
---

# Contract Testing

## Role

Contract testing standards. Use when services communicate over APIs and you need to verify that changes don't break consumers. Complements `test-driven-development` — contract tests verify integration boundaries, not internal logic.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- Adding or changing an API endpoint that has known consumers
- Setting up contract tests between two services
- Consumer reports that a provider change broke their integration
- Verifying an OpenAPI/Swagger spec matches implementation
- Migrating from hand-rolled integration tests to contract tests

## Two Approaches

| Approach | When | Tool |
|----------|------|------|
| **Consumer-Driven** | Multiple consumers, need independent deployability | Pact |
| **Schema Validation** | OpenAPI spec exists, want to verify implementation matches spec | schemathesis / dredd |

Use consumer-driven when you have 2+ consumers. Use schema validation when you publish an OpenAPI spec.

## Consumer-Driven Contract Testing (Pact)

### Architecture

```
Consumer Service          Provider Service
     |                         |
     | 1. Define expectations  |
     |    (given X, expect Y)  |
     |------------------------>|
     |                         |
     | 2. Generate contract    |
     |    (JSON file)          |
     |                         |
     | 3. Share contract       |
     |    (Pact Broker)        |
     |                         |
     |                   4. Verify provider
     |                      meets all consumer
     |                      contracts
```

### Consumer Test (Python + pact-python)

```python
import pytest
from pact import Consumer, Provider

@pytest.fixture
def pact():
    pact = Consumer('OrderService').has_pact_with(Provider('InventoryService'))
    pact.start_service()
    yield pact
    pact.stop_service()

def test_get_product(pact):
    # Define what the consumer EXPECTS the provider to return
    expected = {
        'product_id': 'prod_123',
        'name': 'Widget',
        'stock': 42
    }

    (pact
     .given('product prod_123 exists')
     .upon_receiving('a request for product prod_123')
     .with_request('GET', '/api/v1/products/prod_123')
     .will_respond_with(200, body=expected))

    with pact:
        # This makes a real HTTP call to the Pact mock server
        product = inventory_client.get_product('prod_123')
        assert product.name == 'Widget'
        assert product.stock == 42
```

### Provider Verification

```python
import pytest
from pact import Verifier

def test_provider_meets_contracts():
    verifier = Verifier(provider='InventoryService')
    
    # Verify against all consumer contracts from the Pact Broker
    success, logs = verifier.verify_pacts(
        'http://pact-broker.example.com/pacts/provider/InventoryService/latest',
        provider_url='http://localhost:8000',
    )
    assert success == 0, f"Contract verification failed:\n{logs}"
```

### CI Integration

Provider verification runs in the provider's CI on every PR:

```yaml
# In provider repo's .github/workflows/ci.yml
contract-test:
  runs-on: ubuntu-latest
  services:
    pact-broker:
      image: pactfoundation/pact-broker
  steps:
    - name: Start provider
      run: python -m inventory_service &
    - name: Verify consumer contracts
      run: |
        pip install pact-python
        pytest tests/contract/test_provider_verification.py
```

**When verification fails:**
- The provider change would break at least one consumer
- Options: (a) don't make the breaking change, (b) coordinate with consumer teams, (c) version the API
- Never merge a PR that breaks an existing consumer contract without explicit consumer agreement

## Schema Validation (OpenAPI)

### Verify implementation matches spec

```bash
pip install schemathesis
```

```bash
# Auto-generate and run tests from OpenAPI spec
schemathesis run http://localhost:8000/openapi.json

# Check for regressions by comparing to baseline
schemathesis run --cassette-path=cassette.yaml http://localhost:8000/openapi.json
schemathesis replay cassette.yaml
```

### Schema drift detection

Add to CI:

```yaml
schema-check:
  runs-on: ubuntu-latest
  steps:
    - name: Start server
      run: python -m myapp &
    - name: Check schema compliance
      run: |
        pip install schemathesis
        schemathesis run http://localhost:8000/openapi.json --checks all
```

### Response schema test (pytest + jsonschema)

```python
import jsonschema
import json

def test_get_order_response_matches_schema():
    """Verify actual response matches the documented schema."""
    response = client.get('/api/v1/orders/ord_789')
    assert response.status_code == 200

    # Load the OpenAPI schema, extract the response schema
    with open('openapi.json') as f:
        spec = json.load(f)

    response_schema = (
        spec['paths']['/api/v1/orders/{order_id}']
        ['get']['responses']['200']['content']
        ['application/json']['schema']
    )

    jsonschema.validate(response.json(), response_schema)
```

## Contract Test Decision Rules

| Situation | Action |
|-----------|--------|
| Adding new endpoint | Write consumer contract test first, then implement provider |
| Changing existing response shape | Check Pact Broker for affected consumers BEFORE changing |
| Consumer needs new field | Add consumer expectation, verify provider honors it |
| Deprecating a field | Mark deprecated in spec, give consumers N weeks notice, then remove |
| Breaking change unavoidable | Version the API (/v1/ → /v2/), maintain old version for grace period |

## Contract Test Review Checklist

- [ ] Every consumer has at least one contract test for each provider endpoint it uses
- [ ] Provider verification runs in provider CI on every PR
- [ ] Contract test failures block merge (unless consumer team explicitly approved the break)
- [ ] OpenAPI spec is tested against actual implementation (schema drift detection)
- [ ] Response schemas include all fields, not just the happy path

## Pitfalls

1. **Confusing contract tests with integration tests.** Contract tests verify that the consumer's expectations match the provider's behavior. Integration tests verify that two real services work together. Contract tests use mocks; integration tests use real services.

2. **Not running provider verification in CI.** If contract verification only runs manually, providers will accidentally break consumers. Provider verification must run on every PR.

3. **Testing every possible response in contract tests.** Contract tests should cover the minimum the consumer needs, not every edge case the provider handles. Leave edge case testing to the provider's own test suite.

4. **Using real data in contract test expectations.** Contracts should use made-up test data, not production data snapshots. Production data changes; contracts should be stable.

5. **Ignoring deprecated fields.** A deprecated field that consumers still use is not actually deprecated. Check the Pact Broker for active consumers before removing.

## Do Not

- Ship a provider change without verifying it against consumer contracts first
- Write contract tests that test provider business logic (that's the provider's job)
- Let contract test expectations diverge from actual consumer code for more than one sprint
- Use contract tests as a substitute for integration tests in staging
- Make a breaking API change without versioning or explicit consumer coordination