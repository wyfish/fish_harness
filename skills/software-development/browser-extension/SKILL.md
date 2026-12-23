---
name: browser-extension
description: "Browser extensions, content scripts, permissions, store release."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [browser, extension, chrome, firefox, webext, permissions]
    related_skills: [frontend-standards, security-review, e2e-testing, release-management]
---

# Browser Extensions

## Role

Guide browser-extension architecture and release: manifest versions, content scripts, service workers, messaging, permissions, storage, compatibility, and store submission.

## Enter When

- Building or changing Chrome, Firefox, Safari, or cross-browser extensions
- Adding content scripts, host permissions, native messaging, storage, or update flows

## Route Guidance

Use `lean` for bounded extension behavior; `full` / `design-spec` for permission, native messaging, cross-browser, or data architecture changes. Add `security-review` for host permissions, remote code, credentials, or message trust boundaries and `e2e-testing` for real browser journeys.

## Minimum Contract

Define browser/manifest matrix, permission scope, content/background boundary, message validation, storage/privacy, CSP/remote-code policy, update and store requirements.

## Verification Checklist

- [ ] Least-privilege permissions are justified
- [ ] Content-script and background messages validate sender and payload
- [ ] CSP and remote-code constraints are satisfied
- [ ] Storage, sync, logout, and uninstall behavior are tested
- [ ] Chromium/Firefox/Safari differences are explicit where relevant
- [ ] E2E tests cover install, permission, page, and failure flows
- [ ] Store package, signing, and rollback evidence are retained

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Pitfalls

- Broad host permissions and content-script messages require explicit trust analysis.
- One browser's development mode is not cross-browser release evidence.
- Remote executable code and store-policy violations must block release.

## Do Not

- request broad host permissions without a documented need
- trust content-script messages or page data by default
- ship remote executable code against store policy
- treat one browser's dev mode as cross-browser release evidence
