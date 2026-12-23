# First Week Adoption Demo

Use this demo to onboard a team to the software-development workflow pack without asking them to read every skill first.

## Goal

By the end of the first week, a new team should have exercised the common operating loop:

- route a small fast fix
- deliver one lean feature
- add one E2E or integrated verification path
- run one release gate
- run one retrospective with evidence gaps and friction notes

## Day 0: Setup and Orientation

Audience: engineering lead, 1-3 pilot developers, release owner.

Actions:

1. Install or sync the pack into the target Hermes profile.
2. Open `project-bootstrap` for the 5-minute overview.
3. Load `claw-inspired-operator` for real work.
4. Pick one pilot feature with low customer risk but real product value.
5. Choose where workflow artifacts live, usually `.hermes/state/` or `docs/engineering/`.
6. Run the local pack audit if this pack is being edited:

```bash
./scripts/run-pack-audit.sh
```

Success evidence:

- adoption owner named
- pilot task chosen
- state/artifact path chosen
- audit command succeeds or is explicitly not applicable

## Day 1: Fast Fix Exercise

Prompt:

```text
Use the software-development workflow pack. Route and execute this small local fix: <minor bug/typo/config correction>.
```

Expected route:

- `fast-path-execution`
- L0 ultra-small output if criteria hold
- one narrow validation command or direct evidence
- compact final verification

Watch for:

- accidental lean/full ceremony for a trivial local fix
- claiming completion without evidence
- fast route used for non-local behavior change

## Day 2: Lean Feature Exercise

Prompt:

```text
Use the software-development workflow pack. Implement this bounded feature with TDD and final verification: <pilot feature>.
```

Expected route:

- `lean-disciplined-execution`
- short spec or spec stub
- task plan or task stub
- TDD RED/GREEN when behavior changes
- `dual-review`
- `final-verification`

Success evidence:

- acceptance basis captured
- test evidence captured
- review verdict explicit
- final verification maps acceptance to evidence

## Day 3: Integrated/E2E Verification

Prompt:

```text
Add or run an E2E/integrated smoke check for the pilot feature's main user journey.
```

Expected skill:

- `e2e-testing` when UI/API or cross-service behavior matters

Success evidence:

- command output
- target environment or base URL
- screenshot/trace/log if practical
- disclosed gaps if browser automation is unavailable

## Day 4: Release Gate Exercise

Prompt:

```text
Prepare a release gate record for this pilot change. Include checks, rollback notes, residual risk, and final go/no-go.
```

Expected skill:

- `release-management`
- security/evidence checks if merge or deployment-facing

Success evidence:

- changelog or release note if applicable
- rollback note
- release gate verdict
- skipped checks explicitly disclosed

## Day 5: Retrospective

Ask:

- Did routing feel obvious?
- Did the output feel too long or too short?
- Which checks were missing or hard to run?
- Did the final verification make completion clearer?
- Which templates should be pre-created for this team's repo?

Produce:

```text
Adoption Retrospective
what_worked:
friction:
missing_tools:
policy_updates:
next_pilot:
owner:
```

## Anti-Patterns to Catch During the Demo

- Starting implementation before route classification
- Treating fast as the default for every task
- Skipping `dual-review` for lean work
- Letting a stale review survive post-review edits
- Calling work done without acceptance-to-evidence mapping
- Loading many helper skills preemptively instead of only the next needed skill
