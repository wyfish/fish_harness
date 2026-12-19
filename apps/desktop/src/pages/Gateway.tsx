import { useEffect, useState } from 'react'
import type { FishAPI } from '../api'
import { Badge, Card, Empty, PageHeader, Pre, short, type Notify } from '../ui'

export default function GatewayPage({ api, notify }: { api: FishAPI; notify: Notify }) {
  const [gateway, setGateway] = useState<any>(null)
  const [routes, setRoutes] = useState<any[]>([])
  const [devices, setDevices] = useState<any[]>([])
  const [platform, setPlatform] = useState('telegram')
  const [pairCode, setPairCode] = useState('')
  const [pairs, setPairs] = useState<any[]>([])
  const [remoteName, setRemoteName] = useState('desktop')
  const [code, setCode] = useState('')
  const [token, setToken] = useState('')
  const [messages, setMessages] = useState<any[]>([])
  const [sendText, setSendText] = useState('')
  const [clientStatus, setClientStatus] = useState<any>(null)
  const [error, setError] = useState('')

  const loadRemote = async () => {
    try { const res = await api.remoteDevices(); setDevices(res.devices || []) } catch (err: any) { notify(err.message) }
  }
  const load = async () => {
    try {
      const [g, r] = await Promise.all([api.gateway(), api.gatewayRoutes().catch(() => null)])
      setGateway(g); setRoutes(r?.routes || r?.items || (Array.isArray(r) ? r : [])); setError('')
      await loadRemote()
    } catch (err: any) { setError(err.message) }
  }
  useEffect(() => { void load() }, [])

  const loadPairs = async () => {
    try { const res = await api.gatewayPairs(platform); setPairs(res[platform] || res.pairs?.[platform] || (Array.isArray(res) ? res : [])) } catch (err: any) { notify(err.message) }
  }

  return (
    <div className="page">
      <PageHeader title="网关" subtitle="IM 网关状态、路由、配对审批与远程设备" actions={<button className="secondary" onClick={() => void load()}>刷新</button>} />
      {error && <div className="error">{error}</div>}
      <div className="grid-2">
        <Card title="网关状态">
          <div className="row gap wrap">
            <Badge>路由 {gateway?.routes ?? 0}</Badge>
            <Badge tone={gateway?.pending ? 'warn' : ''}>待配对 {gateway?.pending ?? 0}</Badge>
            {(gateway?.configured_adapters || []).map((item: string) => <Badge key={item} tone="ok">{item}</Badge>)}
          </div>
          <Pre value={gateway?.adapters || gateway} limit={1600} />
        </Card>
        <Card title="配对审批">
          <div className="row gap wrap">
            <select value={platform} onChange={(e) => setPlatform(e.target.value)}>
              {['telegram', 'weixin', 'qq', 'feishu', 'http', 'filequeue', 'memory'].map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
            <button className="small secondary" onClick={() => void loadPairs()}>查看待配对</button>
            <input aria-label="配对码" placeholder="配对码" value={pairCode} onChange={(e) => setPairCode(e.target.value)} />
            <button onClick={async () => { try { await api.pairApprove(platform, pairCode); setPairCode(''); notify('已批准配对'); await load() } catch (err: any) { notify(err.message) } }}>批准配对</button>
          </div>
          {pairs.length > 0 && <Pre value={pairs} limit={2000} />}
        </Card>
      </div>
      <Card title="路由">
        {routes.length ? <Pre value={routes} limit={4000} /> : <Empty>暂无活跃网关路由</Empty>}
      </Card>
      <Card title="远程设备" actions={<button className="secondary" onClick={() => void loadRemote()}>刷新设备</button>}>
        <div className="row gap wrap">
          <input aria-label="设备名称" value={remoteName} onChange={(e) => setRemoteName(e.target.value)} placeholder="设备名称" />
          <button onClick={async () => { try { const res = await api.remotePairStart(remoteName); setCode(res.code || ''); await loadRemote() } catch (err: any) { notify(err.message) } }}>生成配对码</button>
          {code && <code className="pair-code">{code}</code>}
        </div>
        <div className="muted small">在另一台设备提交配对码后，该设备获得独立 token，通过 /remote/client/messages 收发消息。</div>
        <div className="list">{devices.map((device: any) => (
          <div className="list-row" key={device.id}>
            <div><strong>{device.name || device.id}</strong><div className="muted small">{device.id} · {device.revoked ? '已撤销' : '有效'} · {device.created_at || ''}</div></div>
            <button className="small danger" disabled={device.revoked} onClick={async () => { try { await api.remoteRevoke(device.id); await loadRemote(); notify('已撤销设备') } catch (err: any) { notify(err.message) } }}>撤销配对</button>
          </div>
        ))}
        {!devices.length && <Empty>暂无远程设备</Empty>}</div>
      </Card>
      <Card title="远程客户端调试">
        <div className="row gap wrap">
          <input aria-label="设备 token" className="grow" type="password" placeholder="设备 token" value={token} onChange={(e) => setToken(e.target.value)} autoComplete="off" />
          <button onClick={async () => {
            try { const res = await api.remoteClientStatus(token); setClientStatus(res); notify(`设备 ${res.device?.name || res.device?.id} · 待处理 ${res.messages_pending ?? 0}`) } catch (err: any) { notify(err.message) }
          }}>远程客户端状态</button>
          <button className="secondary" onClick={async () => {
            try { const res = await api.remoteClientMessages(token); setMessages(res.messages || []) } catch (err: any) { notify(err.message) }
          }}>拉取远程消息</button>
        </div>
        {clientStatus && <Pre value={clientStatus} limit={1500} />}
        <div className="row gap wrap">
          <input aria-label="通过远程客户端发送文本" className="grow" placeholder="通过远程客户端发送文本…" value={sendText} onChange={(e) => setSendText(e.target.value)} />
          <button className="secondary" onClick={async () => {
            if (!sendText.trim()) return
            try { await api.remoteClientSend(token, sendText.trim()); setSendText(''); notify('已发送远程消息') } catch (err: any) { notify(err.message) }
          }}>发送</button>
        </div>
        <div className="list">{messages.map((message: any) => (
          <div className="list-row" key={message.id}><div><strong>{message.device_id || message.role || '消息'}</strong><div className="muted small">{message.text || short(message, 300)}</div></div><Badge>{message.status || '—'}</Badge></div>
        ))}
        {!messages.length && <Empty>暂无远程消息</Empty>}</div>
      </Card>
    </div>
  )
}
