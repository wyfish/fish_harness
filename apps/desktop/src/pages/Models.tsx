import { useEffect, useState } from 'react'
import type { FishAPI } from '../api'
import { Badge, Card, Empty, PageHeader, Pre, confirmDanger, type Notify } from '../ui'

export default function ModelsPage({ api, notify, onChanged }: { api: FishAPI; notify: Notify; onChanged?: () => Promise<void> | void }) {
  const [models, setModels] = useState<any>(null)
  const [providers, setProviders] = useState<Record<string, any>>({})
  const [selectedProvider, setSelectedProvider] = useState('')
  const [modelQuery, setModelQuery] = useState('')
  const [newModel, setNewModel] = useState('')
  const [newProvider, setNewProvider] = useState({ name: '', base_url: '', api: 'openai', key_env: '', default_model: '', transport: 'openai' })
  const [editProvider, setEditProvider] = useState<any>(null)
  const [keyValue, setKeyValue] = useState('')
  const [testResult, setTestResult] = useState<any>(null)
  const [catalogQuery, setCatalogQuery] = useState('')
  const [catalog, setCatalog] = useState<any>(null)
  const [error, setError] = useState('')

  const load = async () => {
    try {
      const [m, p] = await Promise.all([api.models(), api.providers()])
      setModels(m)
      setProviders(p.providers || {})
      if (!selectedProvider && (m?.provider || Object.keys(p.providers || {})[0])) setSelectedProvider(String(m?.provider || '').replace(/^custom:/, '') || Object.keys(p.providers || {})[0])
      setError('')
    } catch (err: any) { setError(err.message) }
  }
  useEffect(() => { void load() }, [])

  const activeProvider = String(models?.provider || '').replace(/^custom:/, '')
  const providerNames = Array.from(new Set([...Object.keys(providers), ...(models?.providers || []), ...(activeProvider ? [activeProvider] : [])]))
  const modelOptions = selectedProvider === activeProvider || !selectedProvider
    ? (models?.models_by_provider?.[activeProvider] || [])
    : (models?.models_by_provider?.[selectedProvider] || [])
  const filteredModels = modelOptions.filter((opt: any) => !modelQuery.trim() || String(opt.id || opt).toLowerCase().includes(modelQuery.trim().toLowerCase()))

  const saveProvider = async () => {
    if (editProvider) {
      try { await api.updateProvider(editProvider.name, editProvider); notify('已更新提供商'); setEditProvider(null); await load() } catch (err: any) { notify(err.message) }
      return
    }
    if (!newProvider.name.trim() || !newProvider.base_url.trim()) { notify('请填写提供商名称和 base_url'); return }
    try { await api.addProvider(newProvider); notify('已添加提供商'); setNewProvider({ name: '', base_url: '', api: 'openai', key_env: '', default_model: '', transport: 'openai' }); await load() } catch (err: any) { notify(err.message) }
  }

  return (
    <div className="page">
      <PageHeader title="模型" subtitle="默认模型、Providers、模型列表、目录搜索与 Hermes 导入" actions={
        <>
          <button className="secondary" onClick={() => void load()}>刷新</button>
          <button className="secondary" onClick={async () => { try { const res = await api.importHermes(); notify(`已导入 ${res.providers_count ?? 0} 个提供商`); await load() } catch (err: any) { notify(err.message) } }}>从 Hermes 导入</button>
        </>
      } />
      {error && <div className="error">{error}</div>}
      <div className="grid-2">
        <Card title="当前模型">
          <div className="kv"><span>提供商</span><code>{activeProvider || '—'}</code></div>
          <div className="kv"><span>模型</span><code>{models?.model || '—'}</code></div>
          <div className="kv"><span>上下文窗口</span><span>{models?.active_context_window ?? '—'} tokens</span></div>
          <div className="row gap wrap">
            <select value={selectedProvider} onChange={(e) => setSelectedProvider(e.target.value)}>
              {providerNames.map((name) => <option key={name} value={name}>{name}</option>)}
            </select>
            <input aria-label="筛选模型" placeholder="筛选模型…" value={modelQuery} onChange={(e) => setModelQuery(e.target.value)} />
          </div>
          <div className="row gap wrap">
            <input aria-label="模型 ID（缺失模型会自动加入提供商）" placeholder="模型 ID（缺失模型会自动加入提供商）" value={newModel} onChange={(e) => setNewModel(e.target.value)} />
            <button onClick={async () => {
              if (!newModel.trim() || !selectedProvider) return
              try { await api.setModel(newModel.trim(), selectedProvider); notify(`当前模型已设为 ${selectedProvider}:${newModel.trim()}`); setNewModel(''); await load(); await onChanged?.() } catch (err: any) { notify(err.message) }
            }}>设为当前</button>
          </div>
          <div className="model-list">
            {filteredModels.map((opt: any) => {
              const id = typeof opt === 'string' ? opt : opt.id
              return (
                <div className="list-row" key={id}>
                  <div><strong>{id}</strong><div className="muted small">{typeof opt === 'object' ? `${opt.name || ''} ${opt.context ? `· ${opt.context} ctx` : ''} ${opt.reasoning ? '· 推理' : ''}` : ''}</div></div>
                  <div className="row gap">
                    <button className="small" onClick={async () => { try { await api.setModel(id, selectedProvider); notify(`已切换至 ${id}`); await load(); await onChanged?.() } catch (err: any) { notify(err.message) } }}>使用</button>
                    <button className="small danger" onClick={async () => { try { await api.deleteProviderModel(selectedProvider, id); await load() } catch (err: any) { notify(err.message) } }}>移除</button>
                  </div>
                </div>
              )
            })}
            {!filteredModels.length && <Empty>该提供商暂无模型，手动输入模型 ID 或从目录搜索添加。</Empty>}
          </div>
        </Card>
        <Card title="目录搜索">
          <div className="row gap wrap">
            <input aria-label="搜索模型 / 提供商" className="grow" placeholder="搜索模型 / 提供商…" value={catalogQuery} onChange={(e) => setCatalogQuery(e.target.value)} />
            <button onClick={async () => {
              try { setCatalog(await api.catalog(catalogQuery, '')) } catch (err: any) { notify(err.message) }
            }}>搜索目录</button>
          </div>
          {catalog && (
            <>
              <div className="muted small">{catalog.counts ? JSON.stringify(catalog.counts) : ''} · 结果 {catalog.models?.length ?? 0}</div>
              <div className="list">
                {(catalog.models || []).slice(0, 60).map((item: any) => (
                  <div className="list-row" key={item.compositeId || item.id}>
                    <div><strong>{item.provider}/{item.id}</strong><div className="muted small">{item.name || ''} {item.context ? `· ${item.context} ctx` : ''} {item.reasoning ? '· 推理' : ''} {item.tool_call === false ? '· 无工具调用' : ''}</div></div>
                    <button className="small secondary" onClick={async () => {
                      try { await api.setModel(item.id, item.provider); notify(`已设为当前模型 ${item.provider}:${item.id}`); await load() } catch (err: any) { notify(err.message) }
                    }}>设为当前</button>
                  </div>
                ))}
              </div>
            </>
          )}
        </Card>
      </div>
      <Card title={`Providers（${Object.keys(providers).length}）`}>
        <div className="providers-grid">
          {Object.entries(providers).map(([name, entry]: any) => (
            <div className="provider-card" key={name}>
              <div className="row gap wrap">
                <strong>{name}</strong>
                {activeProvider === name && <Badge tone="ok">当前</Badge>}
                <span className="spacer" />
                <Badge tone={entry.key_status?.configured ? 'ok' : 'warn'}>{entry.key_status?.configured ? '密钥已配置' : '密钥未配置'}</Badge>
              </div>
              <div className="muted small">{entry.transport || entry.api || 'openai'} · {entry.base_url || '默认 endpoint'}</div>
              <div className="muted small">models: {(entry.models || []).length} · default: {entry.default_model || '—'} · key_env: {entry.key_env || entry.key_status?.key_env || '—'}</div>
              <div className="row gap wrap">
                <button className="small" onClick={async () => { try { const res = await api.testProvider(name); setTestResult(res); notify(res.ok ? `连接成功：${(res.models || []).length} 个模型` : `连接失败：${res.error || ''}`); await load() } catch (err: any) { notify(err.message) } }}>测试</button>
                <button className="small secondary" onClick={() => setEditProvider({ name, ...entry, models: entry.models || [] })}>编辑</button>
                <button className="small secondary" onClick={async () => { try { const res = await api.syncProviderModels(name); notify(`已同步 ${res.remote_count ?? 0} 个模型`); await load() } catch (err: any) { notify(err.message) } }}>同步模型</button>
                <button className="small danger" onClick={async () => {
                  if (!(await confirmDanger(`删除提供商 ${name}？`, '删除提供商'))) return
                  try { await api.removeProvider(name, true); await load() } catch (err: any) { notify(err.message) }
                }}>删除</button>
              </div>
              <div className="row gap wrap">
                <input aria-label="设置 API key" type="password" placeholder="设置 API key（仅写入 .env，不显示）" value={keyValue} onChange={(e) => setKeyValue(e.target.value)} autoComplete="off" />
                <button className="small secondary" onClick={async () => {
                  if (!keyValue) return
                  try { await api.setProviderKey(name, keyValue); setKeyValue(''); notify('密钥已保存（0600）'); await load() } catch (err: any) { notify(err.message) }
                }}>保存密钥</button>
              </div>
            </div>
          ))}
        </div>
        {testResult && <Pre value={testResult} limit={1500} />}
      </Card>
      <Card title={editProvider ? `编辑提供商：${editProvider.name}` : '添加提供商'} actions={editProvider ? <button className="small secondary" onClick={() => setEditProvider(null)}>取消编辑</button> : null}>
        {(() => {
          const form = editProvider || newProvider
          const setForm = (patch: any) => editProvider ? setEditProvider({ ...editProvider, ...patch }) : setNewProvider({ ...newProvider, ...patch })
          return (
            <>
              <div className="form-grid">
                {!editProvider && <label>名称<input value={form.name} onChange={(e) => setForm({ name: e.target.value })} placeholder="例如 custom:omnimaas 或 omnimaas" /></label>}
                <label>base_url<input value={form.base_url || ''} onChange={(e) => setForm({ base_url: e.target.value })} placeholder="https://api.example.com/v1" /></label>
                <label>api / transport<select value={form.transport || form.api || 'openai'} onChange={(e) => setForm({ transport: e.target.value, api: e.target.value })}>
                  <option value="openai">openai-compatible</option><option value="anthropic">anthropic</option><option value="responses">responses</option>
                </select></label>
                <label>key_env<input value={form.key_env || ''} onChange={(e) => setForm({ key_env: e.target.value })} placeholder="环境变量名（只存名称）" /></label>
                <label>default_model<input value={form.default_model || ''} onChange={(e) => setForm({ default_model: e.target.value })} /></label>
                <label>models（逗号分隔）<input value={Array.isArray(form.models) ? form.models.join(', ') : (form.models || '')} onChange={(e) => setForm({ models: e.target.value.split(',').map((item: string) => item.trim()).filter(Boolean) })} /></label>
              </div>
              <div className="row gap"><button onClick={() => void saveProvider()}>{editProvider ? '保存修改' : '添加提供商'}</button></div>
            </>
          )
        })()}
      </Card>
    </div>
  )
}
