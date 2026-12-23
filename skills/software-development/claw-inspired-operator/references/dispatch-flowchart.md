# Dispatch Flowchart — Visual Architecture

Mermaid diagram of the **eight-route** dispatch architecture. Rendered by any Mermaid-compatible viewer. The machine-readable source for route names and gate order is `workflow-shared-references/references/route-contracts.json`; this diagram is a visual projection.

```mermaid
flowchart TD
    USER["👤 User Request"]
    ENTRY["software-development\n(Entry Signpost)"]
    OP["claw-inspired-operator\n(Execution Controller)"]

    USER --> ENTRY
    ENTRY --> OP

    OP -->|new work| ROUTER["engineering-workflow-router\n(New-Work Classifier)"]
    OP -->|resume work| WORKFLOW["engineering-workflow-router\n(Resume Router)"]
    OP -->|selected lawful gate only| GATE_DISPATCH

    ROUTER -->|"SEV0/SEV1 incident; mitigation; urgent narrow fix"| INCIDENT["incident-response"]
    ROUTER -->|"production AI behavior release"| AI["🤖 AI RELEASE\nai-product-release"]
    ROUTER -->|"read-only bounded assessment"| AUDIT["🧾 AUDIT LANE\nscope → evidence → report"]
    ROUTER -->|"local, low-risk, verifiable"| FAST["⚡ FAST LANE\nfast-path-execution"]
    ROUTER -->|"uncertainty reduction"| EXPLORE["🔬 EXPLORATORY\nexploratory-spike-execution"]
    ROUTER -->|"root cause unknown; diagnosis only"| INVESTIGATE["🔍 INVESTIGATION\nsystematic-debugging"]
    ROUTER -->|"bounded, non-trivial"| LEAN["📋 LEAN LANE\nlean-disciplined-execution"]
    ROUTER -->|"ambiguous, broad, risky"| FULL["🏗️ FULL LANE\ndesign-spec"]

    WORKFLOW -->|"find earliest unresolved gate"| RESUME_GATE["Repair → Re-enter"]

    INCIDENT["incident-response\n(SEV0/SEV1)"]
    INCIDENT -->|stabilized incident packet| HOTFIX["🔥 HOTFIX LANE\nhotfix-execution"]

    AI --> AI_EVAL["llm-evaluation"]
    AI_EVAL --> AI_SAFE["safety-gate (composite Phase 2)"]
    AI_SAFE --> AI_DATA["data-quality-review"]
    AI_DATA --> AI_ROLL["staged rollout"]
    AI_ROLL --> AI_VERIFY["final-verification (L4)"]

    AUDIT --> AUDIT_SCOPE["scope + evidence"]
    AUDIT_SCOPE --> AUDIT_REPORT["classified findings + report"]
    AUDIT_REPORT --> AUDIT_HANDOFF["handoff; findings become new routed work"]

    FAST --> FAST_GATES
    EXPLORE --> EXPLORE_CLOSE["Exploratory Closeout\nkeep / discard / next"]
    INVESTIGATE --> INVESTIGATE_CLOSE["Investigation Closeout\nreport → handoff"]
    LEAN --> LEAN_GATES
    FULL --> FULL_GATES

    subgraph FAST_GATES["Fast Gates"]
        F1["ultra-small shortcut?"]
        F2["local validation"]
        F3["inline self-verification\n(L0 or L1; no final-verification skill)"]
        F1 -->|normal or eligible ultra| F2
        F2 --> F3
    end

    subgraph LEAN_GATES["Lean Gates"]
        L1["short spec / spec stub"]
        L2["bounded tasks"]
        L3["implementation + TDD"]
        L4["delegate_task independent review ×1\n(grep + compile + logic + runtime)"]
        L5["dual-review\n(acceptance + quality)"]
        L6["delegate_task final-verification\n(L2)"]
        L1 --> L2 --> L3 --> L4 --> L5 --> L6
    end

    subgraph FULL_GATES["Full Gates"]
        FL1["design-spec\n(approval gate)"]
        FL2["task-planning"]
        FL3["implementation + TDD"]
        FL4["delegate_task independent review ×2\n(cross-audit; grep + compile + logic + runtime)"]
        FL5["dual-review\n(acceptance + quality)"]
        FL6["delegate_task final-verification\n(L3-L4)"]
        FL1 --> FL2 --> FL3 --> FL4 --> FL5 --> FL6
    end

    subgraph GATE_DISPATCH["Gate-Level Dispatch"]
        GD1["design-spec"]
        GD2["task-planning"]
        GD3["dual-review"]
        GD4["final-verification"]
        GD5["test-driven-development"]
        GD6["systematic-debugging"]
        GD7["subagent-driven-development"]
        GD8["autonomous-multi-agent"]
        GD9["independent-review\n(route-specific prerequisite)"]
    end

    GD9 -->|lean: independent reviewer ×1| L4
    GD9 -->|full: independent reviewers ×2| FL4

    HOTFIX --> H1["hotfix brief"]
    H1 --> H2["implement (narrowest fix)"]
    H2 --> H3["dual-review (mandatory)"]
    H3 --> H4["final-verification at L2 (fix contract)"]
    H4 --> H5["deploy via release-management; L4 production verification or explicit deferral"]
    H5 --> H6["validate tracked ≤24h regression obligation"]
    HOTFIX -.->|production AI behavior overlay; keep hotfix gates| AI_EVAL

    RESUME_GATE -->|stale spec| FL1
    RESUME_GATE -->|stale plan| FL2
    RESUME_GATE -->|missing review| GD9
    RESUME_GATE -->|conflicted evidence| GD4

    F3 --> DONE["✅ COMPLETE"]
    EXPLORE_CLOSE --> DONE
    INVESTIGATE_CLOSE --> DONE
    L6 --> DONE
    FL6 --> DONE
    H6 --> DONE
    AI_VERIFY --> DONE
    AUDIT_HANDOFF --> DONE

    style ENTRY fill:#f0f0f0,stroke:#999
    style OP fill:#ffd700,stroke:#b8860b
    style ROUTER fill:#87ceeb,stroke:#4682b4
    style WORKFLOW fill:#87ceeb,stroke:#4682b4
    style FAST fill:#90ee90,stroke:#228b22
    style EXPLORE fill:#dda0dd,stroke:#8b008b
    style INVESTIGATE fill:#b0c4de,stroke:#4682b4
    style LEAN fill:#ffa500,stroke:#ff8c00
    style FULL fill:#ff6347,stroke:#dc143c
    style HOTFIX fill:#ff4444,stroke:#8b0000
    style AI fill:#4169e1,stroke:#00008b
    style AUDIT fill:#e6e6fa,stroke:#6a5acd
    style DONE fill:#32cd32,stroke:#006400
```

All eight routes resume through the router; repair the earliest unresolved gate. Classification precedence/stages/modes come from JSON, not graph edge order. AI release also preserves any required implementation spec/plan/reviews. Gate-level arrows require route readiness; no direct fast/hotfix bypass.

## Lane Summary

| Lane | Entry Condition | Key Skills | Exit Gate |
|------|----------------|------------|-----------|
| **fast** | local, low-risk, single-surface, verifiable | fast-path-execution | inline self-verification (L0/L1; no `final-verification` skill) |
| **exploratory** | uncertainty reduction, prototype, feasibility | exploratory-spike-execution | closeout (keep/discard/next; no-brief mode allowed) |
| **investigation** | root cause unknown, diagnosis needed | systematic-debugging | diagnosis closeout (report → separately authorized handoff) |
| **lean** | bounded, non-trivial, medium-small | lean-disciplined-execution | delegate_task independent review ×1 → dual-review → delegate_task final-verification (L2) |
| **full** | ambiguous, architecture-affecting, multi-component | design-spec → task-planning | delegate_task independent review ×2 → dual-review → delegate_task final-verification (L3/L4) |
| **hotfix** | SEV0/SEV1, mitigated, narrow fix | incident-response → hotfix-execution | dual-review → final-verification (L2) → deploy with L4 verification (or explicit deferral) → tracked 24h test obligation |
| **ai_release** | AI behavior change to production | ai-product-release (composite) | evaluate → safety → data/explicit skip → rollout → final-verification (L4) |
| **audit** | bounded read-only analysis, review, compliance check | scoped audit capability | evidence-backed report delivery; findings spawn separately classified work |

## Infrastructure Skills (loaded at task boundary)

ci-cd-integration · database-migration · dependency-migration · release-management ·
documentation-standards · observability-standards · incident-response · security-review ·
performance-testing · contract-testing · compliance-audit · team-coordination
