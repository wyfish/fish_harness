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
