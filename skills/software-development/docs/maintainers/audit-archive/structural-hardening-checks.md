# Structural Hardening Checks for Software-Development Skill Packs

Use these checks after the standard structural audit when evaluating whether a workflow pack is clear enough for production/commercial use. They catch issues that can pass version/reference/island checks but still confuse models or break generated documentation.

## Checks Added

1. **Empty mandatory sections**
   - Flag any `## Role`, `## Enter When`, `## Pitfalls`, or `## Do Not` section with no substantive body.
   - Empty `Do Not` is especially risky on gate skills such as `final-verification` because it removes negative constraints from the completion gate.

2. **Section-title drift**
   - Preferred pack titles are `Role`, `Canon Source`, `Enter When`, `Pitfalls`, and `Do Not`.
   - Flag variants such as `Purpose`, `Activation Rule`, `Entry Conditions`, `Use When`, `When to Use`, `Guardrails`, `Problem`, and `Usage` unless the skill is explicitly an index/reference-only skill.
   - Drift is not always a functional failure, but it reduces scanability and automatic extraction reliability.

3. **Malformed Markdown tables**
   - Flag table rows beginning with `||` or `|||`; these usually indicate a missing first cell and can break renderer/parser interpretation.
   - Also flag inconsistent pipe counts inside the same table.

4. **Support-file promises that do not exist**
   - Resolve backticked paths under `references/`, `templates/`, `scripts/`, and `assets/` relative to the skill directory.
   - For shared canon references such as `references/pack-field-canon.md`, allow resolution under `workflow-shared-references/references/`.
   - Flag promised local support files that are missing, especially template/playbook files advertised in a `References` section.

5. **Stub/corruption signatures**
   - Flag very small documentation/support files that contain tool cache text such as `File unchanged since last read`.
   - Do not record this as a permanent tool limitation; repair or delete the poisoned file and add a validator check.

6. **Bootstrap/operator semantic drift**
   - If onboarding docs say skills are "always loaded" while the operator says "load only the next needed skill", rewrite onboarding language to "always available as the control path".
   - The operator remains the execution authority; onboarding decision trees are explanatory, not competing routing logic.

## Quick Python Probe

```python
import re
from pathlib import Path

D = Path.home() / ".hermes" / "skills" / "software-development"
shared = D / "workflow-shared-references" / "references"
variant_titles = {"Purpose", "Activation Rule", "Entry Conditions", "Use When", "When to Use", "Guardrails", "Problem", "Usage"}
mandatory = {"Role", "Enter When", "Pitfalls", "Do Not"}

for md in sorted(D.glob("*/SKILL.md")):
    name = md.parent.name
    content = md.read_text(errors="replace")

    # Empty/tiny sections
    for m in re.finditer(r"^##\s+(.+?)\s*\n(.*?)(?=^##\s+|\Z)", content, re.M | re.S):
        title, body = m.group(1).strip(), m.group(2).strip()
        if title in mandatory and len(body) < 20:
            print(f"EMPTY_SECTION {name}: ## {title}")

    # Section title drift
    heads = set(re.findall(r"^##\s+(.+)$", content, re.M))
    drift = sorted(heads & variant_titles)
    if drift and name != "workflow-shared-references":
        print(f"TITLE_DRIFT {name}: {drift}")

    # Malformed table rows
    for i, line in enumerate(content.splitlines(), 1):
        if re.match(r"^\|\|+", line):
            print(f"BAD_TABLE {name}:{i}: {line[:120]}")

    # Backticked support paths
    for ref in sorted(set(re.findall(r"`((?:references|templates|scripts|assets)/[^`\s]+)`", content))):
        ref = ref.rstrip(".,)")
        candidates = [D / name / ref]
        if ref.startswith("references/"):
            candidates.append(shared / Path(ref).name)
        if not any(p.exists() for p in candidates):
            print(f"MISSING_SUPPORT {name}: {ref}")

for p in sorted(D.glob("**/*")):
    if p.is_file() and p.name != "SKILL.md":
        text = p.read_text(errors="replace")[:220]
        if "File unchanged since last read" in text:
            print(f"POISONED_STUB {p.relative_to(D)}")
```

## Interpretation

- Treat `EMPTY_SECTION` on core gates as P1.
- Treat `MISSING_SUPPORT` as P1 when the missing file is advertised as a detailed playbook/template used by the skill; otherwise P2.
- Treat `TITLE_DRIFT` and `BAD_TABLE` as P2 unless they affect the operator or a mandatory gate.
- Treat `POISONED_STUB` as P2 if outside runtime skills, P1 if the poisoned file is loaded by a skill.
