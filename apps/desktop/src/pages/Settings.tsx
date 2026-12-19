import { useEffect, useState } from 'react'
import type { DesktopConfig, FishAPI } from '../api'
import { Badge, Card, Empty, PageHeader, Pre, confirmDanger, type Notify } from '../ui'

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

export default function SettingsPage({ api, config, notify, theme, setTheme, fontScale, setFontScale, onOpenPage, onChanged }: Props) {
  const [tab, setTab] = useState<'home' | 'profiles' | 'appearance' | 'trust' | 'diagnostics'>('home')
  return (
    <div className="page">
      <PageHeader title="设置" subtitle="配置档案、外观与键位、项目信任、诊断和页面入口" />
      <div className="tabs">
        <button className={tab === 'home' ? 'active' : ''} onClick={() => setTab('home')}>设置首页</button>
        <button className={tab === 'profiles' ? 'active' : ''} onClick={() => setTab('profiles')}>配置档案</button>
        <button className={tab === 'appearance' ? 'active' : ''} onClick={() => setTab('appearance')}>外观与键位</button>
        <button className={tab === 'trust' ? 'active' : ''} onClick={() => setTab('trust')}>项目信任</button>
        <button className={tab === 'diagnostics' ? 'active' : ''} onClick={() => setTab('diagnostics')}>诊断</button>
      </div>
      {tab === 'home' && <SettingsHome config={config} onOpenPage={onOpenPage} />}
      {tab === 'profiles' && <ProfilesPane api={api} notify={notify} onChanged={onChanged} />}
      {tab === 'appearance' && <AppearancePane theme={theme} setTheme={setTheme} fontScale={fontScale} setFontScale={setFontScale} />}
      {tab === 'trust' && <TrustPane api={api} notify={notify} />}
      {tab === 'diagnostics' && <DiagnosticsPane api={api} config={config} />}
    </div>
  )
}

function SettingsHome({ config, onOpenPage }: { config: DesktopConfig; onOpenPage: (page: string) => void }) {
  const entries: [string, string, string][] = [
    ['models', '模型与提供商', '默认模型、Providers、密钥状态、目录搜索与 Hermes 导入'],
    ['config', '配置', '模型、上下文压缩、记忆、工具与安全、智能体委派'],
    ['workspaces', '工作区', '项目目录、附加文件夹、当前工作区'], 
    ['cron', '例行任务', '调度、模板、执行日志与运行结果'],
    ['agents', '智能体', '人格、模型、工具集、技能、工作区与分区'],
    ['connections', '连接', '应用账号、消息平台与 OAuth 连接器'],
    ['gateway', '网关', 'IM 路由、配对审批与远程设备'],
    ['market', '技能与插件', '技能安装/编辑/审计、插件与 CUA/语音'],
  ]
  return (
    <>
      <div className="grid-2">
        <Card title="运行平台"><div className="kv"><span>平台</span><span>{config.platform}{window.fishDesktop?.isElectron ? ' · Electron' : ' · Web'}</span></div><div className="kv"><span>版本</span><span>{config.version}</span></div><div className="kv"><span>home</span><code>{config.home || '—'}</code></div><div className="kv"><span>Python</span><code>{config.python || '—'}</code></div></Card>
        <Card title="快捷入口">
          <div className="settings-links">
            {entries.map(([page, label, description]) => (
              <button key={page} className="settings-link" onClick={() => onOpenPage(page)}>
                <span><strong>{label}</strong><span className="muted small">{description}</span></span><span>›</span>
              </button>
            ))}
          </div>
        </Card>
      </div>
      <Card title="跨平台桌面架构">
        <p>本桌面端使用 Electron + React/TypeScript 渲染层，通过本地 HTTP 后端（desktop_backend）通信；同一套代码可在 macOS、Linux、Windows 上构建和运行。Swift macOS 旧实现已在迁移完成后移除。</p>
      </Card>
    </>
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
      {error && <div className="error">{error}</div>}
      <Card title="配置档案">
        <div className="row gap wrap">
          <input placeholder="新档案名称" value={name} onChange={(e) => setName(e.target.value)} />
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
              <button className="small" onClick={async () => { try { await api.useProfile(profile.name); notify(`当前配置档案：${profile.name}`); await load(); await onChanged() } catch (err: any) { notify(err.message) } }}>切换</button>
              <button className="small danger" disabled={profile.active} onClick={async () => {
                if (!confirmDanger(`删除配置档案 ${profile.name}？`)) return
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
  return (
    <div className="grid-2">
      <Card title="主题">
        <div className="row gap">
          <button className={theme === 'dark' ? 'active' : ''} onClick={() => setTheme('dark')}>深色</button>
          <button className={theme === 'light' ? 'active' : ''} onClick={() => setTheme('light')}>浅色</button>
        </div>
        <label className="stack-label">字体缩放：{fontScale.toFixed(2)}x
          <input type="range" min="0.85" max="1.3" step="0.05" value={fontScale} onChange={(e) => setFontScale(Number(e.target.value))} />
        </label>
        <button className="secondary" onClick={() => setFontScale(1)}>恢复 1.0x</button>
      </Card>
      <Card title="键位与快捷键">
        <div className="kv"><span>⌘/Ctrl + K</span><span>命令面板</span></div>
        <div className="kv"><span>⌘/Ctrl + N</span><span>新对话</span></div>
        <div className="kv"><span>⌘/Ctrl + ,</span><span>打开设置</span></div>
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
        <input className="grow" placeholder="项目目录绝对路径" value={path} onChange={(e) => setPath(e.target.value)} />
        <button className="secondary" onClick={async () => { if (window.fishDesktop?.selectDirectory) { const dir = await window.fishDesktop.selectDirectory({ title: '选择受信任项目目录' }); if (dir) setPath(dir) } }}>选择目录…</button>
        <button onClick={async () => { if (!path.trim()) return; try { await api.trustProject(path.trim()); setPath(''); notify('已信任项目'); await load() } catch (err: any) { notify(err.message) } }}>信任项目</button>
      </div>
      <div className="list">{projects.map((item) => (
        <div className="list-row" key={item}><code>{item}</code><button className="small danger" onClick={async () => { try { await api.revokeTrustedProject(item); await load() } catch (err: any) { notify(err.message) } }}>撤销信任</button></div>
      ))}{!projects.length && <Empty>暂无受信任项目</Empty>}</div>
    </Card>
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
      {error && <div className="error">{error}</div>}
      <Card title="Desktop config"><Pre value={config} limit={2000} /></Card>
      <Card title="Doctor"><Pre value={doctor} limit={4000} /></Card>
      <Card title="上下文报告"><Pre value={context} limit={4000} /></Card>
    </div>
  )
}
