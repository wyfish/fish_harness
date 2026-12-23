import { useEffect, useMemo, useRef, useState } from 'react'
import type { DesktopConfig, FishAPI } from './api'
import RightPanel, { type RightTab } from './RightPanel'
import Markdown from './Markdown'
import { filterCommands, formatHelp, parseSlash, type CommandDef } from './slash'
import { Badge, Empty, PageHeader, Pre, confirmDanger, promptText, short, useLocalState, type Notify } from './ui'

type Message = {
  role: 'user' | 'assistant' | 'tool' | 'system'
  text: string
  reasoning?: string
  toolCalls?: any[]
  name?: string
  isError?: boolean
}

type Attachment = { kind: 'file' | 'image' | 'folder' | 'link'; label: string; value: string }
type ChatProps = {
  api: FishAPI
  config: DesktopConfig
  notify: Notify
  overview: any
  doctor: any
  workspaces: any[]
  sessions: any[]
  refreshAll: () => Promise<void>
  onOpenPage: (page: string) => void
  openSessionRequest: { id: string; nonce: number } | null
  newChatNonce?: number
  onSessionChange?: (id: string) => void
}

export function eventsToMessages(events: any[]): Message[] {
  const rows: Message[] = []
  for (const event of events || []) {
    const data = event.data || {}
    if (event.type === 'user_message') rows.push({ role: 'user', text: data.text || data.content || '' })
    else if (event.type === 'reasoning_delta') {
      const last = [...rows].reverse().find((item) => item.role === 'assistant')
      if (last) last.reasoning = (last.reasoning || '') + (data.text || '')
    } else if (event.type === 'assistant_message') {
      if (data.text || (data.tool_calls || []).length || data.reasoning) {
        rows.push({ role: 'assistant', text: data.text || '', reasoning: data.reasoning || '', toolCalls: data.tool_calls || [] })
      }
    } else if (event.type === 'tool_result') {
      rows.push({ role: 'tool', text: data.content || '', name: data.name, isError: Boolean(data.is_error) })
    } else if (event.type === 'compaction') {
      rows.push({ role: 'system', text: `[上下文压缩] ${data.summary || ''}` })
    } else if (event.type === 'error') {
      rows.push({ role: 'system', text: `运行失败：${data.message || data.error || ''}` })
    }
  }
  return rows
}

function composeText(text: string, attachments: Attachment[]) {
  const refs = attachments.map((item) => `@${item.kind}:${item.value}`)
  return [...refs, text].join('\n')
}

export function MessageBubble({ message, showReasoning }: { message: Message; showReasoning: boolean }) {
  const [openTools, setOpenTools] = useState(false)
  return (
    <div className={`bubble ${message.role}`}>
      <div className="bubble-role">
        {message.role === 'user' ? '你' : message.role === 'assistant' ? 'Fish' : message.role === 'tool' ? `工具 ${message.name || ''}` : '系统'}
        {message.isError && <Badge tone="danger">错误</Badge>}
      </div>
      {showReasoning && message.reasoning && (
        <details className="reasoning-block" open>
          <summary>思考过程</summary>
          <div className="reasoning-text">{message.reasoning}</div>
        </details>
      )}
      {message.text && (
        <div className="bubble-text">
          {message.role === 'assistant' ? <Markdown text={message.text} /> : message.text}
        </div>
      )}
      {message.toolCalls?.length ? (
        <div className="tool-calls">
          <button className="small secondary" onClick={() => setOpenTools(!openTools)}>{openTools ? '收起工具调用' : `查看工具调用 (${message.toolCalls.length})`}</button>
          {openTools && <pre className="tool-pre">{short(message.toolCalls, 4000)}</pre>}
        </div>
      ) : null}
      {message.isError && <div className="error small">工具错误</div>}
    </div>
  )
}

export default function Chat(props: ChatProps) {
  const { api, config, notify, overview, doctor, workspaces, sessions, refreshAll, onOpenPage, openSessionRequest, newChatNonce, onSessionChange } = props
  const [sessionId, setSessionId] = useState<string>(() => localStorage.getItem('fish.currentSession') || '')
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [model, setModel] = useState('')
  const [provider, setProvider] = useState('')
  const [reasoningEffort, setReasoningEffort] = useState('')
  const [agent, setAgent] = useState('')
  const [workspace, setWorkspace] = useState('')
  const [mode, setMode] = useState('standard')
  const [modelsInfo, setModelsInfo] = useState<any>(null)
  const [agents, setAgents] = useState<any[]>([])
  const [commands, setCommands] = useState<CommandDef[]>([])
  const [reasoningLevels, setReasoningLevels] = useState<string[]>([])
  const [schema, setSchema] = useState<any>(null)
  const [attachments, setAttachments] = useState<Attachment[]>([])
  const [showPlus, setShowPlus] = useState(false)
  const [busy, setBusy] = useState(false)
  const [runId, setRunId] = useState('')
  const [pending, setPending] = useState<any[]>([])
  const [liveText, setLiveText] = useState('')
  const [liveReasoning, setLiveReasoning] = useState('')
  const [liveTools, setLiveTools] = useState<any[]>([])
  const [sessionQuery, setSessionQuery] = useState('')
  const [error, setError] = useState('')
  const [rightVisible, setRightVisible] = useState(false)
  const [rightTab, setRightTab] = useLocalState<RightTab>('fish.rightTab', 'overview')
  const [rightFullscreen, setRightFullscreen] = useState(false)
  const [rightWidth, setRightWidth] = useLocalState<number>('fish.rightWidth', 430)
  const pollRef = useRef<number | null>(null)
  const streamAbortRef = useRef<AbortController | null>(null)
  const activeRunAbortRef = useRef<AbortController | null>(null)
  const stopRef = useRef(false)
  const inputHistoryRef = useRef<string[]>([])

  const showReasoning = Boolean(schema?.values?.show_reasoning ?? schema?.effective?.show_reasoning ?? false)

  const load = async () => {
    try {
      const [m, a, sc] = await Promise.all([api.models(), api.agents(), api.configSchema()])
      setModelsInfo(m)
      setAgents(a || [])
      setSchema(sc)
      if (!model && m?.model) setModel(m.model)
      if (!provider && m?.provider) setProvider(String(m.provider).replace(/^custom:/, ''))
    } catch (err: any) { setError(err.message) }
  }
  useEffect(() => { void load() }, [])
  useEffect(() => {
    api.commands().then((res) => { setCommands(res?.commands || []); setReasoningLevels(res?.reasoning_levels || []) }).catch(() => {})
  }, [])

  useEffect(() => {
    if (!openSessionRequest) return
    setSessionId(openSessionRequest.id)
  }, [openSessionRequest?.nonce])

  useEffect(() => { onSessionChange?.(sessionId) }, [sessionId])

  useEffect(() => {
    if (!newChatNonce) return
    stopPolling()
    setSessionId('')
    setMessages([])
    setError('')
    setLiveText(''); setLiveReasoning(''); setLiveTools([])
    localStorage.removeItem('fish.currentSession')
  }, [newChatNonce])

  const clearStaleSession = (message: string) => {
    if (!message.includes('unknown session')) return false
    localStorage.removeItem('fish.currentSession')
    setSessionId('')
    setMessages([])
    setError('')
    notify('会话不存在或已删除，已返回新对话')
    void refreshAll()
    return true
  }

  useEffect(() => {
    if (!sessionId) { setMessages([]); return }
    stopRef.current = false
    activeRunAbortRef.current?.abort()
    const activeController = new AbortController()
    activeRunAbortRef.current = activeController
    let cancelled = false
    localStorage.setItem('fish.currentSession', sessionId)
    api.sessionDetail(sessionId).then((detail) => {
      if (cancelled) return
      setMessages(eventsToMessages(detail.events || []))
      const row = detail.session || {}
      if (row.workspace_id) setWorkspace((prev) => prev || row.workspace_id)
      if (row.model) setModel(row.model)
      if (row.provider) setProvider(String(row.provider).replace(/^custom:/, ''))
      if (row.agent) setAgent(row.agent)
      if (row.reasoning_effort !== undefined) setReasoningEffort(row.reasoning_effort || '')
    }).catch((err: any) => {
      if (cancelled) return
      const message = String(err?.message || err || '')
      if (!clearStaleSession(message)) setError(message)
    })
    api.activeRun(sessionId, activeController.signal).then((res: any) => {
      if (cancelled || activeController.signal.aborted) return
      const job = res?.job
      if (job && job.job_id && job.status === 'running') {
        setBusy(true)
        setRunId(job.job_id)
        void applySnapshot(job, sessionId)
        void startStream(job.job_id, sessionId)
      }
    }).catch(() => { /* no active run */ })
    return () => {
      cancelled = true
      activeController.abort()
    }
  }, [sessionId])

  useEffect(() => () => {
    stopRef.current = true
    streamAbortRef.current?.abort()
    activeRunAbortRef.current?.abort()
    if (pollRef.current) window.clearInterval(pollRef.current)
  }, [])

  const activeSessions = useMemo(() => {
    const needle = sessionQuery.trim().toLowerCase()
    return sessions.filter((row) => !row.archived && (!needle || String(row.title || '').toLowerCase().includes(needle)))
      .slice().sort((a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned)) || String(b.updated_at || '').localeCompare(String(a.updated_at || '')))
  }, [sessions, sessionQuery])

  const grouped = useMemo(() => {
    const map = new Map<string, { label: string; rows: any[] }>()
    for (const row of activeSessions) {
      const ws = workspaces.find((item) => item.id === row.workspace_id)
      const key = ws ? ws.id : 'ungrouped'
      const label = ws ? ws.name : '当前目录'
      if (!map.has(key)) map.set(key, { label, rows: [] })
      map.get(key)!.rows.push(row)
    }
    return Array.from(map.entries())
  }, [activeSessions, workspaces])

  const stopPolling = () => {
    if (pollRef.current) { window.clearInterval(pollRef.current); pollRef.current = null }
    stopRef.current = true
  }

  const reloadDetail = async (sid: string) => {
    try {
      const detail = await api.sessionDetail(sid)
      setMessages(eventsToMessages(detail.events || []))
      await refreshAll()
    } catch (err: any) { setError(err.message) }
  }

  const finishRun = async (sid: string, status: string, errorText = '') => {
    stopRef.current = true
    streamAbortRef.current?.abort(); streamAbortRef.current = null
    if (pollRef.current) { window.clearInterval(pollRef.current); pollRef.current = null }
    setBusy(false)
    setRunId('')
    setPending([])
    setLiveText('')
    setLiveReasoning('')
    setLiveTools([])
    if (status === 'error' && errorText) setError(errorText)
    await reloadDetail(sid)
  }

  const applySnapshot = async (snap: any, sid: string) => {
    if (stopRef.current && !['completed', 'error', 'aborted', 'timeout'].includes(snap.status)) return
    const events = snap.events || []
    let text = ''
    let reasoning = ''
    const tools: any[] = []
    for (const event of events) {
      if (event.type === 'assistant_delta') text += event.data?.text || ''
      if (event.type === 'reasoning_delta') reasoning += event.data?.text || ''
      if (event.type === 'tool_result') tools.push(event.data || {})
    }
    setLiveText(text || snap.reply || '')
    setLiveReasoning(reasoning)
    setLiveTools(tools)
    setPending(snap.pending_approvals || [])
    if (['completed', 'error', 'aborted', 'timeout'].includes(snap.status)) {
      await finishRun(sid, snap.status, snap.error || '')
      return true
    }
    return false
  }

  const startStream = async (jobId: string, sid: string) => {
    stopPolling()
    stopRef.current = false
    streamAbortRef.current?.abort()
    const controller = new AbortController()
    streamAbortRef.current = controller
    let finished = false
    try {
      await api.streamRunEvents(jobId, 0, (snap) => {
        if (stopRef.current) return
        if (['completed', 'error', 'aborted', 'timeout'].includes(snap.status) && !finished) {
          finished = true
          void finishRun(sid, snap.status, snap.error || '')
          controller.abort()
          return
        }
        void applySnapshot(snap, sid)
      }, controller.signal)
      if (!finished && !stopRef.current) {
        const snap = await api.runStatus(jobId, 0)
        const ended = await applySnapshot(snap, sid)
        if (!ended) poll(jobId, sid)
      }
    } catch {
      if (controller.signal.aborted || stopRef.current) return
      poll(jobId, sid)
    }
  }

  const poll = (jobId: string, sid: string) => {
    stopPolling()
    stopRef.current = false
    let lastStatus = ''
    pollRef.current = window.setInterval(async () => {
      if (stopRef.current) return
      try {
        const snap = await api.runStatus(jobId, 0)
        const events = snap.events || []
        let text = ''
        let reasoning = ''
        const tools: any[] = []
        for (const event of events) {
          if (event.type === 'assistant_delta') text += event.data?.text || ''
          if (event.type === 'reasoning_delta') reasoning += event.data?.text || ''
          if (event.type === 'tool_result') tools.push(event.data || {})
        }
        setLiveText(text || snap.reply || '')
        setLiveReasoning(reasoning)
        setLiveTools(tools)
        setPending(snap.pending_approvals || [])
        lastStatus = snap.status
        if (['completed', 'error', 'aborted', 'timeout'].includes(snap.status)) {
          stopPolling()
          setBusy(false)
          setRunId('')
          setPending([])
          setLiveText('')
          setLiveReasoning('')
          setLiveTools([])
          if (snap.status === 'error') setError(snap.error || '运行失败')
          await reloadDetail(sid)
        }
      } catch (err: any) {
        stopPolling(); setBusy(false); setRunId(''); setPending([]); setError(err.message)
      }
    }, 300)
  }

  const newChat = () => {
    stopPolling()
    streamAbortRef.current?.abort()
    setSessionId('')
    setMessages([])
    setError('')
    setLiveText(''); setLiveReasoning(''); setLiveTools([])
    localStorage.removeItem('fish.currentSession')
  }

  const pushSystem = (text: string) => setMessages((prev) => [...prev, { role: 'system', text }])

  const runCommand = async (def: CommandDef, arg: string) => {
    const name = def.name
    if (name === '/help') { pushSystem(formatHelp(commands)); return }
    if (name === '/new') { newChat(); return }
    if (name === '/side') { setRightVisible(true); setRightTab('side'); return }
    if (name === '/compact') {
      if (!sessionId) { notify('当前没有会话可压缩'); return }
      try {
        const res = await api.compactSession(sessionId, arg)
        const line = res.ok === false
          ? `压缩未执行：${res.reason || res.message || '未知原因'}`
          : `已压缩：${res.tokens_before ?? '?'} → ${res.tokens_after ?? '?'} tokens`
        notify(line); pushSystem(line)
        await reloadDetail(sessionId)
      } catch (err: any) { setError(err.message) }
      return
    }
    if (name === '/title') {
      if (!sessionId) { notify('当前没有会话'); return }
      if (!arg) {
        const row = sessions.find((item) => item.id === sessionId)
        pushSystem(`title: ${row?.title || ''}`)
        return
      }
      try {
        await api.renameSession(sessionId, arg)
        notify(`标题已设为：${arg}`); pushSystem(`title -> ${arg}`)
        await refreshAll()
      } catch (err: any) { setError(err.message) }
      return
    }
    if (name === '/fork') {
      if (!sessionId) { notify('当前没有会话'); return }
      try {
        const child = await api.forkSession(sessionId)
        notify('已分叉会话')
        await refreshAll()
        setSessionId(child.id)
      } catch (err: any) { setError(err.message) }
      return
    }
    if (name === '/skills') {
      try {
        const entries = await api.skills(arg)
        const rows = (entries || []).slice(0, 30).map((entry: any) => `${entry.name}: ${entry.description || ''}`)
        const total = (entries || []).length
        pushSystem(rows.length ? [`技能 (${total})：`, ...rows, ...(total > rows.length ? [`… 其余 ${total - rows.length} 个`] : [])].join('\n') : '没有匹配的技能')
      } catch (err: any) { setError(err.message) }
      return
    }
    if (name === '/model') {
      if (!arg) { pushSystem(`model: ${model || '默认'} (provider: ${provider || '默认'})`); return }
      setModel(arg)
      try {
        if (sessionId) await api.updateSessionSettings(sessionId, { model: arg })
        pushSystem(`model -> ${arg}`)
        notify(`模型：${arg}`)
      } catch (err: any) { setError(err.message) }
      return
    }
    if (name === '/reasoning') {
      const allowed = reasoningLevels.length ? reasoningLevels : ['default', 'none', 'minimal', 'low', 'medium', 'high', 'xhigh']
      if (!arg) { pushSystem(`reasoning: ${reasoningEffort || 'default'}`); return }
      const level = arg.toLowerCase()
      if (!allowed.includes(level)) { notify(`无效推理强度：${arg}（可用：${allowed.join('|')}）`); return }
      const value = level === 'default' ? '' : level
      setReasoningEffort(value)
      try {
        if (sessionId) await api.updateSessionSettings(sessionId, { reasoning_effort: value })
        pushSystem(`reasoning -> ${level}`)
      } catch (err: any) { setError(err.message) }
      return
    }
    if (name === '/status') {
      const row = sessions.find((item) => item.id === sessionId)
      const messageCount = row?.message_count ?? messages.filter((item) => item.role === 'user' || item.role === 'assistant').length
      pushSystem([
        `session: ${sessionId || '—'}`,
        `title: ${row?.title || '—'}`,
        `model: ${model || '默认'}  provider: ${provider || '默认'}`,
        `reasoning: ${reasoningEffort || 'default'}`,
        `agent: ${agent || '默认'}  工作区: ${workspace || '当前目录'}`,
        `messages: ${messageCount}`,
      ].join('\n'))
      return
    }
    if (name === '/usage') {
      if (!sessionId) { notify('当前没有会话'); return }
      try {
        const report = await api.contextReport(sessionId)
        const usage = report.usage || {}
        const lines = [
          `context: ${report.total_tokens ?? '?'} / ${report.context_window ?? '?'} tokens (ratio ${report.ratio ?? '?'})`,
          `history: ${report.history_messages ?? '?'} msgs / ${report.history_tokens ?? '?'} tokens`,
          ...(usage.total_tokens != null ? [`provider usage: ${usage.total_tokens} tokens`] : []),
          ...(report.last_compaction ? [`last compaction: ${report.last_compaction.tokens_before} -> ${report.last_compaction.tokens_after}`] : []),
        ]
        pushSystem(lines.join('\n'))
      } catch (err: any) { setError(err.message) }
      return
    }
    if (name === '/export') {
      if (!sessionId) { notify('当前没有会话'); return }
      try {
        const payload = await api.exportSession(sessionId)
        const blob = new Blob([payload.markdown || ''], { type: 'text/markdown;charset=utf-8' })
        const link = document.createElement('a')
        link.href = URL.createObjectURL(blob); link.download = payload.filename || `${sessionId}.md`; link.click()
        URL.revokeObjectURL(link.href)
        notify('已导出会话'); pushSystem(`exported ${payload.filename || `${sessionId}.md`}`)
      } catch (err: any) { setError(err.message) }
      return
    }
    notify(`未知命令：${def.name}`)
  }

  const send = async () => {
    const raw = input.trim()
    if (!raw && !attachments.length) return
    // /cancel semantics are shared with the CLI; handled locally so they work
    // without being in the slash-command registry.
    if (raw && /^\/(cancel|interrupt|stop)$/i.test(raw)) {
      setInput('')
      if (busy) await stop()
      else notify('当前没有正在生成的回复')
      return
    }
    if (busy) {
      // Running turn: typed input is queued as steering (never silently dropped).
      if (!runId) { notify('当前没有正在运行的回合'); return }
      const outgoingBusy = composeText(raw, attachments)
      setInput(''); setAttachments([]); setShowPlus(false)
      try {
        await api.steerRun(runId, outgoingBusy)
        setMessages((prev) => [...prev, { role: 'user', text: outgoingBusy }])
        notify('已排队，将在下一步生效')
      } catch (err: any) { setError(err.message) }
      return
    }
    if (raw.startsWith('/') && !attachments.length) {
      let defs = commands
      if (!defs.length) {
        try {
          const res = await api.commands()
          defs = res?.commands || []
          setCommands(defs)
          setReasoningLevels(res?.reasoning_levels || [])
        } catch { /* fall through to plain message */ }
      }
      const parsed = parseSlash(raw, defs)
      if (parsed) { setInput(''); await runCommand(parsed.def, parsed.arg); return }
    }
    const outgoing = composeText(raw, attachments)
    if (raw) {
      inputHistoryRef.current = [...inputHistoryRef.current.slice(-99), raw]
    }
    setInput('')
    setAttachments([])
    setShowPlus(false)
    setError('')
    setLiveText(''); setLiveReasoning(''); setLiveTools([])
    try {
      let sid = sessionId
      if (!sid) {
        const ws = workspaces.find((item) => item.slug === workspace || item.id === workspace)
        const row = await api.createSession({
          title: raw ? raw.slice(0, 40) : '新对话',
          ...(ws ? { workspace_id: ws.id } : {}),
          ...(model ? { model } : {}),
          ...(provider ? { provider } : {}),
        })
        sid = row.id
        setSessionId(sid)
        await refreshAll()
      }
      setMessages((prev) => [...prev, { role: 'user', text: outgoing }])
      setBusy(true)
      const handle = await api.startSessionChatStream(sid, outgoing, {
        model: model || undefined,
        provider: provider || undefined,
        reasoning_effort: reasoningEffort || undefined,
        agent: agent || undefined,
      })
      setRunId(handle.job_id)
      void startStream(handle.job_id, sid)
    } catch (err: any) {
      setBusy(false); setError(err.message)
    }
  }

  const steer = async () => {
    const raw = input.trim()
    if (!runId || !raw) return
    try {
      const outgoing = composeText(raw, attachments)
      await api.steerRun(runId, outgoing)
      setInput(''); setAttachments([]); setShowPlus(false)
      setMessages((prev) => [...prev, { role: 'user', text: outgoing }])
      notify('已排队，将在下一步生效')
    } catch (err: any) { setError(err.message) }
  }

  const stop = async () => {
    if (!runId) return
    try { await api.interruptRun(runId); notify('正在停止生成…') } catch (err: any) { setError(err.message) }
  }

  const decide = async (requestId: string, allow: boolean) => {
    if (!runId) return
    try {
      await api.runApproval(runId, requestId, allow)
      setPending((prev) => prev.filter((item) => item.request_id !== requestId))
      notify(allow ? '已允许工具调用' : '已拒绝工具调用')
    } catch (err: any) { setError(err.message) }
  }

  const sessionAction = async (fn: () => Promise<any>, ok: string) => {
    try { await fn(); notify(ok); await refreshAll() } catch (err: any) { notify(`失败：${err.message}`) }
  }

  const pickFiles = async (imagesOnly = false) => {
    setShowPlus(false)
    if (window.fishDesktop?.selectFiles) {
      const paths = await window.fishDesktop.selectFiles({
        title: imagesOnly ? '选择照片' : '选择文件和照片',
        multiple: true,
        ...(imagesOnly ? { filters: [{ name: '图片', extensions: ['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'heic'] }] } : {}),
      })
      if (paths?.length) {
        setAttachments((prev) => [...prev, ...paths.map((value) => ({ kind: (imagesOnly ? 'image' : 'file') as Attachment['kind'], label: value.split('/').pop() || value, value }))])
      }
      return
    }
    const value = await promptText({ title: imagesOnly ? '添加照片' : '添加文件', label: imagesOnly ? '照片路径' : '文件路径（可用逗号分隔多个）', required: true, confirmLabel: '添加' })
    if (!value?.trim()) return
    setAttachments((prev) => [...prev, ...value.split(',').map((item) => item.trim()).filter(Boolean).map((item) => ({ kind: (imagesOnly ? 'image' : 'file') as Attachment['kind'], label: item.split('/').pop() || item, value: item }))])
  }

  const pickFolder = async () => {
    setShowPlus(false)
    const path = window.fishDesktop?.selectDirectory
      ? await window.fishDesktop.selectDirectory({ title: '选择文件夹' })
      : await promptText({ title: '添加文件夹', label: '文件夹路径', required: true, confirmLabel: '添加' })
    if (path) setAttachments((prev) => [...prev, { kind: 'folder', label: path.split('/').pop() || path, value: path }])
  }

  const attachLink = async () => {
    setShowPlus(false)
    const url = await promptText({ title: '添加链接', label: '链接地址（http/https）', placeholder: 'https://…', required: true, confirmLabel: '添加' })
    if (!url) return
    if (!/^https?:\/\//i.test(url.trim())) { notify('链接必须以 http:// 或 https:// 开头'); return }
    setAttachments((prev) => [...prev, { kind: 'link', label: url.trim(), value: url.trim() }])
  }

  const modelOptions: any[] = modelsInfo?.models_by_provider?.[provider] || []
  const slashMatches = useMemo(() => {
    if (attachments.length) return []
    if (!/^\/\S*$/.test(input.trim())) return []
    return filterCommands(commands, input)
  }, [input, commands, attachments])
  const providerNames: string[] = Array.from(new Set([
    ...(modelsInfo?.providers || []).map((item: any) => String(item).replace(/^custom:/, '')),
    ...Object.keys(modelsInfo?.models_by_provider || {}).map((item: string) => item.replace(/^custom:/, '')),
    ...(provider ? [provider] : []),
  ])) as string[]
  const workspaceValue = workspace || workspaces.find((item) => item.id === (activeSessions.find((row) => row.id === sessionId)?.workspace_id))?.slug || ''

  return (
    <div className="chat-page page">
      <PageHeader title="对话" subtitle="流式输出、工具调用、审批与侧栏协作" actions={
        <>
          <button className="secondary" onClick={() => void refreshAll()}>刷新</button>
          {sessionId && <button className="secondary" onClick={() => api.compactSession(sessionId).then((res) => { notify(`已压缩：${res.tokens_before ?? '?'} → ${res.tokens_after ?? '?'} tokens`); return reloadDetail(sessionId) }).catch((err: any) => setError(err.message))}>压缩上下文</button>}
          {runId && <button className="danger" onClick={stop}>停止</button>}
          <button className="secondary" onClick={() => setRightVisible(!rightVisible)}>{rightVisible ? '隐藏右侧栏' : '显示右侧栏'}</button>
        </>
      } />
      {error && <div className="error">{error}</div>}
      <div className={`chat-layout ${rightVisible ? 'with-right' : ''}`}>
        <aside className="chat-sessions">
          <div className="row gap">
            <input aria-label="搜索会话" placeholder="搜索会话…" value={sessionQuery} onChange={(e) => setSessionQuery(e.target.value)} />
            <button className="small" onClick={newChat} title="新建对话">＋</button>
          </div>
          <div className="session-groups">
            {grouped.map(([key, group]) => (
              <div key={key} className="session-group">
                <div className="session-group-title"><span>{group.label}</span><span>{group.rows.length}</span></div>
                {group.rows.map((row: any) => (
                  <SessionRow key={row.id} row={row} active={row.id === sessionId}
                    workspaces={workspaces} api={api}
                    onSelect={() => { setSessionId(row.id); setWorkspace(row.workspace_id || '') }}
                    onAction={sessionAction}
                    onDeleted={() => { if (row.id === sessionId) { setSessionId(''); setWorkspace(''); localStorage.removeItem('fish.currentSession') } }} />
                ))}
              </div>
            ))}
            {!grouped.length && <Empty>暂无会话</Empty>}
          </div>
        </aside>
        <section className="chat-main">
          <div className="messages" role="log" aria-live="polite" aria-relevant="additions text" aria-label="对话消息">
            {messages.map((message, index) => <MessageBubble key={index} message={message} showReasoning={showReasoning} />)}
            {(liveText || liveReasoning || liveTools.length > 0) && (
              <MessageBubble message={{ role: 'assistant', text: liveText, reasoning: liveReasoning, toolCalls: liveTools }} showReasoning={showReasoning} />
            )}
            {busy && !liveText && !liveReasoning && <div className="muted" role="status" aria-live="polite">正在生成…</div>}
            {!messages.length && !busy && (
              <div className="chat-empty">
                <div className="chat-empty-icon"><FishMark /></div>
                <strong>Fish Harness</strong>
                <span className="muted">开始新的对话，或从左侧选择工作区</span>
              </div>
            )}
          </div>
          {pending.length > 0 && (
            <div className="approval-box" role="alert" aria-live="assertive" aria-label="审批请求">
              <strong>需要审批</strong>
              {pending.map((item: any) => (
                <div className="approval-row" key={item.request_id}>
                  <div><code>{item.tool}</code> {short(item.arguments, 400)}<div className="muted">{item.reason}</div></div>
                  <div className="row gap">
                    <button className="small" onClick={() => decide(item.request_id, true)}>允许</button>
                    <button className="small danger" onClick={() => decide(item.request_id, false)}>拒绝</button>
                  </div>
                </div>
              ))}
            </div>
          )}
          <div className="composer-wrap">
            {attachments.length > 0 && (
              <div className="attachment-row">
                {attachments.map((item, index) => (
                  <span className="attachment-chip" key={`${item.kind}-${item.value}-${index}`}>
                    {item.kind === 'file' ? '📄' : item.kind === 'image' ? '🖼' : item.kind === 'folder' ? '📁' : '🔗'} {item.label}
                    <button className="chip-remove" onClick={() => setAttachments((prev) => prev.filter((_, i) => i !== index))} aria-label="移除附件">×</button>
                  </span>
                ))}
              </div>
            )}
            {slashMatches.length > 0 && (
              <div className="slash-menu" role="listbox" aria-label="斜杠命令">
                {slashMatches.map((command) => (
                  <button key={command.name} type="button" role="option" className="slash-item"
                    onMouseDown={(e) => { e.preventDefault(); setInput(`${command.name} `) }}>
                    <span className="slash-name">{command.name}{command.args ? ` ${command.args}` : ''}</span>
                    <span className="muted small">{command.aliases?.length ? `${command.aliases.join(' ')} · ` : ''}{command.description}</span>
                  </button>
                ))}
              </div>
            )}
            <div className="composer">
              <textarea aria-label="消息输入" value={input} placeholder="给 Fish 发消息…（Enter 发送，Shift+Enter 换行，/help 查看命令）"
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void send() }
                  if (e.key === 'ArrowUp' && !input && inputHistoryRef.current.length) { e.preventDefault(); setInput(inputHistoryRef.current[inputHistoryRef.current.length - 1]) }
                }} />
              <div className="composer-toolbar">
                <div className="composer-left">
                  <div className="plus-wrap">
                    <button className="plus-button" onClick={() => setShowPlus(!showPlus)} aria-label="添加附件" aria-expanded={showPlus} aria-haspopup="menu">＋</button>
                    {showPlus && (
                      <div className="plus-menu">
                        <button onClick={() => void pickFiles(false)}>文件和照片…</button>
                        <button onClick={() => void pickFiles(true)}>照片…</button>
                        <button onClick={() => void attachLink()}>链接…</button>
                        <button onClick={() => void pickFolder()}>文件夹…</button>
                      </div>
                    )}
                  </div>
                  <select aria-label="模式" value={mode} onChange={(e) => setMode(e.target.value)} title="模式">
                    <option value="standard">标准模式</option><option value="chat">对话模式</option><option value="ptc">PTC 模式</option><option value="minimal">极简模式</option><option value="creator">创造模式</option>
                  </select>
                  {providerNames.length > 1 && (
                    <select aria-label="提供商" value={provider} onChange={(e) => setProvider(e.target.value)} title="提供商">
                      <option value="">默认提供商</option>
                      {providerNames.map((name) => <option key={name} value={name}>{name}</option>)}
                    </select>
                  )}
                  <select aria-label="工作区" value={workspaceValue} onChange={(e) => setWorkspace(e.target.value)} title="工作区">
                    <option value="">当前目录</option>
                    {workspaces.map((item: any) => <option key={item.id} value={item.slug || item.id}>{item.name}</option>)}
                  </select>
                </div>
                <div className="composer-right">
                  <select aria-label="智能体" value={agent} onChange={(e) => setAgent(e.target.value)} title="智能体">
                    <option value="">默认智能体</option>
                    {agents.map((item: any) => <option key={item.name} value={item.name}>{item.display_name || item.name}</option>)}
                  </select>
                  <select aria-label="模型" value={model} onChange={(e) => setModel(e.target.value)} title="模型">
                    <option value="">默认模型</option>
                    {modelOptions.map((opt: any) => <option key={opt.id || opt} value={opt.id || opt}>{opt.id || opt}</option>)}
                    {model && !modelOptions.some((opt: any) => (opt.id || opt) === model) && <option value={model}>{model}</option>}
                  </select>
                  <select aria-label="推理强度" value={reasoningEffort} onChange={(e) => setReasoningEffort(e.target.value)} title="推理强度">
                    <option value="">推理 · 默认</option><option value="none">推理 · 关闭</option><option value="minimal">推理 · 最低</option><option value="low">推理 · 低</option><option value="medium">推理 · 中</option><option value="high">推理 · 高</option><option value="xhigh">推理 · 最高</option>
                  </select>
                  {busy ? (
                    <>
                      <button className="secondary steer-button" onClick={() => void steer()} disabled={!input.trim()}>排队</button>
                      <button className="danger stop-button" onClick={stop}>停止</button>
                    </>
                  ) : (
                    <button className="send-button" onClick={send} disabled={!input.trim() && !attachments.length} aria-label="发送">
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5" /><path d="m6 11 6-6 6 6" /></svg>
                    </button>
                  )}
                </div>
              </div>
            </div>
          </div>
        </section>
        {rightVisible && (
          <RightPanel api={api} config={config} notify={notify} sessionId={sessionId} overview={overview} doctor={doctor}
            tab={rightTab} setTab={setRightTab} fullscreen={rightFullscreen} setFullscreen={setRightFullscreen}
            width={rightWidth} setWidth={setRightWidth} onOpenPage={onOpenPage} />
        )}
      </div>
    </div>
  )
}

function FishMark() {
  return (
    <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M3 12c3-4.5 8-5.5 12-3.5L20 5v14l-5-3.5C11 17.5 6 16.5 3 12Z" />
      <circle cx="8" cy="11.2" r=".8" fill="currentColor" stroke="none" />
    </svg>
  )
}

function SessionRow({ row, active, workspaces, api, onSelect, onAction, onDeleted }: {
  row: any; active: boolean; workspaces: any[]; api: FishAPI; onSelect: () => void
  onAction: (fn: () => Promise<any>, ok: string) => Promise<void>
  onDeleted?: () => void
}) {
  const [menu, setMenu] = useState(false)
  return (
    <div className={`session-row ${active ? 'active' : ''}`}>
      <button className="session-open" onClick={onSelect} title={row.title || row.id}>
        <span className="session-title">{row.pinned ? '📌 ' : ''}{row.title || '未命名会话'}</span>
        {row.unread && <span className="unread-dot" />}
      </button>
      <button className="session-more" onClick={() => setMenu(!menu)} aria-label="会话菜单">…</button>
      {menu && (
        <div className="session-menu" onMouseLeave={() => setMenu(false)}>
          <button onClick={async () => { setMenu(false); const title = await promptText({ title: '重命名会话', label: '会话标题', defaultValue: row.title || '', required: true, confirmLabel: '重命名' }); if (title?.trim()) void onAction(() => api.renameSession(row.id, title.trim()), '已重命名') }}>重命名</button>
          <button onClick={() => { setMenu(false); void onAction(() => api.forkSession(row.id), '已分叉会话') }}>分叉会话</button>
          <button onClick={() => { setMenu(false); void onAction(() => api.pinSession(row.id, !row.pinned), row.pinned ? '已取消置顶' : '已置顶') }}>{row.pinned ? '取消置顶' : '置顶'}</button>
          <button onClick={() => { setMenu(false); void onAction(() => api.setSessionUnread(row.id, !row.unread), row.unread ? '已标为已读' : '已标为未读') }}>{row.unread ? '标为已读' : '标为未读'}</button>
          <button onClick={() => { setMenu(false); void onAction(() => api.archiveSession(row.id, !row.archived), '已归档') }}>归档</button>
          <button onClick={() => { setMenu(false); navigator.clipboard?.writeText(row.id); }}>复制会话 ID</button>
          <select aria-label="移动到工作区" defaultValue="" onChange={(e) => {
            const value = e.target.value
            setMenu(false)
            void onAction(() => api.moveSessionWorkspace(row.id, value || null), '已移动工作区')
          }}>
            <option value="">移动到工作区…</option>
            <option value="">未分组</option>
            {workspaces.map((item: any) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
          <button className="danger" onClick={async () => { setMenu(false); if (await confirmDanger('删除该会话？', '删除会话')) { await onAction(() => api.deleteSession(row.id), '已删除会话'); onDeleted?.() } }}>删除会话</button>
        </div>
      )}
    </div>
  )
}
