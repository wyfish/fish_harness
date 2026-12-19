// Packaged runtimes live under Resources/python (or Resources\\python on Windows).
import { spawn } from 'node:child_process'
import crypto from 'node:crypto'
import fs from 'node:fs'
import path from 'node:path'

export function pythonCandidates({ resourcesPath = '', env = process.env, platform = process.platform } = {}) {
  const candidates = []
  if (env.FISH_PYTHON) candidates.push(env.FISH_PYTHON)
  if (resourcesPath) {
    if (platform === 'win32') {
      candidates.push(path.join(resourcesPath, 'python', 'python.exe'))
      candidates.push(path.join(resourcesPath, 'python', 'Scripts', 'python.exe'))
    } else {
      candidates.push(path.join(resourcesPath, 'python', 'bin', 'python3'))
    }
  }
  if (platform === 'win32') {
    candidates.push('python', 'python3.11', 'python3')
  } else {
    candidates.push('python3.11', 'python3', '/opt/homebrew/bin/python3.11', '/usr/local/bin/python3')
  }
  return [...new Set(candidates)]
}

export function resolvePython(options = {}) {
  const env = options.env || process.env
  const platform = options.platform || process.platform
  if (env.FISH_PYTHON) return env.FISH_PYTHON
  for (const candidate of pythonCandidates({ resourcesPath: options.resourcesPath || '', env, platform })) {
    if (!candidate) continue
    if (path.isAbsolute(candidate)) {
      if (fs.existsSync(candidate)) return candidate
    } else {
      return candidate
    }
  }
  return platform === 'win32' ? 'python' : 'python3'
}

export function backendEnv({ baseEnv = process.env, repoRoot = '', resourcesPath = '', platform = process.platform } = {}) {
  const env = { ...baseEnv }
  const bundled = resourcesPath ? path.join(resourcesPath, 'backend', 'src') : ''
  const dev = repoRoot ? path.join(repoRoot, 'src') : ''
  if (bundled && fs.existsSync(bundled)) {
    env.PYTHONPATH = bundled
  } else if (dev && fs.existsSync(dev)) {
    env.PYTHONPATH = dev
  } else if (env.PYTHONPATH) {
    // keep caller-provided PYTHONPATH
  }
  if (!env.FISH_CONSOLE_TOKEN) {
    env.FISH_CONSOLE_TOKEN = crypto.randomBytes(32).toString('hex')
  }
  env.PYTHONDONTWRITEBYTECODE = '1'
  if (!env.FISH_HARNESS_HOME) {
    env.FISH_HARNESS_HOME = path.join(baseEnv.HOME || baseEnv.USERPROFILE || baseEnv.USERPROFILE || '.', '.fish_harness')
  }
  if (platform === 'win32') {
    env.PYTHONUTF8 = '1'
  }
  return env
}

export function backendArgs({ home, cwd, provider } = {}) {
  const args = ['-m', 'fish_harness.desktop_backend', '--home', home || '', '--cwd', cwd || process.cwd(), '--port', '0']
  if (provider) args.push('--provider', provider)
  return args
}

export function stopBackend(child, { platform = process.platform } = {}) {
  if (!child || child.exitCode !== null) return
  try {
    if (platform === 'win32' && child.pid) {
      spawn('taskkill', ['/pid', String(child.pid), '/T', '/F'], { windowsHide: true })
    } else {
      child.kill('SIGTERM')
    }
  } catch {
    try { child.kill() } catch { /* ignore */ }
  }
}

export function startBackend({
  appRoot,
  resourcesPath = '',
  repoRoot = '',
  home = '',
  cwd = process.cwd(),
  env = process.env,
  platform = process.platform,
  python = '',
  timeoutMs = 30000,
} = {}) {
  return new Promise((resolve, reject) => {
    const backendHome = home || env.FISH_HARNESS_HOME || path.join(env.HOME || env.USERPROFILE || '.', '.fish_harness')
    const beEnv = backendEnv({
      baseEnv: { ...env, FISH_HARNESS_HOME: backendHome },
      repoRoot,
      resourcesPath,
      platform,
    })
    const resolved = python || resolvePython({ resourcesPath, env: beEnv, platform })
    const child = spawn(resolved, backendArgs({ home: backendHome, cwd }), {
      cwd,
      env: beEnv,
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
    })
    let stdout = ''
    let stderr = ''
    let settled = false
    const timer = setTimeout(() => {
      if (settled) return
      settled = true
      stopBackend(child, { platform })
      reject(new Error(`backend did not report port in ${timeoutMs}ms: ${(stderr || stdout).slice(-400)}`))
    }, timeoutMs)
    const handleLine = (line) => {
      if (line.startsWith('FISH_CONSOLE_PORT=')) {
        const port = Number(line.slice('FISH_CONSOLE_PORT='.length).trim())
        if (!Number.isFinite(port) || port <= 0) return
        if (settled) return
        settled = true
        clearTimeout(timer)
        const token = beEnv.FISH_CONSOLE_TOKEN
        resolve({
          child,
          port,
          token,
          baseUrl: `http://127.0.0.1:${port}/api/v1`,
          home: backendHome,
          python: resolved,
          stop: () => stopBackend(child, { platform }),
        })
      }
    }
    const attach = (stream, isErr) => {
      let buffer = ''
      stream.on('data', (chunk) => {
        const text = String(chunk)
        if (isErr) stderr += text
        else stdout += text
        buffer += text
        const lines = buffer.split(/\r?\n/)
        buffer = lines.pop() || ''
        for (const line of lines) handleLine(line.trim())
      })
    }
    attach(child.stdout, false)
    attach(child.stderr, true)
    child.on('error', (error) => {
      if (settled) return
      settled = true
      clearTimeout(timer)
      reject(new Error(`failed to launch backend (${resolved}): ${error.message}`))
    })
    child.on('exit', (code, signal) => {
      if (settled) return
      settled = true
      clearTimeout(timer)
      reject(new Error(`backend exited before reporting port (code=${code}, signal=${signal}): ${(stderr || stdout).slice(-400)}`))
    })
  })
}
