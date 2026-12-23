# Troubleshooting Guide — Common Errors

Quick diagnosis for the most frequent issues when using the software-development pack.

---

## API / Connection Errors

### "ConnectionError / sock.connect timeout" (urllib3)

**Symptom:** Hermes fails to start with a urllib3 connection error showing `sock.connect(sa)`.

**Causes & fixes:**

| Cause | Check | Fix |
|-------|-------|-----|
| **Transient network** | `curl -sI https://api.deepseek.com/v1/models` | Wait and retry. These are usually <1 min. |
| **Invalid/expired API key** | `hermes --profile <name> chat -q "test"` returns 401 | Update `DEEPSEEK_API_KEY` in `~/.hermes/.env`, then re-run `create-hermes-project.sh` |
| **Wrong provider URL** | Check `~/.hermes/profiles/<name>/config.yaml` → `providers.<name>.base_url` | Fix URL or switch provider |
| **Firewall/Proxy** | `curl` works but Python doesn't | Set `HTTP_PROXY`/`HTTPS_PROXY` env vars |

### "401 Authorization Required"

**Symptom:** API returns 401 even though the key seems correct.

**Fix:**
```bash
# 1. Verify key works
source ~/.hermes/.env
curl -s https://api.deepseek.com/v1/models \
  -H "Authorization: Bearer $DEEPSEEK_API_KEY" | jq .

# 2. If 401, the key is expired/wrong — get a new one
# 3. Update global .env
# 4. Re-run create-hermes-project.sh from project root
cd /path/to/project
/Users/yuwang/ai_tools/create-hermes-project/create-hermes-project.sh .
```

---

## Python Version Confusion

### "I'm using Python 3.11 but Hermes shows Python 3.13"

**This is normal.** Hermes uses its own virtual environment (`~/.hermes/hermes-agent/venv/`) with its own Python version. Your project's Python version is independent.

```
Project Python (your code):      Python 3.11  ← you control this
Hermes Python (the agent):       Python 3.13  ← manages itself
```

They don't interfere with each other. The project's venv is activated only when you run your application code — Hermes has its own session.

---

## Profile / Skill Issues

### Profile not found or stale

**Symptom:** `hermes --profile <name> chat` says "Profile not found" or skills are outdated.

**Fix:**
```bash
# Check if profile exists
hermes profile list | grep <name>

# Re-create/update the profile
cd /path/to/project
/Users/yuwang/ai_tools/create-hermes-project/create-hermes-project.sh .
```

### "No module named 'xxx'" or import errors

**Symptom:** Hermes fails with a Python import error.

**Causes:**
1. Hermes venv is corrupted → `hermes update` or reinstall
2. Profile config references a non-existent provider → check `providers` in config.yaml

---

## Subagent / Multi-Agent Issues

### Subagent writes to wrong directory

**Known issue:** `delegate_task` subagents inherit the parent's CWD, NOT the project root. Subagents may write to `~/.hermes/state/` instead of the project's `.hermes/state/`.

**Workaround:** Always use absolute paths in subagent `goal` and `context`:
```
goal: "Write results to /absolute/path/to/project/.hermes/state/tasks/T1.json"
context: "Project is at /absolute/path/to/project. Plan at /absolute/.../.hermes/state/plan.json"
```

### Subagent timeout or stall

**Symptom:** Subagent hangs or times out.

**Fix:**
1. Check per-phase circuit breaker status
2. Reduce task scope — split large tasks
3. Use `--max-turns N` to limit agent turns
4. Check subagent completion JSON at `.hermes/state/tasks/<id>.json`

---

## Pack Integrity and Authorization

### Reference integrity fault

Run `workflow-shared-references/scripts/check_references.py --self-test` and then the relevant check from pack root during changed-canon diagnosis/audit, not before every ordinary dispatch. Broken checker (exit 2) → record checker fault and inspect live inventory read-only; do not compare historical fixed totals or claim checker PASS.

### Legacy/stale/corrupt signed token — write locked

Load entry → controller → router (classification/resume), then use actual local engagement:

```bash
python3.11 ~/.hermes/skills/software-development/scripts/tool-guard.py engage \
  --route <selected-lane> --task "<summary>" --cwd <absolute-project-root>
python3.11 ~/.hermes/skills/software-development/scripts/tool-guard.py record \
  --route <selected-lane> --task "<summary>" --cwd <absolute-project-root> \
  --router-nonce <actual-returned-ROUTER_NONCE>
```

Capture returned nonce exactly; no fabricated nonce. Signed authorization uses `version: "2"`, canonical fields route/task/task_hash/recorded_at/project_root/router_engagement/session_id/sig, timezone-aware recorded_at and default six-hour TTL. Legacy version, unknown/malformed fields, bad HMAC, root mismatch, missing engagement, future/expired timestamps fail closed. **Fresh engage → record** is migration; no automatic version rewrite. `--force` records MISSING engagement, which fails lawful authorization; it is not a repair shortcut. Local API engagement does not attest actual skill loading or platform identity.

### Gate failure despite task COMPLETE

Inspect canonical per-gate `gate_results`/`gate_checks`. Implementation/checkpoint flags cannot clear spec, review, final or release gates. `lane_contract_validator.py --stage classification` checks entry only; implementation/release/exit checks belong at those stages. Resolve actual JSON execution refs and candidate fingerprint; prose PASS is insufficient.

### Stale Green cache/recovery/archive

Green schema-2 cache keys bind evidence content, candidate, argv/cwd, workspace and environment, but all on-disk caches are advisory hints only and never authorize skipping replay. Every workspace report is reread and actually replayed on every invocation, even with matching schema-2 keys. Only already-executed results within the same invocation may be reused. Legacy caches cannot grant acceptance. No new secret, signing key or identity authentication is introduced. Pass explicit candidate-root/state-dir/lane-id; XML alone is not command provenance. L3 needs baseline; L4 needs current base/recovery. Revalidate current bound evidence rather than touch timestamps.

Recovery schema-2 JSONL requires current lane_id/candidate_fingerprint and resolved execution refs. Each current ref explicitly declares matching lane_id, candidate_fingerprint, nonempty argv (`command`) and absolute cwd equal to the actual candidate root, integer exit_code=0 and substantive captured output (or a state-relative output_ref with its SHA256). Preflight every ref, then actually replay and compare output; self-asserted success and disk caches never suppress replay. Recompute candidate identity before and after execution. For lane reconciliation, blocked_ref must identify the immediately previous lane.blocked event for that lane, not historical blocked history; rejected writes must not advance sequence. Preserve old history separately, create a current revalidated ledger; never auto-bless legacy recovered prose. Archive receipts bind candidate/lane/evidence digests, not platform identity. Legacy archive can be listed but not authorize watchdog without explicit revalidation. Keep archive outside candidate; corrupt/mismatched scan remains unclean/nonzero.

### Template mismatch warnings

**Symptom:** `check_templates.py` reports missing fields.

**Fix:**
1. Check which skill has mismatches: `check_templates.py | grep MISMATCHED`
2. Look for backtick+colon patterns (`\`field\`:`) in the SKILL.md that got misdetected — change to `**field** —`
3. Re-run checker

---

## Gateway / Model Issues

### Gateway won't start

**Symptom:** `hermes gateway start` fails.

**Fix:**
```bash
# Check port
lsof -i :8787  # default gateway port

# Force restart
hermes gateway stop
hermes gateway start
```

### Model not found

**Symptom:** "Model 'xxx' not found" or 404 from API.

**Fix:**
```bash
# List available models
hermes --profile <name> chat -q "" --help

# Check valid models for your provider
curl -s https://api.deepseek.com/v1/models \
  -H "Authorization: Bearer $DEEPSEEK_API_KEY" | jq '.data[].id'
```

---

## Quick Recovery Commands

From pack root, `./scripts/run-pack-audit.sh` diagnoses the owning audit chain. `python3 scripts/sync-external-docs.py --check` is for explicitly controlled external docs. Do not delete/recreate a profile as generic recovery; read actual failure and get authority for destructive lifecycle operations. Hermes configuration/runtime troubleshooting follows current authoritative https://hermes-agent.nousresearch.com/docs and the `hermes-agent` skill, not old provider/version examples above.
