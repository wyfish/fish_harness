import { useEffect, useMemo, useState } from 'react'
import type { FishAPI } from '../api'
import { Badge, Card, Empty, PageHeader, Pre, Skeleton, confirmDanger, short, type Notify } from '../ui'

type Props = { api: FishAPI; notify: Notify; onChanged?: () => Promise<void> | void }

export default function MarketPage({ api, notify, onChanged }: Props) {
  const [tab, setTab] = useState<'skills' | 'plugins'>('skills')
  return (
    <div className="page">
      <PageHeader title="技能与插件" subtitle="管理已安装的技能与插件：支持从 Git、URL、文件夹或 zip 安装，编辑、审计、启用与卸载。" />
      <div className="tabs" role="tablist" aria-label="技能与插件">
        <button role="tab" aria-selected={tab === 'skills'} className={tab === 'skills' ? 'active' : ''} onClick={() => setTab('skills')}>技能</button>
        <button role="tab" aria-selected={tab === 'plugins'} className={tab === 'plugins' ? 'active' : ''} onClick={() => setTab('plugins')}>插件</button>
      </div>
      {tab === 'skills' ? <SkillsPane api={api} notify={notify} onChanged={onChanged} /> : <PluginsPane api={api} notify={notify} onChanged={onChanged} />}
    </div>
  )
}

function SkillsPane({ api, notify, onChanged }: Props) {
  const [query, setQuery] = useState('')
  const [skills, setSkills] = useState<any[]>([])
  const [source, setSource] = useState('')
  const [detail, setDetail] = useState<any>(null)
  const [content, setContent] = useState('')
  const [description, setDescription] = useState('')
  const [filePreview, setFilePreview] = useState<any>(null)
  const [audit, setAudit] = useState<any>(null)
  const [taps, setTaps] = useState<Record<string, any>>({})
  const [tapName, setTapName] = useState('')
  const [tapLocation, setTapLocation] = useState('')
  const [creating, setCreating] = useState(false)
  const [newSkill, setNewSkill] = useState({ name: '', description: '', content: '' })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  const load = async () => {
    setLoading(true)
    try { setSkills(await api.skills(query.trim()) || []); setError('') } catch (err: any) { setError(err.message) }
    setLoading(false)
  }
  const loadTaps = async () => { try { setTaps(await api.taps() || {}) } catch { /* ignore */ } }
  useEffect(() => { void load() }, [query])
  useEffect(() => { void loadTaps() }, [])

  const openDetail = async (name: string) => {
    try {
      const d = await api.skillDetail(name)
      setDetail(d); setContent(d.skill_md || ''); setDescription(d.description || ''); setFilePreview(null)
    } catch (err: any) { setError(err.message) }
  }

  const install = async () => {
    if (!source.trim()) return
    try {
      await api.installSkill(source.trim())
      notify('已安装技能'); setSource(''); await load(); await onChanged?.()
    } catch (err: any) { notify(`安装失败：${err.message}`) }
  }

  const pickSource = async () => {
    if (window.fishDesktop?.selectFiles) {
      const files = await window.fishDesktop.selectFiles({ title: '选择技能目录或 zip', multiple: false })
      if (files?.[0]) setSource(files[0])
      return
    }
    if (window.fishDesktop?.selectDirectory) {
      const dir = await window.fishDesktop.selectDirectory({ title: '选择技能目录' })
      if (dir) setSource(dir)
    }
  }

  return (
    <div className="pane-col">
      <div className="row gap wrap">
        <input aria-label="搜索已安装技能" placeholder="筛选已安装技能…" value={query} onChange={(e) => setQuery(e.target.value)} />
        <button className="secondary" onClick={() => void load()}>刷新</button>
        <button className="secondary" onClick={() => setCreating(!creating)}>新建技能</button>
        <button className="secondary" disabled={!skills.length} onClick={async () => {
          try { await api.updateSkill(); notify('已更新技能'); await load(); if (detail) await openDetail(detail.name) } catch (err: any) { notify(err.message) }
        }}>更新全部</button>
        <button className="secondary" disabled={!skills.length} onClick={async () => {
          try { const report = await api.auditSkills(); setAudit(report); notify(report.ok ? '技能审计通过' : '技能审计发现问题') } catch (err: any) { notify(err.message) }
        }}>审计</button>
      </div>
      <Card title="安装技能">
        <div className="row gap wrap">
          <input id="skill-source" className="grow" aria-label="技能来源地址或本地路径" placeholder="Git URL、SKILL.md URL、本地目录或 zip 路径" value={source} onChange={(e) => setSource(e.target.value)} />
          <button className="secondary" onClick={() => void pickSource()}>选择本地…</button>
          <button onClick={() => void install()} disabled={!source.trim()}>安装技能</button>
        </div>
        <div className="muted small">支持 Git URL、zip、本地目录和 SKILL.md URL；安装时检查路径、大小与私钥安全。</div>
      </Card>
      {audit && (
        <Card title="审计报告">
          <div className="row gap wrap"><Badge tone={audit.ok ? 'ok' : 'danger'}>{audit.ok ? '通过' : '有问题'}</Badge><span>检查 {audit.checked ?? 0}</span></div>
          <Pre value={audit} limit={3000} />
        </Card>
      )}
      {creating && (
        <Card title="新建技能">
          <div className="form-grid">
            <label>名称<input value={newSkill.name} onChange={(e) => setNewSkill({ ...newSkill, name: e.target.value })} /></label>
            <label>描述<input value={newSkill.description} onChange={(e) => setNewSkill({ ...newSkill, description: e.target.value })} /></label>
          </div>
          <label className="stack-label">SKILL.md 内容<textarea rows={6} value={newSkill.content} onChange={(e) => setNewSkill({ ...newSkill, content: e.target.value })} /></label>
          <div className="row gap">
            <button onClick={async () => {
              try { await api.createSkill(newSkill.name, newSkill.description, newSkill.content); notify('已创建技能'); setNewSkill({ name: '', description: '', content: '' }); setCreating(false); await load() } catch (err: any) { notify(err.message) }
            }}>创建技能</button>
            <button className="secondary" onClick={() => setCreating(false)}>取消</button>
          </div>
        </Card>
      )}
      {detail ? (
        <Card title={`技能详情：${detail.name}`} actions={
          <>
            <button className="small secondary" onClick={() => { setDetail(null); setFilePreview(null) }}>返回列表</button>
            <button className="small" onClick={async () => {
              try { await api.updateSkillContent(detail.name, description, content); notify('已保存技能'); await openDetail(detail.name); await load() } catch (err: any) { notify(err.message) }
            }}>保存修改</button>
            <button className="small danger" onClick={async () => {
              if (!(await confirmDanger(`卸载技能 ${detail.name}？`, '卸载技能'))) return
              try { await api.uninstallSkill(detail.name); notify('已卸载技能'); setDetail(null); await load() } catch (err: any) { notify(err.message) }
            }}>卸载</button>
          </>
        }>
          <div className="row gap wrap">
            <Badge>{detail.source || 'installed'}</Badge>{detail.version && <Badge>v{detail.version}</Badge>}{detail.truncated && <Badge tone="warn">已截断</Badge>}
            <span className="muted small">{detail.path}</span>
          </div>
          <label className="stack-label">描述<input value={description} onChange={(e) => setDescription(e.target.value)} /></label>
          <label className="stack-label">SKILL.md<textarea rows={14} value={content} onChange={(e) => setContent(e.target.value)} /></label>
          <div className="muted small">支持文件</div>
          <div className="row gap wrap">
            {(detail.files || []).map((file: any) => (
              <button key={file.path} className="small secondary" onClick={async () => {
                try { setFilePreview(await api.skillFile(detail.name, file.path)) } catch (err: any) { notify(err.message) }
              }}>{file.path} {file.size ? `(${file.size} B)` : ''}</button>
            ))}
            {!(detail.files || []).length && <span className="muted small">无额外支持文件</span>}
          </div>
          {filePreview && <pre className="file-preview">{filePreview.content || ''}</pre>}
        </Card>
      ) : (
        <div className="grid-2">
          {loading && !skills.length && <Skeleton rows={4} label="正在加载技能" />}
          {skills.map((skill: any) => (
            <Card key={skill.name} title={skill.name} actions={<button className="small secondary" onClick={() => void openDetail(skill.name)}>查看 / 编辑</button>}>
              <div className="muted">{skill.description || '（无描述）'}</div>
              <div className="row gap wrap"><Badge>{skill.source || 'installed'}</Badge>{skill.version && <Badge>v{skill.version}</Badge>}</div>
            </Card>
          ))}
          {!loading && !skills.length && (
            <div className="empty-state">
              <strong>还没有安装技能</strong>
              <span className="muted small">从 Git、URL、本地目录或 zip 安装技能，安装后会显示在这里。</span>
              <button onClick={() => document.getElementById('skill-source')?.focus()}>安装第一个技能</button>
            </div>
          )}
        </div>
      )}
      <Card title="技能索引源（Tap）">
        <div className="muted small">Tap 是可订阅的技能索引源；添加后可按名称安装其中的技能。</div>
        <div className="row gap wrap">
          <label className="stack-label" htmlFor="tap-name">Tap 名称<input id="tap-name" placeholder="例如 official" value={tapName} onChange={(e) => setTapName(e.target.value)} /></label>
          <label className="stack-label grow" htmlFor="tap-location">Tap 地址<input id="tap-location" className="grow" placeholder="本地目录或 https URL" value={tapLocation} onChange={(e) => setTapLocation(e.target.value)} /></label>
          <button className="small" onClick={async () => {
            if (!tapName.trim() || !tapLocation.trim()) return
            try { await api.addTap(tapName.trim(), tapLocation.trim()); setTapName(''); setTapLocation(''); notify('已添加 Tap'); await loadTaps() } catch (err: any) { notify(err.message) }
          }}>添加 Tap</button>
        </div>
        <div className="list">
          {Object.entries(taps).map(([name, info]: any) => (
            <div className="list-row" key={name}>
              <div><strong>{name}</strong><div className="muted small">{typeof info === 'string' ? info : info?.location || short(info, 160)}</div></div>
              <div className="row gap">
                <input aria-label="技能名" placeholder="技能名" onKeyDown={async (e) => {
                  if (e.key !== 'Enter') return
                  const target = (e.target as HTMLInputElement).value.trim()
                  if (!target) return
                  try { await api.installFromTap(name, target); notify(`已从 ${name} 安装 ${target}`); await load() } catch (err: any) { notify(err.message) }
                }} title="输入技能名后回车安装" />
                <button className="small danger" onClick={async () => { try { await api.removeTap(name); await loadTaps() } catch (err: any) { notify(err.message) } }}>移除</button>
              </div>
            </div>
          ))}
          {!Object.keys(taps).length && <Empty>暂无 Tap</Empty>}
        </div>
      </Card>
    </div>
  )
}

function PluginsPane({ api, notify, onChanged }: Props) {
  const [tab, setTab] = useState('builtin')
  const [cua, setCua] = useState<any>(null)
  const [cuaForm, setCuaForm] = useState({ enabled: false, show_previews: true, show_animations: true, allow_system_input: false })
  const [cuaTask, setCuaTask] = useState('')
  const [cuaApp, setCuaApp] = useState('')
  const [cuaPlan, setCuaPlan] = useState<any>(null)
  const [voice, setVoice] = useState<any>({ input_enabled: false, output_enabled: false, provider: 'command', base_url: '', model: 'whisper-1', tts_model: 'tts-1', voice: 'alloy', api_key_env: '' })
  const [voiceText, setVoiceText] = useState('')
  const [builtin, setBuiltin] = useState<any>({ subagents: {}, terminal: {}, auto_approval_review: false })
  const [plugins, setPlugins] = useState<any[]>([])
  const [pluginSource, setPluginSource] = useState('')
  const [discover, setDiscover] = useState<any[]>([])
  const [query, setQuery] = useState('')
  const [indexName, setIndexName] = useState('')
  const [indexLocation, setIndexLocation] = useState('')
  const [indexes, setIndexes] = useState<any>({})
  const [creator, setCreator] = useState({ kind: 'skill', name: '', description: '', instructions: '' })
  const [draft, setDraft] = useState<any>(null)
  const [error, setError] = useState('')

  const load = async () => {
    try {
      const [status, vc, bp, pl, idx] = await Promise.all([api.cuaStatus(), api.voiceConfig(), api.builtinPlugins(), api.plugins(), api.pluginIndexes()])
      setCua(status)
      setCuaForm({ enabled: !!status.enabled, show_previews: status.preferences?.show_previews ?? true, show_animations: status.preferences?.show_animations ?? true, allow_system_input: status.preferences?.allow_system_input ?? false })
      setVoice((prev: any) => ({ ...prev, ...vc, base_url: vc.base_url || '', model: vc.model || 'whisper-1', tts_model: vc.tts_model || 'tts-1', voice: vc.voice || 'alloy', api_key_env: vc.api_key_env || '', provider: vc.provider || 'command' }))
      setBuiltin(bp || builtin)
      setPlugins(pl || [])
      setIndexes(idx?.indexes || idx || {})
      setError('')
    } catch (err: any) { setError(err.message) }
  }
  useEffect(() => { void load() }, [])

  const safe = async (fn: () => Promise<any>, ok: string) => {
    try { await fn(); notify(ok); await load(); await onChanged?.() } catch (err: any) { notify(`失败：${err.message}`) }
  }

  return (
    <div className="pane-col">
      {error && <div className="error">{error}</div>}
      <div className="tabs" role="tablist" aria-label="插件分类">
        {[['builtin', '内置配置'], ['cua', '自动电脑操作 / CUA'], ['voice', '语音'], ['discover', '发现'], ['creator', '创造模式'], ['installed', '已安装']].map(([id, label]) => (
          <button key={id} role="tab" aria-selected={tab === id} className={tab === id ? 'active' : ''} onClick={() => setTab(id)}>{label}</button>
        ))}
        <span className="spacer" />
        <button className="small secondary" onClick={() => void load()}>刷新</button>
      </div>
      {tab === 'builtin' && (
        <Card title="内置插件配置">
          <div className="form-grid">
            <label>子智能体最大深度<input type="number" value={builtin.subagents?.max_depth ?? 3} onChange={(e) => setBuiltin({ ...builtin, subagents: { ...builtin.subagents, max_depth: Number(e.target.value) } })} /></label>
            <label>并行上限<input type="number" value={builtin.subagents?.max_parallel ?? 4} onChange={(e) => setBuiltin({ ...builtin, subagents: { ...builtin.subagents, max_parallel: Number(e.target.value) } })} /></label>
            <label>默认模型<input value={builtin.subagents?.default_model || ''} onChange={(e) => setBuiltin({ ...builtin, subagents: { ...builtin.subagents, default_model: e.target.value } })} /></label>
            <label>终端最大会话<input type="number" value={builtin.terminal?.max_sessions ?? 16} onChange={(e) => setBuiltin({ ...builtin, terminal: { ...builtin.terminal, max_sessions: Number(e.target.value), timeout_seconds: builtin.terminal?.timeout_seconds ?? 120, max_output_chars: builtin.terminal?.max_output_chars ?? 200000 } })} /></label>
            <label>终端超时（秒）<input type="number" value={builtin.terminal?.timeout_seconds ?? 120} onChange={(e) => setBuiltin({ ...builtin, terminal: { ...builtin.terminal, timeout_seconds: Number(e.target.value) } })} /></label>
            <label className="row gap"><input type="checkbox" checked={!!builtin.auto_approval_review} onChange={(e) => setBuiltin({ ...builtin, auto_approval_review: e.target.checked })} /> 自动授权审查</label>
          </div>
          <div className="row gap"><button onClick={() => safe(() => api.saveBuiltinPlugins({ ...builtinSubagents(builtin), ...builtinTerminal(builtin), auto_approval_review: !!builtin.auto_approval_review }), '已保存内置配置')}>保存内置配置</button></div>
        </Card>
      )}
      {tab === 'cua' && (
        <Card title="自动电脑操作（CUA）" actions={<button className="secondary" onClick={() => safe(async () => setCua(await api.cuaStatus()), '已刷新 CUA 状态')}>检查权限</button>}>
          <div className="row gap wrap">
            <Badge>原生 helper：{cua?.helper_available ? '可用' : '未配置'}</Badge>
            <Badge>辅助功能：{cua?.permissions?.accessibility ? '已授权' : '未授权'}</Badge>
            <Badge>屏幕录制：{cua?.permissions?.screen_recording ? '已授权' : '未授权'}</Badge>
          </div>
          <div className="form-grid">
            <label className="row gap"><input type="checkbox" checked={cuaForm.enabled} onChange={(e) => setCuaForm({ ...cuaForm, enabled: e.target.checked })} /> 启用自动电脑操作（opt-in）</label>
            <label className="row gap"><input type="checkbox" checked={cuaForm.show_previews} onChange={(e) => setCuaForm({ ...cuaForm, show_previews: e.target.checked })} /> 实时预览</label>
            <label className="row gap"><input type="checkbox" checked={cuaForm.show_animations} onChange={(e) => setCuaForm({ ...cuaForm, show_animations: e.target.checked })} /> 显示虚拟指针</label>
            <label className="row gap"><input type="checkbox" checked={cuaForm.allow_system_input} onChange={(e) => setCuaForm({ ...cuaForm, allow_system_input: e.target.checked })} /> 允许系统鼠标键盘</label>
          </div>
          <div className="row gap wrap">
            <button onClick={() => safe(() => api.updateCUAConfig(cuaForm), '已保存 CUA 配置')}>保存 CUA 配置</button>
            <input aria-label="应用名称（例如 Calendar）" placeholder="应用名称（例如 Calendar）" value={cuaApp} onChange={(e) => setCuaApp(e.target.value)} />
            <button onClick={() => safe(() => api.saveCUAPermission(cuaApp, true), '已授权应用')}>授权应用</button>
            <button className="secondary" onClick={() => safe(() => api.clearCUAPermissions(), '已清空应用权限')}>清空权限</button>
          </div>
          <div className="muted small">已保存的应用权限</div>
          <div className="row gap wrap">{(cua?.saved_apps || []).map((item: any) => <Badge key={item.app}>{item.app}</Badge>)}</div>
          <div className="row gap wrap">
            <input aria-label="任务描述，例如：读取日历今天日程" placeholder="任务描述，例如：读取日历今天日程" value={cuaTask} onChange={(e) => setCuaTask(e.target.value)} />
            <button className="secondary" onClick={async () => { try { setCuaPlan(await api.planCUA(cuaTask, cuaApp)); } catch (err: any) { notify(err.message) } }}>生成计划</button>
          </div>
          {cuaPlan && <Pre value={cuaPlan} limit={3000} />}
          <Pre value={{ permissions: cua?.permissions, note: cua?.note }} limit={600} />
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
            <button onClick={() => safe(() => api.updateVoiceConfig({ input_enabled: !!voice.input_enabled, output_enabled: !!voice.output_enabled, provider: voice.provider, base_url: voice.base_url, model: voice.model, tts_model: voice.tts_model, voice: voice.voice, api_key_env: voice.api_key_env }), '已保存语音设置')}>保存语音设置</button>
            <input aria-label="朗读文本" placeholder="朗读文本" value={voiceText} onChange={(e) => setVoiceText(e.target.value)} />
            <button className="secondary" onClick={() => safe(() => api.voiceSpeak(voiceText), '已调用朗读')}>朗读</button>
          </div>
        </Card>
      )}
      {tab === 'discover' && (
        <Card title="发现插件 / 插件索引">
          <div className="row gap wrap">
            <input aria-label="搜索发现" placeholder="搜索发现…" value={query} onChange={(e) => setQuery(e.target.value)} />
            <button onClick={() => safe(async () => { const res = await api.discoverPlugins(query); setDiscover(res.plugins || []) }, '已搜索')}>搜索</button>
            <input aria-label="索引名称" placeholder="索引名称" value={indexName} onChange={(e) => setIndexName(e.target.value)} />
            <input aria-label="索引地址（本地路径或 https URL）" placeholder="索引地址（本地路径或 https URL）" value={indexLocation} onChange={(e) => setIndexLocation(e.target.value)} />
            <button className="secondary" onClick={() => safe(() => api.addPluginIndex(indexName, indexLocation), '已添加索引')}>添加索引</button>
          </div>
          <div className="muted small">索引：{JSON.stringify(indexes).slice(0, 500)}</div>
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
          {draft && <Pre value={draft} limit={4000} />}
        </Card>
      )}
      {tab === 'installed' && (
        <>
          <Card title="安装插件">
            <div className="row gap wrap">
              <input aria-label="插件目录 / zip / Git 地址" className="grow" placeholder="插件目录 / zip / Git 地址" value={pluginSource} onChange={(e) => setPluginSource(e.target.value)} />
              <button onClick={() => safe(async () => { await api.installPlugin(pluginSource); setPluginSource('') }, '已安装插件')}>安装插件</button>
            </div>
          </Card>
          <Card title="已安装插件" actions={<button className="secondary" onClick={() => safe(async () => setPlugins(await api.plugins()), '已刷新')}>刷新</button>}>
            <div className="list">{plugins.map((plugin: any) => (
              <div className="list-row" key={plugin.name}><div><strong>{plugin.name}</strong><div className="muted">{plugin.path} · {plugin.enabled ? '已启用' : '已停用'}</div></div>
                <div className="row gap">
                  <button className="small secondary" onClick={() => safe(() => api.togglePlugin(plugin.name, plugin.enabled ? 'disable' : 'enable'), '已切换')}>{plugin.enabled ? '停用' : '启用'}</button>
                  <button className="small danger" onClick={async () => { if (await confirmDanger(`删除插件 ${plugin.name}？`, '删除插件')) void safe(() => api.removePlugin(plugin.name), '已删除') }}>删除</button>
                </div></div>
            ))}
            {!plugins.length && <Empty>暂无插件</Empty>}</div>
          </Card>
        </>
      )}
    </div>
  )
}

function builtinSubagents(builtin: any) {
  return { subagents: builtin.subagents || {} }
}
function builtinTerminal(builtin: any) {
  return { terminal: builtin.terminal || {} }
}
