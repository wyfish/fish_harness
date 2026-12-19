export type DesktopConfig = {
  baseUrl: string
  token: string
  platform: string
  version: string
  home?: string
  python?: string
}

declare global {
  interface Window {
    fishDesktop?: {
      getConfig: () => Promise<DesktopConfig>
      platform?: string
      isElectron?: boolean
    }
    __FISH_READY__?: boolean
  }
}

export async function getDesktopConfig(): Promise<DesktopConfig> {
  if (window.fishDesktop?.getConfig) {
    return window.fishDesktop.getConfig()
  }
  const params = new URLSearchParams(window.location.search)
  return {
    baseUrl: params.get('baseUrl') || '/api/v1',
    token: params.get('token') || localStorage.getItem('fish.consoleToken') || '',
    platform: 'web',
    version: 'dev',
  }
}

export class FishAPI {
  constructor(public baseUrl: string, public token: string) {}

  async request(path: string, options: RequestInit = {}): Promise<any> {
    const headers: Record<string, string> = { ...(options.headers as Record<string, string> || {}) }
    if (this.token) headers['X-Fish-Token'] = this.token
    if (options.body && !headers['Content-Type']) headers['Content-Type'] = 'application/json'
    const response = await fetch(this.baseUrl + path, { ...options, headers })
    const text = await response.text()
    let payload: any = {}
    try { payload = text ? JSON.parse(text) : {} } catch { payload = { text } }
    if (!response.ok) {
      throw new Error(payload?.error || `HTTP ${response.status}`)
    }
    return payload
  }

  get(path: string) { return this.request(path) }
  post(path: string, body: any = {}) {
    return this.request(path, { method: 'POST', body: JSON.stringify(body) })
  }
  put(path: string, body: any = {}) {
    return this.request(path, { method: 'PUT', body: JSON.stringify(body) })
  }
  del(path: string) { return this.request(path, { method: 'DELETE' }) }

  overview() { return this.get('/overview') }
  doctor() { return this.get('/doctor') }
  sessions(all = false) { return this.get(`/sessions${all ? '?all=1' : ''}`) }
  createSession(body: any = {}) { return this.post('/sessions', body) }
  sessionDetail(id: string) { return this.get(`/sessions/${encodeURIComponent(id)}`) }
  renameSession(id: string, title: string) {
    return this.post(`/sessions/${encodeURIComponent(id)}/rename`, { title })
  }
  pinSession(id: string, pinned: boolean) {
    return this.post(`/sessions/${encodeURIComponent(id)}/pin`, { pinned })
  }
  archiveSession(id: string, archived: boolean) {
    return this.post(`/sessions/${encodeURIComponent(id)}/archive`, { archived })
  }
  deleteSession(id: string) { return this.del(`/sessions/${encodeURIComponent(id)}`) }
  forkSession(id: string) { return this.post(`/sessions/${encodeURIComponent(id)}/fork`) }
  compactSession(id: string, instructions = '') {
    return this.post(`/sessions/${encodeURIComponent(id)}/compact`, { instructions })
  }
  chat(text: string, options: { sessionId?: string; model?: string; provider?: string; agent?: string; workspace?: string } = {}) {
    if (options.sessionId) {
      return this.post(`/sessions/${encodeURIComponent(options.sessionId)}/chat`, {
        text, ...(options.model ? { model: options.model } : {}),
        ...(options.provider ? { provider: options.provider } : {}),
      })
    }
    return this.post('/chat', { text, ...options })
  }
  startSessionChatStream(id: string, text: string, options: { model?: string; provider?: string } = {}) {
    return this.post(`/sessions/${encodeURIComponent(id)}/chat/stream`, {
      text, ...(options.model ? { model: options.model } : {}),
      ...(options.provider ? { provider: options.provider } : {}),
    })
  }
  runStatus(jobId: string, since = 0) {
    return this.get(`/runs/${encodeURIComponent(jobId)}?since=${since}`)
  }
  runApproval(jobId: string, requestId: string, allow: boolean) {
    return this.post(`/runs/${encodeURIComponent(jobId)}/approvals/${encodeURIComponent(requestId)}`, { allow })
  }
  interruptRun(jobId: string) { return this.post(`/runs/${encodeURIComponent(jobId)}/interrupt`) }
  streamRun(jobId: string, since = 0) {
    return this.get(`/runs/${encodeURIComponent(jobId)}/stream?since=${since}`)
  }

  agents() { return this.get('/agents') }
  createAgent(body: any) { return this.post('/agents', body) }
  deleteAgent(name: string) { return this.del(`/agents/${encodeURIComponent(name)}`) }
  workspaces() { return this.get('/workspaces') }
  createWorkspace(name: string, path: string) { return this.post('/workspaces', { name, path }) }
  deleteWorkspace(key: string) { return this.del(`/workspaces/${encodeURIComponent(key)}`) }
  skills(query = '') { return this.get('/skills' + (query ? `?query=${encodeURIComponent(query)}` : '')) }
  plugins() { return this.get('/plugins') }
  pluginDetail(name: string) { return this.get(`/plugins/${encodeURIComponent(name)}`) }
  installPlugin(source: string) { return this.post('/plugins/install', { source }) }
  removePlugin(name: string) { return this.del(`/plugins/${encodeURIComponent(name)}`) }
  togglePlugin(name: string, action: string) {
    return this.post(`/plugins/${encodeURIComponent(name)}/${action}`)
  }
  builtinPlugins() { return this.get('/plugins/builtin') }
  saveBuiltinPlugins(body: any) { return this.post('/plugins/builtin', body) }
  pluginIndexes() { return this.get('/plugins/indexes') }
  addPluginIndex(name: string, location: string) { return this.post('/plugins/indexes', { name, location }) }
  discoverPlugins(q = '') { return this.get('/plugins/discover' + (q ? `?q=${encodeURIComponent(q)}` : '')) }
  installDiscoveredPlugin(name: string) { return this.post('/plugins/discover/install', { name }) }
  creatorDraft(body: any) { return this.post('/creator/draft', body) }
  creatorSave(body: any) { return this.post('/creator/save', body) }
  connectorCatalog() { return this.get('/connectors') }
  toggleConnector(id: string, enabled: boolean) { return this.post(`/connectors/${encodeURIComponent(id)}`, { enabled }) }
  connectorOAuthStart(id: string) { return this.get(`/connectors/${encodeURIComponent(id)}/oauth/start`) }
  connectorOAuthCallback(id: string, code: string, state: string) {
    return this.post(`/connectors/${encodeURIComponent(id)}/oauth/callback`, { code, state })
  }

  cuaStatus() { return this.get('/cua/status') }
  updateCUAConfig(body: any) { return this.post('/cua/config', body) }
  saveCUAPermission(app: string, allowed: boolean) { return this.post('/cua/permissions', { app, allowed }) }
  clearCUAPermissions() { return this.del('/cua/permissions') }
  planCUA(task: string, app: string) { return this.post('/cua/plan', { task, app }) }
  actCUA(action: string, app: string, dryRun: boolean) { return this.post('/cua/act', { action, app, dry_run: dryRun }) }

  voiceConfig() { return this.get('/voice/config') }
  updateVoiceConfig(body: any) { return this.post('/voice/config', body) }
  voiceTranscribe(audioBase64: string, filename = 'audio.wav') {
    return this.post('/voice/transcribe', { audio_base64: audioBase64, filename })
  }
  voiceSpeak(text: string) { return this.post('/voice/speak', { text }) }

  gateway() { return this.get('/gateway') }
  pairApprove(platform: string, code: string) { return this.post('/gateway/pair-approve', { platform, code }) }
  remotePairStart(name = 'desktop') { return this.post('/remote/pair/start', { name }) }
  remotePairClaim(code: string, name: string) { return this.post('/remote/pair/claim', { code, name }) }
  remoteDevices() { return this.get('/remote/devices') }
  remoteRevoke(id: string) { return this.post(`/remote/devices/${encodeURIComponent(id)}/revoke`) }
  remoteClientStatus(deviceToken: string) {
    return this.request('/remote/client/status', { headers: { 'X-Fish-Device-Token': deviceToken } })
  }
  remoteClientMessages(deviceToken: string) {
    return this.request('/remote/client/messages', { headers: { 'X-Fish-Device-Token': deviceToken } })
  }
  remoteClientSend(deviceToken: string, text: string) {
    return this.request('/remote/client/messages', {
      method: 'POST', body: JSON.stringify({ text }),
      headers: { 'X-Fish-Device-Token': deviceToken },
    })
  }

  mcpServers() { return this.get('/mcp') }
  addMcp(body: any) { return this.post('/mcp', body) }
  removeMcp(name: string) { return this.del(`/mcp/${encodeURIComponent(name)}`) }
  importMcpConfig(body: any) { return this.post('/mcp/import', body) }
  models() { return this.get('/models') }
  providers() { return this.get('/providers') }
  config() { return this.get('/config') }
  configSchema() { return this.get('/config/schema') }
  setConfig(key: string, value: any) { return this.post('/config/set', { key, value }) }
  unsetConfig(key: string) { return this.post('/config/unset', { key }) }
  profiles() { return this.get('/profiles') }
  cronJobs() { return this.get('/cron') }
  cronTemplates() { return this.get('/cron/templates') }
  createCron(body: any) { return this.post('/cron', body) }
  cronAction(id: string, action: string) { return this.post(`/cron/${encodeURIComponent(id)}/${action}`) }
  deleteCron(id: string) { return this.del(`/cron/${encodeURIComponent(id)}`) }
  library() { return this.get('/library') }
  inbox() { return this.get('/inbox') }
  reviews() { return this.get('/reviews') }
  worktrees() { return this.get('/worktrees') }
  createWorktree(branch: string, path: string) { return this.post('/worktrees', { branch, path }) }
  removeWorktree(path: string) { return this.del('/worktrees?path=' + encodeURIComponent(path)) }
}
