---
name: desktop-development
description: "macOS, Windows, Linux desktop apps, packaging, installers."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [desktop, macos, windows, linux, electron, native, packaging]
    related_skills: [security-review, ci-cd-integration, release-management, frontend-standards, observability-standards]
---

# Desktop Development

## Role

Guide desktop application behavior, native OS integration, packaging, signing, permissions, updates, and crash recovery.

## Enter When

- Building Electron, Tauri, Qt, .NET, native macOS, Windows, or Linux desktop applications
- Adding filesystem, process, protocol, notification, tray, permissions, signing, or auto-update behavior

## Route Guidance

Use `lean` for bounded UI/behavior changes; `full` / `design-spec` for native architecture, privileged integration, data migration, or update strategy. Add `security-review` for IPC, filesystem, credentials, sandbox, or code-signing boundaries; add `release-management` for distribution and updates.

## Minimum Contract

Define supported OS/version matrix, permissions, IPC/native boundary, data paths, crash recovery, signing/notarization, installer/update channel, rollback, and offline behavior.

## Verification Checklist

- [ ] Supported OS/version matrix is tested
- [ ] Native permissions and IPC inputs are constrained
- [ ] Install, upgrade, downgrade, and uninstall are exercised
- [ ] Signing/notarization and artifact identity are recorded
- [ ] Crash, corruption, offline, and rollback behavior are verified
- [ ] User data is preserved or migrated explicitly

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Pitfalls

- A development launch is not installer, signing, or update evidence.
- Privileged native operations require validation and least privilege.
- Auto-update needs interrupted-update recovery and rollback evidence.

## Do Not

- treat a development launch as installer or signing evidence
- run privileged native operations without validation and least privilege
- ship auto-update without rollback and interrupted-update handling
