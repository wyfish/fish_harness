import { Component, lazy, Suspense, useDeferredValue, useEffect, useMemo, useRef, useState, type ErrorInfo, type ReactNode } from 'react'
import { FishAPI, getDesktopConfig, type DesktopConfig } from './api'
import Chat from './Chat'
import { Badge, Card, DialogHost, Empty, PageHeader, Pre, Skeleton, Stat, confirmDanger, promptText, type Notify } from './ui'

const AgentsPage = lazy(() => import('./pages/Agents'))
const WorkspacesPage = lazy(() => import('./pages/Workspaces'))
const CronPage = lazy(() => import('./pages/Cron'))
const MarketPage = lazy(() => import('./pages/Market'))
const McpPage = lazy(() => import('./pages/Mcp'))
const ConnectionsPage = lazy(() => import('./pages/Connections'))
const GatewayPage = lazy(() => import('./pages/Gateway'))
const ModelsPage = lazy(() => import('./pages/Models'))
const ConfigPage = lazy(() => import('./pages/Config'))
const LibraryPage = lazy(() => import('./pages/Library'))
const SettingsPage = lazy(() => import('./pages/Settings'))

type PageId = 'chat' | 'overview' | 'sessions' | 'agents' | 'connections' | 'market' | 'library'
  | 'cron' | 'workspaces' | 'mcp' | 'gateway' | 'models' | 'config' | 'settings'

const PRIMARY_NAV: { id: PageId; label: string; icon: string; hint: string }[] = [
  { id: 'chat', label: '对话', icon: '✦', hint: '流式对话、工具审批与侧栏协作' },
  { id: 'agents', label: '智能体', icon: '◎', hint: 'Agent 人格、工具与分区' },
  { id: 'connections', label: '连接', icon: '⌘', hint: '应用账号、消息平台与连接器' },
  { id: 'market', label: '技能与插件', icon: '✧', hint: '技能与插件管理、Git 安装' },
  { id: 'library', label: '资源库', icon: '▤', hint: '会话图片、文件与链接' },
  { id: 'cron', label: '例行任务', icon: '◷', hint: '例行任务、模板、日志与运行结果' },
]

const SECONDARY_NAV: { id: PageId; label: string; icon: string; hint: string }[] = [
  { id: 'overview', label: '概览', icon: '◈', hint: '运行状态与统计' },
  { id: 'sessions', label: '会话', icon: '☰', hint: '全部会话管理' },
  { id: 'workspaces', label: '工作区', icon: '▣', hint: '工作区与目录管理' },
  { id: 'models', label: '模型', icon: '◇', hint: '模型与 Providers' },
  { id: 'config', label: '配置', icon: '⚙', hint: '类型化配置' },
  { id: 'gateway', label: '网关', icon: '⌁', hint: 'IM 网关与远程设备' },
  { id: 'mcp', label: 'MCP', icon: '⇄', hint: 'MCP 服务器与工具' },
  { id: 'settings', label: '设置', icon: '☼', hint: '配置档案、外观、信任与诊断' },
]

const ALL_NAV = [...PRIMARY_NAV, ...SECONDARY_NAV]

function NavIcon({ id, size = 16 }: { id: string; size?: number }) {
  const common = { width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true }
  switch (id) {
    case 'chat': return <svg {...common}><path d="M4 5h16v11H9l-5 4V5Z" /></svg>
    case 'agents': return <svg {...common}><rect x="5" y="8" width="14" height="11" rx="2" /><path d="M12 4v4M9 13h.01M15 13h.01M9 16h6" /></svg>
    case 'connections': return <svg {...common}><path d="M10 14a4 4 0 0 0 5.7 0l2.3-2.3a4 4 0 0 0-5.7-5.7L11 7" /><path d="M14 10a4 4 0 0 0-5.7 0L6 12.3a4 4 0 0 0 5.7 5.7L13 17" /></svg>
    case 'market': return <svg {...common}><path d="m12 3 2.2 4.8L19 10l-4.8 2.2L12 17l-2.2-4.8L5 10l4.8-2.2L12 3Z" /><path d="m19 16 .8 1.7L21.5 19l-1.7.8L19 21.5l-.8-1.7L16.5 19l1.7-1.3L19 16Z" /></svg>
    case 'library': return <svg {...common}><rect x="4" y="4" width="16" height="16" rx="2" /><path d="m4 16 4-4 4 4 3-3 5 5" /><circle cx="9" cy="9" r="1" /></svg>
    case 'cron': return <svg {...common}><circle cx="12" cy="12" r="8" /><path d="M12 8v4l3 2" /></svg>
    case 'settings': return <svg {...common}><circle cx="12" cy="12" r="3" /><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M18.4 5.6 17 7M7 17l-1.4 1.4" /></svg>
    case 'workspace': return <svg {...common}><path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z" /></svg>
    case 'plus': return <svg {...common}><path d="M12 5v14M5 12h14" /></svg>
    case 'search': return <svg {...common}><circle cx="11" cy="11" r="6" /><path d="m16 16 4 4" /></svg>
    case 'chevron_down': return <svg {...common}><path d="m6 9 6 6 6-6" /></svg>
    case 'chevron_right': return <svg {...common}><path d="m9 6 6 6-6 6" /></svg>
    case 'more': return <svg {...common}><circle cx="5" cy="12" r="1" /><circle cx="12" cy="12" r="1" /><circle cx="19" cy="12" r="1" /></svg>
    case 'new_chat': return <svg {...common}><path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" /></svg>
    case 'brand': return <svg {...common}><path d="M3 12c3-4.5 8-5.5 12-3.5L20 5v14l-5-3.5C11 17.5 6 16.5 3 12Z" /><circle cx="8" cy="11.2" r=".8" fill="currentColor" stroke="none" /></svg>
    default: return <svg {...common}><circle cx="12" cy="12" r="7" /></svg>
  }
}


class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state: { error: Error | null } = { error: null }
  static getDerivedStateFromError(error: Error) { return { error } }
  componentDidCatch(error: Error, info: ErrorInfo) { console.error('Fish Harness render error', error, info) }
  render() {
    if (this.state.error) {
      return (
        <div className="boot-error" role="alert">
          <div>
            <h1>界面出现错误</h1>
            <p className="muted small">{this.state.error.message}</p>
            <button onClick={() => window.location.reload()}>重新加载</button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}

export default function App() {
  const [config, setConfig] = useState<DesktopConfig | null>(null)
  const [bootError, setBootError] = useState('')
  const [toast, setToast] = useState<{ message: string; action?: { label: string; run: () => void | Promise<void> } } | null>(null)
  useEffect(() => {
    getDesktopConfig().then(setConfig).catch((err: any) => setBootError(String(err?.message || err)))
  }, [])
  useEffect(() => {
    if (config) document.documentElement.dataset.platform = config.platform
  }, [config])
  const notify: Notify = (message, action) => {
    setToast({ message, action })
    window.setTimeout(() => setToast(null), action ? 6000 : 3200)
  }
  if (bootError) return <div className="boot-error">配置加载失败：{bootError}</div>
  if (!config) return <div className="boot">Fish Harness 正在启动…</div>
  const api = new FishAPI(config.baseUrl, config.token)
  return (
    <ErrorBoundary>
      <Shell api={api} config={config} notify={notify} />
      {toast && (
        <div className="toast" role="status" aria-live="polite" aria-atomic="true">
          <span>{toast.message}</span>
          {toast.action && <button className="toast-action" onClick={() => { void toast.action?.run(); setToast(null) }}>{toast.action.label}</button>}
        </div>
      )}
      <DialogHost />
    </ErrorBoundary>
  )
}

function Shell({ api, config, notify }: { api: FishAPI; config: DesktopConfig; notify: Notify }) {
  const [page, setPage] = useState<PageId>(() => {
    const queryPage = new URLSearchParams(window.location.search).get('page')
    if (queryPage && ALL_NAV.some((item) => item.id === queryPage)) return queryPage as PageId
    return (localStorage.getItem('fish.page') as PageId) || 'chat'
  })
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [overview, setOverview] = useState<any>(null)
  const [doctor, setDoctor] = useState<any>(null)
  const [sessions, setSessions] = useState<any[]>([])
  const [workspaces, setWorkspaces] = useState<any[]>([])
  const [theme, setThemeState] = useState(() => localStorage.getItem('fish.theme.v2') || 'light')
  const [fontScale, setFontScaleState] = useState(() => Number(localStorage.getItem('fish.fontScale') || 1))
  const [navQuery, setNavQuery] = useState('')
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})
  const [paletteOpen, setPaletteOpen] = useState(false)
  const [paletteQuery, setPaletteQuery] = useState('')
  const [openSessionRequest, setOpenSessionRequest] = useState<{ id: string; nonce: number } | null>(null)
  const [newChatNonce, setNewChatNonce] = useState(0)
  const [backendOffline, setBackendOffline] = useState(false)
  const paletteInputRef = useRef<HTMLInputElement | null>(null)

  useEffect(() => {
    const media = window.matchMedia?.('(prefers-color-scheme: dark)')
    const apply = () => {
      const resolved = theme === 'system' ? (media?.matches ? 'dark' : 'light') : theme
      document.documentElement.dataset.theme = resolved
    }
    apply()
    localStorage.setItem('fish.theme.v2', theme)
    media?.addEventListener?.('change', apply)
    return () => media?.removeEventListener?.('change', apply)
  }, [theme])
  useEffect(() => {
    document.documentElement.style.setProperty('--font-scale', String(fontScale))
    localStorage.setItem('fish.fontScale', String(fontScale))
  }, [fontScale])
  useEffect(() => {
    const handler = (action: string) => {
      if (action === 'settings') navigate('settings')
      else if (action === 'new-chat') { setPage('chat'); setNewChatNonce((n) => n + 1) }
      else if (action === 'toggle-sidebar') {
        if (window.innerWidth >= 1024) setSidebarCollapsed((value) => !value)
        else setSidebarOpen((value) => !value)
      }
    }
    window.fishDesktop?.onMenu?.(handler)
    return () => { window.fishDesktop?.offMenu?.() }
  }, [])

  useEffect(() => {
    localStorage.setItem('fish.page', page)
  }, [page])
  useEffect(() => {
    document.documentElement.dataset.sidebarCollapsed = sidebarCollapsed ? 'true' : 'false'
  }, [sidebarCollapsed])

  useEffect(() => {
    const onResize = () => { if (window.innerWidth >= 1024) setSidebarOpen(false) }
    window.addEventListener('resize', onResize)
    onResize()
    return () => window.removeEventListener('resize', onResize)
  }, [])

  const refreshAll = async () => {
    try {
      const [o, d, s, w] = await Promise.all([api.overview(), api.doctor(), api.sessions(), api.workspaces()])
      setOverview(o); setDoctor(d); setSessions(s || []); setWorkspaces(w || [])
      setBackendOffline(false)
      window.__FISH_READY__ = true
    } catch (err: any) { setBackendOffline(true); notify(`本地后端不可用：${err.message}`) }
  }
  useEffect(() => { void refreshAll(); const timer = window.setInterval(() => { void refreshAll() }, 15000); return () => window.clearInterval(timer) }, [])

  const navigate = (next: string) => {
    setPage(next as PageId)
    setSidebarOpen(false)
    setPaletteOpen(false)
  }

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const mod = event.metaKey || event.ctrlKey
      if (mod && event.key.toLowerCase() === 'k') {
        event.preventDefault(); setPaletteOpen(true); setPaletteQuery('')
        window.setTimeout(() => paletteInputRef.current?.focus(), 30)
      } else if (mod && event.key.toLowerCase() === 'n') {
        event.preventDefault(); setPage('chat'); setNewChatNonce((n) => n + 1)
      } else if (mod && event.key === ',') {
        event.preventDefault(); navigate('settings')
      } else if (event.key === 'Escape') {
        setPaletteOpen(false); setSidebarOpen(false)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const addWorkspace = async () => {
    let directory = ''
    if (window.fishDesktop?.selectDirectory) {
      directory = await window.fishDesktop.selectDirectory({ title: '选择工作区目录' }) || ''
    } else {
      directory = await promptText({ title: '添加工作区', label: '工作区目录绝对路径', placeholder: '/Users/…', required: true }) || ''
    }
    if (!directory) return
    const defaultName = directory.split(/[\\/]/).filter(Boolean).pop() || '工作区'
    const name = await promptText({ title: '工作区名称', label: '名称', defaultValue: defaultName, required: true, confirmLabel: '添加' })
    if (!name?.trim()) return
    try {
      await api.createWorkspace(name.trim(), directory)
      notify(`已添加工作区：${name.trim()}`)
      await refreshAll()
    } catch (err: any) { notify(`添加工作区失败：${err.message}`) }
  }

  const primaryVisible = useMemo(() => PRIMARY_NAV.filter((item) => !navQuery.trim() || item.label.includes(navQuery.trim()) || item.id.includes(navQuery.trim().toLowerCase())), [navQuery])
  const paletteItems = useMemo(() => {
    const needle = paletteQuery.trim().toLowerCase()
    const pages = ALL_NAV.filter((item) => !needle || `${item.label} ${item.id} ${item.hint}`.toLowerCase().includes(needle))
      .map((item) => ({ label: `打开：${item.label}`, hint: item.hint, run: () => navigate(item.id) }))
    const actions = [
      { label: '新建对话', hint: '开始一段新的对话', run: () => { setPage('chat'); setNewChatNonce((n) => n + 1); setPaletteOpen(false) } },
      { label: '添加工作区…', hint: '选择目录并注册为工作区', run: () => { void addWorkspace(); setPaletteOpen(false) } },
      { label: '切换主题（深色 / 浅色）', hint: '当前：' + theme, run: () => { setThemeState(theme === 'dark' ? 'light' : 'dark'); setPaletteOpen(false) } },
      { label: '刷新全部数据', hint: '重新加载概览、会话与工作区', run: () => { void refreshAll(); setPaletteOpen(false) } },
    ].filter((item) => !needle || `${item.label} ${item.hint}`.toLowerCase().includes(needle))
    return [...pages, ...actions]
  }, [paletteQuery, theme])

  const sessionsByWorkspace = useMemo(() => {
    const active = sessions.filter((row) => !row.archived)
    const map = new Map<string, any[]>()
    for (const row of active) {
      const key = row.workspace_id && workspaces.some((ws) => ws.id === row.workspace_id) ? row.workspace_id : 'ungrouped'
      if (!map.has(key)) map.set(key, [])
      map.get(key)!.push(row)
    }
    for (const rows of map.values()) rows.sort((a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned)) || String(b.updated_at || '').localeCompare(String(a.updated_at || '')))
    return map
  }, [sessions, workspaces])

  const openSession = (id: string) => {
    setOpenSessionRequest({ id, nonce: Date.now() })
    setPage('chat'); setSidebarOpen(false)
  }

  const newSessionInWorkspace = async (workspace: any) => {
    try {
      const row = await api.createSession({ title: '新对话', workspace_id: workspace.id })
      await refreshAll(); openSession(row.id)
    } catch (err: any) { notify(err.message) }
  }

  const workspaceMenu = async (workspace: any, action: 'new' | 'rename' | 'manage' | 'delete') => {
    if (action === 'new') { await newSessionInWorkspace(workspace); return }
    if (action === 'manage') { navigate('workspaces'); return }
    if (action === 'rename') {
      const name = await promptText({ title: '重命名工作区', label: '工作区名称', defaultValue: workspace.name, required: true, confirmLabel: '重命名' })
      if (!name?.trim()) return
      try { await api.renameWorkspace(workspace.slug || workspace.id, name.trim()); notify('已重命名工作区'); await refreshAll() } catch (err: any) { notify(err.message) }
      return
    }
    if (action === 'delete') {
      if (!(await confirmDanger(`删除工作区 ${workspace.name}？会话不会删除，只会变为未分组。`, '删除工作区'))) return
      try { await api.deleteWorkspace(workspace.slug || workspace.id); notify('已删除工作区'); await refreshAll() } catch (err: any) { notify(err.message) }
    }
  }

  const ungrouped = sessionsByWorkspace.get('ungrouped') || []

  return (
    <div className={`shell ${sidebarOpen ? 'sidebar-open' : ''}`}>
      <button className="sidebar-reveal" aria-label={sidebarCollapsed ? '显示侧栏' : '打开导航'} onClick={() => { setSidebarOpen(true); setSidebarCollapsed(false) }}>☰</button>
      <div className="sidebar-scrim" onClick={() => setSidebarOpen(false)} />
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><NavIcon id="brand" size={18} /></div>
          <div>
            <strong>Fish Harness</strong>
            <span>Agent</span>
          </div>
          <button className="brand-palette" onClick={() => { setPaletteOpen(true); setPaletteQuery('') }} title="命令面板 (⌘K)" aria-label="命令面板"><NavIcon id="search" size={15} /><span>⌘K</span></button>
        </div>
        <button className="sidebar-new-chat" onClick={() => { navigate('chat'); setNewChatNonce((n) => n + 1) }} title="新建对话 (⌘N)">
          <NavIcon id="new_chat" size={16} /><span>新建对话</span><kbd>⌘N</kbd>
        </button>
        <input className="search" aria-label="搜索页面" placeholder="搜索页面…" value={navQuery} onChange={(e) => setNavQuery(e.target.value)} />
        <nav className="primary-nav" aria-label="主导航">
          {primaryVisible.map((item) => (
            <button key={item.id} className={`nav-item ${page === item.id ? 'active' : ''}`} onClick={() => navigate(item.id)} title={item.hint} aria-current={page === item.id ? 'page' : undefined} aria-label={item.label}>
              <span className="nav-icon"><NavIcon id={item.id} /></span>
              <span className="grow">{item.label}</span>
              {item.id === 'cron' && (overview?.cron_jobs ?? 0) > 0 && <span className="nav-count">{overview.cron_jobs}</span>}
              {item.id === 'library' && (overview?.library_items ?? 0) > 0 && <span className="nav-count">{overview.library_items}</span>}
            </button>
          ))}
        </nav>
        <div className="workspace-browser" aria-label="工作区">
          <div className="workspace-head">
            <span className="workspace-title">工作区</span>
            <button className="workspace-add" onClick={() => void addWorkspace()} title="添加工作区" aria-label="添加工作区"><NavIcon id="plus" size={14} /></button>
          </div>
          <div className="workspace-list">
            {!workspaces.length && (
              <div className="workspace-empty">
                <div className="muted small">还没有工作区</div>
                <button className="small secondary workspace-empty-cta" onClick={() => void addWorkspace()}>新建工作区…</button>
              </div>
            )}
            {workspaces.map((workspace: any) => {
              const isOpen = expanded[workspace.id] !== false
              const rows = sessionsByWorkspace.get(workspace.id) || []
              return (
                <div key={workspace.id} className="workspace-node">
                  <div className="workspace-row">
                    <button className="workspace-toggle" onClick={() => setExpanded((prev) => ({ ...prev, [workspace.id]: !isOpen }))} aria-label="展开/折叠工作区"><NavIcon id={isOpen ? 'chevron_down' : 'chevron_right'} size={12} /></button>
                    <span className="workspace-icon"><NavIcon id="workspace" size={14} /></span>
                    <button className="workspace-name" onClick={() => void api.useWorkspace(workspace.slug || workspace.id).then(() => { notify(`当前工作区：${workspace.name}`); return refreshAll() }).catch((err: any) => notify(err.message))} title={workspace.primary_path}>{workspace.name}</button>
                    <span className="workspace-count">{rows.length}</span>
                    <button className="workspace-action" title="在工作区新建对话" aria-label={`在工作区 ${workspace.name} 新建对话`} onClick={() => void workspaceMenu(workspace, 'new')}><NavIcon id="plus" size={13} /></button>
                    <details className="workspace-menu">
                      <summary title="工作区菜单" aria-label={`工作区 ${workspace.name} 菜单`}><NavIcon id="more" size={14} /></summary>
                      <div className="menu-pop">
                        <button onClick={() => void workspaceMenu(workspace, 'new')}>新建对话</button>
                        <button onClick={() => void workspaceMenu(workspace, 'rename')}>重命名工作区</button>
                        <button onClick={() => void workspaceMenu(workspace, 'manage')}>在工作区设置中管理</button>
                        <button className="danger" onClick={() => void workspaceMenu(workspace, 'delete')}>删除工作区</button>
                      </div>
                    </details>
                  </div>
                  {isOpen && (
                    <div className="workspace-sessions">
                      {rows.map((row: any) => (
                        <button key={row.id} className={`workspace-session ${openSessionRequest?.id === row.id ? 'active' : ''}`} onClick={() => openSession(row.id)} title={row.title || row.id}>
                          <span>{row.pinned ? '📌 ' : ''}{row.title || '未命名会话'}</span>
                          {row.unread && <span className="unread-dot" />}
                        </button>
                      ))}
                      {!rows.length && <div className="muted small workspace-empty">暂无会话</div>}
                    </div>
                  )}
                </div>
              )
            })}
            {ungrouped.length > 0 && (
              <div className="workspace-node">
                <div className="workspace-row">
                  <button className="workspace-toggle" onClick={() => setExpanded((prev) => ({ ...prev, ungrouped: prev.ungrouped === false ? true : false }))}><NavIcon id={expanded.ungrouped !== false ? 'chevron_down' : 'chevron_right'} size={12} /></button>
                  <span className="workspace-icon"><NavIcon id="workspace" size={14} /></span>
                  <span className="workspace-name static">未分组</span>
                  <span className="workspace-count">{ungrouped.length}</span>
                </div>
                {expanded.ungrouped !== false && (
                  <div className="workspace-sessions">
                    {ungrouped.map((row: any) => (
                      <button key={row.id} className={`workspace-session ${openSessionRequest?.id === row.id ? 'active' : ''}`} onClick={() => openSession(row.id)} title={row.title || row.id}>
                        <span>{row.pinned ? '📌 ' : ''}{row.title || '未命名会话'}</span>
                        {row.unread && <span className="unread-dot" />}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
        <div className="sidebar-foot">
          <button className="nav-item settings-entry" onClick={() => navigate('settings')} aria-current={page === 'settings' ? 'page' : undefined}>
            <span className="nav-icon"><NavIcon id="settings" /></span><span>设置</span>
          </button>
          <div className="backend-line"><span className="status-dot" /> 本地后端 127.0.0.1</div>
        </div>
      </aside>
      {backendOffline && (
        <div className="offline-banner" role="alert">
          <span>本地后端暂不可用，正在自动重试…</span>
          <button className="small secondary" onClick={() => void refreshAll()}>立即重试</button>
        </div>
      )}
      <main className={`main ${page === 'chat' ? 'main-chat' : ''}`} data-page={page}>
        <Suspense fallback={<div className="page-loading" role="status" aria-live="polite">正在加载页面…</div>}>
        {page === 'chat' && <Chat api={api} config={config} notify={notify} overview={overview} doctor={doctor} workspaces={workspaces} sessions={sessions}
          refreshAll={refreshAll} onOpenPage={navigate} openSessionRequest={openSessionRequest} newChatNonce={newChatNonce} />}
        {page === 'overview' && <OverviewPage api={api} overview={overview} doctor={doctor} refreshAll={refreshAll} onOpenPage={navigate} />}
        {page === 'sessions' && <SessionsPage api={api} sessions={sessions} refreshAll={refreshAll} notify={notify} onOpenSession={openSession} />}
        {page === 'agents' && <AgentsPage api={api} notify={notify} onChanged={refreshAll} />}
        {page === 'connections' && <ConnectionsPage api={api} notify={notify} />}
        {page === 'market' && <MarketPage api={api} notify={notify} onChanged={refreshAll} />}
        {page === 'library' && <LibraryPage api={api} notify={notify} />}
        {page === 'cron' && <CronPage api={api} notify={notify} onChanged={refreshAll} />}
        {page === 'workspaces' && <WorkspacesPage api={api} notify={notify} onChanged={refreshAll} />}
        {page === 'models' && <ModelsPage api={api} notify={notify} onChanged={refreshAll} />}
        {page === 'config' && <ConfigPage api={api} notify={notify} onChanged={refreshAll} />}
        {page === 'gateway' && <GatewayPage api={api} notify={notify} />}
        {page === 'mcp' && <McpPage api={api} notify={notify} />}
        {page === 'settings' && <SettingsPage api={api} config={config} notify={notify} theme={theme} setTheme={setThemeState}
          fontScale={fontScale} setFontScale={(value) => setFontScaleState(value)} onOpenPage={navigate} onChanged={refreshAll} />}
        </Suspense>
      </main>
      <footer className="status-bar" aria-live="polite">
        <span title="当前工作目录">📁 {overview?.cwd || '—'}</span>
        <span className="status-wide">审批: {{ 'on-request': '按需审批', 'never': '从不审批', 'auto': '自动审批' }[String(doctor?.approval_policy || '')] || doctor?.approval_policy || '—'}</span>
        <span className="status-wide">{{ 'workspace-write': '工作区可写', 'read-only': '只读', 'danger-full-access': '完全访问' }[String(doctor?.permission_mode || '')] || doctor?.permission_mode || '—'}</span>
        <span className="status-wide">模型: {overview?.provider || '—'}:{overview?.model || '—'}</span>
        <span>v{config.version}</span>
        <span className="spacer" />
      </footer>
      {paletteOpen && (
        <div className="palette-scrim" onClick={() => setPaletteOpen(false)}>
          <div className="palette" role="dialog" aria-modal="true" aria-label="命令面板" onClick={(e) => e.stopPropagation()}>
            <input ref={paletteInputRef} aria-label="搜索页面或动作" placeholder="搜索页面或动作…（Esc 关闭）" value={paletteQuery} onChange={(e) => setPaletteQuery(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter' && paletteItems[0]) paletteItems[0].run() }} />
            <div className="palette-list">
              {paletteItems.map((item, index) => (
                <button key={`${item.label}-${index}`} className="palette-item" onClick={item.run}>
                  <span>{item.label}</span><span className="muted small">{item.hint}</span>
                </button>
              ))}
              {!paletteItems.length && <div className="muted small pad">没有匹配项</div>}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function OverviewPage({ api, overview, doctor, refreshAll, onOpenPage }: { api: FishAPI; overview: any; doctor: any; refreshAll: () => Promise<void>; onOpenPage: (page: string) => void }) {
  const [context, setContext] = useState<any>(null)
  useEffect(() => { api.contextReport().then(setContext).catch(() => null) }, [])
  return (
    <div className="page">
      <PageHeader title="概览" subtitle="Fish Harness 本地运行时状态" actions={<button className="secondary" onClick={() => void refreshAll()}>刷新</button>} />
      <div className="stat-grid">
        {[['会话', overview?.sessions], ['智能体', overview?.agents], ['工作区', overview?.workspaces], ['技能', overview?.skills],
          ['插件', overview?.plugins], ['MCP', overview?.mcp_servers], ['定时任务', overview?.cron_jobs], ['网关路由', overview?.gateway_routes]].map(([label, value]) => (
          <Stat key={String(label)} label={String(label)} value={value} />
        ))}
      </div>
      <div className="grid-2">
        <Card title="当前模型"><Pre value={{ provider: overview?.provider, model: overview?.model, cwd: overview?.cwd, home: overview?.home, profile: overview?.profile }} limit={2000} /></Card>
        <Card title="Doctor"><Pre value={doctor} limit={3000} /></Card>
      </div>
      <Card title="上下文与快速入口">
        <div className="row gap wrap">
          <button className="secondary" onClick={() => onOpenPage('models')}>模型与提供商</button>
          <button className="secondary" onClick={() => onOpenPage('config')}>配置</button>
          <button className="secondary" onClick={() => onOpenPage('workspaces')}>工作区</button>
          <button className="secondary" onClick={() => onOpenPage('settings')}>设置与诊断</button>
        </div>
        <Pre value={context} limit={3000} />
      </Card>
    </div>
  )
}

function SessionsPage({ api, sessions, refreshAll, notify, onOpenSession }: { api: FishAPI; sessions: any[]; refreshAll: () => Promise<void>; notify: Notify; onOpenSession: (id: string) => void }) {
  const [all, setAll] = useState(true)
  const [query, setQuery] = useState('')
  const deferredQuery = useDeferredValue(query)
  const [rows, setRows] = useState<any[]>(sessions)
  const [loading, setLoading] = useState(true)
  useEffect(() => { setRows(sessions) }, [sessions])
  useEffect(() => {
    setLoading(true)
    api.sessions(all).then((data) => setRows(data || [])).catch(() => null).finally(() => setLoading(false))
  }, [all])
  const filtered = rows.filter((row) => !deferredQuery.trim() || `${row.title || ''} ${row.id} ${row.workspace_id || ''}`.toLowerCase().includes(deferredQuery.trim().toLowerCase()))
  const act = async (fn: () => Promise<any>, ok: string) => {
    try { await fn(); notify(ok); await refreshAll(); setRows(await api.sessions(all)) } catch (err: any) { notify(`失败：${err.message}`) }
  }
  const refreshRows = async () => { await refreshAll(); setRows(await api.sessions(all)) }
  const toggleArchive = async (row: any) => {
    try {
      await api.archiveSession(row.id, !row.archived)
      await refreshRows()
      notify(row.archived ? '已取消归档' : '已归档', { label: '撤销', run: async () => { await api.archiveSession(row.id, !!row.archived); await refreshRows() } })
    } catch (err: any) { notify(`失败：${err.message}`) }
  }
  const togglePin = async (row: any) => {
    try {
      await api.pinSession(row.id, !row.pinned)
      await refreshRows()
      notify(row.pinned ? '已取消置顶' : '已置顶', { label: '撤销', run: async () => { await api.pinSession(row.id, !!row.pinned); await refreshRows() } })
    } catch (err: any) { notify(`失败：${err.message}`) }
  }
  return (
    <div className="page">
      <PageHeader title="会话" subtitle="搜索、重命名、分叉、置顶、归档与导出全部会话" actions={
        <>
          <button onClick={() => void act(async () => { const row = await api.createSession({ title: '新会话' }); onOpenSession(row.id) }, '已创建会话')}>新建会话</button>
          <button className="secondary" onClick={() => void refreshRows()}>刷新</button>
          <button className="secondary" onClick={async () => { if (await confirmDanger('归档全部会话？', '全部归档')) void act(() => api.archiveAllSessions(), '已归档全部会话') }}>全部归档</button>
        </>
      } />
      <div className="row gap wrap">
        <input aria-label="搜索会话" placeholder="搜索会话…" value={query} onChange={(e) => setQuery(e.target.value)} />
        <label className="row gap"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> 包含已归档</label>
      </div>
      <div className="list">
        {loading && !filtered.length && <Skeleton rows={4} label="正在加载会话" />}
        {filtered.map((row: any) => (
          <div className="list-row" key={row.id}>
            <div>
              <strong>{row.pinned ? '📌 ' : ''}{row.title || '未命名会话'} {row.archived && <Badge>已归档</Badge>} {row.unread && <Badge tone="warn">未读</Badge>}</strong>
              <div className="muted small">{row.id} · {row.model || '—'} · {row.provider || '—'} · {row.message_count ?? 0} 条消息 · {row.workspace_id || '未分组'}</div>
            </div>
            <div className="row gap wrap">
              <button className="small" onClick={() => onOpenSession(row.id)}>打开</button>
              <button className="small secondary" onClick={async () => { const title = await promptText({ title: '重命名会话', label: '会话标题', defaultValue: row.title || '', required: true, confirmLabel: '重命名' }); if (title?.trim()) void act(() => api.renameSession(row.id, title.trim()), '已重命名') }}>重命名</button>
              <button className="small secondary" onClick={() => void act(async () => { const fork = await api.forkSession(row.id); onOpenSession(fork.id) }, '已分叉')}>分叉</button>
              <button className="small secondary" onClick={() => void togglePin(row)}>{row.pinned ? '取消置顶' : '置顶'}</button>
              <button className="small secondary" onClick={() => void toggleArchive(row)}>{row.archived ? '取消归档' : '归档'}</button>
              <button className="small secondary" onClick={() => void act(async () => {
                const payload = await api.exportSession(row.id)
                const blob = new Blob([payload.markdown || ''], { type: 'text/markdown;charset=utf-8' })
                const link = document.createElement('a')
                link.href = URL.createObjectURL(blob); link.download = payload.filename || `${row.id}.md`; link.click()
                URL.revokeObjectURL(link.href)
              }, '已导出会话')}>导出</button>
              <button className="small danger" onClick={async () => { if (await confirmDanger('删除该会话？', '删除会话')) void act(() => api.deleteSession(row.id), '已删除') }}>删除</button>
            </div>
          </div>
        ))}
        {!filtered.length && <Empty>暂无会话</Empty>}
      </div>
    </div>
  )
}
