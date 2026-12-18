# fish_harness

A plugin-kernel agent harness platform in pure Python (stdlib only, Python ≥3.10) that synthesizes the architecture of **Hermes Agent**, **OpenAI Codex CLI**, **Claude Code** and **DeepSeek Harness**.

- Research notes on the four systems: `docs/RESEARCH.md`
- Full design (Chinese, mapped to modules): `docs/DESIGN.md`
- Independent review: `docs/REVIEW.md`

## Features

| Area | What you get |
|---|---|
| Kernel | Services + typed event bus (`emit` / `bail` / `serial` / `waterfall` around-middleware) + reversible plugin scopes |
| Sessions | Append-only JSONL logs as single truth, message projection, resume, fork, replay |
| Protocol | `Thread.submit(Op)` / `next_event()` decoupled engine; CLI, JSONL `exec` and JSON-RPC `app-server` share one event stream |
| Loop | Condition-driven turn/step, steering, hooks, auto-compaction, provider error isolation |
| Tools | Segmented pipeline (pre-execute → permission → approval → execute → redact → truncate → post-execute), concurrent read-only round, Codex-style `apply_patch` with anchors + fuzzy matching |
| Safety | `read-only` / `workspace-write` / `danger-full-access`, rule DSL `deny>ask>allow`, path + sensitive-path guard, approval gate, fail-closed Guardian, macOS Seatbelt sandbox |
| Extensions | Hooks (command + in-process), skills (`SKILL.md`, progressive disclosure, `skill_manage`), bounded memory (frozen snapshot), compaction, subagents (isolation, role filters, depth limit, background), MCP stdio client |
| Config | Layered profiles/bundles (`~/.fish_harness`, project `.fish_harness`), env overrides, OpenAI-compatible provider plus deterministic offline `mock`/`echo` providers |

## Quick start

```sh
cd ~/fish_harness
./fish doctor                                     # environment report
./fish run "hello" --provider echo --cwd .        # one-shot run (offline echo provider)
./fish exec "hello" --provider echo --cwd .       # JSONL event stream
./fish repl --provider echo --cwd .               # interactive REPL
./fish app-server --provider echo --cwd .         # JSON-RPC over stdio
./fish sessions list
./fish skills list
python3.11 -m unittest discover -s tests -v       # 155 tests
```

Install as a package (optional):

```sh
python3.11 -m pip install -e .
fish doctor
```

Use a real model (OpenAI-compatible):

```sh
OPENAI_BASE_URL=https://api.example.com/v1 OPENAI_API_KEY=... \
  ./fish run "summarize README.md" --provider openai --model your-model --cwd .
```

## Example: programmatic use

```python
from fish_harness.agent import FishAgent
from fish_harness.providers import MockProvider
from fish_harness.types import ToolCall

agent = FishAgent.create(
    cwd=".",
    provider=MockProvider([
        {"text": "", "tool_calls": [ToolCall("c1", "read_file", {"path": "README.md"})]},
        {"text": "README describes fish_harness."},
    ]),
)
print(agent.run("What is this repo?"))
agent.close()
```

## Layout

```
fish                      zero-install launcher
src/fish_harness/
  kernel.py               services/events/effects (Cordis-like)
  config.py               layered profiles/bundles
  types.py                Message/ToolCall/Op/Event
  session.py              append-only JSONL session store (projection/fork)
  thread.py               Op/Event queues (UI-agnostic engine seam)
  loop.py                 agent loop (turn/step, steering, compaction, hooks)
  prompt.py               ordered prompt sections + strict variables
  providers.py            mock / echo / OpenAI-compatible
  tools.py                registry + execution pipeline
  builtin_tools.py        read/write/edit/apply_patch/shell/glob/grep
  patch.py                Codex-style apply_patch
  permissions.py          modes, rule DSL, approval, Guardian
  sandbox.py              macOS Seatbelt profile + wrapper
  hooks.py                lifecycle hooks (command + in-process)
  skills.py               SKILL.md library (progressive disclosure)
  memory.py               bounded MEMORY.md/USER.md with frozen snapshot
  compaction.py           prune + summarize
  subagents.py            isolated children, filters, depth, background
  mcp.py                  MCP stdio JSON-RPC client
  app_server.py           JSON-RPC app-server
  agent.py                runtime assembly + FishAgent facade
  cli.py                  `fish` CLI
tests/                    unittest suite (150 tests, offline)
docs/                     RESEARCH.md, DESIGN.md, REVIEW.md
```

## Security defaults

- Default permission mode is `workspace-write`; writes outside the workspace are denied.
- Hard guards run before the rule DSL and cannot be overridden by `allow` rules: sensitive paths (`~/.ssh`, `~/.aws`, `~/.gnupg`, `~/.config`, private keys, credentials), workspace escape, read-only mode, destructive shell patterns, and shell commands touching sensitive paths. Shell path checks normalize `~`/`$HOME`/`${HOME}`, literal variable assignments, trivial `$(echo ...)`/backticks, brace expansion and globs resolved against the tool cwd; the macOS Seatbelt profile additionally denies reads of sensitive home directories at the OS level.
- `ask` decisions without an interactive approver are denied (fail-closed); the REPL prompts `Allow? [y/N]`.
- Shell commands run inside a macOS Seatbelt profile (writes restricted, network denied, sensitive home directories unreadable) when `sandbox-exec` is available; on other platforms the gap is reported explicitly and protection is policy-layer only.
- Secrets are redacted before truncation, so a secret split across the truncation boundary cannot leak.
- MCP servers configured under `mcp_servers` are started and their tools registered at runtime creation; background subagents inject their summary back into the parent stream as `subagent_result` events.
