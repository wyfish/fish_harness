import { useEffect, useMemo, useState } from 'react'
import type { FishAPI } from '../api'
import { Badge, Card, Empty, PageHeader, Skeleton, confirmDanger, short, type Notify } from '../ui'

const EMPTY_JOB = { name: '', schedule: 'every 30m', mode: 'prompt', prompt: '', script: '' }

export default function CronPage({ api, notify, onChanged }: { api: FishAPI; notify: Notify; onChanged?: () => Promise<void> | void }) {
  const [pane, setPane] = useState<'jobs' | 'inbox'>('jobs')
  const [jobs, setJobs] = useState<any[]>([])
  const [templates, setTemplates] = useState<any[]>([])
  const [inbox, setInbox] = useState<any>({ items: [], unread: 0 })
  const [selected, setSelected] = useState('')
  const [logs, setLogs] = useState<any[]>([])
  const [expandedLog, setExpandedLog] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [query, setQuery] = useState('')
  const [inboxQuery, setInboxQuery] = useState('')
  const [draft, setDraft] = useState<any>(EMPTY_JOB)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  const load = async () => {
    setLoading(true)
    try {
      const [j, t, i] = await Promise.all([api.cronJobs(), api.cronTemplates(), api.inbox()])
      setJobs(j || [])
      setTemplates(t?.templates || [])
      setInbox(i || { items: [], unread: 0 })
      setError('')
    } catch (err: any) { setError(err.message) }
    setLoading(false)
  }
  useEffect(() => { void load() }, [])

  const loadLogs = async (id: string) => {
    if (!id) { setLogs([]); return }
    try { setLogs(await api.cronLogs(id) || []) } catch (err: any) { setLogs([]); notify(err.message) }
  }
  useEffect(() => { void loadLogs(selected) }, [selected])

  const grouped = useMemo(() => {
    const needle = query.trim().toLowerCase()
    const rows = jobs.filter((job: any) => !needle || `${job.name || ''} ${job.prompt || ''} ${job.script || ''} ${job.id}`.toLowerCase().includes(needle))
    const planned = rows.filter((job: any) => !['paused', 'finished', 'completed', 'ended'].includes(job.state || ''))
    const paused = rows.filter((job: any) => job.state === 'paused')
    const finished = rows.filter((job: any) => ['finished', 'completed', 'ended'].includes(job.state || ''))
    if (statusFilter === 'enabled') return [['已开启', planned]]
    if (statusFilter === 'paused') return [['已暂停', paused]]
    if (statusFilter === 'finished') return [['已结束', finished]]
    return [['已计划', planned], ['已暂停', paused], ['已结束', finished]]
  }, [jobs, query, statusFilter])

  const inboxItems = useMemo(() => {
    const needle = inboxQuery.trim().toLowerCase()
    return (inbox.items || []).filter((item: any) => !needle || `${item.title || ''} ${item.last_error || ''} ${item.schedule || ''}`.toLowerCase().includes(needle))
  }, [inbox, inboxQuery])

  const selectedJob = jobs.find((job: any) => job.id === selected)
  const stateLabel = (state: string) => ({ scheduled: '已计划', paused: '已暂停', finished: '已结束', completed: '已完成', ended: '已结束' } as any)[state] || state || '—'

  const runAction = async (id: string, action: string, ok: string) => {
    try {
      const result = await api.cronAction(id, action)
      notify(action === 'run' ? `运行结果：${result.status || '?'} — ${result.output || result.error || ''}` : ok)
      await load(); await loadLogs(id); await onChanged?.()
    } catch (err: any) { notify(`失败：${err.message}`) }
  }

  const create = async () => {
    if (!draft.name.trim()) { notify('请填写任务名称'); return }
    const body: any = { name: draft.name.trim(), schedule: draft.schedule.trim() }
    if (draft.mode === 'prompt') body.prompt = draft.prompt
    else body.script = draft.script
    try {
      const job = await api.createCron(body)
      setDraft(EMPTY_JOB); notify('已创建例行任务'); setSelected(job.id || ''); setPane('jobs')
      await load(); await onChanged?.()
    } catch (err: any) { setError(err.message) }
  }

  return (
    <div className="page">
      <PageHeader title="例行任务" subtitle="让智能体在你选定的时间自动完成工作，并把结果发给你。" actions={
        <>
          <input aria-label="搜索例行任务" placeholder="搜索例行任务" value={query} onChange={(e) => setQuery(e.target.value)} />
          <button className="secondary" onClick={() => void load()}>刷新</button>
          <button onClick={() => { setPane('jobs'); window.setTimeout(() => document.getElementById('cron-job-name')?.focus(), 0) }}>新建任务</button>
        </>
      } />
      {error && <div className="error">{error}</div>}
      <div className="row gap wrap">
        <div className="tabs" role="tablist" aria-label="例行任务视图">
          <button role="tab" aria-selected={pane === 'jobs'} className={pane === 'jobs' ? 'active' : ''} onClick={() => setPane('jobs')}>任务</button>
          <button role="tab" aria-selected={pane === 'inbox'} className={pane === 'inbox' ? 'active' : ''} onClick={() => setPane('inbox')}>运行结果{inbox.unread ? ` (${inbox.unread})` : ''}</button>
        </div>
        {pane === 'jobs' && (
          <div className="row gap wrap" role="group" aria-label="状态筛选">
            {[['all', '全部'], ['enabled', '已开启'], ['paused', '已暂停'], ['finished', '已结束']].map(([id, label]) => (
              <button key={id} aria-pressed={statusFilter === id} className={`small ${statusFilter === id ? 'active' : 'secondary'}`} onClick={() => setStatusFilter(id)}>{label}</button>
            ))}
          </div>
        )}
      </div>
      {pane === 'inbox' ? (
        <Card title="运行结果" actions={
          <>
            {Boolean(inbox.unread) && <Badge tone="danger">{inbox.unread} 条错误未处理</Badge>}
            <input aria-label="搜索收件" placeholder="搜索收件" value={inboxQuery} onChange={(e) => setInboxQuery(e.target.value)} />
            <button className="small secondary" onClick={() => void load()}>刷新</button>
          </>
        }>
          {!inboxItems.length ? (
            <Empty>暂无收件 · 例行任务运行后，结果会出现在这里。</Empty>
          ) : (
            <div className="list">
              {inboxItems.map((item: any) => {
                const bad = ['error', 'failed'].includes(item.status || '')
                return (
                  <button key={item.id} className="list-row clickable" onClick={() => { setSelected(item.id); setPane('jobs') }}>
                    <div>
                      <strong>{bad ? '⚠️' : '✅'} {item.title || item.id} {item.unread && <span className="unread-dot" />}</strong>
                      <div className="muted small">{item.schedule || ''} {item.last_run_at || ''} · {stateLabel(item.status || '')}</div>
                      {item.last_error && <div className="error-inline">{item.last_error}</div>}
                    </div>
                    <span className="muted">›</span>
                  </button>
                )
              })}
            </div>
          )}
        </Card>
      ) : (
        <div className="cron-layout">
          <aside className="cron-side">
            {loading && !jobs.length && <Skeleton rows={4} label="正在加载例行任务" />}
            {!loading && !jobs.length && (
              <div className="empty-state">
                <strong>暂无例行任务</strong>
                <span className="muted small">设置时间后让智能体自动完成工作，结果会发送到运行结果。</span>
                <button onClick={() => document.getElementById('cron-job-name')?.focus()}>新建第一个任务</button>
              </div>
            )}
            {jobs.length > 0 && grouped.map(([label, rows]: any) => (
              <div key={label} className="session-group">
                <div className="session-group-title"><span>{label}</span><span>{rows.length}</span></div>
                {rows.map((job: any) => (
                  <button key={job.id} className={`cron-job ${selected === job.id ? 'active' : ''}`} onClick={() => setSelected(job.id)}>
                    <span><strong>{job.name || job.id}</strong><span className="muted small">{job.schedule_display || ''}</span></span>
                    <Badge tone={job.state === 'paused' ? 'warn' : 'ok'}>{stateLabel(job.state)}</Badge>
                  </button>
                ))}
                {!rows.length && <div className="muted small indent">暂无</div>}
              </div>
            ))}
          </aside>
          <section className="cron-main">
            {selectedJob ? (
              <Card title={selectedJob.name || selectedJob.id} actions={<Badge>{stateLabel(selectedJob.state)}</Badge>}>
                <div className="kv"><span>调度</span><span>{selectedJob.schedule_display || '—'}</span></div>
                <div className="kv"><span>下次运行</span><span>{selectedJob.next_run_at || '—'}</span></div>
                <div className="kv"><span>上次运行</span><span>{selectedJob.last_run_at || '—'}</span></div>
                <div className="kv"><span>上次状态</span><span>{selectedJob.last_status || '—'}</span></div>
                {selectedJob.prompt && <div className="kv"><span>提示词</span><span>{selectedJob.prompt}</span></div>}
                {selectedJob.script && <div className="kv"><span>脚本</span><code>{selectedJob.script}</code></div>}
                {selectedJob.last_error && <div className="error">{selectedJob.last_error}</div>}
                <div className="row gap wrap">
                  <button onClick={() => void runAction(selectedJob.id, 'run', '已运行')}>立即运行</button>
                  <button className="secondary" onClick={() => void runAction(selectedJob.id, 'pause', '已暂停')}>暂停</button>
                  <button className="secondary" onClick={() => void runAction(selectedJob.id, 'resume', '已恢复')}>恢复</button>
                  <button className="danger" onClick={async () => {
                    if (!(await confirmDanger('删除该例行任务？', '删除任务'))) return
                    try { await api.deleteCron(selectedJob.id); setSelected(''); await load(); await onChanged?.() } catch (err: any) { notify(err.message) }
                  }}>删除</button>
                </div>
                <div className="muted small">执行日志</div>
                {!logs.length && <Empty>暂无执行日志</Empty>}
                {logs.map((entry: any) => {
                  const open = expandedLog === entry.id
                  return (
                    <div className="log-entry" key={entry.id}>
                      <div className="row gap wrap">
                        <span className="muted small">{String(entry.started_at || '').slice(0, 19)}</span>
                        <Badge tone={entry.status === 'ok' ? 'ok' : 'danger'}>{entry.status === 'ok' ? '成功' : entry.status || '?'}</Badge>
                        {entry.duration_ms !== undefined && <span className="muted small">耗时 {entry.duration_ms} ms</span>}
                        <span className="spacer" />
                        <button className="small secondary" onClick={() => setExpandedLog(open ? '' : entry.id)}>{open ? '收起输出' : '查看完整输出'}</button>
                      </div>
                      <pre>{open ? (entry.output ?? entry.error ?? '') : String(entry.output ?? entry.error ?? '').slice(0, 300)}</pre>
                      {open && (
                        <div className="muted small">退出码：{entry.exit_code ?? '—'} · 开始：{entry.started_at || '—'} · 结束：{entry.finished_at || '—'}</div>
                      )}
                    </div>
                  )
                })}
              </Card>
            ) : (
              <Card title="任务详情"><Empty>{jobs.length ? '选择一个任务查看详情。' : '创建任务后在此查看详情。'}</Empty></Card>
            )}
            {templates.length > 0 && (
              <Card title="推荐模板">
                <div className="template-grid">
                  {templates.map((template: any) => (
                    <div className="template-card" key={template.id}>
                      <div className="row gap"><strong>{template.name}</strong><span className="spacer" /><span className="muted small">{template.category || ''}</span></div>
                      <div className="muted small">{template.description}</div>
                      <code>{template.schedule}</code>
                      <div className="row gap">
                        <button className="small secondary" onClick={() => setDraft({ name: template.name, schedule: template.schedule, mode: template.mode || 'prompt', prompt: template.prompt || '', script: template.script || '' })}>使用模板</button>
                        <button className="small" onClick={async () => {
                          try { const job = await api.createCronFromTemplate(template.id); notify(`已从模板创建：${job.name || template.name}`); setSelected(job.id || ''); await load() } catch (err: any) { notify(err.message) }
                        }}>立即创建</button>
                      </div>
                    </div>
                  ))}
                </div>
              </Card>
            )}
            <Card title="新建例行任务">
              <div className="form-grid">
                <label>名称<input id="cron-job-name" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></label>
                <label>调度表达式<input aria-describedby="cron-next-run" value={draft.schedule} onChange={(e) => setDraft({ ...draft, schedule: e.target.value })} placeholder="every 30m / in 2h / */5 * * * *" /></label>
                <label>模式<select value={draft.mode} onChange={(e) => setDraft({ ...draft, mode: e.target.value })}><option value="prompt">智能体提示词</option><option value="script">Shell 脚本</option></select></label>
              </div>
              <div className="row gap wrap">
                {[['每 5 分钟', 'every 5m'], ['每 30 分钟', 'every 30m'], ['每 1 小时', 'every 1h'], ['每天 9 点', '0 9 * * *'], ['工作日 9 点', '0 9 * * 1-5']].map(([label, value]) => (
                  <button key={value} className="small secondary" onClick={() => setDraft({ ...draft, schedule: value })}>{label}</button>
                ))}
              </div>
              {draft.mode === 'prompt'
                ? <label className="stack-label">提示词<textarea value={draft.prompt} onChange={(e) => setDraft({ ...draft, prompt: e.target.value })} /></label>
                : <label className="stack-label">脚本（sh -c）<textarea value={draft.script} onChange={(e) => setDraft({ ...draft, script: e.target.value })} /></label>}
              <div className="muted small" id="cron-next-run">下次运行：{selectedJob?.next_run_at || '创建任务后按调度计算并显示在任务详情中'}</div>
              <div className="row gap wrap form-actions"><button onClick={() => void create()} disabled={!draft.name.trim()}>创建任务</button><span className="muted small">{short(selectedJob?.repeat || {}, 120)}</span></div>
            </Card>
          </section>
        </div>
      )}
    </div>
  )
}
