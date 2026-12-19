import SwiftUI
import AppKit

enum AppSection: String, CaseIterable, Identifiable {
    case chat, overview, sessions, agents, workspaces, cron, skills, plugins, mcp, models, profiles, gateway, config
    case connections, market, library, inbox, reviews
    case appearance, settings
    var id: String { rawValue }
    static let reviewsSection: AppSection = .reviews
    static func reviewsViewFactory() -> some View { ReviewsView() }

    var title: String {
        switch self {
        case .chat: return "对话"
        case .overview: return "概览"
        case .sessions: return "会话"
        case .agents: return "智能体"
        case .workspaces: return "工作区"
        case .cron: return "定时任务"
        case .skills: return "技能"
        case .plugins: return "插件"
        case .mcp: return "MCP"
        case .models: return "模型"
        case .profiles: return "配置档案"
        case .gateway: return "网关"
        case .config: return "配置"
        case .connections: return "连接"
        case .market: return "技能与插件"
        case .library: return "资源库"
        case .inbox: return "收件箱"
        case .reviews: return "审阅"
        case .appearance: return "外观与键位"
        case .settings: return "设置"
        }
    }

    var icon: String {
        switch self {
        case .chat: return "bubble.left.and.bubble.right"
        case .overview: return "square.grid.2x2"
        case .sessions: return "clock.arrow.circlepath"
        case .agents: return "person.2"
        case .workspaces: return "folder"
        case .cron: return "calendar.badge.clock"
        case .skills: return "book"
        case .plugins: return "puzzlepiece"
        case .mcp: return "cable.connector"
        case .models: return "cpu"
        case .profiles: return "person.crop.circle"
        case .gateway: return "antenna.radiowaves.left.and.right"
        case .config: return "gearshape"
        case .connections: return "link"
        case .market: return "storefront"
        case .library: return "photo.on.rectangle.angled"
        case .inbox: return "tray"
        case .reviews: return "arrow.triangle.pull"
        case .appearance: return "paintbrush"
        case .settings: return "gearshape"
        }
    }
}

// MARK: - Backend / app state

@MainActor
final class AppModel: ObservableObject {
    @Published var backendPort: Int?
    @Published var backendError: String?
    @Published var booting = true
    @Published var selected: AppSection = .chat {
        didSet {
            if ProcessInfo.processInfo.environment["FISH_DESKTOP_DEBUG"] != nil {
                FileHandle.standardError.write(Data("selected=\(selected.rawValue)\n".utf8))
            }
        }
    }

    @Published var overview: Overview?
    @Published var doctor: DoctorInfo?

    @Published var sessions: [SessionRow] = []
    @Published var archivedSessions: [SessionRow] = []
    @Published var sessionQuery = ""
    @Published var searchHits: [SearchHit] = []
    @Published var currentSessionId: String?
    @Published var messages: [ChatMessage] = []
    @Published var chatInput = ""
    @Published var chatBusy = false
    @Published var chatAgent = ""
    @Published var chatWorkspace = ""
    @Published var chatModel = ""
    @Published var chatProvider = ""
    @Published var chatReasoningEffort = ""
    @Published var composerMode = "standard"
    @Published var inputHistory: [String] = []
    private var inputHistoryIndex: Int?
    var composerModeLabel: String {
        switch composerMode {
        case "chat": return "对话模式"
        case "ptc": return "PTC 模式"
        case "minimal": return "极简模式"
        case "creator": return "创造模式"
        default: return "标准模式"
        }
    }
    var composerTokenEstimate: Int {
        let recent = messages.suffix(20).map { $0.text }.joined() + chatInput
        return max(1, Int(Double(recent.count) / 3.2))
    }
    var pluginReferences: [String] { plugins.map { $0.name } }
    var sessionReferences: [String] { sessions.map { $0.id } }
    @Published var chatAttachments: [ComposerAttachment] = []
    @Published var activeRunId: String?
    @Published var runApprovals: [RunApproval] = []
    @Published var terminalTabs: [TerminalTab] = []
    @Published var activeTerminalId: String?
    @Published var terminalError: String?
    @Published var renameTerminalId: String?
    @Published var renameDraft = ""
    @Published var terminalSplit = false
    @Published var splitTerminalId: String?
    private var terminalSequence = 0
    private var terminalWriteTasks: [String: Task<Void, Never>] = [:]
    private var didRestoreTerminalLayout = false
    private let terminalLayoutKey = "fish.layout.terminalLayout"

    var terminalPollKey: String { terminalTabs.map { $0.id }.joined(separator: ",") }
    var terminalInput: String {
        get { terminalInput(for: activeTerminalId) }
        set { if let id = activeTerminalId { setTerminalInput(newValue, for: id) } }
    }
    var terminalId: String? {
        get { activeTerminalId }
        set { activeTerminalId = newValue }
    }
    private var activeTerminalIndex: Int? {
        terminalTabs.firstIndex { $0.id == activeTerminalId }
    }
    var terminalOutput: String {
        get { activeTerminalIndex.map { terminalTabs[$0].output } ?? "" }
        set { if let index = activeTerminalIndex { terminalTabs[index].output = newValue } }
    }
    var terminalCursor: Int {
        get { activeTerminalIndex.map { terminalTabs[$0].cursor } ?? 0 }
        set { if let index = activeTerminalIndex { terminalTabs[index].cursor = newValue } }
    }
    var terminalAlive: Bool {
        get { activeTerminalIndex.map { terminalTabs[$0].alive } ?? false }
        set { if let index = activeTerminalIndex { terminalTabs[index].alive = newValue } }
    }
    var activeTerminalTitle: String {
        activeTerminalIndex.map { terminalTabs[$0].title } ?? "终端"
    }

    func terminalTab(_ id: String?) -> TerminalTab? {
        guard let id = id else { return nil }
        return terminalTabs.first { $0.id == id }
    }

    func terminalTitle(for id: String?) -> String? {
        terminalTab(id)?.title
    }

    func terminalInput(for id: String?) -> String {
        guard let id = id, let tab = terminalTabs.first(where: { $0.id == id }) else { return "" }
        return tab.input
    }

    func setTerminalInput(_ text: String, for id: String) {
        guard let index = terminalTabs.firstIndex(where: { $0.id == id }) else { return }
        terminalTabs[index].input = text
    }
    var activeTerminalShell: String? {
        activeTerminalIndex.flatMap { terminalTabs[$0].shell }
    }
    var activeTerminalCwd: String? {
        activeTerminalIndex.flatMap { terminalTabs[$0].cwd }
    }
    let appearance = AppearanceStore.shared

    @Published var agents: [AgentSpec] = []
    @Published var agentSections: [AgentSection] = []
    @Published var activeAgentName: String?
    @Published var workspaces: [WorkspaceRow] = []
    @Published var cronJobs: [CronJob] = []
    @Published var cronTemplates: [CronTemplate] = []
    @Published var cronLogs: [CronLog] = []
    @Published var skills: [SkillEntry] = []
    @Published var taps: [String: TapEntry] = [:]
    @Published var skillsQuery = ""
    @Published var plugins: [PluginRow] = []
    @Published var pluginDetail: PluginDetail?
    @Published var builtinPlugins = BuiltinPluginsConfig()
    @Published var mcpServers: [McpServer] = []
    @Published var mcpLogs: [McpLogEntry] = []
    @Published var modelsInfo: ModelsInfo?
    @Published var providers: [String: ProviderEntry] = [:]
    @Published var profilesInfo: ProfilesInfo?
    @Published var gateway: GatewayStatus?
    @Published var configValues: [String: JSONValue] = [:]
    @Published var library: LibraryResponse?
    @Published var inbox: InboxResponse?
    @Published var showCommandPalette = false
    @Published var workspacePanelTab = "overview"
    @Published var rightPanelFullScreen = false
    @Published var sideSessionId: String?
    @Published var sideMessages: [ChatMessage] = []
    @Published var sideInput = ""
    @Published var sideBusy = false
    @Published var trajectory: TrajectoryResponse?
    @Published var compactionSummaries: [CompactionSummary] = []
    @Published var workspaceFiles: WorkspaceFilesResponse?
    @Published var workspaceFilesPath = ""
    @Published var workspaceFile: WorkspaceFileContent?
    @Published var workspaceFileLoading = false
    @Published var workspaceChanges: WorkspaceChangesResponse?
    @Published var workspaceDiff: WorkspaceDiffResponse?
    @Published var workspaceDiffPath = ""
    @Published var workspacePanelError: String?

    @Published var errorMessage: String?
    @Published var toast: String?

    let client = APIClient()
    private var process: Process?
    private var terminateObserver: NSObjectProtocol?

    init() {
        terminateObserver = NotificationCenter.default.addObserver(
            forName: NSApplication.willTerminateNotification, object: nil, queue: .main
        ) { [weak self] _ in
            MainActor.assumeIsolated {
                self?.stopBackend()
            }
        }
    }

    deinit {
        if let observer = terminateObserver {
            NotificationCenter.default.removeObserver(observer)
        }
    }

    // MARK: backend lifecycle

    private func pythonExecutable() -> String {
        let env = ProcessInfo.processInfo.environment
        if let explicit = env["FISH_PYTHON"], !explicit.isEmpty { return explicit }
        // Embedded runtime path: Contents/Resources/python/bin/python3
        let embedded = resourcesPath() + "/python/bin/python3"
        if FileManager.default.isExecutableFile(atPath: embedded) { return embedded }
        let candidates = [
            resourcesPath() + "/python/bin/python3",
            "/opt/homebrew/bin/python3.11",
            "/opt/homebrew/opt/python@3.11/bin/python3.11",
            "/usr/local/bin/python3.11",
            "/opt/homebrew/bin/python3",
            "/usr/local/bin/python3",
        ]
        for path in candidates where FileManager.default.isExecutableFile(atPath: path) {
            return path
        }
        return "/usr/bin/python3"
    }

    private func resourcesPath() -> String {
        Bundle.main.resourcePath ?? FileManager.default.currentDirectoryPath
    }

    private func startBackendSync() throws -> Int {
        let env = ProcessInfo.processInfo.environment
        let home = env["FISH_HARNESS_HOME"] ?? (NSHomeDirectory() + "/.fish_harness")
        try? FileManager.default.createDirectory(atPath: home, withIntermediateDirectories: true)
        let defaultCwd = NSHomeDirectory() + "/fish_harness"
        let cwd = env["FISH_DESKTOP_CWD"]
            ?? (FileManager.default.fileExists(atPath: defaultCwd) ? defaultCwd : home)
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: pythonExecutable())
        proc.arguments = ["-m", "fish_harness.desktop_backend", "--home", home, "--cwd", cwd, "--port", "0"]
        var penv = env
        let token = env["FISH_CONSOLE_TOKEN"] ?? UUID().uuidString.replacingOccurrences(of: "-", with: "")
        penv["FISH_CONSOLE_TOKEN"] = token
        client.setToken(token)
        let srcPath = resourcesPath() + "/fish_harness/src"
        if FileManager.default.fileExists(atPath: srcPath) {
            penv["PYTHONPATH"] = srcPath
        }
        penv["PYTHONDONTWRITEBYTECODE"] = "1"
        if penv["FISH_HARNESS_HOME"] == nil { penv["FISH_HARNESS_HOME"] = home }
        let cuaHelper = resourcesPath() + "/bin/cua_helper"
        if FileManager.default.isExecutableFile(atPath: cuaHelper),
           penv["FISH_CUA_NATIVE_HELPER"] == nil {
            penv["FISH_CUA_NATIVE_HELPER"] = cuaHelper
        }
        proc.environment = penv
        let pipe = Pipe()
        proc.standardOutput = pipe
        proc.standardError = FileHandle.nullDevice
        try proc.run()
        self.process = proc
        let handle = pipe.fileHandleForReading
        var buffer = Data()
        let deadline = Date().addingTimeInterval(30)
        while Date() < deadline {
            let chunk = handle.availableData
            if chunk.isEmpty { break }
            buffer.append(chunk)
            if let text = String(data: buffer, encoding: .utf8) {
                for line in text.split(separator: "\n") {
                    if line.hasPrefix("FISH_CONSOLE_PORT=") {
                        let value = line.replacingOccurrences(of: "FISH_CONSOLE_PORT=", with: "")
                        if let port = Int(value.trimmingCharacters(in: .whitespaces)) {
                            return port
                        }
                    }
                }
            }
        }
        throw APIError(message: "桌面后端未报告端口")
    }

    func stopBackend() {
        if let proc = process, proc.isRunning {
            proc.terminate()
        }
        process = nil
    }

    func boot() async {
        if backendPort != nil { return }
        booting = true
        do {
            let port = try startBackendSync()
            client.setPort(port)
            backendPort = port
            await refreshAll()
            await restoreTerminalLayoutIfNeeded()
        } catch {
            backendError = error.localizedDescription
            errorMessage = error.localizedDescription
        }
        booting = false
    }

    // MARK: generic helpers

    func fail(_ error: Error) {
        errorMessage = error.localizedDescription
    }

    func flash(_ text: String) {
        toast = text
    }

    func select(_ section: AppSection) {
        selected = section
    }

    func refreshAll() async {
        do {
            overview = try await client.overview()
            doctor = try await client.doctor()
            sessions = try await client.sessions(all: false)
            archivedSessions = ((try? await client.sessions(all: true)) ?? []).filter { $0.archived == true }
            agents = try await client.agents()
            agentSections = (try? await client.agentSections())?.sections ?? []
            activeAgentName = (try? await client.currentAgent())?.name
            workspaces = try await client.workspaces()
            cronJobs = try await client.cronJobs()
            skills = try await client.skills(query: skillsQuery.isEmpty ? nil : skillsQuery)
            taps = try await client.taps()
            plugins = try await client.plugins()
            if let bp = try? await client.builtinPlugins() { builtinPlugins = bp }
            mcpServers = try await client.mcpServers()
            mcpLogs = (try? await client.mcpLogs(limit: 40)) ?? mcpLogs
            modelsInfo = try await client.models()
            if chatModel.isEmpty { chatModel = modelsInfo?.model ?? overview?.model ?? "" }
            if chatProvider.isEmpty { chatProvider = normalizeProvider(modelsInfo?.provider ?? overview?.provider) }
            providers = try await client.providers()
            profilesInfo = try await client.profiles()
            gateway = try await client.gateway()
            configValues = try await client.homeConfig()
            library = try? await client.library()
            inbox = try? await client.inbox()
        } catch {
            fail(error)
        }
    }

    func loadMcpLogs() async {
        do { mcpLogs = try await client.mcpLogs(limit: 40) } catch { fail(error) }
    }

    func loadCronTemplates() async {
        do { cronTemplates = try await client.cronTemplates() } catch { fail(error) }
    }

    func refreshOverview() async {
        do {
            overview = try await client.overview()
            doctor = try await client.doctor()
        } catch { fail(error) }
    }

    // MARK: chat

    func setComposerMode(_ mode: String) {
        let allowed = ["standard", "chat", "ptc", "minimal", "creator"]
        guard allowed.contains(mode) else { return }
        composerMode = mode
        flash("工作模式：\(composerModeLabel)")
    }

    func recallPreviousInput() {
        guard !inputHistory.isEmpty else { return }
        if let idx = inputHistoryIndex {
            inputHistoryIndex = max(0, idx - 1)
        } else {
            inputHistoryIndex = inputHistory.count - 1
        }
        chatInput = inputHistory[inputHistoryIndex ?? 0]
    }

    func recallNextInput() {
        guard let idx = inputHistoryIndex else { return }
        if idx + 1 < inputHistory.count {
            inputHistoryIndex = idx + 1
            chatInput = inputHistory[idx + 1]
        } else {
            inputHistoryIndex = nil
            chatInput = ""
        }
    }

    func archiveAllSessions() async {
        do {
            let count = try await client.archiveAllSessions()
            await refreshAll()
            flash("已归档 \(count) 个会话")
        } catch { fail(error) }
    }

    func saveBuiltinPlugins(maxDepth: Int, maxParallel: Int, defaultModel: String,
                            allowModelChoice: Bool, terminalMax: Int,
                            terminalTimeout: Int, autoReview: Bool) async {
        do {
            let sub = BuiltinSubagentConfig(max_depth: maxDepth, max_parallel: maxParallel,
                                            default_model: defaultModel,
                                            allow_model_choice: allowModelChoice)
            let term = BuiltinTerminalConfig(max_sessions: terminalMax,
                                             timeout_seconds: terminalTimeout,
                                             max_output_chars: builtinPlugins.terminal?.max_output_chars ?? 200000)
            builtinPlugins = try await client.saveBuiltinPlugins(subagents: sub, terminal: term,
                                                                  autoApprovalReview: autoReview)
            flash("已保存内置插件配置")
        } catch { fail(error) }
    }

    func newChat() {
        currentSessionId = nil
        messages = []
        chatInput = ""
        chatAttachments = []
        chatModel = modelsInfo?.model ?? overview?.model ?? ""
        chatProvider = normalizeProvider(modelsInfo?.provider ?? overview?.provider)
        chatReasoningEffort = ""
    }

    func reasoningDisplayLabel(_ effort: String) -> String {
        switch effort {
        case "": return "默认"
        case "none": return "关闭"
        case "minimal": return "最低"
        case "low": return "低"
        case "medium": return "中"
        case "high": return "高"
        case "xhigh": return "最高"
        default: return effort
        }
    }

    func normalizeProvider(_ value: String?) -> String {
        let raw = value ?? ""
        if raw.hasPrefix("custom:") { return String(raw.dropFirst("custom:".count)) }
        return raw
    }

    var chatProviderNames: [String] {
        var names = ["mock", "echo", "openai"]
        for key in ((modelsInfo?.providers ?? []) + providers.keys.sorted()) where !names.contains(key) {
            names.append(key)
        }
        if !chatProvider.isEmpty && !names.contains(normalizeProvider(chatProvider)) {
            names.append(normalizeProvider(chatProvider))
        }
        return names
    }

    func chatModelOptions(for provider: String) -> [ModelOption] {
        if let options = modelsInfo?.models_by_provider?[provider], !options.isEmpty {
            return options
        }
        if provider == "echo" {
            return [ModelOption(id: "echo", name: "echo", context: 0, output: 0, reasoning: nil,
                                tool_call: nil, source: "builtin", configured: true)]
        }
        if provider == "mock" {
            return [ModelOption(id: "mock-model", name: "mock-model", context: 0, output: 0,
                                reasoning: nil, tool_call: nil, source: "builtin", configured: true)]
        }
        if let model = modelsInfo?.model, !model.isEmpty, normalizeProvider(modelsInfo?.provider) == provider {
            return [ModelOption(id: model, name: model, context: modelsInfo?.active_context_window ?? 0,
                                output: 0, reasoning: nil, tool_call: nil, source: "configured", configured: true)]
        }
        return []
    }

    func setChatModel(_ modelName: String, provider: String) async {
        chatModel = modelName
        chatProvider = normalizeProvider(provider)
        guard let sid = currentSessionId else { return }
        do {
            _ = try await client.updateSessionSettings(sid, model: modelName, provider: chatProvider,
                                                       reasoningEffort: nil)
            await refreshAll()
            flash("对话模型：\(modelName) @ \(chatProvider)")
        } catch { fail(error) }
    }

    func setChatReasoningEffort(_ effort: String) async {
        chatReasoningEffort = effort
        guard let sid = currentSessionId else { return }
        do {
            _ = try await client.updateSessionSettings(sid, model: nil, provider: nil,
                                                       reasoningEffort: effort)
            await refreshAll()
            flash("推理强度：\(reasoningDisplayLabel(effort))")
        } catch { fail(error) }
    }

    func composedText(_ text: String) -> String {
        let refs = chatAttachments.map { attachment -> String in
            switch attachment.kind {
            case "image": return "@image:\(attachment.value)"
            case "folder": return "@folder:\(attachment.value)"
            case "link": return "@link:\(attachment.value)"
            default: return "@file:\(attachment.value)"
            }
        }
        return (refs + [text]).joined(separator: "\n")
    }

    func sendChat() async {
        let text = chatInput.trimmingCharacters(in: .whitespacesAndNewlines)
        guard (!text.isEmpty || !chatAttachments.isEmpty), !chatBusy else { return }
        let outgoing = composedText(text)
        if !text.isEmpty {
            inputHistory.append(text)
            if inputHistory.count > 100 { inputHistory.removeFirst(inputHistory.count - 100) }
            inputHistoryIndex = nil
        }
        chatBusy = true
        chatInput = ""
        chatAttachments = []
        runApprovals = []
        activeRunId = nil
        messages.append(ChatMessage(role: "user", text: outgoing))
        do {
            if currentSessionId == nil {
                let title = text.isEmpty ? "新对话" : String(text.prefix(40))
                let row = try await client.createSession(title: title)
                currentSessionId = row.id
            }
            guard let sid = currentSessionId else { chatBusy = false; return }
            let handle = try await client.startSessionChatStream(
                sid, text: outgoing,
                model: chatModel.isEmpty ? nil : chatModel,
                provider: chatProvider.isEmpty ? nil : chatProvider,
                reasoningEffort: chatReasoningEffort,
                mode: composerMode)
            activeRunId = handle.job_id
            var liveText = ""
            var liveReasoning = ""
            var streamIndex: Int?
            var finalStatus = "completed"
            var sawTerminal = false
            for try await status in client.streamRunEvents(handle.job_id, since: 0) {
                for event in status.events {
                    applyStreamEvent(event, liveText: &liveText, liveReasoning: &liveReasoning,
                                     streamIndex: &streamIndex)
                }
                runApprovals = status.pending_approvals ?? []
                if ["completed", "error", "aborted", "timeout"].contains(status.status) {
                    sawTerminal = true
                    finalStatus = status.status
                    if status.status == "error" {
                        let message = (status.error ?? "").isEmpty ? "未知错误" : (status.error ?? "")
                        messages.append(ChatMessage(role: "system", text: "运行失败：\(message)"))
                    } else if status.status == "timeout" {
                        messages.append(ChatMessage(role: "system", text: "运行超时"))
                    }
                    break
                }
            }
            if !sawTerminal {
                finalStatus = "error"
                messages.append(ChatMessage(role: "system", text: "流式连接已中断"))
            }
            if let idx = streamIndex, idx < messages.count {
                messages[idx].streaming = false
            }
            if finalStatus != "error" {
                await refreshAll()
            }
        } catch {
            messages.append(ChatMessage(role: "system", text: error.localizedDescription))
            fail(error)
        }
        runApprovals = []
        activeRunId = nil
        chatBusy = false
    }

    func stopChat() async {
        guard let jobId = activeRunId, chatBusy else { return }
        do {
            try await client.interruptRun(jobId)
            flash("正在停止生成…")
        } catch { fail(error) }
    }

    func decideApproval(_ approval: RunApproval, allow: Bool) async {
        guard let jobId = activeRunId else { return }
        do {
            try await client.runApproval(jobId, requestId: approval.request_id, allow: allow)
            runApprovals.removeAll { $0.request_id == approval.request_id }
            flash(allow ? "已允许工具调用" : "已拒绝工具调用")
        } catch { fail(error) }
    }

    func steerChat() async {
        guard let jobId = activeRunId, chatBusy else { return }
        let text = chatInput.trimmingCharacters(in: .whitespacesAndNewlines)
        guard (!text.isEmpty || !chatAttachments.isEmpty), !chatAttachments.isEmpty || !text.isEmpty else { return }
        let outgoing = composedText(text)
        if !text.isEmpty {
            inputHistory.append(text)
            inputHistoryIndex = nil
        }
        chatInput = ""
        chatAttachments = []
        do {
            try await client.steerRun(jobId, text: outgoing)
            messages.append(ChatMessage(role: "user", text: outgoing))
            flash("已排队，将在下一步生效")
        } catch { fail(error) }
    }

    // MARK: terminal

    func startTerminal() async {
        do {
            let snapshot = try await client.createTerminal()
            terminalSequence += 1
            let tab = TerminalTab(id: snapshot.id, title: "终端 \(terminalSequence)",
                                  output: snapshot.output ?? "", cursor: snapshot.cursor ?? 0,
                                  alive: snapshot.alive ?? true, shell: snapshot.shell,
                                  cwd: snapshot.cwd, styled: snapshot.styled ?? "",
                                  styledCursor: snapshot.styled_cursor ?? 0)
            let previousActive = activeTerminalId
            terminalTabs.append(tab)
            if terminalSplit && splitTerminalId == nil, let previous = previousActive,
               terminalTabs.contains(where: { $0.id == previous }) {
                splitTerminalId = snapshot.id
                activeTerminalId = previous
            } else {
                activeTerminalId = snapshot.id
            }
            terminalError = nil
            saveTerminalLayout()
        } catch { terminalError = error.localizedDescription }
    }

    func addTerminal() async {
        await startTerminal()
    }

    func selectTerminalTab(_ id: String) {
        guard terminalTabs.contains(where: { $0.id == id }) else { return }
        if terminalSplit, splitTerminalId == id, let previous = activeTerminalId {
            activeTerminalId = id
            splitTerminalId = previous
        } else {
            activeTerminalId = id
        }
        terminalError = nil
        saveTerminalLayout()
    }

    func assignSplitTerminal(_ id: String) {
        guard terminalTabs.contains(where: { $0.id == id }) else { return }
        if id == activeTerminalId {
            if let other = terminalTabs.first(where: { $0.id != activeTerminalId }) {
                splitTerminalId = other.id
            }
            return
        }
        splitTerminalId = id
        saveTerminalLayout()
    }

    func toggleTerminalSplit() {
        if terminalSplit {
            terminalSplit = false
            splitTerminalId = nil
            saveTerminalLayout()
            return
        }
        terminalSplit = true
        if let other = terminalTabs.first(where: { $0.id != activeTerminalId }) {
            splitTerminalId = other.id
        } else {
            splitTerminalId = nil
        }
        saveTerminalLayout()
    }

    func moveTerminalTab(draggedId: String, before targetId: String) {
        guard draggedId != targetId,
              let from = terminalTabs.firstIndex(where: { $0.id == draggedId }),
              let target = terminalTabs.firstIndex(where: { $0.id == targetId }) else { return }
        let tab = terminalTabs.remove(at: from)
        guard let targetAfter = terminalTabs.firstIndex(where: { $0.id == targetId }) else {
            terminalTabs.append(tab)
            return
        }
        let insertion = from < target ? targetAfter + 1 : targetAfter
        terminalTabs.insert(tab, at: min(insertion, terminalTabs.count))
        saveTerminalLayout()
    }

    func beginTerminalRename(_ id: String) {
        guard let tab = terminalTabs.first(where: { $0.id == id }) else { return }
        renameTerminalId = id
        renameDraft = tab.title
    }

    func renameTerminalTab(_ id: String, title: String) {
        let trimmed = title.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, let index = terminalTabs.firstIndex(where: { $0.id == id }) else { return }
        terminalTabs[index].title = trimmed
        saveTerminalLayout()
    }

    func commitTerminalRename() {
        guard let id = renameTerminalId else { return }
        renameTerminalTab(id, title: renameDraft)
        renameTerminalId = nil
        renameDraft = ""
    }

    func cancelTerminalRename() {
        renameTerminalId = nil
        renameDraft = ""
    }

    func pollTerminalOnce() async {
        await pollTerminalTabsOnce()
    }

    func pollTerminalTabsOnce() async {
        for id in terminalTabs.map({ $0.id }) {
            guard let startIndex = terminalTabs.firstIndex(where: { $0.id == id }) else { continue }
            let since = terminalTabs[startIndex].cursor
            let styledSince = terminalTabs[startIndex].styledCursor
            do {
                let snapshot = try await client.terminalSnapshot(id, since: since, styledSince: styledSince)
                guard let index = terminalTabs.firstIndex(where: { $0.id == id }) else { continue }
                if let output = snapshot.output, !output.isEmpty {
                    terminalTabs[index].output += output
                    if terminalTabs[index].output.count > 200_000 {
                        terminalTabs[index].output = String(terminalTabs[index].output.suffix(200_000))
                    }
                }
                terminalTabs[index].cursor = snapshot.cursor ?? terminalTabs[index].cursor
                if let styled = snapshot.styled, !styled.isEmpty {
                    terminalTabs[index].styled += styled
                    if terminalTabs[index].styled.count > 200_000 {
                        terminalTabs[index].styled = String(terminalTabs[index].styled.suffix(200_000))
                    }
                }
                terminalTabs[index].styledCursor = snapshot.styled_cursor ?? terminalTabs[index].styledCursor
                terminalTabs[index].alive = snapshot.alive ?? false
                terminalTabs[index].shell = snapshot.shell ?? terminalTabs[index].shell
                terminalTabs[index].cwd = snapshot.cwd ?? terminalTabs[index].cwd
                if activeTerminalId == id { terminalError = nil }
            } catch {
                if let index = terminalTabs.firstIndex(where: { $0.id == id }) {
                    terminalTabs[index].alive = false
                }
                if activeTerminalId == id { terminalError = error.localizedDescription }
            }
        }
    }

    func pollTerminalLoop() async {
        while !Task.isCancelled && !terminalTabs.isEmpty {
            await pollTerminalTabsOnce()
            try? await Task.sleep(nanoseconds: 100_000_000)
        }
    }

    func sendTerminalInput() async {
        guard let id = activeTerminalId else { return }
        await sendTerminalInput(tabId: id)
    }

    func sendTerminalInput(tabId: String) async {
        guard let index = terminalTabs.firstIndex(where: { $0.id == tabId }),
              terminalTabs[index].alive else { return }
        let text = terminalTabs[index].input
        guard !text.isEmpty else { return }
        do {
            try await client.terminalInput(tabId, text: text + "\n")
            if let current = terminalTabs.firstIndex(where: { $0.id == tabId }) {
                terminalTabs[current].input = ""
            }
            await pollTerminalTabsOnce()
        } catch { terminalError = error.localizedDescription }
    }

    /// Sends raw keystrokes directly from the terminal surface (no bottom input box).
    /// Writes are chained per tab so fast typing reaches the PTY in order.
    func sendTerminalKeys(_ text: String, tabId: String) {
        guard let index = terminalTabs.firstIndex(where: { $0.id == tabId }),
              terminalTabs[index].alive, !text.isEmpty else { return }
        let previous = terminalWriteTasks[tabId]
        let client = self.client
        terminalWriteTasks[tabId] = Task { [weak self] in
            _ = await previous?.value
            do {
                try await client.terminalInput(tabId, text: text)
                await self?.pollTerminalTabsOnce()
            } catch {
                self?.terminalError = error.localizedDescription
            }
        }
    }

    func resizeTerminal(tabId: String, cols: Int, rows: Int) async {
        guard terminalTabs.contains(where: { $0.id == tabId && $0.alive }) else { return }
        try? await client.resizeTerminal(tabId, cols: cols, rows: rows)
    }

    func interruptTerminal() async {
        guard let index = activeTerminalIndex, terminalTabs[index].alive else { return }
        let id = terminalTabs[index].id
        do {
            try await client.terminalInput(id, text: "\u{3}")
            await pollTerminalTabsOnce()
        } catch { terminalError = error.localizedDescription }
    }

    func clearTerminalOutput() {
        if let index = activeTerminalIndex { terminalTabs[index].output = "" }
    }

    func restartTerminal() async {
        guard let id = activeTerminalId, let index = terminalTabs.firstIndex(where: { $0.id == id }) else {
            await startTerminal()
            return
        }
        let title = terminalTabs[index].title
        terminalWriteTasks[id]?.cancel()
        terminalWriteTasks[id] = nil
        _ = try? await client.closeTerminal(id)
        do {
            let snapshot = try await client.createTerminal()
            terminalTabs[index] = TerminalTab(id: snapshot.id, title: title,
                                              output: snapshot.output ?? "", cursor: snapshot.cursor ?? 0,
                                              alive: snapshot.alive ?? true, shell: snapshot.shell,
                                              cwd: snapshot.cwd, styled: snapshot.styled ?? "",
                                              styledCursor: snapshot.styled_cursor ?? 0)
            if splitTerminalId == id { splitTerminalId = snapshot.id }
            activeTerminalId = snapshot.id
            terminalError = nil
            saveTerminalLayout()
        } catch { terminalError = error.localizedDescription }
    }

    func closeTerminal() async {
        guard let id = activeTerminalId else { return }
        await closeTerminalTab(id)
    }

    func closeTerminalTab(_ id: String) async {
        terminalWriteTasks[id]?.cancel()
        terminalWriteTasks[id] = nil
        _ = try? await client.closeTerminal(id)
        guard let index = terminalTabs.firstIndex(where: { $0.id == id }) else { return }
        let wasActive = activeTerminalId == id
        let wasSplit = splitTerminalId == id
        terminalTabs.remove(at: index)
        if wasSplit { splitTerminalId = nil }
        if wasActive {
            if terminalTabs.isEmpty {
                activeTerminalId = nil
            } else {
                let candidates = terminalTabs.enumerated().filter { $0.element.id != splitTerminalId }
                if !candidates.isEmpty {
                    activeTerminalId = candidates[min(index, candidates.count - 1)].element.id
                } else {
                    activeTerminalId = terminalTabs.first?.id
                }
            }
        }
        if renameTerminalId == id { cancelTerminalRename() }
        if terminalTabs.count < 2 {
            terminalSplit = false
            splitTerminalId = nil
        } else if terminalSplit {
            if splitTerminalId == nil || splitTerminalId == activeTerminalId {
                splitTerminalId = terminalTabs.first(where: { $0.id != activeTerminalId })?.id
            }
            if splitTerminalId == nil { terminalSplit = false }
        }
        terminalError = nil
        if terminalTabs.isEmpty { clearTerminalLayoutIfEmpty() }
        saveTerminalLayout()
    }

    func clearTerminalLayoutIfEmpty() {
        if terminalTabs.isEmpty {
            activeTerminalId = nil
            terminalSplit = false
            splitTerminalId = nil
            saveTerminalLayout()
        }
    }

    // MARK: terminal layout persistence

    func saveTerminalLayout() {
        let entries = terminalTabs.map { TerminalLayoutEntry(title: $0.title, cwd: $0.cwd) }
        let activeIndex = activeTerminalId.flatMap { active in terminalTabs.firstIndex(where: { $0.id == active }) } ?? 0
        let splitIndex = splitTerminalId.flatMap { split in terminalTabs.firstIndex(where: { $0.id == split }) }
        let layout = TerminalLayoutState(entries: entries, activeIndex: activeIndex,
                                         splitIndex: splitIndex, split: terminalSplit && splitIndex != nil)
        if let data = try? JSONEncoder().encode(layout) {
            UserDefaults.standard.set(data, forKey: terminalLayoutKey)
        }
    }

    func restoreTerminalLayoutIfNeeded() async {
        guard !didRestoreTerminalLayout else { return }
        didRestoreTerminalLayout = true
        guard terminalTabs.isEmpty,
              let data = UserDefaults.standard.data(forKey: terminalLayoutKey),
              let layout = try? JSONDecoder().decode(TerminalLayoutState.self, from: data),
              !layout.entries.isEmpty else { return }
        var restored: [TerminalTab] = []
        for entry in layout.entries.prefix(16) {
            var snap = try? await client.createTerminal(cwd: entry.cwd)
            if snap == nil, entry.cwd != nil {
                snap = try? await client.createTerminal(cwd: nil)
            }
            guard let snapshot = snap else { continue }
            terminalSequence += 1
            restored.append(TerminalTab(id: snapshot.id, title: entry.title,
                                        output: snapshot.output ?? "", cursor: snapshot.cursor ?? 0,
                                        alive: snapshot.alive ?? true, shell: snapshot.shell,
                                        cwd: snapshot.cwd, styled: snapshot.styled ?? "",
                                        styledCursor: snapshot.styled_cursor ?? 0))
        }
        guard !restored.isEmpty else { return }
        terminalTabs = restored
        let activeIndex = max(0, min(layout.activeIndex, restored.count - 1))
        activeTerminalId = restored[activeIndex].id
        if layout.split, let splitIndex = layout.splitIndex,
           splitIndex >= 0, splitIndex < restored.count, splitIndex != activeIndex {
            terminalSplit = true
            splitTerminalId = restored[splitIndex].id
        } else {
            terminalSplit = false
            splitTerminalId = nil
        }
        saveTerminalLayout()
    }

    private func parsedToolCalls(_ data: [String: JSONValue]) -> [ChatToolCall] {
        guard case .array(let items)? = data["tool_calls"] else { return [] }
        var calls: [ChatToolCall] = []
        for (offset, item) in items.enumerated() {
            guard case .object(let obj) = item else { continue }
            let id = obj["id"]?.stringValue ?? ""
            let name = obj["name"]?.stringValue ?? ""
            let arguments: String
            if let value = obj["arguments"] {
                arguments = value.stringValue ?? value.display
            } else {
                arguments = "{}"
            }
            calls.append(ChatToolCall(id: id.isEmpty ? "call-\(offset)-\(UUID().uuidString.prefix(6))" : id,
                                      name: name, arguments: arguments, result: nil, isError: nil))
        }
        return calls
    }

    private func applyToolResult(_ data: [String: JSONValue], to messages: inout [ChatMessage]) {
        let callId = data["tool_call_id"]?.stringValue ?? ""
        guard !callId.isEmpty else { return }
        let content = data["content"]?.stringValue ?? ""
        let isError = data["is_error"]?.boolValue ?? false
        let display = content.count > 4000 ? String(content.prefix(4000)) + "\n…[truncated]" : content
        for mi in messages.indices.reversed() {
            if let ti = messages[mi].toolCalls.firstIndex(where: { $0.id == callId }) {
                messages[mi].toolCalls[ti].result = display
                messages[mi].toolCalls[ti].isError = isError
                return
            }
        }
    }

    private func applyStreamEvent(_ event: EventRow, liveText: inout String,
                                  liveReasoning: inout String, streamIndex: inout Int?) {
        let data = event.data ?? [:]
        switch event.type {
        case "assistant_delta":
            let delta = data["text"]?.stringValue ?? ""
            guard !delta.isEmpty else { return }
            liveText += delta
            let reasoning = liveReasoning.isEmpty ? nil : liveReasoning
            if let idx = streamIndex, idx < messages.count {
                messages[idx].text = liveText
                messages[idx].reasoning = reasoning
                messages[idx].streaming = true
            } else {
                messages.append(ChatMessage(role: "assistant", text: liveText, reasoning: reasoning,
                                            streaming: true))
                streamIndex = messages.count - 1
            }
        case "reasoning_delta":
            let delta = data["text"]?.stringValue ?? ""
            guard !delta.isEmpty else { return }
            liveReasoning += delta
            if let idx = streamIndex, idx < messages.count {
                messages[idx].reasoning = liveReasoning
                messages[idx].streaming = true
            } else {
                messages.append(ChatMessage(role: "assistant", text: liveText,
                                            reasoning: liveReasoning, streaming: true))
                streamIndex = messages.count - 1
            }
        case "assistant_message":
            let text = data["text"]?.stringValue ?? ""
            let calls = parsedToolCalls(data)
            if text.isEmpty && calls.isEmpty {
                liveText = ""
                liveReasoning = ""
                return
            }
            let reasoning = liveReasoning.isEmpty ? nil : liveReasoning
            if let idx = streamIndex, idx < messages.count {
                messages[idx].text = text
                messages[idx].reasoning = reasoning
                messages[idx].toolCalls = calls
                messages[idx].streaming = false
            } else {
                messages.append(ChatMessage(role: "assistant", text: text, reasoning: reasoning,
                                            toolCalls: calls))
            }
            liveText = ""
            liveReasoning = ""
            streamIndex = nil
        case "tool_result":
            applyToolResult(data, to: &messages)
        case "error":
            let message = data["message"]?.stringValue ?? data["error"]?.stringValue ?? "未知错误"
            messages.append(ChatMessage(role: "system", text: "错误：\(message)"))
        case "turn_aborted":
            let reason = data["reason"]?.stringValue ?? "interrupt"
            messages.append(ChatMessage(role: "system", text: "已中止：\(reason)"))
        default:
            break
        }
    }

    func compactCurrentSession() async {
        guard let sid = currentSessionId, !chatBusy else { return }
        chatBusy = true
        do {
            let result = try await client.compactSession(sid)
            let before = result.tokens_before ?? 0
            let after = result.tokens_after ?? 0
            messages.append(ChatMessage(role: "system",
                                        text: "上下文已压缩：\(before) → \(after) tokens"))
            flash("已压缩当前会话上下文")
            await refreshAll()
        } catch { fail(error) }
        chatBusy = false
    }

    func openSession(_ id: String) async {
        currentSessionId = id
        do {
            let detail = try await client.sessionDetail(id)
            if let value = detail.session.model, !value.isEmpty { chatModel = value }
            if let value = detail.session.provider, !value.isEmpty { chatProvider = normalizeProvider(value) }
            chatReasoningEffort = detail.session.reasoning_effort ?? ""
            var loaded: [ChatMessage] = []
            for event in detail.events {
                let data = event.data ?? [:]
                switch event.type {
                case "user_message":
                    loaded.append(ChatMessage(role: "user", text: data["text"]?.stringValue ?? ""))
                case "assistant_message":
                    let value = data["text"]?.stringValue ?? ""
                    let calls = parsedToolCalls(data)
                    if !value.isEmpty || !calls.isEmpty {
                        loaded.append(ChatMessage(role: "assistant", text: value, toolCalls: calls))
                    }
                case "tool_result":
                    applyToolResult(data, to: &loaded)
                case "compaction":
                    loaded.append(ChatMessage(role: "system", text: "[compacted]"))
                default:
                    break
                }
            }
            messages = loaded
            let wasUnread = sessions.first(where: { $0.id == id })?.unread == true
                || archivedSessions.first(where: { $0.id == id })?.unread == true
                || detail.session.unread == true
            if wasUnread {
                try? await client.setSessionUnread(id, unread: false)
                if let idx = sessions.firstIndex(where: { $0.id == id }) { sessions[idx].unread = false }
                if let idx = archivedSessions.firstIndex(where: { $0.id == id }) {
                    archivedSessions[idx].unread = false
                }
            }
        } catch { fail(error) }
        selected = .chat
    }

    // MARK: sessions

    func createNewSession() async {
        do {
            let row = try await client.createSession(title: nil)
            await refreshAll()
            await openSession(row.id)
        } catch { fail(error) }
    }

    func forkCurrentSession(_ id: String) async {
        do {
            let row = try await client.forkSession(id)
            await refreshAll()
            await openSession(row.id)
        } catch { fail(error) }
    }

    func pinSession(_ id: String, pinned: Bool) async {
        do { try await client.pinSession(id, pinned: pinned); await refreshAll() } catch { fail(error) }
    }

    func archiveSession(_ id: String, archived: Bool) async {
        do { try await client.archiveSession(id, archived: archived); await refreshAll() } catch { fail(error) }
    }

    func renameSession(_ id: String, title: String) async {
        do { try await client.renameSession(id, title: title); await refreshAll() } catch { fail(error) }
    }

    func deleteSession(_ id: String) async {
        do {
            try await client.deleteSession(id)
            if currentSessionId == id { newChat() }
            await refreshAll()
        } catch { fail(error) }
    }

    func setSessionUnread(_ id: String, unread: Bool) async {
        do {
            try await client.setSessionUnread(id, unread: unread)
            await refreshAll()
            flash(unread ? "已标记为未读" : "已标记为已读")
        } catch { fail(error) }
    }

    func setSessionColor(_ id: String, color: String?) async {
        do {
            try await client.setSessionColor(id, color: color)
            await refreshAll()
        } catch { fail(error) }
    }

    func moveSessionWorkspace(_ id: String, workspaceId: String?) async {
        do {
            try await client.moveSessionWorkspace(id, workspaceId: workspaceId)
            await refreshAll()
            let name = workspaces.first(where: { $0.id == workspaceId })?.name ?? "当前目录"
            flash("已移动到工作区：\(name)")
        } catch { fail(error) }
    }

    func forkSession(_ id: String) async {
        do {
            let row = try await client.forkSession(id)
            await refreshAll()
            await openSession(row.id)
            flash("已分支会话")
        } catch { fail(error) }
    }

    func copySessionId(_ id: String) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(id, forType: .string)
        flash("已复制会话 ID")
    }

    func exportSession(_ id: String) async {
        do {
            let payload = try await client.exportSession(id)
            let panel = NSSavePanel()
            panel.nameFieldStringValue = payload.filename
            panel.canCreateDirectories = true
            if panel.runModal() == .OK, let url = panel.url {
                try payload.markdown.write(to: url, atomically: true, encoding: .utf8)
                flash("已导出会话")
            }
        } catch { fail(error) }
    }

    func openSessionInTerminal(_ id: String) async {
        let row = sessions.first(where: { $0.id == id })
            ?? archivedSessions.first(where: { $0.id == id })
        let cwd = row?.cwd ?? overview?.cwd ?? FileManager.default.currentDirectoryPath
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/open")
        process.arguments = ["-a", "Terminal", cwd]
        do {
            try process.run()
            flash("已在终端中打开")
        } catch { fail(error) }
    }

    func runSearch() async {
        let q = sessionQuery.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !q.isEmpty else { searchHits = []; return }
        do { searchHits = try await client.searchSessions(q) } catch { fail(error) }
    }

    // MARK: workspace panel

    func selectWorkspaceTab(_ tab: String) {
        workspacePanelTab = tab
        switch tab {
        case "files": Task { await loadWorkspaceFiles(path: workspaceFilesPath) }
        case "changes": Task { await loadWorkspaceChanges() }
        case "terminal": if terminalId == nil { Task { await startTerminal() } }
        default: break
        }
    }

    func toggleRightPanelFullScreen() {
        rightPanelFullScreen.toggle()
        appearance.rightPanelWidth = rightPanelFullScreen
            ? Double(AppearanceStore.maxRightPanelWidth)
            : Double(AppearanceStore.defaultRightPanelWidth)
    }

    func openSideChat() async {
        do {
            let target: SessionRow
            if let sid = currentSessionId {
                target = try await client.createSideSession(sid)
            } else {
                target = try await client.createSession(title: "侧栏对话")
            }
            sideSessionId = target.id
            sideMessages = []
            sideInput = ""
            workspacePanelTab = "side"
            flash("已打开侧栏对话")
        } catch { fail(error) }
    }

    func openSessionInRightPanel(_ id: String) async {
        sideSessionId = id
        workspacePanelTab = "side"
        do {
            let detail = try await client.sessionDetail(id)
            var loaded: [ChatMessage] = []
            for event in detail.events {
                if event.type == "user_message" || event.type == "assistant_message" {
                    let text = event.data?["text"]?.stringValue ?? event.data?["content"]?.stringValue ?? ""
                    if !text.isEmpty {
                        loaded.append(ChatMessage(role: event.type == "user_message" ? "user" : "assistant",
                                                  text: text))
                    }
                }
            }
            sideMessages = loaded
        } catch { fail(error) }
    }

    func sendSideMessage() async {
        let text = sideInput.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty, !sideBusy, let sid = sideSessionId else { return }
        sideInput = ""
        sideBusy = true
        sideMessages.append(ChatMessage(role: "user", text: text))
        do {
            let reply = try await client.chatInSession(sid, text: text, mode: "chat")
            sideMessages.append(ChatMessage(role: "assistant", text: reply.reply ?? ""))
        } catch {
            sideMessages.append(ChatMessage(role: "system", text: error.localizedDescription))
        }
        sideBusy = false
    }

    func loadTrajectory() async {
        guard let sid = currentSessionId else {
            trajectory = nil
            compactionSummaries = []
            return
        }
        do {
            trajectory = try await client.sessionTrajectory(sid)
            compactionSummaries = (try await client.sessionCompaction(sid)).summaries
        } catch { fail(error) }
    }

    func loadWorkspaceFiles(path: String = "") async {
        do {
            let res = try await client.workspaceFiles(path: path)
            workspaceFiles = res
            workspaceFilesPath = res.path ?? ""
            workspaceFile = nil
            workspacePanelError = nil
        } catch { workspacePanelError = error.localizedDescription }
    }

    func loadWorkspaceFile(_ path: String) async {
        workspaceFileLoading = true
        defer { workspaceFileLoading = false }
        do {
            workspaceFile = try await client.workspaceFile(path: path)
            workspacePanelError = nil
        } catch { workspacePanelError = error.localizedDescription }
    }

    func loadWorkspaceChanges() async {
        do {
            let res = try await client.workspaceChanges()
            workspaceChanges = res
            workspacePanelError = nil
            if let current = workspaceDiffPath.isEmpty ? res.files.first?.path : workspaceDiffPath,
               res.files.contains(where: { $0.path == current }) {
                await loadWorkspaceDiff(current)
            } else {
                workspaceDiff = nil
                workspaceDiffPath = ""
            }
        } catch { workspacePanelError = error.localizedDescription }
    }

    func loadWorkspaceDiff(_ path: String) async {
        workspaceDiffPath = path
        do {
            workspaceDiff = try await client.workspaceDiff(path: path)
            workspacePanelError = nil
        } catch { workspacePanelError = error.localizedDescription }
    }

    func refreshWorkspacePanel() async {
        switch workspacePanelTab {
        case "files": await loadWorkspaceFiles(path: workspaceFilesPath)
        case "changes": await loadWorkspaceChanges()
        default: break
        }
    }

    func addDroppedURLs(_ urls: [URL]) {
        for url in urls {
            var isDir: ObjCBool = false
            FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir)
            let kind: String
            if isDir.boolValue {
                kind = "folder"
            } else {
                let ext = url.pathExtension.lowercased()
                kind = ["png", "jpg", "jpeg", "gif", "webp", "heic", "bmp", "svg"].contains(ext) ? "image" : "file"
            }
            if chatAttachments.contains(where: { $0.value == url.path }) { continue }
            chatAttachments.append(ComposerAttachment(kind: kind, label: url.lastPathComponent, value: url.path))
        }
    }
}

// MARK: - App entry + smoke mode

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
        DispatchQueue.main.async {
            if let window = NSApp.windows.first {
                window.titleVisibility = .hidden
                window.titlebarAppearsTransparent = true
                window.title = ""
                window.makeKeyAndOrderFront(nil)
            }
            self.captureSnapshotIfRequested()
        }
    }

    func captureSnapshotIfRequested() {
        guard let path = ProcessInfo.processInfo.environment["FISH_SNAPSHOT_PATH"], !path.isEmpty else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 3.5) {
            if let window = NSApp.windows.first, let view = window.contentView {
                view.layoutSubtreeIfNeeded()
                let bounds = view.bounds
                if bounds.width > 0, bounds.height > 0,
                   let rep = view.bitmapImageRepForCachingDisplay(in: bounds) {
                    view.cacheDisplay(in: bounds, to: rep)
                    if let data = rep.representation(using: .png, properties: [:]) {
                        try? data.write(to: URL(fileURLWithPath: path))
                    }
                }
            }
            DispatchQueue.main.async { NSApp.terminate(nil) }
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }
}

struct FishHarnessApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate
    @StateObject private var model = AppModel()
    @StateObject private var appearance = AppearanceStore.shared

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(model)
                .environmentObject(appearance)
                .frame(minWidth: 1200, minHeight: 620)
                .task { await model.boot() }
        }
        .windowResizability(.contentMinSize)
        .commands {
            CommandGroup(replacing: .newItem) {
                Button("新建对话") { model.newChat() }
                    .keyboardShortcut("n", modifiers: .command)
            }
            CommandMenu("前往") {
                Button("对话") { model.select(.chat) }.keyboardShortcut("1", modifiers: .command)
                Button("概览") { model.select(.overview) }.keyboardShortcut("2", modifiers: .command)
                Button("会话") { model.select(.sessions) }.keyboardShortcut("3", modifiers: .command)
                Button("智能体") { model.select(.agents) }.keyboardShortcut("4", modifiers: .command)
                Button("工作区") { model.select(.workspaces) }.keyboardShortcut("5", modifiers: .command)
                Button("定时任务") { model.select(.cron) }.keyboardShortcut("6", modifiers: .command)
                Button("技能") { model.select(.skills) }.keyboardShortcut("7", modifiers: .command)
                Button("插件") { model.select(.plugins) }.keyboardShortcut("8", modifiers: .command)
                Button("MCP") { model.select(.mcp) }.keyboardShortcut("9", modifiers: .command)
            }
            CommandGroup(replacing: .appSettings) {
                Button("设置…") { model.select(.settings) }
                    .keyboardShortcut(",", modifiers: .command)
            }
            CommandMenu("应用") {
                Button("命令面板…") { model.showCommandPalette = true }
                    .keyboardShortcut(KeyEquivalent(Character(appearance.commandPaletteKey)), modifiers: .command)
                Divider()
                Button("刷新") { Task { await model.refreshAll() } }
                    .keyboardShortcut("r", modifiers: .command)
                Button("新建会话") { Task { await model.createNewSession() } }
                    .keyboardShortcut("t", modifiers: .command)
                Divider()
                Button("打开数据目录") {
                    NSWorkspace.shared.open(URL(fileURLWithPath: model.overview?.home ?? NSHomeDirectory()))
                }
                Button("打开文档") {
                    let docs = NSHomeDirectory() + "/fish_harness/docs/HERMES_STUDY.md"
                    if FileManager.default.fileExists(atPath: docs) {
                        NSWorkspace.shared.open(URL(fileURLWithPath: docs))
                    }
                }
            }
        }
    }
}

enum SmokeRunner {
    static func run() -> Int32 {
        let env = ProcessInfo.processInfo.environment
        let home = env["FISH_HARNESS_HOME"] ?? (NSHomeDirectory() + "/.fish_harness")
        try? FileManager.default.createDirectory(atPath: home, withIntermediateDirectories: true)
        let cwd = env["FISH_DESKTOP_CWD"] ?? NSHomeDirectory()
        let resources = Bundle.main.resourcePath ?? FileManager.default.currentDirectoryPath
        var python = "/usr/bin/python3"
        for candidate in ["/opt/homebrew/bin/python3.11", "/opt/homebrew/opt/python@3.11/bin/python3.11",
                          "/usr/local/bin/python3.11", "/opt/homebrew/bin/python3"] {
            if FileManager.default.isExecutableFile(atPath: candidate) { python = candidate; break }
        }
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: python)
        proc.arguments = ["-m", "fish_harness.desktop_backend", "--home", home, "--cwd", cwd,
                          "--port", "0", "--provider", "echo"]
        var penv = env
        let smokeToken = env["FISH_CONSOLE_TOKEN"] ?? UUID().uuidString.replacingOccurrences(of: "-", with: "")
        penv["FISH_CONSOLE_TOKEN"] = smokeToken
        let src = resources + "/fish_harness/src"
        if FileManager.default.fileExists(atPath: src) { penv["PYTHONPATH"] = src }
        penv["PYTHONDONTWRITEBYTECODE"] = "1"
        proc.environment = penv
        let pipe = Pipe()
        proc.standardOutput = pipe
        proc.standardError = FileHandle.nullDevice
        do { try proc.run() } catch {
            print("SMOKE_FAIL launch: \(error)")
            return 1
        }
        defer { if proc.isRunning { proc.terminate() } }

        let handle = pipe.fileHandleForReading
        var buffer = Data()
        var port: Int?
        let deadline = Date().addingTimeInterval(30)
        while Date() < deadline && port == nil {
            let chunk = handle.availableData
            if chunk.isEmpty { break }
            buffer.append(chunk)
            if let text = String(data: buffer, encoding: .utf8) {
                for line in text.split(separator: "\n") where line.hasPrefix("FISH_CONSOLE_PORT=") {
                    port = Int(line.replacingOccurrences(of: "FISH_CONSOLE_PORT=", with: "")
                        .trimmingCharacters(in: .whitespaces))
                }
            }
        }
        guard let readyPort = port else {
            print("SMOKE_FAIL backend did not start")
            return 1
        }
        let base = "http://127.0.0.1:\(readyPort)/api/v1"
        guard let overviewData = syncRequest(url: base + "/overview", method: "GET", body: nil, token: smokeToken),
              let overview = try? JSONSerialization.jsonObject(with: overviewData) as? [String: Any]
        else {
            print("SMOKE_FAIL overview")
            return 1
        }
        let chatBody = try? JSONSerialization.data(withJSONObject: ["text": "smoke"], options: [])
        guard let chatData = syncRequest(url: base + "/chat", method: "POST", body: chatBody, token: smokeToken),
              let chat = try? JSONSerialization.jsonObject(with: chatData) as? [String: Any]
        else {
            print("SMOKE_FAIL chat")
            return 1
        }
        let result: [String: Any] = [
            "ok": true,
            "version": overview["version"] ?? "",
            "provider": overview["provider"] ?? "",
            "home": overview["home"] ?? "",
            "chat": chat["reply"] ?? "",
            "session_id": chat["session_id"] ?? "",
        ]
        if let data = try? JSONSerialization.data(withJSONObject: result, options: [.sortedKeys]),
           let text = String(data: data, encoding: .utf8) {
            print("SMOKE_OK " + text)
        } else {
            print("SMOKE_OK")
        }
        return 0
    }

    private static func syncRequest(url: String, method: String, body: Data?, token: String = "") -> Data? {
        guard let target = URL(string: url) else { return nil }
        var request = URLRequest(url: target)
        request.httpMethod = method
        if !token.isEmpty { request.setValue(token, forHTTPHeaderField: "X-Fish-Token") }
        if let body = body {
            request.httpBody = body
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let semaphore = DispatchSemaphore(value: 0)
        var output: Data?
        let task = URLSession.shared.dataTask(with: request) { data, response, error in
            if let error = error {
                FileHandle.standardError.write(Data("smoke request error: \(error)\n".utf8))
            }
            if let http = response as? HTTPURLResponse, !(200..<300).contains(http.statusCode) {
                output = nil
            } else {
                output = data
            }
            semaphore.signal()
        }
        task.resume()
        _ = semaphore.wait(timeout: .now() + 60)
        return output
    }
}

@main
enum Launcher {
    static func main() {
        if CommandLine.arguments.contains("--smoke") {
            exit(SmokeRunner.run())
        }
        FishHarnessApp.main()
    }
}
