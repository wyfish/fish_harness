# Track D Live Validation Recipe

Use when the pack needs practical validation beyond Track A/B/C: build a tiny end-to-end TODO app and prove the workflow can execute from spec to final verification.

## Goal

Create a minimal but complete app with:

- separated `backend/` and `frontend/`
- real HTTP between frontend and backend, no in-process mock
- GET/POST/PATCH/DELETE on one tiny resource
- one-page frontend that lists, creates, toggles/updates, and deletes
- explicit bad-input robustness check
- docs with exact local run commands
- final evidence matrix mapping every acceptance criterion to evidence

## Dependency-Light Reference Shape

Prefer a dependency-light implementation when the validation target is the workflow pack rather than a framework:

- Backend: Python stdlib `http.server.ThreadingHTTPServer`
- Frontend: static `index.html` + module `app.js` using `fetch`
- Backend tests: `python3 -m unittest` that starts the backend as a subprocess and calls it through HTTP
- E2E/frontend flow: Node script using built-in `fetch`; if browser automation is unavailable, a tiny DOM emulator is acceptable only if the test still proves frontend HTTP wiring, DOM updates, and backend separation

Do not install large dependencies just to validate the pack unless the project convention requires them.

## Workflow Steps

1. Create a validation project outside the skill pack, e.g. under a portable artifacts directory.
2. Write a short lean spec with AC1-AC6 from Track D.
3. Write a 3-task plan:
   - T1 backend API + backend tests
   - T2 frontend + E2E/frontend HTTP flow
   - T3 README + final evidence report
4. Write tests before implementation and capture RED:
   - backend test should fail before `backend/app.py` exists
   - E2E/frontend flow should fail before backend/frontend implementation exists
5. Implement the smallest app that passes.
6. Run GREEN checks and save output artifacts.
7. Run a manual smoke only where it adds evidence not already covered by tests (e.g. separate static frontend server returns page).
8. Write `reports/final-verification.md` mapping every AC to files and command outputs.
9. Re-run the canonical workflow-pack audit after updating any pack-maintainer reports.
10. Update Last Known Results only after both the live validation and pack audit pass.

## Commands

Capture backend test output including stderr; `unittest` writes its result to stderr, so plain `tee` may create an empty artifact:

```bash
python3 -m unittest tests/test_backend.py 2>&1 | tee reports/backend-test-output.txt
node tests/e2e_frontend_flow.mjs 2>&1 | tee reports/e2e-test-output.txt
```

Run pack audit after report updates:

```bash
cd /path/to/software-development
./scripts/run-pack-audit.sh
```

The runner owns structural/hardening, internal integrity, reference self-test/full check, template consistency, and pack pytest. Do not repeat those constituents in the same validation.

## Acceptance Evidence Minimum

The final report should include:

- spec path
- task plan path
- RED evidence summary
- GREEN command outputs
- backend/frontend separation evidence
- bad input evidence
- README/run-command evidence
- explicit dual-review verdict
- final verification verdict

## Pitfalls

1. **Only testing backend API and calling it E2E.** Track D requires frontend/backend separation and a frontend flow. Include a frontend test or browser-flow evidence.
2. **Letting the frontend use `localStorage` or mock arrays.** The frontend must call backend HTTP with `fetch` or equivalent. Tests should guard against mock/local-only storage.
3. **Losing unittest output because stderr was not captured.** Use `2>&1 | tee` for Python unittest evidence artifacts.
4. **Installing heavyweight browser tooling unnecessarily.** If Playwright/Cypress is not already present, a lightweight Node flow with a tiny DOM emulator can be enough for pack validation, but disclose this limitation and prove real HTTP.
5. **Updating the pack snapshot before re-running the audit.** Last Known Results must remain a verified snapshot, not an aspirational note.
