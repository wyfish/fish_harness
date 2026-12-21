export type CommandDef = {
  name: string
  aliases: string[]
  args: string
  description: string
  surfaces?: string[]
  usage?: string
}

export type ParsedSlash = { def: CommandDef; arg: string }

export function parseSlash(raw: string, commands: CommandDef[]): ParsedSlash | null {
  const text = raw.trim()
  if (!text.startsWith('/')) return null
  const match = text.match(/^(\S+)(?:\s+([\s\S]*))?$/)
  if (!match) return null
  const token = match[1].toLowerCase()
  const def = commands.find((command) => command.name === token || (command.aliases || []).includes(token))
  if (!def) return null
  return { def, arg: (match[2] || '').trim() }
}

export function filterCommands(commands: CommandDef[], query: string): CommandDef[] {
  const text = query.trim().toLowerCase()
  if (!text.startsWith('/')) return []
  const token = text.split(/\s+/)[0]
  if (!token || text.includes(' ')) return []
  return commands.filter((command) => command.name.startsWith(token)
    || (command.aliases || []).some((alias) => alias.startsWith(token)))
}

export function formatHelp(commands: CommandDef[]): string {
  const rows = commands.map((command) => {
    const names = [command.name, ...(command.aliases || [])].join(' / ')
    return `${names}${command.args ? ' ' + command.args : ''}`
  })
  const width = Math.max(16, ...rows.map((row) => row.length))
  return ['可用命令：', ...commands.map((command, index) => `${rows[index].padEnd(width + 2)} ${command.description}`)].join('\n')
}
