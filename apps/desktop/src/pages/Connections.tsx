import { useEffect, useState } from 'react'
import type { FishAPI } from '../api'
import { Badge, Card, Empty, PageHeader, Pre, confirmDanger, promptText, type Notify } from '../ui'

export default function ConnectionsPage({ api, notify }: { api: FishAPI; notify: Notify }) {
  const [tab, setTab] = useState<'apps' | 'messaging' | 'connectors'>('apps')
  return (
    <div className="page">
      <PageHeader title="连接" subtitle="应用账号、消息平台与连接器 OAuth 授权" />
      <div className="tabs">
        <button className={tab === 'apps' ? 'active' : ''} onClick={() => setTab('apps')}>应用连接</button>
        <button className={tab === 'messaging' ? 'active' : ''} onClick={() => setTab('messaging')}>消息平台</button>
        <button className={tab === 'connectors' ? 'active' : ''} onClick={() => setTab('connectors')}>连接器目录 / OAuth</button>
      </div>
      {tab === 'apps' && <AppsPane api={api} notify={notify} />}
      {tab === 'messaging' && <MessagingPane api={api} notify={notify} />}
      {tab === 'connectors' && <ConnectorsPane api={api} notify={notify} />}
    </div>
  )
}

function AppsPane({ api, notify }: { api: FishAPI; notify: Notify }) {
  const [data, setData] = useState<any>({ categories: [], apps: [], accounts: [] })
  const [slug, setSlug] = useState('')
  const [alias, setAlias] = useState('')
  const [token, setToken] = useState('')
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const load = async () => { try { setData(await api.connectionsApps()); setError('') } catch (err: any) { setError(err.message) } }
  useEffect(() => { void load() }, [])
  const apps = (data.apps || []).filter((app: any) => !query.trim() || `${app.name} ${app.slug} ${app.description}`.toLowerCase().includes(query.trim().toLowerCase()))
  const accountsBySlug = (slugValue: string) => (data.accounts || []).filter((acc: any) => acc.slug === slugValue)
  return (
    <div className="pane-col">
      {error && <div className="error">{error}</div>}
      <div className="row gap wrap">
        <input aria-label="搜索应用" placeholder="搜索应用…" value={query} onChange={(e) => setQuery(e.target.value)} />
        <button className="secondary" onClick={() => void load()}>刷新</button>
      </div>
      <Card title="连接应用账号">
        <div className="form-grid">
          <label>应用<select value={slug} onChange={(e) => setSlug(e.target.value)}>
            <option value="">选择应用</option>{data.apps?.map((app: any) => <option key={app.slug} value={app.slug}>{app.name}</option>)}
          </select></label>
          <label>账号别名<input value={alias} onChange={(e) => setAlias(e.target.value)} placeholder="例如 工作账号" /></label>
          <label>凭据 Token（仅本次提交，写入 0600 凭据文件）<input type="password" value={token} onChange={(e) => setToken(e.target.value)} autoComplete="off" /></label>
        </div>
        <div className="row gap"><button onClick={async () => {
          if (!slug || !token.trim()) { notify('请选择应用并填写凭据'); return }
          try { await api.connectApp(slug, alias || slug, token); notify('已连接应用账号'); setToken(''); setAlias(''); await load() } catch (err: any) { notify(err.message) }
        }}>连接</button><span className="muted small">连接后凭据不会回显；可随时断开。</span></div>
      </Card>
      <div className="grid-2">
        {apps.map((app: any) => {
          const accounts = accountsBySlug(app.slug)
          return (
            <Card key={app.slug} title={`${app.name} ${accounts.length ? `· ${accounts.length} 个账号` : ''}`} actions={<>
              <Badge>{app.category || 'app'}</Badge>
              {app.no_sign_in && <Badge tone="ok">免登录</Badge>}
            </>}>
              <div className="muted">{app.description}</div>
              {accounts.map((acc: any) => (
                <div className="list-row" key={acc.id}>
                  <div><strong>{acc.alias || acc.name}</strong><div className="muted small">{acc.configured ? '凭据已配置' : '未配置凭据'} · {acc.connected_at || ''}</div></div>
                  <div className="row gap">
                    <button className="small secondary" onClick={async () => {
                      const next = await promptText({ title: '重命名账号', label: '账号别名', defaultValue: acc.alias || acc.name, required: true, confirmLabel: '重命名' })
                      if (next?.trim()) { try { await api.renameAppAccount(app.slug, acc.id, next.trim()); await load() } catch (err: any) { notify(err.message) } }
                    }}>重命名</button>
                    <button className="small danger" onClick={async () => {
                      if (!(await confirmDanger(`断开 ${acc.alias || acc.name}？`, '断开连接'))) return
                      try { await api.disconnectApp(app.slug, acc.id); await load() } catch (err: any) { notify(err.message) }
                    }}>断开</button>
                  </div>
                </div>
              ))}
              {!accounts.length && <button className="small secondary" onClick={() => setSlug(app.slug)}>选择此应用连接</button>}
            </Card>
          )
        })}
        {!apps.length && <Empty>暂无应用连接</Empty>}
      </div>
    </div>
  )
}

function MessagingPane({ api, notify }: { api: FishAPI; notify: Notify }) {
  const [platforms, setPlatforms] = useState<any[]>([])
  const [drafts, setDrafts] = useState<Record<string, Record<string, any>>>({})
  const [qr, setQr] = useState<any>(null)
  const [qrStatus, setQrStatus] = useState<any>(null)
  const [error, setError] = useState('')
  const load = async () => {
    try { const res = await api.messagingPlatforms(); setPlatforms(res.platforms || []); setError('') } catch (err: any) { setError(err.message) }
  }
  useEffect(() => { void load() }, [])

  const save = async (platform: any, values: Record<string, any>) => {
    try {
      await api.updateMessagingPlatform(platform.id, values)
      notify(`已保存 ${platform.name}`); await load()
    } catch (err: any) { notify(err.message) }
  }

  return (
    <div className="pane-col">
      {error && <div className="error">{error}</div>}
      <div className="row gap"><button className="secondary" onClick={() => void load()}>刷新</button></div>
      {platforms.map((platform: any) => {
        const draft = drafts[platform.id] || {}
        return (
          <Card key={platform.id} title={`${platform.name} · ${platform.enabled ? '已启用' : '未启用'} ${platform.configured ? '· 已配置' : ''}`} actions={
            <>
              <Badge tone={platform.state === 'connected' ? 'ok' : ''}>{platform.state || '—'}</Badge>
              <button className="small secondary" onClick={() => void save(platform, { ...Object.fromEntries((platform.fields || []).map((f: any) => [f.key, f.value || ''])), ...draft, enabled: !platform.enabled, paired: platform.enabled })}>{platform.enabled ? '停用' : '启用'}</button>
            </>
          }>
            <div className="muted">{platform.domain || platform.description || platform.intro}</div>
            <div className="form-grid">
              {(platform.fields || []).map((field: any) => (
                <label key={field.key}>{field.label}{field.secret && <span className="muted small">（不显示已存值）</span>}
                  <input type={field.secret ? 'password' : 'text'} value={draft[field.key] ?? (field.secret ? '' : field.value ?? '')}
                    placeholder={field.placeholder || field.saved ? (field.saved ? '已保存，留空保持不变' : field.placeholder) : field.placeholder}
                    autoComplete="off"
                    onChange={(e) => setDrafts((prev) => ({ ...prev, [platform.id]: { ...(prev[platform.id] || {}), [field.key]: e.target.value } }))} />
                </label>
              ))}
            </div>
            {platform.id === 'weixin' && (
              <div className="row gap wrap">
                <button className="secondary" onClick={async () => {
                  try {
                    const started = await api.startWeixinQR()
                    setQr(started)
                    const poll = window.setInterval(async () => {
                      try {
                        const status = await api.pollWeixinQR(started.qrcode, started.base_url || '')
                        setQrStatus(status)
                        if (['confirmed', 'connected', 'done', 'expired', 'error'].includes(status.state)) { window.clearInterval(poll); await load() }
                      } catch { /* keep polling */ }
                    }, 2000)
                  } catch (err: any) { notify(err.message) }
                }}>微信扫码登录</button>
                {qr && <span className="muted small">扫码链接：<code>{qr.url || qr.qrcode}</code> · 状态：{qrStatus?.state || '等待扫码'}</span>}
              </div>
            )}
            <div className="row gap wrap">
              <button onClick={() => void save(platform, { ...Object.fromEntries((platform.fields || []).map((f: any) => [f.key, f.value || ''])), ...draft, enabled: true, paired: true })}>保存并启用</button>
              <button className="secondary" onClick={() => setDrafts((prev) => ({ ...prev, [platform.id]: {} }))}>清空草稿</button>
            </div>
            <div className="grid-2">
              <div>
                <div className="muted small">待批准配对（{platform.pending?.length ?? platform.pending_count ?? 0}）</div>
                {(platform.pending || []).map((user: any) => (
                  <div className="list-row" key={user.user_id}><span>{user.user_name || user.user_id}</span>
                    <button className="small" onClick={async () => { try { await api.approveMessagingPairing(platform.id, user.user_id); notify('已批准配对'); await load() } catch (err: any) { notify(err.message) } }}>批准</button></div>
                ))}
                {!(platform.pending || []).length && <div className="muted small">暂无待审批</div>}
              </div>
              <div>
                <div className="muted small">已批准用户</div>
                {(platform.approved || []).map((user: any) => (
                  <div className="list-row" key={user.user_id}><span>{user.user_name || user.user_id}</span>
                    <button className="small danger" onClick={async () => { try { await api.revokeMessagingPairing(platform.id, user.user_id); await load() } catch (err: any) { notify(err.message) } }}>撤销</button></div>
                ))}
                {!(platform.approved || []).length && <div className="muted small">暂无已批准用户</div>}
              </div>
            </div>
          </Card>
        )
      })}
      {!platforms.length && <Empty>暂无消息平台配置</Empty>}
    </div>
  )
}

function ConnectorsPane({ api, notify }: { api: FishAPI; notify: Notify }) {
  const [data, setData] = useState<any>({ connectors: [] })
  const [selected, setSelected] = useState('linear')
  const [authUrl, setAuthUrl] = useState('')
  const [stateToken, setStateToken] = useState('')
  const [code, setCode] = useState('')
  const [callbackState, setCallbackState] = useState('')
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const load = async () => { try { setData(await api.connectorCatalog()); setError('') } catch (err: any) { setError(err.message) } }
  useEffect(() => { void load() }, [])
  const start = async () => {
    try {
      const res = await api.connectorOAuthStart(selected)
      setAuthUrl(res.authorization_url || ''); setStateToken(res.state || ''); setCallbackState(res.state || '')
      setStatus(res.authorization_url ? '已生成一次性 state，请在浏览器完成授权后粘贴授权码' : '未返回授权地址')
    } catch (err: any) { setStatus(`OAuth 启动失败：${err.message}`) }
  }
  const finish = async () => {
    try {
      const res = await api.connectorOAuthCallback(selected, code, callbackState)
      setStatus(res.connected ? 'OAuth 授权成功，token 已以 0600 保存' : '授权失败')
      setCode(''); await load()
    } catch (err: any) { setStatus(`OAuth 回调失败：${err.message}`) }
  }
  return (
    <div className="pane-col">
      {error && <div className="error">{error}</div>}
      <div className="row gap"><button className="secondary" onClick={() => void load()}>刷新</button></div>
      <div className="grid-2">{(data.connectors || []).map((item: any) => (
        <Card key={item.id} title={`${item.name} · ${item.connected ? '已连接' : item.enabled ? '已启用' : '未连接'}`}>
          <div className="muted">{item.description}</div>
          <div className="row gap wrap">
            <button className="small" onClick={async () => { try { await api.toggleConnector(item.id, !item.enabled); await load() } catch (err: any) { notify(err.message) } }}>{item.enabled ? '停用' : '启用'}</button>
            <button className="small secondary" onClick={() => { setSelected(item.id); setStatus('') }}>选择 OAuth</button>
          </div>
        </Card>
      ))}
      {!(data.connectors || []).length && <Empty>暂无连接器</Empty>}</div>
      <Card title="连接器 OAuth 授权">
        <div className="row gap wrap">
          <label>连接器<select value={selected} onChange={(e) => setSelected(e.target.value)}>
            {(data.connectors || []).length ? (data.connectors || []).map((item: any) => <option key={item.id} value={item.id}>{item.name}</option>) : (
              <><option value="linear">Linear</option><option value="notion">Notion</option><option value="tencent_docs">腾讯文档</option><option value="tencent_meeting">腾讯会议</option></>
            )}
          </select></label>
          <button onClick={start}>开始 OAuth 授权</button>
          <button className="secondary" onClick={() => { if (authUrl) window.fishDesktop?.openExternal ? window.fishDesktop.openExternal(authUrl) : window.open(authUrl, '_blank') }} disabled={!authUrl}>打开授权页</button>
          <button className="secondary" onClick={() => navigator.clipboard?.writeText(authUrl)} disabled={!authUrl}>复制授权地址</button>
        </div>
        {authUrl && <div className="kv"><span>授权地址</span><code>{authUrl}</code></div>}
        {stateToken && <div className="kv"><span>state</span><code>{stateToken}</code></div>}
        <div className="row gap wrap">
          <input aria-label="授权码" placeholder="授权码" value={code} onChange={(e) => setCode(e.target.value)} />
          <input aria-label="state" placeholder="state" value={callbackState} onChange={(e) => setCallbackState(e.target.value)} />
          <button onClick={() => void finish()} disabled={!code || !callbackState}>完成授权回调</button>
        </div>
        {status && <div className="muted">{status}</div>}
        <div className="muted small">凭据通过环境变量 FISH_OAUTH_* 提供；授权 token 保存于 0600 文件，API 不回显。</div>
      </Card>
    </div>
  )
}
