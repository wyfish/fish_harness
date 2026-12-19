import { useEffect, useState, type ReactNode } from 'react'

export type Notify = (message: string) => void

export function short(value: any, limit = 2000) {
  try { return JSON.stringify(value, null, 2).slice(0, limit) } catch { return String(value).slice(0, limit) }
}

export function Card({ title, actions, children, className = '' }: { title?: string; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="card-head">
          {title && <h3>{title}</h3>}
          <div className="row gap wrap">{actions}</div>
        </header>
      )}
      <div className="card-body">{children}</div>
    </section>
  )
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      <div className="row gap wrap">{actions}</div>
    </header>
  )
}

export function Badge({ children, tone = '' }: { children: ReactNode; tone?: string }) {
  return <span className={`badge ${tone}`}>{children}</span>
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>
}

export function useLoad<T = any>(loader: () => Promise<T>, deps: any[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const reload = async () => {
    setLoading(true)
    setError('')
    try { setData(await loader()) } catch (err: any) { setError(String(err?.message || err)) }
    setLoading(false)
  }
  useEffect(() => { void reload() }, deps)
  return { data, error, loading, reload, setData }
}

export function Pre({ value, limit = 4000 }: { value: any; limit?: number }) {
  return <pre>{short(value, limit)}</pre>
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (value: boolean) => void; label: string }) {
  return (
    <label className="row gap">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span>{label}</span>
    </label>
  )
}

export function Stat({ label, value }: { label: string; value: any }) {
  return <div className="stat"><span>{label}</span><strong>{value ?? '-'}</strong></div>
}

export function useLocalState<T>(key: string, initial: T): [T, (value: T) => void] {
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = localStorage.getItem(key)
      return raw ? JSON.parse(raw) : initial
    } catch { return initial }
  })
  const update = (next: T) => {
    setValue(next)
    try { localStorage.setItem(key, JSON.stringify(next)) } catch { /* ignore */ }
  }
  return [value, update]
}

export function confirmDanger(message: string) {
  return window.confirm(message)
}
