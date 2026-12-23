# Subagent Task Packet Template

```text
Task Packet
task_id: <Tn or batch id>
authority_basis: <spec/plan/user request + revision if known>
objective: <one bounded outcome>
scope: <files, modules, endpoints, docs, or surfaces>
out_of_scope: <what must not change>
constraints: <style, compatibility, security, performance, timebox>
checks: <commands or evidence expected>
tdd: <required | waived | not applicable> + reason
done: <definition of done>
escalate_if: <ambiguity, scope expansion, failing checks, unsafe overlap>
return_evidence: <diff summary, checks, paths, blockers, residual risk>
```
