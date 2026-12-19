import SwiftUI
import AppKit

// MARK: - Hermes-style shell helpers

final class ShellSidebarState: ObservableObject {
    @Published var showSearch = false
    @Published var query = ""
}

final class SettingsHomeState: ObservableObject {
    @Published var query = ""
    @Published var showBanner = true
}

final class NarrowSidebarState: ObservableObject {
    @Published var show = false
}

private struct FishNarrowWindowKey: EnvironmentKey {
    static let defaultValue = false
}

extension EnvironmentValues {
    var fishNarrow: Bool {
        get { self[FishNarrowWindowKey.self] }
        set { self[FishNarrowWindowKey.self] = newValue }
    }
}

final class ChatShellState: ObservableObject {
    @Published var showModelPicker = false
    @Published var showRightPanel = true
    @Published var showLinkSheet = false
    @Published var linkInput = ""
    @Published var dropTargeted = false
    @Published var resizingRightPanel = false
    @Published var hoverRightHandle = false
    var rightPanelDragStart: CGFloat?
}

final class ModelPickerState: ObservableObject {
    @Published var query = ""
    @Published var providerFilter = ""
    @Published var customModel = ""
}


let primarySidebarSections: [AppSection] = [.chat, .agents, .connections, .market, .library, .cron, .inbox] + [.reviews]

func sidebarTitle(_ section: AppSection) -> String {
    switch section {
    case .connections: return "连接"
    case .market: return "技能与插件"
    case .library: return "资源库"
    case .cron: return "例行任务"
    case .inbox: return "收件箱"
    default: return section.title
    }
}

func sidebarIcon(_ section: AppSection) -> String {
    switch section {
    case .connections: return "link"
    case .market: return "storefront"
    case .library: return "photo.on.rectangle.angled"
    case .cron: return "clock"
    case .inbox: return "tray"
    default: return section.icon
    }
}

struct SidebarNavRow: View {
    let section: AppSection
    let active: Bool
    let count: Int?
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 9) {
                Image(systemName: sidebarIcon(section))
                    .font(FishFont.ui)
                    .frame(width: 18)
                Text(sidebarTitle(section))
                    .font(FishFont.ui)
                Spacer()
                if let count = count, count > 0 {
                    Text("\(count)")
                        .font(FishFont.meta)
                        .foregroundStyle(.secondary)
                }
            }
            .padding(.horizontal, 9)
            .padding(.vertical, 7)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(
                RoundedRectangle(cornerRadius: 7)
                    .fill(active ? Color.accentColor.opacity(0.16) : Color.clear)
            )
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .help(sidebarTitle(section))
        .accessibilityLabel(sidebarTitle(section))
    }
}

// MARK: - Workspace browser (DeepSeek Harness style)

final class WorkspaceBrowserState: ObservableObject {
    @Published var collapsed: Set<String> = []
    @Published var renameWorkspaceTarget: WorkspaceRow?
    @Published var renameWorkspaceName = ""
    @Published var deleteWorkspaceTarget: WorkspaceRow?
    @Published var renameSessionTarget: SessionRow?
    @Published var renameSessionTitle = ""
    @Published var deleteSessionTarget: SessionRow?
}

struct WorkspaceBrowserSection: View {
    @EnvironmentObject var model: AppModel
    @StateObject private var state = WorkspaceBrowserState()

    private func sorted(_ rows: [SessionRow]) -> [SessionRow] {
        rows.sorted { lhs, rhs in
            let lp = lhs.pinned ?? false
            let rp = rhs.pinned ?? false
            if lp != rp { return lp }
            return (lhs.updated_at ?? lhs.created_at ?? "") > (rhs.updated_at ?? rhs.created_at ?? "")
        }
    }

    private func sessions(for workspace: WorkspaceRow) -> [SessionRow] {
        sorted(model.sessions.filter { $0.workspace_id == workspace.id })
    }

    private var ungroupedSessions: [SessionRow] {
        let ids = Set(model.workspaces.map { $0.id })
        return sorted(model.sessions.filter { row in
            guard let wid = row.workspace_id, !wid.isEmpty else { return true }
            return !ids.contains(wid)
        })
    }

    private var activeWorkspaceId: String? {
        if let sid = model.currentSessionId,
           let row = model.sessions.first(where: { $0.id == sid }),
           let wid = row.workspace_id, !wid.isEmpty {
            return wid
        }
        if !model.chatWorkspace.isEmpty {
            return model.workspaces.first(where: { $0.slug == model.chatWorkspace || $0.id == model.chatWorkspace })?.id
        }
        return nil
    }

    private func sessionTitle(_ row: SessionRow) -> String {
        let trimmed = (row.title ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if !trimmed.isEmpty { return trimmed }
        return (model.currentSessionId == row.id && model.messages.isEmpty) ? "新会话" : "未命名会话"
    }

    private func isOpen(_ key: String) -> Bool { !state.collapsed.contains(key) }

    private func toggle(_ key: String) {
        if state.collapsed.contains(key) {
            state.collapsed.remove(key)
        } else {
            state.collapsed.insert(key)
        }
    }

    private func chooseWorkspaceDirectory() {
        let panel = NSOpenPanel()
        panel.title = "选择工作区目录"
        panel.prompt = "添加工作区"
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = false
        if panel.runModal() == .OK, let url = panel.url {
            let name = url.lastPathComponent.isEmpty ? url.path : url.lastPathComponent
            Task { await model.createWorkspace(name: name, path: url.path) }
        }
    }

    @ViewBuilder
    private func workspaceMenu(_ workspace: WorkspaceRow) -> some View {
        Button("新建对话") { Task { await model.createSession(in: workspace) } }
        Button("重命名工作区…") {
            state.renameWorkspaceName = workspace.name
            state.renameWorkspaceTarget = workspace
        }
        Button("在设置中管理") {
            model.chatWorkspace = workspace.slug
            model.selected = .workspaces
        }
        Divider()
        Button("删除工作区…", role: .destructive) { state.deleteWorkspaceTarget = workspace }
    }

    @ViewBuilder
    private func sessionMenuItems(_ session: SessionRow) -> some View {
        Button("重命名会话…") {
            state.renameSessionTitle = session.title ?? ""
            state.renameSessionTarget = session
        }
        Button("分叉会话") { Task { await model.forkSession(session.id) } }
        Button(session.unread == true ? "标为已读" : "标为未读") {
            Task { await model.setSessionUnread(session.id, unread: !(session.unread ?? false)) }
        }
        Button(session.pinned == true ? "取消置顶" : "置顶") {
            Task { await model.pinSession(session.id, pinned: !(session.pinned ?? false)) }
        }
        Button("复制会话 ID") {
            NSPasteboard.general.clearContents()
            NSPasteboard.general.setString(session.id, forType: .string)
            model.flash("已复制会话 ID")
        }
        Menu("移动到工作区") {
            Button("未分组") { Task { await model.moveSession(session.id, workspaceId: nil) } }
            ForEach(model.workspaces) { ws in
                Button(ws.name) { Task { await model.moveSession(session.id, workspaceId: ws.id) } }
            }
        }
        Divider()
        Button("归档会话") { Task { await model.archiveSession(session.id, archived: true) } }
        Button("删除会话…", role: .destructive) { state.deleteSessionTarget = session }
    }

    private func sessionRow(_ session: SessionRow, indent: CGFloat) -> some View {
        HStack(spacing: 2) {
            Button {
                Task { await model.openSession(session.id) }
            } label: {
                HStack(spacing: 6) {
                    if session.unread == true {
                        Circle().fill(Color.accentColor).frame(width: 6, height: 6)
                    }
                    Text(sessionTitle(session)).font(FishFont.ui).lineLimit(1)
                    if session.pinned == true {
                        Image(systemName: "pin.fill").font(FishFont.meta).foregroundStyle(.secondary)
                    }
                    Spacer(minLength: 2)
                }
                .padding(.leading, indent)
                .padding(.trailing, 4)
                .padding(.vertical, 4)
                .frame(maxWidth: .infinity, alignment: .leading)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(sessionTitle(session))
            Menu { sessionMenuItems(session) } label: {
                Image(systemName: "ellipsis").font(FishFont.meta)
            }
            .menuStyle(.borderlessButton)
            .fixedSize()
            .help("会话操作")
            .accessibilityLabel("会话操作")
        }
        .padding(.horizontal, 2)
        .background(
            RoundedRectangle(cornerRadius: 6)
                .fill(session.id == model.currentSessionId ? Color.accentColor.opacity(0.14) : Color.clear)
        )
        .contextMenu { sessionMenuItems(session) }
    }

    private func workspaceRow(_ workspace: WorkspaceRow) -> some View {
        let open = isOpen(workspace.id)
        let active = activeWorkspaceId == workspace.id
        let rows = sessions(for: workspace)
        return VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 2) {
                Button {
                    toggle(workspace.id)
                    model.chatWorkspace = workspace.slug
                } label: {
                    HStack(spacing: 6) {
                        Image(systemName: open ? "chevron.down" : "chevron.right")
                            .font(.system(size: 9, weight: .semibold))
                            .foregroundStyle(.secondary)
                            .frame(width: 12)
                        Image(systemName: open ? "folder.fill" : "folder")
                            .font(FishFont.ui)
                            .foregroundStyle(active ? Color.accentColor : Color.secondary)
                        Text(workspace.name).font(FishFont.ui)
                            .fontWeight(active ? .semibold : .regular).lineLimit(1)
                        Spacer(minLength: 2)
                        if !rows.isEmpty {
                            Text("\(rows.count)").font(FishFont.meta).foregroundStyle(.secondary)
                        }
                    }
                    .padding(.horizontal, 6)
                    .padding(.vertical, 5)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("工作区：\(workspace.name)")
                Button {
                    Task { await model.createSession(in: workspace) }
                } label: {
                    Image(systemName: "square.and.pencil").font(FishFont.meta)
                }
                .buttonStyle(.borderless)
                .help("在此工作区新建对话")
                .accessibilityLabel("新建对话")
                Menu { workspaceMenu(workspace) } label: {
                    Image(systemName: "ellipsis").font(FishFont.meta)
                }
                .menuStyle(.borderlessButton)
                .fixedSize()
                .help("工作区操作")
                .accessibilityLabel("工作区操作")
            }
            .padding(.horizontal, 2)
            .background(
                RoundedRectangle(cornerRadius: 6)
                    .fill(active ? Color.accentColor.opacity(0.12) : Color.clear)
            )
            if open {
                ForEach(rows) { row in sessionRow(row, indent: 18) }
                if rows.isEmpty {
                    Text("暂无会话").font(FishFont.meta).foregroundStyle(.tertiary)
                        .padding(.leading, 30).padding(.vertical, 3)
                }
            }
        }
        .contextMenu { workspaceMenu(workspace) }
    }

    private var ungroupedGroup: some View {
        let rows = ungroupedSessions
        let open = isOpen("__ungrouped__")
        return VStack(alignment: .leading, spacing: 0) {
            Button { toggle("__ungrouped__") } label: {
                HStack(spacing: 6) {
                    Image(systemName: open ? "chevron.down" : "chevron.right")
                        .font(.system(size: 9, weight: .semibold)).foregroundStyle(.secondary).frame(width: 12)
                    Image(systemName: "tray").font(FishFont.ui).foregroundStyle(.secondary)
                    Text("未分组").font(FishFont.ui).lineLimit(1)
                    Spacer(minLength: 2)
                    Text("\(rows.count)").font(FishFont.meta).foregroundStyle(.secondary)
                }
                .padding(.horizontal, 6).padding(.vertical, 5)
                .frame(maxWidth: .infinity, alignment: .leading)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("未分组")
            if open { ForEach(rows) { row in sessionRow(row, indent: 18) } }
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack(spacing: 6) {
                Text("工作区").font(FishFont.meta).fontWeight(.semibold).foregroundStyle(.secondary)
                Spacer()
                Button { chooseWorkspaceDirectory() } label: {
                    Image(systemName: "plus").font(FishFont.meta)
                }
                .buttonStyle(.borderless)
                .help("添加工作区")
                .accessibilityLabel("添加工作区")
            }
            .padding(.horizontal, 8)
            .padding(.top, 4)
            .padding(.bottom, 2)

            if model.workspaces.isEmpty {
                Text("还没有工作区").font(FishFont.meta).foregroundStyle(.secondary)
                    .padding(.horizontal, 8).padding(.vertical, 2)
            }
            ForEach(model.workspaces) { workspace in workspaceRow(workspace) }
            if !ungroupedSessions.isEmpty { ungroupedGroup }
            Button { chooseWorkspaceDirectory() } label: {
                HStack(spacing: 6) {
                    Image(systemName: "folder.badge.plus").font(FishFont.meta)
                    Text("添加工作区…").font(FishFont.meta)
                    Spacer()
                }
                .foregroundStyle(.secondary)
                .padding(.horizontal, 8).padding(.vertical, 5)
                .frame(maxWidth: .infinity, alignment: .leading)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("添加工作区")
        }
        .alert("重命名工作区", isPresented: Binding(
            get: { state.renameWorkspaceTarget != nil },
            set: { if !$0 { state.renameWorkspaceTarget = nil } })) {
            TextField("工作区名称", text: $state.renameWorkspaceName)
            Button("取消", role: .cancel) { state.renameWorkspaceTarget = nil }
            Button("保存") {
                if let ws = state.renameWorkspaceTarget {
                    let name = state.renameWorkspaceName
                    state.renameWorkspaceTarget = nil
                    Task { await model.renameWorkspace(ws, name: name) }
                }
            }
        } message: {
            Text("修改侧栏中显示的工作区名称。")
        }
        .alert("删除工作区", isPresented: Binding(
            get: { state.deleteWorkspaceTarget != nil },
            set: { if !$0 { state.deleteWorkspaceTarget = nil } })) {
            Button("取消", role: .cancel) { state.deleteWorkspaceTarget = nil }
            Button("删除", role: .destructive) {
                if let ws = state.deleteWorkspaceTarget {
                    state.deleteWorkspaceTarget = nil
                    Task { await model.deleteWorkspace(ws) }
                }
            }
        } message: {
            Text("工作区会从列表移除，其会话将保留在“未分组”。")
        }
        .alert("重命名会话", isPresented: Binding(
            get: { state.renameSessionTarget != nil },
            set: { if !$0 { state.renameSessionTarget = nil } })) {
            TextField("无标题会话", text: $state.renameSessionTitle)
            Button("取消", role: .cancel) { state.renameSessionTarget = nil }
            Button("保存") {
                if let target = state.renameSessionTarget {
                    let title = state.renameSessionTitle
                    state.renameSessionTarget = nil
                    Task { await model.renameSession(target.id, title: title) }
                }
            }
        } message: {
            Text("留空则清除标题。")
        }
        .alert("删除会话", isPresented: Binding(
            get: { state.deleteSessionTarget != nil },
            set: { if !$0 { state.deleteSessionTarget = nil } })) {
            Button("取消", role: .cancel) { state.deleteSessionTarget = nil }
            Button("删除", role: .destructive) {
                if let target = state.deleteSessionTarget {
                    state.deleteSessionTarget = nil
                    Task { await model.deleteSession(target.id) }
                }
            }
        } message: {
            Text("这将永久删除该会话，且无法撤销。")
        }
    }
}

// MARK: - Content + sidebar

struct ContentView: View {
    @EnvironmentObject var model: AppModel
    @EnvironmentObject var appearance: AppearanceStore
    @StateObject private var narrowState = NarrowSidebarState()

    private var detailRoot: some View {
        ZStack(alignment: .top) {
            VStack(spacing: 0) {
                if !primarySidebarSections.contains(model.selected) && model.selected != .settings {
                    HStack {
                        Button {
                            model.selected = .settings
                        } label: {
                            Label("返回设置", systemImage: "chevron.left")
                                .font(FishFont.ui)
                        }
                        .buttonStyle(.plain)
                        .foregroundStyle(.secondary)
                        Spacer()
                    }
                    .padding(.horizontal, 14)
                    .padding(.vertical, 7)
                    Divider()
                }
                detailView
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                Divider()
                statusBar
            }
            if model.booting {
                ProgressView("正在启动 fish_harness 后端…")
                    .padding(18)
                    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12))
                    .padding(.top, 40)
            }
        }
    }

    var body: some View {
        GeometryReader { geo in
            let narrow = geo.size.width < 1024
            Group {
                if narrow {
                    ZStack(alignment: .topLeading) {
                        VStack(spacing: 0) {
                            // Reserve a dedicated narrow top bar so the collapse button
                            // never overlaps the chat title bar.
                            HStack(spacing: 0) {
                                if !narrowState.show {
                                    Button {
                                        withAnimation(.easeOut(duration: 0.15)) { narrowState.show = true }
                                    } label: {
                                        Image(systemName: "line.3.horizontal")
                                            .font(.system(size: 15, weight: .medium))
                                            .frame(width: 38, height: 34)
                                            .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 8))
                                    }
                                    .buttonStyle(.plain)
                                    .accessibilityLabel("打开导航")
                                }
                                Spacer(minLength: 0)
                            }
                            .padding(.leading, 10)
                            .padding(.top, 8)
                            .padding(.bottom, 4)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            detailRoot
                                .environment(\.fishNarrow, true)
                        }
                        if narrowState.show {
                            Color.black.opacity(0.35)
                                .ignoresSafeArea()
                                .onTapGesture {
                                    withAnimation(.easeOut(duration: 0.15)) { narrowState.show = false }
                                }
                            SidebarView()
                                .frame(width: min(280, geo.size.width * 0.85))
                                .frame(maxHeight: .infinity, alignment: .top)
                                .background(Color(nsColor: .windowBackgroundColor))
                                .shadow(radius: 12)
                                .transition(.move(edge: .leading))
                        }
                    }
                    .onChange(of: narrow) { isNarrow in
                        if !isNarrow { narrowState.show = false }
                    }
                } else {
                    NavigationSplitView {
                        SidebarView()
                    } detail: {
                        detailRoot
                            .environment(\.fishNarrow, false)
                    }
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
        .sheet(isPresented: $model.showCommandPalette) {
            CommandPaletteView()
                .environmentObject(model)
                .environmentObject(appearance)
        }
        .preferredColorScheme(appearance.colorScheme)
        .navigationTitle("")
    }

    private var statusBar: some View {
        StatusBarView()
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
        case .connections: ConnectionsView()
        case .market: MarketView()
        case .library: LibraryView()
        case .inbox: InboxView()
        case .reviews: ReviewsView()
        case .appearance: AppearanceSettingsView()
        case .settings: SettingsHomeView()
        }
    }
}

struct SidebarView: View {
    @EnvironmentObject var model: AppModel
    @StateObject private var state = ShellSidebarState()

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
        case .connections: return model.mcpServers.count
        case .market: return (ov.plugins ?? 0) + (ov.skills ?? 0)
        case .library: return model.library.map { $0.images.count + $0.files.count }
        case .inbox: return model.inbox?.items.count
        default: return nil
        }
    }

    private var visiblePrimary: [AppSection] {
        let needle = state.query.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if needle.isEmpty { return primarySidebarSections }
        return primarySidebarSections.filter { sidebarTitle($0).lowercased().contains(needle) || $0.title.lowercased().contains(needle) }
    }

    var body: some View {
        VStack(spacing: 0) {
            // Brand header
            HStack(spacing: 8) {
                ZStack {
                    Circle().fill(Color.accentColor.opacity(0.16)).frame(width: 28, height: 28)
                    Image(systemName: "fish.fill").font(FishFont.ui).foregroundStyle(Color.accentColor)
                }
                VStack(alignment: .leading, spacing: 0) {
                    Text("Fish Harness").font(.system(size: 20, weight: .semibold))
                        .lineLimit(1)
                        .fixedSize(horizontal: true, vertical: false)
                    Text("Agent").font(FishFont.meta).foregroundStyle(.secondary)
                }
                .layoutPriority(1)
                Spacer()
                Button {
                    state.showSearch.toggle()
                    if !state.showSearch { state.query = "" }
                } label: {
                    Image(systemName: "magnifyingglass").font(FishFont.ui)
                }
                .buttonStyle(.borderless)
                .help("搜索")
            }
            .padding(.horizontal, 10)
            .padding(.top, 10)
            .padding(.bottom, 8)

            if state.showSearch {
                HStack(spacing: 6) {
                    Image(systemName: "magnifyingglass").font(FishFont.ui).foregroundStyle(.secondary)
                    TextField("搜索设置与页面", text: $state.query)
                        .textFieldStyle(.plain)
                        .font(FishFont.ui)
                }
                .padding(7)
                .background(RoundedRectangle(cornerRadius: 7).fill(Color.secondary.opacity(0.12)))
                .padding(.horizontal, 8)
                .padding(.bottom, 6)
            }

            ScrollView {
                VStack(alignment: .leading, spacing: 2) {
                    // DeepSeek Harness sidebar order: brand row → global nav rows → workspace browser below → fixed Settings.
                    ForEach(visiblePrimary) { section in
                        SidebarNavRow(section: section, active: model.selected == section,
                                      count: count(for: section)) {
                            model.select(section)
                        }
                    }
                    WorkspaceBrowserSection()
                        .padding(.top, 8)
                }
                .padding(.horizontal, 6)
                .padding(.vertical, 4)
            }
            Divider()
            VStack(spacing: 4) {
                Button {
                    model.selected = .settings
                } label: {
                    HStack(spacing: 9) {
                        Image(systemName: "gearshape").font(FishFont.ui)
                        Text("设置").font(FishFont.ui)
                        Spacer()
                    }
                    .padding(.horizontal, 9)
                    .padding(.vertical, 7)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(
                        RoundedRectangle(cornerRadius: 7)
                            .fill(model.selected == .settings ? Color.accentColor.opacity(0.16) : Color.clear)
                    )
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("设置")
                HStack(spacing: 8) {
                    Circle()
                        .fill(model.backendPort != nil ? Color.green : (model.backendError != nil ? Color.red : Color.orange))
                        .frame(width: 8, height: 8)
                    if let port = model.backendPort {
                        Text(verbatim: "后端 :\(port)").font(FishFont.meta).foregroundStyle(.secondary)
                    } else if model.backendError != nil {
                        Text("后端启动失败").font(FishFont.meta).foregroundStyle(.red)
                    } else {
                        Text("启动中…").font(FishFont.meta).foregroundStyle(.secondary)
                    }
                    Spacer()
                    Button {
                        Task { await model.refreshAll() }
                    } label: {
                        Image(systemName: "arrow.clockwise").font(FishFont.ui)
                    }
                    .buttonStyle(.borderless)
                    .help("刷新")
                }
                .padding(.horizontal, 4)
            }
            .padding(.horizontal, 6)
            .padding(.top, 6)
            .padding(.bottom, 8)
        }
        .navigationSplitViewColumnWidth(min: 224, ideal: 248, max: 300)
    }
}

// MARK: - Settings home

struct SettingsNavRowModel: Identifiable {
    let section: AppSection
    let title: String
    let desc: String
    var id: String { "\(section.rawValue)-\(title)" }
}

struct SettingsNavGroupModel: Identifiable {
    let id: String
    let title: String
    let desc: String
    let rows: [SettingsNavRowModel]
}

let settingsHomeGroups: [SettingsNavGroupModel] = [
    SettingsNavGroupModel(
        id: "model",
        title: "你的模型",
        desc: "配置主模型、提供商连接、API 密钥与模型目录。",
        rows: [
            SettingsNavRowModel(section: .models, title: "模型与提供商",
                                desc: "当前模型、提供商连接、API 密钥与 Hermes 模型目录。"),
            SettingsNavRowModel(section: .config, title: "配置",
                                desc: "上下文、压缩、记忆、工具权限、高级配置与诊断。"),
            SettingsNavRowModel(section: .appearance, title: "外观与键位",
                                desc: "主题、界面字号、界面模式与键盘快捷键。"),
        ]),
    SettingsNavGroupModel(
        id: "workflow",
        title: "智能体与工作区",
        desc: "智能体、技能、插件、MCP 服务、网关与定时任务。",
        rows: [
            SettingsNavRowModel(section: .connections, title: "连接",
                                desc: "已连接的 MCP 服务、模型提供商与可用应用工具。"),
            SettingsNavRowModel(section: .market, title: "技能与插件",
                                desc: "已安装的技能与插件：从 Git 安装、启用、更新与卸载。"),
            SettingsNavRowModel(section: .agents, title: "智能体",
                                desc: "人设、模型、工具集、技能与工作区。"),
            SettingsNavRowModel(section: .skills, title: "技能",
                                desc: "安装、更新、审计与外部技能源（Taps）。"),
            SettingsNavRowModel(section: .plugins, title: "插件",
                                desc: "安装、启用插件并查看插件清单。"),
            SettingsNavRowModel(section: .mcp, title: "MCP 服务",
                                desc: "stdio 与 HTTP 模型上下文协议服务器。"),
            SettingsNavRowModel(section: .gateway, title: "网关",
                                desc: "IM 网关状态、路由与配对。"),
            SettingsNavRowModel(section: .cron, title: "定时任务",
                                desc: "定时运行的智能体提示词与脚本。"),
        ]),
    SettingsNavGroupModel(
        id: "data",
        title: "数据与工作区",
        desc: "配置档案、工作区、会话历史与运行概览。",
        rows: [
            SettingsNavRowModel(section: .library, title: "资源库",
                                desc: "工作区图片、文件与会话中出现的链接。"),
            SettingsNavRowModel(section: .inbox, title: "收件箱",
                                desc: "例行任务运行结果与通知。"),
            SettingsNavRowModel(section: .profiles, title: "配置档案",
                                desc: "隔离的 fish 数据目录（配置、会话、技能、插件、定时任务）。"),
            SettingsNavRowModel(section: .workspaces, title: "工作区",
                                desc: "项目目录分区与当前工作区。"),
            SettingsNavRowModel(section: .sessions, title: "会话与历史",
                                desc: "搜索、查看与管理历史会话。"),
            SettingsNavRowModel(section: .overview, title: "概览",
                                desc: "运行信息、模型状态与运行环境总览。"),
        ]),
]

struct SettingsHomeView: View {
    @EnvironmentObject var model: AppModel
    @EnvironmentObject var appearance: AppearanceStore
    @StateObject private var state = SettingsHomeState()

    private var filteredGroups: [SettingsNavGroupModel] {
        let needle = state.query.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if needle.isEmpty { return settingsHomeGroups }
        return settingsHomeGroups.compactMap { group in
            let rows = group.rows.filter {
                $0.title.lowercased().contains(needle) || $0.desc.lowercased().contains(needle)
            }
            if rows.isEmpty { return nil }
            return SettingsNavGroupModel(id: group.id, title: group.title, desc: group.desc, rows: rows)
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 6) {
                Text("设置").font(FishFont.display)
                Text("Fish Harness 如何为你服务，适用于所有智能体。单个智能体的设置位于该智能体页面。")
                    .font(FishFont.ui)
                    .foregroundStyle(.secondary)
            }
            .padding(.horizontal, 24)
            .padding(.top, 16)
            .padding(.bottom, 10)

            HStack(spacing: 8) {
                Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                TextField("搜索设置", text: $state.query)
                    .textFieldStyle(.plain)
                if !state.query.isEmpty {
                    Button("清除") { state.query = "" }.font(FishFont.ui).buttonStyle(.plain)
                }
            }
            .padding(9)
            .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.12)))
            .padding(.horizontal, 24)

            AdaptiveScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    if state.showBanner && state.query.isEmpty {
                        HStack(alignment: .top, spacing: 10) {
                            Image(systemName: "info.circle").foregroundStyle(Color.accentColor)
                            VStack(alignment: .leading, spacing: 3) {
                                Text("这些设置适用于所有智能体").fontWeight(.medium)
                                Text("每个智能体也有自己的设置：AI 模型、指令、工具，以及何时先询问你。请在该智能体页面中更改。")
                                    .font(FishFont.ui)
                                    .foregroundStyle(.secondary)
                            }
                            Spacer()
                            Button("知道了") { state.showBanner = false }
                                .font(FishFont.ui)
                            Button("前往智能体") { model.select(.agents) }
                                .font(FishFont.ui)
                                .buttonStyle(.borderedProminent)
                        }
                        .padding(12)
                        .background(RoundedRectangle(cornerRadius: 10).fill(Color.accentColor.opacity(0.08)))
                    }
                    ForEach(filteredGroups) { group in
                        VStack(alignment: .leading, spacing: 6) {
                            Text(group.title).font(FishFont.section)
                            if appearance.interfaceMode != "simple" {
                                Text(group.desc).font(FishFont.ui).foregroundStyle(.secondary)
                            }
                            VStack(spacing: 0) {
                                ForEach(group.rows) { row in
                                    Button {
                                        model.select(row.section)
                                    } label: {
                                        HStack(alignment: .center, spacing: 10) {
                                            Image(systemName: row.section.icon)
                                                .font(FishFont.ui)
                                                .foregroundStyle(.secondary)
                                                .frame(width: 20)
                                            VStack(alignment: .leading, spacing: 2) {
                                                Text(row.title).font(FishFont.ui).fontWeight(.medium)
                                                Text(row.desc).font(FishFont.ui).foregroundStyle(.secondary)
                                            }
                                            Spacer()
                                            Image(systemName: "chevron.right")
                                                .font(FishFont.meta)
                                                .foregroundStyle(.tertiary)
                                        }
                                        .padding(.horizontal, 12)
                                        .padding(.vertical, 10)
                                        .frame(maxWidth: .infinity, alignment: .leading)
                                        .background(RoundedRectangle(cornerRadius: 8).fill(Color(nsColor: .controlBackgroundColor)))
                                    }
                                    .buttonStyle(.plain)
                                }
                            }
                        }
                    }
                    if filteredGroups.isEmpty {
                        Text("没有匹配的设置项。").font(FishFont.ui).foregroundStyle(.secondary)
                    }
                }
                .padding(24)
                .frame(maxWidth: 940, alignment: .leading)
            }
        }
    }
}

// MARK: - Status bar

struct StatusBarView: View {
    @EnvironmentObject var model: AppModel
    @Environment(\.fishNarrow) private var narrow

    private var workspaceLabel: String {
        if !model.chatWorkspace.isEmpty { return model.chatWorkspace }
        return model.overview?.cwd ?? "工作区"
    }

    var body: some View {
        ResponsiveBar {
            HStack(spacing: 14) {
                Label(workspaceLabel, systemImage: "folder")
                    .lineLimit(1)
                    .truncationMode(.middle)
                    .layoutPriority(1)
                Spacer(minLength: 8)
                if let doctor = model.doctor {
                    if !narrow {
                        Text("审批：\(doctor.approval_policy ?? "—")")
                    }
                    Text(doctor.permission_mode ?? "—")
                        .lineLimit(1)
                }
                if !narrow {
                    Text("模型：\(model.chatProvider.isEmpty ? "—" : model.chatProvider):\(model.chatModel.isEmpty ? "默认" : model.chatModel)")
                        .lineLimit(1)
                    Text("v\(model.overview?.version ?? "0.2.0")")
                }
                Button {
                    model.selected = .settings
                } label: {
                    Label("设置", systemImage: "gearshape")
                }
                .buttonStyle(.plain)
                .accessibilityLabel("设置")
            }
        }
        .environment(\.fishHideScrollIndicators, true)
        .font(FishFont.meta)
        .foregroundStyle(.secondary)
        .padding(.horizontal, 12)
        .padding(.vertical, 5)
        .background(Color(nsColor: .windowBackgroundColor))
    }
}

// MARK: - Chat (Hermes-style)

struct ChatView: View {
    @EnvironmentObject var model: AppModel
    @EnvironmentObject var appearance: AppearanceStore
    @Environment(\.fishNarrow) private var narrow
    @StateObject private var state = ChatShellState()
    @StateObject private var sessionState = SessionSidebarState()

    private var currentTitle: String {
        if let sid = model.currentSessionId,
           let row = model.sessions.first(where: { $0.id == sid })
            ?? model.archivedSessions.first(where: { $0.id == sid }) {
            return sessionDisplayTitle(row)
        }
        return "新对话"
    }

    private var currentSessionRow: SessionRow? {
        guard let sid = model.currentSessionId else { return nil }
        return model.sessions.first(where: { $0.id == sid })
            ?? model.archivedSessions.first(where: { $0.id == sid })
    }

    private var deleteAlertTitle: String {
        guard let target = sessionState.deleteTarget else { return "无标题会话" }
        return sessionDisplayTitle(target)
    }

    private var workspaceLabel: String {
        model.chatWorkspace.isEmpty ? "当前目录" : model.chatWorkspace
    }

    private var slashQuery: String {
        let text = model.chatInput.trimmingCharacters(in: .whitespacesAndNewlines)
        guard text.hasPrefix("/"), !text.contains(where: { $0.isWhitespace }) else { return "" }
        return text.lowercased()
    }

    private var slashCandidates: [SlashCommand] {
        let q = slashQuery
        guard !q.isEmpty else { return [] }
        let titleQuery = String(q.dropFirst())
        return composerSlashCommands.filter {
            $0.id.hasPrefix(q) || $0.title.lowercased().contains(titleQuery)
        }
    }

    private var atQuery: String? {
        let text = model.chatInput
        guard let at = text.lastIndex(of: "@") else { return nil }
        if at > text.startIndex {
            let prev = text[text.index(before: at)]
            if !prev.isWhitespace { return nil }
        }
        let after = text[text.index(after: at)...]
        if after.contains(where: { $0.isWhitespace }) { return nil }
        return String(after)
    }

    private var atCandidates: [WorkspaceEntry] {
        guard let query = atQuery else { return [] }
        let needle = query.lowercased()
        let entries = model.workspaceFiles?.entries ?? []
        var out: [WorkspaceEntry] = needle.isEmpty ? entries : entries.filter {
            $0.name.lowercased().contains(needle) || $0.path.lowercased().contains(needle)
        }
        for plugin in model.plugins where needle.isEmpty || plugin.name.lowercased().contains(needle) || "plugin".contains(needle) {
            out.append(WorkspaceEntry(name: "plugin:\(plugin.name)", path: "plugin:\(plugin.name)",
                                      is_dir: false, size: nil, ext: "plugin"))
        }
        for session in model.sessions where needle.isEmpty || session.id.lowercased().contains(needle) || "session".contains(needle) {
            out.append(WorkspaceEntry(name: "session:\(session.id)", path: "session:\(session.id)",
                                      is_dir: false, size: nil, ext: "session"))
        }
        return out
    }

    private var slashExact: SlashCommand? {
        let text = model.chatInput.trimmingCharacters(in: .whitespacesAndNewlines)
        return composerSlashCommands.first(where: { $0.id == text })
    }

    private func runSlash(_ command: SlashCommand) {
        model.chatInput = ""
        switch command.id {
        case "/new": model.newChat()
        case "/compact": Task { await model.compactCurrentSession() }
        case "/model": state.showModelPicker = true
        case "/agent": model.selected = .agents
        case "/clear": model.chatInput = ""
        case "/side": Task { await model.openSideChat() }
        default: break
        }
    }

    private func insertAtReference(_ entry: WorkspaceEntry) {
        guard let at = model.chatInput.lastIndex(of: "@") else { return }
        model.chatInput = String(model.chatInput[..<at]) + "@\(entry.path) "
    }

    private func submitComposer() {
        if let command = slashExact {
            runSlash(command)
            return
        }
        if model.chatBusy {
            Task { await model.steerChat() }
        } else {
            Task { await model.sendChat() }
        }
    }

    private var agentLabel: String {
        model.chatAgent.isEmpty ? "默认" : model.chatAgent
    }

    var body: some View {
        VStack(spacing: 0) {
            topBar
            Divider()
            GeometryReader { geo in
                let handleWidth: CGFloat = 10
                let centerMinWidth: CGFloat = 380
                let leftWidth: CGFloat = (sessionState.showSidebar && !narrow)
                    ? min(256, max(150, geo.size.width * 0.24)) : 0
                let maxRightWidth: CGFloat = min(
                    CGFloat(AppearanceStore.maxRightPanelWidth),
                    max(CGFloat(AppearanceStore.minRightPanelWidth),
                        geo.size.width - leftWidth - centerMinWidth - handleWidth)
                )
                let rightWidth: CGFloat = state.showRightPanel
                    ? min(max(CGFloat(appearance.rightPanelWidth), CGFloat(AppearanceStore.minRightPanelWidth)), maxRightWidth)
                    : 0
                HStack(spacing: 0) {
                    if sessionState.showSidebar && !narrow {
                        ChatSessionSidebar(state: sessionState)
                            .frame(width: leftWidth)
                        Divider()
                    }
                    VStack(spacing: 0) {
                        messageList
                        composer
                    }
                    .frame(minWidth: centerMinWidth, maxWidth: .infinity, maxHeight: .infinity)
                    if state.showRightPanel && !narrow {
                        rightPanelResizeHandle(totalWidth: geo.size.width, leftWidth: leftWidth, handleWidth: handleWidth)
                        RightOverviewPanel(showPanel: $state.showRightPanel)
                            .frame(width: rightWidth)
                    }
                }
                .frame(width: geo.size.width, height: geo.size.height)
            }
        }
        .sheet(isPresented: $state.showLinkSheet) { linkSheet }
        .onChange(of: model.workspacePanelTab) { tab in
            if ["side", "browser", "trajectory"].contains(tab) {
                state.showRightPanel = true
            }
            if tab == "trajectory" { Task { await model.loadTrajectory() } }
        }
        .task {
            if model.workspaceFiles == nil { await model.loadWorkspaceFiles(path: "") }
        }
        .alert("重命名会话", isPresented: Binding(
            get: { sessionState.renameTarget != nil },
            set: { if !$0 { sessionState.renameTarget = nil } })) {
            TextField("无标题会话", text: $sessionState.renameTitle)
            Button("取消", role: .cancel) { sessionState.renameTarget = nil }
            Button("保存") {
                if let target = sessionState.renameTarget {
                    let title = sessionState.renameTitle
                    sessionState.renameTarget = nil
                    Task { await model.renameSession(target.id, title: title) }
                }
            }
        } message: {
            Text("留空则清除。")
        }
        .alert("删除会话？", isPresented: Binding(
            get: { sessionState.deleteTarget != nil },
            set: { if !$0 { sessionState.deleteTarget = nil } })) {
            Button("取消", role: .cancel) { sessionState.deleteTarget = nil }
            Button("删除", role: .destructive) {
                if let target = sessionState.deleteTarget {
                    sessionState.deleteTarget = nil
                    Task { await model.deleteSession(target.id) }
                }
            }
        } message: {
            Text("这将永久删除“\(deleteAlertTitle)”，且无法撤销。")
        }
    }

    private func rightPanelResizeHandle(totalWidth: CGFloat, leftWidth: CGFloat, handleWidth: CGFloat) -> some View {
        let maxWidth = min(
            CGFloat(AppearanceStore.maxRightPanelWidth),
            max(CGFloat(AppearanceStore.minRightPanelWidth),
                totalWidth - leftWidth - 200 - handleWidth)
        )
        return ZStack {
            Color.clear
            RoundedRectangle(cornerRadius: 1.5)
                .fill(state.resizingRightPanel || state.hoverRightHandle
                      ? Color.accentColor : Color.secondary.opacity(0.35))
                .frame(width: 3, height: 36)
        }
        .frame(width: handleWidth)
        .frame(maxHeight: .infinity)
        .contentShape(Rectangle())
        .onHover { hovering in
            state.hoverRightHandle = hovering
            if hovering { NSCursor.resizeLeftRight.push() } else { NSCursor.pop() }
        }
        .gesture(
            DragGesture(minimumDistance: 1)
                .onChanged { value in
                    if state.rightPanelDragStart == nil {
                        state.rightPanelDragStart = CGFloat(appearance.rightPanelWidth)
                    }
                    state.resizingRightPanel = true
                    let start = state.rightPanelDragStart ?? CGFloat(appearance.rightPanelWidth)
                    let proposed = start - value.translation.width
                    let clamped = min(max(proposed, CGFloat(AppearanceStore.minRightPanelWidth)), maxWidth)
                    appearance.rightPanelWidth = Double(clamped)
                }
                .onEnded { _ in
                    state.resizingRightPanel = false
                    state.rightPanelDragStart = nil
                }
        )
        .contextMenu {
            Button("恢复默认宽度") {
                appearance.rightPanelWidth = AppearanceStore.defaultRightPanelWidth
            }
        }
        .help("左右拖拽调整右侧边栏宽度")
        .accessibilityLabel("调整右侧边栏宽度")
        .accessibilityValue("\(Int(appearance.rightPanelWidth)) 点")
    }

    @ViewBuilder
    private var chatTitleBlock: some View {
        VStack(alignment: .leading, spacing: 2) {
            Menu {
                Button("新建对话") { model.newChat() }
                Divider()
                ForEach(model.sessions.prefix(15)) { session in
                    Button(session.title ?? "未命名对话") {
                        Task { await model.openSession(session.id) }
                    }
                }
            } label: {
                HStack(spacing: 8) {
                    Text(currentTitle)
                        .font(FishFont.display)
                        .fontWeight(.bold)
                        .lineLimit(1)
                    Image(systemName: "chevron.down")
                        .font(FishFont.ui)
                        .foregroundStyle(.secondary)
                }
            }
            .menuStyle(.borderlessButton)
            .fixedSize(horizontal: true, vertical: false)
            .help("切换会话")
            .accessibilityLabel("当前对话：\(currentTitle)，切换会话")

            HStack(spacing: 12) {
                Menu {
                    Button("当前目录") { model.chatWorkspace = "" }
                    ForEach(model.workspaces) { ws in
                        Button(ws.slug) { model.chatWorkspace = ws.slug }
                    }
                } label: {
                    Label("工作区：\(workspaceLabel)", systemImage: "folder")
                        .font(FishFont.ui)
                }
                .menuStyle(.borderlessButton)
                .fixedSize()

                Menu {
                    Button("默认（不覆盖）") { model.chatAgent = "" }
                    ForEach(model.agents) { agent in
                        Button(agent.name) { model.chatAgent = agent.name }
                    }
                } label: {
                    Label("智能体：\(agentLabel)", systemImage: "person")
                        .font(FishFont.ui)
                }
                .menuStyle(.borderlessButton)
                .fixedSize()
            }
        }
    }

    private var chatHeaderActions: some View {
        ResponsiveBar {
            HStack(spacing: 10) {
                Button {
                    sessionState.showSidebar.toggle()
                } label: {
                    Image(systemName: "sidebar.left").font(FishFont.ui)
                }
                .buttonStyle(.borderless)
                .help(sessionState.showSidebar ? "隐藏会话列表" : "显示会话列表")
                .accessibilityLabel(sessionState.showSidebar ? "隐藏会话列表" : "显示会话列表")

                Button {
                    model.newChat()
                } label: {
                    Label("新建对话", systemImage: "square.and.pencil").labelStyle(.iconOnly)
                }
                .buttonStyle(.borderless)
                .help("新建对话")
                .accessibilityLabel("新建对话")

                if let session = currentSessionRow {
                    Menu {
                        SessionMenuContent(session: session, state: sessionState)
                    } label: {
                        Image(systemName: "ellipsis.circle").font(FishFont.ui)
                    }
                    .menuStyle(.borderlessButton)
                    .fixedSize()
                    .help("会话操作")
                    .accessibilityLabel("会话操作")
                }

                if model.currentSessionId != nil {
                    Button {
                        Task { await model.compactCurrentSession() }
                    } label: {
                        Label("压缩", systemImage: "arrow.down.to.line").font(FishFont.ui)
                    }
                    .buttonStyle(.borderless)
                    .help("使用分阶段引擎压缩当前会话上下文")
                    .accessibilityLabel("压缩")
                }

                Button {
                    state.showRightPanel.toggle()
                } label: {
                    Image(systemName: "sidebar.right").font(FishFont.ui)
                }
                .buttonStyle(.borderless)
                .help(state.showRightPanel ? "隐藏右侧栏" : "显示右侧栏")
                .accessibilityLabel(state.showRightPanel ? "隐藏右侧栏" : "显示右侧栏")
            }
        }
    }

    private var topBar: some View {
        ViewThatFits(in: .horizontal) {
            HStack(alignment: .top, spacing: 12) {
                chatTitleBlock
                Spacer(minLength: 12)
                chatHeaderActions
            }
            VStack(alignment: .leading, spacing: 10) {
                chatTitleBlock
                ScrollView(.horizontal, showsIndicators: false) {
                    chatHeaderActions.fixedSize(horizontal: true, vertical: false)
                }
            }
        }
        .padding(.horizontal, 18)
        .padding(.vertical, 12)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var messageList: some View {
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 12) {
                    if model.messages.isEmpty {
                        VStack(spacing: 12) {
                            ZStack {
                                Circle().fill(Color.accentColor.opacity(0.12)).frame(width: 64, height: 64)
                                Image(systemName: "bubble.left.and.bubble.right.fill")
                                    .font(.system(size: 26))
                                    .foregroundStyle(Color.accentColor)
                            }
                            Text("有什么可以帮你的？")
                                .font(FishFont.title).bold()
                            Text("给 Fish 发消息，让它阅读代码、运行命令或整理工作区。")
                                .font(FishFont.ui).foregroundStyle(.secondary)
                            VStack(spacing: 8) {
                                suggestion("解释这个代码库的整体结构")
                                suggestion("检查当前 git 状态并总结改动")
                                suggestion("帮我写一个测试并运行验证")
                            }
                            .padding(.top, 6)
                        }
                        .frame(maxWidth: .infinity)
                        .padding(.top, 64)
                    }
                    ForEach(model.messages) { message in
                        MessageBubble(message: message).id(message.id)
                    }
                    if model.chatBusy {
                        HStack(spacing: 8) {
                            ProgressView().controlSize(.small)
                            Text("思考中…").font(FishFont.ui).foregroundStyle(.secondary)
                        }
                        .padding(.leading, 4)
                    }
                }
                .padding(.horizontal, 24)
                .padding(.vertical, 18)
                .frame(maxWidth: 820)
                .frame(maxWidth: .infinity)
            }
            .onChange(of: model.messages.count) { _ in
                if let last = model.messages.last {
                    withAnimation { proxy.scrollTo(last.id, anchor: .bottom) }
                }
            }
        }
    }

    private func suggestion(_ text: String) -> some View {
        Button {
            model.chatInput = text
        } label: {
            Text(text)
                .font(FishFont.ui)
                .padding(.horizontal, 12)
                .padding(.vertical, 7)
                .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.10)))
        }
        .buttonStyle(.plain)
    }

    private var composer: some View {
        VStack(alignment: .leading, spacing: 8) {
            if !slashCandidates.isEmpty {
                SlashCommandMenu(commands: slashCandidates) { command in
                    runSlash(command)
                }
            }
            if atQuery != nil && !atCandidates.isEmpty {
                AtFileMenu(entries: atCandidates, query: atQuery ?? "") { entry in
                    insertAtReference(entry)
                }
            }
            if state.dropTargeted {
                Text("松开以添加文件或文件夹")
                    .font(FishFont.meta).foregroundStyle(Color.accentColor)
            }
            if model.chatBusy {
                Text("生成中，输入内容将排队引导下一步")
                    .font(FishFont.meta).foregroundStyle(.secondary)
            }
            if let approval = model.runApprovals.first {
                ApprovalCard(approval: approval) { allow in
                    Task { await model.decideApproval(approval, allow: allow) }
                }
            }
            if !model.chatAttachments.isEmpty {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 6) {
                        ForEach(model.chatAttachments) { attachment in
                            attachmentChip(attachment)
                        }
                    }
                }
            }
            HStack(alignment: .bottom, spacing: 8) {
                Menu {
                    Button("文件和照片…") { pickFilesOrPhotos() }
                    Button("链接…") { attachLink() }
                    Button("文件夹…") { pickFolder() }
                } label: {
                    Image(systemName: "plus").font(.system(size: 16, weight: .medium))
                        .frame(width: 26, height: 26)
                }
                .menuStyle(.borderlessButton)
                .fixedSize()
                .help("添加文件或链接")
                .accessibilityLabel("添加文件或链接")

                TextField("给 Fish 发消息…", text: $model.chatInput, axis: .vertical)
                    .lineLimit(1...6)
                    .textFieldStyle(.plain)
                    .font(FishFont.composer)
                    .layoutPriority(1)
                    .onSubmit { submitComposer() }

                if model.chatBusy {
                    if !model.chatInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || !model.chatAttachments.isEmpty {
                        Button("排队发送") {
                            Task { await model.steerChat() }
                        }
                        .font(FishFont.meta)
                        .buttonStyle(.bordered)
                        .help("排队引导下一步")
                        .accessibilityLabel("排队发送")
                    }
                    Button {
                        Task { await model.stopChat() }
                    } label: {
                        Image(systemName: "stop.fill")
                            .font(FishFont.meta)
                            .frame(width: 28, height: 28)
                            .background(Circle().fill(Color.red.opacity(0.85)))
                            .foregroundStyle(Color.white)
                    }
                    .buttonStyle(.plain)
                    .help("停止生成")
                    .accessibilityLabel("停止生成")
                } else {
                    Button {
                        submitComposer()
                    } label: {
                        Image(systemName: "arrow.up")
                            .font(FishFont.section)
                            .frame(width: 28, height: 28)
                            .background(Circle().fill(Color.accentColor))
                            .foregroundStyle(Color.white)
                    }
                    .buttonStyle(.plain)
                    .disabled(model.chatInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && model.chatAttachments.isEmpty)
                    .help("与 Fish 对话")
                    .accessibilityLabel("发送消息")
                }
            }
            ResponsiveBar {
                HStack(spacing: 8) {
                    modelChip
                    reasoningChip
                    Menu {
                        ForEach(ComposerModeCatalog.modes, id: \.id) { item in
                            Button(item.label) { model.setComposerMode(item.id) }
                        }
                    } label: {
                        Text(model.composerModeLabel).font(FishFont.compact).lineLimit(1)
                    }
                    .menuStyle(.borderlessButton)
                    .fixedSize()
                    .help("工作模式")
                    Text(ComposerModeCatalog.accessLabel(model.doctor?.permission_mode))
                        .font(FishFont.compact).foregroundStyle(.secondary).lineLimit(1)
                    Text("\(model.composerTokenEstimate) tokens")
                        .font(FishFont.compact).foregroundStyle(.secondary).lineLimit(1)
                    Menu {
                        if model.currentSessionId != nil {
                            Button("压缩当前会话") { Task { await model.compactCurrentSession() } }
                        }
                        Button("新建对话") { model.newChat() }
                        Divider()
                        Button("模型与提供商") { model.selected = .models }
                        Button("配置") { model.selected = .config }
                    } label: {
                        Image(systemName: "ellipsis.circle").font(.system(size: 15))
                    }
                    .menuStyle(.borderlessButton)
                    .fixedSize()
                    .help("更多选项")
                    Spacer(minLength: 0)
                }
            }
        }
        .padding(.horizontal, 10)
        .padding(.vertical, 9)
        .background(
            RoundedRectangle(cornerRadius: 14)
                .fill(Color(nsColor: .textBackgroundColor))
        )
        .overlay(
            RoundedRectangle(cornerRadius: 14)
                .stroke(state.dropTargeted ? Color.accentColor : Color.secondary.opacity(0.25),
                        lineWidth: state.dropTargeted ? 2 : 1)
        )
        .dropDestination(for: URL.self) { urls, _ in
            model.addDroppedURLs(urls)
            state.dropTargeted = false
            return !urls.isEmpty
        } isTargeted: { targeted in
            state.dropTargeted = targeted
        }
        .background(ComposerHistoryKeyMonitor(enabled: model.chatInput.isEmpty,
                                             onUp: { model.recallPreviousInput() },
                                             onDown: { model.recallNextInput() }))
        .padding(.horizontal, 22)
        .padding(.bottom, 12)
        .padding(.top, 6)
    }

    private func attachmentChip(_ attachment: ComposerAttachment) -> some View {
        HStack(spacing: 5) {
            Image(systemName: attachmentIcon(attachment.kind)).font(FishFont.meta)
            Text(attachment.label).font(FishFont.compact).lineLimit(1)
            Button {
                model.chatAttachments.removeAll { $0.id == attachment.id }
            } label: {
                Image(systemName: "xmark").font(.system(size: 9, weight: .semibold))
            }
            .buttonStyle(.plain)
            .help("移除附件")
            .accessibilityLabel("移除附件")
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 4)
        .background(Capsule().fill(Color.secondary.opacity(0.14)))
    }

    private func attachmentIcon(_ kind: String) -> String {
        switch kind {
        case "image": return "photo"
        case "folder": return "folder"
        case "link": return "link"
        default: return "doc"
        }
    }

    private var linkSheet: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("添加链接地址").font(FishFont.section)
            TextField("链接地址（https://…）", text: $state.linkInput)
                .textFieldStyle(.roundedBorder)
                .font(FishFont.ui)
                .onSubmit { addLink() }
            HStack {
                Text("将以 @link: 引用加入当前消息").font(FishFont.meta).foregroundStyle(.secondary)
                Spacer()
                Button("取消") {
                    state.showLinkSheet = false
                    state.linkInput = ""
                }
                Button("添加") { addLink() }
                    .buttonStyle(.borderedProminent)
                    .disabled(!validLink(state.linkInput))
            }
        }
        .padding(18)
        .frame(width: 440)
    }

    private func validLink(_ raw: String) -> Bool {
        let value = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard value.hasPrefix("http://") || value.hasPrefix("https://") else { return false }
        return URL(string: value) != nil
    }

    private func addLink() {
        let value = state.linkInput.trimmingCharacters(in: .whitespacesAndNewlines)
        guard validLink(value) else {
            model.flash("请输入 http:// 或 https:// 开头的链接")
            return
        }
        addAttachment(kind: "link", label: value, value: value)
        state.linkInput = ""
        state.showLinkSheet = false
    }

    private var modelChip: some View {
        Button {
            state.showModelPicker.toggle()
        } label: {
            HStack(spacing: 4) {
                Image(systemName: "cpu").font(FishFont.meta)
                Text("模型 · \(model.chatProvider.isEmpty ? "默认" : model.chatProvider):\(model.chatModel.isEmpty ? "默认" : model.chatModel)")
                    .lineLimit(1)
                Image(systemName: "chevron.up").font(.system(size: 10))
            }
            .font(FishFont.compact)
            .padding(.horizontal, 8)
            .padding(.vertical, 5)
            .background(Capsule().fill(Color.accentColor.opacity(0.12)))
        }
        .buttonStyle(.plain)
        .accessibilityLabel("模型 · \(model.chatProvider.isEmpty ? "默认" : model.chatProvider):\(model.chatModel.isEmpty ? "默认" : model.chatModel)")
        .popover(isPresented: $state.showModelPicker, arrowEdge: .bottom) {
            ModelPickerPopover(isPresented: $state.showModelPicker)
                .environmentObject(model)
                .frame(width: 440, height: 500)
        }
    }

    private var reasoningChip: some View {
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
            HStack(spacing: 4) {
                Image(systemName: "brain").font(FishFont.meta)
                Text("推理 · \(model.reasoningDisplayLabel(model.chatReasoningEffort))").lineLimit(1)
            }
            .font(FishFont.compact)
            .padding(.horizontal, 8)
            .padding(.vertical, 5)
            .background(Capsule().fill(Color.secondary.opacity(0.12)))
        }
        .menuStyle(.borderlessButton)
        .fixedSize()
    }

    private func addAttachment(kind: String, label: String, value: String) {
        if model.chatAttachments.contains(where: { $0.kind == kind && $0.value == value }) { return }
        model.chatAttachments.append(ComposerAttachment(kind: kind, label: label, value: value))
    }

    private func isImagePath(_ url: URL) -> Bool {
        let imageExts: Set<String> = ["png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "heic", "heif", "tif", "tiff"]
        return imageExts.contains(url.pathExtension.lowercased())
    }

    private func pickFilesOrPhotos() {
        let panel = NSOpenPanel()
        panel.title = "选择文件和照片"
        panel.prompt = "添加"
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        panel.allowsMultipleSelection = true
        if panel.runModal() == .OK {
            for url in panel.urls {
                let kind = isImagePath(url) ? "image" : "file"
                addAttachment(kind: kind, label: url.lastPathComponent, value: url.path)
            }
        }
    }

    private func attachLink() {
        state.showLinkSheet = true
    }

    private func pickFolder() {
        let panel = NSOpenPanel()
        panel.title = "选择文件夹"
        panel.prompt = "添加文件夹"
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = true
        if panel.runModal() == .OK {
            for url in panel.urls {
                addAttachment(kind: "folder", label: url.lastPathComponent, value: url.path)
            }
        }
    }
}

// MARK: - Model picker popover

struct ModelPickerPopover: View {
    @EnvironmentObject var model: AppModel
    @Binding var isPresented: Bool
    @StateObject private var state = ModelPickerState()

    private var providerNames: [String] {
        model.chatProviderNames.filter { !model.chatModelOptions(for: $0).isEmpty }
    }

    private var shownProviders: [String] {
        if state.providerFilter.isEmpty { return providerNames }
        return providerNames.filter { $0 == state.providerFilter }
    }

    private var matchCount: Int {
        shownProviders.reduce(0) { total, provider in
            total + filteredOptions(provider: provider).count
        }
    }

    private func filteredOptions(provider: String) -> [ModelOption] {
        let needle = state.query.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let options = model.chatModelOptions(for: provider)
        if needle.isEmpty { return options }
        return options.filter {
            $0.id.lowercased().contains(needle) || ($0.name ?? "").lowercased().contains(needle)
        }
    }

    private var targetProviderForCustom: String {
        if !state.providerFilter.isEmpty { return state.providerFilter }
        if !model.chatProvider.isEmpty { return model.normalizeProvider(model.chatProvider) }
        return providerNames.first ?? ""
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("选择模型").font(FishFont.section)
            HStack(spacing: 6) {
                Image(systemName: "magnifyingglass").font(FishFont.ui).foregroundStyle(.secondary)
                TextField("搜索模型", text: $state.query)
                    .textFieldStyle(.plain)
                    .font(FishFont.ui)
                if !state.query.isEmpty {
                    Button("清除") { state.query = "" }.font(FishFont.meta).buttonStyle(.plain)
                }
            }
            .padding(8)
            .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.12)))

            HStack(spacing: 8) {
                Picker("提供商", selection: $state.providerFilter) {
                    Text("所有提供商").tag("")
                    ForEach(providerNames, id: \.self) { provider in
                        Text(provider).tag(provider)
                    }
                }
                .labelsHidden()
                .frame(maxWidth: 200)
                Spacer()
                Text("筛选：\(matchCount) 个模型")
                    .font(FishFont.meta)
                    .foregroundStyle(.secondary)
            }

            ScrollView {
                LazyVStack(alignment: .leading, spacing: 3) {
                    ForEach(shownProviders, id: \.self) { provider in
                        let options = filteredOptions(provider: provider)
                        if !options.isEmpty {
                            Text(provider)
                                .font(FishFont.ui)
                                .fontWeight(.semibold)
                                .foregroundStyle(.secondary)
                                .padding(.top, 6)
                            ForEach(options) { option in
                                modelRow(provider: provider, option: option)
                            }
                        }
                    }
                    if matchCount == 0 {
                        Text("没有匹配的模型。").font(FishFont.ui).foregroundStyle(.secondary).padding(.top, 8)
                    }
                }
            }

            Divider()
            HStack(spacing: 6) {
                TextField("自定义模型 ID", text: $state.customModel)
                    .textFieldStyle(.roundedBorder)
                    .font(FishFont.ui)
                Button("使用") {
                    let value = state.customModel.trimmingCharacters(in: .whitespacesAndNewlines)
                    guard !value.isEmpty else { return }
                    let provider = targetProviderForCustom
                    Task {
                        await model.setChatModel(value, provider: provider)
                        isPresented = false
                    }
                }
                .disabled(state.customModel.trimmingCharacters(in: .whitespaces).isEmpty || targetProviderForCustom.isEmpty)
            }
            HStack {
                Text("当前：\(model.chatProvider):\(model.chatModel)")
                    .font(FishFont.meta)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
                Spacer()
                Button("设为全局默认") {
                    Task {
                        do {
                            try await model.client.setModel(model.chatModel, provider: model.chatProvider)
                            await model.refreshAll()
                            model.flash("已设为全局默认模型")
                            isPresented = false
                        } catch { model.fail(error) }
                    }
                }
                .font(FishFont.meta)
                .disabled(model.chatModel.isEmpty || model.chatProvider.isEmpty)
            }
        }
        .padding(12)
    }

    private func modelRow(provider: String, option: ModelOption) -> some View {
        let selected = model.normalizeProvider(model.chatProvider) == provider && model.chatModel == option.id
        return Button {
            Task {
                await model.setChatModel(option.id, provider: provider)
                isPresented = false
            }
        } label: {
            HStack(spacing: 8) {
                VStack(alignment: .leading, spacing: 1) {
                    Text((option.name?.isEmpty == false ? option.name! : option.id))
                        .font(.system(size: 14, weight: .medium))
                        .lineLimit(1)
                    Text(option.id)
                        .font(FishFont.mono)
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                }
                if option.reasoning == true {
                    Text("推理")
                        .font(.system(size: 11, weight: .medium))
                        .padding(.horizontal, 5).padding(.vertical, 2)
                        .background(Capsule().fill(Color.purple.opacity(0.16)))
                        .foregroundStyle(.purple)
                }
                Spacer()
                Text("上下文 \(option.context ?? 0)")
                    .font(FishFont.meta)
                    .foregroundStyle(.secondary)
                if selected {
                    Image(systemName: "checkmark")
                        .font(FishFont.ui)
                        .foregroundStyle(Color.accentColor)
                }
            }
            .padding(.horizontal, 8)
            .padding(.vertical, 5)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(
                RoundedRectangle(cornerRadius: 6)
                    .fill(selected ? Color.accentColor.opacity(0.12) : Color.clear)
            )
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}
