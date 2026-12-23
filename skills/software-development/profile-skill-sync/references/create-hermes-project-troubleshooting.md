# create-hermes-project.sh — Troubleshooting Reference

Diagnostic patterns observed in the wild. Update this file when new failure modes are discovered.

## Symptom: `ModuleNotFoundError: No module named 'yaml'`

**Appears as:** Script fails after printing `set project.*` lines with a Python traceback.

**Root cause:** macOS system Python (`/usr/bin/python3`) does not have PyYAML installed. The script uses inline `python3 -c "import yaml ..."` in `set_profile_ownership_metadata()` (providers sync, API key sync, model sync) and in generated `run-hermes.sh` (`list_models`, `validate_model`).

**Fix:** `pip3 install pyyaml`

## Symptom: `Error: unknown model` in `run-hermes.sh --model <name>`

**Appears as:** `run-hermes.sh --models` shows "No providers configured", and `--model deepseek-v4-pro` says unknown model.

**Root cause:** Global `config.yaml` has `providers: {}` (empty) but `model.provider: tencent-tokenhub` and `model.default: deepseek-v4-pro`. Hermes resolves the provider from the `model` section directly, but the generated `run-hermes.sh` only scans `cfg.providers`.

**Fix (in create-hermes-project.sh template):**
- `list_models()`: when providers is empty, check `model.default`/`model.provider` and display them as the available model.
- `validate_model()`: when providers is empty, add step 4 that checks if model_name matches `model.default` or `model.provider`.

Both functions now fall back to `cfg.get('model')` when `providers` is empty.

## Symptom: HTTP 401 `invalid api key` in project profile

**Appears as:** Hermes starts but API calls fail with `AuthenticationError [HTTP 401]` from tencent-tokenhub.

**Root cause:** The key sync in `set_profile_ownership_metadata()` only hardcodes `AZURE_OPENAI_API_KEY`, `KIMI_API_KEY`, `DEEPSEEK_API_KEY`. If the active provider's key_env is something else (e.g., `TOKENHUB_API_KEY`), it never gets copied to the profile `.env`.

**Fix (in create-hermes-project.sh):** Add `TOKENHUB_API_KEY` to the hardcoded fallback list in both the `try` and `except` branches of the key-sync Python snippet.

**Manual fix for existing profiles:** Copy the missing keys from global `.env`:
```bash
grep '^TOKENHUB_' ~/.hermes/.env >> ~/.hermes/profiles/<PROFILE_NAME>/.env
```

## General diagnostic approach

When `create-hermes-project.sh` fails:
1. Read the traceback to find which inline Python block failed.
2. Check which Python executable is used (`which python3`).
3. Verify required modules: `python3 -c "import yaml"`.
4. For 401 errors: diff profile `.env` against global `.env` for missing API keys.
5. For unknown-model errors: check global `config.yaml` `providers` block vs `model.provider`.