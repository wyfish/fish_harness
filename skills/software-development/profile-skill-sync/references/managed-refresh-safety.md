# Managed Profile refresh safety

Use for refreshing project-local software-development copies from the live global pack.

- Separate skill-source refresh from whole-Profile regeneration. Preserve model/provider/delegation configuration, credentials, custom skills, sessions, cron, plugins and existing project hooks unless each is explicitly in scope.
- Exclude the pack root `.hermes/` from copying and new ownership manifests. Detach formerly mismanaged operational/history entries without reading their historical hashes or deleting their bytes; never propagate global audit PASS as project evidence.
- Keep source selection identical across fingerprinting, backup, copying, readback and rollback. Root-only archive/dist exclusions must not silently become recursive exclusions in another stage.
- Classify manifest drift before replacement. Current source equality or an exact historical Git blob match can explain old synchronization; unknown edits remain conflicts. Preserve unowned project-specific files and do not use a blanket force override.
- Reject target root and writable-path ancestor symlinks before writes. Preserve bytes and executable modes in backups and readback.
- Freeze source hashes/modes, copy from a retained snapshot, and compare readback to frozen values rather than mutable snapshot paths. Check snapshot and live source/helper identities before/after copying and before success; drift must trigger rollback.
- Verify injected mid-rollout failure restores original files/modes and removes newly copied files, including nested directories selected by the helper. A synthetic 5-Profile PASS does not substitute for actual target readback.
- Keep the pack self-audit hook pack-only. Copying its source is not installing a hook; never replace a project's own gate hook implicitly.
- Treat `hermes plugins enable` as a runtime-affecting operation: current activation code can notify Desktop/backend and gateway to reload plugins. Obtain maintenance authority separately; a CLI inventory entry alone does not prove hooks registered or enforcement active.
- Check plugin discovery against the actual active Profile home. Do not assume default-home user plugins are inherited by another Profile.
- Serialize reviewer authorization handoffs for the same project. Use pure engage then record commands; when explicitly handing off a fresh binding, use the supported audited `--rotate`, not combined shell commands or guard bypasses.
- In isolated launcher tests, bind `HERMES_HOME` consistently to the named Profile. Match rollback digests to actual backup exclusions while retaining explicit model/delegation/source/custom/history preservation assertions; runtime logs excluded from backups must not manufacture a source-drift failure.
- Run one full audit after the source stabilizes. Repair rounds use affected tests and cheap parent replays, retaining original failures; targeted PASS never upgrades a previous aggregate failure or constitutes formal L3/release acceptance.
