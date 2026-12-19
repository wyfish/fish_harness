import { useEffect, useState } from 'react'
import type { FishAPI } from '../api'
import { Badge, Card, Empty, PageHeader, type Notify } from '../ui'

export default function LibraryPage({ api, notify }: { api: FishAPI; notify: Notify }) {
  const [data, setData] = useState<any>(null)
  const [query, setQuery] = useState('')
  const [tab, setTab] = useState<'images' | 'files' | 'links'>('images')
  const [preview, setPreview] = useState<any>(null)
  const [error, setError] = useState('')

  const load = async () => {
    try { setData(await api.library(query)); setError('') } catch (err: any) { setError(err.message) }
  }
  useEffect(() => { void load() }, [query])

  const items = data?.[tab] || []
  return (
    <div className="page">
      <PageHeader title="资源库" subtitle="会话与工作区中的图片、文件与链接" actions={<button className="secondary" onClick={() => void load()}>刷新</button>} />
      {error && <div className="error">{error}</div>}
      <div className="row gap wrap">
        <input aria-label="搜索资源库" className="grow" placeholder="搜索资源库…" value={query} onChange={(e) => setQuery(e.target.value)} />
        <span className="muted small">根目录：{data?.root || '—'} · 共 {data?.total ?? 0} 项</span>
      </div>
      <div className="tabs">
        <button className={tab === 'images' ? 'active' : ''} onClick={() => setTab('images')}>图片 ({data?.images?.length ?? 0})</button>
        <button className={tab === 'files' ? 'active' : ''} onClick={() => setTab('files')}>文件 ({data?.files?.length ?? 0})</button>
        <button className={tab === 'links' ? 'active' : ''} onClick={() => setTab('links')}>链接 ({data?.links?.length ?? 0})</button>
      </div>
      {preview ? (
        <Card title={preview.name || preview.path} actions={<button className="small secondary" onClick={() => setPreview(null)}>返回资源库</button>}>
          {preview.kind === 'image' && preview.base64
            ? <img className="preview-image" src={`data:${preview.mime || 'image/png'};base64,${preview.base64}`} alt={preview.name || preview.path} />
            : <pre className="file-preview">{preview.too_large ? '文件过大，无法预览' : preview.content || ''}</pre>}
          {preview.truncated && <Badge tone="warn">内容已截断</Badge>}
        </Card>
      ) : tab === 'links' ? (
        <div className="list">
          {(items || []).map((item: any) => (
            <div className="list-row" key={item.id}>
              <div><strong>{item.label}</strong><div className="muted small">{item.value}</div></div>
              <button className="small secondary" onClick={() => window.fishDesktop?.openExternal ? window.fishDesktop.openExternal(item.value) : window.open(item.value, '_blank')}>打开</button>
            </div>
          ))}
          {!items.length && <Empty>暂无链接</Empty>}
        </div>
      ) : (
        <div className={tab === 'images' ? 'library-images' : 'list'}>
          {(items || []).map((item: any) => (
            <button key={item.id} className={`library-item ${tab === 'images' ? 'image-card' : 'list-row clickable'}`} onClick={async () => {
              if (!item.path) { notify('该资源没有本地路径'); return }
              try { setPreview(await api.libraryPreview(item.path)) } catch (err: any) { notify(err.message) }
            }}>
              <span>{tab === 'images' ? '🖼' : '📄'} {item.label}</span>
              <span className="muted small">{item.dir || item.path || ''} {item.size ? `· ${item.size} B` : ''}</span>
            </button>
          ))}
          {!items.length && <Empty>暂无资源</Empty>}
        </div>
      )}
    </div>
  )
}
