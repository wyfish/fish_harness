# Anti-Fabrication & Bypass Enforcement Architecture

## Assurance boundary

The chain is L0 AGENTS.md → L1 memory → L1.5 native tool guard → L2 gate-enforcer (CI or explicit invocation; the pack ships no git commit hook) → L3 scheduled watchdog. Prompt instructions, installed controls, local integrity metadata and platform enforcement are different assurance levels. No layer authenticates arbitrary same-user JSON as a real platform reviewer or prevents the user from executing independent programs.

Do not advertise universal activation. Verify the exact project, profile, any hook an operator installed themselves (the pack ships none), runtime and scheduler. `/Users/yuwang/AGENTS.md` may contain generic guidelines rather than the pack mandate; inspect the actual file before making an L0 claim.

## L0 / L1 — prompt authority

Project instructions and memory direct all software work through `software-development` → `claw-inspired-operator` → `engineering-workflow-router`. They guide model behavior; they are not native execution barriers. Load only the next required skill and needed canon references, not all shared documents.

## L1.5 — native runtime authorization

The installed `l15-workflow-guard` Hermes plugin (`$HERMES_HOME/plugins/l15-workflow-guard`, hooks `pre_tool_call` + `post_tool_call`) intercepts scoped tool requests for managed projects; upstream `model_tools.py` is unmodified, so a Hermes update cannot wash the guard out. Its schema-2 lane event and the pack's `scripts/tool-guard.py` use the same canonical JSON HMAC fields: `version`, `route`, `task`, `task_hash`, `recorded_at`, `project_root`, `router_engagement`, `session_id`. `sig` authenticates the payload; unknown fields, duplicate keys, unsigned timestamp aliases, missing engagement, invalid root/hash and legacy schema are rejected. `recorded_at` is the only time authority, timezone-aware, with a one-hour default TTL (`TOOL_GUARD_MAX_AGE_HOURS`), a 15-minute TTL for high-impact git commit/push/tag, release and deploy commands (`TOOL_GUARD_COMMIT_MAX_AGE_MINUTES`), and a five-minute future skew bound.

Session binding and controller attestation are enforced by the plugin runtime, not by the script: after a successful `record` executes, the platform writes the calling `session_id` into the token and re-signs it (an existing binding is never overwritten), and every guarded call verifies (a) that the token belongs to the calling session — so a token cannot be replayed across sessions, models or tasks — and (b) that this session actually loaded `claw-inspired-operator` from the deployed controller directory, attested with a signed per-session receipt (`skill_view` success only). Hook-dodging (`git … --no-verify`/`--no-verif`, `git commit -n`/`-nm` including inside `sh -c`/`execute_code`, `core.hooksPath` inline/`git config`/`GIT_CONFIG_*`, `HUSKY=0`, or writing/removing `.git/hooks`/`.husky`) skips the L2 gate and is refused unless a signed, project-scoped waiver exists — and minting that waiver (`tool-guard.py waive`) itself requires a valid token plus attestation. The only token-exempt path is a PURE, single `python <this home>/…/software-development/scripts/tool-guard.py engage|record|status` invocation: comments, chains, pipes, redirections, `-c`/`-m`, or a look-alike script elsewhere on disk all fall back to the normal guard. `tool-guard.py` itself, the controller `SKILL.md`, the signing key and the attestation directory are protected artifacts: tool calls cannot rewrite them (blocked as `protected_guard_artifact`) unless the operator sets `HERMES_WORKFLOW_GUARD_ALLOW_PACK_EDIT=1` for deliberate pack maintenance.

An engage nonce proves a local API invocation, not platform skill-loading attestation. Use legitimate engage → record after routing. Legacy tokens require re-issuance, not metadata rewriting. An emergency `--force` event records MISSING engagement and cannot grant normal authorization.

**Route/slim bypass closure (2026-11-27):** a self-issued engage → record is not controller proof. `full`/`lean`/`hotfix`/`ai_release` must be checked by `gate_enforcer.py` against `route-contracts.json` (`required_artifacts`, TDD, independent/dual reviews, final verification). The project slim gate (`precommit-slim.py`) is forbidden for those routes even when `precommit-mode.json` says slim; it fails closed with a route-gate error. Never treat a full route label plus five slim checks as a completed full process.

Runtime source changes require process restart before the active process loads them. Do not restart an active task blindly or call on-disk AST tests a full native-dispatch E2E. Fresh issuance and negative native probes are separate evidence.

CLI explicit project checks:

```sh
python3.11 ~/.hermes/skills/software-development/scripts/tool-guard.py status --cwd <project-root>
python3.11 ~/.hermes/skills/software-development/scripts/tool-guard.py block --cwd <project-root>
```

File-permission helpers are same-user reversible and do not secure newly created paths. They are a convenience control, not a filesystem security boundary.

## L2 — route and evidence gate

`workflow-shared-references/references/route-contracts.json` owns the eight routes, gate IDs, stages, modes and required checks. Classification does not require future design/evaluation outputs. Implementation/release/exit enforce their own prerequisites. `gate_compliance.py` consumes explicit gate results; it must not project task completion into design, incident or rollout PASS.

Review evidence retains role, scope, implementer/reviewer identity, candidate fingerprint and actual command/output references. Local references verify content integrity and candidate binding; they do not authenticate remote rollout or platform identity. Independent compile/runtime references must resolve to actual captured output with digest. Green verification replays test/workspace evidence on the actual candidate; JUnit XML alone is counts/baseline, not execution provenance. All on-disk caches, including matching schema-2 keys, are advisory hints only and never authorize skipping replay: workspace reports are reread and actually replayed on every invocation. Only already-executed results within that same invocation may be reused.

Canonical whole-tree fingerprint excludes workflow state and registered workflow archive evidence, plus documented build/cache exclusions. Do not substitute HEAD+diff or mtimes. Candidate-dependent writes require fresh identity checks. Candidate changes invalidate prior review/verification.

Claim L2 only for the documented CI or explicit `gate_enforcer.py` invocation, and negative-test that invocation. The pack ships no project commit hook: a repository `.git/hooks/pre-commit` is user- or third-party-installed, so classify and test it as such, never as shipped enforcement. The pack repository keeps its own `scripts/pre-commit-hook.sh` audit-completion check: authorization plus `run-pack-audit.sh --check` validates a completed whole-audit record against current content, file type/executable mode, environment and actual staged index without rerunning controls. Missing/failed/interrupted/stale records block; this narrow local commit check does not authorize skipping any Green verification replay described above. Do not bypass any installed hook with `--no-verify`.

Hook bypass is refused by L1.5 itself, not only by a commit-time gate an operator installs themselves: `--no-verify` and every prefix git accepts (`--no-v`, `--no-ver`, `--no-veri`), `commit -n`/`-nm`, `core.hooksPath` (inline, `git config`, any `GIT_CONFIG_*` variable, `-c include.path=`, `--config-env`), HUSKY off-switches (`HUSKY=0`, `HUSKY_SKIP_HOOKS`; `HUSKY=1` enables hooks and is not treated as a bypass), `git config alias.*` whose value carries hook-dodging flags, and writing, moving, chmod-ing or deleting `.git/hooks`/`.husky` (relative or absolute, including `os.remove`) are rejected. Unrecognised git subcommands are treated as aliases and get the high-impact TTL. The only exit is a signed, project-scoped, ≤60-minute waiver (`tool-guard.py waive --kind no-verify`), which itself requires a valid token plus controller attestation.

Guard crown jewels are read-only to tool calls: `scripts/tool-guard.py`, the whole `claw-inspired-operator` controller directory, `state/workflow_guard.key`, `state/controller_attestation/**`, each project's `state/lane_event.audit.jsonl`, and operator persistence files under `$HOME` (shell rc files, `.gitconfig`, `.config/**`, `.ssh/**`, `Library/LaunchAgents/**`) that would otherwise let a tool call rewrite the guard's own enforcement environment. Matching is case-insensitive (APFS/HFS+ fold case), inode-based (a hard link to the key or controller SKILL.md is refused), name-based (a path containing `controller_attestation`, `claw-inspired-operator`, `workflow_guard.key`, `tool-guard.py` or `lane_event.audit.jsonl` under a `.hermes` tree is refused even when the resolution base was wrong), applied by name for `skill_manage`, and applied path-agnostically to shell commands with `$VAR` expansion so `F=<dir>; rm -rf "$F"` and `cd <home> && rm -rf .hermes/...` are caught. Deliberate pack maintenance requires `HERMES_WORKFLOW_GUARD_ALLOW_PACK_EDIT=1` in the operator environment.

The read-only allowlist is a verb-sensitivity model, not a verb list: `find -delete/-exec`, `git branch -d/-D/-m/-f`, `git remote add/remove/set-url`, `git tag -d/-a/-m`, `git config --unset/--add`, `date -s` and `env VAR=x <cmd>` are writes even though the verb is allowlisted, while `git tag -l`, `git remote -v`, `git log/diff/show`, `find` without destructive predicates and `cat/ls/grep` stay token-free. Installing persistence (`crontab`, `launchctl bootstrap`, `at`, `defaults write`, `nvram -c`) is high-impact.

A high-impact or hook-dodging operation that cannot be tied to a managed project fails closed on every channel, not just `execute_code`: `cd "<project>" && git commit`, `git -C "<project>"`, `make -C`, `subprocess.run(cwd=…)`, quoted paths and `cd` inside a quoted payload all count as authorization roots, every resolved root is validated (not just the first), so a token for project A never authorizes destroying project B. A token-authorized call that also writes outside any project (for example a `/tmp` log line next to a commit) is judged by the managed target only. `record` refuses to replace a still-fresh token bound to another session unless `--rotate` is passed, and each refusal or rotation is appended to `state/lane_event.audit.jsonl`.

Session binding is one-dimensional: the runtime cannot distinguish "same session, different task" or "same session, different model" — a token authorizes the session that recorded it, not a particular task or model. Treat cross-task scope as a review obligation, not an enforced property.

Test artifact freshness is supplementary. A timestamp is not proof that tests executed. Missing JUnit/coverage artifacts cannot be described as universally blocked when the route instead accepts stronger structured runner evidence.

## L3 — scheduled commit and obligation audit

`workflow-watchdog.py` compares the real exported commit candidate with verified archive receipts and their signed lane authorization. State-file existence or a ±120-minute mtime window is not authorization. Legacy archives remain historical records; they require explicit revalidation before acting as current receipts. Live token freshness and historical archive signature validity have distinct contexts; an archive cannot renew live write authority.

Corrupt state/receipt/obligation files and Git/scan failures must yield `clean=false`, diagnostic output and nonzero exit, never “no violations therefore clean”. The wrapper must parse JSON and consume clean/scan/corruption status as well as counts. Notifications and scheduler deployment are separate from the core script.

Hermes scheduler scripts must be real files inside the permitted scripts directory. A self-contained installed launcher can locate the authoritative pack source and verify its digest; copying one Python script without its new imports is not a complete deployment. Record deployed source identity and test the installed entry point on disposable repositories.

Only repositories named by active scheduler/wrapper configuration have demonstrated coverage. Inspect `cron/jobs.json` or the scheduler tools and output history; an enabled job or last_status alone is not a successful negative test. Local delivery records are not chat notifications.

## State, recovery and archive

`lane_event.py` is a synchronous, locked event writer with per-lane sequence and terminal/idempotency checks; it is not a new asynchronous orchestrator. Recovery ledger schema 2 binds lane/candidate/evidence references and is parsed as JSONL, not searched for prose strings. Current recovery execution refs explicitly declare matching lane/candidate, nonempty argv, absolute cwd equal to the actual candidate root, integer zero exit and substantive captured output or a state-relative output_ref with SHA256; they are preflighted, actually replayed and output-checked. Reconciliation requires the immediately previous `lane.blocked` event via `blocked_ref`, not a historical blocked event. Its recorded state is not an automatic recovery engine. Project `context.yaml` is advisory context, not route/write authorization.

`archive_ledger.py` validates gates and replays Green before publishing nonempty evidence with a candidate/evidence-digest receipt. An archive receipt is integrity metadata, not a cryptographic reviewer attestation. Do not treat directory existence or `archived` as independent evidence of complete work. Preserve historical artifacts without silently upgrading their authority.

Archive/watchdog metadata input is bounded to 16 MiB; evidence is streamed in at most 64 KiB chunks with 256 MiB per file, 1 GiB total per evidence tree and 10,000 files. Watchdog state-artifact and receipt scans each cap counts at 10,000. Input paths reject symlinks (including parent components), file reads require regular files, and malformed or depth >100 JSON fails closed; FIFO/device entries and unsafe evidence directories are rejected. Watchdog reports these failures as structured corruption/scan diagnostics, `clean=false` and nonzero exit. These are processing budgets, not disk hard quotas, inode immutability or same-user isolation, and add no identity authentication. 输入预算（元数据 16 MiB；单证据 256 MiB；单树 1 GiB / 10,000 文件；块最多 64 KiB）不等于磁盘硬配额；符号链接、非普通文件及超深 JSON 失败关闭，本地完整性不等于身份认证。

## Verification and reporting

Run fresh-project and scratch-fixture negative tests for:
- token schema, HMAC, TTL, root, nonce and metadata mutation;
- untracked/binary/Git-unknown fast eligibility;
- gate result/overall compliance consistency and rejected AI/hotfix outputs;
- independent evidence, actual candidate drift and deleted-report cache;
- terminal replay, recovery lineage and archive prerequisites;
- installed hook rejection and watchdog corruption/scan failures.

Then execute `scripts/run-pack-audit.sh`; its recorded live-E2E freshness check does not itself spawn agents. Run `autonomous-multi-agent/references/live-e2e-acceptance.md` on the frozen candidate when renewing the actual fan-out claim. Read back installed external state after writes and report unresolved activation boundaries honestly.

## L1.5 runtime patch

The runtime is outside the pack. Patch replay must preserve existing runtime enhancements, validate against the exact target revision and cover fresh installation plus schema-upgrade behavior. A marker-only “already applied” check does not prove the runtime contains the latest signed schema. See `patches/README.md` and test the current patch before claiming deployment success.
