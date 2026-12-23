# Recovery Enrichment Pattern

Transform a thin Recovery section (3-line boilerplate) into a comprehensive
tool-specific recovery guide (60-80 lines). This is the highest-leverage single
section fix — typically raises adapter score by +0.3-0.4.

## Before (Weak — Score 6-7/10)

```
## Recovery

# Check state
python3 .state/resume-helper.py

# Resume
<tool> --model <model>
"Read AGENTS.md, .state/spec.md, .state/plan.md.
Analyze current state. Repair the first missing or failed gate."
```

## After (Strong — Score 9-10/10)

Six recovery scenarios, each with concrete tool-specific commands and prompts:

### 1. Standard Recovery (Session Lost Mid-Gate)
```bash
# Diagnose + restore + resume with full prompt template
python3 scripts/resume-helper.py
python3 scripts/state-backup.py restore 2>/dev/null || echo "No snapshot"
<tool> --model <model>
"Read AGENTS.md. Read .state/spec.md, .state/plan.md,
.state/reviews/, .state/tasks/.
Identify earliest unresolved gate. Repair it, then continue."
```

### 2. State File Corruption
Per-gate fix templates with concrete AI tool prompts:
- Spec missing: reconstruct from project context
- Plan corrupted: regenerate from spec
- Review lost: perform fresh dual-review
- Evidence missing: re-map acceptance criteria

### 3. Session/Context Exhaustion
Tool-specific context limit (tokens), session-split strategy with checkpoint
commands between sessions. Example: "Kimi k2.6 has ~128K tokens. If session
fills context, close and start new session reading .state/ files."

### 4. File Write Verification
Tool-specific post-write checks:
- Kimi: file writes don't always persist — run gate-check.py after
- Copilot: async writes need `sleep 2` before verification
- Cursor Agent: auto-approve may write unverified — run `git diff`

### 5. Model/Tool Fallback
2-3 alternative tools that read the same AGENTS.md. Always
`state-backup.py snapshot` before switching tools.

### 6. Tool-Specific Failure Modes
- Gemini: single-session SPOF — mitigate with gate-watch.py daemon
- Cursor: mode context isolation — bridge with recovery-analysis.md file
- Copilot: 8KB instruction limit — split-rules.py strategy
- Kimi: region availability — fallback to DeepSeek/Claude

## Template

Apply this template to any adapter with Recovery ≤ 8/10:

1. Read the tool's Hermes skill for deep knowledge of failure modes
2. Identify 4-6 tool-specific recovery scenarios (not generic)
3. Write each scenario with: diagnostic command → restore command → resume prompt
4. Include model fallback (2 alternatives minimum)
5. Write state corruption recovery per gate (spec/plan/review/verify)
6. Add tool-specific write verification if the tool has async/file issues
7. Verify with: `grep -c '^### ' tools/<adapter>.md | grep Recovery`
