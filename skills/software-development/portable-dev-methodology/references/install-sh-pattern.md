# install.sh Pattern

Standard one-command installer for portable methodology packs.

## SCRIPT_DIR Resolution (Pitfall)

When install.sh is in `scripts/` subdirectory:

```bash
# WRONG — resolves to scripts/ directory
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -P)"

# RIGHT — resolves to pack root
SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd -P)"
```

## Key Functions

```bash
install_file() {
  local src="$1" dst="$2" desc="$3"
  # 1. Skip if dry-run: echo "[DRY RUN] Would install: $desc → $dst"
  # 2. Skip if destination exists: echo "⚠️ $desc already exists"
  # 3. Create parent directory: mkdir -p "$(dirname "$dst")"
  # 4. Copy: cp "$src" "$dst"
  # 5. Report: echo "✅ $desc"
}
```

## Tool Installation Logic

```bash
install_tool() {
  case "$1" in
    claude)    install_file "tools/claude-code.md" "CLAUDE.md" ;;
    cursor)    install_file "tools/cursor.md" ".cursorrules" ;;
    copilot)   install_file "tools/copilot.md" ".github/copilot-instructions.md" ;;
    codex|kimi) echo "Reads AGENTS.md automatically." ;;
    gemini)    echo "Reads GEMINI.md. ln -s tools/gemini.md GEMINI.md" ;;
    deepseek)  echo "Include AGENTS.md content in system prompt." ;;
  esac
}
```

## .state/ Creation

```bash
mkdir -p "$PROJECT_DIR/.state/tasks"
mkdir -p "$PROJECT_DIR/.state/reviews"
mkdir -p "$PROJECT_DIR/.state/archive"
touch "$PROJECT_DIR/.state/tasks/.gitkeep"
touch "$PROJECT_DIR/.state/reviews/.gitkeep"
touch "$PROJECT_DIR/.state/archive/.gitkeep"
```
