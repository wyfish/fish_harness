# Claw-Inspired Operator Reference

This reference records only the method-level ideas absorbed into the v2 pack.

## What was kept

- one explicit controller for execution
- separate routing, execution, review, and completion gates
- recoverable controller-visible state
- worker execution separated from controller judgment
- explicit recovery after failure instead of narrative drift

## Hermes-native mapping

- controller -> `claw-inspired-operator`
- intensity routing -> `engineering-workflow-router`
- phase routing -> `engineering-workflow-router`
- worker execution -> direct tools or `delegate_task`
- review gate -> `dual-review`
- completion gate -> `final-verification`
- recoverable state -> minimal `Status` schema plus `todo` when needed

## What was not copied

- external runtime surface
- repo topology
- Discord-centric operation model
- any requirement to imitate claw-code literally

This pack is an adaptation of method, not a port of system shape.
