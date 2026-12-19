import SwiftUI
import AppKit

// MARK: - Shared UI helpers

struct ErrorBanner: View {
    let message: String
    let dismiss: () -> Void

    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.yellow)
            Text(message).font(FishFont.body).lineLimit(3)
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

    @ViewBuilder
    private var titleBlock: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title).font(FishFont.display).bold()
            if !subtitle.isEmpty {
                Text(subtitle).font(FishFont.ui).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    var body: some View {
        ViewThatFits(in: .horizontal) {
            HStack(alignment: .top, spacing: 12) {
                titleBlock
                Spacer(minLength: 12)
                trailing()
            }
            VStack(alignment: .leading, spacing: 10) {
                titleBlock
                ScrollView(.horizontal, showsIndicators: false) {
                    trailing().fixedSize(horizontal: true, vertical: false)
                }
            }
        }
        .padding(.horizontal, 18)
        .padding(.vertical, 12)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct StatCard: View {
    let title: String
    let value: String
    let icon: String

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack { Image(systemName: icon).foregroundStyle(.tint); Text(title).font(FishFont.ui).foregroundStyle(.secondary) }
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
            .font(FishFont.meta)
            .padding(.horizontal, 6).padding(.vertical, 2)
            .background(color.opacity(0.18), in: Capsule())
            .foregroundStyle(color)
    }
}

struct KeyValueRow: View {
    let key: String
    let value: String

    var body: some View {
        HStack(alignment: .top, spacing: 8) {
            Text(key).foregroundStyle(.secondary).frame(width: 150, alignment: .leading)
            ScrollView(.horizontal, showsIndicators: false) {
                Text(value)
                    .textSelection(.enabled)
                    .fixedSize(horizontal: true, vertical: false)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            Spacer(minLength: 0)
        }
        .font(FishFont.body)
    }
}

// MARK: - Responsive layout helpers

/// Two-axis scroll container that fills the viewport when content is small and
/// scrolls both horizontally and vertically when content overflows (window resize
/// or larger font scale). Content is proposed at least the viewport size.
struct AdaptiveScrollView<Content: View>: View {
    private let content: Content

    init(@ViewBuilder content: () -> Content) {
        self.content = content()
    }

    var body: some View {
        GeometryReader { geo in
            ScrollView([.horizontal, .vertical]) {
                content
                    .frame(minWidth: geo.size.width, alignment: .topLeading)
            }
        }
    }
}

private struct FishHideScrollIndicatorsKey: EnvironmentKey {
    static let defaultValue = false
}

extension EnvironmentValues {
    var fishHideScrollIndicators: Bool {
        get { self[FishHideScrollIndicatorsKey.self] }
        set { self[FishHideScrollIndicatorsKey.self] = newValue }
    }
}

/// Toolbar row that stays as-is when it fits and becomes horizontally scrollable
/// when the window is narrow or the font scale grows.
struct ResponsiveBar<Content: View>: View {
    private let content: Content
    @Environment(\.fishHideScrollIndicators) private var hideScrollIndicators

    init(@ViewBuilder content: () -> Content) {
        self.content = content()
    }

    var body: some View {
        if hideScrollIndicators {
            ViewThatFits(in: .horizontal) {
                content
                ScrollView(.horizontal, showsIndicators: false) {
                    content.fixedSize(horizontal: true, vertical: false)
                }
            }
        } else {
            ViewThatFits(in: .horizontal) {
                content
                ScrollView(.horizontal, showsIndicators: true) {
                    content.fixedSize(horizontal: true, vertical: false)
                }
            }
        }
    }
}

// ContentView, SidebarView and ChatView live in ShellViews.swift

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
            AdaptiveScrollView {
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
    var showReasoning: Bool = false

    var body: some View {
        HStack {
            if message.role == "user" { Spacer(minLength: 80) }
            VStack(alignment: .leading, spacing: 7) {
                if showReasoning, let reasoning = message.reasoning, !reasoning.isEmpty {
                    VStack(alignment: .leading, spacing: 3) {
                        Text("思考过程").font(FishFont.meta).fontWeight(.semibold).foregroundStyle(.secondary)
                        Text(reasoning)
                            .font(FishFont.meta)
                            .foregroundStyle(.secondary)
                            .textSelection(.enabled)
                    }
                    .padding(7)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 7).fill(Color.secondary.opacity(0.08)))
                }
                if !message.text.isEmpty {
                    Text(message.text)
                        .font(FishFont.body)
                        .textSelection(.enabled)
                }
                if !message.toolCalls.isEmpty {
                    VStack(alignment: .leading, spacing: 5) {
                        ForEach(message.toolCalls) { call in
                            ToolCallCard(call: call)
                        }
                    }
                }
                if message.streaming {
                    Text("正在生成…").font(FishFont.meta).foregroundStyle(.secondary)
                }
            }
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
// ChatView lives in ShellViews.swift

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
                                            .font(FishFont.meta).foregroundStyle(.secondary)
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
                                    if session.pinned == true { Image(systemName: "pin.fill").font(FishFont.meta).foregroundStyle(.orange) }
                                    Text(session.title ?? "未命名").lineLimit(1)
                                    Spacer()
                                    if let count = session.message_count { Text("\(count)").font(FishFont.meta).foregroundStyle(.secondary) }
                                }
                                HStack {
                                    if let agent = session.agent, !agent.isEmpty { Badge(text: agent) }
                                    Text(session.updated_at?.prefix(19) ?? "")
                                        .font(FishFont.meta).foregroundStyle(.secondary)
                                }
                            }
                            .tag(session.id)
                        }
                    }
                }
                .frame(minWidth: 280, idealWidth: 320)

                VStack(alignment: .leading, spacing: 10) {
                    if let sid = selectedId {
                        ResponsiveBar {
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
                        }
                        if let detail = detail {
                            Text("会话 \(detail.session.id)").font(FishFont.section)
                            Text("\(detail.events.count) 个事件 · 来源 \(detail.session.source ?? "—") · 工作目录 \(detail.session.cwd ?? "—")")
                                .font(FishFont.ui).foregroundStyle(.secondary)
                            AdaptiveScrollView {
                                LazyVStack(alignment: .leading, spacing: 6) {
                                    ForEach(detail.events) { event in
                                        HStack(alignment: .top) {
                                            Text("#\(event.seq)").font(FishFont.meta).foregroundStyle(.secondary).frame(width: 32, alignment: .leading)
                                            Text(event.type).font(FishFont.metaBold).frame(width: 140, alignment: .leading)
                                            Text(eventPreview(event)).font(FishFont.ui).lineLimit(3).textSelection(.enabled)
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

private let agentsSearchFrom = 9

final class AgentsViewState: ObservableObject {
    @Published var search: String = ""
    @Published var collapsedSections: Set<String> = []
    @Published var showCreateSheet = false
    @Published var editAgent: AgentSpec?
    @Published var showSectionDialog = false
    @Published var sectionDialogMode = "create"
    @Published var sectionDialogName = ""
    @Published var editingSectionId: String?
    @Published var sectionAttachAgent: String?
}

private struct AgentBlock: Identifiable {
    let id: String?
    let name: String
    let rows: [AgentSpec]
    var key: String { id ?? "unassigned" }
}

struct AgentsView: View {
    @EnvironmentObject var model: AppModel
    @StateObject private var state = AgentsViewState()

    private var needle: String {
        state.search.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
    }

    private var visibleAgents: [AgentSpec] {
        let value = needle
        if value.isEmpty { return model.agents }
        return model.agents.filter { agent in
            agent.label.lowercased().contains(value)
                || agent.name.lowercased().contains(value)
                || (agent.description ?? "").lowercased().contains(value)
        }
    }

    private var searching: Bool { !needle.isEmpty }

    private var blocks: [AgentBlock] {
        let known = Set(model.agentSections.map { $0.id })
        var out: [AgentBlock] = []
        for section in model.agentSections {
            let rows = visibleAgents.filter { $0.section_id == section.id }
            if !rows.isEmpty || !searching {
                out.append(AgentBlock(id: section.id, name: section.name, rows: rows))
            }
        }
        let unassigned = visibleAgents.filter { agent in
            guard let sid = agent.section_id, !sid.isEmpty else { return true }
            return !known.contains(sid)
        }
        if !unassigned.isEmpty {
            out.append(AgentBlock(id: nil, name: "未分类", rows: unassigned))
        }
        return out
    }

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("智能体", subtitle: "此设备和已连接机器上的所有智能体。打开一个即可查看和修改其设置。") {
                HStack(spacing: 8) {
                    Button("添加分区") { openCreateSection() }
                        .accessibilityLabel("添加分区")
                        .help("添加分区")
                    Button("从文件导入智能体…") { Task { await importAgent() } }
                        .accessibilityLabel("从文件导入智能体…")
                        .help("从文件导入智能体…")
                    Button("创建智能体") { state.showCreateSheet = true }
                        .buttonStyle(.borderedProminent)
                        .accessibilityLabel("创建智能体")
                        .help("创建智能体")
                }
            }
            Divider()
            AdaptiveScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    if model.agents.count >= agentsSearchFrom {
                        searchField
                    }
                    if model.agents.isEmpty {
                        emptyState
                    } else {
                        yourAgentsSection
                        allAgentsSection
                    }
                }
                .padding(22)
                .frame(maxWidth: 1180, alignment: .leading)
            }
        }
        .sheet(isPresented: $state.showCreateSheet) {
            AgentEditorSheet(mode: .create, initial: nil, onClose: { state.showCreateSheet = false })
                .environmentObject(model)
        }
        .sheet(item: $state.editAgent) { agent in
            AgentEditorSheet(mode: .edit(agent.name), initial: agent, onClose: { state.editAgent = nil })
                .environmentObject(model)
        }
        .sheet(isPresented: $state.showSectionDialog) {
            SectionEditorSheet(mode: state.sectionDialogMode,
                               sectionId: state.editingSectionId,
                               initialName: state.sectionDialogName,
                               attachAgent: state.sectionAttachAgent,
                               onClose: { state.showSectionDialog = false })
                .environmentObject(model)
        }
    }

    private var searchField: some View {
        HStack(spacing: 6) {
            Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
            TextField("搜索智能体", text: $state.search)
                .textFieldStyle(.plain).font(FishFont.ui)
            if !state.search.isEmpty {
                Button {
                    state.search = ""
                } label: {
                    Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary)
                }
                .buttonStyle(.plain)
                .accessibilityLabel("清除搜索")
            }
        }
        .padding(8)
        .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.10)))
        .frame(maxWidth: 420)
    }

    private var emptyState: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("你的智能体").font(FishFont.section)
            VStack(alignment: .leading, spacing: 8) {
                Text("还没有智能体").font(FishFont.ui).fontWeight(.medium)
                Text("创建你的第一个智能体。").font(FishFont.ui).foregroundStyle(.secondary)
                Button("创建智能体") { state.showCreateSheet = true }
                    .buttonStyle(.borderedProminent)
                    .accessibilityLabel("创建智能体")
                    .help("创建智能体")
            }
            .padding(16)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
        }
    }

    private var yourAgentsSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                Text("你的智能体").font(FishFont.section)
                Badge(text: "\(visibleAgents.count)")
                Spacer()
            }
            if visibleAgents.isEmpty {
                Text("没有找到匹配的智能体")
                    .font(FishFont.ui).foregroundStyle(.secondary)
            } else if model.agentSections.isEmpty {
                grid(visibleAgents)
            } else {
                ForEach(blocks) { block in
                    blockView(block)
                }
            }
        }
    }

    private func blockView(_ block: AgentBlock) -> some View {
        let folded = state.collapsedSections.contains(block.key) && !searching
        return VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                Button {
                    guard !searching else { return }
                    if state.collapsedSections.contains(block.key) {
                        state.collapsedSections.remove(block.key)
                    } else {
                        state.collapsedSections.insert(block.key)
                    }
                } label: {
                    HStack(spacing: 6) {
                        Image(systemName: folded ? "chevron.right" : "chevron.down")
                            .font(FishFont.meta).foregroundStyle(.secondary)
                        Text(block.name).font(FishFont.section)
                        Badge(text: "\(block.rows.count)")
                    }
                }
                .buttonStyle(.plain)
                .disabled(searching)
                .accessibilityLabel("\(folded ? "展开" : "折叠"): \(block.name)")
                if let sid = block.id {
                    Menu {
                        Button("重命名…") { openRenameSection(sid, name: block.name) }
                        Button("上移") { Task { await moveSection(sid, delta: -1) } }
                            .disabled(model.agentSections.first?.id == sid)
                        Button("下移") { Task { await moveSection(sid, delta: 1) } }
                            .disabled(model.agentSections.last?.id == sid)
                        Divider()
                        Button("删除", role: .destructive) { Task { await deleteSection(sid, name: block.name) } }
                    } label: {
                        Image(systemName: "ellipsis").font(FishFont.meta).foregroundStyle(.secondary)
                    }
                    .menuStyle(.borderlessButton)
                    .fixedSize()
                    .help("\(block.name) 分区选项")
                    .accessibilityLabel("\(block.name) 分区选项")
                }
                Spacer()
            }
            .contentShape(Rectangle())
            .onTapGesture(count: 2) {
                if let sid = block.id { openRenameSection(sid, name: block.name) }
            }
            .help("\(block.name) · 将机器人拖放到此处 · 双击重命名")
            if !folded && !block.rows.isEmpty {
                grid(block.rows)
            }
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .contain)
        .accessibilityLabel(block.name)
    }

    private func grid(_ agents: [AgentSpec]) -> some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 300), spacing: 12)], spacing: 12) {
            ForEach(agents) { agent in
                agentCard(agent)
            }
        }
    }

    private func agentCard(_ agent: AgentSpec) -> some View {
        let isActive = model.activeAgentName == agent.name
        let subtitle = isActive ? "默认 · 此设备" : "此设备"
        return HStack(spacing: 8) {
            Button {
                state.editAgent = agent
            } label: {
                HStack(spacing: 10) {
                    AgentAvatarOrb(label: agent.label, colorToken: agent.avatar_color ?? AgentPalette.autoToken(for: agent.name), size: 50)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(agent.label).font(FishFont.ui).fontWeight(.medium).lineLimit(1)
                        Text(subtitle).font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                    }
                    Spacer(minLength: 4)
                    Image(systemName: "chevron.right").font(FishFont.meta).foregroundStyle(.tertiary)
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("\(agent.label) · 此设备")
            .help("\(agent.label) · 此设备")
            Menu {
                agentMenuItems(agent)
            } label: {
                Image(systemName: "ellipsis").font(FishFont.meta).foregroundStyle(.secondary)
            }
            .menuStyle(.borderlessButton)
            .fixedSize()
            .help("\(agent.label) 智能体菜单")
            .accessibilityLabel("智能体菜单")
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(.quaternary))
    }

    @ViewBuilder private func agentMenuItems(_ agent: AgentSpec) -> some View {
        Button("编辑…") { state.editAgent = agent }
        Button("设为当前") { Task { await setActive(agent.name) } }
        Divider()
        Menu("移动到分区") {
            ForEach(model.agentSections) { section in
                Button(section.name) { Task { await moveAgent(agent, sectionId: section.id) } }
            }
            if !model.agentSections.isEmpty { Divider() }
            Button("新建分区…") { openCreateSection(attach: agent.name) }
            if agent.section_id != nil {
                Divider()
                Button("移出分区") { Task { await moveAgent(agent, sectionId: nil) } }
            }
        }
        Divider()
        Button("删除", role: .destructive) { Task { await removeAgent(agent.name) } }
    }

    private var allAgentsSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("所有智能体").font(FishFont.section)
            HStack(spacing: 10) {
                Image(systemName: "cpu").foregroundStyle(Color.accentColor)
                VStack(alignment: .leading, spacing: 2) {
                    Text("AI 账户与密钥").font(FishFont.ui).fontWeight(.medium)
                    Text("由所有智能体共享，在设置中统一管理。").font(FishFont.meta).foregroundStyle(.secondary)
                }
                Spacer()
                Button("在设置中打开") { model.select(.models) }.font(FishFont.meta)
                    .accessibilityLabel("在设置中打开")
                    .help("在设置中打开")
            }
            .padding(14)
            .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
            .overlay(RoundedRectangle(cornerRadius: 10).stroke(.quaternary))
        }
    }

    // MARK: agent actions

    private func openCreateSection(attach: String? = nil) {
        state.sectionDialogMode = "create"
        state.sectionDialogName = ""
        state.editingSectionId = nil
        state.sectionAttachAgent = attach
        state.showSectionDialog = true
    }

    private func openRenameSection(_ id: String, name: String) {
        state.sectionDialogMode = "rename"
        state.sectionDialogName = name
        state.editingSectionId = id
        state.sectionAttachAgent = nil
        state.showSectionDialog = true
    }

    private func moveSection(_ id: String, delta: Int) async {
        do {
            _ = try await model.client.moveAgentSection(id, delta: delta)
            await model.refreshAll()
        } catch { model.fail(error) }
    }

    private func deleteSection(_ id: String, name: String) async {
        do {
            let result = try await model.client.deleteAgentSection(id)
            state.collapsedSections.remove(id)
            await model.refreshAll()
            if result.moved > 0 {
                model.flash("已删除“\(name)” — \(result.moved) 个智能体已移至未分类")
            } else {
                model.flash("已删除“\(name)”")
            }
        } catch { model.fail(error) }
    }

    private func moveAgent(_ agent: AgentSpec, sectionId: String?) async {
        do {
            _ = try await model.client.moveAgentToSection(agent.name, sectionId: sectionId)
            await model.refreshAll()
            if let sectionId = sectionId,
               let section = model.agentSections.first(where: { $0.id == sectionId }) {
                model.flash("已将 \(agent.label) 移动到“\(section.name)”")
            } else {
                model.flash("已将 \(agent.label) 移出分区")
            }
        } catch { model.fail(error) }
    }

    private func setActive(_ name: String) async {
        do {
            try await model.client.useAgent(name)
            await model.refreshAll()
            model.flash("当前智能体：\(name)")
        } catch { model.fail(error) }
    }

    private func removeAgent(_ name: String) async {
        do {
            try await model.client.deleteAgent(name)
            if state.editAgent?.name == name { state.editAgent = nil }
            await model.refreshAll()
            model.flash("已删除智能体 \(name)")
        } catch { model.fail(error) }
    }

    private func importAgent() async {
        let panel = NSOpenPanel()
        panel.title = "从文件导入智能体"
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        panel.allowsMultipleSelection = false
        guard panel.runModal() == .OK, let url = panel.url else { return }
        do {
            let content = try String(contentsOf: url, encoding: .utf8)
            var raw = url.deletingPathExtension().lastPathComponent.lowercased()
            let allowed = Set("abcdefghijklmnopqrstuvwxyz0123456789-_")
            raw = String(raw.map { allowed.contains($0) ? $0 : "-" })
            if raw.isEmpty { raw = "imported-agent" }
            let body: [String: Any] = [
                "name": raw, "description": "从文件导入：\(url.lastPathComponent)", "persona": content,
            ]
            let created = try await model.client.createAgent(body)
            await model.refreshAll()
            model.flash("已导入智能体 \(created.name)")
        } catch { model.fail(error) }
    }
}
