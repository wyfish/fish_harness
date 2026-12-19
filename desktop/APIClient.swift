import Foundation

struct APIError: LocalizedError {
    let message: String
    var errorDescription: String? { message }
}

final class APIClient {
    var baseURL: URL?
    var token: String = ""
    private let session: URLSession

    init() {
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 180
        config.timeoutIntervalForResource = 300
        self.session = URLSession(configuration: config)
    }

    func setPort(_ port: Int) {
        baseURL = URL(string: "http://127.0.0.1:\(port)/api/v1")
    }

    func setToken(_ value: String) {
        token = value
    }

    static func enc(_ value: String) -> String {
        value.addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? value
    }

    private func makeRequest(_ method: String, _ path: String, body: [String: Any]?,
                             deviceToken: String? = nil) throws -> URLRequest {
        guard let base = baseURL, let url = URL(string: base.absoluteString + path) else {
            throw APIError(message: "后端尚未就绪")
        }
        var request = URLRequest(url: url)
        request.httpMethod = method
        if !token.isEmpty {
            request.setValue(token, forHTTPHeaderField: "X-Fish-Token")
        }
        if let deviceToken = deviceToken, !deviceToken.isEmpty {
            request.setValue(deviceToken, forHTTPHeaderField: "X-Fish-Device-Token")
        }
        if let body = body {
            request.httpBody = try JSONSerialization.data(withJSONObject: body, options: [])
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        return request
    }

    private func perform(_ request: URLRequest) async throws -> Data {
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw APIError(message: "响应无效")
        }
        if !(200..<300).contains(http.statusCode) {
            var message = "HTTP \(http.statusCode)"
            if let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
               let err = obj["error"] as? String {
                message = err
            }
            throw APIError(message: message)
        }
        return data
    }

    func decode<T: Decodable>(_ type: T.Type, from data: Data) throws -> T {
        do {
            return try JSONDecoder().decode(T.self, from: data)
        } catch {
            throw APIError(message: "解析响应失败：\(error)")
        }
    }

    func get<T: Decodable>(_ path: String, as type: T.Type = T.self) async throws -> T {
        let request = try makeRequest("GET", path, body: nil)
        return try decode(type, from: try await perform(request))
    }

    func send<T: Decodable>(_ method: String, _ path: String, body: [String: Any]? = nil,
                            as type: T.Type = T.self) async throws -> T {
        let request = try makeRequest(method, path, body: body)
        return try decode(type, from: try await perform(request))
    }

    func anyJSON(_ method: String, _ path: String, body: [String: Any]? = nil) async throws -> Any {
        let request = try makeRequest(method, path, body: body)
        let data = try await perform(request)
        return (try? JSONSerialization.jsonObject(with: data)) ?? [:]
    }

    // MARK: - High level endpoints

    func overview() async throws -> Overview { try await get("/overview") }
    func doctor() async throws -> DoctorInfo { try await get("/doctor") }
    func chat(text: String, agent: String? = nil, workspace: String? = nil,
              model: String? = nil, provider: String? = nil,
              reasoningEffort: String? = nil) async throws -> ChatReply {
        var body: [String: Any] = ["text": text]
        if let agent = agent, !agent.isEmpty { body["agent"] = agent }
        if let workspace = workspace, !workspace.isEmpty { body["workspace"] = workspace }
        if let model = model, !model.isEmpty { body["model"] = model }
        if let provider = provider, !provider.isEmpty { body["provider"] = provider }
        if let reasoningEffort = reasoningEffort { body["reasoning_effort"] = reasoningEffort }
        return try await send("POST", "/chat", body: body, as: ChatReply.self)
    }
    func chatInSession(_ id: String, text: String, model: String? = nil,
                       provider: String? = nil, reasoningEffort: String? = nil,
                       mode: String? = nil) async throws -> ChatReply {
        var body: [String: Any] = ["text": text]
        if let model = model, !model.isEmpty { body["model"] = model }
        if let provider = provider, !provider.isEmpty { body["provider"] = provider }
        if let reasoningEffort = reasoningEffort { body["reasoning_effort"] = reasoningEffort }
        if let mode = mode, !mode.isEmpty { body["mode"] = mode }
        return try await send("POST", "/sessions/\(APIClient.enc(id))/chat", body: body, as: ChatReply.self)
    }
    func startSessionChatStream(_ id: String, text: String, model: String? = nil,
                                provider: String? = nil, reasoningEffort: String? = nil,
                                mode: String? = nil) async throws -> RunHandle {
        var body: [String: Any] = ["text": text]
        if let model = model, !model.isEmpty { body["model"] = model }
        if let provider = provider, !provider.isEmpty { body["provider"] = provider }
        if let reasoningEffort = reasoningEffort { body["reasoning_effort"] = reasoningEffort }
        if let mode = mode, !mode.isEmpty { body["mode"] = mode }
        return try await send("POST", "/sessions/\(APIClient.enc(id))/chat/stream", body: body,
                              as: RunHandle.self)
    }
    func runStatus(_ jobId: String, since: Int) async throws -> RunStatusResponse {
        try await get("/runs/\(APIClient.enc(jobId))?since=\(since)")
    }
    /// Direct Server-Sent Events stream for a running turn job.
    /// Yields `RunStatusResponse` snapshots as the backend flushes `event: update` frames.
    func streamRunEvents(_ jobId: String, since: Int = 0) -> AsyncThrowingStream<RunStatusResponse, Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    let request = try self.makeRequest(
                        "GET", "/runs/\(APIClient.enc(jobId))/stream?since=\(since)", body: nil)
                    let (bytes, response) = try await self.session.bytes(for: request)
                    guard let http = response as? HTTPURLResponse else {
                        throw APIError(message: "响应无效")
                    }
                    if !(200..<300).contains(http.statusCode) {
                        var data = Data()
                        for try await byte in bytes {
                            data.append(byte)
                            if data.count > 4096 { break }
                        }
                        var message = "HTTP \(http.statusCode)"
                        if let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                           let err = obj["error"] as? String {
                            message = err
                        }
                        throw APIError(message: message)
                    }
                    var dataLines: [String] = []
                    func flushPayload() {
                        guard !dataLines.isEmpty else { return }
                        let joined = dataLines.joined(separator: "\n")
                        dataLines.removeAll()
                        if let payload = joined.data(using: .utf8),
                           let status = try? self.decode(RunStatusResponse.self, from: payload) {
                            continuation.yield(status)
                        }
                    }
                    for try await line in bytes.lines {
                        if line.isEmpty {
                            flushPayload()
                            continue
                        }
                        if line.hasPrefix(":") { continue }
                        if line.hasPrefix("event:") {
                            // URLSession's AsyncBytes.lines may skip blank separator lines,
                            // so flush the previous data frame at each new event boundary.
                            flushPayload()
                            continue
                        }
                        if line.hasPrefix("data:") {
                            dataLines.append(String(line.dropFirst(5)).trimmingCharacters(in: .whitespaces))
                        }
                    }
                    flushPayload()
                    continuation.finish()
                } catch is CancellationError {
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }
    func runApproval(_ jobId: String, requestId: String, allow: Bool) async throws {
        _ = try await send("POST", "/runs/\(APIClient.enc(jobId))/approvals/\(APIClient.enc(requestId))",
                           body: ["allow": allow], as: OkResponse.self)
    }
    func interruptRun(_ jobId: String) async throws {
        _ = try await send("POST", "/runs/\(APIClient.enc(jobId))/interrupt", body: [:], as: OkResponse.self)
    }
    func steerRun(_ jobId: String, text: String) async throws {
        _ = try await send("POST", "/runs/\(APIClient.enc(jobId))/steer",
                           body: ["text": text], as: OkResponse.self)
    }
    func updateSessionSettings(_ id: String, model: String?, provider: String?,
                               reasoningEffort: String?) async throws -> SessionRow {
        var body: [String: Any] = [:]
        if let model = model { body["model"] = model }
        if let provider = provider { body["provider"] = provider }
        if let reasoningEffort = reasoningEffort { body["reasoning_effort"] = reasoningEffort }
        return try await send("POST", "/sessions/\(APIClient.enc(id))/settings", body: body,
                              as: SessionRow.self)
    }

    func sessions(all: Bool = false) async throws -> [SessionRow] {
        try await get("/sessions" + (all ? "?all=1" : ""))
    }
    func searchSessions(_ q: String) async throws -> [SearchHit] {
        try await get("/sessions/search?q=" + APIClient.enc(q))
    }
    func createSession(title: String?, workspaceId: String? = nil) async throws -> SessionRow {
        var body: [String: Any] = [:]
        if let title = title, !title.isEmpty { body["title"] = title }
        if let workspaceId = workspaceId, !workspaceId.isEmpty { body["workspace_id"] = workspaceId }
        return try await send("POST", "/sessions", body: body, as: SessionRow.self)
    }
    func sessionDetail(_ id: String) async throws -> SessionDetail {
        try await get("/sessions/\(APIClient.enc(id))")
    }
    func renameSession(_ id: String, title: String) async throws {
        _ = try await send("POST", "/sessions/\(APIClient.enc(id))/rename",
                           body: ["title": title], as: OkResponse.self)
    }
    func pinSession(_ id: String, pinned: Bool) async throws {
        _ = try await send("POST", "/sessions/\(APIClient.enc(id))/pin",
                           body: ["pinned": pinned], as: OkResponse.self)
    }
    func archiveSession(_ id: String, archived: Bool) async throws {
        _ = try await send("POST", "/sessions/\(APIClient.enc(id))/archive",
                           body: ["archived": archived], as: OkResponse.self)
    }
    func archiveAllSessions() async throws -> Int {
        let result = try await send("POST", "/sessions/archive-all", body: [:], as: ArchiveAllResponse.self)
        return result.archived ?? 0
    }
    func forkSession(_ id: String) async throws -> SessionRow {
        try await send("POST", "/sessions/\(APIClient.enc(id))/fork", body: [:], as: SessionRow.self)
    }
    func deleteSession(_ id: String) async throws {
        _ = try await send("DELETE", "/sessions/\(APIClient.enc(id))", as: OkResponse.self)
    }
    func setSessionUnread(_ id: String, unread: Bool) async throws {
        _ = try await send("POST", "/sessions/\(APIClient.enc(id))/unread",
                           body: ["unread": unread], as: OkResponse.self)
    }
    func setSessionColor(_ id: String, color: String?) async throws {
        let body: [String: Any] = ["color": color ?? NSNull()]
        _ = try await send("POST", "/sessions/\(APIClient.enc(id))/color", body: body,
                           as: OkResponse.self)
    }
    func moveSessionWorkspace(_ id: String, workspaceId: String?) async throws {
        let body: [String: Any] = ["workspace_id": workspaceId ?? NSNull()]
        _ = try await send("POST", "/sessions/\(APIClient.enc(id))/workspace", body: body,
                           as: OkResponse.self)
    }
    func exportSession(_ id: String) async throws -> SessionExportResponse {
        try await get("/sessions/\(APIClient.enc(id))/export")
    }
    func createSideSession(_ id: String) async throws -> SessionRow {
        try await send("POST", "/sessions/\(APIClient.enc(id))/side", body: [:], as: SessionRow.self)
    }
    func sessionTrajectory(_ id: String) async throws -> TrajectoryResponse {
        try await get("/sessions/\(APIClient.enc(id))/trajectory")
    }
    func sessionCompaction(_ id: String) async throws -> CompactionResponse {
        try await get("/sessions/\(APIClient.enc(id))/compaction")
    }

    func agents() async throws -> [AgentSpec] { try await get("/agents") }
    func currentAgent() async throws -> AgentSpec { try await get("/agents/current") }
    func agentSections() async throws -> AgentSectionsResponse { try await get("/agents/sections") }
    func createAgentSection(_ name: String) async throws -> AgentSection {
        try await send("POST", "/agents/sections", body: ["name": name], as: AgentSection.self)
    }
    func renameAgentSection(_ id: String, _ name: String) async throws -> AgentSection {
        try await send("PUT", "/agents/sections/\(APIClient.enc(id))", body: ["name": name], as: AgentSection.self)
    }
    func moveAgentSection(_ id: String, delta: Int) async throws -> AgentSectionsResponse {
        try await send("POST", "/agents/sections/\(APIClient.enc(id))/move", body: ["delta": delta],
                       as: AgentSectionsResponse.self)
    }
    func deleteAgentSection(_ id: String) async throws -> AgentSectionDeleteResponse {
        try await send("DELETE", "/agents/sections/\(APIClient.enc(id))", as: AgentSectionDeleteResponse.self)
    }
    func moveAgentToSection(_ name: String, sectionId: String?) async throws -> AgentSpec {
        var body: [String: Any] = [:]
        body["section_id"] = sectionId ?? NSNull()
        return try await send("POST", "/agents/\(APIClient.enc(name))/section", body: body, as: AgentSpec.self)
    }
    func agent(_ name: String) async throws -> AgentSpec {
        try await get("/agents/\(APIClient.enc(name))")
    }
    func createAgent(_ body: [String: Any]) async throws -> AgentSpec {
        try await send("POST", "/agents", body: body, as: AgentSpec.self)
    }
    func updateAgent(_ name: String, _ body: [String: Any]) async throws -> AgentSpec {
        try await send("PUT", "/agents/\(APIClient.enc(name))", body: body, as: AgentSpec.self)
    }
    func deleteAgent(_ name: String) async throws {
        _ = try await send("DELETE", "/agents/\(APIClient.enc(name))", as: OkResponse.self)
    }
    func useAgent(_ name: String) async throws {
        _ = try await send("POST", "/agents/\(APIClient.enc(name))/use", body: [:], as: OkResponse.self)
    }
    func clearActiveAgent() async throws {
        _ = try await send("POST", "/agents/clear-active", body: [:], as: OkResponse.self)
    }

    func connectionsApps() async throws -> ConnectionsAppsResponse { try await get("/connections/apps") }
    func connectApp(_ slug: String, alias: String, token: String) async throws -> ConnectorAccount {
        var body: [String: Any] = ["alias": alias]
        if !token.isEmpty { body["credentials"] = ["token": token] }
        return try await send("POST", "/connections/apps/\(APIClient.enc(slug))/connect",
                              body: body, as: ConnectorAccount.self)
    }
    func disconnectApp(_ slug: String, accountId: String) async throws {
        _ = try await send("POST", "/connections/apps/\(APIClient.enc(slug))/disconnect",
                           body: ["account_id": accountId], as: OkResponse.self)
    }
    func renameAppAccount(_ slug: String, accountId: String, alias: String) async throws -> ConnectorAccount {
        try await send("POST",
                       "/connections/apps/\(APIClient.enc(slug))/accounts/\(APIClient.enc(accountId))/rename",
                       body: ["alias": alias], as: ConnectorAccount.self)
    }
    func messagingPlatforms() async throws -> MessagingPlatformsResponse {
        try await get("/connections/messaging")
    }
    func updateMessagingPlatform(_ id: String, body: [String: Any]) async throws -> MessagingPlatform {
        try await send("PUT", "/connections/messaging/\(APIClient.enc(id))", body: body,
                       as: MessagingPlatform.self)
    }
    func startWeixinQR() async throws -> WeixinQRStart {
        try await send("POST", "/connections/messaging/weixin/qr/start", body: [:], as: WeixinQRStart.self)
    }
    func pollWeixinQR(qrcode: String, baseUrl: String) async throws -> WeixinQRStatus {
        var body: [String: Any] = ["qrcode": qrcode]
        if !baseUrl.isEmpty { body["base_url"] = baseUrl }
        return try await send("POST", "/connections/messaging/weixin/qr/status", body: body, as: WeixinQRStatus.self)
    }
    func approveMessagingPairing(_ id: String, userId: String) async throws -> MessagingPlatform {
        try await send("POST", "/connections/messaging/\(APIClient.enc(id))/pairing/approve",
                       body: ["user_id": userId], as: MessagingPlatform.self)
    }
    func revokeMessagingPairing(_ id: String, userId: String) async throws -> MessagingPlatform {
        try await send("POST", "/connections/messaging/\(APIClient.enc(id))/pairing/revoke",
                       body: ["user_id": userId], as: MessagingPlatform.self)
    }

    func workspaces() async throws -> [WorkspaceRow] { try await get("/workspaces") }
    func createWorkspace(name: String, path: String, description: String) async throws -> WorkspaceRow {
        try await send("POST", "/workspaces",
                       body: ["name": name, "path": path, "description": description],
                       as: WorkspaceRow.self)
    }
    func deleteWorkspace(_ key: String) async throws {
        _ = try await send("DELETE", "/workspaces/\(APIClient.enc(key))", as: OkResponse.self)
    }
    func renameWorkspace(_ key: String, name: String) async throws -> WorkspaceRow {
        try await send("PUT", "/workspaces/\(APIClient.enc(key))", body: ["name": name],
                       as: WorkspaceRow.self)
    }
    func useWorkspace(_ key: String) async throws {
        _ = try await send("POST", "/workspaces/\(APIClient.enc(key))/use", body: [:], as: OkResponse.self)
    }
    func addFolder(_ key: String, path: String) async throws {
        _ = try await send("POST", "/workspaces/\(APIClient.enc(key))/folders",
                           body: ["path": path], as: OkResponse.self)
    }
    func removeFolder(_ key: String, path: String) async throws {
        let encoded = APIClient.enc(path)
        _ = try await send("DELETE", "/workspaces/\(APIClient.enc(key))/folders?path=\(encoded)",
                           as: OkResponse.self)
    }
    func resolveWorkspace(path: String) async throws -> WorkspaceRow {
        try await send("POST", "/workspaces/resolve", body: ["path": path], as: WorkspaceRow.self)
    }

    func cronJobs() async throws -> [CronJob] { try await get("/cron") }
    func createCron(_ body: [String: Any]) async throws -> CronJob {
        try await send("POST", "/cron", body: body, as: CronJob.self)
    }
    func deleteCron(_ id: String) async throws {
        _ = try await send("DELETE", "/cron/\(APIClient.enc(id))", as: OkResponse.self)
    }
    func cronAction(_ id: String, _ action: String) async throws -> OkResponse {
        try await send("POST", "/cron/\(APIClient.enc(id))/\(action)", body: [:], as: OkResponse.self)
    }
    func cronLogs(_ id: String) async throws -> [CronLog] {
        try await get("/cron/\(APIClient.enc(id))/logs")
    }
    func cronLogDetail(_ id: String, executionId: String) async throws -> CronLog {
        try await get("/cron/\(APIClient.enc(id))/logs/\(APIClient.enc(executionId))")
    }
    func cronTemplates() async throws -> [CronTemplate] {
        let response: CronTemplateListResponse = try await get("/cron/templates")
        return response.templates
    }
    func createCronFromTemplate(_ templateId: String, name: String? = nil,
                                schedule: String? = nil) async throws -> CronJob {
        var body: [String: Any] = ["template_id": templateId]
        if let name = name, !name.isEmpty { body["name"] = name }
        if let schedule = schedule, !schedule.isEmpty { body["schedule"] = schedule }
        return try await send("POST", "/cron/from-template", body: body, as: CronJob.self)
    }

    func skills(query: String? = nil) async throws -> [SkillEntry] {
        if let query = query, !query.isEmpty {
            return try await get("/skills?query=" + APIClient.enc(query))
        }
        return try await get("/skills")
    }
    func installSkill(source: String, force: Bool = false) async throws -> OkResponse {
        try await send("POST", "/skills/install", body: ["source": source, "force": force],
                       as: OkResponse.self)
    }
    func createSkill(name: String, description: String, content: String) async throws -> SkillDetail {
        try await send("POST", "/skills",
                       body: ["name": name, "description": description, "content": content],
                       as: SkillDetail.self)
    }
    func updateSkillContent(_ name: String, description: String, content: String) async throws -> SkillDetail {
        try await send("PUT", "/skills/\(APIClient.enc(name))",
                       body: ["description": description, "content": content],
                       as: SkillDetail.self)
    }
    func skillDetail(_ name: String) async throws -> SkillDetail {
        try await get("/skills/\(APIClient.enc(name))")
    }
    func skillFile(name: String, path: String) async throws -> SkillFilePreview {
        try await get("/skills/\(APIClient.enc(name))/file?path=" + APIClient.enc(path))
    }
    func updateSkill(_ name: String?) async throws {
        var body: [String: Any] = [:]
        if let name = name, !name.isEmpty { body["name"] = name }
        _ = try await send("POST", "/skills/update", body: body, as: EmptyResponse.self)
    }
    func uninstallSkill(_ name: String) async throws {
        _ = try await send("DELETE", "/skills/\(APIClient.enc(name))", as: OkResponse.self)
    }
    func auditSkills() async throws -> AuditReport { try await get("/skills/audit") }
    func taps() async throws -> [String: TapEntry] { try await get("/skills/taps") }
    func addTap(name: String, location: String) async throws {
        _ = try await send("POST", "/skills/taps", body: ["name": name, "location": location],
                           as: OkResponse.self)
    }
    func removeTap(_ name: String) async throws {
        _ = try await send("DELETE", "/skills/taps/\(APIClient.enc(name))", as: OkResponse.self)
    }
    func installFromTap(tap: String, skill: String) async throws {
        _ = try await send("POST", "/skills/taps/\(APIClient.enc(tap))/install",
                           body: ["skill": skill], as: OkResponse.self)
    }

    func builtinPlugins() async throws -> BuiltinPluginsConfig {
        try await get("/plugins/builtin")
    }
    func pluginIndexes() async throws -> [String: JSONValue] {
        let res = try await get("/plugins/indexes") as PluginIndexesResponse
        return res.indexes ?? [:]
    }
    func addPluginIndex(name: String, location: String) async throws {
        _ = try await send("POST", "/plugins/indexes",
                           body: ["name": name, "location": location], as: OkResponse.self)
    }
    func discoverPlugins(query: String = "") async throws -> [PluginDiscoverItem] {
        let path = query.isEmpty ? "/plugins/discover" : "/plugins/discover?q=" + APIClient.enc(query)
        let res = try await get(path) as PluginDiscoverResponse
        return res.plugins ?? []
    }
    func installDiscoveredPlugin(name: String) async throws {
        _ = try await send("POST", "/plugins/discover/install", body: ["name": name], as: OkResponse.self)
    }
    func creatorDraft(kind: String, name: String, description: String,
                      instructions: String) async throws -> CreatorDraftResponse {
        try await send("POST", "/creator/draft",
                       body: ["kind": kind, "name": name, "description": description,
                              "instructions": instructions], as: CreatorDraftResponse.self)
    }
    func creatorSave(kind: String, name: String, description: String,
                     instructions: String) async throws -> CreatorDraftResponse {
        try await send("POST", "/creator/save",
                       body: ["kind": kind, "name": name, "description": description,
                              "instructions": instructions], as: CreatorDraftResponse.self)
    }
    func connectorCatalog() async throws -> [ConnectorItem] {
        let res = try await get("/connectors") as ConnectorCatalogResponse
        return res.connectors ?? []
    }
    func toggleConnector(_ id: String, enabled: Bool) async throws -> ConnectorItem {
        try await send("POST", "/connectors/\(APIClient.enc(id))",
                       body: ["enabled": enabled], as: ConnectorItem.self)
    }
    func cuaStatus() async throws -> CUAStatus {
        try await get("/cua/status")
    }
    func updateCUAConfig(enabled: Bool, showPreviews: Bool, showAnimations: Bool,
                         allowSystemInput: Bool) async throws -> CUAStatus {
        try await send("POST", "/cua/config",
                       body: ["enabled": enabled, "show_previews": showPreviews,
                              "show_animations": showAnimations,
                              "allow_system_input": allowSystemInput], as: CUAStatus.self)
    }
    func saveCUAPermission(app: String, allowed: Bool) async throws -> CUAStatus {
        try await send("POST", "/cua/permissions", body: ["app": app, "allowed": allowed],
                       as: CUAStatus.self)
    }
    func planCUA(task: String, app: String) async throws -> CUAPlanResponse {
        try await send("POST", "/cua/plan", body: ["task": task, "app": app], as: CUAPlanResponse.self)
    }
    func actCUA(action: String, app: String, dryRun: Bool = true) async throws -> CUAPlanResponse {
        try await send("POST", "/cua/act", body: ["action": action, "app": app, "dry_run": dryRun],
                       as: CUAPlanResponse.self)
    }
    func voiceConfig() async throws -> VoiceConfig {
        try await get("/voice/config")
    }
    func updateVoiceConfig(inputEnabled: Bool, outputEnabled: Bool, provider: String? = nil,
                           baseURL: String? = nil, model: String? = nil,
                           ttsModel: String? = nil, voice: String? = nil,
                           apiKeyEnv: String? = nil) async throws -> VoiceConfig {
        var body: [String: Any] = ["input_enabled": inputEnabled, "output_enabled": outputEnabled]
        if let provider = provider { body["provider"] = provider }
        if let baseURL = baseURL { body["base_url"] = baseURL }
        if let model = model { body["model"] = model }
        if let ttsModel = ttsModel { body["tts_model"] = ttsModel }
        if let voice = voice { body["voice"] = voice }
        if let apiKeyEnv = apiKeyEnv { body["api_key_env"] = apiKeyEnv }
        return try await send("POST", "/voice/config", body: body, as: VoiceConfig.self)
    }

    func connectorOAuthStart(_ id: String) async throws -> ConnectorOAuthStartResponse {
        try await get("/connectors/\(APIClient.enc(id))/oauth/start")
    }

    func connectorOAuthCallback(_ id: String, code: String, state: String) async throws -> ConnectorOAuthCallbackResponse {
        try await send("POST", "/connectors/\(APIClient.enc(id))/oauth/callback",
                       body: ["code": code, "state": state],
                       as: ConnectorOAuthCallbackResponse.self)
    }

    func remoteClientStatus(deviceToken: String) async throws -> RemoteClientStatusResponse {
        let request = try makeRequest("GET", "/remote/client/status", body: nil,
                                      deviceToken: deviceToken)
        return try decode(RemoteClientStatusResponse.self, from: try await perform(request))
    }

    func remoteClientMessages(deviceToken: String) async throws -> RemoteMessagesResponse {
        let request = try makeRequest("GET", "/remote/client/messages", body: nil,
                                      deviceToken: deviceToken)
        return try decode(RemoteMessagesResponse.self, from: try await perform(request))
    }
    func voiceTranscribe(audioBase64: String, filename: String = "audio.wav") async throws -> VoiceTranscriptResponse {
        try await send("POST", "/voice/transcribe",
                       body: ["audio_base64": audioBase64, "filename": filename],
                       as: VoiceTranscriptResponse.self)
    }
    func voiceSpeak(text: String) async throws -> OkResponse {
        try await send("POST", "/voice/speak", body: ["text": text], as: OkResponse.self)
    }
    func remotePairStart(name: String = "desktop") async throws -> RemotePairStart {
        try await send("POST", "/remote/pair/start", body: ["name": name], as: RemotePairStart.self)
    }
    func remotePairClaim(code: String, name: String) async throws -> RemoteClaimResponse {
        try await send("POST", "/remote/pair/claim", body: ["code": code, "name": name],
                       as: RemoteClaimResponse.self)
    }
    func remoteDevices() async throws -> RemoteDevicesResponse {
        try await get("/remote/devices")
    }
    func remoteRevoke(_ id: String) async throws -> OkResponse {
        try await send("POST", "/remote/devices/\(APIClient.enc(id))/revoke", body: [:], as: OkResponse.self)
    }
    func importMcpConfig(source: String = "claude", path: String? = nil) async throws -> McpImportResponse {
        var body: [String: Any] = ["source": source]
        if let path = path, !path.isEmpty { body["path"] = path }
        return try await send("POST", "/mcp/import", body: body, as: McpImportResponse.self)
    }
    func saveBuiltinPlugins(subagents: BuiltinSubagentConfig, terminal: BuiltinTerminalConfig,
                            autoApprovalReview: Bool) async throws -> BuiltinPluginsConfig {
        let body: [String: Any] = [
            "subagents": [
                "max_depth": subagents.max_depth ?? 3,
                "max_parallel": subagents.max_parallel ?? 4,
                "default_model": subagents.default_model ?? "same",
                "allow_model_choice": subagents.allow_model_choice ?? true,
            ],
            "terminal": [
                "max_sessions": terminal.max_sessions ?? 16,
                "timeout_seconds": terminal.timeout_seconds ?? 120,
                "max_output_chars": terminal.max_output_chars ?? 200000,
            ],
            "auto_approval_review": autoApprovalReview,
        ]
        return try await send("POST", "/plugins/builtin", body: body, as: BuiltinPluginsConfig.self)
    }
    func plugins() async throws -> [PluginRow] { try await get("/plugins") }
    func pluginDetail(_ name: String) async throws -> PluginDetail {
        try await get("/plugins/\(APIClient.enc(name))")
    }
    func installPlugin(source: String) async throws {
        _ = try await send("POST", "/plugins/install", body: ["source": source], as: OkResponse.self)
    }
    func pluginAction(_ name: String, _ action: String) async throws {
        _ = try await send("POST", "/plugins/\(APIClient.enc(name))/\(action)", body: [:], as: OkResponse.self)
    }
    func removePlugin(_ name: String) async throws {
        _ = try await send("DELETE", "/plugins/\(APIClient.enc(name))", as: OkResponse.self)
    }

    func mcpServers() async throws -> [McpServer] {
        let response: McpListResponse = try await get("/mcp")
        return response.servers
    }
    func addMcp(_ body: [String: Any]) async throws {
        _ = try await send("POST", "/mcp", body: body, as: OkResponse.self)
    }
    func mcpAction(_ name: String, _ action: String) async throws -> McpTestResult {
        try await send("POST", "/mcp/\(APIClient.enc(name))/\(action)", body: [:], as: McpTestResult.self)
    }
    func removeMcp(_ name: String) async throws {
        _ = try await send("DELETE", "/mcp/\(APIClient.enc(name))", as: OkResponse.self)
    }
    func mcpLogs(limit: Int = 50, server: String? = nil) async throws -> [McpLogEntry] {
        var path = "/mcp/logs?limit=\(limit)"
        if let server = server, !server.isEmpty { path += "&server=" + APIClient.enc(server) }
        let response: McpLogsResponse = try await get(path)
        return response.logs
    }
    func mcpTools(_ name: String) async throws -> McpServerTools {
        try await get("/mcp/\(APIClient.enc(name))/tools")
    }
    func updateMcpTools(_ name: String, include: [String]?, exclude: [String]) async throws {
        var body: [String: Any] = ["exclude": exclude]
        if let include = include { body["include"] = include } else { body["include"] = NSNull() }
        _ = try await send("POST", "/mcp/\(APIClient.enc(name))/tools", body: body,
                           as: McpToolsUpdateResponse.self)
    }

    func models() async throws -> ModelsInfo { try await get("/models") }
    func setModel(_ model: String, provider: String, addIfMissing: Bool = true) async throws {
        _ = try await send("POST", "/models/set",
                           body: ["model": model, "provider": provider, "add_if_missing": addIfMissing],
                           as: OkResponse.self)
    }
    func providers() async throws -> [String: ProviderEntry] {
        let response: ProvidersResponse = try await get("/providers")
        return response.providers
    }
    func addProvider(_ body: [String: Any]) async throws {
        _ = try await send("POST", "/providers", body: body, as: OkResponse.self)
    }
    func updateProvider(_ name: String, body: [String: Any]) async throws {
        _ = try await send("PUT", "/providers/\(APIClient.enc(name))", body: body, as: OkResponse.self)
    }
    func setProviderKey(_ name: String, value: String) async throws {
        _ = try await send("POST", "/providers/\(APIClient.enc(name))/key",
                           body: ["value": value], as: OkResponse.self)
    }
    func testProvider(_ name: String) async throws -> ProviderTestResult {
        try await send("POST", "/providers/\(APIClient.enc(name))/test", body: [:],
                       as: ProviderTestResult.self)
    }
    func removeProvider(_ name: String, force: Bool) async throws {
        _ = try await send("DELETE", "/providers/\(APIClient.enc(name))?force=\(force ? 1 : 0)",
                           as: OkResponse.self)
    }
    func addProviderModel(_ name: String, model: String) async throws {
        _ = try await send("POST", "/providers/\(APIClient.enc(name))/models",
                           body: ["model": model], as: OkResponse.self)
    }
    func addProviderModels(_ name: String, models: [String]) async throws {
        _ = try await send("POST", "/providers/\(APIClient.enc(name))/models",
                           body: ["models": models], as: OkResponse.self)
    }
    func renameProviderModel(_ name: String, model: String, newModel: String,
                             contextWindow: Int?) async throws {
        var body: [String: Any] = ["model": newModel]
        if let contextWindow = contextWindow { body["context_window"] = contextWindow }
        _ = try await send("PUT", "/providers/\(APIClient.enc(name))/models/\(APIClient.enc(model))",
                           body: body, as: OkResponse.self)
    }
    func deleteProviderModel(_ name: String, model: String) async throws {
        _ = try await send("DELETE", "/providers/\(APIClient.enc(name))/models/\(APIClient.enc(model))",
                           as: OkResponse.self)
    }
    func syncProviderModels(_ name: String) async throws -> SyncModelsResult {
        try await send("POST", "/providers/\(APIClient.enc(name))/sync-models", body: [:],
                       as: SyncModelsResult.self)
    }
    func catalog(query: String = "", provider: String = "", limit: Int = 40) async throws -> CatalogResponse {
        var parts: [String] = []
        if !query.isEmpty { parts.append("query=" + APIClient.enc(query)) }
        if !provider.isEmpty { parts.append("provider=" + APIClient.enc(provider)) }
        parts.append("limit=\(limit)")
        return try await get("/catalog?" + parts.joined(separator: "&"))
    }
    func importHermes(source: String? = nil, copyKeys: Bool = true) async throws -> ImportSummary {
        var body: [String: Any] = ["copy_keys": copyKeys]
        if let source = source, !source.isEmpty { body["source"] = source }
        return try await send("POST", "/import/hermes", body: body, as: ImportSummary.self)
    }

    func profiles() async throws -> ProfilesInfo { try await get("/profiles") }
    func createProfile(_ name: String, clone: Bool) async throws {
        _ = try await send("POST", "/profiles", body: ["name": name, "clone": clone],
                           as: OkResponse.self)
    }
    func useProfile(_ name: String) async throws {
        _ = try await send("POST", "/profiles/\(APIClient.enc(name))/use", body: [:], as: OkResponse.self)
    }
    func deleteProfile(_ name: String, force: Bool) async throws {
        _ = try await send("DELETE", "/profiles/\(APIClient.enc(name))?force=\(force ? 1 : 0)",
                           as: OkResponse.self)
    }

    func homeConfig() async throws -> [String: JSONValue] {
        try await get("/config")
    }
    func configSchema() async throws -> ConfigSchemaResponse {
        try await get("/config/schema")
    }
    func setConfig(key: String, value: Any) async throws {
        _ = try await send("POST", "/config/set", body: ["key": key, "value": value],
                           as: OkResponse.self)
    }
    func unsetConfig(key: String) async throws {
        _ = try await send("POST", "/config/unset", body: ["key": key], as: OkResponse.self)
    }

    func compactSession(_ id: String, instructions: String = "") async throws -> OkResponse {
        try await send("POST", "/sessions/\(APIClient.enc(id))/compact",
                       body: ["instructions": instructions], as: OkResponse.self)
    }

    func contextReport(session: String? = nil) async throws -> [String: JSONValue] {
        var path = "/context"
        if let session = session, !session.isEmpty {
            path += "?session=" + APIClient.enc(session)
        }
        return try await get(path)
    }

    func library() async throws -> LibraryResponse { try await get("/library") }
    func libraryPreview(path: String) async throws -> LibraryPreview {
        try await get("/library/preview?path=" + APIClient.enc(path))
    }
    func inbox() async throws -> InboxResponse { try await get("/inbox") }

    func workspaceFiles(path: String = "") async throws -> WorkspaceFilesResponse {
        var url = "/workspace/files"
        if !path.isEmpty { url += "?path=" + APIClient.enc(path) }
        return try await get(url)
    }
    func workspaceFile(path: String) async throws -> WorkspaceFileContent {
        try await get("/workspace/file?path=" + APIClient.enc(path))
    }
    func workspaceChanges() async throws -> WorkspaceChangesResponse {
        try await get("/workspace/changes")
    }
    func workspaceDiff(path: String) async throws -> WorkspaceDiffResponse {
        try await get("/workspace/diff?path=" + APIClient.enc(path))
    }
    func reviews() async throws -> JSONValue {
        try await get("/reviews")
    }
    func worktrees() async throws -> JSONValue {
        try await get("/worktrees")
    }
    func createWorktree(branch: String, path: String) async throws -> JSONValue {
        try await send("POST", "/worktrees", body: ["branch": branch, "path": path], as: JSONValue.self)
    }
    func removeWorktree(path: String) async throws {
        let encoded = APIClient.enc(path)
        _ = try await send("DELETE", "/worktrees?path=" + encoded, body: [:], as: OkResponse.self)
    }

    func createTerminal(cwd: String? = nil) async throws -> TerminalSnapshot {
        var body: [String: Any] = ["cols": 100, "rows": 30]
        if let cwd = cwd, !cwd.isEmpty { body["cwd"] = cwd }
        return try await send("POST", "/terminals", body: body, as: TerminalSnapshot.self)
    }
    func terminalSnapshot(_ id: String, since: Int, styledSince: Int = 0) async throws -> TerminalSnapshot {
        try await get("/terminals/\(APIClient.enc(id))?since=\(since)&styled_since=\(styledSince)")
    }
    func terminalInput(_ id: String, text: String) async throws {
        _ = try await send("POST", "/terminals/\(APIClient.enc(id))/input",
                           body: ["text": text], as: OkResponse.self)
    }
    func resizeTerminal(_ id: String, cols: Int, rows: Int) async throws {
        _ = try await send("POST", "/terminals/\(APIClient.enc(id))/resize",
                           body: ["cols": cols, "rows": rows], as: OkResponse.self)
    }
    func closeTerminal(_ id: String) async throws {
        _ = try await send("DELETE", "/terminals/\(APIClient.enc(id))", as: OkResponse.self)
    }

    func gateway() async throws -> GatewayStatus { try await get("/gateway") }
    func pairApprove(platform: String, code: String) async throws {
        _ = try await send("POST", "/gateway/pair-approve",
                           body: ["platform": platform, "code": code], as: OkResponse.self)
    }
}
