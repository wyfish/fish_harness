import SwiftUI
import AppKit

// MARK: - Right workspace panel (Overview / Files / Changes)

struct RightOverviewPanel: View {
    @EnvironmentObject var model: AppModel
    @EnvironmentObject var appearance: AppearanceStore
    @Binding var showPanel: Bool
    @StateObject private var browserState = BrowserPaneState()

    private let tabs: [(id: String, title: String, help: String)] = [
        ("overview", "概览", "切换到概览"),
        ("files", "文件", "切换到文件"),
        ("changes", "变更", "切换到变更"),
        ("terminal", "终端", "切换到终端"),
        ("browser", "浏览器", "切换到浏览器"),
        ("side", "侧栏对话", "切换到侧栏对话"),
        ("trajectory", "轨迹", "切换到轨迹"),
    ]

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 4) {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 4) {
                        ForEach(tabs, id: \.id) { tab in
                            Button {
                                model.selectWorkspaceTab(tab.id)
                            } label: {
                                Text(tab.title)
                                    .font(FishFont.ui)
                                    .fontWeight(model.workspacePanelTab == tab.id ? .semibold : .regular)
                                    .padding(.horizontal, 8)
                                    .padding(.vertical, 4)
                                    .background(RoundedRectangle(cornerRadius: 6)
                                        .fill(model.workspacePanelTab == tab.id ? Color.accentColor.opacity(0.16) : Color.clear))
                            }
                            .buttonStyle(.plain)
                            .help(tab.help)
                            .accessibilityLabel(tab.help)
                        }
                    }
                }
                Button("分屏") { model.toggleTerminalSplit() }
                    .font(FishFont.meta)
                    .buttonStyle(.borderless)
                    .help("切换终端分屏")
                Button("全屏") { model.toggleRightPanelFullScreen() }
                    .font(FishFont.meta)
                    .buttonStyle(.borderless)
                    .help(model.rightPanelFullScreen ? "恢复右侧栏宽度" : "右侧栏全屏")
                Button {
                    showPanel = false
                } label: {
                    Image(systemName: "sidebar.right").font(FishFont.meta)
                }
                .buttonStyle(.borderless)
                .help("隐藏右侧栏")
                .accessibilityLabel("隐藏右侧栏")
            }
            .padding(.horizontal, 10)
            .padding(.vertical, 9)
            Divider()
            if let error = model.workspacePanelError, model.workspacePanelTab != "overview" {
                Text(error)
                    .font(FishFont.meta)
                    .foregroundStyle(.red)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 6)
                Divider()
            }
            switch model.workspacePanelTab {
            case "files": filesPane
            case "changes": changesPane
            case "terminal": terminalPane
            case "browser": browserPane
            case "side": sidePane
            case "trajectory": trajectoryPane
            default: overviewPane
            }
        }
        .background(Color(nsColor: .windowBackgroundColor))
        .dropDestination(for: String.self) { items, _ in
            guard let id = items.first else { return false }
            Task { await model.openSessionInRightPanel(id) }
            return true
        }
        .onAppear {
            if model.workspacePanelTab == "files" && model.workspaceFiles == nil {
                Task { await model.loadWorkspaceFiles(path: "") }
            } else if model.workspacePanelTab == "changes" && model.workspaceChanges == nil {
                Task { await model.loadWorkspaceChanges() }
            } else if model.workspacePanelTab == "terminal" && model.terminalId == nil {
                Task { await model.startTerminal() }
            } else if model.workspacePanelTab == "trajectory" {
                Task { await model.loadTrajectory() }
            }
        }
    }

    // MARK: Browser / Side chat / Trajectory

    private var browserPane: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 6) {
                TextField("输入网址…", text: $browserState.urlText)
                    .textFieldStyle(.roundedBorder)
                    .font(FishFont.meta)
                Button("打开") { browserState.reloadToken += 1 }
                    .font(FishFont.meta)
            }
            .padding(.horizontal, 10).padding(.top, 8)
            BrowserPanelView(urlString: browserState.urlText, reloadToken: browserState.reloadToken)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }

    private var sidePane: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text("侧栏对话").font(FishFont.meta).foregroundStyle(.secondary)
                Spacer()
                if let sid = model.sideSessionId {
                    Text(sid).font(FishFont.mono).foregroundStyle(.tertiary).lineLimit(1)
                }
            }
            .padding(.horizontal, 10).padding(.top, 8)
            AdaptiveScrollView {
                VStack(alignment: .leading, spacing: 8) {
                    ForEach(model.sideMessages) { message in
                        VStack(alignment: .leading, spacing: 2) {
                            Text(message.role == "user" ? "你" : (message.role == "assistant" ? "Fish" : "系统"))
                                .font(FishFont.meta).foregroundStyle(.secondary)
                            Text(message.text).font(FishFont.ui).textSelection(.enabled)
                        }
                        .padding(8)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.08)))
                    }
                    if model.sideMessages.isEmpty {
                        Text("在侧栏中继续当前会话，或把左侧会话拖到这里。")
                            .font(FishFont.meta).foregroundStyle(.secondary).padding(8)
                    }
                }
                .padding(10)
            }
            HStack(spacing: 6) {
                TextField("在侧栏继续对话…", text: $model.sideInput)
                    .textFieldStyle(.roundedBorder)
                    .font(FishFont.ui)
                    .onSubmit { Task { await model.sendSideMessage() } }
                Button("发送消息") { Task { await model.sendSideMessage() } }
                    .font(FishFont.meta)
                    .disabled(model.sideBusy || model.sideInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            }
            .padding(.horizontal, 10).padding(.bottom, 8)
        }
    }

    private var trajectoryPane: some View {
        AdaptiveScrollView {
            VStack(alignment: .leading, spacing: 10) {
                HStack {
                    Text("轨迹").font(FishFont.section)
                    Spacer()
                    Button("刷新轨迹") { Task { await model.loadTrajectory() } }
                        .font(FishFont.meta)
                }
                Text("压缩摘要").font(FishFont.ui).fontWeight(.semibold)
                if model.compactionSummaries.isEmpty {
                    Text("暂无压缩摘要").font(FishFont.meta).foregroundStyle(.secondary)
                }
                ForEach(model.compactionSummaries) { item in
                    VStack(alignment: .leading, spacing: 2) {
                        Text("压缩 · \(item.engine ?? "staged")")
                            .font(FishFont.meta).foregroundStyle(.secondary)
                        Text(item.summary ?? "").font(FishFont.ui).textSelection(.enabled)
                    }
                    .padding(8)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.08)))
                }
                Divider()
                Text("事件时间线").font(FishFont.ui).fontWeight(.semibold)
                if let items = model.trajectory?.items, !items.isEmpty {
                    ForEach(items) { item in
                        VStack(alignment: .leading, spacing: 2) {
                            HStack(spacing: 6) {
                                Badge(text: item.kind ?? "event")
                                Text(item.title ?? item.type ?? "").font(FishFont.ui).fontWeight(.medium)
                            }
                            if let detail = item.detail, !detail.isEmpty {
                                Text(detail).font(FishFont.mono).foregroundStyle(.secondary).lineLimit(4)
                            }
                        }
                        .padding(6)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(RoundedRectangle(cornerRadius: 6).fill(Color.secondary.opacity(0.06)))
                    }
                } else {
                    Text("当前会话暂无轨迹。").font(FishFont.meta).foregroundStyle(.secondary)
                }
            }
            .padding(12)
        }
    }

    // MARK: Overview

    private var overviewPane: some View {
        AdaptiveScrollView {
            VStack(alignment: .leading, spacing: 14) {
                VStack(alignment: .leading, spacing: 4) {
                    Text("项目").font(FishFont.ui).foregroundStyle(.secondary)
                    Text(model.overview?.cwd ?? "—")
                        .font(FishFont.ui)
                        .textSelection(.enabled)
                        .lineLimit(2)
                    Text("模型：\(model.chatProvider.isEmpty ? "—" : model.chatProvider):\(model.chatModel)")
                        .font(FishFont.meta)
                        .foregroundStyle(.secondary)
                    if let window = model.modelsInfo?.active_context_window {
                        Text("上下文窗口：\(window) tokens")
                            .font(FishFont.meta)
                            .foregroundStyle(.secondary)
                    }
                }
                GroupBox("当前会话") {
                    VStack(alignment: .leading, spacing: 4) {
                        KeyValueRow(key: "会话", value: model.currentSessionId ?? "新对话")
                        KeyValueRow(key: "消息数", value: "\(model.messages.count)")
                        KeyValueRow(key: "推理强度", value: model.reasoningDisplayLabel(model.chatReasoningEffort))
                    }
                    .padding(4)
                }
                GroupBox("例行任务") {
                    VStack(alignment: .leading, spacing: 5) {
                        if model.cronJobs.isEmpty {
                            Text("暂无定时任务").font(FishFont.meta).foregroundStyle(.secondary)
                        } else {
                            ForEach(model.cronJobs.prefix(3)) { job in
                                HStack {
                                    Image(systemName: "clock").font(FishFont.meta).foregroundStyle(.secondary)
                                    Text(job.name ?? job.id).font(FishFont.ui).lineLimit(1)
                                    Spacer()
                                }
                            }
                        }
                        Button("管理例行任务") { model.selected = .cron }
                            .font(FishFont.meta)
                            .buttonStyle(.plain)
                            .foregroundStyle(Color.accentColor)
                    }
                    .padding(4)
                }
                GroupBox("项目") {
                    VStack(alignment: .leading, spacing: 5) {
                        Text("当前工作目录下的会话与文件会显示在这里。")
                            .font(FishFont.meta)
                            .foregroundStyle(.secondary)
                        Button("查看工作区") { model.selected = .workspaces }
                            .font(FishFont.meta)
                            .buttonStyle(.plain)
                            .foregroundStyle(Color.accentColor)
                    }
                    .padding(4)
                }
            }
            .padding(12)
        }
    }

    // MARK: Files

    private var filesPane: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 6) {
                Button {
                    let parent = model.workspaceFiles?.parent ?? ""
                    Task { await model.loadWorkspaceFiles(path: parent) }
                } label: {
                    Image(systemName: "chevron.up").font(FishFont.meta)
                }
                .buttonStyle(.borderless)
                .disabled((model.workspaceFiles?.path ?? "").isEmpty)
                .help("上一层")
                .accessibilityLabel("上一层")
                Text(model.workspaceFilesPath.isEmpty ? "工作区根目录" : model.workspaceFilesPath)
                    .font(FishFont.meta)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
                Spacer()
                Button {
                    Task { await model.loadWorkspaceFiles(path: model.workspaceFilesPath) }
                } label: {
                    Image(systemName: "arrow.clockwise").font(FishFont.meta)
                }
                .buttonStyle(.borderless)
                .help("刷新工作区")
                .accessibilityLabel("刷新工作区")
            }
            .padding(.horizontal, 10)
            .padding(.vertical, 7)
            Divider()
            if let file = model.workspaceFile {
                filePreview(file)
            } else {
                AdaptiveScrollView {
                    LazyVStack(alignment: .leading, spacing: 2) {
                        if model.workspaceFileLoading {
                            ProgressView().controlSize(.small).padding(10)
                        }
                        let entries = model.workspaceFiles?.entries ?? []
                        if entries.isEmpty && !model.workspaceFileLoading {
                            Text("此目录为空。")
                                .font(FishFont.meta)
                                .foregroundStyle(.secondary)
                                .padding(12)
                        }
                        ForEach(entries) { entry in
                            Button {
                                if entry.is_dir {
                                    Task { await model.loadWorkspaceFiles(path: entry.path) }
                                } else {
                                    Task { await model.loadWorkspaceFile(entry.path) }
                                }
                            } label: {
                                HStack(spacing: 7) {
                                    Image(systemName: entry.is_dir ? "folder.fill" : fileIcon(entry.ext ?? ""))
                                        .font(FishFont.meta)
                                        .foregroundStyle(entry.is_dir ? Color.accentColor : Color.secondary)
                                        .frame(width: 16)
                                    Text(entry.name).font(FishFont.ui).lineLimit(1)
                                    Spacer()
                                    if !entry.is_dir, let size = entry.size, size > 0 {
                                        Text(byteLabel(size)).font(FishFont.meta).foregroundStyle(.secondary)
                                    }
                                }
                                .padding(.horizontal, 8)
                                .padding(.vertical, 5)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .contentShape(Rectangle())
                            }
                            .buttonStyle(.plain)
                            .help(entry.is_dir ? "打开文件夹 \(entry.name)" : "预览文件 \(entry.name)")
                            .accessibilityLabel(entry.is_dir ? "打开文件夹 \(entry.name)" : "预览文件 \(entry.name)")
                        }
                    }
                    .padding(.vertical, 5)
                }
            }
        }
    }


    // MARK: Terminal

    private var terminalPane: some View {
        VStack(alignment: .leading, spacing: 0) {
            if !model.terminalTabs.isEmpty {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 4) {
                        ForEach(model.terminalTabs) { tab in
                            let active = model.activeTerminalId == tab.id
                            Button {
                                model.selectTerminalTab(tab.id)
                            } label: {
                                HStack(spacing: 5) {
                                    Circle()
                                        .fill(tab.alive ? Color.green : Color.secondary.opacity(0.5))
                                        .frame(width: 6, height: 6)
                                    Text(tab.title)
                                        .font(FishFont.meta)
                                        .fontWeight(active ? .semibold : .regular)
                                        .lineLimit(1)
                                }
                                .padding(.horizontal, 7)
                                .padding(.vertical, 4)
                                .background(RoundedRectangle(cornerRadius: 6)
                                    .fill(active ? Color.accentColor.opacity(0.16) : Color.clear))
                            }
                            .buttonStyle(.plain)
                            .help("切换到 \(tab.title)")
                            .accessibilityLabel("切换到 \(tab.title)")
                            .draggable(tab.id)
                            .dropDestination(for: String.self) { items, _ in
                                guard let dragged = items.first else { return false }
                                model.moveTerminalTab(draggedId: dragged, before: tab.id)
                                return true
                            }
                            .contextMenu {
                                Button("重命名 \(tab.title)") {
                                    model.beginTerminalRename(tab.id)
                                }
                                Button("关闭 \(tab.title)", role: .destructive) {
                                    Task { await model.closeTerminalTab(tab.id) }
                                }
                            }
                        }
                        Button {
                            Task { await model.addTerminal() }
                        } label: {
                            Image(systemName: "plus").font(FishFont.meta)
                        }
                        .buttonStyle(.borderless)
                        .help("新建终端")
                        .accessibilityLabel("新建终端")
                    }
                    .padding(.horizontal, 8)
                    .padding(.vertical, 5)
                }
                Divider()
            }
            ResponsiveBar {
            HStack(spacing: 6) {
                Circle()
                    .fill(model.terminalAlive ? Color.green : Color.secondary.opacity(0.5))
                    .frame(width: 7, height: 7)
                Text(model.terminalAlive ? "终端运行中" : (model.terminalTabs.isEmpty ? "未启动" : "终端已退出"))
                    .font(FishFont.meta)
                    .foregroundStyle(.secondary)
                if !model.terminalTabs.isEmpty {
                    Text(model.activeTerminalTitle)
                        .font(FishFont.meta)
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                }
                Spacer()
                Button(model.terminalSplit ? "取消分屏" : "分屏") {
                    model.toggleTerminalSplit()
                }
                .font(FishFont.meta)
                .buttonStyle(.bordered)
                .disabled(model.terminalTabs.isEmpty)
                .help("切换终端分屏")
                .accessibilityLabel("切换终端分屏")

                Button {
                    if let id = model.activeTerminalId { model.beginTerminalRename(id) }
                } label: {
                    Image(systemName: "pencil").font(FishFont.meta)
                }
                .buttonStyle(.borderless)
                .disabled(model.activeTerminalId == nil)
                .help("重命名当前终端")
                .accessibilityLabel("重命名当前终端")

                Button {
                    Task { await model.interruptTerminal() }
                } label: {
                    Image(systemName: "stop.circle").font(FishFont.meta)
                }
                .buttonStyle(.borderless)
                .disabled(!model.terminalAlive)
                .help("发送中断（Ctrl-C）")
                .accessibilityLabel("发送中断（Ctrl-C）")

                Button {
                    Task { await model.restartTerminal() }
                } label: {
                    Image(systemName: "arrow.clockwise").font(FishFont.meta)
                }
                .buttonStyle(.borderless)
                .help("重启终端")
                .accessibilityLabel("重启终端")

                Button {
                    model.clearTerminalOutput()
                } label: {
                    Image(systemName: "trash").font(FishFont.meta)
                }
                .buttonStyle(.borderless)
                .help("清空终端")
                .accessibilityLabel("清空终端")

                Button {
                    Task { await model.closeTerminal() }
                } label: {
                    Image(systemName: "xmark.circle").font(FishFont.meta)
                }
                .buttonStyle(.borderless)
                .disabled(model.terminalId == nil)
                .help("关闭终端")
                .accessibilityLabel("关闭终端")
            }
            }
            .padding(.horizontal, 10)
            .padding(.vertical, 7)
            Divider()
            if model.renameTerminalId != nil {
                ResponsiveBar {
                HStack(spacing: 6) {
                    Text("重命名终端").font(FishFont.meta).foregroundStyle(.secondary)
                    TextField("终端名称", text: $model.renameDraft)
                        .textFieldStyle(.roundedBorder)
                        .font(FishFont.meta)
                        .onSubmit { model.commitTerminalRename() }
                    Button("保存") { model.commitTerminalRename() }
                        .font(FishFont.meta)
                        .disabled(model.renameDraft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                    Button("取消") { model.cancelTerminalRename() }
                        .font(FishFont.meta)
                }
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 5)
                Divider()
            }
            if let error = model.terminalError {
                Text(error).font(FishFont.meta).foregroundStyle(.red)
                    .padding(.horizontal, 10).padding(.vertical, 5)
                Divider()
            }
            if model.terminalTabs.isEmpty {
                VStack(spacing: 8) {
                    Text("尚未启动终端").font(FishFont.ui).foregroundStyle(.secondary)
                    Text("可同时打开多个终端标签，每个标签拥有独立的持久 shell。")
                        .font(FishFont.meta).foregroundStyle(.tertiary)
                    Button("启动终端") { Task { await model.startTerminal() } }
                        .font(FishFont.ui)
                        .help("启动终端")
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else if model.terminalSplit {
                ViewThatFits(in: .horizontal) {
                    HStack(spacing: 0) {
                        terminalColumn(model.activeTerminalId, side: "左侧")
                            .frame(minWidth: 220, maxWidth: .infinity, maxHeight: .infinity)
                        Divider()
                        terminalColumn(model.splitTerminalId, side: "右侧")
                            .frame(minWidth: 220, maxWidth: .infinity, maxHeight: .infinity)
                    }
                    VStack(spacing: 0) {
                        terminalColumn(model.activeTerminalId, side: "左侧")
                            .frame(maxWidth: .infinity, maxHeight: .infinity)
                        Divider()
                        terminalColumn(model.splitTerminalId, side: "右侧")
                            .frame(maxWidth: .infinity, maxHeight: .infinity)
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                terminalColumn(model.activeTerminalId, side: nil)
            }
        }
        .task(id: model.terminalPollKey) {
            await model.pollTerminalLoop()
        }
    }

    @ViewBuilder
    private func terminalColumn(_ tabId: String?, side: String?) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            if let side = side {
                HStack(spacing: 6) {
                    if let id = tabId, let tab = model.terminalTab(id) {
                        Circle()
                            .fill(tab.alive ? Color.green : Color.secondary.opacity(0.5))
                            .frame(width: 6, height: 6)
                        Text("\(side) · \(tab.title)")
                            .font(FishFont.meta).fontWeight(.semibold).lineLimit(1)
                        Spacer()
                        if side == "右侧" {
                            Menu("选择右侧终端") {
                                ForEach(model.terminalTabs) { candidate in
                                    Button(candidate.title) { model.assignSplitTerminal(candidate.id) }
                                }
                            }
                            .font(FishFont.meta)
                            .menuStyle(.borderlessButton)
                            .fixedSize()
                            Button {
                                Task { await model.closeTerminalTab(id) }
                            } label: {
                                Image(systemName: "xmark").font(FishFont.meta)
                            }
                            .buttonStyle(.borderless)
                            .help("关闭右侧终端")
                            .accessibilityLabel("关闭右侧终端")
                        } else {
                            Menu("选择左侧终端") {
                                ForEach(model.terminalTabs) { candidate in
                                    Button(candidate.title) { model.selectTerminalTab(candidate.id) }
                                }
                            }
                            .font(FishFont.meta)
                            .menuStyle(.borderlessButton)
                            .fixedSize()
                        }
                    } else {
                        Text(side == "右侧" ? "右侧 · 未选择终端" : "左侧 · 未启动")
                            .font(FishFont.meta).foregroundStyle(.secondary)
                        Spacer()
                        if side == "右侧" {
                            Menu("选择右侧终端") {
                                ForEach(model.terminalTabs) { candidate in
                                    Button(candidate.title) { model.assignSplitTerminal(candidate.id) }
                                }
                            }
                            .font(FishFont.meta)
                            .menuStyle(.borderlessButton)
                            .fixedSize()
                        }
                    }
                }
                .padding(.horizontal, 8)
                .padding(.vertical, 5)
                Divider()
            }
            if let id = tabId, let tab = model.terminalTab(id) {
                GeometryReader { geo in
                    TerminalSurface(
                        output: tab.output,
                        styled: tab.styled,
                        alive: tab.alive,
                        fontScale: appearance.fontScale,
                        onSend: { keys in model.sendTerminalKeys(keys, tabId: id) }
                    )
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .task(id: "\(id)-\(Int(geo.size.width))-\(Int(geo.size.height))-\(appearance.fontScale)") {
                        try? await Task.sleep(nanoseconds: 120_000_000)
                        guard !Task.isCancelled else { return }
                        let scale = max(0.7, appearance.fontScale)
                        let cols = max(20, min(400, Int((geo.size.width - 20) / (7.4 * scale))))
                        let rows = max(5, min(200, Int((geo.size.height - 16) / (15.5 * scale))))
                        await model.resizeTerminal(tabId: id, cols: cols, rows: rows)
                    }
                }
                .padding(4)
            } else {
                VStack(spacing: 8) {
                    Text("选择要并排显示的终端")
                        .font(FishFont.ui).foregroundStyle(.secondary)
                    Button("新建终端") { Task { await model.startTerminal() } }
                        .font(FishFont.ui)
                        .help("新建终端")
                        .accessibilityLabel("新建终端")
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
    }

    @ViewBuilder
    private func filePreview(_ file: WorkspaceFileContent) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 6) {
                Button {
                    model.workspaceFile = nil
                } label: {
                    Image(systemName: "chevron.left").font(FishFont.meta)
                }
                .buttonStyle(.borderless)
                .help("返回文件列表")
                .accessibilityLabel("返回文件列表")
                Text(file.name ?? file.path).font(FishFont.ui).fontWeight(.semibold).lineLimit(1)
                Spacer()
                Text(byteLabel(file.size ?? 0)).font(FishFont.meta).foregroundStyle(.secondary)
            }
            .padding(.horizontal, 10)
            .padding(.vertical, 7)
            Divider()
            AdaptiveScrollView {
                VStack(alignment: .leading, spacing: 8) {
                    if file.kind == "image", let encoded = file.base64, let data = Data(base64Encoded: encoded),
                       let image = NSImage(data: data) {
                        Image(nsImage: image)
                            .resizable()
                            .aspectRatio(contentMode: .fit)
                            .frame(maxWidth: .infinity)
                    } else if file.too_large == true {
                        Text("图片过大，无法预览。").font(FishFont.meta).foregroundStyle(.secondary)
                    } else if file.kind == "binary" {
                        Text("二进制文件，无法以文本预览。").font(FishFont.meta).foregroundStyle(.secondary)
                    } else {
                        Text(file.content ?? "")
                            .font(FishFont.mono)
                            .textSelection(.enabled)
                            .fixedSize(horizontal: true, vertical: true)
                            .frame(maxWidth: .infinity, alignment: .leading)
                        if file.truncated == true {
                            Text("（预览已截断）").font(FishFont.meta).foregroundStyle(.secondary)
                        }
                    }
                }
                .padding(12)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }

    // MARK: Changes

    private var changesPane: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 6) {
                Text(model.workspaceChanges?.root ?? "当前工作目录")
                    .font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                Spacer()
                Button {
                    Task { await model.loadWorkspaceChanges() }
                } label: {
                    Image(systemName: "arrow.clockwise").font(FishFont.meta)
                }
                .buttonStyle(.borderless)
                .help("刷新变更")
                .accessibilityLabel("刷新变更")
            }
            .padding(.horizontal, 10)
            .padding(.vertical, 7)
            Divider()
            if model.workspaceChanges?.git == false {
                Text("当前目录不是 Git 仓库。")
                    .font(FishFont.meta).foregroundStyle(.secondary).padding(12)
            } else if let changes = model.workspaceChanges, changes.files.isEmpty {
                Text("工作区没有未提交的变更。")
                    .font(FishFont.meta).foregroundStyle(.secondary).padding(12)
            } else {
                AdaptiveScrollView {
                    VStack(alignment: .leading, spacing: 2) {
                        let files = model.workspaceChanges?.files ?? []
                        ForEach(files) { change in
                            Button {
                                Task { await model.loadWorkspaceDiff(change.path) }
                            } label: {
                                HStack(spacing: 6) {
                                    Text(change.status)
                                        .font(FishFont.mono)
                                        .foregroundStyle(changeColor(change.status))
                                        .frame(width: 26, alignment: .leading)
                                    Text(change.path).font(FishFont.ui).lineLimit(1)
                                    Spacer()
                                    if let add = change.additions, add > 0 {
                                        Text("+\(add)").font(FishFont.meta).foregroundStyle(.green)
                                    }
                                    if let del = change.deletions, del > 0 {
                                        Text("-\(del)").font(FishFont.meta).foregroundStyle(.red)
                                    }
                                }
                                .padding(.horizontal, 8)
                                .padding(.vertical, 5)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .background(RoundedRectangle(cornerRadius: 6)
                                    .fill(model.workspaceDiffPath == change.path ? Color.accentColor.opacity(0.14) : Color.clear))
                                .contentShape(Rectangle())
                            }
                            .buttonStyle(.plain)
                            .help("查看差异 \(change.path)")
                            .accessibilityLabel("查看差异 \(change.path)")
                        }
                        if let diff = model.workspaceDiff {
                            Divider().padding(.vertical, 6)
                            Text(diff.path).font(FishFont.meta).fontWeight(.semibold).padding(.horizontal, 8)
                            Text(diff.diff.isEmpty ? "（无差异内容）" : diff.diff)
                                .font(FishFont.mono)
                                .textSelection(.enabled)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .padding(.horizontal, 8)
                            if diff.truncated == true {
                                Text("（差异已截断）").font(FishFont.meta).foregroundStyle(.secondary)
                                    .padding(.horizontal, 8)
                            }
                        }
                    }
                    .padding(.vertical, 5)
                }
            }
        }
    }

    private func fileIcon(_ ext: String) -> String {
        switch ext.lowercased() {
        case "png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "heic": return "photo"
        case "md", "markdown", "txt", "rst": return "doc.text"
        case "swift", "py", "js", "ts", "tsx", "jsx", "go", "rs", "java", "c", "h", "cpp": return "chevron.left.forwardslash.chevron.right"
        case "json", "jsonl", "yaml", "yml", "toml", "ini", "cfg": return "gearshape"
        default: return "doc"
        }
    }

    private func byteLabel(_ size: Int) -> String {
        if size < 1024 { return "\(size) B" }
        if size < 1024 * 1024 { return String(format: "%.1f KB", Double(size) / 1024.0) }
        return String(format: "%.1f MB", Double(size) / (1024.0 * 1024.0))
    }

    private func changeColor(_ status: String) -> Color {
        if status.contains("?") { return .green }
        if status.contains("D") { return .red }
        if status.contains("A") { return .green }
        if status.contains("M") || status.contains("R") { return .orange }
        return .secondary
    }
}
