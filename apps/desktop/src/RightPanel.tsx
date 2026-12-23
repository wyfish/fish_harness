import { useEffect, useRef, useState } from 'react'
import Markdown from './Markdown'
import type { FishAPI, DesktopConfig } from './api'
import { Badge, Card, Empty, Pre, promptText, short, type Notify } from './ui'
import { t } from './i18n'
import { useLocale } from './useLocale'
import { isTerminalStatus, sideDeltaText, sideReplyText } from './sideChat'

export type RightTab = 'overview' | 'files' | 'changes' | 'terminal' | 'browser' | 'side'
export type RightPanelProps = {
  api: FishAPI
  config: DesktopConfig
  notify: Notify
  sessionId: string
  overview: any
  doctor: any
  tab: RightTab
  setTab: (tab: RightTab) => void
  fullscreen: boolean
  setFullscreen: (value: boolean) => void
  width: number
  setWidth: (value: number) => void
  onOpenPage: (page: string) => void
}

const TABS: { id: RightTab; label: string }[] = [
  { id: 'overview', label: '概览' },
  { id: 'files', label: '文件' },
  { id: 'changes', label: '变更' },
  { id: 'terminal', label: '终端' },
  { id: 'browser', label: '浏览器' },
  { id: 'side', label: '侧栏对话' },
]

export default function RightPanel(props: RightPanelProps) {
  const { api, config, notify, sessionId, overview, doctor, tab, setTab, fullscreen, setFullscreen, width, setWidth, onOpenPage } = props
  const [browserUrl, setBrowserUrl] = useState('https://example.com')
  const [loadedUrl, setLoadedUrl] = useState('')
  const dragRef = useRef<{ x: number; width: number } | null>(null)

  useEffect(() => {
    const move = (event: MouseEvent) => {
      if (!dragRef.current) return
      const next = Math.max(300, Math.min(960, dragRef.current.width - (event.clientX - dragRef.current.x)))
      setWidth(next)
    }
    const up = () => {
      dragRef.current = null
      document.body.classList.remove('resizing')
    }
    window.addEventListener('mousemove', move)
    window.addEventListener('mouseup', up)
    return () => {
      window.removeEventListener('mousemove', move)
      window.removeEventListener('mouseup', up)
    }
  }, [setWidth])

  const startResize = (event: React.MouseEvent) => {
    dragRef.current = { x: event.clientX, width }
    document.body.classList.add('resizing')
  }

  return (
    <aside className={`right-panel ${fullscreen ? 'fullscreen' : ''}`} style={{ width: fullscreen ? '100%' : width }} aria-label="右侧栏">
      <div className="right-resizer" onMouseDown={startResize} title="拖动调整右侧栏宽度" role="separator" aria-orientation="vertical" aria-label="调整右侧栏宽度" />
      <div className="right-tabs" role="tablist" aria-label="右侧栏视图">
        {TABS.map((item) => (
          <button key={item.id} role="tab" id={`right-tab-${item.id}`} aria-selected={tab === item.id} aria-controls="right-tabpanel" className={`tab ${tab === item.id ? 'active' : ''}`} onClick={() => setTab(item.id)}>{item.label}</button>
        ))}
        <span className="spacer" />
        <button className="small secondary" aria-label={fullscreen ? '退出全屏' : '全屏'} onClick={() => setFullscreen(!fullscreen)}>{fullscreen ? '恢复' : '全屏'}</button>
      </div>
      <div className="right-body" id="right-tabpanel" role="tabpanel" aria-labelledby={`right-tab-${tab}`}>
        {tab === 'overview' && <OverviewPane overview={overview} doctor={doctor} onOpenPage={onOpenPage} />}
        {tab === 'files' && <FilesPane api={api} />}
        {tab === 'changes' && <ChangesPane api={api} />}
        {tab === 'terminal' && <TerminalPane api={api} notify={notify} />}
        {tab === 'browser' && (
          <div className="pane-col">
            <div className="row gap">
              <input aria-label="浏览器网址" value={browserUrl} onChange={(e) => setBrowserUrl(e.target.value)} placeholder="输入网址…" />
              <button onClick={() => setLoadedUrl(browserUrl.startsWith('http') ? browserUrl : `https://${browserUrl}`)}>打开</button>
            </div>
            {loadedUrl ? <iframe className="browser-frame" src={loadedUrl} title="浏览器" sandbox="allow-scripts allow-same-origin allow-forms" /> : <Empty>输入网址后在右侧内嵌浏览器打开。</Empty>}
            <div className="muted small">内嵌网页受目标站点 CSP/X-Frame-Options 限制；外部链接可用系统浏览器打开。</div>
          </div>
        )}
        {tab === 'side' && <SideChatPane api={api} sessionId={sessionId} notify={notify} />}
      </div>
    </aside>
  )
}

function OverviewPane({ overview, doctor, onOpenPage }: { overview: any; doctor: any; onOpenPage: (page: string) => void }) {
  return (
    <div className="pane-col">
      <Card title="项目">
        <div className="kv"><span>目录</span><code>{overview?.cwd || '—'}</code></div>
        <div className="kv"><span>模型</span><code>{overview?.provider || '—'}:{overview?.model || '—'}</code></div>
        <div className="kv"><span>平台</span><span>{doctor?.platform || '—'}</span></div>
        <div className="kv"><span>沙箱</span><span>{doctor?.sandbox ? '已启用' : '未启用'}</span></div>
        <div className="row gap wrap">
          <button className="small secondary" onClick={() => onOpenPage('workspaces')}>查看工作区</button>
          <button className="small secondary" onClick={() => onOpenPage('cron')}>管理例行任务</button>
        </div>
      </Card>
      <Card title="状态">
        <div className="stat-grid tight">
          <div className="stat"><span>会话</span><strong>{overview?.sessions ?? 0}</strong></div>
          <div className="stat"><span>智能体</span><strong>{overview?.agents ?? 0}</strong></div>
          <div className="stat"><span>技能</span><strong>{overview?.skills ?? 0}</strong></div>
          <div className="stat"><span>插件</span><strong>{overview?.plugins ?? 0}</strong></div>
        </div>
        <Pre value={doctor} limit={1200} />
      </Card>
    </div>
  )
}

function FilesPane({ api }: { api: FishAPI }) {
  const [path, setPath] = useState('')
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')
  const [file, setFile] = useState<any>(null)
  const load = async (target: string) => {
    setError('')
    try {
      const res = await api.workspaceFiles(target)
      setData(res)
      setPath(res.path || '')
      setFile(null)
    } catch (err: any) { setError(err.message) }
  }
  useEffect(() => { void load('') }, [])
  const parent = data?.parent
  return (
    <div className="pane-col">
      <div className="row gap wrap">
        <button className="small secondary" disabled={path === ''} onClick={() => void load(parent || '')}>上一级</button>
        <button className="small secondary" onClick={() => void load(path)}>刷新</button>
        <span className="muted small path-label">{data?.root}{path ? '/' + path : ''}</span>
      </div>
      {error && <div className="error">{error}</div>}
      {file ? (
        <div className="pane-col">
          <div className="row gap wrap">
            <button className="small secondary" onClick={() => setFile(null)}>返回文件列表</button>
            <strong>{file.name || file.path}</strong>
            <Badge>{file.kind || 'file'}</Badge>
            {file.truncated && <Badge tone="warn">已截断</Badge>}
          </div>
          {file.kind === 'image' && file.base64
            ? <img className="preview-image" src={`data:${file.mime || 'image/png'};base64,${file.base64}`} alt={file.name || file.path} />
            : <pre className="file-preview">{file.too_large ? '文件过大，无法预览' : (file.content ?? '')}</pre>}
        </div>
      ) : (
        <div className="list">
          {(data?.entries || []).map((entry: any) => (
            <button key={entry.path} className="list-row clickable" onClick={() => {
              if (entry.is_dir) void load(entry.path)
              else api.workspaceFile(entry.path).then(setFile).catch((err: any) => setError(err.message))
            }}>
              <span>{entry.is_dir ? '📁' : '📄'} {entry.name}</span>
              <span className="muted small">{entry.is_dir ? '目录' : `${entry.size ?? 0} B`}</span>
            </button>
          ))}
          {!data?.entries?.length && <Empty>目录为空</Empty>}
        </div>
      )}
    </div>
  )
}

function ChangesPane({ api }: { api: FishAPI }) {
  const [data, setData] = useState<any>(null)
  const [diff, setDiff] = useState<any>(null)
  const [error, setError] = useState('')
  const load = async () => {
    setError('')
    try { setData(await api.workspaceChanges()) } catch (err: any) { setError(err.message) }
  }
  useEffect(() => { void load() }, [])
  return (
    <div className="pane-col">
      <div className="row gap"><button className="small secondary" onClick={() => void load()}>刷新</button>{data?.root && <span className="muted small">{data.root}</span>}</div>
      {error && <div className="error">{error}</div>}
      {diff ? (
        <div className="pane-col">
          <div className="row gap"><button className="small secondary" onClick={() => setDiff(null)}>返回变更</button><strong>{diff.path}</strong></div>
          <pre className="file-preview">{diff.diff}</pre>
        </div>
      ) : (
        <div className="list">
          {(data?.files || []).map((item: any) => (
            <button key={item.path} className="list-row clickable" onClick={() => api.workspaceDiff(item.path).then(setDiff).catch((err: any) => setError(err.message))}>
              <span><Badge>{item.status}</Badge> {item.path}</span>
              <span className="muted small">+{item.additions ?? 0} -{item.deletions ?? 0}</span>
            </button>
          ))}
          {data && !data.git && <Empty>当前目录不是 Git 仓库</Empty>}
          {data?.git && !(data.files || []).length && <Empty>工作区没有未提交变更</Empty>}
        </div>
      )}
    </div>
  )
}

type TerminalTab = { id: string; title: string; output: string; cursor: number; alive: boolean; shell?: string; cwd?: string }

function TerminalPane({ api, notify }: { api: FishAPI; notify: Notify }) {
  const [tabs, setTabs] = useState<TerminalTab[]>([])
  const [activeId, setActiveId] = useState('')
  const [split, setSplit] = useState(false)
  const [splitId, setSplitId] = useState('')
  const [inputs, setInputs] = useState<Record<string, string>>({})
  const [error, setError] = useState('')
  const tabsRef = useRef<TerminalTab[]>([])
  tabsRef.current = tabs

  const createTab = async (cwd?: string) => {
    try {
      const snap = await api.createTerminal(cwd)
      const tab: TerminalTab = { id: snap.id, title: `终端 ${tabsRef.current.length + 1}`, output: snap.output || '', cursor: snap.cursor || 0, alive: snap.alive !== false, shell: snap.shell, cwd: snap.cwd }
      setTabs((prev) => [...prev, tab])
      setActiveId((prev) => prev || tab.id)
      setError('')
      return tab
    } catch (err: any) { setError(err.message); notify(`终端启动失败：${err.message}`); return null }
  }

  useEffect(() => {
    if (!tabsRef.current.length) void createTab()
    let cancelled = false
    const timer = window.setInterval(async () => {
      for (const tab of tabsRef.current) {
        if (!tab.alive) continue
        try {
          const snap = await api.terminalSnapshot(tab.id, tab.cursor)
          if (cancelled) return
          if ((snap.output || '') || snap.cursor !== tab.cursor || snap.alive !== tab.alive) {
            setTabs((prev) => prev.map((item) => item.id === tab.id ? {
              ...item,
              output: (snap.output || item.output),
              cursor: snap.cursor ?? item.cursor,
              alive: snap.alive !== false,
              shell: snap.shell || item.shell,
              cwd: snap.cwd || item.cwd,
            } : item))
          }
        } catch { /* terminal may have exited */ }
      }
    }, 450)
    return () => { cancelled = true; window.clearInterval(timer) }
  }, [])

  const send = async (id: string) => {
    const text = (inputs[id] || '').trim()
    if (!text) return
    setInputs((prev) => ({ ...prev, [id]: '' }))
    try { await api.terminalInput(id, text + '\n'); setTabs((prev) => prev.map((item) => item.id === id ? { ...item, alive: true } : item)) }
    catch (err: any) { setError(err.message) }
  }
  const closeTab = async (id: string) => {
    try { await api.closeTerminal(id) } catch { /* ignore */ }
    setTabs((prev) => {
      const next = prev.filter((item) => item.id !== id)
      if (activeId === id) setActiveId(next[0]?.id || '')
      if (splitId === id) { setSplitId(''); setSplit(false) }
      return next
    })
  }
  const renameTab = async (id: string) => {
    const current = tabs.find((item) => item.id === id)
    const title = await promptText({ title: '重命名终端标签', label: '终端标签名称', defaultValue: current?.title || '终端', confirmLabel: '重命名' })
    if (title !== null && title.trim()) setTabs((prev) => prev.map((item) => item.id === id ? { ...item, title: title.trim() } : item))
  }
  const active = tabs.find((item) => item.id === activeId) || tabs[0]
  const second = tabs.find((item) => item.id === splitId)
  const renderPane = (tab: TerminalTab) => (
    <div className="terminal-pane" key={tab.id}>
      <div className="terminal-head">
        <span>{tab.title} {tab.alive ? '' : '· 已退出'}</span>
        <span className="muted small">{tab.cwd || ''}</span>
      </div>
      <pre className="terminal-output" onClick={() => document.getElementById(`terminal-input-${tab.id}`)?.focus()}>{tab.output || '（等待输出）'}</pre>
      {!tab.alive && <button className="small secondary" onClick={() => void createTab(tab.cwd)}>新建终端</button>}
      <div className="terminal-input-row">
        <input id={`terminal-input-${tab.id}`} aria-label="终端命令输入" value={inputs[tab.id] || ''} placeholder="在终端中输入命令，Enter 发送"
          onChange={(e) => setInputs((prev) => ({ ...prev, [tab.id]: e.target.value }))}
          onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); void send(tab.id) } }} />
        <button className="small" onClick={() => void send(tab.id)}>发送</button>
      </div>
    </div>
  )
  return (
    <div className="pane-col terminal-wrap">
      <div className="row gap wrap">
        <div className="tabs" role="tablist" aria-label="终端标签">
          {tabs.map((tab) => (
            <button key={tab.id} role="tab" aria-selected={active?.id === tab.id} className={`tab ${active?.id === tab.id ? 'active' : ''}`}
              onClick={() => setActiveId(tab.id)} onDoubleClick={() => void renameTab(tab.id)} title="双击重命名">{tab.title}</button>
          ))}
        </div>
        <span className="spacer" />
        <button className="small secondary" onClick={() => void createTab()}>＋ 新终端</button>
        <button className="small secondary" onClick={() => { setSplit(!split); if (!split && active) setSplitId(tabs.find((item) => item.id !== active.id)?.id || '') }}>{split ? '取消分屏' : '分屏'}</button>
        {active && <button className="small danger" onClick={() => void closeTab(active.id)}>关闭</button>}
      </div>
      {error && <div className="error">{error}</div>}
      {split ? (
        <div className="terminal-split">
          <div className="pane-col">
            <div className="row gap wrap">
              <select aria-label="当前终端标签" value={active?.id || ''} onChange={(e) => setActiveId(e.target.value)}>{tabs.map((tab) => <option key={tab.id} value={tab.id}>{tab.title}</option>)}</select>
            </div>
            {active && renderPane(active)}
          </div>
          <div className="pane-col">
            <div className="row gap wrap">
              <select aria-label="分屏终端标签" value={splitId} onChange={(e) => setSplitId(e.target.value)}><option value="">选择终端</option>{tabs.map((tab) => <option key={tab.id} value={tab.id}>{tab.title}</option>)}</select>
            </div>
            {second ? renderPane(second) : <Empty>选择第二个终端标签</Empty>}
          </div>
        </div>
      ) : (active ? renderPane(active) : <Empty>暂无终端标签页</Empty>)}
    </div>
  )
}

function SideChatPane({ api, sessionId, notify }: { api: FishAPI; sessionId: string; notify: Notify }) {
  useLocale()
  const [sideId, setSideId] = useState('')
  const [messages, setMessages] = useState<any[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [runId, setRunId] = useState('')
  const [liveText, setLiveText] = useState('')
  const [liveReasoning, setLiveReasoning] = useState('')
  const [pending, setPending] = useState<any[]>([])
  const stopRef = useRef(false)
  const abortRef = useRef<AbortController | null>(null)
  const pollRef = useRef<number | null>(null)
  const jobRef = useRef('')

  const clearPoll = () => {
    if (pollRef.current) { window.clearInterval(pollRef.current); pollRef.current = null }
  }
  const appendMessage = (role: string, text: string) => {
    if (text) setMessages((prev) => [...prev, { role, text }])
  }
  const resetRun = () => {
    setBusy(false)
    setRunId('')
    setLiveText('')
    setLiveReasoning('')
    setPending([])
    jobRef.current = ''
  }
  const open = async () => {
    stopRef.current = true
    abortRef.current?.abort(); abortRef.current = null; clearPoll()
    const previousJob = jobRef.current
    if (previousJob) { api.interruptRun(previousJob).catch(() => { /* best effort cancel */ }) }
    resetRun()
    setMessages([])
    try {
      const target = sessionId ? await api.createSideSession(sessionId) : await api.createSession({ title: t('side.newSession', '侧栏对话') })
      setSideId(target.id)
    } catch (err: any) { notify(String(err?.message || err)) }
  }
  useEffect(() => {
    void open()
    return () => { stopRef.current = true; abortRef.current?.abort(); clearPoll() }
  }, [sessionId])

  const applySnapshot = (snap: any) => {
    const delta = sideDeltaText(snap)
    setLiveText(delta.text)
    setLiveReasoning(delta.reasoning)
    setPending(snap.pending_approvals || [])
    return isTerminalStatus(snap.status)
  }
  const finish = (snap: any) => {
    clearPoll(); abortRef.current = null
    const reply = sideReplyText(snap)
    const failed = snap.status === 'error' || snap.status === 'aborted' || snap.status === 'timeout'
    if (failed) {
      appendMessage(reply ? 'assistant' : 'system', reply || String(snap.error || t('side.stopped', '已停止生成')))
    } else {
      appendMessage('assistant', reply)
    }
    resetRun()
  }
  const poll = (jobId: string, sid: string) => {
    void sid
    clearPoll()
    if (jobRef.current !== jobId || stopRef.current) return
    pollRef.current = window.setInterval(async () => {
      if (stopRef.current || jobRef.current !== jobId) return
      try {
        const snap = await api.runStatus(jobId, 0)
        if (applySnapshot(snap)) finish(snap)
      } catch (err: any) {
        finish({ status: 'error', error: err?.message || String(err), events: [] })
      }
    }, 800)
  }
  const startStream = async (jobId: string, sid: string) => {
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    stopRef.current = false
    let finished = false
    try {
      await api.streamRunEvents(jobId, 0, (snap) => {
        if (stopRef.current || jobRef.current !== jobId) return
        if (applySnapshot(snap) && !finished) {
          finished = true
          finish(snap)
          controller.abort()
        }
      }, controller.signal)
      if (!finished && !stopRef.current && jobRef.current === jobId) {
        const snap = await api.runStatus(jobId, 0)
        if (applySnapshot(snap)) finish(snap)
        else poll(jobId, sid)
      }
    } catch {
      if (controller.signal.aborted || stopRef.current || jobRef.current !== jobId) return
      poll(jobId, sid)
    }
  }
  const send = async () => {
    const text = input.trim()
    if (!text || busy || !sideId) return
    setInput('')
    setBusy(true)
    stopRef.current = false
    appendMessage('user', text)
    setLiveText(''); setLiveReasoning(''); setPending([])
    try {
      const started: any = await api.startSessionChatStream(sideId, text)
      const jobId = String(started?.job_id || '')
      if (!jobId) throw new Error(t('side.noJob', '未返回任务 ID'))
      jobRef.current = jobId
      setRunId(jobId)
      await startStream(jobId, sideId)
    } catch (err: any) {
      if (stopRef.current) return
      appendMessage('system', String(err?.message || err))
      resetRun()
    }
  }
  const stop = async () => {
    stopRef.current = true
    clearPoll()
    abortRef.current?.abort(); abortRef.current = null
    const jobId = jobRef.current
    const partial = liveText
    if (jobId) { try { await api.interruptRun(jobId) } catch { /* job may already be finished */ } }
    if (partial) appendMessage('assistant', partial)
    resetRun()
  }
  const decide = async (requestId: string, allow: boolean) => {
    if (!jobRef.current || !requestId) return
    try { await api.runApproval(jobRef.current, requestId, allow) }
    catch (err: any) { appendMessage('system', String(err?.message || err)) }
  }
  return (
    <div className="pane-col side-chat">
      <div className="row gap">
        <span className="muted small">{t('side.scope', '独立侧栏对话')} · {sideId || t('side.creating', '创建中…')}{busy && runId ? ` · ${runId}` : ''}</span>
        <span className="spacer" />
        <button className="small secondary" onClick={() => void open()}>{t('common.new', '新开')}</button>
      </div>
      <div className="side-messages" role="log" aria-live="polite">
        {messages.map((message, index) => (
          <div key={index} className={`side-bubble ${message.role}`}><div className="bubble-role">{message.role === 'user' ? t('side.you', '你') : message.role === 'assistant' ? t('side.fish', 'Fish') : t('side.system', '系统')}</div><div className="bubble-text">{message.role === 'assistant' ? <Markdown text={message.text} /> : message.text}</div></div>
        ))}
        {busy && (liveText || liveReasoning) && (
          <div className="side-bubble assistant">
            <div className="bubble-role">{t('side.fish', 'Fish')}</div>
            <div className="bubble-text"><Markdown text={liveText} /></div>
          </div>
        )}
        {busy && !liveText && !liveReasoning && <div className="muted small" role="status" aria-live="polite">{t('side.streaming', '正在生成…')}</div>}
        {!messages.length && !busy && <Empty>{t('side.empty', '在侧栏开启一个不影响主对话上下文的独立会话。')}</Empty>}
      </div>
      {pending.length > 0 && (
        <div className="approval-box" role="alert" aria-live="assertive" aria-label={t('side.approval', '需要审批')}>
          <strong>{t('side.approval', '需要审批')}</strong>
          {pending.map((item: any) => (
            <div className="approval-row" key={item.request_id}>
              <div><code>{item.tool}</code> {short(item.arguments, 200)}</div>
              <div className="row gap">
                <button className="small" onClick={() => void decide(item.request_id, true)}>{t('side.allow', '允许')}</button>
                <button className="small danger" onClick={() => void decide(item.request_id, false)}>{t('side.deny', '拒绝')}</button>
              </div>
            </div>
          ))}
        </div>
      )}
      <div className="composer">
        <textarea aria-label={t('side.aria.input', '给侧栏 Fish 发消息')} value={input} placeholder={t('side.placeholder', '给侧栏 Fish 发消息…')} onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void send() } }} />
        {busy
          ? <button className="danger" onClick={() => void stop()}>{t('common.stop', '停止')}</button>
          : <button onClick={() => void send()} disabled={!input.trim() || !sideId}>{t('common.send', '发送')}</button>}
      </div>
    </div>
  )
}
