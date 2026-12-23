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
      selectDirectory?: (options?: { title?: string; defaultPath?: string }) => Promise<string | null>
      selectFiles?: (options?: { title?: string; multiple?: boolean; filters?: { name: string; extensions: string[] }[] }) => Promise<string[]>
      openExternal?: (url: string) => Promise<boolean>
      confirm?: (message: string, options?: { confirmLabel?: string; detail?: string }) => Promise<boolean>
      onMenu?: (callback: (action: string) => void) => void
      offMenu?: () => void
    }
    __FISH_READY__?: boolean
  }
}

export type SseFrame = { event: string; data: string; id: string }

export function parseSseFrame(frame: string): SseFrame {
  const lines = frame.split(/\r?\n/)
  const event = lines.find((line) => line.startsWith('event:'))?.slice(6).trim() || 'message'
  const id = lines.find((line) => line.startsWith('id:'))?.slice(3).trim() || ''
  const data = lines.filter((line) => line.startsWith('data:')).map((line) => line.slice(5).trim()).join('\n')
  return { event, data, id }
}

export function encodePath(value: string) {
  return encodeURIComponent(value)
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

  // ---- overview / doctor ----
  overview() { return this.get('/overview') }
  doctor() { return this.get('/doctor') }
  commands(surface = 'desktop') { return this.get('/commands?surface=' + encodePath(surface)) }

  // ---- chat / runs ----
  chat(text: string, options: { sessionId?: string; model?: string; provider?: string; agent?: string; workspace?: string; reasoning_effort?: string; attachments?: string[] } = {}) {
    if (options.sessionId) {
      return this.post(`/sessions/${encodePath(options.sessionId)}/chat`, {
        text,
        ...(options.model ? { model: options.model } : {}),
        ...(options.provider ? { provider: options.provider } : {}),
        ...(options.reasoning_effort ? { reasoning_effort: options.reasoning_effort } : {}),
        ...(options.attachments ? { attachments: options.attachments } : {}),
      })
    }
    return this.post('/chat', { text, ...options })
  }
  startSessionChatStream(id: string, text: string, options: { model?: string; provider?: string; reasoning_effort?: string; agent?: string; workspace?: string; attachments?: string[] } = {}) {
    return this.post(`/sessions/${encodePath(id)}/chat/stream`, {
      text,
      ...(options.model ? { model: options.model } : {}),
      ...(options.provider ? { provider: options.provider } : {}),
      ...(options.reasoning_effort ? { reasoning_effort: options.reasoning_effort } : {}),
      ...(options.agent ? { agent: options.agent } : {}),
      ...(options.attachments ? { attachments: options.attachments } : {}),
    })
  }
  runStatus(jobId: string, since = 0) {
    return this.get(`/runs/${encodePath(jobId)}?since=${since}`)
  }
  runApproval(jobId: string, requestId: string, allow: boolean) {
    return this.post(`/runs/${encodePath(jobId)}/approvals/${encodePath(requestId)}`, { allow })
  }
  interruptRun(jobId: string) { return this.post(`/runs/${encodePath(jobId)}/interrupt`) }
  steerRun(jobId: string, text: string) { return this.post(`/runs/${encodePath(jobId)}/steer`, { text }) }
  streamRun(jobId: string, since = 0) {
    return this.get(`/runs/${encodePath(jobId)}/stream?since=${since}`)
  }
  activeRun(sessionId: string, signal?: AbortSignal) {
    return this.request(`/sessions/${encodePath(sessionId)}/active-run`, { signal })
  }
  async streamRunEvents(jobId: string, since: number, onUpdate: (snapshot: any) => void, signal?: AbortSignal) {
    const headers: Record<string, string> = {}
    if (this.token) headers['X-Fish-Token'] = this.token
    // The server streams *incremental* events (seq > cursor) per frame; merge
    // them here so consumers always receive the full event list accumulated
    // so far (the Chat bubble rebuilds its text from this list). Reconnect from
    // the last seen `id:`/event seq when the stream drops before `done`.
    const merged: any[] = []
    const seen = new Set<number>()
    const startSince = Math.max(0, Number(since) || 0)
    let cursor = startSince
    let sawDone = false
    const maxAttempts = 3
    const consume = (frame: string) => {
      const { event: eventName, data, id } = parseSseFrame(frame)
      if (id) {
        const numeric = Number(id)
        if (Number.isFinite(numeric) && numeric > cursor) cursor = numeric
      }
      if (!data) return
      try {
        const parsed = JSON.parse(data)
        if (eventName === 'done') sawDone = true
        if (Array.isArray(parsed.events)) {
          for (const ev of parsed.events) {
            const seq = typeof ev?.seq === 'number' ? ev.seq : undefined
            if (seq !== undefined) {
              if (seen.has(seq)) continue
              seen.add(seq)
              if (seq > cursor) cursor = seq
            }
            merged.push(ev)
          }
          merged.sort((a, b) => (Number(a?.seq) || 0) - (Number(b?.seq) || 0))
          onUpdate({ ...parsed, events: merged.slice(), _sse_event: eventName, _sse_id: id || String(cursor) })
        } else {
          onUpdate({ ...parsed, _sse_event: eventName, _sse_id: id || String(cursor) })
        }
      } catch { /* ignore malformed frame */ }
    }
    let lastError: any = null
    for (let attempt = 0; attempt < maxAttempts; attempt++) {
      if (signal?.aborted || sawDone) break
      try {
        const response = await fetch(this.baseUrl + `/runs/${encodePath(jobId)}/stream?since=${cursor}`, { headers, signal })
        if (!response.ok || !response.body) throw new Error(`stream HTTP ${response.status}`)
        const reader = response.body.getReader()
        const decoder = new TextDecoder()
        let buffer = ''
        while (true) {
          const { value, done } = await reader.read()
          if (done) break
          buffer += decoder.decode(value, { stream: true })
          let index = buffer.indexOf('\n\n')
          while (index >= 0) {
            consume(buffer.slice(0, index))
            buffer = buffer.slice(index + 2)
            index = buffer.indexOf('\n\n')
          }
        }
        if (buffer.trim()) consume(buffer)
        if (sawDone) return
        if (attempt + 1 < maxAttempts && cursor > startSince) {
          lastError = new Error('stream ended before done frame')
          continue
        }
        return
      } catch (err) {
        if (signal?.aborted) throw err
        lastError = err
        if (attempt + 1 >= maxAttempts) throw err
        await new Promise((resolve) => setTimeout(resolve, 150 * (attempt + 1)))
      }
    }
    if (lastError && !sawDone && !signal?.aborted) throw lastError
  }

  // ---- sessions ----
  sessions(all = false) { return this.get(`/sessions${all ? '?all=1' : ''}`) }
  searchSessions(q: string) { return this.get('/sessions/search?q=' + encodePath(q)) }
  createSession(body: any = {}) { return this.post('/sessions', body) }
  sessionDetail(id: string) { return this.get(`/sessions/${encodePath(id)}`) }
  renameSession(id: string, title: string) { return this.post(`/sessions/${encodePath(id)}/rename`, { title }) }
  pinSession(id: string, pinned: boolean) { return this.post(`/sessions/${encodePath(id)}/pin`, { pinned }) }
  archiveSession(id: string, archived: boolean) { return this.post(`/sessions/${encodePath(id)}/archive`, { archived }) }
  archiveAllSessions() { return this.post('/sessions/archive-all') }
  deleteSession(id: string) { return this.del(`/sessions/${encodePath(id)}`) }
  forkSession(id: string) { return this.post(`/sessions/${encodePath(id)}/fork`) }
  setSessionUnread(id: string, unread: boolean) { return this.post(`/sessions/${encodePath(id)}/unread`, { unread }) }
  setSessionColor(id: string, color: string | null) { return this.post(`/sessions/${encodePath(id)}/color`, { color }) }
  moveSessionWorkspace(id: string, workspaceId: string | null) { return this.post(`/sessions/${encodePath(id)}/workspace`, { workspace_id: workspaceId }) }
  exportSession(id: string) { return this.get(`/sessions/${encodePath(id)}/export`) }
  createSideSession(id: string) { return this.post(`/sessions/${encodePath(id)}/side`) }
  updateSessionSettings(id: string, body: any) { return this.post(`/sessions/${encodePath(id)}/settings`, body) }
  compactSession(id: string, instructions = '') { return this.post(`/sessions/${encodePath(id)}/compact`, { instructions }) }
  sessionCompaction(id: string) { return this.get(`/sessions/${encodePath(id)}/compaction`) }
  sessionTrajectory(id: string) { return this.get(`/sessions/${encodePath(id)}/trajectory`) }
  contextReport(session?: string) { return this.get('/context' + (session ? `?session=${encodePath(session)}` : '')) }
  contextCheckpoints(session: string) { return this.get('/context/checkpoints?session=' + encodePath(session)) }
  restoreContext(session: string, checkpoint: string, mode: 'branch' | 'inline' = 'branch') {
    return this.post('/context/restore', { session_id: session, checkpoint, mode })
  }

  // ---- agents ----
  agents() { return this.get('/agents') }
  currentAgent() { return this.get('/agents/current') }
  agentSections() { return this.get('/agents/sections') }
  createAgentSection(name: string) { return this.post('/agents/sections', { name }) }
  renameAgentSection(id: string, name: string) { return this.put(`/agents/sections/${encodePath(id)}`, { name }) }
  moveAgentSection(id: string, delta: number) { return this.post(`/agents/sections/${encodePath(id)}/move`, { delta }) }
  deleteAgentSection(id: string) { return this.del(`/agents/sections/${encodePath(id)}`) }
  moveAgentToSection(name: string, sectionId: string | null) { return this.post(`/agents/${encodePath(name)}/section`, { section_id: sectionId }) }
  agent(name: string) { return this.get(`/agents/${encodePath(name)}`) }
  createAgent(body: any) { return this.post('/agents', body) }
  updateAgent(name: string, body: any) { return this.put(`/agents/${encodePath(name)}`, body) }
  deleteAgent(name: string) { return this.del(`/agents/${encodePath(name)}`) }
  useAgent(name: string) { return this.post(`/agents/${encodePath(name)}/use`) }
  clearActiveAgent() { return this.post('/agents/clear-active') }

  // ---- workspaces ----
  workspaces() { return this.get('/workspaces') }
  createWorkspace(name: string, path: string, description = '') { return this.post('/workspaces', { name, path, description }) }
  deleteWorkspace(key: string) { return this.del(`/workspaces/${encodePath(key)}`) }
  renameWorkspace(key: string, name: string) { return this.put(`/workspaces/${encodePath(key)}`, { name }) }
  useWorkspace(key: string) { return this.post(`/workspaces/${encodePath(key)}/use`) }
  addWorkspaceFolder(key: string, path: string) { return this.post(`/workspaces/${encodePath(key)}/folders`, { path }) }
  removeWorkspaceFolder(key: string, path: string) { return this.del(`/workspaces/${encodePath(key)}/folders?path=${encodePath(path)}`) }
  resolveWorkspace(path: string) { return this.post('/workspaces/resolve', { path }) }

  // ---- cron ----
  cronJobs() { return this.get('/cron') }
  cronTemplates() { return this.get('/cron/templates') }
  createCron(body: any) { return this.post('/cron', body) }
  cronAction(id: string, action: string) { return this.post(`/cron/${encodePath(id)}/${action}`) }
  deleteCron(id: string) { return this.del(`/cron/${encodePath(id)}`) }
  cronLogs(id: string) { return this.get(`/cron/${encodePath(id)}/logs`) }
  cronLogDetail(id: string, executionId: string) { return this.get(`/cron/${encodePath(id)}/logs/${encodePath(executionId)}`) }
  createCronFromTemplate(templateId: string, body: any = {}) { return this.post('/cron/from-template', { template_id: templateId, ...body }) }

  // ---- skills ----
  skills(query = '') { return this.get('/skills' + (query ? `?query=${encodePath(query)}` : '')) }
  skillDetail(name: string) { return this.get(`/skills/${encodePath(name)}`) }
  createSkill(name: string, description: string, content: string) { return this.post('/skills', { name, description, content }) }
  updateSkillContent(name: string, description: string, content: string) { return this.put(`/skills/${encodePath(name)}`, { description, content }) }
  skillFile(name: string, path: string) { return this.get(`/skills/${encodePath(name)}/file?path=${encodePath(path)}`) }
  installSkill(source: string, force = false) { return this.post('/skills/install', { source, force }) }
  updateSkill(name?: string) { return this.post('/skills/update', name ? { name } : {}) }
  uninstallSkill(name: string) { return this.del(`/skills/${encodePath(name)}`) }
  auditSkills() { return this.get('/skills/audit') }
  taps() { return this.get('/skills/taps') }
  addTap(name: string, location: string) { return this.post('/skills/taps', { name, location }) }
  removeTap(name: string) { return this.del(`/skills/taps/${encodePath(name)}`) }
  installFromTap(tap: string, skill: string) { return this.post(`/skills/taps/${encodePath(tap)}/install`, { skill }) }

  // ---- plugins / market ----
  plugins() { return this.get('/plugins') }
  pluginDetail(name: string) { return this.get(`/plugins/${encodePath(name)}`) }
  installPlugin(source: string) { return this.post('/plugins/install', { source }) }
  removePlugin(name: string) { return this.del(`/plugins/${encodePath(name)}`) }
  togglePlugin(name: string, action: string) { return this.post(`/plugins/${encodePath(name)}/${action}`) }
  builtinPlugins() { return this.get('/plugins/builtin') }
  saveBuiltinPlugins(body: any) { return this.post('/plugins/builtin', body) }
  pluginIndexes() { return this.get('/plugins/indexes') }
  addPluginIndex(name: string, location: string) { return this.post('/plugins/indexes', { name, location }) }
  discoverPlugins(q = '') { return this.get('/plugins/discover' + (q ? `?q=${encodePath(q)}` : '')) }
  installDiscoveredPlugin(name: string) { return this.post('/plugins/discover/install', { name }) }
  creatorDraft(body: any) { return this.post('/creator/draft', body) }
  creatorSave(body: any) { return this.post('/creator/save', body) }

  // ---- mcp ----
  mcpServers() { return this.get('/mcp') }
  addMcp(body: any) { return this.post('/mcp', body) }
  removeMcp(name: string) { return this.del(`/mcp/${encodePath(name)}`) }
  mcpAction(name: string, action: string) { return this.post(`/mcp/${encodePath(name)}/${action}`) }
  mcpLogs(limit = 50, server = '') { return this.get(`/mcp/logs?limit=${limit}` + (server ? `&server=${encodePath(server)}` : '')) }
  mcpTools(name: string) { return this.get(`/mcp/${encodePath(name)}/tools`) }
  updateMcpTools(name: string, include: string[] | null, exclude: string[]) { return this.post(`/mcp/${encodePath(name)}/tools`, { include, exclude }) }
  importMcpConfig(body: any) { return this.post('/mcp/import', body) }

  // ---- connections / connectors ----
  connectionsApps() { return this.get('/connections/apps') }
  connectApp(slug: string, alias: string, token: string) { return this.post(`/connections/apps/${encodePath(slug)}/connect`, { alias, token }) }
  disconnectApp(slug: string, accountId: string) { return this.post(`/connections/apps/${encodePath(slug)}/disconnect`, { account_id: accountId }) }
  renameAppAccount(slug: string, accountId: string, alias: string) { return this.post(`/connections/apps/${encodePath(slug)}/accounts/${encodePath(accountId)}/rename`, { alias }) }
  messagingPlatforms() { return this.get('/connections/messaging') }
  updateMessagingPlatform(id: string, body: any) { return this.put(`/connections/messaging/${encodePath(id)}`, body) }
  startWeixinQR() { return this.post('/connections/messaging/weixin/qr/start') }
  pollWeixinQR(qrcode: string, baseUrl: string) { return this.post('/connections/messaging/weixin/qr/status', { qrcode, base_url: baseUrl }) }
  approveMessagingPairing(id: string, userId: string) { return this.post(`/connections/messaging/${encodePath(id)}/pairing/approve`, { user_id: userId }) }
  revokeMessagingPairing(id: string, userId: string) { return this.post(`/connections/messaging/${encodePath(id)}/pairing/revoke`, { user_id: userId }) }
  connectorCatalog() { return this.get('/connectors') }
  toggleConnector(id: string, enabled: boolean) { return this.post(`/connectors/${encodePath(id)}`, { enabled }) }
  connectorOAuthStart(id: string) { return this.get(`/connectors/${encodePath(id)}/oauth/start`) }
  connectorOAuthCallback(id: string, code: string, state: string) { return this.post(`/connectors/${encodePath(id)}/oauth/callback`, { code, state }) }

  // ---- cua / voice ----
  cuaStatus() { return this.get('/cua/status') }
  updateCUAConfig(body: any) { return this.post('/cua/config', body) }
  saveCUAPermission(app: string, allowed: boolean) { return this.post('/cua/permissions', { app, allowed }) }
  clearCUAPermissions() { return this.del('/cua/permissions') }
  planCUA(task: string, app: string) { return this.post('/cua/plan', { task, app }) }
  actCUA(action: string, app: string, dryRun: boolean) { return this.post('/cua/act', { action, app, dry_run: dryRun }) }
  voiceConfig() { return this.get('/voice/config') }
  updateVoiceConfig(body: any) { return this.post('/voice/config', body) }
  voiceTranscribe(audioBase64: string, filename = 'audio.wav') { return this.post('/voice/transcribe', { audio_base64: audioBase64, filename }) }
  voiceSpeak(text: string) { return this.post('/voice/speak', { text }) }

  // ---- gateway / remote ----
  gateway() { return this.get('/gateway') }
  gatewayRoutes() { return this.get('/gateway/routes') }
  gatewayPairs(platform: string) { return this.get(`/gateway/pairs?platform=${encodePath(platform)}`) }
  pairApprove(platform: string, code: string) { return this.post('/gateway/pair-approve', { platform, code }) }
  remotePairStart(name = 'desktop') { return this.post('/remote/pair/start', { name }) }
  remotePairClaim(code: string, name: string) { return this.post('/remote/pair/claim', { code, name }) }
  remoteDevices() { return this.get('/remote/devices') }
  remoteRevoke(id: string) { return this.post(`/remote/devices/${encodePath(id)}/revoke`) }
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

  // ---- models / providers ----
  models() { return this.get('/models') }
  setModel(model: string, provider: string, addIfMissing = true) { return this.post('/models/set', { model, provider, add_if_missing: addIfMissing }) }
  providers() { return this.get('/providers') }
  addProvider(body: any) { return this.post('/providers', body) }
  updateProvider(name: string, body: any) { return this.put(`/providers/${encodePath(name)}`, body) }
  setProviderKey(name: string, value: string) { return this.post(`/providers/${encodePath(name)}/key`, { value }) }
  testProvider(name: string) { return this.post(`/providers/${encodePath(name)}/test`) }
  removeProvider(name: string, force = false) { return this.del(`/providers/${encodePath(name)}?force=${force ? 1 : 0}`) }
  addProviderModel(name: string, model: string) { return this.post(`/providers/${encodePath(name)}/models`, { model }) }
  addProviderModels(name: string, models: string[]) { return this.post(`/providers/${encodePath(name)}/models`, { models }) }
  renameProviderModel(name: string, model: string, newModel: string) { return this.put(`/providers/${encodePath(name)}/models/${encodePath(model)}`, { model: newModel }) }
  deleteProviderModel(name: string, model: string) { return this.del(`/providers/${encodePath(name)}/models/${encodePath(model)}`) }
  syncProviderModels(name: string) { return this.post(`/providers/${encodePath(name)}/sync-models`) }
  catalog(query = '', provider = '', limit = 40) {
    const parts = [`limit=${limit}`]
    if (query) parts.push(`query=${encodePath(query)}`)
    if (provider) parts.push(`provider=${encodePath(provider)}`)
    return this.get('/catalog?' + parts.join('&'))
  }
  importHermes(source?: string, copyKeys = true) { return this.post('/import/hermes', { source: source || null, copy_keys: copyKeys }) }

  // ---- profiles / config ----
  profiles() { return this.get('/profiles') }
  createProfile(name: string, clone: boolean) { return this.post('/profiles', { name, clone }) }
  useProfile(name: string) { return this.post(`/profiles/${encodePath(name)}/use`) }
  deleteProfile(name: string, force = false) { return this.del(`/profiles/${encodePath(name)}?force=${force ? 1 : 0}`) }
  config() { return this.get('/config') }
  configSchema() { return this.get('/config/schema') }
  setConfig(key: string, value: any) { return this.post('/config/set', { key, value }) }
  unsetConfig(key: string) { return this.post('/config/unset', { key }) }

  // ---- library / inbox / workspace files / reviews ----
  library(query = '') { return this.get('/library' + (query ? `?query=${encodePath(query)}` : '')) }
  libraryPreview(path: string) { return this.get('/library/preview?path=' + encodePath(path)) }
  workspaceFiles(path = '') { return this.get('/workspace/files' + (path ? `?path=${encodePath(path)}` : '')) }
  workspaceFile(path: string) { return this.get('/workspace/file?path=' + encodePath(path)) }
  workspaceChanges() { return this.get('/workspace/changes') }
  workspaceDiff(path: string) { return this.get('/workspace/diff?path=' + encodePath(path)) }
  inbox() { return this.get('/inbox') }
  reviews() { return this.get('/reviews') }
  worktrees() { return this.get('/worktrees') }
  createWorktree(branch: string, path: string) { return this.post('/worktrees', { branch, path }) }
  removeWorktree(path: string) { return this.del('/worktrees?path=' + encodePath(path)) }

  // ---- terminals ----
  createTerminal(cwd?: string) { return this.post('/terminals', cwd ? { cwd } : {}) }
  terminalList() { return this.get('/terminals') }
  terminalSnapshot(id: string, since: number, styledSince = 0) {
    return this.get(`/terminals/${encodePath(id)}?since=${since}&styled_since=${styledSince}`)
  }
  terminalInput(id: string, text: string) { return this.post(`/terminals/${encodePath(id)}/input`, { text }) }
  resizeTerminal(id: string, cols: number, rows: number) { return this.post(`/terminals/${encodePath(id)}/resize`, { cols, rows }) }
  closeTerminal(id: string) { return this.del(`/terminals/${encodePath(id)}`) }

  // ---- trust ----
  trustedProjects() { return this.get('/trust') }
  trustProject(path: string) { return this.post('/trust', { path }) }
  revokeTrustedProject(path: string) { return this.del('/trust?path=' + encodePath(path)) }
}
