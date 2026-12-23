# Workflow Maturity and Candidate-Fingerprint Probes

Use this when a project generator claims to install or enforce an agent workflow.

## Isolated maturity probe

Run every check inside the same isolated HOME/profile created by the generator, not against the reviewer's global Hermes state.

1. **Installed**
   - Parse the profile-local managed-skill manifest and count tracked files.
   - Check the pack root and required gate scripts exist.
2. **Discoverable**
   - Run `hermes --profile <name> skills list --enabled-only`.
   - Require the workflow entry and material review/verification skills to appear; filesystem presence alone is insufficient.
3. **Executable**
   - Invoke the profile-local reference checker.
   - Locate gate entry points from the copied pack or its manifest instead of assuming an old subdirectory, then run harmless commands such as `gate_enforcer.py --help` using the generated profile's interpreter/environment.
   - Keep maturity probes independent: one missing or relocated optional entry point must be reported, but must not prevent collection of enabled/enforced negative-test evidence.
4. **Enabled**
   - Inspect project/profile wiring separately: project instructions, profile memory mandate content, hook installation (external/operator-provided, since the pack ships none), and cron registration.
   - A memory directory, database, or generic memory configuration is not proof that the workflow mandate is injected. Require the actual live mandate source and relevant content.
   - A skill shown as `enabled` by the skills CLI means loadable capability, not automatic invocation of every workflow gate.
5. **Enforced**
   - Attempt a bypass that should be blocked, such as committing without evidence or archiving before verification.
   - Record the exact bypass command and exit status. A successful evidence-free commit (`rc=0`) is direct evidence that the commit layer is not enforced.
   - If no blocker is installed, classify below `enforced`; absence cannot produce an enforcement PASS.

## Watchdog attribution

A global or historical job is not project-level evidence. Require all of:

- matching profile;
- canonical project workdir;
- aligned state path;
- active schedule/status;
- successful, relevant execution.

A disabled/completed job or one failing in another directory does not prove that the generated project enabled enforcement.

## Dirty-candidate freshness

Fingerprint before test dispatch and after all batches:

- `HEAD`;
- SHA-256 of `git diff --binary`;
- hashes of reviewed untracked inputs;
- direct hashes of material files.

If any fingerprint changes, including from concurrent edits, discard mixed evidence and rerun compile/runtime checks on the final candidate. Record the final fingerprint in the verdict. Do not claim a commit/tag release PASS for a dirty candidate; report code-candidate PASS separately from release readiness.
