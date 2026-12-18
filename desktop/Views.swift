import SwiftUI
import AppKit

// MARK: - Shared UI helpers

struct ErrorBanner: View {
    let message: String
    let dismiss: () -> Void

    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.yellow)
            Text(message).font(.callout).lineLimit(3)
            Spacer()
            Button("关闭", action: dismiss).buttonStyle(.borderless)
        }
        .padding(10)
        .background(.red.opacity(0.15), in: RoundedRectangle(cornerRadius: 8))
        .overlay(RoundedRectangle(cornerRadius: 8).stroke(.red.opacity(0.4)))
        .padding(.horizontal, 16)
        .padding(.top, 8)
    }
}

struct PageHeader<Trailing: View>: View {
    let title: String
    let subtitle: String
    @ViewBuilder let trailing: () -> Trailing

    init(_ title: String, subtitle: String = "", @ViewBuilder trailing: @escaping () -> Trailing = { EmptyView() }) {
        self.title = title
        self.subtitle = subtitle
        self.trailing = trailing
    }

    var body: some View {
        HStack(alignment: .firstTextBaseline) {
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.title2).bold()
                if !subtitle.isEmpty { Text(subtitle).font(.caption).foregroundStyle(.secondary) }
            }
            Spacer()
            trailing()
        }
        .padding(.horizontal, 18)
        .padding(.vertical, 12)
    }
}

struct StatCard: View {
    let title: String
    let value: String
    let icon: String

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack { Image(systemName: icon).foregroundStyle(.tint); Text(title).font(.caption).foregroundStyle(.secondary) }
            Text(value).font(.system(size: 26, weight: .semibold, design: .rounded))
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(14)
        .background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 10))
    }
}

struct Badge: View {
    let text: String
    var color: Color = .accentColor

    var body: some View {
        Text(text)
            .font(.caption2)
            .padding(.horizontal, 6).padding(.vertical, 2)
            .background(color.opacity(0.18), in: Capsule())
            .foregroundStyle(color)
    }
}

struct KeyValueRow: View {
    let key: String
    let value: String

    var body: some View {
        HStack(alignment: .top) {
            Text(key).foregroundStyle(.secondary).frame(width: 150, alignment: .leading)
            Text(value).textSelection(.enabled)
            Spacer()
        }
        .font(.callout)
    }
}

// MARK: - Content + sidebar

struct ContentView: View {
    @EnvironmentObject var model: AppModel

    var body: some View {
        NavigationSplitView {
            SidebarView()
        } detail: {
            ZStack(alignment: .top) {
                detailView
                if model.booting {
                    ProgressView("正在启动 fish_harness 后端…")
                        .padding(18)
                        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12))
                        .padding(.top, 40)
                }
            }
        }
        .overlay(alignment: .top) {
            if let error = model.errorMessage {
                ErrorBanner(message: error) { model.errorMessage = nil }
            }
        }
        .alert("fish_harness", isPresented: Binding(get: { model.toast != nil }, set: { if !$0 { model.toast = nil } })) {
            Button("确定") { model.toast = nil }
        } message: {
            Text(model.toast ?? "")
        }
    }

    @ViewBuilder
    private var detailView: some View {
        switch model.selected {
        case .chat: ChatView()
        case .overview: OverviewView()
        case .sessions: SessionsView()
        case .agents: AgentsView()
        case .workspaces: WorkspacesView()
        case .cron: CronView()
        case .skills: SkillsView()
        case .plugins: PluginsView()
        case .mcp: MCPView()
        case .models: ModelsView()
        case .profiles: ProfilesView()
        case .gateway: GatewayView()
        case .config: ConfigView()
        }
    }
}

struct SidebarView: View {
    @EnvironmentObject var model: AppModel

    private func count(for section: AppSection) -> Int? {
        guard let ov = model.overview else { return nil }
        switch section {
        case .sessions: return ov.sessions
        case .agents: return ov.agents
        case .workspaces: return ov.workspaces
        case .cron: return ov.cron_jobs
        case .skills: return ov.skills
        case .plugins: return ov.plugins
        case .mcp: return ov.mcp_servers
        case .gateway: return ov.gateway_routes
        default: return nil
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            ScrollView {
                VStack(alignment: .leading, spacing: 2) {
                    ForEach(AppSection.allCases) { section in
                        Button {
                            model.select(section)
                        } label: {
                            HStack(spacing: 8) {
                                Image(systemName: section.icon)
                                    .frame(width: 18)
                                Text(section.title)
                                Spacer()
                                if let value = count(for: section) {
                                    Text("\(value)")
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                }
                            }
                            .padding(.horizontal, 10)
                            .padding(.vertical, 6)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .background(
                                RoundedRectangle(cornerRadius: 6)
                                    .fill(model.selected == section ? Color.accentColor.opacity(0.28) : Color.clear)
                            )
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .help(section.title)
                    }
                }
                .padding(.horizontal, 6)
                .padding(.top, 8)
            }
            Divider()
            HStack(spacing: 8) {
                Circle()
                    .fill(model.backendPort != nil ? Color.green : (model.backendError != nil ? Color.red : Color.orange))
                    .frame(width: 8, height: 8)
                if let port = model.backendPort {
                    Text(verbatim: "后端 :\(port)").font(.caption).foregroundStyle(.secondary)
                } else if model.backendError != nil {
                    Text("后端启动失败").font(.caption).foregroundStyle(.red)
                } else {
                    Text("启动中…").font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Button {
                    Task { await model.refreshAll() }
                } label: { Image(systemName: "arrow.clockwise") }
                    .buttonStyle(.borderless)
                    .help("刷新")
            }
            .padding(10)
        }
        .navigationSplitViewColumnWidth(min: 190, ideal: 210, max: 260)
    }
}

// MARK: - Overview

struct OverviewView: View {
    @EnvironmentObject var model: AppModel

    private let columns = [GridItem(.adaptive(minimum: 150), spacing: 12)]

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            PageHeader("概览", subtitle: "fish_harness 桌面端 · 原生 macOS 客户端") {
                Button("刷新") { Task { await model.refreshAll() } }
            }
            Divider()
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    LazyVGrid(columns: columns, spacing: 12) {
                        StatCard(title: "会话", value: "\(model.overview?.sessions ?? 0)", icon: "clock.arrow.circlepath")
                        StatCard(title: "智能体", value: "\(model.overview?.agents ?? 0)", icon: "person.2")
                        StatCard(title: "工作区", value: "\(model.overview?.workspaces ?? 0)", icon: "folder")
                        StatCard(title: "定时任务", value: "\(model.overview?.cron_jobs ?? 0)", icon: "calendar.badge.clock")
                        StatCard(title: "技能", value: "\(model.overview?.skills ?? 0)", icon: "book")
                        StatCard(title: "插件", value: "\(model.overview?.plugins ?? 0)", icon: "puzzlepiece")
                        StatCard(title: "MCP 服务", value: "\(model.overview?.mcp_servers ?? 0)", icon: "cable.connector")
                        StatCard(title: "网关路由", value: "\(model.overview?.gateway_routes ?? 0)", icon: "antenna.radiowaves.left.and.right")
                    }
                    GroupBox("运行信息") {
                        VStack(alignment: .leading, spacing: 8) {
                            KeyValueRow(key: "版本", value: model.overview?.version ?? "—")
                            KeyValueRow(key: "模型", value: model.overview?.model ?? "—")
                            KeyValueRow(key: "提供商", value: model.overview?.provider ?? "—")
                            KeyValueRow(key: "配置档案", value: model.overview?.profile ?? "—")
                            KeyValueRow(key: "数据目录", value: model.overview?.home ?? "—")
                            KeyValueRow(key: "工作目录", value: model.overview?.cwd ?? "—")
                        }
                        .padding(6)
                        .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    GroupBox("运行环境") {
                        VStack(alignment: .leading, spacing: 8) {
                            KeyValueRow(key: "Python 版本", value: model.doctor?.python ?? "—")
                            KeyValueRow(key: "平台", value: model.doctor?.platform ?? "—")
                            KeyValueRow(key: "系统沙箱", value: (model.doctor?.sandbox ?? false) ? "Seatbelt 可用" : "不可用")
                            KeyValueRow(key: "权限模式", value: model.doctor?.permission_mode ?? "—")
                            KeyValueRow(key: "审批策略", value: model.doctor?.approval_policy ?? "—")
                        }
                        .padding(6)
                        .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    HStack {
                        Button("打开数据目录") {
                            NSWorkspace.shared.open(URL(fileURLWithPath: model.overview?.home ?? NSHomeDirectory()))
                        }
                        Button("新建对话") {
                            model.newChat()
                            model.selected = .chat
                        }
                    }
                }
                .padding(18)
            }
        }
    }
}

// MARK: - Chat

struct MessageBubble: View {
    let message: ChatMessage

    var body: some View {
        HStack {
            if message.role == "user" { Spacer(minLength: 80) }
            Text(message.text)
                .textSelection(.enabled)
                .padding(10)
                .background(background, in: RoundedRectangle(cornerRadius: 10))
                .foregroundStyle(foreground)
            if message.role != "user" { Spacer(minLength: 80) }
        }
    }

    private var background: Color {
        switch message.role {
        case "user": return Color.accentColor.opacity(0.22)
        case "system": return Color.red.opacity(0.15)
        default: return Color.gray.opacity(0.15)
        }
    }

    private var foreground: Color {
        message.role == "system" ? .red : .primary
    }
}

final class ChatViewState: ObservableObject {
    @Published var sessionList: [SessionRow] = []
}
struct ChatView: View {
@StateObject private var state = ChatViewState()
    private var sessionList: [SessionRow] {
        get { state.sessionList }
        nonmutating set { state.sessionList = newValue }
    }
    @EnvironmentObject var model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("对话",
                       subtitle: model.currentSessionId.map { "会话 \($0)" } ?? "新对话") {
                HStack(spacing: 10) {
                    Menu {
                        Button("新建对话") { model.newChat() }
                        Divider()
                        ForEach(model.sessions) { session in
                            Button(session.title ?? session.id) { Task { await model.openSession(session.id) } }
                        }
                    } label: {
                        Label("会话", systemImage: "list.bullet")
                    }
                    Menu {
                        ForEach(model.chatProviderNames, id: \.self) { provider in
                            Menu(provider) {
                                if model.chatModelOptions(for: provider).isEmpty {
                                    Button("暂无已配置模型") {}.disabled(true)
                                } else {
                                    ForEach(model.chatModelOptions(for: provider)) { option in
                                        Button((model.normalizeProvider(model.chatProvider) == provider && model.chatModel == option.id ? "✓ " : "") + option.id + " · ctx \(option.context ?? 0)") {
                                            Task { await model.setChatModel(option.id, provider: provider) }
                                        }
                                    }
                                }
                            }
                        }
                        Divider()
                        Button("重置为全局默认") {
                            Task {
                                await model.setChatModel(model.modelsInfo?.model ?? "",
                                                         provider: model.normalizeProvider(model.modelsInfo?.provider))
                            }
                        }
                    } label: {
                        Label("模型：\(model.chatModel.isEmpty ? "默认" : model.chatModel)", systemImage: "cpu")
                    }
                    Menu {
                        Button((model.chatReasoningEffort.isEmpty ? "✓ " : "") + "默认（跟随提供商）") {
                            Task { await model.setChatReasoningEffort("") }
                        }
                        Divider()
                        ForEach([("none", "关闭"), ("minimal", "最低"), ("low", "低"), ("medium", "中"), ("high", "高"), ("xhigh", "最高")], id: \.0) { item in
                            Button((model.chatReasoningEffort == item.0 ? "✓ " : "") + item.1) {
                                Task { await model.setChatReasoningEffort(item.0) }
                            }
                        }
                    } label: {
                        Label("推理强度：\(model.reasoningDisplayLabel(model.chatReasoningEffort))", systemImage: "brain")
                    }
                    Menu {
                        Button("默认（不覆盖）") { model.chatAgent = "" }
                        ForEach(model.agents) { agent in
                            Button(agent.name) { model.chatAgent = agent.name }
                        }
                    } label: {
                        Label(model.chatAgent.isEmpty ? "智能体：默认" : "智能体：\(model.chatAgent)", systemImage: "person")
                    }
                    Menu {
                        Button("当前目录") { model.chatWorkspace = "" }
                        ForEach(model.workspaces) { ws in
                            Button(ws.slug) { model.chatWorkspace = ws.slug }
                        }
                    } label: {
                        Label(model.chatWorkspace.isEmpty ? "工作区：当前目录" : "工作区：\(model.chatWorkspace)", systemImage: "folder")
                    }
                    if model.currentSessionId != nil {
                        Button {
                            Task { await model.compactCurrentSession() }
                        } label: {
                            Label("压缩", systemImage: "arrow.down.to.line")
                        }
                        .help("使用分阶段引擎压缩当前会话上下文")
                    }
                }
            }
            Divider()
            ScrollViewReader { proxy in
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 10) {
                        if model.messages.isEmpty {
                            VStack(spacing: 8) {
                                Image(systemName: "bubble.left.and.bubble.right").font(.system(size: 34)).foregroundStyle(.secondary)
                                Text("开始与你的 fish_harness 智能体对话。").foregroundStyle(.secondary)
                                if model.overview?.provider == "echo" {
                                    Text("当前提供商为 echo —— 请在「模型与提供商」中配置模型以获得真实回复。")
                                        .font(.caption).foregroundStyle(.secondary)
                                }
                            }
                            .frame(maxWidth: .infinity)
                            .padding(.top, 80)
                        }
                        ForEach(model.messages) { message in
                            MessageBubble(message: message).id(message.id)
                        }
                        if model.chatBusy {
                            HStack { ProgressView().controlSize(.small); Text("思考中…").foregroundStyle(.secondary) }
                        }
                    }
                    .padding(18)
                }
                .onChange(of: model.messages.count) { _ in
                    if let last = model.messages.last {
                        withAnimation { proxy.scrollTo(last.id, anchor: .bottom) }
                    }
                }
            }
            Divider()
            HStack(alignment: .bottom, spacing: 10) {
                TextField("输入消息…", text: $model.chatInput, axis: .vertical)
                    .lineLimit(1...6)
                    .textFieldStyle(.roundedBorder)
                    .onSubmit { Task { await model.sendChat() } }
                Button {
                    Task { await model.sendChat() }
                } label: {
                    if model.chatBusy {
                        ProgressView().controlSize(.small)
                    } else {
                        Label("发送", systemImage: "paperplane.fill")
                    }
                }
                .keyboardShortcut(.return, modifiers: .command)
                .disabled(model.chatBusy || model.chatInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            }
            .padding(14)
        }
    }
}

// MARK: - Sessions

final class SessionsViewState: ObservableObject {
    @Published var selectedId: String?
    @Published var detail: SessionDetail?
    @Published var renameText: String = ""
    @Published var showRename: Bool = false
}
struct SessionsView: View {
@StateObject private var state = SessionsViewState()
    private var selectedId: String? {
        get { state.selectedId }
        nonmutating set { state.selectedId = newValue }
    }
    private var detail: SessionDetail? {
        get { state.detail }
        nonmutating set { state.detail = newValue }
    }
    private var renameText: String {
        get { state.renameText }
        nonmutating set { state.renameText = newValue }
    }
    private var showRename: Bool {
        get { state.showRename }
        nonmutating set { state.showRename = newValue }
    }
    @EnvironmentObject var model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("会话", subtitle: "共 \(model.sessions.count) 个活跃会话") {
                HStack {
                    TextField("搜索消息…", text: $model.sessionQuery)
                        .textFieldStyle(.roundedBorder)
                        .frame(width: 220)
                        .onSubmit { Task { await model.runSearch() } }
                    Button("搜索") { Task { await model.runSearch() } }
                    Button("新建") { Task { await model.createNewSession() } }
                }
            }
            Divider()
            HSplitView {
                VStack(spacing: 0) {
                    if !model.searchHits.isEmpty {
                        List(selection: $state.selectedId) {
                            Section(header: Text("搜索结果")) {
                                ForEach(model.searchHits) { hit in
                                    VStack(alignment: .leading, spacing: 2) {
                                        Text(hit.snippet).lineLimit(2)
                                        Text("\(hit.session_id.prefix(18))… · \(hit.role ?? "")")
                                            .font(.caption2).foregroundStyle(.secondary)
                                    }
                                    .tag(hit.session_id)
                                }
                            }
                        }
                        .frame(height: 140)
                        Divider()
                    }
                    List(selection: $state.selectedId) {
                        ForEach(model.sessions) { session in
                            VStack(alignment: .leading, spacing: 3) {
                                HStack {
                                    if session.pinned == true { Image(systemName: "pin.fill").font(.caption2).foregroundStyle(.orange) }
                                    Text(session.title ?? "未命名").lineLimit(1)
                                    Spacer()
                                    if let count = session.message_count { Text("\(count)").font(.caption2).foregroundStyle(.secondary) }
                                }
                                HStack {
                                    if let agent = session.agent, !agent.isEmpty { Badge(text: agent) }
                                    Text(session.updated_at?.prefix(19) ?? "")
                                        .font(.caption2).foregroundStyle(.secondary)
                                }
                            }
                            .tag(session.id)
                        }
                    }
                }
                .frame(minWidth: 280, idealWidth: 320)

                VStack(alignment: .leading, spacing: 10) {
                    if let sid = selectedId {
                        HStack {
                            Button("在对话中打开") { Task { await model.openSession(sid) } }
                            Button("重命名") {
                                renameText = model.sessions.first(where: { $0.id == sid })?.title ?? ""
                                showRename = true
                            }
                            Button("置顶") { Task { await model.pinSession(sid, pinned: true) } }
                            Button("取消置顶") { Task { await model.pinSession(sid, pinned: false) } }
                            Button("归档") { Task { await model.archiveSession(sid, archived: true) } }
                            Button("创建分支副本") { Task { await model.forkCurrentSession(sid) } }
                            Button("删除", role: .destructive) { Task { await model.deleteSession(sid) } }
                        }
                        if let detail = detail {
                            Text("会话 \(detail.session.id)").font(.headline)
                            Text("\(detail.events.count) 个事件 · 来源 \(detail.session.source ?? "—") · 工作目录 \(detail.session.cwd ?? "—")")
                                .font(.caption).foregroundStyle(.secondary)
                            ScrollView {
                                LazyVStack(alignment: .leading, spacing: 6) {
                                    ForEach(detail.events) { event in
                                        HStack(alignment: .top) {
                                            Text("#\(event.seq)").font(.caption2).foregroundStyle(.secondary).frame(width: 32, alignment: .leading)
                                            Text(event.type).font(.caption.bold()).frame(width: 140, alignment: .leading)
                                            Text(eventPreview(event)).font(.caption).lineLimit(3).textSelection(.enabled)
                                        }
                                        Divider()
                                    }
                                }
                            }
                        } else {
                            Text("选择一个会话以查看事件日志。").foregroundStyle(.secondary)
                        }
                    } else {
                        Text("请在左侧选择一个会话。").foregroundStyle(.secondary)
                    }
                    Spacer()
                }
                .padding(16)
                .frame(minWidth: 360, maxWidth: .infinity, alignment: .leading)
            }
        }
        .onChange(of: selectedId) { id in
            guard let id = id else { return }
            Task {
                do { detail = try await model.client.sessionDetail(id) } catch { model.fail(error) }
            }
        }
        .onChange(of: model.sessions) { _ in
            if let id = selectedId, !model.sessions.contains(where: { $0.id == id }) {
                selectedId = nil
                detail = nil
            }
        }
        .alert("重命名会话", isPresented: $state.showRename) {
            TextField("标题", text: $state.renameText)
            Button("保存") {
                if let sid = selectedId { Task { await model.renameSession(sid, title: renameText) } }
            }
            Button("取消", role: .cancel) {}
        }
    }

    private func eventPreview(_ event: EventRow) -> String {
        guard let data = event.data else { return "" }
        if let text = data["text"]?.stringValue { return text }
        if let content = data["content"]?.stringValue { return content }
        return data.map { "\($0.key)=\($0.value.display)" }.sorted().joined(separator: " ")
    }
}

// MARK: - Agents

final class AgentsViewState: ObservableObject {
    @Published var selectedName: String?
    @Published var isNew: Bool = false
    @Published var name: String = ""
    @Published var description: String = ""
    @Published var persona: String = ""
    @Published var modelName: String = ""
    @Published var provider: String = ""
    @Published var permission: String = "workspace-write"
    @Published var workspace: String = ""
    @Published var toolsets: Set<String> = ["file", "shell", "skills", "memory", "agent"]
    @Published var disabledTools: String = ""
    @Published var selectedSkills: Set<String> = []
}
struct AgentsView: View {
@StateObject private var state = AgentsViewState()
    private var selectedName: String? {
        get { state.selectedName }
        nonmutating set { state.selectedName = newValue }
    }
    private var isNew: Bool {
        get { state.isNew }
        nonmutating set { state.isNew = newValue }
    }
    private var name: String {
        get { state.name }
        nonmutating set { state.name = newValue }
    }
    private var description: String {
        get { state.description }
        nonmutating set { state.description = newValue }
    }
    private var persona: String {
        get { state.persona }
        nonmutating set { state.persona = newValue }
    }
    private var modelName: String {
        get { state.modelName }
        nonmutating set { state.modelName = newValue }
    }
    private var provider: String {
        get { state.provider }
        nonmutating set { state.provider = newValue }
    }
    private var permission: String {
        get { state.permission }
        nonmutating set { state.permission = newValue }
    }
    private var workspace: String {
        get { state.workspace }
        nonmutating set { state.workspace = newValue }
    }
    private var toolsets: Set<String> {
        get { state.toolsets }
        nonmutating set { state.toolsets = newValue }
    }
    private var disabledTools: String {
        get { state.disabledTools }
        nonmutating set { state.disabledTools = newValue }
    }
    private var selectedSkills: Set<String> {
        get { state.selectedSkills }
        nonmutating set { state.selectedSkills = newValue }
    }
    @EnvironmentObject var model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("智能体", subtitle: "人设、模型、工具集、技能与工作区") {
                Button("新建") { startNew() }
            }
            Divider()
            HSplitView {
                List(selection: $state.selectedName) {
                    ForEach(model.agents) { agent in
                        VStack(alignment: .leading, spacing: 2) {
                            Text(agent.name).fontWeight(.medium)
                            Text(agent.description ?? "").font(.caption).foregroundStyle(.secondary).lineLimit(1)
                        }
                        .tag(agent.name)
                    }
                }
                .frame(minWidth: 200, idealWidth: 230)
                .onChange(of: selectedName) { value in
                    if let value = value { load(value) }
                }
                ScrollView {
                    VStack(alignment: .leading, spacing: 12) {
                        Text(isNew ? "新建智能体" : "编辑智能体").font(.headline)
                        TextField("名称（小写字母、数字、- _）", text: $state.name)
                            .textFieldStyle(.roundedBorder)
                            .disabled(!isNew)
                        TextField("描述", text: $state.description).textFieldStyle(.roundedBorder)
                        Text("人设（SOUL.md）").font(.caption).foregroundStyle(.secondary)
                        TextEditor(text: $state.persona)
                            .font(.body)
                            .frame(minHeight: 110)
                            .overlay(RoundedRectangle(cornerRadius: 6).stroke(.quaternary))
                        HStack {
                            TextField("模型", text: $state.modelName).textFieldStyle(.roundedBorder)
                            TextField("提供商（echo / custom:名称）", text: $state.provider).textFieldStyle(.roundedBorder)
                        }
                        HStack {
                            Picker("权限模式", selection: $state.permission) {
                                ForEach(ToolsetCatalog.permissions, id: \.self) { Text($0) }
                            }
                            Picker("工作区", selection: $state.workspace) {
                                Text("无").tag("")
                                ForEach(model.workspaces) { ws in Text(ws.slug).tag(ws.slug) }
                            }
                        }
                        GroupBox("工具集") {
                            VStack(alignment: .leading, spacing: 4) {
                                ForEach(ToolsetCatalog.toolsets, id: \.id) { item in
                                    Toggle(item.title, isOn: Binding(
                                        get: { toolsets.contains(item.id) },
                                        set: { on in if on { toolsets.insert(item.id) } else { toolsets.remove(item.id) } }))
                                }
                            }
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .padding(4)
                        }
                        TextField("禁用的工具（逗号分隔）", text: $state.disabledTools).textFieldStyle(.roundedBorder)
                        GroupBox("技能（不勾选表示全部）") {
                            if model.skills.isEmpty {
                                Text("尚未安装技能").foregroundStyle(.secondary)
                            } else {
                                LazyVGrid(columns: [GridItem(.adaptive(minimum: 170), spacing: 6)], alignment: .leading, spacing: 4) {
                                    ForEach(model.skills.filter { $0.source == nil || $0.source == "installed" }) { skill in
                                        Toggle(skill.name, isOn: Binding(
                                            get: { selectedSkills.contains(skill.name) },
                                            set: { on in if on { selectedSkills.insert(skill.name) } else { selectedSkills.remove(skill.name) } }))
                                    }
                                }
                            }
                        }
                        HStack {
                            Button(isNew ? "创建" : "保存") { Task { await save() } }
                                .buttonStyle(.borderedProminent)
                            if !isNew && !name.isEmpty {
                                Button("设为当前") { Task { await setActive() } }
                                Button("删除", role: .destructive) { Task { await remove() } }
                            }
                            Spacer()
                            if let active = model.overview?.agents, active > 0 { Text("") }
                        }
                    }
                    .padding(16)
                }
                .frame(minWidth: 420, maxWidth: .infinity, alignment: .leading)
            }
        }
    }

    private func startNew() {
        selectedName = nil
        isNew = true
        name = ""
        description = ""
        persona = ""
        modelName = model.overview?.model ?? "echo"
        provider = model.overview?.provider ?? "echo"
        permission = "workspace-write"
        workspace = ""
        toolsets = ["file", "shell", "skills", "memory", "agent"]
        disabledTools = ""
        selectedSkills = []
    }

    private func load(_ target: String) {
        guard let agent = model.agents.first(where: { $0.name == target }) else { return }
        isNew = false
        name = agent.name
        description = agent.description ?? ""
        persona = agent.persona ?? ""
        modelName = agent.model ?? ""
        provider = agent.provider ?? ""
        permission = agent.permission_mode ?? "workspace-write"
        workspace = agent.workspace ?? ""
        toolsets = Set(agent.toolsets ?? ["file", "shell", "skills", "memory", "agent"])
        disabledTools = (agent.disabled_tools ?? []).joined(separator: ", ")
        selectedSkills = Set(agent.skills ?? [])
        Task {
            do {
                let detail = try await model.client.agent(target)
                if let loadedPersona = detail.persona { persona = loadedPersona }
            } catch { model.fail(error) }
        }
    }

    private func save() async {
        let trimmed = name.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { model.flash("智能体名称不能为空"); return }
        var body: [String: Any] = [
            "description": description,
            "persona": persona,
            "model": modelName.isEmpty ? NSNull() : modelName,
            "provider": provider.isEmpty ? NSNull() : provider,
            "toolsets": Array(toolsets).sorted(),
            "disabled_tools": disabledTools.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty },
            "permission_mode": permission,
            "skills": selectedSkills.isEmpty ? NSNull() : Array(selectedSkills).sorted(),
            "workspace": workspace.isEmpty ? NSNull() : workspace,
        ]
        body = body.filter { !($0.value is NSNull) }
        do {
            if isNew {
                body["name"] = trimmed
                _ = try await model.client.createAgent(body)
            } else {
                _ = try await model.client.updateAgent(trimmed, body)
            }
            await model.refreshAll()
            isNew = false
            selectedName = trimmed
            model.flash("已保存智能体 \(trimmed)")
        } catch { model.fail(error) }
    }

    private func setActive() async {
        do { try await model.client.useAgent(name); model.flash("当前智能体：\(name)") } catch { model.fail(error) }
    }

    private func remove() async {
        do {
            try await model.client.deleteAgent(name)
            selectedName = nil
            await model.refreshAll()
            model.flash("已删除智能体 \(name)")
        } catch { model.fail(error) }
    }
}
