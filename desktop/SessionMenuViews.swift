import SwiftUI
import AppKit

// MARK: - Session menu palette & helpers

enum SessionColorPalette {
    static let entries: [(key: String, name: String, color: Color)] = [
        ("red", "红色", .red),
        ("orange", "橙色", .orange),
        ("yellow", "黄色", .yellow),
        ("green", "绿色", .green),
        ("blue", "蓝色", .blue),
        ("purple", "紫色", .purple),
        ("pink", "粉色", .pink),
        ("gray", "灰色", .gray),
    ]

    static func color(for key: String?) -> Color? {
        guard let key = key, !key.isEmpty else { return nil }
        return entries.first(where: { $0.key == key })?.color
    }
}

func sessionDisplayTitle(_ row: SessionRow) -> String {
    let title = (row.title ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    return title.isEmpty ? "无标题会话" : title
}

func sessionAgeLabel(_ timestamp: String?) -> String {
    guard let timestamp = timestamp, !timestamp.isEmpty else { return "" }
    let withFraction = ISO8601DateFormatter()
    withFraction.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
    let plain = ISO8601DateFormatter()
    plain.formatOptions = [.withInternetDateTime]
    guard let date = withFraction.date(from: timestamp) ?? plain.date(from: timestamp) else {
        return ""
    }
    let seconds = max(0, Int(Date().timeIntervalSince(date)))
    if seconds < 60 { return "刚刚" }
    if seconds < 3600 { return "\(seconds / 60)分" }
    if seconds < 86400 { return "\(seconds / 3600)时" }
    return "\(seconds / 86400)天"
}

@MainActor
final class SessionSidebarState: ObservableObject {
    @Published var query = ""
    @Published var filter = "all"
    @Published var grouping = "workspace"
    @Published var sort = "recent"
    @Published var showSidebar = true
    @Published var renameTarget: SessionRow?
    @Published var renameTitle = ""
    @Published var deleteTarget: SessionRow?
}

// MARK: - Session actions menu (Hermes sidebar row menu parity)

struct SessionMenuContent: View {
    @EnvironmentObject var model: AppModel
    let session: SessionRow
    @ObservedObject var state: SessionSidebarState

    private var archived: Bool { session.archived ?? false }
    private var pinned: Bool { session.pinned ?? false }
    private var unread: Bool { session.unread ?? false }

    var body: some View {
        Button("在终端中打开") {
            Task { await model.openSessionInTerminal(session.id) }
        }
        Button("重命名…") {
            state.renameTitle = session.title ?? ""
            state.renameTarget = session
        }
        Button(pinned ? "取消置顶" : "置顶") {
            Task { await model.pinSession(session.id, pinned: !pinned) }
        }
        Button(unread ? "标记为已读" : "标记为未读") {
            Task { await model.setSessionUnread(session.id, unread: !unread) }
        }
        Menu("外观") {
            Button("无颜色") {
                Task { await model.setSessionColor(session.id, color: nil) }
            }
            Divider()
            ForEach(SessionColorPalette.entries, id: \.key) { entry in
                Button(entry.name) {
                    Task { await model.setSessionColor(session.id, color: entry.key) }
                }
            }
        }
        Button("复制 ID") {
            model.copySessionId(session.id)
        }
        Divider()
        Button("分支") {
            Task { await model.forkSession(session.id) }
        }
        Button("导出") {
            Task { await model.exportSession(session.id) }
        }
        Menu("移动到工作区") {
            Button("当前目录（无工作区）") {
                Task { await model.moveSessionWorkspace(session.id, workspaceId: nil) }
            }
            if !model.workspaces.isEmpty {
                Divider()
                ForEach(model.workspaces) { ws in
                    Button(ws.name) {
                        Task { await model.moveSessionWorkspace(session.id, workspaceId: ws.id) }
                    }
                }
            }
        }
        Divider()
        Button(archived ? "取消归档" : "归档") {
            Task { await model.archiveSession(session.id, archived: !archived) }
        }
        Button("删除", role: .destructive) {
            state.deleteTarget = session
        }
    }
}

// MARK: - Session sidebar (Hermes chat sidebar parity)

struct ChatSessionSidebar: View {
    @EnvironmentObject var model: AppModel
    @ObservedObject var state: SessionSidebarState

    private var filterLabel: String {
        switch state.filter {
        case "pinned": return "已置顶"
        case "unread": return "未读"
        case "archived": return "已归档"
        default: return "全部"
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 6) {
                HStack(spacing: 5) {
                    Image(systemName: "magnifyingglass").font(FishFont.meta).foregroundStyle(.secondary)
                    TextField("搜索会话…", text: $state.query)
                        .textFieldStyle(.plain).font(FishFont.compact)
                    if !state.query.isEmpty {
                        Button {
                            state.query = ""
                        } label: {
                            Image(systemName: "xmark.circle.fill").font(FishFont.meta)
                                .foregroundStyle(.secondary)
                        }
                        .buttonStyle(.plain)
                        .help("清除搜索")
                    }
                }
                .padding(.horizontal, 7).padding(.vertical, 5)
                .background(RoundedRectangle(cornerRadius: 7).fill(Color.secondary.opacity(0.10)))
                Button {
                    model.newChat()
                } label: {
                    Image(systemName: "square.and.pencil").font(FishFont.ui)
                }
                .buttonStyle(.borderless)
                .help("新建对话")
                .accessibilityLabel("新建对话")
            }
            .padding(.horizontal, 10).padding(.top, 9).padding(.bottom, 6)

            HStack(spacing: 6) {
                Menu {
                    Button("全部") { state.filter = "all" }
                    Button("已置顶") { state.filter = "pinned" }
                    Button("未读") { state.filter = "unread" }
                    Button("已归档") { state.filter = "archived" }
                } label: {
                    Label(filterLabel, systemImage: "line.3.horizontal.decrease.circle")
                        .font(FishFont.meta)
                }
                .menuStyle(.borderlessButton)
                .fixedSize()
                .help("筛选会话")
                Menu {
                    Button("按工作区") { state.grouping = "workspace" }
                    Button("按工作区树") { state.grouping = "workspace-tree" }
                    Button("单列表") { state.grouping = "single" }
                } label: {
                    Label("分组", systemImage: "rectangle.3.group").font(FishFont.meta)
                }
                .menuStyle(.borderlessButton)
                .fixedSize()
                .help("分组方式")
                Menu {
                    Button("最近更新") { state.sort = "recent" }
                    Button("手动排序") { state.sort = "manual" }
                } label: {
                    Label("排序", systemImage: "arrow.up.arrow.down").font(FishFont.meta)
                }
                .menuStyle(.borderlessButton)
                .fixedSize()
                .help("排序方式")
                Button("归档全部") {
                    Task { await model.archiveAllSessions() }
                }
                .font(FishFont.meta)
                .buttonStyle(.borderless)
                .help("归档所有未归档会话")
                Spacer()
                Button {
                    Task { await model.refreshAll() }
                } label: {
                    Image(systemName: "arrow.clockwise").font(FishFont.meta)
                }
                .buttonStyle(.borderless)
                .help("刷新会话")
            }
            .padding(.horizontal, 10).padding(.bottom, 7)
            Divider()

            ScrollView {
                VStack(alignment: .leading, spacing: 8) {
                    sidebarContent
                }
                .padding(.horizontal, 8)
                .padding(.vertical, 9)
            }
        }
        .background(Color(nsColor: .windowBackgroundColor))
    }

    private var allSessions: [SessionRow] {
        model.sessions + model.archivedSessions
    }

    private var filteredSessions: [SessionRow] {
        let needle = state.query.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let base: [SessionRow]
        switch state.filter {
        case "pinned":
            base = model.sessions.filter { ($0.pinned ?? false) }
        case "unread":
            base = allSessions.filter { ($0.unread ?? false) && !($0.archived ?? false) }
        case "archived":
            base = model.archivedSessions
        default:
            base = model.sessions
        }
        let filtered: [SessionRow]
        if needle.isEmpty {
            filtered = base
        } else {
            filtered = base.filter { row in
                sessionDisplayTitle(row).lowercased().contains(needle)
                    || (row.agent ?? "").lowercased().contains(needle)
                    || (row.model ?? "").lowercased().contains(needle)
                    || (row.cwd ?? "").lowercased().contains(needle)
                    || row.id.lowercased().contains(needle)
            }
        }
        if state.sort == "manual" { return filtered }
        return filtered.sorted { lhs, rhs in
            if (lhs.pinned ?? false) != (rhs.pinned ?? false) { return (lhs.pinned ?? false) }
            return (lhs.updated_at ?? "") > (rhs.updated_at ?? "")
        }
    }

    private var groupedSessions: [(String, [SessionRow])] {
        let rows = filteredSessions
        if state.grouping == "single" { return [("会话", rows)] }
        let grouped = Dictionary(grouping: rows) { row in
            (row.workspace_id?.isEmpty == false) ? (row.workspace_id ?? "当前目录") : "当前目录"
        }
        return grouped.keys.sorted().map { ($0, grouped[$0] ?? []) }
    }

    @ViewBuilder private var sidebarContent: some View {
        let rows = filteredSessions
        let needle = state.query.trimmingCharacters(in: .whitespacesAndNewlines)

        if state.filter == "archived" {
            sectionHeader("已归档会话", count: rows.count)
            if rows.isEmpty {
                emptyLabel(needle.isEmpty ? "暂无会话" : "没有会话匹配“\(needle)”。")
            } else {
                ForEach(rows) { session in
                    SessionSidebarRow(session: session, state: state)
                }
            }
        } else if state.filter == "unread" {
            sectionHeader("未读", count: rows.count)
            if rows.isEmpty {
                emptyLabel(needle.isEmpty ? "没有会话符合这些筛选条件" : "没有会话匹配“\(needle)”。")
            } else {
                ForEach(rows) { session in
                    SessionSidebarRow(session: session, state: state)
                }
            }
        } else if state.filter == "pinned" {
            sectionHeader("已置顶", count: rows.count)
            if rows.isEmpty {
                emptyLabel(needle.isEmpty ? "暂无已置顶会话" : "没有会话匹配“\(needle)”。")
            } else {
                ForEach(rows) { session in
                    SessionSidebarRow(session: session, state: state)
                }
            }
        } else if state.grouping != "single" {
            if rows.isEmpty {
                emptyLabel(needle.isEmpty ? "暂无会话" : "没有会话匹配“\(needle)”。")
            } else {
                ForEach(groupedSessions, id: \.0) { group in
                    sectionHeader(group.0, count: group.1.count)
                    ForEach(group.1) { session in
                        SessionSidebarRow(session: session, state: state)
                    }
                }
            }
        } else {
            let pinned = rows.filter { $0.pinned ?? false }
            let recent = rows.filter { !($0.pinned ?? false) }
            if !pinned.isEmpty {
                sectionHeader("已置顶", count: pinned.count)
                ForEach(pinned) { session in
                    SessionSidebarRow(session: session, state: state)
                }
            }
            if !recent.isEmpty {
                sectionHeader("会话", count: recent.count)
                ForEach(recent) { session in
                    SessionSidebarRow(session: session, state: state)
                }
            }
            if rows.isEmpty {
                emptyLabel(needle.isEmpty ? "暂无会话" : "没有会话匹配“\(needle)”。")
            } else if !pinned.isEmpty && recent.isEmpty && needle.isEmpty {
                Text("这里的全部已置顶。取消置顶某个对话即可在最近中显示。")
                    .font(FishFont.meta).foregroundStyle(.secondary)
                    .padding(.horizontal, 4).padding(.top, 2)
            }
        }
    }

    private func sectionHeader(_ title: String, count: Int) -> some View {
        HStack(spacing: 6) {
            Text(title).font(FishFont.meta).fontWeight(.semibold).foregroundStyle(.secondary)
            Text("\(count)").font(FishFont.meta).foregroundStyle(.secondary)
            Spacer()
        }
        .padding(.horizontal, 4).padding(.top, 4)
    }

    private func emptyLabel(_ text: String) -> some View {
        Text(text).font(FishFont.meta).foregroundStyle(.secondary)
            .padding(.horizontal, 4).padding(.vertical, 6)
            .frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct SessionSidebarRow: View {
    @EnvironmentObject var model: AppModel
    let session: SessionRow
    @ObservedObject var state: SessionSidebarState

    private var selected: Bool { model.currentSessionId == session.id }
    private var title: String { sessionDisplayTitle(session) }
    private var age: String { sessionAgeLabel(session.updated_at ?? session.created_at) }

    var body: some View {
        HStack(spacing: 5) {
            if let color = SessionColorPalette.color(for: session.color) {
                RoundedRectangle(cornerRadius: 2).fill(color).frame(width: 3, height: 30)
            }
            Button {
                Task { await model.openSession(session.id) }
            } label: {
                HStack(spacing: 5) {
                    if session.pinned ?? false {
                        Image(systemName: "pin.fill").font(FishFont.meta)
                            .foregroundStyle(.secondary)
                    }
                    VStack(alignment: .leading, spacing: 1) {
                        Text(title)
                            .font(FishFont.compact)
                            .fontWeight(selected || (session.unread ?? false) ? .semibold : .regular)
                            .lineLimit(1)
                        HStack(spacing: 4) {
                            if !age.isEmpty {
                                Text(age).font(FishFont.meta).foregroundStyle(.secondary)
                            }
                            if let agent = session.agent, !agent.isEmpty {
                                Text("· \(agent)").font(FishFont.meta).foregroundStyle(.secondary)
                                    .lineLimit(1)
                            }
                        }
                    }
                    Spacer(minLength: 2)
                    if session.unread ?? false {
                        Circle().fill(Color.accentColor).frame(width: 6, height: 6)
                            .help("未读")
                    }
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .help(title)
            Menu {
                SessionMenuContent(session: session, state: state)
            } label: {
                Image(systemName: "ellipsis").font(FishFont.meta)
                    .frame(width: 18, height: 18)
            }
            .menuStyle(.borderlessButton)
            .fixedSize()
            .help("会话操作 \(title)")
            .accessibilityLabel("会话操作")
        }
        .padding(.vertical, 5).padding(.horizontal, 6)
        .background(RoundedRectangle(cornerRadius: 7)
            .fill(selected ? Color.accentColor.opacity(0.14) : Color.clear))
        .contextMenu {
            SessionMenuContent(session: session, state: state)
        }
        .draggable(session.id)
    }
}
