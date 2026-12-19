import { describe, expect, it } from 'vitest'
import { parseInline, parseMarkdown, sanitizeUrl } from './markdown-core'

describe('markdown parser', () => {
  it('sanitizes unsafe urls', () => {
    expect(sanitizeUrl('https://example.com/a?b=1')).toBe('https://example.com/a?b=1')
    expect(sanitizeUrl('mailto:a@example.com')).toBe('mailto:a@example.com')
    expect(sanitizeUrl('javascript:alert(1)')).toBe('')
    expect(sanitizeUrl('data:text/html,<script>alert(1)</script>')).toBe('')
    expect(sanitizeUrl('  ')).toBe('')
  })

  it('parses headings, paragraphs and inline formatting', () => {
    const blocks = parseMarkdown('# Title\n\n**bold** and *italic* with `code` and ~~gone~~')
    expect(blocks[0]).toEqual({ type: 'heading', level: 1, text: 'Title' })
    expect(blocks[1].type).toBe('paragraph')
    const inline = parseInline('**bold** and *italic* with `code`')
    expect(inline.some((node) => node.type === 'strong')).toBe(true)
    expect(inline.some((node) => node.type === 'em')).toBe(true)
    expect(inline.some((node) => node.type === 'code' && node.text === 'code')).toBe(true)
    expect(parseInline('~~gone~~').some((node) => node.type === 'del')).toBe(true)
  })

  it('parses fenced code blocks with language', () => {
    const blocks = parseMarkdown('```python\nprint("hi")\n```\n')
    expect(blocks).toEqual([{ type: 'code', lang: 'python', code: 'print("hi")' }])
  })

  it('parses lists, tasks and blockquotes', () => {
    const blocks = parseMarkdown('- one\n- two\n\n1. first\n2. second\n\n- [x] done\n- [ ] todo\n\n> quoted **text**')
    expect(blocks[0]).toEqual({ type: 'list', ordered: false, items: [{ text: 'one' }, { text: 'two' }] })
    expect(blocks[1]).toEqual({ type: 'list', ordered: true, items: [{ text: 'first' }, { text: 'second' }] })
    expect(blocks[2].type).toBe('list')
    const taskList = blocks[2] as any
    expect(taskList.items[0]).toEqual({ text: 'done', checked: true })
    expect(taskList.items[1]).toEqual({ text: 'todo', checked: false })
    expect(blocks[3].type).toBe('blockquote')
  })

  it('parses GFM tables with alignments', () => {
    const blocks = parseMarkdown('| a | b |\n| --- | ---: |\n| 1 | 2 |')
    expect(blocks[0]).toEqual({
      type: 'table', headers: ['a', 'b'], rows: [['1', '2']], aligns: ['left', 'right'],
    })
  })

  it('keeps raw html as text and rejects unsafe links', () => {
    const blocks = parseMarkdown('<script>alert(1)</script>')
    expect(blocks[0]).toEqual({ type: 'paragraph', text: '<script>alert(1)</script>' })
    const unsafe = parseInline('[click](javascript:alert(1))')
    expect(unsafe.some((node) => node.type === 'link')).toBe(false)
    expect(unsafe.some((node) => node.type === 'text' && node.text.includes('click'))).toBe(true)
    const safe = parseInline('[docs](https://example.com)')
    const link = safe.find((node) => node.type === 'link')
    expect(link && link.type === 'link' ? link.href : '').toBe('https://example.com')
  })
})
