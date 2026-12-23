#!/usr/bin/env python3
"""
Internal Integrity Audit — software-development pack v3.2.0+

Structural validity/reference audit plus advisory documentation lint for gate,
review-evidence and enforcement wording. Actual production guard/gate behavior
is verified by the runner's executed adversarial tests, never by regex presence.

Checks:
  1. Frontmatter validity — all SKILL.md have valid YAML with name/desc/version
  2. Cross-reference staleness — no related_skills, skill_view() targets, or prose
     navigation-table backtick skill references missing
  3. Gate consistency — 5 gates (Spec/Plan/IndependentReview/DualReview/FinalVerification)
     identically referenced across entry, operator, dual-review, final-verification
  4. Independent review (a)(b)(c)(d) — four evidence types present in all key
     definition positions (entry, operator, dual-review)
  5. Enforcement chain L0-L3 — four-layer descriptions consistent between
     entry and operator

Usage:
  python3 scripts/internal-integrity-audit.py [--ci] [--pack-dir PATH]

  --ci         Exit non-zero on structural FAIL; documentation lint is advisory
  --pack-dir   Path to the pack root (default: auto-detect from script location)

Output:
  Structural PASS/FAIL and separately labelled documentation lint. No behavioral verdict.
"""

import yaml, glob, re, os, sys
from pathlib import Path
from collections import Counter

# --- Config ---

def find_pack_root():
    """Auto-detect pack root from script location."""
    script_dir = Path(__file__).resolve().parent.parent  # scripts/ → skill root
    # The pack root is two levels up from the skill directory
    pack_root = script_dir.parent
    if not (pack_root / 'SKILL.md').exists():
        # Fallback: search from script location
        for p in [Path.home() / '.hermes' / 'skills' / 'software-development',
                  Path.cwd()]:
            if (p / 'SKILL.md').exists():
                return p
    return pack_root

CI_MODE = '--ci' in sys.argv
try:
    pack_dir_index = sys.argv.index('--pack-dir')
    pack_dir_arg = sys.argv[pack_dir_index + 1]
except (ValueError, IndexError):
    pack_dir_arg = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--pack-dir=')), None)
PACK_DIR = Path(pack_dir_arg or find_pack_root())

# Key files for gate/enforcement verification
KEY_FILES = {
    'entry': 'SKILL.md',
    'operator': 'claw-inspired-operator/SKILL.md',
    'dual-review': 'dual-review/SKILL.md',
    'final-verification': 'final-verification/SKILL.md',
}

GATES = {
    'Spec': 'design-spec',
    'Plan': 'task-planning',
    'IndependentReview': 'subagent-driven-development',
    'DualReview': 'dual-review',
    'FinalVerification': 'final-verification',
}

# Navigation surfaces whose prose backtick references name skills (dispatch
# tables, architecture overview, entry/operator dispatch tables, README inventory).
# Only these surfaces are scanned for prose references: a full-prose scan across
# all 170+ references would flag third-party packages (pytest-xdist, react-i18next),
# ARIA attributes, and code examples as false positives.
NAV_SURFACES = [
    'SKILL.md',
    'claw-inspired-operator/SKILL.md',
    'claw-inspired-operator/references/dispatch-table.md',
    'project-bootstrap/references/pack-architecture-overview.md',
    'README.md',
    'README.zh-CN.md',
]

# Backtick tokens that look like pack skill names (lowercase-hyphenated) but are
# legitimately NOT pack skills: global skills the pack points to, and removed
# skills still documented in the README "Removed:" line.
PROSE_EXEMPTIONS = {
    'hermes-agent',              # global Hermes skill (autonomous-ai-agents), not a pack skill
    'writing-plans',             # removed (absorbed into task-planning)
    'low-token-execution-mode',  # removed (vestigial)
    'todo-validation-method-pack',  # removed (absorbed into workflow-pack-acceptance-suite)
}

failures = []

def fail(msg):
    failures.append(msg)
    print(f"  FAIL: {msg}")

def lint(msg):
    print(f"  DOCUMENTATION LINT (advisory): {msg}")


def key_text(relative):
    path = PACK_DIR / relative
    return path.read_text() if path.is_file() else ''


def pass_(label):
    print(f"  PASS: {label}")

# ============================================================
# CHECK 1: Frontmatter validity
# ============================================================
print("=" * 70)
print("CHECK 1: Frontmatter validity (all SKILL.md)")
print("=" * 70)

skill_files = sorted(glob.glob(str(PACK_DIR / '**' / 'SKILL.md'), recursive=True))
total = len(skill_files)
print(f"  Found {total} SKILL.md files")

fm_errors = 0
for f in skill_files:
    try:
        path = Path(f)
        content = path.read_text()
        if not content.startswith('---'):
            fail(f"{path.relative_to(PACK_DIR)}: missing frontmatter delimiter")
            fm_errors += 1
            continue
        parts = content.split('---', 2)
        if len(parts) < 3:
            fail(f"{path.relative_to(PACK_DIR)}: incomplete frontmatter")
            fm_errors += 1
            continue
        fm = yaml.safe_load(parts[1])
        if not isinstance(fm, dict):
            fail(f"{path.relative_to(PACK_DIR)}: empty/unparseable frontmatter")
            fm_errors += 1
            continue
        for field in ['name', 'description', 'version']:
            if field not in fm:
                fail(f"{path.relative_to(PACK_DIR)}: missing '{field}' field")
                fm_errors += 1
    except yaml.YAMLError as e:
        fail(f"{Path(f).name}: YAML parse error - {e}")
        fm_errors += 1
    except Exception as e:
        fail(f"{Path(f).name}: read error - {e}")
        fm_errors += 1

if fm_errors == 0:
    pass_(f"All {total} frontmatters valid (version/inventory owned by check-inventory-counts.py)")

# ============================================================
# CHECK 2: Cross-reference staleness
# ============================================================
print("\n" + "=" * 70)
print("CHECK 2: Cross-reference staleness")
print("=" * 70)

# Build the set of valid skill names
valid_names = set()
for f in skill_files:
    dirname = os.path.basename(os.path.dirname(f))
    if dirname:
        valid_names.add(dirname)
    try:
        parts = Path(f).read_text().split('---', 2)
        fm = yaml.safe_load(parts[1])
        if fm.get('name'):
            valid_names.add(fm['name'])
    except:
        pass

# Scan for references
stale_refs = 0
for f in skill_files:
    fname = os.path.basename(os.path.dirname(f))
    content = Path(f).read_text()

    # Frontmatter related_skills
    try:
        parts = content.split('---', 2)
        fm = yaml.safe_load(parts[1])
        related = fm.get('related_skills') or fm.get('metadata', {}).get('hermes', {}).get('related_skills') or []
        for r in related:
            if r not in valid_names:
                fail(f"{fname}: related_skills → '{r}' (stale)")
                stale_refs += 1
    except:
        pass

    # skill_view() calls
    for m in re.finditer(r"skill_view\(name=['\"]([^'\"]+)['\"]\)", content):
        if m.group(1) not in valid_names:
            fail(f"{fname}: skill_view('{m.group(1)}') (stale)")
            stale_refs += 1

# Prose backtick skill references in navigation surfaces (dispatch tables,
# architecture overview, README inventory). Catches dangling references to
# removed/renamed skills that the structured related_skills + skill_view()
# checks above cannot see (e.g. a removed skill still named in a dispatch table).
for rel in NAV_SURFACES:
    nav_path = PACK_DIR / rel
    if not nav_path.exists():
        continue
    nav_content = nav_path.read_text(errors='replace')
    for m in re.finditer(r'`([a-z][a-z0-9-]+)`', nav_content):
        tok = m.group(1)
        if '-' not in tok:            # skip plain words (python, git, pytest, ...)
            continue
        if tok in valid_names or tok in PROSE_EXEMPTIONS:
            continue
        fail(f"{rel}: prose reference `{tok}` (dangling)")
        stale_refs += 1

if stale_refs == 0:
    pass_("0 stale cross-references")

# ============================================================
# CHECK 3: 5-gate consistency
# ============================================================
print("\n" + "=" * 70)
print("CHECK 3: 5-gate consistency (entry ↔ operator ↔ dual-review ↔ final-verification)")
print("=" * 70)

gate_errors = 0

# 3a: Each key file references the gates it should
required_gates = {
    'entry': ['design-spec', 'task-planning', 'dual-review', 'final-verification'],
    'operator': ['design-spec', 'task-planning', 'dual-review', 'final-verification'],
    'dual-review': ['final-verification'],  # adjacent gates only
    'final-verification': ['dual-review'],  # adjacent gates only
}

for fkey, fpath in KEY_FILES.items():
    content = key_text(fpath) if (PACK_DIR / fpath).exists() else ''
    if not content:
        fail(f"{fkey}: file not found ({fpath})")
        gate_errors += 1
        continue
    for gate_skill in required_gates.get(fkey, []):
        if gate_skill not in content.lower():
            lint(f"{fkey}: missing reference to '{gate_skill}'")
            gate_errors += 1

# 3b: Lane gate chains match between entry and operator
entry_content = key_text('SKILL.md')
op_content = key_text('claw-inspired-operator/SKILL.md')

lane_patterns = {
    'lean': [r'lean.*?independent review', r'lean.*?dual-review', r'lean.*?final-verification'],
    'full': [r'full.*?design-spec', r'full.*?task-planning', r'full.*?independent review',
             r'full.*?dual-review', r'full.*?final-verification'],
    'hotfix': [r'hotfix.*?dual-review', r'hotfix.*?final-verification'],
}

for lane, patterns in lane_patterns.items():
    for pat in patterns:
        has_entry = bool(re.search(pat, entry_content, re.IGNORECASE))
        has_op = bool(re.search(pat, op_content, re.IGNORECASE))
        if has_entry != has_op:
            lint(f"{lane} lane: '{pat}' present in {'entry only' if has_entry else 'operator only'}")
            gate_errors += 1

# 3c: dual-review explicitly requires independent review as prerequisite
dr_content = key_text('dual-review/SKILL.md')
if 'independent review' not in dr_content.lower():
    lint("dual-review: does not reference independent review as prerequisite")
    gate_errors += 1

# 3d: final-verification references dual-review + independent review
fv_content = key_text('final-verification/SKILL.md')
if 'dual-review' not in fv_content.lower():
    lint("final-verification: does not reference dual-review")
    gate_errors += 1
if 'independent review' not in fv_content.lower() and 'delegate_task' not in fv_content.lower():
    lint("final-verification: does not reference independent review verdicts")
    gate_errors += 1

if gate_errors == 0:
    pass_("All 5 gates consistently referenced")

# ============================================================
# CHECK 4: Independent review (a)(b)(c)(d) coverage
# ============================================================
print("\n" + "=" * 70)
print("CHECK 4: Independent review (a)(b)(c)(d) four evidence types")
print("=" * 70)

# Files that MUST define/describe the independent review gate content
IND_REVIEW_FILES = {
    'entry': 'SKILL.md',
    'operator': 'claw-inspired-operator/SKILL.md',
    'dual-review': 'dual-review/SKILL.md',
}

EVIDENCE_PATTERNS = {
    'a (grep/AC mapping)': r'\(a\)[\s*]*.*?(?:grep|line number|acceptance criteria|code→AC)',
    'b (compile/build)': r'\(b\)[\s*]*.*?(?:compile|build)',
    'c (logic correctness)': r'\(c\)[\s*]*.*?(?:logic|correctness)',
    'd (runtime behavioral)': r'\(d\)[\s*]*.*?(?:runtime|behavioral|actual output|execute|real data)',
}

abcd_errors = 0
for fkey, fpath in IND_REVIEW_FILES.items():
    content = key_text(fpath)
    for check_name, pattern in EVIDENCE_PATTERNS.items():
        if not re.search(pattern, content, re.IGNORECASE):
            lint(f"{fkey}: missing evidence type {check_name}")
            abcd_errors += 1

if abcd_errors == 0:
    pass_("All 3 key positions have complete (a)(b)(c)(d)")

# ============================================================
# CHECK 5: Enforcement chain L0-L3 consistency
# ============================================================
print("\n" + "=" * 70)
print("CHECK 5: Enforcement chain L0-L3 consistency")
print("=" * 70)

LAYER_PATTERNS = {
    'L0': [r'L0.*AGENTS\.md', r'AGENTS\.md.*entry controller', r'auto.?loaded.*session'],
    'L1': [r'L1.*(?:memory|mandate)', r'WORKFLOW MANDATE', r'mid.?session'],
    'L2': [r'L2.*gate.?enforce', r'pre.?commit', r'fabricat|stale.*evidence|test evidence'],
    'L3': [r'L3.*watchdog', r'cron', r'\.state/.*artifact'],
}

chain_errors = 0
for fkey in ['entry', 'operator']:
    fpath = KEY_FILES[fkey]
    content = key_text(fpath)
    for layer, patterns in LAYER_PATTERNS.items():
        found = any(re.search(p, content, re.IGNORECASE) for p in patterns)
        if not found:
            lint(f"{fkey}: {layer} enforcement layer not described")
            chain_errors += 1

if chain_errors == 0:
    pass_("L0-L3 enforcement chain consistent across entry and operator")

# ============================================================
# SUMMARY
# ============================================================
print("\n" + "=" * 70)
total_failures = len(failures)
print(f"DOCUMENTATION LINT: {gate_errors + abcd_errors + chain_errors} observations (advisory; not runtime gate verification)")
print("Behavioral acceptance: NOT RUN; commercial readiness: NOT ASSESSED")
if total_failures == 0:
    print("RESULT: STRUCTURAL CHECKS PASS")
else:
    print(f"RESULT: {total_failures} STRUCTURAL FAILURE(S)")
print("=" * 70)
sys.exit(1 if total_failures else 0)

