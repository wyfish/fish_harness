import { useEffect, useRef, useState } from 'react'
import type { FishAPI } from '../api'
import { Badge, Card, Empty, PageHeader, Skeleton, type Notify } from '../ui'

function shortenPath(value: string, limit = 56): string {
  if (!value || value.length <= limit) return value || '—'
  const head = Math.ceil((limit - 1) / 2)
  const tail = Math.floor((limit - 1) / 2)
  return `${value.slice(0, head)}…${value.slice(-tail)}`
}

function LibraryThumb({ api, path, alt }: { api: FishAPI; path: string; alt: string }) {
  const holder = useRef<HTMLDivElement | null>(null)
  const [visible, setVisible] = useState(false)
  const [src, setSrc] = useState('')
  useEffect(() => {
    const node = holder.current
    if (!node || visible) return
    if (typeof IntersectionObserver === 'undefined') { setVisible(true); return }
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) { setVisible(true); observer.disconnect() }
    }, { rootMargin: '240px' })
    observer.observe(node)
    return () => observer.disconnect()
  }, [visible])
  useEffect(() => {
    if (!visible || src) return
    let cancelled = false
    api.libraryPreview(path).then((res: any) => {
      if (!cancelled && res?.base64) setSrc(`data:${res.mime || 'image/png'};base64,${res.base64}`)
    }).catch(() => null)
    return () => { cancelled = true }
  }, [visible, src, path])
  return (
    <div className="library-thumb" ref={holder}>
      {src ? <img src={src} alt={alt} loading="lazy" /> : <span className="library-thumb-fallback icon-card" aria-hidden="true">🖼</span>}
    </div>
  )
}

export default function LibraryPage({ api, notify }: { api: FishAPI; notify: Notify }) {
  const [data, setData] = useState<any>(null)
  const [query, setQuery] = useState('')
  const [tab, setTab] = useState<'images' | 'files' | 'links'>('images')
  const [preview, setPreview] = useState<any>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  const load = async () => {
    setLoading(true)
    try { setData(await api.library(query)); setError('') } catch (err: any) { setError(err.message) }
    setLoading(false)
  }
  useEffect(() => { void load() }, [query])

  const items = data?.[tab] || []
  const openPreview = async (item: any) => {
    const relative = item.value || item.path
    if (!relative) { notify('该资源没有本地路径'); return }
    try { setPreview(await api.libraryPreview(relative)) } catch (err: any) { notify(err.message) }
  }

  return (
    <div className="page">
      <PageHeader title="资源库" subtitle="会话与工作区中的图片、文件与链接" actions={<button className="secondary" onClick={() => void load()}>刷新</button>} />
      {error && <div className="error">{error}</div>}
      <div className="row gap wrap library-toolbar">
        <input aria-label="搜索资源库" className="grow" placeholder="搜索资源库…" value={query} onChange={(e) => setQuery(e.target.value)} />
        <span className="muted small library-root" title={data?.root || ''}>根目录：{shortenPath(data?.root || '—')} · 共 {data?.total ?? 0} 项</span>
      </div>
      <div className="tabs" role="tablist" aria-label="资源类型">
        <button role="tab" aria-selected={tab === 'images'} className={tab === 'images' ? 'active' : ''} onClick={() => { setTab('images'); setPreview(null) }}>图片 ({data?.images?.length ?? 0})</button>
        <button role="tab" aria-selected={tab === 'files'} className={tab === 'files' ? 'active' : ''} onClick={() => { setTab('files'); setPreview(null) }}>文件 ({data?.files?.length ?? 0})</button>
        <button role="tab" aria-selected={tab === 'links'} className={tab === 'links' ? 'active' : ''} onClick={() => { setTab('links'); setPreview(null) }}>链接 ({data?.links?.length ?? 0})</button>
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
          {loading && !items.length && <Skeleton rows={3} label="正在加载链接" />}
          {(items || []).map((item: any) => (
            <div className="list-row" key={item.id}>
              <div><strong>{item.label}</strong><div className="muted small">{item.value}</div></div>
              <button className="small secondary" onClick={() => window.fishDesktop?.openExternal ? window.fishDesktop.openExternal(item.value) : window.open(item.value, '_blank')}>打开</button>
            </div>
          ))}
          {!loading && !items.length && <div className="library-empty"><Empty>暂无链接</Empty><span className="muted small">在对话或工作区中出现的链接会汇总到这里。</span></div>}
        </div>
      ) : tab === 'images' ? (
        <div className="library-images">
          {loading && !items.length && <Skeleton rows={3} label="正在加载图片" />}
          {(items || []).map((item: any) => (
            <button type="button" key={item.id} className="library-item image-card" onClick={() => void openPreview(item)} title={item.value || item.label}>
              <LibraryThumb api={api} path={item.value || item.path} alt={item.label} />
              <span className="library-name">{item.label}</span>
              <span className="library-meta">{item.dir || '工作区根目录'} · {item.size ? `${item.size} B` : '—'}</span>
            </button>
          ))}
          {!loading && !items.length && (
            <div className="library-empty">
              <Empty>暂无图片</Empty>
              <span className="muted small">把图片放入工作区目录后点击刷新即可在资源库中预览。</span>
            </div>
          )}
        </div>
      ) : (
        <div className="list">
          {loading && !items.length && <Skeleton rows={4} label="正在加载文件" />}
          {(items || []).map((item: any) => (
            <button type="button" key={item.id} className="library-item list-row clickable" onClick={() => void openPreview(item)} title={item.value || item.label}>
              <span className="library-name">📄 {item.label}</span>
              <span className="library-meta">{item.dir || '工作区根目录'} · {item.size ? `${item.size} B` : '—'}</span>
            </button>
          ))}
          {!loading && !items.length && (
            <div className="library-empty">
              <Empty>暂无文件</Empty>
              <span className="muted small">工作区中的文档、代码与配置会显示在这里。</span>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
