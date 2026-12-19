import { useEffect, useMemo, useRef, useState } from 'react'
import type { FishAPI } from './api'
import { confirmDanger, promptText, type Notify } from './ui'

type Props = {
  api: FishAPI
  notify: Notify
  workspaces: any[]
  sessions: any[]
  activeSessionId: string
  onOpenSession: (id: string) => void
  onSessionDeleted: (id: string) => void
  onNewInWorkspace: (workspace: any) => void | Promise<void>
  onRenameWorkspace: (workspace: any) => void | Promise<void>
  onManageWorkspace: (workspace: any) => void
  onDeleteWorkspace: (workspace: any) => void | Promise<void>
  onAddWorkspace: () => void | Promise<void>
  refreshAll: () => Promise<void>
  emptyCtaLabel?: string
  ungroupedLabel?: string
}

type Popover =
  | { kind: 'workspace'; item: any; x: number; y: number }
  | { kind: 'session'; item: any; x: number; y: number }
  | { kind: 'view'; x: number; y: number }

type HoverCard = { kind: 'workspace' | 'session'; item: any; x: number; y: number }

function Svg({ id, size = 14 }: { id: string; size?: number }) {
  const common = { width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true }
  switch (id) {
    case 'workspace': return <svg {...common}><path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z" /></svg>
    case 'folder_open': return <svg {...common}><path d="M3 7a2 2 0 0 1 2-2h5l2 2h6a2 2 0 0 1 2 2v1H3V7Z" /><path d="M3 10h18l-1.6 8.2a2 2 0 0 1-2 1.8H5.6a2 2 0 0 1-2-1.8L3 10Z" /></svg>
    case 'chevron_down': return <svg {...common}><path d="m6 9 6 6 6-6" /></svg>
    case 'chevron_right': return <svg {...common}><path d="m9 6 6 6-6 6" /></svg>
    case 'plus': return <svg {...common}><path d="M12 5v14M5 12h14" /></svg>
    case 'more': return <svg {...common}><circle cx="5" cy="12" r="1" /><circle cx="12" cy="12" r="1" /><circle cx="19" cy="12" r="1" /></svg>
    case 'search': return <svg {...common}><circle cx="11" cy="11" r="6" /><path d="m16 16 4 4" /></svg>
    case 'sliders': return <svg {...common}><path d="M4 7h10M18 7h2M4 17h2M10 17h10" /><circle cx="16" cy="7" r="2" /><circle cx="8" cy="17" r="2" /></svg>
    case 'pin': return <svg {...common}><path d="M9 4h6l-1 6 3 2v2H7v-2l3-2-1-6Z" /><path d="M12 14v6" /></svg>
    case 'archive': return <svg {...common}><rect x="4" y="5" width="16" height="4" rx="1" /><path d="M6 9v9a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V9M10 13h4" /></svg>
    case 'unarchive': return <svg {...common}><rect x="4" y="5" width="16" height="4" rx="1" /><path d="M6 9v9a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V9M12 17v-5M9.5 14.5 12 12l2.5 2.5" /></svg>
    case 'pin_off': return <svg {...common}><path d="M9 4h6l-1 6 3 2v2H7v-2l3-2-1-6Z" /><path d="M12 14v6M4 4l16 16" /></svg>
    case 'trash': return <svg {...common}><path d="M4 7h16M9 7V5h6v2M6 7l1 13h10l1-13" /></svg>
    case 'copy': return <svg {...common}><rect x="8" y="8" width="11" height="11" rx="2" /><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2" /></svg>
    case 'fork': return <svg {...common}><circle cx="6" cy="5" r="2" /><circle cx="18" cy="5" r="2" /><circle cx="12" cy="19" r="2" /><path d="M6 7v3a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V7M12 12v5" /></svg>
    case 'read': return <svg {...common}><path d="M4 12c2.5-3 5.5-4.5 8-4.5s5.5 1.5 8 4.5c-2.5 3-5.5 4.5-8 4.5S6.5 15 4 12Z" /><circle cx="12" cy="12" r="2" /></svg>
    case 'unread': return <svg {...common}><path d="M4 12c2.5-3 5.5-4.5 8-4.5s5.5 1.5 8 4.5c-2.5 3-5.5 4.5-8 4.5S6.5 15 4 12Z" /><path d="m4 4 16 16" /></svg>
    default: return <svg {...common}><circle cx="12" cy="12" r="7" /></svg>
  }
}

function relativeTime(value: string): string {
  const time = new Date(value || '').getTime()
  if (!Number.isFinite(time)) return ''
  const diff = Math.max(0, Date.now() - time)
  const minutes = Math.floor(diff / 60000)
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes}分钟`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours}小时`
  const days = Math.floor(hours / 24)
  if (days < 30) return `${days}天`
  return `${Math.floor(days / 30)}个月`
}

function formatDate(value: string): string {
  const d = new Date(value || '')
  if (!Number.isFinite(d.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日 ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function clampX(x: number, width: number): number {
  return Math.max(8, Math.min(x, Math.max(8, window.innerWidth - width - 8)))
}

function clampY(y: number, height: number): number {
  return Math.max(8, Math.min(y, Math.max(8, window.innerHeight - height - 8)))
}

export default function WorkspaceBrowser(props: Props) {
  const { api, notify, workspaces, sessions, activeSessionId, onOpenSession, onSessionDeleted, onNewInWorkspace, onRenameWorkspace, onManageWorkspace, onDeleteWorkspace, onAddWorkspace, refreshAll, emptyCtaLabel, ungroupedLabel } = props
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})
  const [query, setQuery] = useState('')
  const [groupBy, setGroupBy] = useState<'workspace' | 'flat'>(() => localStorage.getItem('fish.ws.groupBy') === 'flat' ? 'flat' : 'workspace')
  const [orderBy, setOrderBy] = useState<'updated' | 'title'>(() => localStorage.getItem('fish.ws.orderBy') === 'title' ? 'title' : 'updated')
  const [archivedFilter, setArchivedFilter] = useState<'hide' | 'show' | 'only'>(() => {
    const saved = localStorage.getItem('fish.ws.archivedFilter')
    return saved === 'show' || saved === 'only' ? saved : 'hide'
  })
  const [popover, setPopover] = useState<Popover | null>(null)
  const [hoverCard, setHoverCard] = useState<HoverCard | null>(null)
  const hoverTimer = useRef<number | null>(null)

  useEffect(() => { localStorage.setItem('fish.ws.groupBy', groupBy) }, [groupBy])
  useEffect(() => { localStorage.setItem('fish.ws.orderBy', orderBy) }, [orderBy])
  useEffect(() => { localStorage.setItem('fish.ws.archivedFilter', archivedFilter) }, [archivedFilter])

  useEffect(() => {
    if (!popover) return
    const close = () => setPopover(null)
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') setPopover(null) }
    window.addEventListener('pointerdown', close)
    window.addEventListener('keydown', onKey)
    window.addEventListener('resize', close)
    window.addEventListener('scroll', close, true)
    return () => {
      window.removeEventListener('pointerdown', close)
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('resize', close)
      window.removeEventListener('scroll', close, true)
    }
  }, [popover])

  useEffect(() => () => { if (hoverTimer.current) window.clearTimeout(hoverTimer.current) }, [])

  const workspaceById = useMemo(() => new Map(workspaces.map((ws) => [ws.id, ws])), [workspaces])

  const filtered = useMemo(() => {
    const rows = sessions.filter((row) => archivedFilter === 'only' ? row.archived : archivedFilter === 'show' ? true : !row.archived)
    return rows.slice().sort((a, b) => {
      const pin = Number(Boolean(b.pinned)) - Number(Boolean(a.pinned))
      if (pin) return pin
      if (orderBy === 'title') return String(a.title || '').localeCompare(String(b.title || ''), 'zh-CN')
      return String(b.updated_at || '').localeCompare(String(a.updated_at || ''))
    })
  }, [sessions, archivedFilter, orderBy])

  const groups = useMemo(() => {
    if (groupBy === 'flat') return [{ key: 'flat', workspace: null as any, label: '全部会话', rows: filtered }]
    const map = new Map<string, any[]>()
    for (const row of filtered) {
      const key = row.workspace_id && workspaceById.has(row.workspace_id) ? row.workspace_id : 'ungrouped'
      if (!map.has(key)) map.set(key, [])
      map.get(key)!.push(row)
    }
    const out: { key: string; workspace: any; label: string; rows: any[] }[] = []
    for (const ws of workspaces) {
      const rows = map.get(ws.id) || []
      if (archivedFilter === 'only' && !rows.length) continue
      out.push({ key: ws.id, workspace: ws, label: ws.name, rows })
    }
    const ungrouped = map.get('ungrouped') || []
    if (ungrouped.length) out.push({ key: 'ungrouped', workspace: null, label: ungroupedLabel || '未分组', rows: ungrouped })
    return out
  }, [groupBy, filtered, workspaces, workspaceById, archivedFilter])

  const searchResults = useMemo(() => {
    const needle = query.trim().toLowerCase()
    if (!needle) return []
    return sessions.filter((row) => {
      const ws = workspaceById.get(row.workspace_id)
      return [row.title, row.id, ws?.name, row.archived ? '已归档' : ''].some((value) => String(value || '').toLowerCase().includes(needle))
    }).slice(0, 60)
  }, [sessions, query, workspaceById])

  const activeRows = (workspaceId: string) => sessions.filter((row) => !row.archived && (row.workspace_id || '') === workspaceId)

  const runAction = async (fn: () => Promise<any>, ok: string) => {
    try { await fn(); await refreshAll(); notify(ok) } catch (err: any) { notify(`失败：${err.message}`) }
  }

  const openRow = (row: any) => {
    if (row.archived) { notify('已归档对话暂时无法查看，请取消归档后查看'); return }
    onOpenSession(row.id)
  }

  const togglePin = async (row: any) => {
    const next = !row.pinned
    try {
      await api.pinSession(row.id, next)
      await refreshAll()
      notify(next ? '已置顶' : '已取消置顶', { label: '撤销', run: async () => { await api.pinSession(row.id, !!row.pinned); await refreshAll() } })
    } catch (err: any) { notify(`操作失败：${err.message}`) }
  }

  const toggleArchive = async (row: any) => {
    const next = !row.archived
    try {
      await api.archiveSession(row.id, next)
      await refreshAll()
      notify(next ? '已归档' : '已取消归档', { label: '撤销', run: async () => { await api.archiveSession(row.id, !!row.archived); await refreshAll() } })
    } catch (err: any) { notify(`操作失败：${err.message}`) }
  }

  const renameSession = async (row: any) => {
    const title = await promptText({ title: '重命名会话', label: '会话名称', defaultValue: row.title || '', required: true, confirmLabel: '重命名' })
    if (!title?.trim()) return
    await runAction(() => api.renameSession(row.id, title.trim()), '已重命名会话')
  }

  const forkSession = async (row: any) => {
    try {
      const child = await api.forkSession(row.id)
      await refreshAll()
      notify('已分叉会话')
      if (child?.id) onOpenSession(child.id)
    } catch (err: any) { notify(`分叉失败：${err.message}`) }
  }

  const copySessionId = async (row: any) => {
    try { await navigator.clipboard.writeText(row.id); notify('Session ID 已复制') } catch { notify('复制失败，请重试') }
  }

  const deleteSession = async (row: any) => {
    const label = row.title || row.id
    if (!(await confirmDanger(`删除会话“${label}”？此操作不可恢复，会话记录与消息将被永久删除。`, '删除会话'))) return
    try {
      await api.deleteSession(row.id)
      onSessionDeleted(row.id)
      await refreshAll()
      notify('已删除会话')
    } catch (err: any) { notify(`删除失败：${err.message}`) }
  }

  const archiveWorkspaceSessions = async (workspace: any) => {
    const rows = activeRows(workspace.id)
    if (!rows.length) { notify('该工作区没有可归档的会话'); return }
    try {
      for (const row of rows) await api.archiveSession(row.id, true)
      await refreshAll()
      notify(`已归档 ${rows.length} 个会话`)
    } catch (err: any) { notify(`归档失败：${err.message}`) }
  }

  const openPopover = (kind: 'workspace' | 'session', item: any, event: React.MouseEvent) => {
    event.preventDefault()
    event.stopPropagation()
    const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
    const x = 'clientX' in event && event.clientX ? event.clientX : rect.right - 190
    const y = 'clientY' in event && event.clientY ? event.clientY : rect.bottom + 4
    setHoverCard(null)
    setPopover({ kind, item, x: clampX(x, 210), y: clampY(y, 300) })
  }

  const openViewMenu = (event: React.MouseEvent) => {
    event.stopPropagation()
    const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
    setHoverCard(null)
    setPopover({ kind: 'view', x: clampX(rect.right - 220, 230), y: clampY(rect.bottom + 4, 220) })
  }

  const scheduleHover = (kind: 'workspace' | 'session', item: any, event: React.MouseEvent) => {
    if (popover) return
    if (hoverTimer.current) window.clearTimeout(hoverTimer.current)
    const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
    hoverTimer.current = window.setTimeout(() => {
      setHoverCard({
        kind, item,
        x: Math.min(rect.right + 10, Math.max(8, window.innerWidth - 270)),
        y: clampY(rect.top - 4, 128),
      })
    }, 650)
  }

  const clearHover = () => {
    if (hoverTimer.current) window.clearTimeout(hoverTimer.current)
    setHoverCard(null)
  }

  const workspaceName = (workspaceId: string | undefined) => workspaceById.get(workspaceId || '')?.name || ungroupedLabel || '未分组'

  const renderSession = (row: any, flat = false) => (
    <div
      key={row.id}
      className={`workspace-session ${flat ? 'flat' : ''} ${activeSessionId === row.id ? 'active' : ''} ${row.archived ? 'archived' : ''}`}
      role="treeitem"
      aria-selected={activeSessionId === row.id}
      tabIndex={0}
      onClick={() => openRow(row)}
      onKeyDown={(event) => {
        if (event.target !== event.currentTarget) return
        if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); openRow(row) }
      }}
      onContextMenu={(event) => openPopover('session', row, event)}
      onMouseEnter={(event) => scheduleHover('session', row, event)}
      onMouseLeave={clearHover}
    >
      <span className="workspace-session-status" aria-hidden="true">
        {row.archived ? <Svg id="archive" size={12} /> : row.unread ? <span className="unread-dot" /> : <span className="session-status-idle" />}
      </span>
      <span className="workspace-session-title" title={row.title || '未命名会话'}>{row.title || '未命名会话'}</span>
      {row.pinned && <span className="session-pin" title="已置顶" aria-label="已置顶"><Svg id="pin" size={12} /></span>}
      {row.archived && <span className="session-archived-tag">已归档</span>}
      <span className="workspace-session-time">{row.updated_at ? relativeTime(row.updated_at) : ''}</span>
      <span className="workspace-session-actions" onClick={(event) => event.stopPropagation()}>
        <button type="button" className="session-icon-btn" aria-label={row.pinned ? '取消置顶' : '置顶会话'} title={row.pinned ? '取消置顶' : '置顶会话'} onClick={() => void togglePin(row)}><Svg id={row.pinned ? 'pin_off' : 'pin'} size={13} /></button>
        <button type="button" className="session-icon-btn" aria-label={row.archived ? '取消归档' : '归档会话'} title={row.archived ? '取消归档' : '归档会话'} onClick={() => void toggleArchive(row)}><Svg id={row.archived ? 'unarchive' : 'archive'} size={13} /></button>
        <button type="button" className="session-icon-btn workspace-session-menu" aria-label={`会话“${row.title || '未命名会话'}”菜单`} aria-haspopup="menu" aria-expanded={popover?.kind === 'session' && popover.item.id === row.id} onClick={(event) => openPopover('session', row, event)}><Svg id="more" size={13} /></button>
      </span>
    </div>
  )

  const renderWorkspaceRow = (group: { key: string; workspace: any; label: string; rows: any[] }) => {
    const isOpen = expanded[group.key] !== false
    const ws = group.workspace
    return (
      <div className="workspace-node" key={group.key}>
        <div
          className={`workspace-row ${ws ? '' : 'static'} ${group.key === activeWorkspaceKey(activeSessionId, sessions) ? 'contains-active' : ''}`}
          role="treeitem"
          aria-expanded={isOpen}
          onContextMenu={ws ? (event) => openPopover('workspace', ws, event) : undefined}
          onMouseEnter={ws ? (event) => scheduleHover('workspace', ws, event) : undefined}
          onMouseLeave={clearHover}
        >
          <button type="button" className="workspace-toggle" aria-label={`${isOpen ? '折叠' : '展开'}工作区 ${group.label}`} onClick={() => setExpanded((prev) => ({ ...prev, [group.key]: !isOpen }))}>
            <Svg id={isOpen ? 'chevron_down' : 'chevron_right'} size={12} />
          </button>
          <span className="workspace-icon"><Svg id={ws ? (isOpen ? 'folder_open' : 'workspace') : 'workspace'} size={15} /></span>
          {ws ? (
            <button type="button" className="workspace-name" onClick={() => void api.useWorkspace(ws.slug || ws.id).then(() => { notify(`当前工作区：${ws.name}`); return refreshAll() }).catch((err: any) => notify(err.message))} title={ws.primary_path}>{group.label}</button>
          ) : (
            <span className="workspace-name static">{group.label}</span>
          )}
          <span className="workspace-actions">
            <span className="workspace-count" aria-label={`${group.rows.length} 个会话`}>{group.rows.length}</span>
            {ws && (
              <button type="button" className="workspace-action" title="在工作区新建对话" aria-label={`在“${group.label}”中新建会话`} onClick={() => void onNewInWorkspace(ws)}><Svg id="plus" size={13} /></button>
            )}
            {ws && (
              <button type="button" className="workspace-action workspace-row-menu" title="工作区操作" aria-label={`工作区“${group.label}”的操作`} aria-haspopup="menu" aria-expanded={popover?.kind === 'workspace' && popover.item.id === ws.id} onClick={(event) => openPopover('workspace', ws, event)}><Svg id="more" size={14} /></button>
            )}
          </span>
        </div>
        {isOpen && (
          <div className="workspace-sessions" role="group" aria-label={`${group.label} 会话`}>
            {group.rows.map((row) => renderSession(row))}
            {!group.rows.length && <div className="workspace-empty">暂无会话</div>}
          </div>
        )}
      </div>
    )
  }

  const activeWorkspaceKey = (sessionId: string, rows: any[]) => {
    const current = rows.find((row) => row.id === sessionId)
    if (!current) return ''
    return current.workspace_id && workspaceById.has(current.workspace_id) ? current.workspace_id : 'ungrouped'
  }

  return (
    <div className="workspace-browser" aria-label="工作区">
      <div className="workspace-head">
        <span className="workspace-title">工作区</span>
        <div className="workspace-head-actions">
          <button type="button" className="workspace-add workspace-view-options" onClick={openViewMenu} title="视图选项" aria-label="视图选项" aria-haspopup="menu" aria-expanded={popover?.kind === 'view'}><Svg id="sliders" size={14} /></button>
          <button type="button" className="workspace-add" onClick={() => void onAddWorkspace()} title="添加工作区" aria-label="添加工作区"><Svg id="plus" size={14} /></button>
        </div>
      </div>
      <div className="workspace-search">
        <span className="workspace-search-icon" aria-hidden="true"><Svg id="search" size={13} /></span>
        <input aria-label="搜索会话" placeholder="搜索会话名称" value={query} onChange={(event) => setQuery(event.target.value)} />
        {query && <button type="button" className="workspace-search-clear" aria-label="清除搜索" onClick={() => setQuery('')}>×</button>}
      </div>
      <div className="workspace-list" role={query ? 'list' : 'tree'} aria-label={query ? '搜索结果' : '工作区与会话'}>
        {query ? (
          <div className="workspace-search-results" aria-label="搜索结果" role="list">
            {searchResults.map((row) => (
              <div
                key={row.id}
                className={`workspace-search-row ${row.archived ? 'archived' : ''} ${activeSessionId === row.id ? 'active' : ''}`}
                role="listitem"
                tabIndex={0}
                onClick={() => openRow(row)}
                onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); openRow(row) } }}
                onContextMenu={(event) => openPopover('session', row, event)}
              >
                <span className="workspace-search-title">{row.title || '未命名会话'}</span>
                <span className="workspace-search-meta">{workspaceName(row.workspace_id)}{row.archived ? ' · 已归档' : ''}{row.pinned ? ' · 已置顶' : ''}</span>
              </div>
            ))}
            {!searchResults.length && <div className="workspace-empty">无匹配会话</div>}
          </div>
        ) : groupBy === 'flat' ? (
          <>
            {filtered.map((row) => renderSession(row, true))}
            {!filtered.length && <div className="workspace-empty">暂无会话</div>}
          </>
        ) : (
          <>
            {groups.map(renderWorkspaceRow)}
            {!workspaces.length && !sessions.length && (
              <div className="workspace-empty workspace-empty-with-cta">
                <span>还没有工作区</span>
                <button type="button" className="small secondary workspace-empty-cta" onClick={() => void onAddWorkspace()}>{emptyCtaLabel || '新建工作区…'}</button>
              </div>
            )}
            {workspaces.length > 0 && !groups.length && <div className="workspace-empty">暂无会话</div>}
          </>
        )}
      </div>

      {popover?.kind === 'view' && (
        <div className="sidebar-popover workspace-view-popover" role="menu" aria-label="视图选项" style={{ left: popover.x, top: popover.y }} onPointerDown={(event) => event.stopPropagation()}>
          <div className="sidebar-popover-label">分组方式</div>
          {([['workspace', '按工作区'], ['flat', '单列表']] as const).map(([id, label]) => (
            <button type="button" key={id} role="menuitemradio" aria-checked={groupBy === id} onClick={() => { setGroupBy(id); setPopover(null) }}><span>{label}</span>{groupBy === id && <span aria-hidden="true">✓</span>}</button>
          ))}
          <div className="sidebar-popover-label">排序方式</div>
          {([['updated', '最近更新'], ['title', '按名称']] as const).map(([id, label]) => (
            <button type="button" key={id} role="menuitemradio" aria-checked={orderBy === id} onClick={() => { setOrderBy(id); setPopover(null) }}><span>{label}</span>{orderBy === id && <span aria-hidden="true">✓</span>}</button>
          ))}
          <div className="sidebar-popover-label">筛选会话</div>
          {([['hide', '隐藏已归档'], ['show', '全部对话（显示已归档）'], ['only', '仅已归档']] as const).map(([id, label]) => (
            <button type="button" key={id} role="menuitemradio" aria-checked={archivedFilter === id} onClick={() => { setArchivedFilter(id); setPopover(null) }}><span>{label}</span>{archivedFilter === id && <span aria-hidden="true">✓</span>}</button>
          ))}
        </div>
      )}

      {popover?.kind === 'workspace' && (
        <div className="sidebar-popover" role="menu" aria-label={`工作区“${popover.item.name}”菜单`} style={{ left: popover.x, top: popover.y }} onPointerDown={(event) => event.stopPropagation()}>
          <button type="button" role="menuitem" onClick={() => { setPopover(null); void onNewInWorkspace(popover.item) }}>新建对话</button>
          <button type="button" role="menuitem" onClick={() => { setPopover(null); void onRenameWorkspace(popover.item) }}>重命名工作区</button>
          <button type="button" role="menuitem" onClick={() => { setPopover(null); onManageWorkspace(popover.item) }}>在工作区设置中管理</button>
          <button type="button" role="menuitem" onClick={() => { setPopover(null); void archiveWorkspaceSessions(popover.item) }}>归档所有会话</button>
          <div className="sidebar-popover-sep" />
          <button type="button" role="menuitem" className="danger" onClick={() => { setPopover(null); void onDeleteWorkspace(popover.item) }}>删除工作区</button>
        </div>
      )}

      {popover?.kind === 'session' && (
        <div className="sidebar-popover" role="menu" aria-label={`会话“${popover.item.title || '未命名会话'}”菜单`} style={{ left: popover.x, top: popover.y }} onPointerDown={(event) => event.stopPropagation()}>
          <button type="button" role="menuitem" onClick={() => { setPopover(null); void renameSession(popover.item) }}>重命名</button>
          <button type="button" role="menuitem" onClick={() => { setPopover(null); void togglePin(popover.item) }}>{popover.item.pinned ? '取消置顶' : '置顶会话'}</button>
          <button type="button" role="menuitem" onClick={() => { setPopover(null); void runAction(() => api.setSessionUnread(popover.item.id, !popover.item.unread), popover.item.unread ? '已标为已读' : '已标为未读') }}>{popover.item.unread ? '标为已读' : '标为未读'}</button>
          <button type="button" role="menuitem" onClick={() => { setPopover(null); void forkSession(popover.item) }}>分叉会话</button>
          <button type="button" role="menuitem" onClick={() => { setPopover(null); void copySessionId(popover.item) }}>复制 Session ID</button>
          <select aria-label="移动到工作区" defaultValue="" onClick={(event) => event.stopPropagation()} onChange={(event) => {
            const value = event.target.value
            setPopover(null)
            void runAction(() => api.moveSessionWorkspace(popover.item.id, value || null), '已移动工作区')
          }}>
            <option value="">移动到工作区…</option>
            <option value="">未分组</option>
            {workspaces.map((ws) => <option key={ws.id} value={ws.id}>{ws.name}</option>)}
          </select>
          <div className="sidebar-popover-sep" />
          <button type="button" role="menuitem" onClick={() => { setPopover(null); void toggleArchive(popover.item) }}>{popover.item.archived ? '取消归档' : '归档会话'}</button>
          <button type="button" role="menuitem" className="danger" onClick={() => { setPopover(null); void deleteSession(popover.item) }}>删除会话</button>
        </div>
      )}

      {hoverCard && (
        <div className="sidebar-hovercard" role="tooltip" style={{ left: hoverCard.x, top: hoverCard.y }}>
          <div className="sidebar-hovercard-title">{hoverCard.kind === 'workspace' ? hoverCard.item.name : (hoverCard.item.title || '未命名会话')}</div>
          {hoverCard.kind === 'workspace' ? (
            <>
              <div className="sidebar-hovercard-path">{hoverCard.item.primary_path || '—'}</div>
              <div className="sidebar-hovercard-meta">创建于 {formatDate(hoverCard.item.created_at)}</div>
              <div className="sidebar-hovercard-meta">{activeRows(hoverCard.item.id).length} 个会话</div>
            </>
          ) : (
            <>
              <div className="sidebar-hovercard-path">{workspaceName(hoverCard.item.workspace_id)}</div>
              <div className="sidebar-hovercard-meta">更新于 {formatDate(hoverCard.item.updated_at)}</div>
              <div className="sidebar-hovercard-meta">
                {hoverCard.item.archived ? '已归档' : hoverCard.item.pinned ? '已置顶' : hoverCard.item.unread ? '未读' : '已读'}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  )
}
