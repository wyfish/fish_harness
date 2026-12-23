# Public Runtime Surface

## Single Entry and Controller

All new or resumed software work enters through `software-development` →
`claw-inspired-operator` → `engineering-workflow-router`. The root is a signpost;
`claw-inspired-operator` is the sole execution controller. Classification/resume,
actual engage → record, authority/readiness and the next unresolved gate remain
required when a capability is requested directly or by slash command.

## On-Demand Runtime Capabilities (Not Alternate Entries)

- `engineering-workflow-router`: classify or resume all eight registered routes
- `fast-path-execution`: bounded fast implementation and inline self-verification
- `lean-disciplined-execution`: bounded non-trivial implementation
- `exploratory-spike-execution`: time-boxed experiment and decision
- `systematic-debugging`: investigation and diagnosis/handoff
- `design-spec`, `task-planning`: selected planning gates, including Plan-Only Mode
- `independent-review`, `dual-review`, `final-verification`: only when required by the selected route
- `incident-response`, `hotfix-execution`: confirmed incident stabilization and authorized fix
- `ai-product-release`: production AI behavior and retained implementation obligations
- `workflow-pack-acceptance-suite`: bounded audit/report or owning pack audit
- `subagent-driven-development`, `test-driven-development`: execution helpers
- Other domain skills: load only for the current capability boundary

No retired router alias is a classification entry. Planning-only, incident, AI,
audit and slash requests still pass through the root/controller. A requested
capability never grants implementation, release or review authority by itself.

## Canon and Command Surface

`workflow-shared-references/references/route-contracts.json` is the only machine
route/stage/mode/gate truth. Shared references, maintainer docs and templates are
supporting surfaces, not controller peers. Load only the next needed reference;
slash skill loading is on demand, not guaranteed single-turn context or automatic
linked-reference preload.

`workflow-shared-references/scripts/generate_required_commands.py --route <route>
--stage <stage> --mode <legal-mode> --json` projects canonical selected checks,
artifacts, mode obligations and command strings for all eight routes. Existing
`--route ... --json` calls default to classification (fast normal; otherwise
standard). Optional `--state-dir`, `--candidate-root` and `--task` bind real inputs.
Unresolved returned nonce, target/evidence and controller dispatch are explicit;
`GENERATED / NOT_EXECUTED` is not executed evidence or PASS.

Fast remains inline L1 (eligible ultra L0), without independent/dual/final-review
or whole-suite gates. Local authorization and projections do not prove native
session binding, active enforcement, release readiness or platform identities.
