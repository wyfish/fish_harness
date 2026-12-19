import { useEffect, useState } from 'react'
import type { FishAPI } from '../api'
import { Badge, Card, ColorWell, Empty, PageHeader, Skeleton, TokenField, confirmDanger, promptText, type Notify } from '../ui'

const TOOLSETS = [
  ['file', '文件'], ['shell', '终端'], ['skills', '技能'], ['memory', '记忆'], ['agent', '委派'],
  ['session_search', '会话搜索'], ['web', '网络'], ['mcp', 'MCP'], ['cua', 'CUA'],
]
const PERMISSIONS = ['read-only', 'workspace-write', 'danger-full-access']

const emptyDraft = () => ({
  name: '', display_name: '', description: '', model: '', provider: '', persona: '',
  permission_mode: '', workspace: '', section_id: '', avatar_color: '#4cc2ff',
  skills: '', toolsets: ['file', 'shell', 'skills', 'memory'], disabled_tools: '',
  mcp_servers: '', plugins: '',
})

export default function AgentsPage({ api, notify, onChanged }: { api: FishAPI; notify: Notify; onChanged?: () => Promise<void> | void }) {
  const [agents, setAgents] = useState<any[]>([])
  const [sections, setSections] = useState<any[]>([])
  const [active, setActive] = useState('')
  const [workspaces, setWorkspaces] = useState<any[]>([])
  const [draft, setDraft] = useState<any>(emptyDraft())
  const [editing, setEditing] = useState('')
  const [error, setError] = useState('')
  const [newSection, setNewSection] = useState('')
  const [loading, setLoading] = useState(true)

  const load = async () => {
    setLoading(true)
    try {
      const [list, sec, cur, ws] = await Promise.all([api.agents(), api.agentSections(), api.currentAgent().catch(() => null), api.workspaces()])
      setAgents(list || [])
      setSections(sec?.sections || [])
      setActive(cur?.name || '')
      setWorkspaces(ws || [])
      setError('')
    } catch (err: any) { setError(err.message) }
    setLoading(false)
  }
  useEffect(() => { void load() }, [])

  const edit = (agent: any) => {
    setEditing(agent.name)
    setDraft({
      ...emptyDraft(), ...agent,
      skills: (agent.skills || []).join(', '),
      toolsets: agent.toolsets || ['file', 'shell', 'skills', 'memory'],
      disabled_tools: (agent.disabled_tools || []).join(', '),
      mcp_servers: (agent.mcp_servers || []).join(', '),
      plugins: (agent.plugins || []).join(', '),
    })
  }

  const reset = () => { setEditing(''); setDraft(emptyDraft()) }

  const save = async () => {
    if (!draft.name.trim()) { notify('请填写智能体名称'); return }
    const list = (value: string) => value.split(',').map((item) => item.trim()).filter(Boolean)
    const body: any = {
      name: draft.name.trim(), display_name: draft.display_name || undefined, description: draft.description || undefined,
      model: draft.model || undefined, provider: draft.provider || undefined, persona: draft.persona || undefined,
      permission_mode: draft.permission_mode || undefined, workspace: draft.workspace || undefined,
      section_id: draft.section_id || undefined, avatar_color: draft.avatar_color || undefined,
      skills: list(draft.skills), toolsets: draft.toolsets, disabled_tools: list(draft.disabled_tools),
      mcp_servers: list(draft.mcp_servers), plugins: list(draft.plugins),
    }
    try {
      if (editing) await api.updateAgent(editing, body)
      else await api.createAgent(body)
      notify(editing ? '已保存智能体' : '已创建智能体')
      await load(); await onChanged?.(); reset()
    } catch (err: any) { notify(`保存失败：${err.message}`) }
  }

  const toggleToolset = (id: string) => {
    setDraft((prev: any) => ({
      ...prev,
      toolsets: prev.toolsets.includes(id) ? prev.toolsets.filter((item: string) => item !== id) : [...prev.toolsets, id],
    }))
  }

  return (
    <div className="page">
      <PageHeader title="智能体" subtitle="定义人格、模型、工具集、技能、工作区和分区；可切换当前智能体。" actions={
        <>
          <button className="secondary" onClick={() => void load()}>刷新</button>
        </>
      } />
      {error && <div className="error">{error}</div>}
      <div className="agents-layout">
        <div className="pane-col">
          <Card title="智能体分区" actions={
            <div className="row gap">
              <input aria-label="新分区名称" placeholder="新分区名称" value={newSection} onChange={(e) => setNewSection(e.target.value)} />
              <button className="small" disabled={!newSection.trim()} onClick={async () => {
                if (!newSection.trim()) return
                try { await api.createAgentSection(newSection.trim()); setNewSection(''); await load() } catch (err: any) { notify(err.message) }
              }}>添加</button>
            </div>
          }>
            {loading && !sections.length && <Skeleton rows={2} label="正在加载分区" />}
            {sections.map((section: any) => (
              <div className="list-row" key={section.id}>
                <span>{section.name}</span>
                <div className="row gap">
                  <button className="small secondary" aria-label="上移分区" title="上移分区" onClick={async () => { try { await api.moveAgentSection(section.id, -1); await load() } catch (err: any) { notify(err.message) } }}>↑</button>
                  <button className="small secondary" aria-label="下移分区" title="下移分区" onClick={async () => { try { await api.moveAgentSection(section.id, 1); await load() } catch (err: any) { notify(err.message) } }}>↓</button>
                  <button className="small secondary" onClick={async () => {
                    const name = await promptText({ title: '重命名分区', label: '分区名称', defaultValue: section.name, required: true, confirmLabel: '重命名' })
                    if (name?.trim()) { try { await api.renameAgentSection(section.id, name.trim()); await load() } catch (err: any) { notify(err.message) } }
                  }}>重命名</button>
                  <button className="small danger" onClick={async () => {
                    if (!(await confirmDanger('删除分区？其中智能体会移到未分区。', '删除分区'))) return
                    try { await api.deleteAgentSection(section.id); await load() } catch (err: any) { notify(err.message) }
                  }}>删除</button>
                </div>
              </div>
            ))}
            {!sections.length && <Empty>暂无分区</Empty>}
          </Card>
          <Card title={`智能体（${agents.length}）`} actions={<button className="small secondary" disabled={!agents.length} onClick={() => api.clearActiveAgent().then(() => { notify('已清除当前智能体'); return load() })}>清除当前</button>}>
            {loading && !agents.length && <Skeleton rows={3} label="正在加载智能体" />}
            {agents.map((agent: any) => (
              <div className={`agent-row ${editing === agent.name ? 'active' : ''}`} key={agent.name}>
                <button className="agent-main" onClick={() => edit(agent)}>
                  <span className="avatar" style={{ background: agent.avatar_color || '#4cc2ff' }}>{(agent.display_name || agent.name).slice(0, 1)}</span>
                  <span>
                    <strong>{agent.display_name || agent.name}</strong>
                    <span className="muted small">{agent.name} · {agent.model || '继承模型'} {active === agent.name ? '· 当前' : ''}</span>
                  </span>
                </button>
                <div className="row gap">
                  <button className="small secondary" onClick={async () => { try { await api.useAgent(agent.name); notify(`已切换智能体：${agent.display_name || agent.name}`); await load(); await onChanged?.() } catch (err: any) { notify(err.message) } }}>使用</button>
                  <button className="small danger" onClick={async () => {
                    if (!(await confirmDanger(`删除智能体 ${agent.name}？`, '删除智能体'))) return
                    try { await api.deleteAgent(agent.name); await load(); await onChanged?.(); if (editing === agent.name) reset() } catch (err: any) { notify(err.message) }
                  }}>删除</button>
                </div>
              </div>
            ))}
            {!agents.length && <Empty>暂无智能体</Empty>}
          </Card>
        </div>
        <Card title={editing ? `编辑智能体：${editing}` : '新建智能体'} actions={
          <div className="row gap">
            <button className="small" disabled={!draft.name.trim()} onClick={() => void save()}>{editing ? '保存修改' : '创建智能体'}</button>
            {editing && <button className="small secondary" onClick={reset}>取消编辑</button>}
          </div>
        }>
          <div className="form-grid">
            <label>名称（ID）<input value={draft.name} disabled={Boolean(editing)} onChange={(e) => setDraft({ ...draft, name: e.target.value })} placeholder="例如 reviewer" /></label>
            <label>显示名称<input value={draft.display_name || ''} onChange={(e) => setDraft({ ...draft, display_name: e.target.value })} /></label>
            <label>描述<input value={draft.description || ''} onChange={(e) => setDraft({ ...draft, description: e.target.value })} /></label>
            <label>模型<input value={draft.model || ''} onChange={(e) => setDraft({ ...draft, model: e.target.value })} placeholder="继承默认" /></label>
            <label>提供商<input value={draft.provider || ''} onChange={(e) => setDraft({ ...draft, provider: e.target.value })} placeholder="继承默认" /></label>
            <label>权限模式<select value={draft.permission_mode || ''} onChange={(e) => setDraft({ ...draft, permission_mode: e.target.value })}>
              <option value="">继承默认</option>{PERMISSIONS.map((item) => <option key={item} value={item}>{item}</option>)}
            </select></label>
            <label>工作区<select value={draft.workspace || ''} onChange={(e) => setDraft({ ...draft, workspace: e.target.value })}>
              <option value="">继承当前目录</option>
              {workspaces.map((ws: any) => <option key={ws.id} value={ws.slug || ws.id}>{ws.name}</option>)}
            </select></label>
            <label>分区<select value={draft.section_id || ''} onChange={(e) => setDraft({ ...draft, section_id: e.target.value })}>
              <option value="">未分区</option>
              {sections.map((sec: any) => <option key={sec.id} value={sec.id}>{sec.name}</option>)}
            </select></label>
            <div className="field"><label htmlFor="agent-avatar-color">头像颜色</label><ColorWell id="agent-avatar-color" label="头像颜色" value={draft.avatar_color || '#4176e6'} onChange={(value) => setDraft({ ...draft, avatar_color: value })} /></div>
            <div className="field"><label htmlFor="agent-skills">技能</label><TokenField id="agent-skills" label="智能体技能" value={draft.skills || ''} onChange={(value) => setDraft({ ...draft, skills: value })} placeholder="输入技能名回车添加；留空表示全部" /></div>
            <div className="field"><label htmlFor="agent-disabled-tools">禁用工具</label><TokenField id="agent-disabled-tools" label="禁用工具" value={draft.disabled_tools || ''} onChange={(value) => setDraft({ ...draft, disabled_tools: value })} placeholder="输入工具名回车添加" /></div>
            <div className="field"><label htmlFor="agent-mcp-servers">MCP 服务器</label><TokenField id="agent-mcp-servers" label="MCP 服务器" value={draft.mcp_servers || ''} onChange={(value) => setDraft({ ...draft, mcp_servers: value })} placeholder="输入 MCP 服务器名回车添加" /></div>
            <div className="field"><label htmlFor="agent-plugins">插件</label><TokenField id="agent-plugins" label="插件" value={draft.plugins || ''} onChange={(value) => setDraft({ ...draft, plugins: value })} placeholder="输入插件名回车添加" /></div>
          </div>
          <div>
            <div className="muted small">工具集</div>
            <div className="row gap wrap">
              {TOOLSETS.map(([id, label]) => (
                <label key={id} className="check-chip"><input type="checkbox" checked={(draft.toolsets || []).includes(id)} onChange={() => toggleToolset(id)} /> {label}</label>
              ))}
            </div>
          </div>
          <label className="stack-label">人格 / SOUL.md<textarea rows={8} value={draft.persona || ''} onChange={(e) => setDraft({ ...draft, persona: e.target.value })} placeholder="描述该智能体的角色、边界与输出风格…" /></label>
          <div className="row gap wrap form-actions">
            <button onClick={() => void save()}>{editing ? '保存修改' : '创建智能体'}</button>
            {editing && <button className="secondary" onClick={reset}>取消</button>}
            {editing && <Badge>正在编辑 {editing}</Badge>}
          </div>
        </Card>
      </div>
    </div>
  )
}
