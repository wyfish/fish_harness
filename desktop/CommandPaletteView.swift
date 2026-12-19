import SwiftUI

@MainActor
final class PaletteState: ObservableObject {
    @Published var query = ""
    @Published var index = 0
}

struct PaletteItem: Identifiable {
    let id: String
    let title: String
    let detail: String
    let icon: String
    let run: () -> Void
}

struct CommandPaletteView: View {
    @EnvironmentObject var model: AppModel
    @StateObject private var state = PaletteState()

    private static let settingsEntries: [(String, AppSection, String)] = [
        ("设置 · 模型与提供商", .models, "当前模型、提供商连接、API Key 与目录"),
        ("设置 · 外观与键位", .appearance, "主题、界面字号、界面模式与快捷键"),
        ("设置 · 配置", .config, "上下文、压缩、记忆、工具权限与诊断"),
        ("设置 · 连接", .connections, "应用、消息平台与 MCP 连接"),
        ("设置 · 技能与插件", .market, "已安装技能与插件、Git 安装"),
        ("设置 · 智能体", .agents, "智能体分区、人设与能力"),
        ("设置 · 技能", .skills, "技能、Taps 与审计"),
        ("设置 · 插件", .plugins, "插件启用、禁用与清单"),
        ("设置 · MCP 服务", .mcp, "stdio 与 HTTP 模型上下文协议服务器"),
        ("设置 · 网关", .gateway, "IM 网关状态、路由与配对"),
        ("设置 · 例行任务", .cron, "定时运行的提示词与脚本"),
        ("设置 · 配置档案", .profiles, "隔离的 fish 数据目录"),
        ("设置 · 工作区", .workspaces, "项目、目录分区与当前工作区"),
        ("设置 · 会话历史", .sessions, "搜索、查看与管理历史会话"),
        ("设置 · 运行概览", .overview, "运行信息、模型状态与环境总览"),
    ]

    private var allItems: [PaletteItem] {
        var items: [PaletteItem] = []
        items.append(PaletteItem(id: "action.new", title: "新建对话", detail: "操作 · 开始一个新的对话",
                                 icon: "square.and.pencil") { model.newChat() })
        if model.currentSessionId != nil {
            items.append(PaletteItem(id: "action.compact", title: "压缩当前会话", detail: "操作 · 分阶段压缩上下文",
                                     icon: "arrow.down.to.line") {
                Task { await model.compactCurrentSession() }
            })
        }
        items.append(PaletteItem(id: "action.refresh", title: "刷新全部", detail: "操作 · 重新加载后端数据",
                                 icon: "arrow.clockwise") {
            Task { await model.refreshAll() }
        })
        for section in primarySidebarSections {
            items.append(PaletteItem(id: "page.\(section.rawValue)", title: sidebarTitle(section),
                                     detail: "页面 · 前往\(sidebarTitle(section))", icon: sidebarIcon(section)) {
                model.select(section)
            })
        }
        items.append(PaletteItem(id: "page.settings", title: "设置", detail: "页面 · 设置首页",
                                 icon: "gearshape") { model.select(.settings) })
        for (title, section, detail) in Self.settingsEntries {
            items.append(PaletteItem(id: "settings.\(section.rawValue).\(title)", title: title,
                                     detail: detail, icon: "gearshape.2") { model.select(section) })
        }
        for session in model.sessions.prefix(14) {
            let title = sessionDisplayTitle(session)
            let detail = "会话 · \(session.agent?.isEmpty == false ? (session.agent ?? "") : "默认") · \(sessionAgeLabel(session.updated_at ?? session.created_at))"
            items.append(PaletteItem(id: "session.\(session.id)", title: title, detail: detail,
                                     icon: "bubble.left") {
                Task { await model.openSession(session.id) }
            })
        }
        return items
    }

    private var filteredItems: [PaletteItem] {
        let needle = state.query.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let base = needle.isEmpty ? allItems : allItems.filter {
            $0.title.lowercased().contains(needle) || $0.detail.lowercased().contains(needle)
        }
        return Array(base.prefix(80))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 8) {
                Image(systemName: "magnifyingglass").font(FishFont.ui).foregroundStyle(.secondary)
                TextField("搜索页面、会话、设置或命令…", text: $state.query)
                    .textFieldStyle(.plain)
                    .font(FishFont.ui)
                    .onSubmit { runSelected() }
                Button("关闭") { model.showCommandPalette = false }
                    .font(FishFont.meta)
                    .buttonStyle(.borderless)
                    .keyboardShortcut(.cancelAction)
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 11)
            Divider()
            ScrollViewReader { proxy in
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 2) {
                        let items = filteredItems
                        if items.isEmpty {
                            Text("没有匹配的命令或页面。")
                                .font(FishFont.ui).foregroundStyle(.secondary)
                                .padding(14)
                        }
                        ForEach(Array(items.enumerated()), id: \.element.id) { offset, item in
                            Button {
                                run(item)
                            } label: {
                                HStack(spacing: 9) {
                                    Image(systemName: item.icon)
                                        .font(FishFont.ui)
                                        .foregroundStyle(Color.accentColor)
                                        .frame(width: 20)
                                    VStack(alignment: .leading, spacing: 1) {
                                        Text(item.title).font(FishFont.ui).lineLimit(1)
                                        Text(item.detail).font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                                    }
                                    Spacer()
                                }
                                .padding(.horizontal, 10)
                                .padding(.vertical, 6)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .background(RoundedRectangle(cornerRadius: 6)
                                    .fill(offset == state.index ? Color.accentColor.opacity(0.14) : Color.clear))
                                .contentShape(Rectangle())
                            }
                            .buttonStyle(.plain)
                            .id("palette-\(item.id)")
                            .help(item.title)
                        }
                    }
                    .padding(6)
                }
                .onChange(of: state.query) { _ in state.index = 0 }
            }
            Divider()
            HStack {
                Text("输入搜索 · Enter 执行 · Esc 关闭").font(FishFont.meta).foregroundStyle(.secondary)
                Spacer()
                Text("\(filteredItems.count) 项").font(FishFont.meta).foregroundStyle(.secondary)
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 7)
        }
        .frame(width: 580, height: 440)
        .background(Color(nsColor: .windowBackgroundColor))
        .onMoveCommand { direction in
            let count = filteredItems.count
            guard count > 0 else { return }
            if direction == .down { state.index = min(count - 1, state.index + 1) }
            if direction == .up { state.index = max(0, state.index - 1) }
        }
    }

    private func runSelected() {
        let items = filteredItems
        guard !items.isEmpty else { return }
        run(items[min(state.index, items.count - 1)])
    }

    private func run(_ item: PaletteItem) {
        model.showCommandPalette = false
        item.run()
    }
}
