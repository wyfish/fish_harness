import { describe, expect, it } from 'vitest'
import { backendArgs, backendEnv, pythonCandidates, resolvePython } from '../electron/backend.mjs'

describe('electron backend helper', () => {
  it('builds the desktop_backend command line', () => {
    const args = backendArgs({ home: '/tmp/home', cwd: '/tmp/cwd' })
    expect(args.slice(0, 7)).toEqual(['-m', 'fish_harness.desktop_backend', '--home', '/tmp/home', '--cwd', '/tmp/cwd', '--port'])
    expect(args[7]).toBe('0')
  })

  it('uses platform-specific python candidates', () => {
    const win = pythonCandidates({ resourcesPath: 'R', env: {}, platform: 'win32' })
    expect(win.some((item) => item.includes('python.exe'))).toBe(true)
    const posix = pythonCandidates({ resourcesPath: 'R', env: {}, platform: 'linux' })
    expect(posix).toContain('python3')
    expect(posix.some((item) => item.endsWith('bin/python3'))).toBe(true)
  })

  it('generates token and isolates PYTHONPATH in backend env', () => {
    const env = backendEnv({
      baseEnv: { PATH: 'x', HOME: '/home/u' },
      repoRoot: '/nonexistent',
      resourcesPath: '/nonexistent',
      platform: 'linux',
    })
    expect(env.FISH_CONSOLE_TOKEN.length).toBeGreaterThanOrEqual(32)
    expect(env.PYTHONDONTWRITEBYTECODE).toBe('1')
    expect(env.FISH_HARNESS_HOME).toContain('.fish_harness')
  })

  it('resolves explicit FISH_PYTHON first', () => {
    expect(resolvePython({ env: { FISH_PYTHON: '/custom/python' }, platform: 'linux' })).toBe('/custom/python')
  })
})
