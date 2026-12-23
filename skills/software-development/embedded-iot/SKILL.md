---
name: embedded-iot
description: "Use for embedded, IoT, firmware, devices, sensors, and edge work."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [embedded, iot, firmware, devices, sensors, edge]
    related_skills: [security-review, performance-testing, observability-standards, release-management]
---

# Embedded & IoT

## Role

Guide firmware, device, sensor, gateway, and edge software under hardware, power, connectivity, safety, and field-update constraints.

## Enter When

- Building firmware, device protocols, sensor integrations, gateways, or edge agents
- Designing OTA updates, provisioning, telemetry, power, or offline behavior

## Route Guidance

Use `lean` for bounded device behavior; use `full` / `design-spec` for hardware boundaries, protocol changes, safety, fleet rollout, or OTA architecture. Add `security-review` for provisioning, firmware signing, device identity, or remote control.

## Minimum Contract

Define hardware/OS versions, timing and memory limits, power/network assumptions, protocol compatibility, offline/retry behavior, telemetry, provisioning, signed update, rollback, and recovery-from-brick path.

## Verification Checklist

- [ ] Hardware-in-loop or representative simulator evidence exists
- [ ] Power, memory, timing, reconnect, and offline cases are measured
- [ ] Protocol compatibility and safe failure are tested
- [ ] Device identity, secure boot/update, and secrets are reviewed
- [ ] OTA rollout, pause, rollback, and fleet observability are defined

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Pitfalls

- Desktop or simulator tests do not prove power, timing, radio, or hardware behavior.
- OTA must tolerate power loss and interrupted updates.
- Device identity and firmware signing are release gates, not optional hardening.

## Do Not

- assume a desktop test proves device behavior
- ship unsigned firmware or irreversible OTA changes
- ignore power loss, network loss, or partial update recovery
