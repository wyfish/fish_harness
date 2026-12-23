---
name: feature-flags
description: Use when implementing feature flags for gradual rollout.
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [feature-flags, rollout, toggle, configuration, release]
    related_skills: [release-management, hotfix-execution, observability-standards]
---

# Feature Flags

## Role

Feature flag patterns for gradual rollout, A/B testing, and operational kill switches. Use when shipping code behind a flag, cleaning up stale flags, or designing a flag system. Complements `release-management` (deployment mechanics) and `hotfix-execution` (emergency disable).

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- Shipping a feature behind a flag for gradual rollout
- Adding an operational kill switch
- Cleaning up stale feature flags
- Designing a flag system for a project
- Running an A/B test

## Flag Taxonomy

| Type | Purpose | Lifespan | Example |
|------|---------|----------|---------|
| **Release toggle** | Hide unfinished code in production | Days to weeks | `new_checkout_flow` |
| **Ops kill switch** | Disable feature under load | Permanent | `disable_recommendations` |
| **Permission toggle** | Premium/enterprise features | Long-lived | `advanced_analytics` |
| **Experiment toggle** | A/B test | Weeks | `new_pricing_page_v2` |

## Flag Design Rules

1. **Every flag has an owner and expiry.** Unflagged code without an owner is technical debt. Set a cleanup date when creating the flag.

2. **Default to OFF.** New features start disabled; enable explicitly per environment or segment.

3. **Flag checks are cheap.** Cache flag state; do not query a remote service on every request. Default to cached + periodic refresh.

4. **Test both paths.** Every test that exercises flagged code must run with the flag ON and OFF.

5. **Flag removal is a separate task.** When a flag reaches 100% and is stable, file a cleanup task with a deadline. Do not leave dead flags in code.

## Implementation Patterns

### Basic Toggle

```python
if feature_flag("new_checkout"):
    return new_checkout_flow(request)
return old_checkout_flow(request)
```

### Percentage Rollout

```python
def is_enabled(flag_name: str, user_id: str, default: bool = False) -> bool:
    percentage = get_flag_percentage(flag_name)
    if percentage >= 100:
        return True
    bucket = hash(f"{flag_name}:{user_id}") % 100
    return bucket < percentage
```

### Kill Switch (Emergency Disable)

```python
# Checks a fast local cache, refreshed every 30s
if kill_switch_enabled("payment_processing"):
    raise ServiceUnavailable("Payments temporarily unavailable")
```

## Rollout Lifecycle

| Stage | % | Target | Duration |
|-------|---|--------|----------|
| Internal | 0% | Team members only | 1 day |
| Alpha | 1% | Beta users | 2 days |
| Beta | 10% | Random sample | 3 days |
| GA | 50% | Half of users | 1 week |
| Full | 100% | All users | — |
| **Cleanup** | — | Remove flag code | Within 2 weeks of 100% |

## Flag Cleanup Checklist

When removing a flag at 100%:

- [ ] Flag has been at 100% in production for >1 week with no incidents
- [ ] Remove flag definition from config
- [ ] Remove flag checks — keep the ON-path code, delete the OFF-path
- [ ] Remove flag-specific tests (tests that only test OFF behavior)
- [ ] Update documentation that references the flag
- [ ] File cleanup PR with `chore: remove <flag_name> feature flag`

## Observability

Every flag should emit:
- Flag evaluation count (on/off)
- Latency of flag check
- Errors in flag resolution

## Pitfalls

1. **Flag zombie apocalypse.** Flags that live past their expiry date accumulate dead code paths. Set a cleanup deadline at creation.
2. **Testing only the ON path.** If the OFF path is still live, test it. A bug in the old code path is still a production bug.
3. **Long if-else chains of flags.** Three nested flags create 8 code paths. Refactor before it becomes unmaintainable.
4. **Flag check on hot path is slow.** Cache locally; do not call a DB or remote service per request.
5. **Removing flag config but not flag code.** The code references a missing config key → runtime error. Remove both together.

## Do Not

- Create a flag without an owner and cleanup date
- Test only the ON path when OFF path is still live
- Leave dead flags in code past their cleanup deadline
- Make flag checks slow — cache locally
