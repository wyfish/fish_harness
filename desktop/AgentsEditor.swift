import SwiftUI
import AppKit

// MARK: - Agent identity & avatar

enum AgentPalette {
    static let tokens: [(id: String, color: Color)] = [
        ("blue", Color(red: 0.29, green: 0.56, blue: 0.95)),
        ("purple", Color(red: 0.56, green: 0.42, blue: 0.93)),
        ("pink", Color(red: 0.90, green: 0.42, blue: 0.68)),
        ("orange", Color(red: 0.95, green: 0.56, blue: 0.25)),
        ("green", Color(red: 0.24, green: 0.72, blue: 0.52)),
        ("teal", Color(red: 0.18, green: 0.68, blue: 0.76)),
        ("red", Color(red: 0.88, green: 0.35, blue: 0.35)),
        ("gray", Color(red: 0.48, green: 0.51, blue: 0.58)),
    ]

    static func color(for token: String?) -> Color {
        if let token = token, let match = tokens.first(where: { $0.id == token }) {
            return match.color
        }
        return tokens.first?.color ?? .accentColor
    }

    static func autoToken(for seed: String) -> String {
        let value = seed.isEmpty ? "agent" : seed
        var hash: UInt64 = 5381
        for scalar in value.unicodeScalars {
            hash = ((hash << 5) &+ hash) &+ UInt64(scalar.value)
        }
        return tokens[Int(hash % UInt64(tokens.count))].id
    }

    static func resolve(_ picked: String?, seed: String) -> String {
        if let picked = picked, !picked.isEmpty { return picked }
        return autoToken(for: seed)
    }
}

struct AgentAvatarOrb: View {
    let label: String
    let colorToken: String?
    let size: CGFloat

    private var initial: String {
        let trimmed = label.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let first = trimmed.first else { return "?" }
        return String(first).uppercased()
    }

    var body: some View {
        ZStack {
            Circle().fill(AgentPalette.color(for: colorToken).opacity(0.9))
            Text(initial)
                .font(.system(size: max(11, size * 0.42), weight: .semibold))
                .foregroundStyle(.white)
        }
        .frame(width: size, height: size)
        .accessibilityLabel("智能体头像")
    }
}

enum AgentSlug {
    static let reserved: Set<String> = ["hermes", "test", "tmp", "root", "sudo"]

    static func slugify(_ raw: String) -> String {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty { return "" }
        var out = ""
        for ch in trimmed {
            if ch.unicodeScalars.allSatisfy({ $0.isASCII }) {
                let lower = String(ch).lowercased()
                if let scalar = lower.unicodeScalars.first,
                   CharacterSet.alphanumerics.contains(scalar) {
                    out += lower
                } else {
                    out += "-"
                }
                continue
            }
            // Fold accented Latin to ASCII; map other letters/digits to deterministic u<hex>.
            let folded = String(ch)
                .folding(options: [.diacriticInsensitive, .widthInsensitive],
                         locale: Locale(identifier: "en_US_POSIX"))
                .lowercased()
            let foldedOK = !folded.isEmpty && folded.unicodeScalars.allSatisfy { scalar in
                scalar.isASCII && CharacterSet.alphanumerics.contains(scalar)
            }
            if foldedOK {
                out += folded
            } else if ch.isLetter || ch.isNumber {
                let codepoint = ch.unicodeScalars.first?.value ?? 0
                out += "-u\(String(codepoint, radix: 16))-"
            } else {
                out += "-"
            }
        }
        while out.contains("--") { out = out.replacingOccurrences(of: "--", with: "-") }
        while out.hasPrefix("-") { out.removeFirst() }
        while out.hasSuffix("-") { out.removeLast() }
        if out.count > 48 {
            out = String(out.prefix(48))
            while out.hasSuffix("-") { out.removeLast() }
        }
        return out
    }
}

// MARK: - Editor state

enum AgentEditorMode {
    case create
    case edit(String)

    var isCreate: Bool {
        if case .create = self { return true }
        return false
    }

    var editingName: String? {
        if case .edit(let name) = self { return name }
        return nil
    }
}

@MainActor
final class AgentEditorState: ObservableObject {
    let mode: AgentEditorMode
    let initial: AgentSpec?
    @Published var configured = false

    @Published var promptName = ""
    @Published var title = ""
    @Published var description = ""
    @Published var modelName = ""
    @Published var provider = ""
    @Published var permission = "workspace-write"
    @Published var workspace = ""
    @Published var persona = ""
    @Published var disabledTools = ""
    @Published var selectedSkills: Set<String> = []
    @Published var allSkills: Set<String> = []
    @Published var selectedToolsets: Set<String> = Set(ToolsetCatalog.toolsets.map { $0.id })
    @Published var selectedMCP: Set<String> = []
    @Published var allMCP: Set<String> = []
    @Published var selectedPlugins: Set<String> = []
    @Published var allPlugins: Set<String> = []
    @Published var pickedColor = ""
    @Published var advanced = false
    @Published var advTab = "general"
    @Published var capKind = "skills"
    @Published var capFilter = ""
    @Published var createEmpty = false
    @Published var shareKeys = true
    @Published var cloneFrom = ""
    @Published var busy = false
    @Published var error: String?

    init(mode: AgentEditorMode, initial: AgentSpec?) {
        self.mode = mode
        self.initial = initial
        if let initial = initial {
            promptName = initial.label
            title = initial.display_name ?? ""
            description = initial.description ?? ""
            modelName = initial.model ?? ""
            provider = initial.provider ?? ""
            permission = initial.permission_mode ?? "workspace-write"
            workspace = initial.workspace ?? ""
            persona = initial.persona ?? ""
            disabledTools = (initial.disabled_tools ?? []).joined(separator: ", ")
            pickedColor = initial.avatar_color ?? ""
            if let toolsets = initial.toolsets { selectedToolsets = Set(toolsets) }
        }
    }

    func configure(with model: AppModel) {
        guard !configured else { return }
        configured = true
        let installedSkillNames = Set(model.skills.filter { $0.source == nil || $0.source == "installed" }.map { $0.name })
        allSkills = installedSkillNames
        let mcpNames = Set(model.mcpServers.map { $0.name })
        allMCP = mcpNames
        let pluginNames = Set(model.plugins.map { $0.name })
        allPlugins = pluginNames
        if !mode.isCreate, let initial = initial {
            if let skills = initial.skills {
                selectedSkills = Set(skills)
            } else {
                selectedSkills = installedSkillNames
            }
            if let toolsets = initial.toolsets {
                selectedToolsets = Set(toolsets)
            } else {
                selectedToolsets = Set(ToolsetCatalog.toolsets.map { $0.id })
            }
            if let mcp = initial.mcp_servers {
                selectedMCP = Set(mcp)
            } else {
                selectedMCP = mcpNames
            }
            if let plugins = initial.plugins {
                selectedPlugins = Set(plugins)
            } else {
                selectedPlugins = pluginNames
            }
        } else {
            selectedSkills = installedSkillNames
            selectedToolsets = Set(ToolsetCatalog.toolsets.map { $0.id })
            selectedMCP = mcpNames
            selectedPlugins = pluginNames
        }
    }

    var trimmedName: String { promptName.trimmingCharacters(in: .whitespacesAndNewlines) }
    var slug: String {
        if let editing = mode.editingName { return editing }
        return AgentSlug.slugify(promptName)
    }

    var effectiveTitle: String {
        let entered = trimmedName
        let explicit = title.trimmingCharacters(in: .whitespacesAndNewlines)
        if !explicit.isEmpty { return explicit }
        guard !entered.isEmpty else { return "" }
        let hasNonASCII = entered.unicodeScalars.contains { !$0.isASCII }
        return (hasNonASCII || entered != slug) ? entered : ""
    }

    var previewLabel: String {
        let label = effectiveTitle.isEmpty ? slug : effectiveTitle
        return label.isEmpty ? "agent" : label
    }

    var isReserved: Bool { AgentSlug.reserved.contains(slug) }
    var isTaken: Bool {
        guard let existing = initial else { return false }
        _ = existing
        return false
    }

    func taken(in agents: [AgentSpec]) -> Bool {
        agents.contains(where: { $0.name == slug && $0.name != mode.editingName })
    }

    var slugValid: Bool {
        guard !slug.isEmpty, slug.count <= 48 else { return false }
        return slug.range(of: "^[a-z0-9][a-z0-9_-]{0,47}$", options: .regularExpression) != nil
    }

    func canSubmit(agents: [AgentSpec]) -> Bool {
        slugValid && !isReserved && !taken(in: agents) && !busy
    }

    var colorToken: String {
        AgentPalette.resolve(pickedColor.isEmpty ? nil : pickedColor, seed: slug.isEmpty ? previewLabel : slug)
    }

    func copySettings(from agent: AgentSpec, model: AppModel) {
        provider = agent.provider ?? ""
        modelName = agent.model ?? ""
        persona = agent.persona ?? ""
        description = agent.description ?? ""
        pickedColor = agent.avatar_color ?? ""
        if let skills = agent.skills { selectedSkills = Set(skills) } else { selectedSkills = allSkills }
        selectedToolsets = Set(agent.toolsets ?? ToolsetCatalog.toolsets.map { $0.id })
        if let mcp = agent.mcp_servers { selectedMCP = Set(mcp) } else { selectedMCP = allMCP }
        if let plugins = agent.plugins { selectedPlugins = Set(plugins) } else { selectedPlugins = allPlugins }
    }

    func buildBody() -> [String: Any] {
        var body: [String: Any] = [:]
        body["name"] = slug
        body["display_name"] = effectiveTitle.isEmpty ? NSNull() : effectiveTitle
        body["description"] = description
        body["persona"] = persona
        body["model"] = modelName.isEmpty ? NSNull() : modelName
        body["provider"] = provider.isEmpty ? NSNull() : provider
        body["permission_mode"] = permission
        body["workspace"] = workspace.isEmpty ? NSNull() : workspace
        body["disabled_tools"] = disabledTools
            .split(separator: ",")
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .filter { !$0.isEmpty }
        body["avatar_color"] = colorToken

        if createEmpty {
            body["skills"] = [String]()
        } else if selectedSkills == allSkills || allSkills.isEmpty {
            body["skills"] = NSNull()
        } else {
            body["skills"] = Array(selectedSkills).sorted()
        }

        let allToolIds = Set(ToolsetCatalog.toolsets.map { $0.id })
        if selectedToolsets.isEmpty || selectedToolsets == allToolIds {
            body["toolsets"] = NSNull()
        } else {
            body["toolsets"] = Array(selectedToolsets).sorted()
        }

        if allMCP.isEmpty || selectedMCP == allMCP {
            body["mcp_servers"] = NSNull()
        } else {
            body["mcp_servers"] = Array(selectedMCP).sorted()
        }

        if allPlugins.isEmpty || selectedPlugins == allPlugins {
            body["plugins"] = NSNull()
        } else {
            body["plugins"] = Array(selectedPlugins).sorted()
        }
        return body
    }
}

// MARK: - Create / edit sheet

struct AgentEditorSheet: View {
    @EnvironmentObject var model: AppModel
    let mode: AgentEditorMode
    let initial: AgentSpec?
    let onClose: () -> Void
    @StateObject private var state: AgentEditorState

    init(mode: AgentEditorMode, initial: AgentSpec?, onClose: @escaping () -> Void) {
        self.mode = mode
        self.initial = initial
        self.onClose = onClose
        _state = StateObject(wrappedValue: AgentEditorState(mode: mode, initial: initial))
    }

    private var providers: [String] {
        let values = model.modelsInfo?.models_by_provider?.keys.map { $0 } ?? []
        var set = Set(values)
        if let p = model.modelsInfo?.provider, !p.isEmpty { set.insert(p) }
        if !state.provider.isEmpty { set.insert(state.provider) }
        return set.sorted()
    }

    private func models(for provider: String) -> [String] {
        var names: [String] = []
        if let groups = model.modelsInfo?.models_by_provider {
            if provider.isEmpty {
                names = groups.values.flatMap { $0.map { $0.id } }
            } else {
                names = (groups[provider] ?? []).map { $0.id }
            }
        } else if let list = model.modelsInfo?.list {
            names = list
        }
        if !state.modelName.isEmpty, !names.contains(state.modelName) { names.insert(state.modelName, at: 0) }
        return Array(Set(names)).sorted()
    }

    var body: some View {
        VStack(spacing: 0) {
            VStack(alignment: .leading, spacing: 4) {
                Text(mode.isCreate ? "新建智能体" : "编辑智能体").font(FishFont.title).bold()
                Text(mode.isCreate
                     ? "拥有独立记忆、技能和聊天的具名队友，可以与你的其他智能体互发消息。"
                     : "修改智能体的名称、模型与能力配置。")
                    .font(FishFont.ui).foregroundStyle(.secondary)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 22).padding(.top, 18).padding(.bottom, 12)
            Divider()
            AdaptiveScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    avatarSection
                    field("名称", hint: "@标识由此生成，例如 inbox-triage。") {
                        TextField("inbox-triage", text: $state.promptName).textFieldStyle(.roundedBorder)
                            .disabled(!mode.isCreate)
                    }
                    nameNotice
                    if mode.isCreate {
                        field("显示名称", hint: "可选。在聊天中代替名称显示。") {
                            TextField("Inbox Triage", text: $state.title).textFieldStyle(.roundedBorder)
                        }
                    } else {
                        field("显示名称", hint: "可选。在聊天中代替名称显示。") {
                            TextField("Inbox Triage", text: $state.title).textFieldStyle(.roundedBorder)
                        }
                    }
                    field("描述") {
                        ZStack(alignment: .topLeading) {
                            if state.description.isEmpty {
                                Text("这个机器人应该帮你做什么？")
                                    .font(FishFont.body).foregroundStyle(.tertiary)
                                    .padding(.top, 8).padding(.leading, 5)
                            }
                            TextEditor(text: $state.description)
                                .font(FishFont.body)
                                .frame(minHeight: 68)
                                .overlay(RoundedRectangle(cornerRadius: 6).stroke(.quaternary))
                        }
                    }
                    Button {
                        state.advanced.toggle()
                    } label: {
                        HStack(spacing: 6) {
                            Image(systemName: state.advanced ? "chevron.down" : "chevron.right")
                                .font(FishFont.meta).foregroundStyle(.secondary)
                            Text("高级").font(FishFont.ui).fontWeight(.medium)
                                .foregroundStyle(.secondary)
                            Spacer()
                        }
                    }
                    .buttonStyle(.plain)
                    .help("高级 — 模型、技能、工具集、SOUL.md")
                    if state.advanced { advancedSection }
                    if let error = state.error, !error.isEmpty {
                        Text(error).font(FishFont.ui).foregroundStyle(.red)
                            .textSelection(.enabled)
                            .padding(10)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .background(RoundedRectangle(cornerRadius: 8).fill(Color.red.opacity(0.08)))
                    }
                }
                .padding(22)
            }
            Divider()
            HStack(spacing: 8) {
                Spacer()
                Button("取消") { if !state.busy { onClose() } }
                    .disabled(state.busy)
                    .help("取消")
                Button(state.busy
                       ? (mode.isCreate ? "正在创建…" : "正在保存…")
                       : (mode.isCreate ? "创建智能体" : "保存")) {
                    Task { await submit() }
                }
                .buttonStyle(.borderedProminent)
                .disabled(!state.canSubmit(agents: model.agents))
                .help(mode.isCreate ? "创建智能体" : "保存")
            }
            .padding(.horizontal, 22).padding(.vertical, 12)
        }
        .frame(minWidth: 600, idealWidth: 640, maxWidth: 700, minHeight: 560, idealHeight: 760)
        .onAppear {
            state.configure(with: model)
            if let name = mode.editingName, state.persona.isEmpty {
                Task {
                    if let detail = try? await model.client.agent(name) {
                        if let persona = detail.persona { state.persona = persona }
                    }
                }
            }
        }
    }

    private var avatarSection: some View {
        VStack(spacing: 8) {
            AgentAvatarOrb(label: state.previewLabel, colorToken: state.colorToken, size: 56)
            Text(state.pickedColor.isEmpty ? "自动 — 由名称决定" : "已选择外观颜色")
                .font(FishFont.meta).foregroundStyle(.secondary)
            HStack(spacing: 8) {
                Button {
                    state.pickedColor = ""
                } label: {
                    Text("自动").font(FishFont.meta)
                        .padding(.horizontal, 8).padding(.vertical, 4)
                        .background(RoundedRectangle(cornerRadius: 6)
                            .fill(state.pickedColor.isEmpty ? Color.accentColor.opacity(0.2) : Color.secondary.opacity(0.12)))
                }
                .buttonStyle(.plain)
                ForEach(AgentPalette.tokens, id: \.id) { item in
                    Button {
                        state.pickedColor = item.id
                    } label: {
                        Circle().fill(item.color).frame(width: 20, height: 20)
                            .overlay(Circle().stroke(Color.primary.opacity(state.pickedColor == item.id ? 0.7 : 0), lineWidth: 2))
                    }
                    .buttonStyle(.plain)
                    .help(item.id)
                }
            }
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 2)
    }

    @ViewBuilder private var nameNotice: some View {
        if !state.slug.isEmpty {
            if state.isReserved {
                Text("“\(state.slug)”是保留名称，请换一个名称。")
                    .font(FishFont.meta).foregroundStyle(.red)
            } else if state.taken(in: model.agents) {
                Text("名为“\(state.slug)”的智能体已存在。")
                    .font(FishFont.meta).foregroundStyle(.red)
            } else if !state.slugValid {
                Text("名称需以小写字母或数字开头，仅包含小写字母、数字、- 和 _。")
                    .font(FishFont.meta).foregroundStyle(.secondary)
            } else if !state.trimmedName.isEmpty && state.trimmedName != state.slug {
                Text("@\(state.slug)").font(FishFont.meta).foregroundStyle(.secondary)
            }
        }
    }

    @ViewBuilder private var advancedSection: some View {
        VStack(alignment: .leading, spacing: 12) {
            Picker("", selection: $state.advTab) {
                Text("常规").tag("general")
                Text("能力").tag("capabilities")
            }
            .pickerStyle(.segmented).labelsHidden()

            if state.advTab == "general" {
                generalTab
            } else {
                capabilitiesTab
            }
        }
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(.quaternary))
    }

    @ViewBuilder private var generalTab: some View {
        VStack(alignment: .leading, spacing: 12) {
            if mode.isCreate {
                field("从配置档案克隆") {
                    Picker("", selection: $state.cloneFrom) {
                        Text("新配置档案（内置技能）").tag("")
                        ForEach(model.agents) { agent in
                            Text(agent.label).tag(agent.name)
                        }
                    }
                    .labelsHidden()
                    .onChange(of: state.cloneFrom) { value in
                        guard !value.isEmpty, let agent = model.agents.first(where: { $0.name == value }) else { return }
                        state.copySettings(from: agent, model: model)
                        Task {
                            if let detail = try? await model.client.agent(agent.name) {
                                if let persona = detail.persona, !persona.isEmpty { state.persona = persona }
                            }
                        }
                    }
                }
            }
            field("模型") {
                VStack(alignment: .leading, spacing: 8) {
                    Picker("提供商", selection: $state.provider) {
                        Text("继承启动时的配置档案").tag("")
                        ForEach(providers, id: \.self) { item in
                            Text(item).tag(item)
                        }
                    }
                    Picker("模型", selection: $state.modelName) {
                        Text("继承启动时的配置档案").tag("")
                        ForEach(models(for: state.provider), id: \.self) { item in
                            Text(item).tag(item)
                        }
                    }
                    .onChange(of: state.provider) { _ in
                        if !state.modelName.isEmpty && !models(for: state.provider).contains(state.modelName) {
                            state.modelName = ""
                        }
                    }
                }
            }
            HStack(spacing: 10) {
                Picker("权限模式", selection: $state.permission) {
                    ForEach(ToolsetCatalog.permissions, id: \.self) { Text($0) }
                }
                Picker("工作区", selection: $state.workspace) {
                    Text("无").tag("")
                    ForEach(model.workspaces) { ws in Text(ws.slug).tag(ws.slug) }
                }
            }
            field("SOUL.md（可选，将替换生成的人格）") {
                TextEditor(text: $state.persona)
                    .font(FishFont.mono)
                    .frame(minHeight: 100)
                    .overlay(RoundedRectangle(cornerRadius: 6).stroke(.quaternary))
            }
            field("禁用的工具（逗号分隔）") {
                TextField("例如 shell, write_file", text: $state.disabledTools)
                    .textFieldStyle(.roundedBorder)
            }
            HStack(alignment: .top, spacing: 8) {
                Toggle("与主配置档案共享密钥和账户", isOn: $state.shareKeys).disabled(true)
                Spacer()
            }
            Text("所有智能体共享当前配置的密钥与账户；Fish 不提供每个智能体独立的密钥副本。")
                .font(FishFont.meta).foregroundStyle(.secondary)
            if mode.isCreate {
                Toggle("创建空配置（跳过内置技能）", isOn: $state.createEmpty)
                    .onChange(of: state.createEmpty) { value in
                        if value { state.selectedSkills = [] }
                    }
            }
        }
    }

    private var capKinds: [(id: String, title: String)] {
        [("skills", "技能"), ("toolsets", "工具"), ("mcp", "MCP"), ("plugins", "插件")]
    }

    private func filteredSkills() -> [String] {
        let needle = state.capFilter.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        return state.allSkills.filter { needle.isEmpty || $0.lowercased().contains(needle) }.sorted()
    }

    private func filteredTools() -> [(id: String, title: String)] {
        let needle = state.capFilter.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        return ToolsetCatalog.toolsets.filter {
            needle.isEmpty || $0.id.lowercased().contains(needle) || $0.title.lowercased().contains(needle)
        }
    }

    private func filteredMCP() -> [String] {
        let needle = state.capFilter.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        return allMCPList().filter { needle.isEmpty || $0.lowercased().contains(needle) }
    }

    private func allMCPList() -> [String] {
        var names = Set(model.mcpServers.map { $0.name })
        names.formUnion(state.selectedMCP)
        return names.sorted()
    }

    private func filteredPlugins() -> [String] {
        let needle = state.capFilter.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        return allPluginList().filter { needle.isEmpty || $0.lowercased().contains(needle) }
    }

    private func allPluginList() -> [String] {
        var names = Set(model.plugins.map { $0.name })
        names.formUnion(state.selectedPlugins)
        return names.sorted()
    }

    private var capFilterPlaceholder: String {
        switch state.capKind {
        case "skills": return "筛选技能…"
        case "toolsets": return "筛选工具…"
        case "mcp": return "筛选 MCP…"
        default: return "筛选插件…"
        }
    }

    @ViewBuilder private var capabilitiesTab: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 6) {
                ForEach(capKinds, id: \.id) { kind in
                    Button(kind.title) {
                        state.capKind = kind.id
                        state.capFilter = ""
                    }
                    .buttonStyle(.plain)
                    .font(FishFont.meta)
                    .padding(.horizontal, 10).padding(.vertical, 5)
                    .background(RoundedRectangle(cornerRadius: 6)
                        .fill(state.capKind == kind.id ? Color.accentColor.opacity(0.18) : Color.secondary.opacity(0.10)))
                    .foregroundStyle(state.capKind == kind.id ? Color.accentColor : Color.primary)
                }
                Spacer()
            }
            HStack(spacing: 6) {
                Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                TextField(capFilterPlaceholder, text: $state.capFilter)
                    .textFieldStyle(.plain).font(FishFont.ui)
            }
            .padding(6)
            .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.10)))

            if state.capKind == "skills" {
                Text(state.createEmpty
                     ? "已勾选“创建空配置”，不会安装内置技能。"
                     : "未勾选的技能将在创建后禁用。")
                    .font(FishFont.meta).foregroundStyle(.secondary)
                let rows = filteredSkills()
                if rows.isEmpty {
                    Text("尚未安装技能").font(FishFont.ui).foregroundStyle(.secondary)
                } else {
                    VStack(alignment: .leading, spacing: 6) {
                        ForEach(rows, id: \.self) { name in
                            Toggle(name, isOn: binding(for: name, in: $state.selectedSkills))
                                .font(FishFont.ui)
                                .disabled(state.createEmpty)
                        }
                    }
                }
            } else if state.capKind == "toolsets" {
                Text("全部勾选或全部不选将保留默认工具集行为。")
                    .font(FishFont.meta).foregroundStyle(.secondary)
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(filteredTools(), id: \.id) { item in
                        Toggle(item.title, isOn: binding(for: item.id, in: $state.selectedToolsets))
                            .font(FishFont.ui)
                    }
                }
            } else if state.capKind == "mcp" {
                Text("已配置的服务器从主配置档案复制。可在“连接”页面添加其他服务器。")
                    .font(FishFont.meta).foregroundStyle(.secondary)
                let rows = filteredMCP()
                if rows.isEmpty {
                    Text("尚未配置 MCP 服务器").font(FishFont.ui).foregroundStyle(.secondary)
                } else {
                    VStack(alignment: .leading, spacing: 6) {
                        ForEach(rows, id: \.self) { name in
                            Toggle(name, isOn: binding(for: name, in: $state.selectedMCP))
                                .font(FishFont.ui)
                        }
                    }
                }
            } else {
                Text("勾选的插件对此智能体可用；其他已安装插件的工具将被禁用。")
                    .font(FishFont.meta).foregroundStyle(.secondary)
                let rows = filteredPlugins()
                if rows.isEmpty {
                    Text("尚无已安装插件").font(FishFont.ui).foregroundStyle(.secondary)
                } else {
                    VStack(alignment: .leading, spacing: 6) {
                        ForEach(rows, id: \.self) { name in
                            Toggle(name, isOn: binding(for: name, in: $state.selectedPlugins))
                                .font(FishFont.ui)
                        }
                    }
                }
            }
        }
    }

    private func binding(for key: String, in set: Binding<Set<String>>) -> Binding<Bool> {
        Binding(
            get: { set.wrappedValue.contains(key) },
            set: { on in
                if on { set.wrappedValue.insert(key) } else { set.wrappedValue.remove(key) }
            }
        )
    }

    private func field<Content: View>(_ label: String, hint: String? = nil,
                                      @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(label).font(FishFont.meta).fontWeight(.medium).foregroundStyle(.primary)
            content()
            if let hint = hint {
                Text(hint).font(FishFont.meta).foregroundStyle(.secondary)
            }
        }
    }

    private func submit() async {
        state.busy = true
        state.error = nil
        let body = state.buildBody()
        do {
            if case .edit(let name) = mode {
                _ = try await model.client.updateAgent(name, body)
                await model.refreshAll()
                model.flash("已更新 \(state.slug.isEmpty ? name : state.slug)")
            } else {
                let created = try await model.client.createAgent(body)
                await model.refreshAll()
                model.flash("已创建智能体“\(created.label)”")
            }
            state.busy = false
            onClose()
        } catch {
            state.busy = false
            state.error = "\(error)"
            model.fail(error)
        }
    }
}


// MARK: - Section name dialog

@MainActor
final class SectionEditorState: ObservableObject {
    @Published var name: String
    @Published var busy = false
    @Published var error: String?

    init(name: String) {
        self.name = name
    }
}

struct SectionEditorSheet: View {
    @EnvironmentObject var model: AppModel
    let mode: String
    let sectionId: String?
    let attachAgent: String?
    let onClose: () -> Void
    @StateObject private var state: SectionEditorState

    init(mode: String, sectionId: String?, initialName: String, attachAgent: String?,
         onClose: @escaping () -> Void) {
        self.mode = mode
        self.sectionId = sectionId
        self.attachAgent = attachAgent
        self.onClose = onClose
        _state = StateObject(wrappedValue: SectionEditorState(name: initialName))
    }

    private var isCreate: Bool { mode == "create" }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(isCreate ? (attachAgent == nil ? "添加分区" : "新建分区") : "重命名分区")
                .font(FishFont.title).bold()
            if isCreate {
                Text("在“客户”这样的标题下整理智能体。创建后，使用智能体的菜单将其移到这里。")
                    .font(FishFont.ui).foregroundStyle(.secondary)
            }
            VStack(alignment: .leading, spacing: 4) {
                Text("分区名称").font(FishFont.meta).fontWeight(.medium)
                TextField("例如：客户", text: $state.name)
                    .textFieldStyle(.roundedBorder)
                    .onChange(of: state.name) { value in
                        if value.count > 40 { state.name = String(value.prefix(40)) }
                    }
                    .onSubmit { if !state.name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !state.busy { Task { await submit() } } }
            }
            if let error = state.error, !error.isEmpty {
                Text(error).font(FishFont.meta).foregroundStyle(.red)
            }
            HStack {
                Spacer()
                Button("取消") { if !state.busy { onClose() } }.disabled(state.busy).help("取消")
                Button(isCreate ? "创建分区" : "保存") { Task { await submit() } }
                    .buttonStyle(.borderedProminent)
                    .help(isCreate ? "创建分区" : "保存")
                    .disabled(state.name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || state.busy)
            }
        }
        .padding(22)
        .frame(width: 420)
    }

    private func submit() async {
        let clean = state.name.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty else { return }
        state.busy = true
        state.error = nil
        do {
            if isCreate {
                let section = try await model.client.createAgentSection(clean)
                if let agent = attachAgent, !agent.isEmpty {
                    _ = try await model.client.moveAgentToSection(agent, sectionId: section.id)
                }
                await model.refreshAll()
                model.flash("已创建分区“\(section.name)”")
            } else if let id = sectionId {
                let section = try await model.client.renameAgentSection(id, clean)
                await model.refreshAll()
                model.flash("已重命名分区为“\(section.name)”")
            }
            state.busy = false
            onClose()
        } catch {
            state.busy = false
            state.error = "\(error)"
        }
    }
}
