import { useEffect, useState } from 'react'
import type { DesktopConfig, FishAPI } from '../api'
import { Badge, Card, Empty, PageHeader, Pre, confirmDanger, type Notify } from '../ui'
import { t } from '../i18n'
import { useLocale } from '../useLocale'

type Props = {
  api: FishAPI
  config: DesktopConfig
  notify: Notify
  theme: string
  setTheme: (value: string) => void
  fontScale: number
  setFontScale: (value: number) => void
  onOpenPage: (page: string) => void
  onChanged: () => Promise<void> | void
}
type SettingsTab = 'home' | 'profiles' | 'appearance' | 'trust' | 'context' | 'diagnostics'
const TABS: { id: SettingsTab; label: string }[] = [
  { id: 'home', label: '概览' },
  { id: 'profiles', label: '配置档案' },
  { id: 'appearance', label: '外观与键位' },
  { id: 'trust', label: '项目信任' },
  { id: 'context', label: '上下文管理' },
  { id: 'diagnostics', label: '诊断' },
]

export default function SettingsPage({ api, config, notify, theme, setTheme, fontScale, setFontScale, onOpenPage, onChanged }: Props) {
  const [tab, setTab] = useState<SettingsTab>('home')
  return (
    <div className="page">
      <PageHeader title="设置" subtitle="配置档案、外观与键位、项目信任和诊断" />
      <div className="tabs" role="tablist" aria-label="设置分类">
        {TABS.map((item) => (
          <button
            key={item.id}
            id={`settings-tab-${item.id}`}
            role="tab"
            aria-selected={tab === item.id}
            aria-controls="settings-tabpanel"
            className={tab === item.id ? 'active' : ''}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <div id="settings-tabpanel" role="tabpanel" aria-labelledby={`settings-tab-${tab}`}>
        {tab === 'home' && <SettingsHome theme={theme} fontScale={fontScale} setTab={setTab} onOpenPage={onOpenPage} />}
        {tab === 'profiles' && <ProfilesPane api={api} notify={notify} onChanged={onChanged} />}
        {tab === 'appearance' && <AppearancePane theme={theme} setTheme={setTheme} fontScale={fontScale} setFontScale={setFontScale} />}
        {tab === 'trust' && <TrustPane api={api} notify={notify} />}
        {tab === 'context' && <ContextPane api={api} notify={notify} onChanged={onChanged} />}
        {tab === 'diagnostics' && <DiagnosticsPane api={api} config={config} />}
      </div>
    </div>
  )
}

function SettingsHome({ theme, fontScale, setTab, onOpenPage }: {
  theme: string
  fontScale: number
  setTab: (tab: SettingsTab) => void
  onOpenPage: (page: string) => void
}) {
  const themeLabel = theme === 'system' ? '跟随系统' : theme === 'dark' ? '深色' : '浅色'
  return (
    <div className="grid-2">
      <Card title="外观">
        <div className="kv"><span>主题</span><span>{themeLabel}</span></div>
        <div className="kv"><span>字体缩放</span><span>{fontScale.toFixed(2)}x</span></div>
        <div className="row gap wrap">
          <button className="secondary" onClick={() => setTab('appearance')}>调整外观与键位…</button>
        </div>
      </Card>
      <Card title="常用设置">
        <div className="settings-links">
          <button className="settings-link" onClick={() => setTab('profiles')}><span><strong>配置档案</strong><span className="muted small">创建、切换与删除配置档案</span></span><span aria-hidden="true">›</span></button>
          <button className="settings-link" onClick={() => setTab('trust')}><span><strong>项目信任</strong><span className="muted small">信任目录后才允许项目级 hooks 与 plugins</span></span><span aria-hidden="true">›</span></button>
          <button className="settings-link" onClick={() => onOpenPage('models')}><span><strong>模型与提供商</strong><span className="muted small">默认模型、Providers 与密钥状态</span></span><span aria-hidden="true">›</span></button>
          <button className="settings-link" onClick={() => onOpenPage('config')}><span><strong>模型与运行配置</strong><span className="muted small">上下文、记忆、工具与安全、委派</span></span><span aria-hidden="true">›</span></button>
          <button className="settings-link" onClick={() => setTab('diagnostics')}><span><strong>诊断</strong><span className="muted small">运行环境、Doctor 与上下文报告</span></span><span aria-hidden="true">›</span></button>
        </div>
      </Card>
    </div>
  )
}

function ProfilesPane({ api, notify, onChanged }: { api: FishAPI; notify: Notify; onChanged: () => Promise<void> | void }) {
  const [data, setData] = useState<any>(null)
  const [name, setName] = useState('')
  const [clone, setClone] = useState(true)
  const [error, setError] = useState('')
  const load = async () => { try { setData(await api.profiles()); setError('') } catch (err: any) { setError(err.message) } }
  useEffect(() => { void load() }, [])
  const details = data?.details || (data?.profiles || []).map((item: string) => ({ name: item, active: item === data.current, exists: true }))
  return (
    <div className="pane-col">
      {error && <div className="error" role="alert">{error}</div>}
      <Card title="配置档案">
        <div className="row gap wrap">
          <label htmlFor="profile-name" className="sr-only">新档案名称</label>
          <input id="profile-name" placeholder="新档案名称" value={name} onChange={(e) => setName(e.target.value)} />
          <label className="row gap"><input type="checkbox" checked={clone} onChange={(e) => setClone(e.target.checked)} /> 克隆当前配置/技能</label>
          <button onClick={async () => {
            if (!name.trim()) return
            try { await api.createProfile(name.trim(), clone); setName(''); notify('已创建配置档案'); await load(); await onChanged() } catch (err: any) { notify(err.message) }
          }}>创建档案</button>
        </div>
        <div className="muted small">当前：{data?.current || '默认'}</div>
      </Card>
      <div className="list">
        {details.map((profile: any) => (
          <div className="list-row" key={profile.name}>
            <div><strong>{profile.name} {profile.active && <Badge tone="ok">当前</Badge>}</strong><div className="muted small">{profile.home || ''} {profile.sessions !== undefined ? `· 会话 ${profile.sessions}` : ''} {profile.skills !== undefined ? `· 技能 ${profile.skills}` : ''} {profile.agents !== undefined ? `· 智能体 ${profile.agents}` : ''}</div></div>
            <div className="row gap">
              <button className="small" aria-label={`切换到配置档案 ${profile.name}`} onClick={async () => { try { await api.useProfile(profile.name); notify(`当前配置档案：${profile.name}`); await load(); await onChanged() } catch (err: any) { notify(err.message) } }}>切换</button>
              <button className="small danger" disabled={profile.active} onClick={async () => {
                if (!(await confirmDanger(`删除配置档案 ${profile.name}？`, '删除配置档案'))) return
                try { await api.deleteProfile(profile.name, true); await load() } catch (err: any) { notify(err.message) }
              }}>删除</button>
            </div>
          </div>
        ))}
        {!details.length && <Empty>暂无配置档案</Empty>}
      </div>
    </div>
  )
}

function AppearancePane({ theme, setTheme, fontScale, setFontScale }: { theme: string; setTheme: (value: string) => void; fontScale: number; setFontScale: (value: number) => void }) {
  const [locale, changeLocale] = useLocale()
  return (
    <div className="grid-2">
      <Card title={t('settings.language', '语言')}>
        <div className="row gap" role="group" aria-label={t('settings.language', '语言')}>
          <button className={locale === 'zh-CN' ? 'active' : ''} aria-pressed={locale === 'zh-CN'} onClick={() => changeLocale('zh-CN')}>{t('settings.language.zh', '简体中文')}</button>
          <button className={locale === 'en-US' ? 'active' : ''} aria-pressed={locale === 'en-US'} onClick={() => changeLocale('en-US')}>{t('settings.language.en', 'English')}</button>
        </div>
        <div className="muted small">{t('settings.language.hint', '界面语言（默认简体中文；英文覆盖导航与核心面板，其余文案逐步补齐）')}</div>
      </Card>
      <Card title="主题">
        <div className="row gap" role="group" aria-label="主题">
          <button className={theme === 'light' ? 'active' : ''} aria-pressed={theme === 'light'} onClick={() => setTheme('light')}>浅色</button>
          <button className={theme === 'dark' ? 'active' : ''} aria-pressed={theme === 'dark'} onClick={() => setTheme('dark')}>深色</button>
          <button className={theme === 'system' ? 'active' : ''} aria-pressed={theme === 'system'} onClick={() => setTheme('system')}>跟随系统</button>
        </div>
        <label className="stack-label" htmlFor="font-scale">字体缩放：{fontScale.toFixed(2)}x
          <input id="font-scale" type="range" min="0.85" max="1.3" step="0.05" value={fontScale} onChange={(e) => setFontScale(Number(e.target.value))} />
        </label>
        <button className="secondary" onClick={() => setFontScale(1)}>恢复 1.0x</button>
      </Card>
      <Card title="键位与快捷键">
        <div className="kv"><span>⌘/Ctrl + K</span><span>命令面板</span></div>
        <div className="kv"><span>⌘/Ctrl + N</span><span>新对话</span></div>
        <div className="kv"><span>⌘/Ctrl + ,</span><span>打开设置</span></div>
        <div className="kv"><span>⌘/Ctrl + B</span><span>显示/隐藏侧栏</span></div>
        <div className="kv"><span>Enter</span><span>发送消息（Shift+Enter 换行）</span></div>
        <div className="kv"><span>Esc</span><span>关闭弹层 / 命令面板</span></div>
        <div className="kv"><span>双击终端标签</span><span>重命名终端</span></div>
      </Card>
    </div>
  )
}

function TrustPane({ api, notify }: { api: FishAPI; notify: Notify }) {
  const [projects, setProjects] = useState<string[]>([])
  const [path, setPath] = useState('')
  const load = async () => { try { const res = await api.trustedProjects(); setProjects(res.projects || []) } catch (err: any) { notify(err.message) } }
  useEffect(() => { void load() }, [])
  return (
    <Card title="受信任项目">
      <div className="muted small">项目级 hooks / plugins 默认不执行；只有把项目根目录加入信任列表后才允许。</div>
      <div className="row gap wrap">
        <input className="grow" aria-label="项目目录绝对路径" placeholder="项目目录绝对路径" value={path} onChange={(e) => setPath(e.target.value)} />
        <button className="secondary" onClick={async () => { if (window.fishDesktop?.selectDirectory) { const dir = await window.fishDesktop.selectDirectory({ title: '选择受信任项目目录' }); if (dir) setPath(dir) } }}>选择目录…</button>
        <button onClick={async () => { if (!path.trim()) return; try { await api.trustProject(path.trim()); setPath(''); notify('已信任项目'); await load() } catch (err: any) { notify(err.message) } }}>信任项目</button>
      </div>
      <div className="list">{projects.map((item) => (
        <div className="list-row" key={item}><code>{item}</code><button className="small danger" onClick={async () => { try { await api.revokeTrustedProject(item); await load() } catch (err: any) { notify(err.message) } }}>撤销信任</button></div>
      ))}{!projects.length && <Empty>暂无受信任项目</Empty>}</div>
    </Card>
  )
}

function ContextPane({ api, notify, onChanged }: { api: FishAPI; notify: Notify; onChanged: () => Promise<void> | void }) {
  const [sessions, setSessions] = useState<any[]>([])
  const [sessionId, setSessionId] = useState('')
  const [report, setReport] = useState<any>(null)
  const [checkpoints, setCheckpoints] = useState<any[]>([])
  const [error, setError] = useState('')
  const load = async (sid: string) => {
    if (!sid) { setReport(null); setCheckpoints([]); return }
    try {
      const [r, c] = await Promise.all([api.contextReport(sid), api.contextCheckpoints(sid).catch(() => ({ checkpoints: [] }))])
      setReport(r); setCheckpoints(c?.checkpoints || []); setError('')
    } catch (err: any) { setError(err.message) }
  }
  useEffect(() => {
    api.sessions().then((rows: any[]) => {
      const list = rows || []
      setSessions(list)
      if (list.length && !sessionId) { setSessionId(list[0].id); void load(list[0].id) }
    }).catch((err: any) => setError(err.message))
  }, [])
  const restore = async (checkpoint: string, mode: 'branch' | 'inline') => {
    if (!sessionId) return
    if (mode === 'inline') {
      const label = '原地恢复会替换当前会话的模型可见历史（原始日志保留）。确认继续？'
      const ok = await confirmDanger(label, '原地恢复')
      if (!ok) return
    }
    try {
      const result = await api.restoreContext(sessionId, checkpoint, mode)
      notify(mode === 'branch' ? `已创建恢复分支：${result.session_id}` : '已原地恢复到该检查点')
      await load(sessionId); await onChanged()
    } catch (err: any) { notify(err.message) }
  }
  const metrics = report?.metrics || {}
  const health = report?.health || {}
  const timeline = report?.compaction_timeline || []
  const ledger = report?.fact_ledger?.facts || []
  return (
    <div className="pane-col">
      {error && <div className="error" role="alert">{error}</div>}
      <Card title="会话上下文">
        <div className="row gap wrap">
          <label htmlFor="context-session" className="sr-only">选择会话</label>
          <select id="context-session" value={sessionId} onChange={(e) => { const v = e.target.value; setSessionId(v); void load(v) }}>
            <option value="">选择会话…</option>
            {sessions.map((row: any) => <option key={row.id} value={row.id}>{row.title || row.id}</option>)}
          </select>
          <button className="secondary" disabled={!sessionId} onClick={() => void load(sessionId)}>刷新</button>
        </div>
      </Card>
      {report && (
        <>
          <Card title="上下文指标">
            <div className="kv"><span>窗口</span><span>{report.context_window} tokens</span></div>
            <div className="kv"><span>当前占用</span><span>{report.current_tokens ?? report.history_tokens ?? 0} tokens · {Math.round((report.ratio || 0) * 100)}%</span></div>
            <div className="kv"><span>压缩次数</span><span>{metrics.compactions ?? 0} · 节省 {metrics.tokens_saved ?? 0} tokens</span></div>
            <div className="kv"><span>阻塞 / 降级 / Thrash</span><span>{metrics.blocked ?? 0} / {metrics.degraded ?? 0} / {metrics.thrashed ?? 0}</span></div>
            <div className="kv"><span>健康</span><span>未闭合 start {health.orphan_start_count ?? 0} · 压缩事件 {health.compaction_count ?? 0}</span></div>
            <div className="kv"><span>事实账本</span><span>{ledger.length} 条 · pinned {ledger.filter((f: any) => f.pinned).length}</span></div>
            {report.drift_report?.drift && <Badge tone="warn">存在事实漂移/冲突</Badge>}
          </Card>
          <Card title="压缩时间线">
            {timeline.length ? (
              <div className="list">
                {timeline.map((row: any, idx: number) => (
                  <div className="list-row" key={idx}>
                    <div><strong>{row.trigger || 'manual'}</strong> <span className="muted small">{row.tokens_before ?? '—'} → {row.tokens_after ?? '—'}</span></div>
                    <div className="row gap">
                      {row.degraded && <Badge tone="warn">降级</Badge>}
                      {row.error && <Badge tone="danger">{row.error}</Badge>}
                    </div>
                  </div>
                ))}
              </div>
            ) : <Empty>该会话暂无压缩记录</Empty>}
          </Card>
          <Card title="检查点与恢复">
            {checkpoints.length ? (
              <div className="list">
                {checkpoints.map((ck: any) => (
                  <div className="list-row" key={ck.path}>
                    <div><strong>{ck.created_at || ck.name}</strong><div className="muted small">{ck.reason || 'checkpoint'} · {ck.message_count} 条消息 · {ck.tokens_before} tokens</div></div>
                    <div className="row gap">
                      <button className="small" onClick={() => void restore(ck.path, 'branch')}>分支恢复</button>
                      <button className="small secondary" onClick={() => void restore(ck.path, 'inline')}>原地恢复</button>
                    </div>
                  </div>
                ))}
              </div>
            ) : <Empty>暂无检查点（压缩前会自动生成）</Empty>}
          </Card>
          <Card title="上下文报告"><Pre value={report} limit={3000} /></Card>
        </>
      )}
    </div>
  )
}

function DiagnosticsPane({ api, config }: { api: FishAPI; config: DesktopConfig }) {
  const [doctor, setDoctor] = useState<any>(null)
  const [context, setContext] = useState<any>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    Promise.all([api.doctor(), api.contextReport().catch(() => null)]).then(([d, c]) => { setDoctor(d); setContext(c) }).catch((err: any) => setError(err.message))
  }, [])
  return (
    <div className="pane-col">
      {error && <div className="error" role="alert">{error}</div>}
      <Card title="运行环境">
        <div className="kv"><span>平台</span><span>{config.platform}{window.fishDesktop?.isElectron ? ' · Electron' : ' · Web'}</span></div>
        <div className="kv"><span>应用版本</span><span>{config.version}</span></div>
        <div className="kv"><span>主目录</span><code title={config.home || ''}>{config.home || '—'}</code></div>
        <div className="kv"><span>Python</span><code>{config.python || '—'}</code></div>
        <p className="muted small">桌面端使用 Electron + React/TypeScript 渲染层，通过本地 HTTP 后端（desktop_backend）通信；同一套代码可在 macOS、Linux、Windows 构建。</p>
      </Card>
      <Card title="Desktop config"><Pre value={config} limit={2000} /></Card>
      <Card title="Doctor"><Pre value={doctor} limit={4000} /></Card>
      <Card title="上下文报告"><Pre value={context} limit={4000} /></Card>
    </div>
  )
}
