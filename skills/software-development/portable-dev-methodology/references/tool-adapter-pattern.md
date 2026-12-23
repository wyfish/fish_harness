# Tool Adapter Pattern

Structure for creating per-tool adapter files in `tools/`.

## Template

```markdown
# <Tool Name> — Software Development Methodology

## How <Tool> Loads This
<!-- 1-2 sentences: auto-reads which file, or manual setup command -->

## <Tool>-Specific Conventions
### Session Management
<!-- Start/resume commands -->

### <Tool>-Specific Rules
<!-- 3-5 rules exploiting this tool's strengths -->

### Recommended Models
<!-- Planning / Implementation / Review -->
```

## Per-Tool Quick Reference

| Tool | Auto File | Extra | Key Strength |
|------|----------|-------|-------------|
| Claude Code | AGENTS.md, CLAUDE.md | — | edit tool, review |
| Codex CLI | AGENTS.md | — | planning, sandbox TDD |
| Gemini CLI | AGENTS.md, GEMINI.md | symlink | 1M+ context |
| Kimi CLI | AGENTS.md | — | long-form reasoning |
| Cursor | .cursorrules | copy | agent mode + inline |
| Copilot | .github/... | copy | PR review, agent mode |
| DeepSeek | manual (system prompt) | prompt prepend | multi-session split |

## Writing Rules

1. **Describe the tool's strength, not Hermes features.**
2. **Give concrete session commands.** Copy-paste ready.
3. **Recommend models** for planning/implement/review phases.
4. **Account for context limits.** Split across sessions for small context tools.
5. **One adapter per tool.** Don't combine.
