import SwiftUI
import AppKit

// MARK: - 连接（Hermes Connections parity）

struct ConnectionsView: View {
    @EnvironmentObject var model: AppModel

    private var providerNames: [String] { model.providers.keys.sorted() }

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("连接", subtitle: "Fish 可以为你使用的应用和工具。") {
                HStack(spacing: 8) {
                    Button("打开 MCP 设置") { model.select(.mcp) }
                    Button("模型与提供商") { model.select(.models) }
                }
            }
            Divider()
            ScrollView {
                VStack(alignment: .leading, spacing: 22) {
                    VStack(alignment: .leading, spacing: 8) {
                        Text("已连接").font(FishFont.section)
                        if model.mcpServers.isEmpty && providerNames.isEmpty {
                            Text("尚未配置连接。可从下方推荐连接或打开 MCP / 模型设置添加。")
                                .font(FishFont.ui).foregroundStyle(.secondary)
                        }
                        ForEach(model.mcpServers) { server in
                            HStack(alignment: .top, spacing: 10) {
                                Image(systemName: "cable.connector")
                                    .foregroundStyle(Color.accentColor).frame(width: 22)
                                VStack(alignment: .leading, spacing: 2) {
                                    HStack(spacing: 6) {
                                        Text(server.name).font(FishFont.ui).fontWeight(.medium)
                                        Badge(text: server.enabled == true ? "已连接" : "已暂停",
                                              color: server.enabled == true ? .green : .secondary)
                                    }
                                    Text("MCP · \(server.transport ?? "stdio") · \(server.command ?? server.url ?? "—")")
                                        .font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                                }
                                Spacer()
                                Button("管理") { model.select(.mcp) }.font(FishFont.meta)
                            }
                            .padding(12)
                            .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
                        }
                        ForEach(providerNames, id: \.self) { name in
                            if let provider = model.providers[name] {
                                HStack(alignment: .top, spacing: 10) {
                                    Image(systemName: "cpu")
                                        .foregroundStyle(Color.accentColor).frame(width: 22)
                                    VStack(alignment: .leading, spacing: 2) {
                                        HStack(spacing: 6) {
                                            Text(name).font(FishFont.ui).fontWeight(.medium)
                                            Badge(text: provider.key_status?.configured == true ? "密钥已设置" : "缺少密钥",
                                                  color: provider.key_status?.configured == true ? .green : .orange)
                                        }
                                        Text("模型提供商 · \(provider.transport ?? provider.api_mode ?? "chat_completions") · \(provider.base_url ?? "—")")
                                            .font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                                        Text("模型 \(provider.models_count ?? (provider.models ?? []).count) 个 · 默认 \(provider.default_model ?? "—") · 密钥变量 \(provider.key_env ?? "—")")
                                            .font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                                    }
                                    Spacer()
                                    Button("管理") { model.select(.models) }.font(FishFont.meta)
                                }
                                .padding(12)
                                .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
                            }
                        }
                    }

                    VStack(alignment: .leading, spacing: 8) {
                        Text("推荐连接").font(FishFont.section)
                        Text("为 Fish 添加可用的工具与服务。").font(FishFont.meta).foregroundStyle(.secondary)
                        LazyVGrid(columns: [GridItem(.adaptive(minimum: 260), spacing: 12)], spacing: 12) {
                            recommendationCard(icon: "cable.connector", title: "MCP 服务器（stdio / HTTP）",
                                               desc: "接入外部工具与数据源，管理启用状态与连接测试。", section: .mcp)
                            recommendationCard(icon: "cpu", title: "模型提供商与 API 密钥",
                                               desc: "配置 OpenAI 兼容提供商、模型列表与默认模型。", section: .models)
                            recommendationCard(icon: "antenna.radiowaves.left.and.right", title: "网关与配对",
                                               desc: "查看 IM 网关状态、路由与配对审批。", section: .gateway)
                            recommendationCard(icon: "folder", title: "工作区文件夹",
                                               desc: "为项目和对话绑定本地文件夹。", section: .workspaces)
                        }
                    }

                    VStack(alignment: .leading, spacing: 6) {
                        Text("AI 账户与密钥").font(FishFont.section)
                        Text("由所有智能体共享，在设置中统一管理。").font(FishFont.meta).foregroundStyle(.secondary)
                        Button("打开模型与提供商设置") { model.select(.models) }
                            .font(FishFont.meta)
                    }
                }
                .padding(24)
                .frame(maxWidth: 980, alignment: .leading)
            }
        }
    }

    private func recommendationCard(icon: String, title: String, desc: String, section: AppSection) -> some View {
        Button {
            model.select(section)
        } label: {
            HStack(alignment: .top, spacing: 10) {
                Image(systemName: icon).foregroundStyle(Color.accentColor).frame(width: 22)
                VStack(alignment: .leading, spacing: 3) {
                    Text(title).font(FishFont.ui).fontWeight(.medium)
                    Text(desc).font(FishFont.meta).foregroundStyle(.secondary)
                        .multilineTextAlignment(.leading)
                }
                Spacer(minLength: 0)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
        }
        .buttonStyle(.plain)
    }
}

// MARK: - 技能与插件

final class MarketState: ObservableObject {
    @Published var installKind = "skill"
    @Published var installSource = ""
    @Published var query = ""
}

struct MarketView: View {
    @EnvironmentObject var model: AppModel
    @StateObject private var state = MarketState()

    private var installedSkills: [SkillEntry] {
        model.skills.filter { $0.source == nil || $0.source == "installed" }
    }

    private var filteredSkills: [SkillEntry] {
        let needle = state.query.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if needle.isEmpty { return installedSkills }
        return installedSkills.filter {
            $0.name.lowercased().contains(needle) || ($0.description ?? "").lowercased().contains(needle)
        }
    }

    private var filteredPlugins: [PluginRow] {
        let needle = state.query.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if needle.isEmpty { return model.plugins }
        return model.plugins.filter { $0.name.lowercased().contains(needle) || ($0.path ?? "").lowercased().contains(needle) }
    }

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("技能与插件", subtitle: "管理已安装的技能与插件：支持从 Git、文件夹或 zip 安装，启用、更新与卸载。") {
                Button("刷新") { Task { await model.refreshAll() } }
            }
            Divider()
            VStack(alignment: .leading, spacing: 10) {
                HStack(spacing: 8) {
                    HStack(spacing: 6) {
                        Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                        TextField("搜索技能与插件", text: $state.query)
                            .textFieldStyle(.plain)
                            .font(FishFont.ui)
                    }
                    .padding(8)
                    .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.12)))
                    Text("共 \(filteredSkills.count) 个技能 · \(filteredPlugins.count) 个插件")
                        .font(FishFont.meta).foregroundStyle(.secondary)
                    Spacer()
                }
                VStack(alignment: .leading, spacing: 8) {
                    HStack(spacing: 8) {
                        Picker("安装类型", selection: $state.installKind) {
                            Text("技能").tag("skill")
                            Text("插件").tag("plugin")
                        }
                        .pickerStyle(.segmented)
                        .labelsHidden()
                        .frame(width: 140)
                        TextField("Git 仓库地址（https://… .git 或 git+…，可加 #分支）或本地路径", text: $state.installSource)
                            .textFieldStyle(.roundedBorder)
                            .font(FishFont.ui)
                        Button(state.installKind == "skill" ? "从 Git 安装技能" : "从 Git 安装插件") {
                            installFromSource()
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(state.installSource.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                    }
                    HStack(spacing: 8) {
                        Button("从文件夹安装技能…") { chooseAndInstall(kind: "skill", directories: true) }
                        Button("从 zip 安装技能…") { chooseAndInstall(kind: "skill", directories: false) }
                        Button("从文件夹安装插件…") { chooseAndInstall(kind: "plugin", directories: true) }
                        Button("从 zip 安装插件…") { chooseAndInstall(kind: "plugin", directories: false) }
                        Spacer()
                        Button("打开完整技能管理") { model.select(.skills) }.font(FishFont.meta)
                        Button("打开完整插件管理") { model.select(.plugins) }.font(FishFont.meta)
                    }
                    Text("从 Git 安装会浅克隆仓库（git clone --depth 1），技能需包含 SKILL.md，插件需包含 plugin.json 或 plugin.yaml。")
                        .font(FishFont.meta).foregroundStyle(.secondary)
                }
                .padding(12)
                .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
            }
            .padding(.horizontal, 24)
            .padding(.vertical, 12)
            Divider()
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    VStack(alignment: .leading, spacing: 8) {
                        HStack(spacing: 8) {
                            Text("已安装技能").font(FishFont.section)
                            Badge(text: "\(filteredSkills.count)")
                            Spacer()
                        }
                        if filteredSkills.isEmpty {
                            Text("尚未安装技能，可从 Git、本地文件夹或 zip 安装。")
                                .font(FishFont.ui).foregroundStyle(.secondary)
                        }
                        ForEach(filteredSkills) { skill in skillCard(skill) }
                    }
                    VStack(alignment: .leading, spacing: 8) {
                        HStack(spacing: 8) {
                            Text("已安装插件").font(FishFont.section)
                            Badge(text: "\(filteredPlugins.count)")
                            Spacer()
                        }
                        if filteredPlugins.isEmpty {
                            Text("尚未安装插件，可从 Git、本地文件夹或 zip 安装。")
                                .font(FishFont.ui).foregroundStyle(.secondary)
                        }
                        ForEach(filteredPlugins) { plugin in pluginCard(plugin) }
                    }
                }
                .padding(24)
                .frame(maxWidth: 1000, alignment: .leading)
            }
        }
    }

    private func pluginCard(_ plugin: PluginRow) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: "puzzlepiece.extension")
                .foregroundStyle(Color.accentColor).frame(width: 22)
            VStack(alignment: .leading, spacing: 3) {
                HStack(spacing: 6) {
                    Text(plugin.name).font(FishFont.ui).fontWeight(.medium)
                    Badge(text: plugin.enabled == true ? "已启用" : "已禁用",
                          color: plugin.enabled == true ? .green : .secondary)
                }
                Text(plugin.path ?? "—").font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
            }
            Spacer()
            Button("移除", role: .destructive) { removePlugin(plugin.name) }.font(FishFont.meta)
            Toggle("", isOn: Binding(
                get: { plugin.enabled ?? false },
                set: { on in Task { await togglePlugin(plugin.name, on) } }))
                .labelsHidden().toggleStyle(.switch)
        }
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
    }

    private func skillCard(_ skill: SkillEntry) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: "book").foregroundStyle(Color.accentColor).frame(width: 22)
            VStack(alignment: .leading, spacing: 3) {
                HStack(spacing: 6) {
                    Text(skill.name).font(FishFont.ui).fontWeight(.medium)
                    if let version = skill.version, !version.isEmpty { Badge(text: "v\(version)") }
                    if let source = skill.source, source != "installed" { Badge(text: source, color: .purple) }
                }
                Text(skill.description ?? "—").font(FishFont.ui).foregroundStyle(.secondary).lineLimit(2)
                if let path = skill.path {
                    Text(path).font(FishFont.meta).foregroundStyle(.tertiary).lineLimit(1)
                }
            }
            Spacer()
            Button("更新") { updateSkill(skill.name) }.font(FishFont.meta)
            Button("卸载", role: .destructive) { uninstallSkill(skill.name) }.font(FishFont.meta)
        }
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
    }

    private func installFromSource() {
        let source = state.installSource.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !source.isEmpty else { return }
        if state.installKind == "skill" {
            installSkillSource(source)
        } else {
            installPluginSource(source)
        }
    }

    private func installSkillSource(_ source: String) {
        Task {
            do {
                try await model.client.installSkill(source: source)
                state.installSource = ""
                await model.refreshAll()
                model.flash("已安装技能：\(source)")
            } catch { model.fail(error) }
        }
    }

    private func installPluginSource(_ source: String) {
        Task {
            do {
                try await model.client.installPlugin(source: source)
                state.installSource = ""
                await model.refreshAll()
                model.flash("已安装插件：\(source)")
            } catch { model.fail(error) }
        }
    }

    private func chooseAndInstall(kind: String, directories: Bool) {
        let panel = NSOpenPanel()
        panel.title = kind == "skill" ? (directories ? "选择技能文件夹" : "选择技能 zip") : (directories ? "选择插件文件夹" : "选择插件 zip")
        panel.canChooseFiles = !directories
        panel.canChooseDirectories = directories
        panel.allowsMultipleSelection = false
        if !directories { panel.allowedFileTypes = ["zip"] }
        guard panel.runModal() == .OK, let url = panel.url else { return }
        if kind == "skill" {
            installSkillSource(url.path)
        } else {
            installPluginSource(url.path)
        }
    }

    private func togglePlugin(_ name: String, _ on: Bool) async {
        do {
            try await model.client.pluginAction(name, on ? "enable" : "disable")
            await model.refreshAll()
        } catch { model.fail(error) }
    }

    private func removePlugin(_ name: String) {
        Task {
            do { try await model.client.removePlugin(name); await model.refreshAll() }
            catch { model.fail(error) }
        }
    }

    private func updateSkill(_ name: String) {
        Task {
            do { try await model.client.updateSkill(name); await model.refreshAll() }
            catch { model.fail(error) }
        }
    }

    private func uninstallSkill(_ name: String) {
        Task {
            do { try await model.client.uninstallSkill(name); await model.refreshAll() }
            catch { model.fail(error) }
        }
    }
}

// MARK: - 资源库（图片 / 文件 / 链接）

final class LibraryState: ObservableObject {
    @Published var tab = "all"
    @Published var query = ""
}

struct LibraryView: View {
    @EnvironmentObject var model: AppModel
    @StateObject private var state = LibraryState()

    private var allImages: [LibraryItem] { filter(model.library?.images ?? []) }
    private var allFiles: [LibraryItem] { filter(model.library?.files ?? []) }
    private var allLinks: [LibraryItem] { filter(model.library?.links ?? []) }

    private func filter(_ items: [LibraryItem]) -> [LibraryItem] {
        let needle = state.query.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if needle.isEmpty { return items }
        return items.filter {
            $0.label.lowercased().contains(needle) || $0.value.lowercased().contains(needle)
                || ($0.sessionTitle ?? "").lowercased().contains(needle)
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("资源库", subtitle: "你的智能体生成或保存的图片、文件和链接，都集中在这里。") {
                Button("刷新") { Task { await model.refreshAll() } }
            }
            Divider()
            VStack(alignment: .leading, spacing: 10) {
                HStack(spacing: 8) {
                    libTab("全部", id: "all", count: allImages.count + allFiles.count + allLinks.count)
                    libTab("图片", id: "images", count: allImages.count)
                    libTab("文件", id: "files", count: allFiles.count)
                    libTab("链接", id: "links", count: allLinks.count)
                    Spacer()
                    HStack(spacing: 6) {
                        Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                        TextField("搜索资源库", text: $state.query)
                            .textFieldStyle(.plain).font(FishFont.ui)
                    }
                    .padding(7)
                    .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.12)))
                    .frame(width: 240)
                }
                if let root = model.library?.root {
                    Text("工作区：\(root)").font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                }
            }
            .padding(.horizontal, 24)
            .padding(.vertical, 12)
            Divider()
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    switch state.tab {
                    case "images":
                        imageGrid(allImages)
                    case "files":
                        fileTable(allFiles)
                    case "links":
                        linkList(allLinks)
                    default:
                        sectionTitle("图片", count: allImages.count)
                        imageGrid(Array(allImages.prefix(4)))
                        sectionTitle("文件", count: allFiles.count)
                        fileTable(Array(allFiles.prefix(8)))
                        sectionTitle("链接", count: allLinks.count)
                        linkList(Array(allLinks.prefix(8)))
                    }
                }
                .padding(24)
                .frame(maxWidth: 1080, alignment: .leading)
            }
        }
    }

    private func libTab(_ title: String, id: String, count: Int) -> some View {
        Button {
            state.tab = id
        } label: {
            Text("\(title) \(count)")
                .font(FishFont.ui)
                .fontWeight(state.tab == id ? .semibold : .regular)
                .padding(.horizontal, 12).padding(.vertical, 6)
                .background(RoundedRectangle(cornerRadius: 7).fill(state.tab == id ? Color.accentColor.opacity(0.16) : Color.clear))
        }
        .buttonStyle(.plain)
    }

    private func sectionTitle(_ title: String, count: Int) -> some View {
        HStack {
            Text(title).font(FishFont.section)
            Text("\(count)").font(FishFont.meta).foregroundStyle(.secondary)
            Spacer()
        }
    }

    @ViewBuilder
    private func imageGrid(_ items: [LibraryItem]) -> some View {
        if items.isEmpty {
            Text("暂无图片。").font(FishFont.ui).foregroundStyle(.secondary)
        } else {
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 190), spacing: 12)], spacing: 12) {
                ForEach(items) { item in
                    VStack(alignment: .leading, spacing: 6) {
                        if let path = item.path, let image = NSImage(contentsOfFile: path) {
                            Image(nsImage: image)
                                .resizable()
                                .scaledToFill()
                                .frame(height: 120)
                                .clipped()
                                .clipShape(RoundedRectangle(cornerRadius: 8))
                        } else {
                            RoundedRectangle(cornerRadius: 8)
                                .fill(Color.secondary.opacity(0.12))
                                .frame(height: 120)
                                .overlay(Image(systemName: "photo").font(.system(size: 28)).foregroundStyle(.secondary))
                        }
                        Text(item.label).font(FishFont.ui).fontWeight(.medium).lineLimit(1)
                        Text((item.dir ?? "") + (item.modified?.prefix(16).description ?? ""))
                            .font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                        Button("在访达中显示") { revealInFinder(item) }.font(FishFont.meta)
                    }
                    .padding(10)
                    .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
                }
            }
        }
    }

    @ViewBuilder
    private func fileTable(_ items: [LibraryItem]) -> some View {
        if items.isEmpty {
            Text("暂无文件。").font(FishFont.ui).foregroundStyle(.secondary)
        } else {
            VStack(spacing: 0) {
                HStack {
                    Text("名称").font(FishFont.meta).foregroundStyle(.secondary).frame(width: 220, alignment: .leading)
                    Text("路径").font(FishFont.meta).foregroundStyle(.secondary).frame(maxWidth: .infinity, alignment: .leading)
                    Text("大小").font(FishFont.meta).foregroundStyle(.secondary).frame(width: 70, alignment: .trailing)
                    Text("操作").font(FishFont.meta).foregroundStyle(.secondary).frame(width: 110, alignment: .trailing)
                }
                .padding(.vertical, 6)
                Divider()
                ForEach(items) { item in
                    HStack {
                        HStack(spacing: 6) {
                            Image(systemName: (item.kind == "image") ? "photo" : "doc").foregroundStyle(.secondary)
                            Text(item.label).font(FishFont.ui).lineLimit(1)
                        }
                        .frame(width: 220, alignment: .leading)
                        Text(item.value).font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                            .frame(maxWidth: .infinity, alignment: .leading)
                        Text(byteLabel(item.size ?? 0)).font(FishFont.meta).foregroundStyle(.secondary)
                            .frame(width: 70, alignment: .trailing)
                        Button("在访达中显示") { revealInFinder(item) }
                            .font(FishFont.meta)
                            .frame(width: 110, alignment: .trailing)
                            .disabled(item.path == nil)
                    }
                    .padding(.vertical, 6)
                    Divider()
                }
            }
            .padding(12)
            .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
        }
    }

    @ViewBuilder
    private func linkList(_ items: [LibraryItem]) -> some View {
        if items.isEmpty {
            Text("暂无链接。").font(FishFont.ui).foregroundStyle(.secondary)
        } else {
            VStack(alignment: .leading, spacing: 8) {
                ForEach(items) { item in
                    HStack(alignment: .top, spacing: 8) {
                        Image(systemName: "link").foregroundStyle(Color.accentColor)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(item.value).font(FishFont.ui).lineLimit(2).textSelection(.enabled)
                            if let title = item.sessionTitle, !title.isEmpty {
                                Text("来自对话：\(title)").font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                            }
                        }
                        Spacer()
                        Button("复制") { copyLink(item.value) }.font(FishFont.meta)
                        Button("打开") { openLink(item.value) }.font(FishFont.meta)
                    }
                    .padding(10)
                    .background(RoundedRectangle(cornerRadius: 8).fill(Color(nsColor: .controlBackgroundColor)))
                }
            }
        }
    }

    private func byteLabel(_ size: Int) -> String {
        if size >= 1_048_576 { return String(format: "%.1f MB", Double(size) / 1_048_576.0) }
        if size >= 1024 { return String(format: "%.1f KB", Double(size) / 1024.0) }
        return "\(size) B"
    }

    private func revealInFinder(_ item: LibraryItem) {
        guard let path = item.path else { return }
        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
    }

    private func openLink(_ value: String) {
        if let url = URL(string: value) { NSWorkspace.shared.open(url) }
    }

    private func copyLink(_ value: String) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(value, forType: .string)
        model.flash("已复制链接")
    }
}

// MARK: - 收件箱（例行任务结果）

final class InboxState: ObservableObject {
    @Published var query = ""
}

struct InboxView: View {
    @EnvironmentObject var model: AppModel
    @StateObject private var state = InboxState()

    private var items: [InboxItem] {
        let all = model.inbox?.items ?? []
        let needle = state.query.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if needle.isEmpty { return all }
        return all.filter {
            ($0.title ?? "").lowercased().contains(needle)
                || ($0.last_error ?? "").lowercased().contains(needle)
                || ($0.schedule ?? "").lowercased().contains(needle)
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("收件箱", subtitle: "例行任务运行完成后，把结果送到这里。") {
                HStack(spacing: 8) {
                    Button("刷新") { Task { await model.refreshAll() } }
                    Button("打开例行任务") { model.select(.cron) }
                }
            }
            Divider()
            HStack {
                HStack(spacing: 6) {
                    Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                    TextField("搜索收件", text: $state.query)
                        .textFieldStyle(.plain).font(FishFont.ui)
                }
                .padding(8)
                .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.12)))
                .frame(width: 320)
                Spacer()
                if let unread = model.inbox?.unread, unread > 0 {
                    Badge(text: "\(unread) 条错误未处理", color: .red)
                }
            }
            .padding(.horizontal, 24)
            .padding(.vertical, 12)
            Divider()
            if items.isEmpty {
                VStack(spacing: 10) {
                    Image(systemName: "tray").font(.system(size: 34)).foregroundStyle(.secondary)
                    Text("暂无收件").font(FishFont.section)
                    Text("例行任务运行后，结果会出现在这里。").font(FishFont.ui).foregroundStyle(.secondary)
                    Button("打开例行任务") { model.select(.cron) }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 8) {
                        ForEach(items) { item in
                            inboxRow(item)
                        }
                    }
                    .padding(24)
                    .frame(maxWidth: 920, alignment: .leading)
                }
            }
        }
    }

    private func inboxRow(_ item: InboxItem) -> some View {
        let status = item.status ?? "scheduled"
        let isError = status == "error" || status == "failed"
        return Button {
            model.select(.cron)
        } label: {
            HStack(alignment: .top, spacing: 10) {
                Image(systemName: isError ? "exclamationmark.circle.fill" : "checkmark.circle.fill")
                    .foregroundStyle(isError ? .red : .green)
                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 6) {
                        Text(item.title ?? item.id).font(FishFont.ui).fontWeight(.medium)
                        if item.unread == true { Circle().fill(Color.red).frame(width: 7, height: 7) }
                    }
                    HStack(spacing: 8) {
                        if let schedule = item.schedule, !schedule.isEmpty {
                            Text(schedule).font(FishFont.meta).foregroundStyle(.secondary)
                        }
                        if let run = item.last_run_at, !run.isEmpty {
                            Text(String(run.prefix(19).replacingOccurrences(of: "T", with: " ")))
                                .font(FishFont.meta).foregroundStyle(.secondary)
                        }
                        Badge(text: inboxStatusLabel(status), color: isError ? .red : .green)
                    }
                    if let error = item.last_error, !error.isEmpty {
                        Text(error).font(FishFont.meta).foregroundStyle(.red).lineLimit(2)
                    }
                }
                Spacer()
                Image(systemName: "chevron.right").font(FishFont.meta).foregroundStyle(.tertiary)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
        }
        .buttonStyle(.plain)
    }

    private func inboxStatusLabel(_ status: String) -> String {
        switch status {
        case "ok", "success": return "成功"
        case "error", "failed": return "失败"
        case "paused": return "已暂停"
        case "scheduled": return "已计划"
        default: return status
        }
    }
}
