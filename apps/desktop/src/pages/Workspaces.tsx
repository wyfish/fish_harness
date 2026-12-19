import { useEffect, useState } from 'react'
import type { FishAPI } from '../api'
import { Badge, Card, Empty, PageHeader, confirmDanger, promptText, type Notify } from '../ui'

export default function WorkspacesPage({ api, notify, onChanged }: { api: FishAPI; notify: Notify; onChanged?: () => Promise<void> | void }) {
  const [workspaces, setWorkspaces] = useState<any[]>([])
  const [name, setName] = useState('')
  const [path, setPath] = useState('')
  const [description, setDescription] = useState('')
  const [resolvePath, setResolvePath] = useState('')
  const [resolved, setResolved] = useState<any>(null)
  const [error, setError] = useState('')

  const load = async () => {
    try { setWorkspaces(await api.workspaces() || []); setError('') } catch (err: any) { setError(err.message) }
  }
  useEffect(() => { void load() }, [])

  const pickDirectory = async () => {
    if (window.fishDesktop?.selectDirectory) {
      const selected = await window.fishDesktop.selectDirectory({ title: '选择工作区目录' })
      if (selected) { setPath(selected); if (!name.trim()) setName(selected.split(/[\\/]/).pop() || '工作区') }
    }
  }

  const add = async () => {
    if (!name.trim() || !path.trim()) { notify('请填写名称和目录'); return }
    try {
      await api.createWorkspace(name.trim(), path.trim(), description.trim())
      setName(''); setPath(''); setDescription(''); setError('')
      notify('已添加工作区'); await load(); await onChanged?.()
    } catch (err: any) { setError(err.message) }
  }

  return (
    <div className="page">
      <PageHeader title="工作区" subtitle="项目目录、文件夹分区与当前工作区绑定" actions={<button className="secondary" onClick={() => void load()}>刷新</button>} />
      {error && <div className="error">{error}</div>}
      <Card title="添加工作区">
        <div className="row gap wrap">
          <input aria-label="名称" placeholder="名称" value={name} onChange={(e) => setName(e.target.value)} />
          <input aria-label="目录路径" placeholder="目录路径" value={path} onChange={(e) => setPath(e.target.value)} />
          <button className="secondary" onClick={() => void pickDirectory()}>选择目录…</button>
          <input aria-label="描述（可选）" placeholder="描述（可选）" value={description} onChange={(e) => setDescription(e.target.value)} />
          <button onClick={() => void add()}>添加工作区</button>
        </div>
      </Card>
      <Card title="解析路径所属工作区">
        <div className="row gap wrap">
          <input aria-label="输入目录路径" placeholder="输入目录路径" value={resolvePath} onChange={(e) => setResolvePath(e.target.value)} />
          <button className="secondary" onClick={async () => {
            if (!resolvePath.trim()) return
            try { setResolved(await api.resolveWorkspace(resolvePath.trim())) } catch (err: any) { setError(err.message) }
          }}>解析</button>
          {resolved && <span className="muted">→ {resolved.name}（{resolved.primary_path}）</span>}
        </div>
      </Card>
      <div className="grid-2">
        {workspaces.map((ws: any) => (
          <Card key={ws.id} title={`${ws.name} ${ws.slug ? `· ${ws.slug}` : ''}`} actions={
            <>
              <button className="small secondary" onClick={async () => { try { await api.useWorkspace(ws.slug || ws.id); notify(`当前工作区：${ws.name}`); await load(); await onChanged?.() } catch (err: any) { notify(err.message) } }}>设为当前</button>
              <button className="small secondary" onClick={async () => {
                const next = await promptText({ title: '重命名工作区', label: '工作区名称', defaultValue: ws.name, required: true, confirmLabel: '重命名' })
                if (next?.trim()) { try { await api.renameWorkspace(ws.slug || ws.id, next.trim()); await load(); await onChanged?.() } catch (err: any) { notify(err.message) } }
              }}>重命名</button>
              <button className="small danger" onClick={async () => {
                if (!(await confirmDanger(`删除工作区 ${ws.name}？`, '删除工作区'))) return
                try { await api.deleteWorkspace(ws.slug || ws.id); await load(); await onChanged?.() } catch (err: any) { notify(err.message) }
              }}>删除</button>
            </>
          }>
            <div className="kv"><span>主目录</span><code>{ws.primary_path}</code></div>
            {ws.description && <div className="muted">{ws.description}</div>}
            <div>
              <div className="muted small">附加文件夹</div>
              <div className="list">
                {(ws.folders || []).map((folder: string) => (
                  <div className="list-row" key={folder}>
                    <code>{folder}</code>
                    <button className="small secondary" onClick={async () => { try { await api.removeWorkspaceFolder(ws.slug || ws.id, folder); await load() } catch (err: any) { notify(err.message) } }}>移除</button>
                  </div>
                ))}
                {!(ws.folders || []).length && <div className="list-row muted">暂无附加文件夹</div>}
              </div>
              <button className="small secondary" onClick={async () => {
                let folder = ''
                if (window.fishDesktop?.selectDirectory) folder = await window.fishDesktop.selectDirectory({ title: '选择附加文件夹' }) || ''
                else folder = await promptText({ title: '添加文件夹', label: '文件夹路径', required: true, confirmLabel: '添加' }) || ''
                if (!folder) return
                try { await api.addWorkspaceFolder(ws.slug || ws.id, folder); notify('已添加文件夹'); await load() } catch (err: any) { notify(err.message) }
              }}>添加文件夹…</button>
            </div>
          </Card>
        ))}
        {!workspaces.length && <Empty>还没有工作区，点击“添加工作区”选择项目目录。</Empty>}
      </div>
    </div>
  )
}
