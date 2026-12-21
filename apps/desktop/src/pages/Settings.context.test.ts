import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
import { describe, expect, it } from 'vitest'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const settings = readFileSync(path.join(root, 'src/pages/Settings.tsx'), 'utf8')

describe('context management pane', () => {
  it('confirms before destructive inline restore', () => {
    const inlineIndex = settings.indexOf("mode === 'inline'")
    const confirmIndex = settings.indexOf('confirmDanger(', inlineIndex)
    const restoreIndex = settings.indexOf('api.restoreContext(', inlineIndex)
    expect(inlineIndex).toBeGreaterThanOrEqual(0)
    expect(confirmIndex).toBeGreaterThan(inlineIndex)
    expect(restoreIndex).toBeGreaterThan(confirmIndex)
    expect(settings).not.toContain('window.' + 'confirm(')
    expect(settings).not.toContain('window.' + 'prompt(')
  })

  it('renders metrics, timeline, checkpoints and a11y-labelled controls', () => {
    for (const needle of ['上下文指标', '压缩时间线', '检查点与恢复', 'htmlFor="context-session"',
                          'role="alert"', '分支恢复', '原地恢复']) {
      expect(settings).toContain(needle)
    }
  })
})
