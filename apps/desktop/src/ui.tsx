import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from 'react'

export type Notify = (message: string, action?: { label: string; run: () => void | Promise<void> }) => void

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


const COLOR_PRESETS = ['#4176e6', '#7aaaff', '#22c55e', '#f59e0b', '#ef4444', '#a78bfa', '#0f1115', '#64748b']

export function TokenField({ id, value, onChange, placeholder, label, presets }: {
  id?: string
  value: string
  onChange: (value: string) => void
  placeholder?: string
  label?: string
  presets?: string[]
}) {
  const tokens = value.split(',').map((item) => item.trim()).filter(Boolean)
  const [draft, setDraft] = useState('')
  const add = (raw: string) => {
    const parts = raw.split(/[,\n]/).map((item) => item.trim()).filter(Boolean)
    if (!parts.length) return
    onChange(Array.from(new Set([...tokens, ...parts])).join(', '))
    setDraft('')
  }
  const remove = (token: string) => onChange(tokens.filter((item) => item !== token).join(', '))
  return (
    <div className="token-field" role="group" aria-label={label || placeholder || '标签'}>
      {tokens.map((token) => (
        <span className="token-chip" key={token}>
          <span>{token}</span>
          <button type="button" className="token-remove" aria-label={`移除 ${token}`} onClick={() => remove(token)}>×</button>
        </span>
      ))}
      <input
        id={id}
        aria-label={label || placeholder || '添加标签'}
        value={draft}
        placeholder={tokens.length ? (placeholder || '添加…') : (placeholder || '输入后回车添加')}
        onChange={(event) => {
          const next = event.target.value
          if (next.includes(',') || next.includes('\n')) add(next)
          else setDraft(next)
        }}
        onKeyDown={(event) => {
          if (event.key === 'Enter') { event.preventDefault(); add(draft) }
          else if (event.key === 'Backspace' && !draft && tokens.length) remove(tokens[tokens.length - 1])
        }}
        onBlur={() => { if (draft.trim()) add(draft) }}
      />
      {presets && presets.length > 0 && (
        <span className="token-presets">
          {presets.filter((item) => !tokens.includes(item)).slice(0, 5).map((item) => (
            <button type="button" key={item} className="token-preset" onClick={() => add(item)}>{item}</button>
          ))}
        </span>
      )}
    </div>
  )
}

export function ColorWell({ id, value, onChange, label }: {
  id?: string
  value: string
  onChange: (value: string) => void
  label?: string
}) {
  const current = value || '#4176e6'
  return (
    <div className="color-well" role="group" aria-label={label || '颜色'}>
      <input id={id} type="color" aria-label={label || '颜色选择器'} value={current} onChange={(event) => onChange(event.target.value)} />
      <code>{current}</code>
      <div className="color-swatches" role="group" aria-label="预设颜色">
        {COLOR_PRESETS.map((color) => (
          <button
            type="button"
            key={color}
            className={`color-swatch ${current.toLowerCase() === color ? 'active' : ''}`}
            style={{ background: color }}
            aria-label={`选择颜色 ${color}`}
            aria-pressed={current.toLowerCase() === color}
            onClick={() => onChange(color)}
          />
        ))}
      </div>
    </div>
  )
}

export function Skeleton({ rows = 3, label = '正在加载' }: { rows?: number; label?: string }) {
  return (
    <div className="skeleton" role="status" aria-live="polite" aria-label={label}>
      {Array.from({ length: rows }).map((_, index) => <div className="skeleton-row" key={index} />)}
    </div>
  )
}

export type PromptOptions = {
  title: string
  label?: string
  description?: string
  defaultValue?: string
  placeholder?: string
  confirmLabel?: string
  required?: boolean
}
type PromptRequest = PromptOptions & { resolve: (value: string | null) => void }

let pendingPrompt: PromptRequest | null = null
const promptListeners = new Set<(request: PromptRequest | null) => void>()

export function promptText(options: PromptOptions): Promise<string | null> {
  return new Promise((resolve) => {
    if (pendingPrompt) {
      pendingPrompt.resolve(null)
      pendingPrompt = null
    }
    pendingPrompt = { ...options, resolve }
    promptListeners.forEach((listener) => listener(pendingPrompt))
  })
}

export function DialogHost() {
  const [request, setRequest] = useState<PromptRequest | null>(null)
  const [value, setValue] = useState('')
  const [error, setError] = useState('')
  const dialogRef = useRef<HTMLDivElement | null>(null)
  const inputRef = useRef<HTMLInputElement | null>(null)
  const previousFocus = useRef<HTMLElement | null>(null)

  useEffect(() => {
    const listener = (next: PromptRequest | null) => {
      if (next) {
        previousFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
        setRequest(next)
        setValue(next.defaultValue || '')
        setError('')
        window.setTimeout(() => {
          inputRef.current?.focus()
          inputRef.current?.select()
        }, 0)
      } else {
        setRequest(null)
      }
    }
    promptListeners.add(listener)
    return () => { promptListeners.delete(listener) }
  }, [])

  const close = (result: string | null) => {
    if (!request) return
    const current = request
    pendingPrompt = null
    promptListeners.forEach((listener) => listener(null))
    setRequest(null)
    current.resolve(result)
    window.setTimeout(() => previousFocus.current?.focus(), 0)
  }

  if (!request) return null
  const titleId = 'fish-prompt-title'
  const descId = request.description ? 'fish-prompt-description' : undefined
  const inputId = 'fish-prompt-input'
  const errorId = error ? 'fish-prompt-error' : undefined

  const submit = () => {
    const trimmed = value.trim()
    if (request.required && !trimmed) {
      setError('此项为必填项')
      inputRef.current?.focus()
      return
    }
    close(trimmed)
  }

  // Esc / Tab keydown focus trap for the modal dialog.
  const onKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.key === 'Escape') {
      event.preventDefault()
      close(null)
      return
    }
    if (event.key !== 'Tab') return
    const root = dialogRef.current
    if (!root) return
    const nodes = Array.from(root.querySelectorAll<HTMLElement>(
      'button, input, textarea, select, a[href], [tabindex]:not([tabindex="-1"])',
    )).filter((node) => !node.hasAttribute('disabled'))
    if (!nodes.length) return
    const first = nodes[0]
    const last = nodes[nodes.length - 1]
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault()
      last.focus()
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault()
      first.focus()
    }
  }

  return (
    <div className="dialog-scrim" onMouseDown={(event) => { if (event.target === event.currentTarget) close(null) }}>
      <div className="dialog" role="dialog" aria-modal="true" aria-labelledby={titleId} aria-describedby={descId} tabIndex={-1} ref={dialogRef} onKeyDown={onKeyDown}>
        <h2 id={titleId}>{request.title}</h2>
        {request.description && <p id={descId} className="muted small">{request.description}</p>}
        <label htmlFor={inputId} className="stack-label">{request.label || request.title}</label>
        <input
          id={inputId}
          ref={inputRef}
          value={value}
          placeholder={request.placeholder}
          aria-invalid={error ? 'true' : undefined}
          aria-describedby={errorId || descId}
          onChange={(event) => { setValue(event.target.value); if (error) setError('') }}
          onKeyDown={(event) => { if (event.key === 'Enter') { event.preventDefault(); submit() } }}
        />
        {error && <div id={errorId} className="field-error" role="alert">{error}</div>}
        <div className="dialog-actions">
          <button className="secondary" type="button" onClick={() => close(null)}>取消</button>
          <button type="button" onClick={submit}>{request.confirmLabel || '确定'}</button>
        </div>
      </div>
    </div>
  )
}

export async function confirmDanger(message: string, confirmLabel = '删除') {
  if (window.fishDesktop?.confirm) {
    const ok = await window.fishDesktop.confirm(message, { confirmLabel })
    return Boolean(ok)
  }
  return window.confirm(message)
}
