export type Inline =
  | { type: 'text'; text: string }
  | { type: 'code'; text: string }
  | { type: 'strong'; children: Inline[] }
  | { type: 'em'; children: Inline[] }
  | { type: 'del'; children: Inline[] }
  | { type: 'link'; href: string; children: Inline[] }
  | { type: 'image'; src: string; alt: string }
  | { type: 'br' }

export type ListItem = { text: string; checked?: boolean }

export type Align = 'left' | 'center' | 'right' | ''

export type Block =
  | { type: 'heading'; level: number; text: string }
  | { type: 'paragraph'; text: string }
  | { type: 'code'; lang: string; code: string }
  | { type: 'list'; ordered: boolean; items: ListItem[] }
  | { type: 'blockquote'; blocks: Block[] }
  | { type: 'table'; headers: string[]; rows: string[][]; aligns: Align[] }
  | { type: 'hr' }

export function sanitizeUrl(raw: string): string {
  const value = String(raw || '').trim()
  if (!value) return ''
  if (/[\u0000-\u001f\u007f]/.test(value)) return ''
  if (/^https?:\/\//i.test(value) || /^mailto:/i.test(value)) return value
  return ''
}

function splitRow(line: string): string[] {
  let text = line.trim()
  if (text.startsWith('|')) text = text.slice(1)
  if (text.endsWith('|')) text = text.slice(0, -1)
  const cells: string[] = []
  let current = ''
  for (let i = 0; i < text.length; i += 1) {
    if (text[i] === '\\' && text[i + 1] === '|') { current += '|'; i += 1; continue }
    if (text[i] === '|') { cells.push(current.trim()); current = ''; continue }
    current += text[i]
  }
  cells.push(current.trim())
  return cells
}

function isTableSeparator(line: string): boolean {
  if (!line.includes('|') || !line.includes('-')) return false
  const cells = splitRow(line)
  return cells.length > 0 && cells.every((cell) => /^:?-{3,}:?$/.test(cell))
}

function tableAlign(cell: string): Align {
  const trimmed = cell.trim()
  if (trimmed.startsWith(':') && trimmed.endsWith(':')) return 'center'
  if (trimmed.endsWith(':')) return 'right'
  return 'left'
}

function isBlockStart(lines: string[], index: number): boolean {
  const line = lines[index]
  if (!line || !line.trim()) return true
  if (/^\s{0,3}(```|~~~)/.test(line)) return true
  if (/^\s{0,3}#{1,6}\s+/.test(line)) return true
  if (/^\s{0,3}([-*_])(\s*\1){2,}\s*$/.test(line)) return true
  if (/^\s{0,3}>\s?/.test(line)) return true
  if (/^\s{0,3}([-*+]|\d+[.)])\s+/.test(line)) return true
  if (line.includes('|') && index + 1 < lines.length && isTableSeparator(lines[index + 1])) return true
  return false
}

export function parseMarkdown(source: string): Block[] {
  const lines = String(source || '').replace(/\r\n?/g, '\n').split('\n')
  const blocks: Block[] = []
  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    if (!line.trim()) { i += 1; continue }

    const fence = line.match(/^\s{0,3}(```+|~~~+)\s*([^\s`]*)\s*$/)
    if (fence) {
      const marker = fence[1]
      const lang = fence[2] || ''
      const code: string[] = []
      i += 1
      while (i < lines.length && !lines[i].trim().startsWith(marker.slice(0, 3))) {
        code.push(lines[i]); i += 1
      }
      if (i < lines.length) i += 1
      blocks.push({ type: 'code', lang, code: code.join('\n') })
      continue
    }

    const heading = line.match(/^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/)
    if (heading) {
      blocks.push({ type: 'heading', level: heading[1].length, text: heading[2] })
      i += 1
      continue
    }

    if (/^\s{0,3}([-*_])(\s*\1){2,}\s*$/.test(line)) {
      blocks.push({ type: 'hr' }); i += 1; continue
    }

    if (/^\s{0,3}>\s?/.test(line)) {
      const inner: string[] = []
      while (i < lines.length) {
        const quote = lines[i].match(/^\s{0,3}>\s?(.*)$/)
        if (!quote) break
        inner.push(quote[1]); i += 1
      }
      blocks.push({ type: 'blockquote', blocks: parseMarkdown(inner.join('\n')) })
      continue
    }

    if (line.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const headers = splitRow(line)
      const aligns = splitRow(lines[i + 1]).map(tableAlign)
      const rows: string[][] = []
      i += 2
      while (i < lines.length && lines[i].trim() && lines[i].includes('|') && !/^\s{0,3}(```|~~~|>|#{1,6}\s)/.test(lines[i])) {
        const row = splitRow(lines[i])
        while (row.length < headers.length) row.push('')
        rows.push(row.slice(0, headers.length))
        i += 1
      }
      blocks.push({ type: 'table', headers, rows, aligns })
      continue
    }

    const listMatch = line.match(/^\s{0,3}([-*+]|\d+[.)])\s+(.*)$/)
    if (listMatch) {
      const ordered = /^\d/.test(listMatch[1])
      const items: ListItem[] = []
      while (i < lines.length) {
        const item = lines[i].match(/^\s{0,3}([-*+]|\d+[.)])\s+(.*)$/)
        if (!item) {
          if (lines[i].trim() && items.length && /^\s{2,}/.test(lines[i])) {
            items[items.length - 1].text += '\n' + lines[i].trim()
            i += 1
            continue
          }
          break
        }
        let text = item[2]
        let checked: boolean | undefined
        const task = text.match(/^\[([ xX])\]\s+(.*)$/)
        if (task) { checked = task[1].toLowerCase() === 'x'; text = task[2] }
        items.push(checked === undefined ? { text } : { text, checked })
        i += 1
      }
      blocks.push({ type: 'list', ordered, items })
      continue
    }

    const paragraph: string[] = [line]
    i += 1
    while (i < lines.length && lines[i].trim() && !isBlockStart(lines, i)) {
      paragraph.push(lines[i]); i += 1
    }
    blocks.push({ type: 'paragraph', text: paragraph.join('\n') })
  }
  return blocks
}

function pushText(nodes: Inline[], text: string) {
  if (!text) return
  const last = nodes[nodes.length - 1]
  if (last && last.type === 'text') last.text += text
  else nodes.push({ type: 'text', text })
}

export function parseInline(text: string): Inline[] {
  const source = String(text || '')
  const nodes: Inline[] = []
  let i = 0
  const n = source.length
  while (i < n) {
    const ch = source[i]

    if (ch === '\\' && i + 1 < n) { pushText(nodes, source[i + 1]); i += 2; continue }

    if (ch === '`') {
      let run = 0
      while (source[i + run] === '`') run += 1
      const closing = source.indexOf('`'.repeat(run), i + run)
      if (closing > -1) {
        let content = source.slice(i + run, closing)
        if (content.startsWith(' ') && content.endsWith(' ') && content.trim()) content = content.slice(1, -1)
        nodes.push({ type: 'code', text: content })
        i = closing + run
        continue
      }
    }

    if (ch === '!' && source.startsWith('![', i)) {
      const mid = source.indexOf('](', i + 2)
      if (mid > -1) {
        const end = source.indexOf(')', mid + 2)
        if (end > -1) {
          const alt = source.slice(i + 2, mid)
          const src = sanitizeUrl(source.slice(mid + 2, end))
          if (src) nodes.push({ type: 'image', src, alt })
          else pushText(nodes, alt || source.slice(i, end + 1))
          i = end + 1
          continue
        }
      }
    }

    if (ch === '[') {
      const mid = source.indexOf('](', i + 1)
      if (mid > -1) {
        const end = source.indexOf(')', mid + 2)
        if (end > -1) {
          const label = source.slice(i + 1, mid)
          const href = sanitizeUrl(source.slice(mid + 2, end))
          if (href) nodes.push({ type: 'link', href, children: parseInline(label) })
          else pushText(nodes, label || source.slice(i, end + 1))
          i = end + 1
          continue
        }
      }
    }

    if (ch === '<') {
      const auto = source.slice(i).match(/^<((?:https?:\/\/|mailto:)[^>\s]+)>/)
      if (auto) {
        nodes.push({ type: 'link', href: auto[1], children: [{ type: 'text', text: auto[1] }] })
        i += auto[0].length
        continue
      }
    }

    if (/^https?:\/\//i.test(source.slice(i, i + 8))) {
      const match = source.slice(i).match(/^https?:\/\/[^\s<>()]+/)
      if (match) {
        let url = match[0]
        let trailing = ''
        while (/[.,;:!?，。；：！？]$/.test(url)) { trailing = url.slice(-1) + trailing; url = url.slice(0, -1) }
        nodes.push({ type: 'link', href: url, children: [{ type: 'text', text: url }] })
        pushText(nodes, trailing)
        i += match[0].length
        continue
      }
    }

    if (source.startsWith('**', i) || source.startsWith('__', i)) {
      const delim = source.slice(i, i + 2)
      const end = source.indexOf(delim, i + 2)
      if (end > i + 2) {
        nodes.push({ type: 'strong', children: parseInline(source.slice(i + 2, end)) })
        i = end + 2
        continue
      }
    }

    if (source.startsWith('~~', i)) {
      const end = source.indexOf('~~', i + 2)
      if (end > i + 2) {
        nodes.push({ type: 'del', children: parseInline(source.slice(i + 2, end)) })
        i = end + 2
        continue
      }
    }

    if (ch === '*' || ch === '_') {
      const end = source.indexOf(ch, i + 1)
      if (end > i + 1 && !/\s/.test(source[i + 1])) {
        nodes.push({ type: 'em', children: parseInline(source.slice(i + 1, end)) })
        i = end + 1
        continue
      }
    }

    if (ch === '\n') { nodes.push({ type: 'br' }); i += 1; continue }

    let j = i + 1
    while (j < n) {
      const next = source[j]
      if ('\\`![]<*_~\n'.includes(next)) break
      if (next === 'h' && /^https?:\/\//i.test(source.slice(j, j + 8))) break
      j += 1
    }
    pushText(nodes, source.slice(i, j))
    i = j
  }
  return nodes
}
