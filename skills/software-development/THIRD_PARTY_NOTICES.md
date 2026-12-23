# Third-Party Notices

This file inventories third-party material referenced or adapted by the
Software Development Skills Pack.

## obra/superpowers

- Upstream: https://github.com/obra/superpowers
- Pinned revision: `d884ae04edebef577e82ff7c4e143debd0bbec99`
- Revision URL: https://github.com/obra/superpowers/commit/d884ae04edebef577e82ff7c4e143debd0bbec99
- License: MIT — https://github.com/obra/superpowers/blob/main/LICENSE
- Use/modification: concepts/text adapted and rewritten for Hermes in
  `systematic-debugging`, `test-driven-development`, and
  `subagent-driven-development`.
- Copyright: retained by upstream contributors.

The MIT permission and warranty disclaimer is reproduced in `LICENSE`.

## External tools and CI actions

The pack does not bundle third-party runtime Python packages. Templates and
documentation reference external programs that retain their own licenses.
GitHub Actions referenced in templates include:

| Action | Source | License |
|---|---|---|
| actions/checkout | https://github.com/actions/checkout | MIT |
| actions/setup-python | https://github.com/actions/setup-python | MIT |
| actions/setup-node | https://github.com/actions/setup-node | MIT |
| actions/upload-artifact | https://github.com/actions/upload-artifact | MIT |
| gradle/actions/setup-gradle | https://github.com/gradle/actions | MIT |

The Portable distribution's `THIRD_PARTY_NOTICES.md` separately inventories its
nine product adapters. Product names and trademarks remain the property of
their owners; no endorsement is implied.

Release owners must re-run license/source verification when changing revisions,
actions, adapters, or adding redistributed third-party material.
