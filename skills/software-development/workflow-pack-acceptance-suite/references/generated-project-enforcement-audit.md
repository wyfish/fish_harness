# Generated Project Enforcement Audit

Use this when auditing whether a project generator actually enables the software-development workflow, rather than merely copying its documentation.

## Audit boundary

Separate every finding into:

1. **Installed** — file/script/skill exists.
2. **Discoverable** — Hermes or the relevant runtime can see it.
3. **Executable** — it runs under the project's actual interpreter and environment.
4. **Enabled** — cron, launcher, or dispatch path invokes it automatically (the generator installs no git commit hook).
5. **Enforced** — a negative test proves bypass is blocked or alerted.

A README statement or operator instruction proves none of levels 3–5.

## Fresh-project procedure

1. Create a temporary Git repository and run the generator normally.
2. Compare the profile's managed workflow tree against the canonical pack, excluding VCS metadata and caches. Record missing, extra, and hash-mismatched files.
3. Confirm the root `software-development` entry and `claw-inspired-operator` are enabled through the profile's skill-discovery interface.
4. Inventory project-local artifacts: `AGENTS.md`, state directories, context file, Git hooks, archive, launchers, and managed manifest.
5. Inspect profile-local memories and cron jobs. Do not infer profile enforcement from jobs or memory in the default profile.
6. Parse `context.yaml` with a real YAML parser. A copied Markdown template containing fenced YAML is not a valid context file.
7. Run reference, lane, gate, final-verification, and archive scripts with the same `python3` the generated launcher/profile will use. Syntax compilation alone is insufficient: import-time annotations and dependency behavior can still fail.
8. Check for installed hooks. The generator installs none, so a `pre-commit` hook that exists was added by the user or another tool: record it as external rather than as generated enforcement.
9. If an external hook is present, verify its enforcement directly before attributing any commit result to the workflow pack.
10. Inspect watchdog schedule state (`enabled`, recurrence, next run, last result), wrapper working directory, and artifact path convention. Then create a harmless bypass commit and run the watchdog against that generated repository.
11. Test final verification with missing evidence and require non-zero status.
12. Test final-verification provenance, not just status text: hand-write generic `{"status":"PASS"}` and `{"status":"NOT YET COMPLETE"}` artifacts and require the gate to reject both unless they carry validator-backed evidence in the expected schema. Status checks must use exact accepted enums, never substring matching.
13. For every route requiring tasks or reviews, test empty directories and require failure. Then add a generic PASS review without independent-review identity or grep/compile/logic/runtime evidence and require failure.
14. Test archive ordering by attempting to archive evidence without a successful verification artifact. If it succeeds, archive ordering is behavioral only.
15. If an external hook is present, repeat the forged-artifact probes through an actual `git commit`; direct script behavior alone does not prove hook enforcement.
16. Remove the temporary profile and repository; verify cleanup and that the audited source tree stayed unchanged.

## High-value consistency checks

- Global or portable docs may use `.state/` while Hermes projects use `.hermes/state/`; verify all runtime scripts agree with the generated layout.
- A generator may sync the entire skill pack yet omit project-local L0 instructions, memory mandates, and cron registration.
- Toolset availability (for example delegation or cron) is capability, not proof that the workflow invokes it.
- Independent review described as `delegate_task` is behavioral unless a durable artifact and gate check prove it happened.
- Search executable code for capabilities claimed by docs, such as test-artifact freshness checks. Name similarity between portable and Hermes scripts is not implementation equivalence.
- A watchdog fixed to another repository cannot enforce the generated project, even if direct execution returns success.

## Evidence format

Report a matrix with columns:

| Control | Installed | Executable | Enabled | Negative-test result | Classification |
|---|---:|---:|---:|---|---|

Classify each row as one of:

- `runtime-enforced`
- `runtime-audit-only`
- `manual-tool`
- `behavioral-protocol`
- `documentation-only`
- `broken/incompatible`

Prioritize gaps where documentation calls a control "hard" but a fresh-project bypass succeeds.