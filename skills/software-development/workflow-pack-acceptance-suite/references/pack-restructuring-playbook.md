# Pack Restructuring Playbook (Track E)

When restructuring the pack, keep the validated sequence compact:

1. unify versions across the pack
2. preserve mandatory sections and concrete pitfalls in core gates
3. remove hardcoded project paths from general-purpose skills
4. merge narrow duplicate skills only when trigger domains overlap
5. preserve lineage when deleting absorbed skills
6. keep the operator as the single controller
7. update `related_skills`, operator dispatch, bootstrap routing references, and final-verification links for every new first-class skill
8. index every shared reference file in `workflow-shared-references/SKILL.md`
9. extract large examples to `references/`, `templates/`, or `docs/` instead of bloating SKILL.md
10. re-run Track A plus hardening after every structural edit; re-run Track B/C when gates or routing semantics change