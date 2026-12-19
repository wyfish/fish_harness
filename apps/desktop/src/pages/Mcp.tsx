import { useEffect, useState } from 'react'
import type { FishAPI } from '../api'
import { Badge, Card, Empty, PageHeader, Pre, confirmDanger, type Notify } from '../ui'

export default function McpPage({ api, notify }: { api: FishAPI; notify: Notify }) {
  const [servers, setServers] = useState<any[]>([])
  const [logs, setLogs] = useState<any[]>([])
  const [error, setError] = useState('')
  const [name, setName] = useState('')
  const [transport, setTransport] = useState<'stdio' | 'http'>('stdio')
  const [command, setCommand] = useState('')
  const [args, setArgs] = useState('')
  const [url, setUrl] = useState('')
  const [env, setEnv] = useState('')
  const [headers, setHeaders] = useState('')
  const [trust, setTrust] = useState('full')
  const [toolsInclude, setToolsInclude] = useState('')
  const [toolsExclude, setToolsExclude] = useState('')
  const [tools, setTools] = useState<any>(null)
  const [importSource, setImportSource] = useState('claude')
  const [importPath, setImportPath] = useState('')

  const load = async () => {
    try {
      const [m, l] = await Promise.all([api.mcpServers(), api.mcpLogs(50)])
      setServers(m?.servers || m || [])
      setLogs(l?.logs || [])
      setError('')
    } catch (err: any) { setError(err.message) }
  }
  useEffect(() => { void load() }, [])

  const parseMap = (text: string) => {
    const out: Record<string, string> = {}
    for (const line of text.split(/\n|,/).map((item) => item.trim()).filter(Boolean)) {
      const idx = line.indexOf('=')
      if (idx > 0) out[line.slice(0, idx).trim()] = line.slice(idx + 1).trim()
    }
    return out
  }
  const parseList = (text: string) => text.split(/[\n,]/).map((item) => item.trim()).filter(Boolean)

  const add = async () => {
    if (!name.trim() || (transport === 'stdio' ? !command.trim() : !url.trim())) { notify('请填写名称和命令/URL'); return }
    const body: any = { name: name.trim(), trust }
    if (transport === 'stdio') {
      body.command = command.trim()
      body.args = args.split(/\s+/).map((item) => item.trim()).filter(Boolean)
      const parsedEnv = parseMap(env)
      if (Object.keys(parsedEnv).length) body.env = parsedEnv
    } else {
      body.url = url.trim()
      const parsedHeaders = parseMap(headers)
      if (Object.keys(parsedHeaders).length) body.headers = parsedHeaders
    }
    const include = parseList(toolsInclude)
    const exclude = parseList(toolsExclude)
    if (include.length) body.tools_include = include
    if (exclude.length) body.tools_exclude = exclude
    try {
      await api.addMcp(body)
      notify('已添加 MCP 服务器')
      setName(''); setCommand(''); setArgs(''); setUrl(''); setEnv(''); setHeaders(''); setToolsInclude(''); setToolsExclude('')
      await load()
    } catch (err: any) { setError(err.message) }
  }

  return (
    <div className="page">
      <PageHeader title="MCP" subtitle="MCP 服务器、工具过滤与活动日志" actions={<button className="secondary" onClick={() => void load()}>刷新</button>} />
      {error && <div className="error">{error}</div>}
      <Card title="添加 MCP 服务器">
        <div className="form-grid">
          <label>名称<input value={name} onChange={(e) => setName(e.target.value)} /></label>
          <label>传输<select value={transport} onChange={(e) => setTransport(e.target.value as any)}><option value="stdio">stdio</option><option value="http">HTTP / SSE</option></select></label>
          <label>信任策略<select value={trust} onChange={(e) => setTrust(e.target.value)}><option value="full">full</option><option value="prompt">prompt 每次审批</option><option value="deny">deny 禁止</option></select></label>
          {transport === 'stdio' ? (
            <>
              <label>命令<input value={command} onChange={(e) => setCommand(e.target.value)} placeholder="npx 或可执行文件路径" /></label>
              <label>参数（空格分隔）<input value={args} onChange={(e) => setArgs(e.target.value)} /></label>
              <label>环境变量（每行 KEY=VALUE）<textarea rows={2} value={env} onChange={(e) => setEnv(e.target.value)} /></label>
            </>
          ) : (
            <>
              <label>URL<input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" /></label>
              <label>Headers（每行 KEY=VALUE）<textarea rows={2} value={headers} onChange={(e) => setHeaders(e.target.value)} /></label>
            </>
          )}
          <label>工具 include（逗号分隔）<input value={toolsInclude} onChange={(e) => setToolsInclude(e.target.value)} /></label>
          <label>工具 exclude（逗号分隔）<input value={toolsExclude} onChange={(e) => setToolsExclude(e.target.value)} /></label>
        </div>
        <div className="row gap"><button onClick={() => void add()}>添加服务器</button></div>
      </Card>
      <Card title="导入 MCP 配置">
        <div className="row gap wrap">
          <label>来源<select value={importSource} onChange={(e) => setImportSource(e.target.value)}>
            <option value="claude">Claude Desktop</option><option value="cursor">Cursor</option><option value="codex">Codex</option><option value="hermes">Hermes</option>
          </select></label>
          <input aria-label="可选路径" placeholder="可选路径" value={importPath} onChange={(e) => setImportPath(e.target.value)} />
          <button className="secondary" onClick={async () => {
            try { const res = await api.importMcpConfig({ source: importSource, path: importPath || null }); notify(`已导入 ${res.count ?? 0} 个服务器`); await load() } catch (err: any) { notify(err.message) }
          }}>导入配置</button>
        </div>
      </Card>
      <div className="grid-2">
        {servers.map((server: any) => (
          <Card key={server.name} title={server.name} actions={
            <>
              <Badge>{server.transport || (server.url ? 'http' : 'stdio')}</Badge>
              <Badge tone={server.enabled === false ? 'warn' : 'ok'}>{server.enabled === false ? '停用' : '启用'}</Badge>
              <button className="small secondary" onClick={async () => {
                try { const res = await api.mcpAction(server.name, 'test'); notify(res.ok ? `连接成功：${(res.tools || []).length} 个工具` : `连接失败：${res.error || ''}`); await load() } catch (err: any) { notify(err.message) }
              }}>测试</button>
              <button className="small secondary" onClick={async () => {
                try { setTools(await api.mcpTools(server.name)) } catch (err: any) { notify(err.message) }
              }}>工具</button>
              <button className="small secondary" onClick={async () => {
                try { await api.mcpAction(server.name, server.enabled === false ? 'enable' : 'disable'); await load() } catch (err: any) { notify(err.message) }
              }}>{server.enabled === false ? '启用' : '停用'}</button>
              <button className="small danger" onClick={async () => {
                if (!(await confirmDanger(`删除 MCP 服务器 ${server.name}？`, '删除服务器'))) return
                try { await api.removeMcp(server.name); await load() } catch (err: any) { notify(err.message) }
              }}>删除</button>
            </>
          }>
            <div className="kv"><span>命令 / URL</span><code>{server.command || server.url || '—'} {server.args?.length ? server.args.join(' ') : ''}</code></div>
            <div className="kv"><span>信任</span><span>{server.trust || 'full'}</span></div>
            <div className="kv"><span>工具过滤</span><span>include {JSON.stringify(server.tool_filter?.include ?? null)} · exclude {JSON.stringify(server.tool_filter?.exclude ?? [])}</span></div>
          </Card>
        ))}
        {!servers.length && <Empty>暂无 MCP 服务器</Empty>}
      </div>
      {tools && (
        <Card title={`工具列表：${tools.name || ''}`} actions={<button className="small secondary" onClick={() => setTools(null)}>关闭</button>}>
          {!tools.ok && <div className="error">{tools.error || '加载失败'}</div>}
          <div className="list">{(tools.tools || []).map((tool: any) => (
            <div className="list-row" key={tool.name}><div><strong>{tool.name}</strong><div className="muted small">{tool.description || ''}</div></div><Badge tone={tool.allowed ? 'ok' : 'warn'}>{tool.allowed ? '允许' : '过滤'}</Badge></div>
          ))}</div>
          <div className="row gap wrap">
            <input aria-label="include（逗号分隔，留空表示全部）" placeholder="include（逗号分隔，留空表示全部）" id="mcp-include" />
            <input aria-label="exclude（逗号分隔）" placeholder="exclude（逗号分隔）" id="mcp-exclude" />
            <button className="small" onClick={async () => {
              const inc = (document.getElementById('mcp-include') as HTMLInputElement)?.value || ''
              const exc = (document.getElementById('mcp-exclude') as HTMLInputElement)?.value || ''
              try {
                await api.updateMcpTools(tools.name, inc.trim() ? parseList(inc) : null, parseList(exc))
                notify('已保存工具过滤'); setTools(await api.mcpTools(tools.name)); await load()
              } catch (err: any) { notify(err.message) }
            }}>保存过滤</button>
          </div>
        </Card>
      )}
      <Card title={`活动日志（${logs.length}）`}>
        {!logs.length ? <Empty>暂无 MCP 活动日志</Empty> : (
          <div className="list">{logs.map((entry: any, index: number) => (
            <div className="list-row" key={entry.id || index}>
              <div><strong>{entry.kind || 'event'} · {entry.server || ''}</strong><div className="muted small">{entry.ts || ''} {entry.tool ? `· ${entry.tool}` : ''} {entry.detail || ''}</div>{entry.error && <div className="error-inline">{entry.error}</div>}</div>
              <Badge tone={entry.ok === false ? 'danger' : 'ok'}>{entry.ok === false ? '失败' : '成功'}</Badge>
            </div>
          ))}</div>
        )}
      </Card>
    </div>
  )
}
