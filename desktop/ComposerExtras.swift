import SwiftUI
import AppKit

// Composer reference syntax examples: plugin:\\(plugin.name) and session:\\(session.id)
enum ComposerModeCatalog {
    static let modes: [(id: String, label: String)] = [
        ("standard", "标准模式"),
        ("chat", "对话模式"),
        ("ptc", "PTC 模式"),
        ("minimal", "极简模式"),
        ("creator", "创造模式"),
    ]

    static let accessLabels: [String: String] = [
        "read-only": "只读",
        "workspace-write": "工作区内修改",
        "danger-full-access": "完全访问",
    ]

    static func accessLabel(_ mode: String?) -> String {
        accessLabels[mode ?? ""] ?? "工作区内修改"
    }
}

struct ComposerHistoryKeyMonitor: NSViewRepresentable {
    let enabled: Bool
    let onUp: () -> Void
    let onDown: () -> Void

    final class Coordinator {
        var monitor: Any?
        var enabled = false
        var onUp: (() -> Void)?
        var onDown: (() -> Void)?
    }

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeNSView(context: Context) -> NSView {
        let coordinator = context.coordinator
        coordinator.enabled = enabled
        coordinator.onUp = onUp
        coordinator.onDown = onDown
        coordinator.monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
            guard coordinator.enabled else { return event }
            if event.keyCode == 126 {
                coordinator.onUp?()
                return nil
            }
            if event.keyCode == 125 {
                coordinator.onDown?()
                return nil
            }
            return event
        }
        return NSView(frame: .zero)
    }

    func updateNSView(_ nsView: NSView, context: Context) {
        context.coordinator.enabled = enabled
        context.coordinator.onUp = onUp
        context.coordinator.onDown = onDown
    }

    static func dismantleNSView(_ nsView: NSView, coordinator: Coordinator) {
        if let monitor = coordinator.monitor {
            NSEvent.removeMonitor(monitor)
            coordinator.monitor = nil
        }
    }
}

struct SlashCommand: Identifiable {
    let id: String
    let title: String
    let subtitle: String
    let icon: String
}

let composerSlashCommands: [SlashCommand] = [
    SlashCommand(id: "/new", title: "新建对话", subtitle: "开始一个新的对话", icon: "square.and.pencil"),
    SlashCommand(id: "/compact", title: "压缩当前会话", subtitle: "用分阶段引擎压缩上下文", icon: "arrow.down.to.line"),
    SlashCommand(id: "/model", title: "选择模型", subtitle: "打开模型选择器", icon: "cpu"),
    SlashCommand(id: "/agent", title: "切换智能体", subtitle: "打开智能体页面", icon: "person.2"),
    SlashCommand(id: "/clear", title: "清空输入", subtitle: "清空当前草稿", icon: "xmark.circle"),
    SlashCommand(id: "/side", title: "侧栏对话", subtitle: "从当前会话派生并继续对话", icon: "sidebar.right"),
]

struct SlashCommandMenu: View {
    let commands: [SlashCommand]
    let onSelect: (SlashCommand) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack {
                Text("斜杠命令").font(FishFont.meta).foregroundStyle(.secondary)
                Spacer()
            }
            .padding(.horizontal, 8).padding(.top, 5)
            ForEach(commands.prefix(6)) { command in
                Button {
                    onSelect(command)
                } label: {
                    HStack(spacing: 8) {
                        Image(systemName: command.icon).font(FishFont.meta).frame(width: 16)
                        Text(command.id).font(FishFont.mono)
                        Text(command.title).font(FishFont.ui)
                        Spacer()
                        Text(command.subtitle).font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                    }
                    .padding(.horizontal, 8)
                    .padding(.vertical, 5)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .help("执行 \(command.id) \(command.title)")
            }
        }
        .padding(.bottom, 5)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.secondary.opacity(0.08)))
    }
}

struct AtFileMenu: View {
    let entries: [WorkspaceEntry]
    let query: String
    let onSelect: (WorkspaceEntry) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack {
                Text("引用工作区文件").font(FishFont.meta).foregroundStyle(.secondary)
                Spacer()
            }
            .padding(.horizontal, 8).padding(.top, 5)
            ForEach(entries.prefix(8)) { entry in
                Button {
                    onSelect(entry)
                } label: {
                    HStack(spacing: 8) {
                        Image(systemName: entry.is_dir ? "folder" : "doc")
                            .font(FishFont.meta).frame(width: 16)
                        Text(entry.path).font(FishFont.mono).lineLimit(1)
                        Spacer()
                        if entry.is_dir {
                            Text("文件夹").font(FishFont.meta).foregroundStyle(.secondary)
                        }
                    }
                    .padding(.horizontal, 8)
                    .padding(.vertical, 5)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .help("引用 \(entry.path)")
            }
        }
        .padding(.bottom, 5)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.secondary.opacity(0.08)))
    }
}


struct ApprovalCard: View {
    let approval: RunApproval
    let onDecide: (Bool) -> Void

    private var argumentsText: String {
        guard let arguments = approval.arguments, !arguments.isEmpty else { return "{}" }
        return arguments.keys.sorted().map { key in
            "\(key): \(arguments[key]?.display ?? "")"
        }.joined(separator: "\n")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            HStack(spacing: 6) {
                Image(systemName: "exclamationmark.shield").foregroundStyle(.orange)
                Text("需要审批").font(FishFont.ui).fontWeight(.semibold)
                Spacer()
                Text(approval.tool).font(FishFont.mono).foregroundStyle(.secondary)
            }
            if let reason = approval.reason, !reason.isEmpty {
                Text(reason).font(FishFont.meta).foregroundStyle(.secondary)
            }
            Text(argumentsText)
                .font(FishFont.mono)
                .textSelection(.enabled)
                .lineLimit(6)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(6)
                .background(RoundedRectangle(cornerRadius: 6).fill(Color.secondary.opacity(0.08)))
            HStack(spacing: 8) {
                Button("允许") { onDecide(true) }
                    .buttonStyle(.borderedProminent)
                    .help("允许工具调用")
                    .accessibilityLabel("允许工具调用")
                Button("拒绝") { onDecide(false) }
                    .buttonStyle(.bordered)
                    .help("拒绝工具调用")
                    .accessibilityLabel("拒绝工具调用")
                Spacer()
            }
        }
        .padding(9)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.orange.opacity(0.10)))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.orange.opacity(0.35), lineWidth: 1))
    }
}

struct ToolCallCard: View {
    let call: ChatToolCall

    private var statusText: String {
        if call.running { return "运行中…" }
        return call.isError == true ? "失败" : "完成"
    }

    private var statusColor: Color {
        if call.running { return .orange }
        return call.isError == true ? .red : .green
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(spacing: 6) {
                Image(systemName: call.running ? "hammer" : (call.isError == true ? "xmark.octagon" : "checkmark.circle"))
                    .font(FishFont.meta)
                    .foregroundStyle(statusColor)
                Text(call.name).font(FishFont.compact).fontWeight(.semibold)
                Spacer()
                Text(statusText).font(FishFont.meta).foregroundStyle(statusColor)
            }
            if !call.arguments.isEmpty {
                ScrollView(.horizontal, showsIndicators: false) {
                    Text(call.arguments)
                        .font(FishFont.mono)
                        .foregroundStyle(.secondary)
                        .lineLimit(4)
                        .textSelection(.enabled)
                        .fixedSize(horizontal: true, vertical: false)
                }
            }
            if let result = call.result, !result.isEmpty {
                ScrollView([.horizontal, .vertical]) {
                    Text(result)
                        .font(FishFont.meta)
                        .lineLimit(12)
                        .textSelection(.enabled)
                        .fixedSize(horizontal: true, vertical: true)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(6)
                }
                .frame(maxWidth: .infinity, maxHeight: 180, alignment: .leading)
                .background(RoundedRectangle(cornerRadius: 6).fill(Color.secondary.opacity(0.08)))
            }
        }
        .padding(8)
        .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.06)))
        .overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.secondary.opacity(0.18), lineWidth: 1))
        .help("工具调用 \(call.name)")
    }
}
