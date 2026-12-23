import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { eventsToMessages, MessageBubble } from './Chat'
import { Badge, Card, Empty, PageHeader, Pre, Toggle } from './ui'

describe('MessageBubble component', () => {
  it('renders user text and hides reasoning unless enabled', () => {
    const message = { role: 'user' as const, text: '你好 fish', reasoning: '内部推理' }
    const hidden = renderToStaticMarkup(<MessageBubble message={message} showReasoning={false} />)
    expect(hidden).toContain('你好 fish')
    expect(hidden).not.toContain('思考过程')
    const shown = renderToStaticMarkup(<MessageBubble message={message} showReasoning={true} />)
    expect(shown).toContain('思考过程')
    expect(shown).toContain('内部推理')
  })

  it('renders assistant markdown safely and escapes raw HTML', () => {
    const html = renderToStaticMarkup(
      <MessageBubble message={{ role: 'assistant', text: '**加粗** <script>alert(1)</script>' }}
        showReasoning={false} />,
    )
    expect(html).toContain('<strong')
    expect(html).toContain('加粗')
    expect(html).not.toContain('<script>alert(1)</script>')
    expect(html).toContain('&lt;script&gt;')
  })

  it('labels tool bubbles with name and error state', () => {
    const html = renderToStaticMarkup(
      <MessageBubble message={{ role: 'tool', name: 'shell', text: 'exit 1', isError: true }}
        showReasoning={false} />,
    )
    expect(html).toContain('工具 shell')
    expect(html).toContain('错误')
    expect(html).toContain('工具错误')
  })
})

describe('eventsToMessages', () => {
  it('groups streaming deltas into final assistant and tool messages', () => {
    const rows = eventsToMessages([
      { type: 'user_message', data: { text: 'run tests' } },
      { type: 'reasoning_delta', data: { text: '先看测试' } },
      { type: 'assistant_delta', data: { text: 'partial ignored' } },
      { type: 'assistant_message', data: { text: 'done', reasoning: '先看测试', tool_calls: [{ id: 'c1' }] } },
      { type: 'tool_result', data: { name: 'shell', content: 'ok', is_error: false } },
      { type: 'compaction', data: { summary: 'compact summary' } },
      { type: 'error', data: { message: 'boom' } },
    ])
    expect(rows.map((row) => row.role)).toEqual(['user', 'assistant', 'tool', 'system', 'system'])
    expect(rows[1].text).toBe('done')
    expect(rows[1].reasoning).toBe('先看测试')
    expect(rows[1].toolCalls?.length).toBe(1)
    expect(rows[2].name).toBe('shell')
    expect(rows[3].text).toContain('上下文压缩')
    expect(rows[4].text).toContain('boom')
  })
})

describe('ui primitives component render', () => {
  it('renders card, header, badge, empty, pre and toggle markup', () => {
    const card = renderToStaticMarkup(
      <Card title="延迟测试" actions={<Badge tone="warn">注意</Badge>}>内容</Card>,
    )
    expect(card).toContain('延迟测试')
    expect(card).toContain('badge warn')
    const header = renderToStaticMarkup(<PageHeader title="设置" subtitle="管理与配置" />)
    expect(header).toContain('设置')
    expect(header).toContain('管理与配置')
    const empty = renderToStaticMarkup(<Empty>暂无数据</Empty>)
    expect(empty).toContain('暂无数据')
    const pre = renderToStaticMarkup(<Pre value={{ ok: true }} limit={200} />)
    expect(pre).toContain('<pre')
    expect(pre).toContain('ok')
    const toggle = renderToStaticMarkup(
      <Toggle checked={true} onChange={() => undefined} label="启用缓存" />,
    )
    expect(toggle).toContain('type="checkbox"')
    expect(toggle).toContain('checked')
    expect(toggle).toContain('启用缓存')
  })
})
