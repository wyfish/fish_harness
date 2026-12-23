---
name: i18n-l10n
description: Use when adding i18n internationalization or localization.
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [i18n, l10n, internationalization, localization, translation]
    related_skills: [documentation-standards, design-spec, dual-review]
---

# Internationalization & Localization (i18n/l10n)

## Role

Internationalization (i18n) and localization (l10n) patterns. Use when adding multi-language support, setting up translation workflows, or designing for RTL languages. i18n = code changes to support multiple languages. l10n = translating content for a specific locale.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- Adding multi-language support
- Setting up translation extraction and workflow
- Designing for RTL (right-to-left) languages
- Reviewing i18n during dual-review

## Key Principles

1. **Never concatenate translated strings.** Use parameterized templates: `_("You have {count} items")`.
2. **Never use translated strings as keys.** `if status == "Shipped"` → use enum values.
3. **Design for text expansion.** English → German expands ~35%. UI must accommodate.
4. **Date/time/currency use locale-aware formatting.** No hardcoded `MM/DD/YYYY`.

### String Extraction Pattern

```python
# Bad
print("Welcome back, " + user.name)

# Good: parameterized with plurals
print(_("Welcome back, {name}").format(name=user.name))
print(ngettext("{count} message", "{count} messages", count).format(count=count))
```

### Translation Files

```json
// en.json
{
  "welcome.back": "Welcome back, {name}",
  "messages.count": "{count} message",
  "messages.count_plural": "{count} messages"
}
```

Key naming: `page.section.element` → `auth.login.title`, `checkout.summary.total`.

## RTL Support

Use CSS logical properties, not left/right:

```css
.element {
  margin-inline-start: 16px;  /* instead of margin-left */
  text-align: start;          /* instead of text-align: left */
}
[dir="rtl"] .arrow-next { transform: scaleX(-1); }
```

## Translation Workflow

| Phase | Tool | Output |
|-------|------|--------|
| Extract | `xgettext`, `i18next-parser` | `.pot` / `.json` template |
| Translate | Lokalise, Crowdin, POEditor | Translated files |
| Review | Human linguist | Reviewed translations |
| Integrate | CI pipeline check | Build-time validation |
| Test | Pseudo-localization | Visual regression |

### Pseudo-Localization

Replace ASCII with accented Unicode to catch hardcoded strings:
```
"Welcome" → "Ŵéļçøɱé"          (same length)
"Welcome" → "WWWeelllcccooommmeee" (3x expansion)
```

## Framework Quick Reference

**Python:** `gettext` — extract with `xgettext`, compile with `msgfmt`.
**React:** `react-i18next` — `t('key', { param })` in components.
**Backend:** Parse `Accept-Language` header, pick best supported locale, fall back to `en`.

## i18n Review Checklist

- [ ] No hardcoded user-visible strings
- [ ] No concatenation of translated strings
- [ ] Locale-aware date/time/currency formatting
- [ ] UI accommodates 35% text expansion
- [ ] RTL supported or explicitly out of scope
- [ ] Consistent translation key naming
- [ ] Pseudo-localization tested
- [ ] Missing translations fall back gracefully

## Pitfalls

1. **Concatenating translated strings** — `"Page " + n + " of " + total` → use `_("Page {n} of {total}")`.
2. **Display text as logic keys** — `if status_label == "Shipped"` → use enum.
3. **Hardcoding number formats** — 1,234.56 (US) vs 1.234,56 (DE). Use locale formatters.
4. **Hardcoding left/right** — use CSS logical properties for RTL.
5. **No fallback for missing translations** — show fallback language, not crash.

## Do Not

- Concatenate translated strings
- Use display text as logic keys
- Hardcode date/number formats
- Assume left-to-right layout
- Ship without pseudo-localization testing
