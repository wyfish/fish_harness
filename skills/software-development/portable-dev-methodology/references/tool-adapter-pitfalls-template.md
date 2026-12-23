# Tool Adapter Pitfalls Template

Every tool adapter MUST have a `## Pitfalls & Gotchas` section.
Use this 6-category template. Fill with tool-specific, concrete examples.

## Template

1. File/Config Limits — e.g., ".cursorrules has 8000 char limit. Truncation is silent."
2. File Write Reliability — e.g., "Agent mode writes are async. Verify on disk before next gate."
3. Context/Session Limits — e.g., "Chat mode: ~32K tokens. Split full-lane across sessions."
4. Model/Tier Limitations — e.g., "Model availability depends on subscription tier."
5. Automation Gaps — e.g., "No native hook system. Manually run gate-check.py after each gate."
6. Failure Modes — e.g., "Sandbox crash loses all .state/. Snapshot with state-backup.py first."

## Anti-Patterns

- Generic: "context is limited" — always give concrete numbers
- Obvious: "don't forget to save" — give the verification command
- Scary without solution: "this might fail" — always provide mitigation

## Examples from Each Adapter

### Claude Code
- No significant pitfalls (best-aligned tool). Only: `--dangerously-skip-permissions` dialog defaults to "No, exit".

### Codex
1. Sandbox artifact persistence (verify checklist)
2. `codex exec` timeout behavior opaque
3. gpt-5.3-codex-spark Pro-only

### Gemini
1. 1M token sessions cost $5-10
2. Output truncation in large contexts
3. No hook system for auto-verification
4. Single-session full lane = single point of failure
5. Model availability varies by region
6. Bash tool environment differs from local

### DeepSeek
1. API rate limits on free tiers (space 5-10s)
2. Token limits: chat 128K, reasoner 64K
3. reasoner 2-5x slower than chat
4. No native file-system access in API mode
5. Checkpoint corruption on timeout
6. v4-pro deprecation risk

### Kimi
1. Context: ~128K, lean uses ~40K typical
2. File write tool may silently fail
3. k2.6 vs k2.5 speed/reasoning tradeoff
4. API rate limits on free tiers
5. Long reasoning may timeout
6. Region availability varies

### Cursor
1. .cursorrules 8000 char hard limit
2. Agent vs Chat mode context isolation
3. Agent auto-approve writes without confirmation
4. Context: Agent ~200K, Chat ~32K
5. Inline Edit can't read .state/ files
6. Model availability by subscription

### Copilot
1. .github/copilot-instructions.md ~8KB limit
2. Agent mode file creation async
3. Model switching limited by mode
4. @workspace index 10-30s delay
5. Edits mode has no review step
6. Context varies by model
