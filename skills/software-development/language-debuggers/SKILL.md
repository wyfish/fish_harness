---
name: language-debuggers
description: "Debug Python/Node/TypeScript interactively (pdb, inspect, CDP)."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [debugging, python, nodejs, pdb, debugpy, node-inspect, breakpoints]
    related_skills: [systematic-debugging]
---

# Language Debuggers

## Role

Interactive debugging guide for Python and Node.js/TypeScript. Use when `print()` / `console.log` isn't enough and you need breakpoints, step-through, or remote attach. Load `systematic-debugging` first — that establishes the investigation methodology; this skill provides the language-specific tools.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- A test fails and the traceback doesn't reveal why a variable has the wrong value
- You need to step through a function and watch state mutate
- A long-running process (server, daemon, worker) misbehaves and can't be restarted
- Post-mortem: an exception fired and you need to inspect locals at the crash site
- A subprocess / child process is the actual bug site

**Don't use for:** things `print()` / `console.log` solves in under a minute.

---

## Python: pdb + debugpy + remote-pdb

### Quick Reference: pdb

| Command | Action |
|---------|--------|
| `h` / `h cmd` | help |
| `n` | next line (step over) |
| `s` | step into |
| `r` | return from current function |
| `c` | continue |
| `b file:line` | set breakpoint |
| `b func` | break on function entry |
| `b file:line, cond` | conditional breakpoint |
| `tbreak file:line` | one-shot breakpoint |
| `l` / `ll` | list source |
| `w` | where (stack trace) |
| `u` / `d` | up/down stack |
| `p expr` / `pp expr` | print expression |
| `!stmt` | execute Python |
| `interact` | full REPL in current scope |
| `q` | quit |

### Recipe: Local Breakpoint

```python
def compute(x, y):
    result = some_helper(x)
    breakpoint()           # drops into pdb here
    return result + y
```

Run normally. You land at `breakpoint()` with full locals access.

**Don't commit `breakpoint()`.** Check before committing:
```bash
rg -n 'breakpoint\\(\\)' --type py
```

### Recipe: Debug a pytest Test

```bash
# Single test with pdb on failure
pytest tests/test_file.py::test_name --pdb

# From start of test
pytest tests/test_file.py::test_name --trace

# If using xdist, disable it (pdb doesn't work under xdist)
pytest tests/test_file.py::test_name --pdb -p no:xdist
```

### Recipe: Post-Mortem

```python
import pdb, sys
try:
    run_the_thing()
except Exception:
    pdb.post_mortem(sys.exc_info()[2])
```

Or wrap a script:
```bash
python -m pdb -c continue script.py
# On crash, pdb lands at the exception frame
```

### Recipe: Remote Debug with remote-pdb (simplest)

```bash
pip install remote-pdb
```

```python
from remote_pdb import set_trace
set_trace(host="127.0.0.1", port=4444)   # blocks until connection
```

Then in another terminal:
```bash
nc 127.0.0.1 4444
# You get a (Pdb) prompt exactly as if debugging locally
```

### Recipe: Remote Debug with debugpy (IDE attach)

For long-lived processes where you need IDE integration:

```bash
pip install debugpy
```

```python
import debugpy
debugpy.listen(("127.0.0.1", 5678))
debugpy.wait_for_client()      # blocks until client attaches
debugpy.breakpoint()           # optional: pause immediately
```

Attach from VS Code with `launch.json`:
```json
{
  "name": "Attach debugpy",
  "type": "debugpy",
  "request": "attach",
  "connect": { "host": "127.0.0.1", "port": 5678 }
}
```

### Python Pitfalls

1. **pdb under pytest-xdist silently hangs.** Always use `-p no:xdist` or `-n 0`.

2. **`PYTHONBREAKPOINT=0` disables all `breakpoint()` calls.** Check `echo $PYTHONBREAKPOINT` if breakpoints don't hit.

3. **`debugpy.listen` doesn't block unless you also call `wait_for_client()`.** Without it, execution races past your breakpoint.

4. **Threads:** pdb only debugs the current thread. Use `debugpy` for multi-threaded.

5. **asyncio:** `await` inside pdb requires Python 3.13+. On older versions, use `interact` mode.

---

## Node.js / TypeScript: node inspect + CDP

### Quick Reference: node inspect REPL

```bash
node inspect path/to/script.js
# or with tsx:
node --inspect-brk $(which tsx) path/to/script.ts
```

| Command | Action |
|---------|--------|
| `c` / `cont` | continue |
| `n` / `next` | step over |
| `s` / `step` | step into |
| `o` / `out` | step out |
| `sb('file.js', 42)` | set breakpoint |
| `sb('functionName')` | break on function |
| `bt` | backtrace |
| `list(5)` | show source |
| `repl` | REPL in current scope |
| `exec expr` | evaluate expression |
| `.exit` | quit |

### Recipe: Launch Paused

```bash
node --inspect-brk script.js
# In another terminal:
node inspect -p $(pgrep -f 'script.js')
```

### Recipe: Attach to Running Process

```bash
# Enable inspector on existing process
kill -SIGUSR1 <pid>
# Node prints: Debugger listening on ws://127.0.0.1:9229/<uuid>

# Attach
node inspect -p <pid>
```

### Recipe: Programmatic CDP (scripting)

```bash
npm i chrome-remote-interface
```

```javascript
const CDP = require('chrome-remote-interface');
(async () => {
  const client = await CDP({ port: 9229 });
  const { Debugger, Runtime } = await client;
  await Runtime.enable();
  await Debugger.enable();

  Debugger.paused(async ({ callFrames }) => {
    const top = callFrames[0];
    console.log(`Paused at ${top.url}:${top.location.lineNumber + 1}`);
    // Inspect locals via Runtime.getProperties
    await Debugger.resume();
  });

  await Debugger.setBreakpointByUrl({
    urlRegex: '.*app\\.js$', lineNumber: 42, columnNumber: 0
  });
  await Runtime.runIfWaitingForDebugger();
})();
```

### Recipe: Vitest/Jest Under Debugger

```bash
# Vitest (single file, no parallelism)
node --inspect-brk ./node_modules/vitest/vitest.mjs run --no-file-parallelism src/foo.test.tsx

# Jest
node --inspect-brk ./node_modules/.bin/jest --runInBand src/foo.test.js
```

### Node.js Pitfalls

1. **Wrong line numbers in TS source.** Breakpoints hit emitted JS. Either break in `dist/*.js` or use `--enable-source-maps` with a sourcemap-aware CDP client.

2. **`--inspect` vs `--inspect-brk`.** `--inspect` doesn't pause — your script races past breakpoints. Use `--inspect-brk` to set breakpoints before execution.

3. **Port collisions.** Default is 9229. Pass `--inspect=0` for a random port, then check `curl -s http://127.0.0.1:9229/json/list`.

4. **Child processes.** `--inspect` on a parent does NOT inspect children. Use `NODE_OPTIONS='--inspect'` to propagate.

5. **Source listing mismatch at pause.** You're seeing the emitted JS, not the `.ts`. See pitfall 1.

---

## Universal Debugging Rules

1. **Start with the simplest tool.** `breakpoint()` / `debugger;` before `remote-pdb` / `node inspect` before `debugpy` / CDP. Use the heavier tool only when the simple one is insufficient.

2. **One hypothesis at a time.** Don't set 5 breakpoints and try to understand everything at once. Form a hypothesis, set ONE targeted breakpoint, confirm or refute, then move on.

3. **Capture the evidence.** When you find the root cause, capture the exact state that proves it: variable values at the breakpoint, stack trace, or the expression that produces the wrong result. This goes into the debugging packet for `systematic-debugging`.

4. **Clean up before committing.** `rg -n 'breakpoint\\(\\)|debugger;|set_trace\\(|debugpy\\.listen' --type py --type js --type ts` should return nothing.

## Pitfalls

1. **Opening an interactive debugger without first narrowing the hypothesis.** Breakpoints are most useful after `systematic-debugging` identifies the suspected boundary. Start with one targeted breakpoint, not a broad step-through of the whole program.

2. **Leaving debugger hooks in committed code.** Before review or final verification, scan for `breakpoint()`, `debugger;`, `set_trace()`, `remote_pdb`, and `debugpy.listen`. Debug hooks in production code are security and reliability risks.

3. **Debugging under parallel test runners.** pdb and many Node inspectors behave poorly under xdist, Jest workers, or Vitest parallelism. Re-run the single failing test with parallelism disabled before assuming the debugger is broken.

4. **Binding remote debuggers to public interfaces.** Always bind debug ports to `127.0.0.1` unless a secure tunnel and explicit approval exist. Public debug ports are remote-code-execution surfaces.

## Do Not

- Commit `breakpoint()` or `debugger;` statements
- Debug with xdist/parallel test runners (they suppress breakpoint prompts)
- Expose the inspector port to `0.0.0.0` — always bind to `127.0.0.1`
- Use remote debugging for problems that a local breakpoint can solve in 30 seconds