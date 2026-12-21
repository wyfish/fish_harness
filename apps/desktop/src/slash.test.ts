import { describe, expect, it } from 'vitest'
import { filterCommands, formatHelp, parseSlash, type CommandDef } from './slash'

const COMMANDS: CommandDef[] = [
  { name: '/help', aliases: [], args: '', description: '显示可用命令' },
  { name: '/new', aliases: ['/reset'], args: '', description: '新建对话' },
  { name: '/compact', aliases: [], args: '[聚焦指令]', description: '压缩上下文' },
  { name: '/title', aliases: [], args: '[标题]', description: '查看或设置会话标题' },
  { name: '/side', aliases: [], args: '', description: '打开侧栏对话' },
]

describe('slash commands', () => {
  it('parses a known command with argument', () => {
    const parsed = parseSlash('/compact focus on auth', COMMANDS)
    expect(parsed?.def.name).toBe('/compact')
    expect(parsed?.arg).toBe('focus on auth')
  })

  it('resolves aliases case-insensitively', () => {
    const parsed = parseSlash('  /RESET  ', COMMANDS)
    expect(parsed?.def.name).toBe('/new')
    expect(parsed?.arg).toBe('')
  })

  it('returns null for unknown or plain text', () => {
    expect(parseSlash('/nope x', COMMANDS)).toBeNull()
    expect(parseSlash('hello', COMMANDS)).toBeNull()
  })

  it('filters by prefix and stops once an argument starts', () => {
    expect(filterCommands(COMMANDS, '/co').map((item) => item.name)).toEqual(['/compact'])
    expect(filterCommands(COMMANDS, '/re').map((item) => item.name)).toEqual(['/new'])
    expect(filterCommands(COMMANDS, '/compact focus')).toEqual([])
    expect(filterCommands(COMMANDS, 'plain')).toEqual([])
  })

  it('formats help with aliases and arguments', () => {
    const text = formatHelp(COMMANDS)
    expect(text).toContain('/help')
    expect(text).toContain('/new / /reset')
    expect(text).toContain('/compact [聚焦指令]')
    expect(text).toContain('压缩上下文')
  })
})
