# Tool Adapter Strengthening Pattern

When a tool adapter in the portable pack is too thin (no gate mapping, no model selection, no tool-specific patterns), use this template to strengthen it:

1. **How the tool loads the methodology** — AGENTS.md? CLAUDE.md? .cursorrules? Explicit prompt? System prompt injection?
2. **Model selection × Lane table** — which model for fast/lean/full, with reasons
3. **Gate × Tool mapping** — one prompt template per gate (spec/plan/dual-review/final-verification), using tool-native commands where available
4. **Tool's unique advantage per gate** — what can THIS tool do that others can't? (e.g., Claude Code print mode, Gemini 1M context, Cursor Agent/Chat/Inline modes)
5. **Verification after each gate** — which script to run, what to check on disk
6. **Recovery pattern** — resume-helper.py + tool-specific resume command
7. **Output discipline** — structured status block template
8. **Tool-specific rules** — 7-10 rules covering lane/model choice, gate workflows, and anti-patterns
9. **Pitfalls & Gotchas** — 5-7 tool-specific traps covering: file/config limits, file write reliability, context/session limits, model/tier limitations, automation gaps, and failure modes. Use `references/tool-adapter-pitfalls-template.md` for the 6-category template and concrete examples from each adapter.

Target: 150-350 lines per adapter. Each adapter should make a developer feel they can execute the full lane→gate→review→verify chain without guessing.
