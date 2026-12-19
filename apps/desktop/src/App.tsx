import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { FishAPI, getDesktopConfig, type DesktopConfig } from './api'

type PageId = 'overview' | 'chat' | 'sessions' | 'agents' | 'workspaces' | 'cron' | 'skills'
  | 'plugins' | 'mcp' | 'connections' | 'gateway' | 'models' | 'config' | 'library' | 'inbox'
  | 'reviews' | 'settings'

const NAV: { id: PageId; label: string; icon: string; hint: string }[] = [
  { id: 'overview', label: '概览', icon: '◈', hint: '运行状态与统计' },
  { id: 'chat', label: '对话', icon: '✦', hint: '流式对话与工具审批' },
  { id: 'sessions', label: '会话', icon: '☰', hint: '会话管理' },
  { id: 'agents', label: '智能体', icon: '◎', hint: 'Agent 定义' },
  { id: 'workspaces', label: '工作区', icon: '▣', hint: '工作区与目录' },
  { id: 'cron', label: '定时任务', icon: '◷', hint: 'Cron 与日志' },
  { id: 'skills', label: '技能', icon: '✧', hint: '技能库' },
  { id: 'plugins', label: '插件', icon: '⬡', hint: '插件 / CUA / 语音 / 发现 / 创造模式' },
  { id: 'mcp', label: 'MCP', icon: '⇄', hint: 'MCP 服务器与工具' },
  { id: 'connections', label: '连接器', icon: '⌘', hint: '应用与 OAuth 连接' },
  { id: 'gateway', label: '网关', icon: '⌁', hint: 'IM 网关与远程设备' },
  { id: 'models', label: '模型', icon: '◇', hint: 'Providers 与模型' },
  { id: 'library', label: '资源库', icon: '▤', hint: '文件与图片预览' },
  { id: 'inbox', label: '收件箱', icon: '✉', hint: '通知与错误' },
  { id: 'reviews', label: '审阅', icon: '⎇', hint: 'PR/MR 与 Worktree' },
  { id: 'config', label: '配置', icon: '⚙', hint: '原始配置' },
  { id: 'settings', label: '设置', icon: '☼', hint: '外观与后端信息' },
]

function short(value: any, limit = 2000) {
  try { return JSON.stringify(value, null, 2).slice(0, limit) } catch { return String(value).slice(0, limit) }
}

function Card({ title, actions, children }: { title?: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <section className="card">
      {(title || actions) && (
        <header className="card-head">
          {title && <h3>{title}</h3>}
          <div className="row gap">{actions}</div>
        </header>
      )}
      <div className="card-body">{children}</div>
    </section>
  )
}

function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      <div className="row gap">{actions}</div>
    </header>
  )
}

function useLoad<T = any>(loader: () => Promise<T>, deps: any[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const reload = async () => {
    setLoading(true)
    setError('')
    try { setData(await loader()) } catch (err: any) { setError(String(err?.message || err)) }
    setLoading(false)
  }
  useEffect(() => { void reload() }, deps)
  return { data, error, loading, reload, setData }
}

function Page({ api, config, notify }: { api: FishAPI; config: DesktopConfig; notify: (m: string) => void }) {
  const [page, setPage] = useState<PageId>('chat')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [overview, setOverview] = useState<any>(null)
  const [doctor, setDoctor] = useState<any>(null)
  const [theme, setTheme] = useState(() => localStorage.getItem('fish.theme') || 'dark')
  const [navQuery, setNavQuery] = useState('')

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('fish.theme', theme)
  }, [theme])

  useEffect(() => {
    const onResize = () => { if (window.innerWidth >= 1024) setSidebarOpen(false) }
    window.addEventListener('resize', onResize)
    onResize()
    return () => window.removeEventListener('resize', onResize)
  }, [])

  const refreshOverview = async () => {
    try {
      setOverview(await api.overview())
      setDoctor(await api.doctor())
      window.__FISH_READY__ = true
    } catch (err: any) {
      notify(`概览加载失败：${err.message}`)
    }
  }
  useEffect(() => { void refreshOverview() }, [])

  const visibleNav = useMemo(() => NAV.filter((item) =>
    !navQuery.trim() || item.label.includes(navQuery.trim()) || item.id.includes(navQuery.trim().toLowerCase())), [navQuery])

  const pageProps = { api, config, notify, refreshOverview }
  return (
    <div className={`shell ${sidebarOpen ? 'sidebar-open' : ''}`}>
      <button className="sidebar-reveal" aria-label="打开导航" onClick={() => setSidebarOpen(true)}>☰</button>
      <div className="sidebar-scrim" onClick={() => setSidebarOpen(false)} />
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">F</div>
          <div>
            <strong>Fish Harness</strong>
            <span>Electron 桌面端</span>
          </div>
        </div>
        <input className="search" placeholder="搜索页面…" value={navQuery} onChange={(e) => setNavQuery(e.target.value)} />
        <nav>
          {visibleNav.map((item) => (
            <button key={item.id} className={`nav-item ${page === item.id ? 'active' : ''}`} onClick={() => { setPage(item.id); setSidebarOpen(false) }} title={item.hint}>
              <span className="nav-icon">{item.icon}</span>
              <span>{item.label}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-foot">
          <div>版本 {config.version}</div>
          <div>平台 {config.platform}{window.fishDesktop?.isElectron ? ' · Electron' : ' · Web'}</div>
          <div>离线本地后端 127.0.0.1</div>
        </div>
      </aside>
      <main className="main">
        {page === 'overview' && <OverviewPage {...pageProps} overview={overview} doctor={doctor} />}
        {page === 'chat' && <ChatPage {...pageProps} />}
        {page === 'sessions' && <SessionsPage {...pageProps} onOpenChat={() => setPage('chat')} />}
        {page === 'agents' && <AgentsPage {...pageProps} />}
        {page === 'workspaces' && <WorkspacesPage {...pageProps} />}
        {page === 'cron' && <CronPage {...pageProps} />}
        {page === 'skills' && <SkillsPage {...pageProps} />}
        {page === 'plugins' && <PluginsPage {...pageProps} />}
        {page === 'mcp' && <McpPage {...pageProps} />}
        {page === 'connections' && <ConnectionsPage {...pageProps} />}
        {page === 'gateway' && <GatewayPage {...pageProps} />}
        {page === 'models' && <ModelsPage {...pageProps} />}
        {page === 'config' && <ConfigPage {...pageProps} />}
        {page === 'library' && <ReadOnlyPage {...pageProps} title="资源库" subtitle="工作区文件与图片" loader={() => api.library()} />}
        {page === 'inbox' && <ReadOnlyPage {...pageProps} title="收件箱" subtitle="通知与任务输出" loader={() => api.inbox()} />}
        {page === 'reviews' && <ReviewsPage {...pageProps} />}
        {page === 'settings' && <SettingsPage {...pageProps} theme={theme} setTheme={setTheme} />}
      </main>
    </div>
  )
}

type PageProps = { api: FishAPI; config: DesktopConfig; notify: (m: string) => void; refreshOverview: () => Promise<void> }

function OverviewPage({ api, overview, doctor, refreshOverview }: PageProps & { overview: any; doctor: any }) {
  return (
    <div className="page">
      <PageHeader title="概览" subtitle="Fish Harness 本地运行时状态" actions={<button onClick={refreshOverview}>刷新</button>} />
      <div className="stat-grid">
        {[['会话', overview?.sessions], ['智能体', overview?.agents], ['工作区', overview?.workspaces],
          ['技能', overview?.skills], ['插件', overview?.plugins], ['MCP', overview?.mcp_servers],
          ['定时任务', overview?.cron_jobs], ['网关路由', overview?.gateway_routes]].map(([label, value]) => (
          <div className="stat" key={String(label)}><span>{label}</span><strong>{value ?? '-'}</strong></div>
        ))}
      </div>
      <div className="grid-2">
        <Card title="当前模型"><pre>{short({ provider: overview?.provider, model: overview?.model, cwd: overview?.cwd, home: overview?.home })}</pre></Card>
        <Card title="Doctor"><pre>{short(doctor)}</pre></Card>
      </div>
    </div>
  )
}

function SessionsPage({ api, notify, onOpenChat }: PageProps & { onOpenChat: () => void }) {
  const [query, setQuery] = useState('')
  const [showArchived, setShowArchived] = useState(false)
  const { data, error, loading, reload } = useLoad(() => api.sessions(showArchived), [showArchived])
  const rows = (data || []).filter((row: any) =>
    !query.trim() || String(row.title || '').toLowerCase().includes(query.trim().toLowerCase()))
  const act = async (fn: () => Promise<any>, ok: string) => {
    try { await fn(); notify(ok); await reload() } catch (err: any) { notify(`失败：${err.message}`) }
  }
  return (
    <div className="page">
      <PageHeader title="会话" subtitle="创建、搜索、归档与分叉会话" actions={
        <>
          <button onClick={() => act(() => api.createSession({ title: '新会话' }), '已创建会话')}>新建会话</button>
          <button className="secondary" onClick={() => void reload()}>刷新</button>
        </>
      } />
      <div className="row gap wrap">
        <input placeholder="搜索会话…" value={query} onChange={(e) => setQuery(e.target.value)} />
        <label className="row gap"><input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} /> 包含已归档</label>
      </div>
      {error && <div className="error">{error}</div>}
      {loading && <div className="muted">加载中…</div>}
      <div className="list">
        {rows.map((row: any) => (
          <div className="list-row" key={row.id}>
            <div>
              <strong>{row.title || '未命名会话'}</strong>
              <div className="muted">{row.id} · {row.model} · {row.provider} · {row.message_count ?? 0} 条消息</div>
            </div>
            <div className="row gap wrap">
              <button className="small" onClick={() => {
                localStorage.setItem('fish.currentSession', row.id)
                onOpenChat()
              }}>打开</button>
              <button className="small secondary" onClick={() => act(() => api.forkSession(row.id), '已分叉')}>分叉</button>
              <button className="small secondary" onClick={() => act(() => api.pinSession(row.id, !row.pinned), '已切换置顶')}>{row.pinned ? '取消置顶' : '置顶'}</button>
              <button className="small secondary" onClick={() => act(() => api.archiveSession(row.id, !row.archived), '已切换归档')}>{row.archived ? '取消归档' : '归档'}</button>
              <button className="small danger" onClick={() => act(() => api.deleteSession(row.id), '已删除')}>删除</button>
            </div>
          </div>
        ))}
        {!rows.length && !loading && <div className="empty">暂无会话</div>}
      </div>
    </div>
  )
}

function ChatPage({ api, config, notify }: PageProps) {
  const [sessions, setSessions] = useState<any[]>([])
  const [sessionId, setSessionId] = useState<string>(() => localStorage.getItem('fish.currentSession') || '')
  const [messages, setMessages] = useState<any[]>([])
  const [input, setInput] = useState('')
  const [model, setModel] = useState('')
  const [provider, setProvider] = useState('')
  const [agent, setAgent] = useState('')
  const [workspace, setWorkspace] = useState('')
  const [modelsInfo, setModelsInfo] = useState<any>(null)
  const [agents, setAgents] = useState<any[]>([])
  const [workspaces, setWorkspaces] = useState<any[]>([])
  const [busy, setBusy] = useState(false)
  const [runId, setRunId] = useState('')
  const [pending, setPending] = useState<any[]>([])
  const [liveReply, setLiveReply] = useState('')
  const [events, setEvents] = useState<any[]>([])
  const [error, setError] = useState('')
  const pollRef = useRef<number | null>(null)

  const load = async () => {
    try {
      const [s, m, a, w] = await Promise.all([api.sessions(), api.models(), api.agents(), api.workspaces()])
      setSessions(s || [])
      setModelsInfo(m)
      setAgents(a || [])
      setWorkspaces(w || [])
      if (!model && m?.model) setModel(m.model)
      if (!provider && m?.provider) setProvider(String(m.provider).replace(/^custom:/, ''))
    } catch (err: any) { setError(err.message) }
  }
  useEffect(() => { void load() }, [])
  useEffect(() => {
    if (!sessionId) { setMessages([]); return }
    localStorage.setItem('fish.currentSession', sessionId)
    api.sessionDetail(sessionId).then((detail) => {
      const rows: any[] = []
      for (const event of detail.events || []) {
        if (event.type === 'user_message') rows.push({ role: 'user', text: event.data?.text || '' })
        if (event.type === 'assistant_message' && (event.data?.text || (event.data?.tool_calls || []).length)) {
          rows.push({ role: 'assistant', text: event.data?.text || '', toolCalls: event.data?.tool_calls || [] })
        }
        if (event.type === 'tool_result') rows.push({ role: 'tool', text: event.data?.content || '', name: event.data?.name, isError: event.data?.is_error })
        if (event.type === 'compaction') rows.push({ role: 'system', text: `[compressed] ${event.data?.summary || ''}` })
      }
      setMessages(rows)
    }).catch((err: any) => setError(err.message))
  }, [sessionId])

  const stopPolling = () => { if (pollRef.current) { window.clearInterval(pollRef.current); pollRef.current = null } }
  useEffect(() => () => stopPolling(), [])

  const poll = (jobId: string) => {
    stopPolling()
    pollRef.current = window.setInterval(async () => {
      try {
        const snap = await api.runStatus(jobId, 0)
        setEvents(snap.events || [])
        setPending(snap.pending_approvals || [])
        setLiveReply(snap.reply || '')
        if (['completed', 'error', 'aborted', 'timeout'].includes(snap.status)) {
          stopPolling()
          setBusy(false)
          setRunId('')
          setPending([])
          if (snap.status !== 'completed' && snap.error) setError(snap.error)
          setLiveReply('')
          if (sessionId) {
            const detail = await api.sessionDetail(sessionId)
            const rows: any[] = []
            for (const event of detail.events || []) {
              if (event.type === 'user_message') rows.push({ role: 'user', text: event.data?.text || '' })
              if (event.type === 'assistant_message' && (event.data?.text || (event.data?.tool_calls || []).length)) rows.push({ role: 'assistant', text: event.data?.text || '', toolCalls: event.data?.tool_calls || [] })
              if (event.type === 'tool_result') rows.push({ role: 'tool', text: event.data?.content || '', name: event.data?.name, isError: event.data?.is_error })
            }
            setMessages(rows)
          }
        }
      } catch (err: any) {
        stopPolling(); setBusy(false); setError(err.message)
      }
    }, 350)
  }

  const newChat = async () => {
    try {
      const row = await api.createSession({ title: '新对话' })
      setSessionId(row.id)
      setMessages([])
      setError('')
      setSessions((prev) => [row, ...prev])
    } catch (err: any) { setError(err.message) }
  }

  const send = async () => {
    const text = input.trim()
    if (!text || busy) return
    setInput('')
    setError('')
    try {
      let sid = sessionId
      if (!sid) {
        const row = await api.createSession({ title: text.slice(0, 40), ...(model ? { model } : {}), ...(provider ? { provider } : {}) })
        sid = row.id
        setSessionId(sid)
        setSessions((prev) => [row, ...prev])
      }
      setMessages((prev) => [...prev, { role: 'user', text }])
      setBusy(true)
      const handle = await api.startSessionChatStream(sid, text, { model: model || undefined, provider: provider || undefined })
      setRunId(handle.job_id)
      poll(handle.job_id)
    } catch (err: any) {
      setBusy(false)
      setError(err.message)
    }
  }

  const decide = async (requestId: string, allow: boolean) => {
    if (!runId) return
    try { await api.runApproval(runId, requestId, allow) } catch (err: any) { setError(err.message) }
  }

  return (
    <div className="page chat-page">
      <PageHeader title="对话" subtitle="流式输出、工具调用与审批" actions={
        <>
          <button onClick={newChat}>新建对话</button>
          <button className="secondary" onClick={() => void load()}>刷新</button>
          {runId && <button className="danger" onClick={() => api.interruptRun(runId)}>停止</button>}
        </>
      } />
      {error && <div className="error">{error}</div>}
      <div className="chat-layout">
        <aside className="chat-sessions">
          <div className="muted small">最近会话</div>
          {sessions.slice(0, 30).map((row: any) => (
            <button key={row.id} className={`session-item ${sessionId === row.id ? 'active' : ''}`} onClick={() => setSessionId(row.id)}>
              {row.title || '未命名会话'}
            </button>
          ))}
        </aside>
        <section className="chat-main">
          <div className="chat-controls row gap wrap">
            <select value={model} onChange={(e) => setModel(e.target.value)}>
              <option value="">默认模型</option>
              {(modelsInfo?.models_by_provider?.[provider] || []).map((opt: any) => (
                <option key={opt.id || opt} value={opt.id || opt}>{opt.id || opt}</option>
              ))}
              {model && <option value={model}>{model}</option>}
            </select>
            <input className="compact" placeholder="provider" value={provider} onChange={(e) => setProvider(e.target.value)} />
            <select value={agent} onChange={(e) => setAgent(e.target.value)}>
              <option value="">默认智能体</option>
              {agents.map((a: any) => <option key={a.name} value={a.name}>{a.name}</option>)}
            </select>
            <select value={workspace} onChange={(e) => setWorkspace(e.target.value)}>
              <option value="">当前目录</option>
              {workspaces.map((w: any) => <option key={w.slug} value={w.slug}>{w.name}</option>)}
            </select>
          </div>
          <div className="messages">
            {messages.map((message, index) => (
              <div key={index} className={`bubble ${message.role}`}>
                <div className="bubble-role">{message.role === 'user' ? '你' : message.role === 'assistant' ? 'Fish' : message.role === 'tool' ? `工具 ${message.name || ''}` : '系统'}</div>
                {message.text && <div className="bubble-text">{message.text}</div>}
                {message.toolCalls?.length ? <pre className="tool-pre">{short(message.toolCalls, 1500)}</pre> : null}
                {message.isError && <div className="error small">工具错误</div>}
              </div>
            ))}
            {liveReply && <div className="bubble assistant"><div className="bubble-role">Fish · 生成中</div><div className="bubble-text">{liveReply}</div></div>}
            {busy && !liveReply && <div className="muted">正在生成…（{events.length} 个事件）</div>}
          </div>
          {pending.length > 0 && (
            <div className="approval-box">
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
          <div className="composer">
            <textarea value={input} placeholder="给 Fish 发消息…（Enter 发送，Shift+Enter 换行）" onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void send() } }} />
            <button onClick={send} disabled={busy || !input.trim()}>{busy ? '生成中' : '发送'}</button>
          </div>
        </section>
      </div>
    </div>
  )
}

function AgentsPage({ api, notify }: PageProps) {
  const { data, error, reload } = useLoad(() => api.agents(), [])
  const [name, setName] = useState('')
  const [persona, setPersona] = useState('')
  const create = async () => {
    if (!name.trim()) return
    try { await api.createAgent({ name: name.trim(), description: persona.slice(0, 80), persona }); setName(''); setPersona(''); notify('已创建智能体'); await reload() }
    catch (err: any) { notify(err.message) }
  }
  return (
    <div className="page">
      <PageHeader title="智能体" subtitle="Agent 人格、模型与工具配置" actions={<button className="secondary" onClick={() => void reload()}>刷新</button>} />
      <Card title="新建智能体">
        <div className="row gap wrap"><input placeholder="名称" value={name} onChange={(e) => setName(e.target.value)} />
          <input placeholder="Persona / 描述" value={persona} onChange={(e) => setPersona(e.target.value)} />
          <button onClick={create}>创建</button></div>
      </Card>
      {error && <div className="error">{error}</div>}
      <div className="list">{(data || []).map((a: any) => (
        <div className="list-row" key={a.name}><div><strong>{a.name}</strong><div className="muted">{a.description || a.model || ''}</div></div>
          <button className="small danger" onClick={async () => { try { await api.deleteAgent(a.name); await reload() } catch (err: any) { notify(err.message) } }}>删除</button></div>
      ))}</div>
    </div>
  )
}

function WorkspacesPage({ api, notify }: PageProps) {
  const { data, error, reload } = useLoad(() => api.workspaces(), [])
  const [name, setName] = useState(''); const [path, setPath] = useState('')
  return (
    <div className="page">
      <PageHeader title="工作区" subtitle="本地项目目录" actions={<button className="secondary" onClick={() => void reload()}>刷新</button>} />
      <Card title="添加工作区"><div className="row gap wrap">
        <input placeholder="名称" value={name} onChange={(e) => setName(e.target.value)} />
        <input placeholder="绝对路径" value={path} onChange={(e) => setPath(e.target.value)} />
        <button onClick={async () => { try { await api.createWorkspace(name, path); setName(''); setPath(''); await reload() } catch (err: any) { notify(err.message) } }}>添加</button>
      </div></Card>
      {error && <div className="error">{error}</div>}
      <div className="list">{(data || []).map((w: any) => (
        <div className="list-row" key={w.slug || w.name}><div><strong>{w.name}</strong><div className="muted">{w.primary_path || w.path}</div></div>
          <button className="small danger" onClick={async () => { try { await api.deleteWorkspace(w.slug || w.name); await reload() } catch (err: any) { notify(err.message) } }}>删除</button></div>
      ))}</div>
    </div>
  )
}

function CronPage({ api, notify }: PageProps) {
  const { data, error, reload } = useLoad(async () => ({ jobs: await api.cronJobs(), templates: await api.cronTemplates() }), [])
  const [name, setName] = useState(''); const [schedule, setSchedule] = useState('*/30 * * * *'); const [prompt, setPrompt] = useState('')
  return (
    <div className="page">
      <PageHeader title="定时任务" subtitle="调度、模板与执行" actions={<button className="secondary" onClick={() => void reload()}>刷新</button>} />
      <Card title="新建任务"><div className="row gap wrap">
        <input placeholder="名称" value={name} onChange={(e) => setName(e.target.value)} />
        <input placeholder="cron 表达式" value={schedule} onChange={(e) => setSchedule(e.target.value)} />
        <input placeholder="prompt" value={prompt} onChange={(e) => setPrompt(e.target.value)} />
        <button onClick={async () => { try { await api.createCron({ name, schedule, prompt }); await reload() } catch (err: any) { notify(err.message) } }}>创建</button>
      </div></Card>
      {error && <div className="error">{error}</div>}
      <div className="list">{(data?.jobs || []).map((job: any) => (
        <div className="list-row" key={job.id}><div><strong>{job.name}</strong><div className="muted">{job.schedule} · {job.enabled === false ? '已暂停' : '运行中'}</div></div>
          <div className="row gap"><button className="small secondary" onClick={() => api.cronAction(job.id, job.enabled === false ? 'resume' : 'pause').then(reload)}>{job.enabled === false ? '恢复' : '暂停'}</button>
            <button className="small danger" onClick={() => api.deleteCron(job.id).then(reload)}>删除</button></div></div>
      ))}</div>
      <Card title="推荐模板"><pre>{short(data?.templates || [], 3000)}</pre></Card>
    </div>
  )
}

function SkillsPage({ api }: PageProps) {
  const [query, setQuery] = useState('')
  const { data, error, reload } = useLoad(() => api.skills(query), [query])
  return (
    <div className="page">
      <PageHeader title="技能" subtitle="SKILL.md 技能库" actions={<button className="secondary" onClick={() => void reload()}>刷新</button>} />
      <input placeholder="搜索技能…" value={query} onChange={(e) => setQuery(e.target.value)} />
      {error && <div className="error">{error}</div>}
      <div className="grid-2">{(data || []).map((skill: any) => (
        <Card key={skill.name} title={skill.name}><div className="muted">{skill.description}</div><pre>{short({ path: skill.path, source: skill.source }, 500)}</pre></Card>
      ))}</div>
    </div>
  )
}

function PluginsPage({ api, notify }: PageProps) {
  const [tab, setTab] = useState('builtin')
  const [cua, setCua] = useState<any>(null)
  const [voice, setVoice] = useState<any>({ input_enabled: false, output_enabled: false, provider: 'command', base_url: '', model: 'whisper-1', tts_model: 'tts-1', voice: 'alloy', api_key_env: '' })
  const [cuaForm, setCuaForm] = useState({ enabled: false, show_previews: true, show_animations: true, allow_system_input: false })
  const [cuaApp, setCuaApp] = useState('')
  const [voiceText, setVoiceText] = useState('')
  const [builtin, setBuiltin] = useState<any>({ subagents: {}, terminal: {}, auto_approval_review: false })
  const [plugins, setPlugins] = useState<any[]>([])
  const [discover, setDiscover] = useState<any[]>([])
  const [query, setQuery] = useState('')
  const [indexName, setIndexName] = useState(''); const [indexLocation, setIndexLocation] = useState('')
  const [creator, setCreator] = useState({ kind: 'skill', name: '', description: '', instructions: '' })
  const [draft, setDraft] = useState<any>(null)
  const [error, setError] = useState('')

  const load = async () => {
    try {
      const [status, vc, bp, pl] = await Promise.all([api.cuaStatus(), api.voiceConfig(), api.builtinPlugins(), api.plugins()])
      setCua(status)
      setCuaForm({ enabled: !!status.enabled, show_previews: status.preferences?.show_previews ?? true, show_animations: status.preferences?.show_animations ?? true, allow_system_input: status.preferences?.allow_system_input ?? false })
      setVoice({ ...voice, ...vc, base_url: vc.base_url || '', model: vc.model || 'whisper-1', tts_model: vc.tts_model || 'tts-1', voice: vc.voice || 'alloy', api_key_env: vc.api_key_env || '', provider: vc.provider || 'command' })
      setBuiltin(bp || builtin)
      setPlugins(pl || [])
    } catch (err: any) { setError(err.message) }
  }
  useEffect(() => { void load() }, [])
  const safe = async (fn: () => Promise<any>, ok: string) => {
    try { await fn(); notify(ok); await load() } catch (err: any) { notify(`失败：${err.message}`) }
  }

  return (
    <div className="page">
      <PageHeader title="插件" subtitle="内置配置、自动电脑操作（CUA）、语音、发现与创造模式" actions={<button className="secondary" onClick={() => void load()}>刷新</button>} />
      {error && <div className="error">{error}</div>}
      <div className="tabs">
        {[['builtin', '内置配置'], ['cua', '自动电脑操作 / CUA'], ['voice', '语音'], ['discover', '发现'], ['creator', '创造模式'], ['installed', '已安装']].map(([id, label]) => (
          <button key={id} className={tab === id ? 'active' : ''} onClick={() => setTab(id)}>{label}</button>
        ))}
      </div>
      {tab === 'builtin' && (
        <Card title="内置插件配置">
          <div className="form-grid">
            <label>子智能体最大深度<input type="number" value={builtin.subagents?.max_depth ?? 3} onChange={(e) => setBuiltin({ ...builtin, subagents: { ...builtin.subagents, max_depth: Number(e.target.value) } })} /></label>
            <label>并行上限<input type="number" value={builtin.subagents?.max_parallel ?? 4} onChange={(e) => setBuiltin({ ...builtin, subagents: { ...builtin.subagents, max_parallel: Number(e.target.value) } })} /></label>
            <label>终端最大会话<input type="number" value={builtin.terminal?.max_sessions ?? 16} onChange={(e) => setBuiltin({ ...builtin, terminal: { ...builtin.terminal, max_sessions: Number(e.target.value), timeout_seconds: builtin.terminal?.timeout_seconds ?? 120, max_output_chars: builtin.terminal?.max_output_chars ?? 200000 } })} /></label>
            <label className="row gap"><input type="checkbox" checked={!!builtin.auto_approval_review} onChange={(e) => setBuiltin({ ...builtin, auto_approval_review: e.target.checked })} /> 自动授权审查</label>
          </div>
          <button onClick={() => safe(() => api.saveBuiltinPlugins(builtin), '已保存内置配置')}>保存内置配置</button>
        </Card>
      )}
      {tab === 'cua' && (
        <Card title="自动电脑操作（CUA）" actions={<button className="secondary" onClick={() => safe(async () => setCua(await api.cuaStatus()), '已刷新 CUA 状态')}>检查权限</button>}>
          <div className="row gap wrap">
            <span className="badge">原生 helper：{cua?.helper_available ? '可用' : '未配置'}</span>
            <span className="badge">辅助功能：{cua?.permissions?.accessibility ? '已授权' : '未授权'}</span>
            <span className="badge">屏幕录制：{cua?.permissions?.screen_recording ? '已授权' : '未授权'}</span>
          </div>
          <div className="form-grid">
            <label className="row gap"><input type="checkbox" checked={cuaForm.enabled} onChange={(e) => setCuaForm({ ...cuaForm, enabled: e.target.checked })} /> 启用自动电脑操作（opt-in）</label>
            <label className="row gap"><input type="checkbox" checked={cuaForm.show_previews} onChange={(e) => setCuaForm({ ...cuaForm, show_previews: e.target.checked })} /> 实时预览</label>
            <label className="row gap"><input type="checkbox" checked={cuaForm.show_animations} onChange={(e) => setCuaForm({ ...cuaForm, show_animations: e.target.checked })} /> 显示虚拟指针</label>
            <label className="row gap"><input type="checkbox" checked={cuaForm.allow_system_input} onChange={(e) => setCuaForm({ ...cuaForm, allow_system_input: e.target.checked })} /> 允许系统鼠标键盘</label>
          </div>
          <div className="row gap wrap">
            <button onClick={() => safe(() => api.updateCUAConfig(cuaForm), '已保存 CUA 配置')}>保存 CUA 配置</button>
            <input placeholder="应用名称（例如 Calendar）" value={cuaApp} onChange={(e) => setCuaApp(e.target.value)} />
            <button onClick={() => safe(() => api.saveCUAPermission(cuaApp, true), '已授权应用')}>授权应用</button>
            <button className="secondary" onClick={() => safe(() => api.clearCUAPermissions(), '已清空应用权限')}>清空权限</button>
          </div>
          <div className="muted">已保存的应用权限</div>
          <div className="row gap wrap">{(cua?.saved_apps || []).map((item: any) => <span className="badge" key={item.app}>{item.app}</span>)}</div>
          <pre>{short({ permissions: cua?.permissions, note: cua?.note }, 600)}</pre>
        </Card>
      )}
      {tab === 'voice' && (
        <Card title="语音输入与语音朗读">
          <div className="row gap wrap">
            <label className="row gap"><input type="checkbox" checked={!!voice.input_enabled} onChange={(e) => setVoice({ ...voice, input_enabled: e.target.checked })} /> 启用语音输入</label>
            <label className="row gap"><input type="checkbox" checked={!!voice.output_enabled} onChange={(e) => setVoice({ ...voice, output_enabled: e.target.checked })} /> 启用语音朗读</label>
            <label>语音提供商<select value={voice.provider || 'command'} onChange={(e) => setVoice({ ...voice, provider: e.target.value })}>
              <option value="command">命令 / 系统</option><option value="openai">OpenAI 兼容</option>
            </select></label>
          </div>
          {voice.provider === 'openai' && <div className="form-grid">
            <label>base_url<input value={voice.base_url || ''} onChange={(e) => setVoice({ ...voice, base_url: e.target.value })} /></label>
            <label>model (STT)<input value={voice.model || ''} onChange={(e) => setVoice({ ...voice, model: e.target.value })} /></label>
            <label>tts_model<input value={voice.tts_model || ''} onChange={(e) => setVoice({ ...voice, tts_model: e.target.value })} /></label>
            <label>voice<input value={voice.voice || ''} onChange={(e) => setVoice({ ...voice, voice: e.target.value })} /></label>
            <label>api_key_env<input value={voice.api_key_env || ''} onChange={(e) => setVoice({ ...voice, api_key_env: e.target.value })} /></label>
          </div>}
          <div className="row gap wrap">
            <button onClick={() => safe(() => api.updateVoiceConfig({
              input_enabled: !!voice.input_enabled, output_enabled: !!voice.output_enabled,
              provider: voice.provider, base_url: voice.base_url, model: voice.model,
              tts_model: voice.tts_model, voice: voice.voice, api_key_env: voice.api_key_env,
            }), '已保存语音设置')}>保存语音设置</button>
            <input placeholder="朗读文本" value={voiceText} onChange={(e) => setVoiceText(e.target.value)} />
            <button className="secondary" onClick={() => safe(() => api.voiceSpeak(voiceText), '已调用朗读')}>朗读</button>
          </div>
        </Card>
      )}
      {tab === 'discover' && (
        <Card title="发现插件 / 插件索引">
          <div className="row gap wrap">
            <input placeholder="搜索发现…" value={query} onChange={(e) => setQuery(e.target.value)} />
            <button onClick={() => safe(async () => { const res = await api.discoverPlugins(query); setDiscover(res.plugins || []) }, '已搜索')}>搜索</button>
            <input placeholder="索引名称" value={indexName} onChange={(e) => setIndexName(e.target.value)} />
            <input placeholder="索引地址（本地路径或 https URL）" value={indexLocation} onChange={(e) => setIndexLocation(e.target.value)} />
            <button className="secondary" onClick={() => safe(() => api.addPluginIndex(indexName, indexLocation), '已添加索引')}>添加索引</button>
          </div>
          <div className="list">{discover.map((item: any) => (
            <div className="list-row" key={item.name}><div><strong>{item.name}</strong><div className="muted">{item.description}</div></div>
              <button className="small" onClick={() => safe(() => api.installDiscoveredPlugin(item.name), '已安装插件')}>安装</button></div>
          ))}</div>
        </Card>
      )}
      {tab === 'creator' && (
        <Card title="创造模式">
          <div className="form-grid">
            <label>类型<select value={creator.kind} onChange={(e) => setCreator({ ...creator, kind: e.target.value })}><option value="skill">技能</option><option value="plugin">插件</option></select></label>
            <label>名称<input value={creator.name} onChange={(e) => setCreator({ ...creator, name: e.target.value })} /></label>
            <label>描述<input value={creator.description} onChange={(e) => setCreator({ ...creator, description: e.target.value })} /></label>
            <label>指令<textarea value={creator.instructions} onChange={(e) => setCreator({ ...creator, instructions: e.target.value })} /></label>
          </div>
          <div className="row gap"><button onClick={() => safe(async () => setDraft(await api.creatorDraft(creator)), '已生成草稿')}>生成草稿</button>
            <button className="secondary" onClick={() => safe(() => api.creatorSave(creator), '已保存草稿')}>保存草稿</button></div>
          {draft && <pre>{short(draft, 4000)}</pre>}
        </Card>
      )}
      {tab === 'installed' && (
        <Card title="已安装插件" actions={<button className="secondary" onClick={() => safe(async () => setPlugins(await api.plugins()), '已刷新')}>刷新</button>}>
          <div className="list">{plugins.map((plugin: any) => (
            <div className="list-row" key={plugin.name}><div><strong>{plugin.name}</strong><div className="muted">{plugin.path} · {plugin.enabled ? '已启用' : '已停用'}</div></div>
              <div className="row gap"><button className="small secondary" onClick={() => safe(() => api.togglePlugin(plugin.name, plugin.enabled ? 'disable' : 'enable'), '已切换')}>{plugin.enabled ? '停用' : '启用'}</button>
                <button className="small danger" onClick={() => safe(() => api.removePlugin(plugin.name), '已删除')}>删除</button></div></div>
          ))}</div>
        </Card>
      )}
    </div>
  )
}

function McpPage({ api, notify }: PageProps) {
  const { data, error, reload } = useLoad(() => api.mcpServers(), [])
  const [name, setName] = useState(''); const [command, setCommand] = useState('')
  return (
    <div className="page">
      <PageHeader title="MCP" subtitle="MCP 服务器与工具" actions={<button className="secondary" onClick={() => void reload()}>刷新</button>} />
      <Card title="添加 MCP 服务器"><div className="row gap wrap">
        <input placeholder="名称" value={name} onChange={(e) => setName(e.target.value)} />
        <input placeholder="命令（stdio）" value={command} onChange={(e) => setCommand(e.target.value)} />
        <button onClick={async () => { try { await api.addMcp({ name, command, args: [] }); setName(''); setCommand(''); await reload() } catch (err: any) { notify(err.message) } }}>添加</button>
      </div></Card>
      {error && <div className="error">{error}</div>}
      <pre>{short(data?.servers || data || [], 5000)}</pre>
    </div>
  )
}

function ConnectionsPage({ api, notify }: PageProps) {
  const { data, error, reload } = useLoad(() => api.connectorCatalog(), [])
  const [selected, setSelected] = useState('linear')
  const [authUrl, setAuthUrl] = useState(''); const [stateToken, setStateToken] = useState('')
  const [code, setCode] = useState(''); const [callbackState, setCallbackState] = useState('')
  const [status, setStatus] = useState('')
  const start = async () => {
    try {
      const res = await api.connectorOAuthStart(selected)
      setAuthUrl(res.authorization_url || '')
      setStateToken(res.state || '')
      setCallbackState(res.state || '')
      setStatus(res.authorization_url ? '已生成一次性 state，请在浏览器完成授权后粘贴授权码' : '未返回授权地址')
    } catch (err: any) { setStatus(`OAuth 启动失败：${err.message}`) }
  }
  const finish = async () => {
    try {
      const res = await api.connectorOAuthCallback(selected, code, callbackState)
      setStatus(res.connected ? 'OAuth 授权成功，token 已以 0600 保存' : '授权失败')
      setCode('')
      await reload()
    } catch (err: any) { setStatus(`OAuth 回调失败：${err.message}`) }
  }
  return (
    <div className="page">
      <PageHeader title="连接器" subtitle="应用连接、连接器目录与 OAuth 授权" actions={<button className="secondary" onClick={() => void reload()}>刷新</button>} />
      {error && <div className="error">{error}</div>}
      <div className="grid-2">{(data?.connectors || []).map((item: any) => (
        <Card key={item.id} title={`${item.name} · ${item.connected ? '已连接' : item.enabled ? '已启用' : '未连接'}`}>
          <div className="muted">{item.description}</div>
          <div className="row gap wrap">
            <button className="small" onClick={async () => { try { await api.toggleConnector(item.id, !item.enabled); await reload() } catch (err: any) { notify(err.message) } }}>{item.enabled ? '停用' : '启用'}</button>
            <button className="small secondary" onClick={() => { setSelected(item.id); setStatus('') }}>选择 OAuth</button>
          </div>
        </Card>
      ))}</div>
      <Card title="连接器 OAuth 授权">
        <div className="row gap wrap">
          <label>连接器<select value={selected} onChange={(e) => setSelected(e.target.value)}>
            <option value="linear">Linear</option><option value="notion">Notion</option>
            <option value="tencent_docs">腾讯文档</option><option value="tencent_meeting">腾讯会议</option>
          </select></label>
          <button onClick={start}>开始 OAuth 授权</button>
          <button className="secondary" onClick={() => navigator.clipboard?.writeText(authUrl)} disabled={!authUrl}>复制授权地址</button>
        </div>
        {authUrl && <div className="kv"><span>授权地址</span><code>{authUrl}</code></div>}
        {stateToken && <div className="kv"><span>state</span><code>{stateToken}</code></div>}
        <div className="row gap wrap">
          <input placeholder="回调地址 redirect_uri" defaultValue="http://127.0.0.1:8765/oauth/callback" />
          <input placeholder="授权码" value={code} onChange={(e) => setCode(e.target.value)} />
          <input placeholder="state" value={callbackState} onChange={(e) => setCallbackState(e.target.value)} />
          <button onClick={finish} disabled={!code || !callbackState}>完成授权回调</button>
        </div>
        {status && <div className="muted">{status}</div>}
      </Card>
    </div>
  )
}

function GatewayPage({ api, notify }: PageProps) {
  const { data, error, reload } = useLoad(() => api.gateway(), [])
  const [remote, setRemote] = useState<any>(null)
  const [code, setCode] = useState(''); const [devices, setDevices] = useState<any[]>([])
  const [token, setToken] = useState(''); const [messages, setMessages] = useState<any[]>([])
  const [platform, setPlatform] = useState('telegram'); const [pairCode, setPairCode] = useState('')
  const loadRemote = async () => {
    try { const res = await api.remoteDevices(); setDevices(res.devices || []) } catch (err: any) { notify(err.message) }
  }
  useEffect(() => { void loadRemote() }, [])
  return (
    <div className="page">
      <PageHeader title="网关" subtitle="IM 网关状态、配对与远程设备" actions={<button className="secondary" onClick={() => void reload()}>刷新</button>} />
      {error && <div className="error">{error}</div>}
      <Card title="网关状态"><pre>{short(data?.status || data, 3000)}</pre></Card>
      <Card title="配对">
        <div className="row gap wrap">
          <input value={platform} onChange={(e) => setPlatform(e.target.value)} placeholder="平台（telegram 等）" />
          <input value={pairCode} onChange={(e) => setPairCode(e.target.value)} placeholder="配对码" />
          <button onClick={async () => { try { await api.pairApprove(platform, pairCode); setPairCode(''); await reload() } catch (err: any) { notify(err.message) } }}>批准配对</button>
        </div>
      </Card>
      <Card title="远程连接" actions={<button className="secondary" onClick={loadRemote}>刷新设备</button>}>
        <div className="row gap wrap">
          <button onClick={async () => { try { const res = await api.remotePairStart('desktop'); setCode(res.code || '') } catch (err: any) { notify(err.message) } }}>生成配对码</button>
          {code && <code className="pair-code">{code}</code>}
        </div>
        <div className="muted">设备配对完成后，远程客户端使用设备 token 访问 /remote/client/messages</div>
        <div className="list">{devices.map((device: any) => (
          <div className="list-row" key={device.id}><div><strong>{device.name || device.id}</strong><div className="muted">{device.id} · {device.revoked ? '已撤销' : '有效'}</div></div>
            <button className="small danger" onClick={async () => { try { await api.remoteRevoke(device.id); await loadRemote() } catch (err: any) { notify(err.message) } }}>清除配对</button></div>
        ))}</div>
      </Card>
      <Card title="远程消息">
        <div className="row gap wrap">
          <input placeholder="设备 token" value={token} onChange={(e) => setToken(e.target.value)} />
          <button onClick={async () => { try { const res = await api.remoteClientMessages(token); setMessages(res.messages || []) } catch (err: any) { notify(err.message) } }}>拉取远程消息</button>
          <button className="secondary" onClick={async () => { try { const res = await api.remoteClientStatus(token); notify(`设备 ${res.device?.name || res.device?.id} · 待处理 ${res.messages_pending ?? 0}`) } catch (err: any) { notify(err.message) } }}>远程客户端状态</button>
        </div>
        <div className="list">{messages.map((message: any) => (
          <div className="list-row" key={message.id}><div><strong>{message.device_id}</strong><div className="muted">{message.text}</div></div></div>
        ))}</div>
      </Card>
    </div>
  )
}

function ModelsPage({ api }: PageProps) {
  const { data, error, reload } = useLoad(async () => ({ models: await api.models(), providers: await api.providers() }), [])
  return (
    <div className="page">
      <PageHeader title="模型" subtitle="Providers 与模型配置" actions={<button className="secondary" onClick={() => void reload()}>刷新</button>} />
      {error && <div className="error">{error}</div>}
      <div className="grid-2">
        <Card title="当前模型"><pre>{short(data?.models, 3000)}</pre></Card>
        <Card title="Providers"><pre>{short(data?.providers, 5000)}</pre></Card>
      </div>
    </div>
  )
}

function ConfigPage({ api, notify }: PageProps) {
  const { data, error, reload } = useLoad(() => api.config(), [])
  const [key, setKey] = useState(''); const [value, setValue] = useState('')
  return (
    <div className="page">
      <PageHeader title="配置" subtitle="home 配置读写" actions={<button className="secondary" onClick={() => void reload()}>刷新</button>} />
      {error && <div className="error">{error}</div>}
      <Card title="设置配置项"><div className="row gap wrap">
        <input placeholder="key（支持点路径）" value={key} onChange={(e) => setKey(e.target.value)} />
        <input placeholder="value（JSON 或文本）" value={value} onChange={(e) => setValue(e.target.value)} />
        <button onClick={async () => {
          try {
            let parsed: any = value
            try { parsed = JSON.parse(value) } catch { /* text */ }
            await api.setConfig(key, parsed); notify('已保存配置'); await reload()
          } catch (err: any) { notify(err.message) }
        }}>保存</button>
      </div></Card>
      <pre>{short(data, 8000)}</pre>
    </div>
  )
}

function ReviewsPage({ api, notify }: PageProps) {
  const { data, error, reload } = useLoad(async () => ({ reviews: await api.reviews(), worktrees: await api.worktrees() }), [])
  const [branch, setBranch] = useState(''); const [path, setPath] = useState('')
  return (
    <div className="page">
      <PageHeader title="审阅" subtitle="PR/MR 与 Worktree" actions={<button className="secondary" onClick={() => void reload()}>刷新</button>} />
      {error && <div className="error">{error}</div>}
      <Card title="创建 worktree"><div className="row gap wrap">
        <input placeholder="分支名" value={branch} onChange={(e) => setBranch(e.target.value)} />
        <input placeholder="路径（仓库父目录内）" value={path} onChange={(e) => setPath(e.target.value)} />
        <button onClick={async () => { try { await api.createWorktree(branch, path); notify('已创建 worktree'); await reload() } catch (err: any) { notify(err.message) } }}>创建 worktree</button>
      </div></Card>
      <div className="grid-2">
        <Card title="代码审阅"><pre>{short(data?.reviews, 5000)}</pre></Card>
        <Card title="Worktrees"><pre>{short(data?.worktrees, 5000)}</pre></Card>
      </div>
    </div>
  )
}

function SettingsPage({ config, theme, setTheme }: PageProps & { theme: string; setTheme: (v: string) => void }) {
  return (
    <div className="page">
      <PageHeader title="设置" subtitle="外观、运行平台与本地后端" />
      <div className="grid-2">
        <Card title="外观">
          <div className="row gap"><button className={theme === 'dark' ? 'active' : 'secondary'} onClick={() => setTheme('dark')}>深色</button>
            <button className={theme === 'light' ? 'active' : 'secondary'} onClick={() => setTheme('light')}>浅色</button></div>
        </Card>
        <Card title="运行信息"><pre>{short(config, 2000)}</pre></Card>
      </div>
      <Card title="跨平台桌面架构">
        <p>本桌面端使用 Electron + React/TypeScript 渲染层，通过本地 HTTP 后端（desktop_backend）通信；同一套代码可在 macOS、Linux、Windows 上构建和运行。</p>
        <p className="muted">旧版 SwiftUI 应用保留为 macOS legacy 可选实现。</p>
      </Card>
    </div>
  )
}

function ReadOnlyPage({ api, notify, title, subtitle, loader }: PageProps & { title: string; subtitle: string; loader: () => Promise<any> }) {
  const { data, error, reload } = useLoad(loader, [])
  return (
    <div className="page">
      <PageHeader title={title} subtitle={subtitle} actions={<button className="secondary" onClick={() => { void reload(); notify('已刷新') }}>刷新</button>} />
      {error && <div className="error">{error}</div>}
      <pre>{short(data, 8000)}</pre>
    </div>
  )
}

export default function App() {
  const [config, setConfig] = useState<DesktopConfig | null>(null)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')
  useEffect(() => {
    getDesktopConfig().then(setConfig).catch((err: any) => setError(String(err?.message || err)))
  }, [])
  const notify = (message: string) => {
    setToast(message)
    window.setTimeout(() => setToast(''), 3000)
  }
  if (error) return <div className="boot-error">配置加载失败：{error}</div>
  if (!config) return <div className="boot">Fish Harness 正在启动…</div>
  const api = new FishAPI(config.baseUrl, config.token)
  return (
    <>
      <Page api={api} config={config} notify={notify} />
      {toast && <div className="toast">{toast}</div>}
    </>
  )
}
