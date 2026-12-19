import { useEffect, useMemo, useState } from 'react'
import type { FishAPI } from '../api'
import { Badge, Card, Empty, PageHeader, Pre, type Notify } from '../ui'

export default function ConfigPage({ api, notify, onChanged }: { api: FishAPI; notify: Notify; onChanged?: () => Promise<void> | void }) {
  const [schema, setSchema] = useState<any>(null)
  const [raw, setRaw] = useState<any>({})
  const [query, setQuery] = useState('')
  const [values, setValues] = useState<Record<string, any>>({})
  const [rawText, setRawText] = useState('')
  const [error, setError] = useState('')
  const [showRaw, setShowRaw] = useState(false)

  const load = async () => {
    try {
      const [sc, cfg] = await Promise.all([api.configSchema(), api.config()])
      setSchema(sc)
      setRaw(cfg || {})
      setRawText(JSON.stringify(cfg || {}, null, 2))
      const next: Record<string, any> = {}
      for (const group of sc.groups || []) {
        for (const field of group.fields || []) next[field.key] = field.value ?? field.default
      }
      setValues(next)
      setError('')
    } catch (err: any) { setError(err.message) }
  }
  useEffect(() => { void load() }, [])

  const groups = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return (schema?.groups || []).map((group: any) => ({
      ...group,
      fields: (group.fields || []).filter((field: any) => !needle || `${group.title} ${group.id} ${field.label} ${field.key} ${field.description || ''}`.toLowerCase().includes(needle)),
    })).filter((group: any) => group.fields.length)
  }, [schema, query])

  const saveField = async (field: any, value: any) => {
    try {
      await api.setConfig(field.key, value)
      notify(`已保存 ${field.label}`)
      await load()
      await onChanged?.()
    } catch (err: any) { notify(`保存失败：${err.message}`) }
  }

  const resetField = async (field: any) => {
    try { await api.unsetConfig(field.key); notify(`已重置 ${field.label}`); await load(); await onChanged?.() } catch (err: any) { notify(err.message) }
  }

  const renderField = (field: any) => {
    const value = values[field.key]
    const set = (next: any) => setValues((prev) => ({ ...prev, [field.key]: next }))
    if (field.type === 'bool') {
      return <input type="checkbox" aria-label="启用此项" checked={Boolean(value)} onChange={(e) => set(e.target.checked)} />
    }
    if (field.type === 'select') {
      return (
        <select aria-label="配置选项" value={String(value ?? '')} onChange={(e) => set(e.target.value)}>
          {(field.options || []).map((opt: string) => <option key={opt} value={opt}>{opt}</option>)}
        </select>
      )
    }
    if (field.type === 'number') {
      return <input type="number" aria-label="数值" value={value ?? ''} onChange={(e) => set(e.target.value === '' ? '' : Number(e.target.value))} />
    }
    if (field.type === 'textarea') {
      return <textarea aria-label="配置文本" rows={3} value={value ?? ''} onChange={(e) => set(e.target.value)} />
    }
    return <input aria-label="配置值" value={value ?? ''} onChange={(e) => set(e.target.value)} />
  }

  return (
    <div className="page">
      <PageHeader title="配置" subtitle="模型、上下文、记忆、工具与安全配置（类型化编辑 + Raw 高级模式）" actions={
        <>
          <input aria-label="搜索配置项（上下文、压缩、记忆、权限）" placeholder="搜索配置项（上下文、压缩、记忆、权限…）" value={query} onChange={(e) => setQuery(e.target.value)} />
          <button className="secondary" onClick={() => void load()}>刷新</button>
          <button className="secondary" onClick={() => setShowRaw(!showRaw)}>{showRaw ? '隐藏 Raw' : 'Raw 高级编辑'}</button>
        </>
      } />
      {error && <div className="error">{error}</div>}
      {showRaw && (
        <Card title="Raw home config" actions={<button className="small" onClick={async () => {
          try {
            const parsed = JSON.parse(rawText)
            for (const [key, value] of Object.entries(parsed)) await api.setConfig(key, value)
            notify('已写入 Raw 配置'); await load(); await onChanged?.()
          } catch (err: any) { notify(`Raw 配置保存失败：${err.message}`) }
        }}>保存 Raw</button>}>
          <textarea aria-label="原始配置 JSON" rows={14} value={rawText} onChange={(e) => setRawText(e.target.value)} />
          <div className="muted small">当前 raw config：{JSON.stringify(raw).slice(0, 400)}</div>
        </Card>
      )}
      {groups.map((group: any) => (
        <Card key={group.id} title={group.title}>
          {group.description && <div className="muted small">{group.description}</div>}
          <div className="config-list">
            {group.fields.map((field: any) => {
              const value = values[field.key]
              const dirty = JSON.stringify(value) !== JSON.stringify(field.value ?? field.default)
              return (
                <div className="config-row" key={field.key}>
                  <div className="config-label">
                    <div><strong>{field.label}</strong> {field.modified && <Badge tone="ok">已修改</Badge>} {dirty && <Badge tone="warn">未保存</Badge>}</div>
                    <div className="muted small">{field.key} · {field.description || ''}</div>
                  </div>
                  <div className="config-control">
                    {renderField(field)}
                    <button className="small" onClick={() => void saveField(field, value)}>保存</button>
                    <button className="small secondary" onClick={() => void resetField(field)} title="重置为默认">重置</button>
                  </div>
                </div>
              )
            })}
          </div>
        </Card>
      ))}
      {!groups.length && <Empty>没有匹配的配置项</Empty>}
      <Card title="有效配置预览"><Pre value={schema?.effective || raw} limit={4000} /></Card>
    </div>
  )
}
