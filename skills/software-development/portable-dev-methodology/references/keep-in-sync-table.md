# Keep in Sync Table

When the Hermes pack changes, sync the portable pack:

| Hermes Change | Portable Sync |
|---------------|---------------|
| New lane added | AGENTS.md lane table + METHODOLOGY.md lane section |
| New gate rule | AGENTS.md gate checklist + METHODOLOGY.md gate section |
| Independent review gate added (v3.2.0+) | Gate count 4→5. Update AGENTS.md Mandatory Gates (add Gate #3), AGENTS.md Review Rules (add independent review line), README Mandatory Gates section (add new section + renumber), README.zh-CN version header, METHODOLOGY lean/full gate chains, METHODOLOGY.zh-CN lean/full gate chains, CHANGELOG. Also update this SKILL.md version + Role section. |
| New methodology script (.state/-based) | Port to portable script; auto-discovered by install.sh |
| Score change | README.md + README.zh-CN.md version header + this SKILL.md Role section |
| Script count change | Run `sync-counts.py --update-manifest` then `sync-counts.py --fix`. This auto-updates AGENTS.md, README.md, README.zh-CN.md, METHODOLOGY.md, MOBILE.md, and external docs. No more manual grep-and-replace across 10 files. |
| Test count change | Run `sync-counts.py --update-manifest` then update this SKILL.md (Role, Testing Protocol 3 numbers, File Architecture, CI Workflow numbers). sync-counts.py handles portable pack docs; this SKILL.md must be updated manually. |
| Template count change | README.md file tree |
| Adapter count change | README.md adapter table + README.zh-CN changelog + tool-adapter-scoring.md |
| Adapter enrichment | tool-adapter-scoring.md rubric + tool-adapter-scores-*.md snapshot + CHANGELOG (all three together) |
| Any version bump | External docs: `ai_tools/software-development-quickstart.md` + `ai_tools/software-development-quickstart.zh-CN.md` + `ai_tools/software-development-training-manual.md` + `ai_tools/software-development-training-manual.zh-CN.md` (measured-inventory header, version line) |
| New platform layer | extension-layer-pattern.md Step 5 (8-dimension check) + sync-maintenance-checklist.md §7 |
| DB migration joint gate | AGENTS.md section + METHODOLOGY.md brownfield section |
| Brownfield/legacy patterns | METHODOLOGY.md brownfield section |
| New shared_defs functions | Update METHODOLOGY.md shared definitions section |
| New compliance script | Update ENTERPRISE.md Section 11 + test_suite.py ALL_SCRIPTS + install.sh auto-discovery picks it up |
| Enterprise layer update | Sync ENTERPRISE.md sections 1-12, AGENTS.md Enterprise reference, PR template |
| Mobile layer update | Sync MOBILE.md, templates/mobile-*.md/yml, tools/xcode-android-studio.md, test_suite.py ALL_SCRIPTS |
| Mini program layer update | Sync WECHAT-MINI-PROGRAM.md, templates/miniprogram-*.md/yml, tools/wechat-devtools.md |

Version bump rules: major for new lanes/gates/CLI, minor for script additions, patch for fixes.

Full maintenance checklist: `references/sync-maintenance-checklist.md` — run after every batch of changes.
