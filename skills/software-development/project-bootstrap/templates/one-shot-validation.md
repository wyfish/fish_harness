# One-Shot Validation Prompt

Copy this into Hermes for a 5-minute smoke test of the workflow pack:

```text
使用 software-development workflow pack，从 claw-inspired-operator 开始。
这是验证测试——请走 fast path。不要在 .hermes/state 外创建或修改任何文件。
任务：在 /tmp/hermes-smoke-test/ 下创建一个 hello.py 文件，
内容为 print("hello from software-development workflow pack")，
然后跑一次 python3 hello.py 确认输出正确。
完成后做 final-verification。
```

## What It Validates

| Check | What passes |
|-------|-------------|
| Routing | Router correctly classifies as fast |
| Execution | Lane loads, file is created correctly |
| Verification | final-verification gate runs |
| Evidence | Completion includes test output evidence |
| Resume | "继续上次" can find the task state |

## New Project Initialization

```bash
# 1. Create project with Hermes profile
~/ai_tools/create-hermes-project/create-hermes-project.sh my-project
cd my-project

# 2. Verify profile
./run-hermes.sh -c "hermes config show profile"

# 3. Run pack validation
./run-hermes.sh
# Then paste the one-shot validation prompt above
```

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `hermes config show` returns 401 | Check `.env` has API key: `cat ~/.hermes/profiles/<name>/.env` |
| Profile can't see software-development skills | Run: `skill_manage profile-sync` or load `profile-skill-sync` |
| Profile isolation blocks new skills | Re-run `create-hermes-project.sh` script (v3.1.0+ handles this) |