import { describe, expect, it, vi } from 'vitest'
import { FishAPI, getDesktopConfig, parseSseFrame } from './api'

describe('FishAPI', () => {
  it('adds X-Fish-Token and parses JSON', async () => {
    const fetchMock: any = vi.fn(async () => new Response(JSON.stringify({ version: '0.2.0' }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    const api = new FishAPI('http://127.0.0.1:9999/api/v1', 'tok-123')
    const data = await api.overview()
    expect(data.version).toBe('0.2.0')
    expect(fetchMock).toHaveBeenCalledWith('http://127.0.0.1:9999/api/v1/overview', expect.objectContaining({
      headers: expect.objectContaining({ 'X-Fish-Token': 'tok-123' }),
    }))
  })

  it('throws backend error payloads', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ error: 'bad token' }), { status: 401 })))
    const api = new FishAPI('http://127.0.0.1:9999/api/v1', '')
    await expect(api.overview()).rejects.toThrow('bad token')
  })

  it('sends device token header for remote client calls', async () => {
    const fetchMock: any = vi.fn(async () => new Response(JSON.stringify({ device: { id: 'd1' } }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    const api = new FishAPI('http://127.0.0.1:9999/api/v1', 'srv-token')
    await api.remoteClientStatus('dev-token')
    const call = fetchMock.mock.calls[0]
    expect(call[0]).toContain('/remote/client/status')
    expect((call[1] as any).headers['X-Fish-Device-Token']).toBe('dev-token')
    expect((call[1] as any).headers['X-Fish-Token']).toBe('srv-token')
  })

  it('falls back to query parameters in browser mode', async () => {
    ;(globalThis as any).window = { location: { search: '?baseUrl=/api/v1&token=abc' }, localStorage: { getItem: () => null } }
    const cfg = await getDesktopConfig()
    expect(cfg.baseUrl).toBe('/api/v1')
    expect(cfg.token).toBe('abc')
    expect(cfg.platform).toBe('web')
  })

  it('parses SSE update/done frames for streamed runs', async () => {
    const encoder = new TextEncoder()
    const chunks = [
      'event: update\ndata: {"status":"running","events":[{"type":"assistant_delta","data":{"text":"hi"}}],"pending_approvals":[]}\n\n',
      'event: done\ndata: {"status":"completed","reply":"hi there","error":""}\n\n',
    ]
    const body = new ReadableStream({
      start(controller) {
        for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
        controller.close()
      },
    })
    const fetchMock: any = vi.fn(async () => new Response(body, { status: 200, headers: { 'Content-Type': 'text/event-stream' } }))
    vi.stubGlobal('fetch', fetchMock)
    const api = new FishAPI('http://127.0.0.1:9999/api/v1', 'tok-sse')
    const seen: any[] = []
    await api.streamRunEvents('job1', 0, (snapshot) => seen.push(snapshot))
    expect(fetchMock.mock.calls[0][0]).toContain('/runs/job1/stream?since=0')
    expect(seen.map((item) => item._sse_event)).toEqual(['update', 'done'])
    expect(seen[0].events[0].data.text).toBe('hi')
    expect(seen[1].reply).toBe('hi there')
  })

  it('parses SSE frames with id and reconnects from the last cursor', async () => {
    expect(parseSseFrame('event: update\nid: 7\ndata: {"status":"running"}')).toEqual({
      event: 'update', data: '{"status":"running"}', id: '7',
    })
    const encoder = new TextEncoder()
    let sent = false
    const firstBody = new ReadableStream({
      pull(controller) {
        if (!sent) {
          sent = true
          controller.enqueue(encoder.encode(
            'event: update\nid: 5\ndata: {"status":"running","events":[{"seq":5,"type":"assistant_delta","data":{"text":"he"}}]}\n\n',
          ))
          return
        }
        controller.error(new Error('connection dropped'))
      },
    })
    const secondBody = new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(
          'event: update\nid: 6\ndata: {"status":"running","events":[{"seq":6,"type":"assistant_delta","data":{"text":"llo"}}]}\n\n',
        ))
        controller.enqueue(encoder.encode(
          'event: done\nid: 6\ndata: {"status":"completed","reply":"hello","error":""}\n\n',
        ))
        controller.close()
      },
    })
    const fetchMock: any = vi.fn()
      .mockImplementationOnce(async () => new Response(firstBody, { status: 200 }))
      .mockImplementationOnce(async () => new Response(secondBody, { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    const api = new FishAPI('http://127.0.0.1:9999/api/v1', 'tok-resume')
    const seen: any[] = []
    await api.streamRunEvents('job2', 0, (snapshot) => seen.push(snapshot))
    expect(fetchMock.mock.calls[0][0]).toContain('/runs/job2/stream?since=0')
    expect(fetchMock.mock.calls[1][0]).toContain('/runs/job2/stream?since=5')
    const done = seen[seen.length - 1]
    expect(done._sse_event).toBe('done')
    const latestEvents = [...seen].reverse().find((item) => Array.isArray(item.events))
    expect(latestEvents.events.map((ev: any) => ev.seq)).toEqual([5, 6])
    expect(latestEvents.events.map((ev: any) => ev.data.text).join('')).toBe('hello')
    expect(seen[0]._sse_id).toBe('5')
  })

  it('posts context restore mode and payload', async () => {
    const fetchMock: any = vi.fn(async () => new Response(JSON.stringify({ mode: 'inline' }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    const api = new FishAPI('http://127.0.0.1:9999/api/v1', 'tok-ctx')
    await api.restoreContext('s1', '/tmp/cp.json', 'inline')
    const call = fetchMock.mock.calls[0]
    expect(call[0]).toContain('/context/restore')
    expect((call[1] as any).method).toBe('POST')
    expect(JSON.parse((call[1] as any).body)).toEqual({
      session_id: 's1', checkpoint: '/tmp/cp.json', mode: 'inline',
    })
  })
})
