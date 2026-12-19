import SwiftUI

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
