import { describe, expect, it } from 'vitest'
import { isTerminalStatus, sideDeltaText, sideEventText, sideReplyText } from './sideChat'

describe('sideChat helpers', () => {
  it('accumulates assistant/reasoning deltas in order', () => {
    const result = sideEventText([
      { type: 'reasoning_delta', data: { text: '先看' } },
      { type: 'assistant_delta', data: { text: '你' } },
      { type: 'assistant_delta', data: { text: '好' } },
      { type: 'tool_result', data: {} },
    ])
    expect(result).toEqual({ text: '你好', reasoning: '先看' })
  })

  it('detects terminal statuses', () => {
    for (const status of ['completed', 'error', 'aborted', 'timeout']) {
      expect(isTerminalStatus(status)).toBe(true)
    }
    expect(isTerminalStatus('running')).toBe(false)
    expect(isTerminalStatus(undefined)).toBe(false)
  })

  it('prefers snapshot reply and falls back to streamed deltas', () => {
    expect(sideReplyText({ reply: 'final', events: [{ type: 'assistant_delta', data: { text: 'part' } }] })).toBe('final')
    expect(sideReplyText({ reply: '', events: [{ type: 'assistant_delta', data: { text: 'part' } }] })).toBe('part')
    expect(sideDeltaText({ events: [{ type: 'assistant_delta', data: { text: 'streamed' } }] })).toEqual({ text: 'streamed', reasoning: '' })
    expect(sideDeltaText({ events: [], reply: 'snapshot' })).toEqual({ text: 'snapshot', reasoning: '' })
  })
})
