import SwiftUI
import AppKit
import CoreImage
import CoreImage.CIFilterBuiltins

// MARK: - Connector brand marks & state

enum ConnectorBrand {
    private static let colors: [String: Color] = [
        "gmail": Color(red: 0.92, green: 0.26, blue: 0.20),
        "googlecalendar": Color(red: 0.26, green: 0.52, blue: 0.96),
        "googledrive": Color(red: 0.16, green: 0.65, blue: 0.35),
        "googledocs": Color(red: 0.26, green: 0.52, blue: 0.96),
        "googlesheets": Color(red: 0.13, green: 0.65, blue: 0.32),
        "googleslides": Color(red: 0.95, green: 0.70, blue: 0.15),
        "googletasks": Color(red: 0.26, green: 0.52, blue: 0.96),
        "github": Color(red: 0.16, green: 0.17, blue: 0.20),
        "gitlab": Color(red: 0.88, green: 0.30, blue: 0.13),
        "notion": Color(red: 0.10, green: 0.10, blue: 0.10),
        "slack": Color(red: 0.29, green: 0.08, blue: 0.29),
        "discord": Color(red: 0.35, green: 0.40, blue: 0.95),
        "figma": Color(red: 0.96, green: 0.32, blue: 0.20),
        "linear": Color(red: 0.36, green: 0.38, blue: 0.96),
        "stripe": Color(red: 0.39, green: 0.33, blue: 0.95),
        "shopify": Color(red: 0.37, green: 0.62, blue: 0.20),
        "sentry": Color(red: 0.22, green: 0.16, blue: 0.44),
        "vercel": Color(red: 0.08, green: 0.08, blue: 0.08),
        "cloudflare": Color(red: 0.96, green: 0.49, blue: 0.08),
        "telegram": Color(red: 0.15, green: 0.65, blue: 0.89),
        "matrix": Color(red: 0.10, green: 0.10, blue: 0.10),
        "signal": Color(red: 0.23, green: 0.46, blue: 0.94),
        "whatsapp": Color(red: 0.15, green: 0.78, blue: 0.43),
        "mattermost": Color(red: 0.00, green: 0.35, blue: 0.80),
        "bluebubbles": Color(red: 0.05, green: 0.78, blue: 0.20),
        "email": Color(red: 0.92, green: 0.26, blue: 0.20),
        "sms": Color(red: 0.96, green: 0.25, blue: 0.37),
        "webhook": Color(red: 0.44, green: 0.45, blue: 0.48),
        "teams": Color(red: 0.38, green: 0.39, blue: 0.65),
    ]

    static func color(for slug: String, seed: String? = nil) -> Color {
        let key = slug.lowercased().replacingOccurrences(of: "-", with: "")
        if let exact = colors[slug.lowercased()] { return exact }
        if let known = colors[key] { return exactOr(known, seed: seed ?? slug) }
        if let prefix = colors.first(where: { key.hasPrefix($0.key) || $0.key.hasPrefix(key) })?.value {
            return prefix
        }
        return AgentPalette.color(for: AgentPalette.autoToken(for: seed ?? slug))
    }

    private static func exactOr(_ color: Color, seed: String) -> Color { color }

    static func initials(_ name: String) -> String {
        let words = name.split(whereSeparator: { $0 == " " || $0 == "-" || $0 == "_" })
        if words.count >= 2 {
            return (String(words[0].prefix(1)) + String(words[1].prefix(1))).uppercased()
        }
        return String(name.prefix(2)).uppercased()
    }
}

struct ConnectorLogoView: View {
    let slug: String
    let name: String
    var size: CGFloat = 38

    var body: some View {
        RoundedRectangle(cornerRadius: size * 0.24)
            .fill(ConnectorBrand.color(for: slug, seed: slug).opacity(0.92))
            .frame(width: size, height: size)
            .overlay(
                Text(ConnectorBrand.initials(name))
                    .font(.system(size: max(10, size * 0.32), weight: .semibold))
                    .foregroundStyle(.white)
            )
            .accessibilityHidden(true)
    }
}

enum ConnectorStatus {
    static func label(_ state: String) -> String {
        switch state {
        case "connected": return "已连接"
        case "disabled": return "已禁用"
        case "not_configured": return "需要设置"
        case "pending_restart": return "需要重启"
        case "startup_failed": return "启动失败"
        default: return state.isEmpty ? "未知" : state
        }
    }

    static func color(_ state: String) -> Color {
        switch state {
        case "connected": return .green
        case "disabled": return .secondary
        case "not_configured", "pending_restart": return .orange
        case "startup_failed": return .red
        default: return .secondary
        }
    }

    static func tone(_ platform: MessagingPlatform) -> String {
        switch platform.state {
        case "connected": return "good"
        case "not_configured", "pending_restart": return "warn"
        case "disabled": return "muted"
        case "startup_failed": return "bad"
        default: return "muted"
        }
    }
}

struct QRCodeView: View {
    let text: String

    var body: some View {
        if let image = QRCodeView.makeImage(text) {
            Image(nsImage: image)
                .interpolation(.none)
                .resizable()
                .frame(width: 196, height: 196)
                .padding(8)
                .background(Color.white)
                .cornerRadius(8)
        } else {
            RoundedRectangle(cornerRadius: 8)
                .fill(Color.white)
                .frame(width: 212, height: 212)
                .overlay(Text("无法生成二维码").font(FishFont.meta).foregroundStyle(.secondary))
        }
    }

    static func makeImage(_ text: String) -> NSImage? {
        guard !text.isEmpty else { return nil }
        let filter = CIFilter.qrCodeGenerator()
        filter.message = Data(text.utf8)
        filter.correctionLevel = "M"
        guard let output = filter.outputImage?.transformed(by: CGAffineTransform(scaleX: 8, y: 8)) else {
            return nil
        }
        let rep = NSCIImageRep(ciImage: output)
        let image = NSImage(size: rep.size)
        image.addRepresentation(rep)
        return image
    }
}

// MARK: - Connections state

@MainActor
final class ConnectionsState: ObservableObject {
    @Published var tab = "apps"
    @Published var response: ConnectionsAppsResponse?
    @Published var platforms: [MessagingPlatform] = []
    @Published var loading = false
    @Published var loaded = false
    @Published var error: String?
    @Published var query = ""
    @Published var categoryFilter = ""
    @Published var statusFilter = "all"
    @Published var activeCategory: String?
    @Published var recommendedExpanded = false
    @Published var msgQuery = ""
    @Published var msgFilter = "all"
    @Published var selectedApp: ConnectorApp?
    @Published var selectedPlatform: MessagingPlatform?

    var accounts: [ConnectorAccount] { response?.accounts ?? [] }
    var apps: [ConnectorApp] { response?.apps ?? [] }
    var categories: [ConnectorCategory] { response?.categories ?? [] }

    func accounts(for app: ConnectorApp) -> [ConnectorAccount] {
        accounts.filter { $0.slug == app.slug }
    }

    func load(model: AppModel, force: Bool = false) async {
        if loading || (loaded && !force) { return }
        loading = true
        do {
            async let appsResult = model.client.connectionsApps()
            async let messagingResult = model.client.messagingPlatforms()
            let (appsResponse, messagingResponse) = try await (appsResult, messagingResult)
            response = appsResponse
            platforms = messagingResponse.platforms
            loaded = true
            error = nil
        } catch {
            self.error = "\(error)"
        }
        loading = false
    }

    func refreshApps(model: AppModel) async {
        do {
            response = try await model.client.connectionsApps()
            error = nil
        } catch { self.error = "\(error)" }
    }

    func refreshMessaging(model: AppModel) async {
        do {
            platforms = try await model.client.messagingPlatforms().platforms
            error = nil
        } catch { self.error = "\(error)" }
    }

    var filteredApps: [ConnectorApp] {
        let needle = query.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let connectedSlugs = Set(accounts.map { $0.slug })
        return apps.filter { app in
            if !categoryFilter.isEmpty && app.category != categoryFilter { return false }
            if statusFilter == "connected" && !connectedSlugs.contains(app.slug) { return false }
            if statusFilter == "not_connected" && connectedSlugs.contains(app.slug) { return false }
            if needle.isEmpty { return true }
            return app.name.lowercased().contains(needle)
                || app.slug.lowercased().contains(needle)
                || app.description.lowercased().contains(needle)
        }
    }

    var suggestedApps: [ConnectorApp] {
        let connectedSlugs = Set(accounts.map { $0.slug })
        return Array(filteredApps.filter { !connectedSlugs.contains($0.slug) }.prefix(4))
    }

    func categoryApps(_ category: ConnectorCategory) -> [ConnectorApp] {
        filteredApps.filter { $0.category == category.id }
    }

    var filteredPlatforms: [MessagingPlatform] {
        let needle = msgQuery.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        return platforms.filter { platform in
            if msgFilter != "all" && ConnectorStatus.tone(platform) != msgFilter { return false }
            if needle.isEmpty { return true }
            return platform.name.lowercased().contains(needle)
                || platform.id.lowercased().contains(needle)
                || platform.description.lowercased().contains(needle)
        }
    }

    func clearFilters() {
        query = ""
        categoryFilter = ""
        statusFilter = "all"
    }
}

// MARK: - Workspace view (Apps / Messaging tabs)

struct ConnectionsWorkspaceView: View {
    @EnvironmentObject var model: AppModel
    let connectedTitle: String
    let recommendedTitle: String
    @StateObject private var state = ConnectionsState()

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("连接", subtitle: "Fish 可以为你使用的应用和工具。") {
                HStack(spacing: 8) {
                    Button("添加 MCP 服务器") { model.select(.mcp) }
                        .help("添加 MCP 服务器")
                    Button("模型与提供商") { model.select(.models) }
                        .help("模型与提供商")
                }
            }
            Divider()
            tabBar
            Divider()
            if state.loading && !state.loaded {
                Spacer()
                ProgressView("加载连接…")
                Spacer()
            } else {
                Group {
                    if state.tab == "apps" { appsView } else { messagingView }
                }
            }
        }
        .task { await state.load(model: model) }
        .sheet(item: $state.selectedApp) { app in
            AppConnectionSheet(app: app, initialAccounts: state.accounts(for: app),
                               onClose: { state.selectedApp = nil },
                               onChanged: { Task { await state.refreshApps(model: model) } })
                .environmentObject(model)
        }
        .sheet(item: $state.selectedPlatform) { platform in
            MessagingPlatformSheet(platform: platform,
                                   onClose: { state.selectedPlatform = nil },
                                   onChanged: { _ in Task { await state.refreshMessaging(model: model) } })
                .environmentObject(model)
        }
    }

    private var tabBar: some View {
        HStack(spacing: 6) {
            tabButton("应用", id: "apps", count: connectedAppsCount)
            tabButton("消息平台", id: "messaging", count: configuredPlatformsCount)
            Spacer()
        }
        .padding(.horizontal, 18).padding(.vertical, 8)
    }

    private var connectedAppsCount: Int {
        Set(state.accounts.map { $0.slug }).count
    }

    private var configuredPlatformsCount: Int {
        state.platforms.filter { $0.configured }.count
    }

    private func tabButton(_ title: String, id: String, count: Int) -> some View {
        Button {
            state.tab = id
        } label: {
            HStack(spacing: 5) {
                Text(title).font(FishFont.ui).fontWeight(state.tab == id ? .semibold : .regular)
                if count > 0 {
                    Text("\(count)").font(FishFont.meta)
                        .padding(.horizontal, 5).padding(.vertical, 1)
                        .background(Capsule().fill(Color.secondary.opacity(0.15)))
                }
            }
            .padding(.horizontal, 10).padding(.vertical, 5)
            .background(RoundedRectangle(cornerRadius: 7)
                .fill(state.tab == id ? Color.accentColor.opacity(0.16) : Color.clear))
            .foregroundStyle(state.tab == id ? Color.accentColor : Color.primary)
        }
        .buttonStyle(.plain)
        .help(title)
        .accessibilityLabel(title)
    }

    // MARK: Apps tab

    @ViewBuilder private var appsView: some View {
        if let error = state.error, state.response == nil {
            errorBanner(error)
        } else {
            AdaptiveScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    if let error = state.error {
                        errorBanner(error)
                    }
                    appsToolbar
                    if let category = state.categories.first(where: { $0.id == state.activeCategory }) {
                        categoryDetail(category)
                    } else {
                        appsDirectory
                    }
                }
                .padding(22)
                .frame(maxWidth: 1180, alignment: .leading)
            }
        }
    }

    private func errorBanner(_ text: String) -> some View {
        HStack(spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                Text("无法加载连接").font(FishFont.ui).fontWeight(.medium)
                Text(text).font(FishFont.meta).foregroundStyle(.secondary).lineLimit(2)
            }
            Spacer()
            Button("重试") { Task { await state.load(model: model, force: true) } }
                .help("重试")
        }
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.red.opacity(0.08)))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.red.opacity(0.25)))
    }

    private var appsToolbar: some View {
        ResponsiveBar {
        HStack(spacing: 8) {
            HStack(spacing: 6) {
                Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                TextField("搜索连接", text: $state.query)
                    .textFieldStyle(.plain).font(FishFont.ui)
                if !state.query.isEmpty {
                    Button {
                        state.query = ""
                    } label: {
                        Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary)
                    }
                    .buttonStyle(.plain).help("清除搜索")
                }
            }
            .padding(8)
            .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.10)))
            .frame(maxWidth: 360)

            Menu {
                Button("所有类别") { state.categoryFilter = ""; state.activeCategory = nil }
                Divider()
                ForEach(state.categories) { category in
                    Button(category.name) { state.categoryFilter = category.id; state.activeCategory = nil }
                }
            } label: {
                Label(state.categoryFilter.isEmpty ? "所有类别"
                      : (state.categories.first(where: { $0.id == state.categoryFilter })?.name ?? "所有类别"),
                      systemImage: "line.3.horizontal.decrease.circle")
                    .font(FishFont.ui)
            }
            .menuStyle(.borderlessButton)
            .fixedSize()
            .help("类别")

            Menu {
                Button("全部状态") { state.statusFilter = "all" }
                Button("已连接") { state.statusFilter = "connected" }
                Button("未连接") { state.statusFilter = "not_connected" }
            } label: {
                Label(state.statusFilter == "all" ? "全部状态"
                      : (state.statusFilter == "connected" ? "已连接" : "未连接"),
                      systemImage: "checklist")
                    .font(FishFont.ui)
            }
            .menuStyle(.borderlessButton)
            .fixedSize()
            .help("状态")

            Spacer()
            Button("添加 MCP 服务器") { model.select(.mcp) }
                .help("添加 MCP 服务器")
        }
        }
    }

    @ViewBuilder private var appsDirectory: some View {
        if state.filteredApps.isEmpty {
            emptyConnections
        } else {
            connectedSection
            if !state.suggestedApps.isEmpty {
                sectionCard(title: recommendedTitle, count: nil, helpText: "推荐连接") {
                    cardRows(state.suggestedApps)
                }
            }
            ForEach(state.categories) { category in
                categorySection(category)
            }
        }
    }

    private var emptyConnections: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("没有匹配的连接").font(FishFont.ui).fontWeight(.medium)
            Text(state.query.isEmpty
                 ? "没有符合这些筛选条件的内容。清除筛选即可查看所有应用。"
                 : "没有与“\(state.query)”匹配的内容。请尝试其他搜索，或清除筛选条件。")
                .font(FishFont.meta).foregroundStyle(.secondary)
            Button("清除全部") { state.clearFilters() }
                .help("清除全部")
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(.quaternary))
    }

    private var connectedSection: some View {
        let connectedSlugs = Set(state.accounts.map { $0.slug })
        let connectedApps = state.filteredApps.filter { connectedSlugs.contains($0.slug) }
        let providerNames = model.providers.keys.sorted()
        let total = connectedApps.count + model.mcpServers.count + providerNames.count
        return VStack(alignment: .leading, spacing: 8) {
            sectionHeader(connectedTitle, count: total)
            VStack(alignment: .leading, spacing: 0) {
                if total == 0 {
                    Text("尚未连接任何应用。从下方推荐或搜索连接应用，或添加 MCP 服务器。")
                        .font(FishFont.ui).foregroundStyle(.secondary)
                        .padding(14)
                } else {
                    ForEach(Array(connectedApps.enumerated()), id: \.element.id) { _, app in
                        appRow(app)
                        if needsDividerAfterApp(app, in: connectedApps) || !model.mcpServers.isEmpty
                            || !providerNames.isEmpty {
                            Divider().padding(.leading, 56)
                        }
                    }
                    ForEach(Array(model.mcpServers.enumerated()), id: \.element.id) { index, server in
                        mcpRow(server)
                        if index < model.mcpServers.count - 1 || !providerNames.isEmpty {
                            Divider().padding(.leading, 56)
                        }
                    }
                    ForEach(Array(providerNames.enumerated()), id: \.element) { index, name in
                        providerRow(name)
                        if index < providerNames.count - 1 { Divider().padding(.leading, 56) }
                    }
                }
            }
            .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
            .overlay(RoundedRectangle(cornerRadius: 10).stroke(.quaternary))
        }
    }

    private func needsDividerAfterApp(_ app: ConnectorApp, in list: [ConnectorApp]) -> Bool {
        guard let index = list.firstIndex(where: { $0.id == app.id }) else { return false }
        return index < list.count - 1
    }

    private func mcpRow(_ server: McpServer) -> some View {
        HStack(spacing: 10) {
            Image(systemName: "cable.connector")
                .foregroundStyle(Color.accentColor).frame(width: 38, height: 38)
                .background(RoundedRectangle(cornerRadius: 9).fill(Color.accentColor.opacity(0.12)))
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
            Button("管理") { model.select(.mcp) }.font(FishFont.meta).help("管理 \(server.name)")
        }
        .padding(.horizontal, 12).padding(.vertical, 10)
    }

    private func providerRow(_ name: String) -> some View {
        let provider = model.providers[name]
        return HStack(spacing: 10) {
            Image(systemName: "cpu")
                .foregroundStyle(Color.accentColor).frame(width: 38, height: 38)
                .background(RoundedRectangle(cornerRadius: 9).fill(Color.accentColor.opacity(0.12)))
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 6) {
                    Text(name).font(FishFont.ui).fontWeight(.medium)
                    Badge(text: provider?.key_status?.configured == true ? "密钥已设置" : "缺少密钥",
                          color: provider?.key_status?.configured == true ? .green : .orange)
                }
                Text("模型提供商 · \(provider?.transport ?? provider?.api_mode ?? "chat_completions") · \(provider?.base_url ?? "—")")
                    .font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
            }
            Spacer()
            Button("管理") { model.select(.models) }.font(FishFont.meta).help("管理 \(name)")
        }
        .padding(.horizontal, 12).padding(.vertical, 10)
    }

    private func categorySection(_ category: ConnectorCategory) -> some View {
        let allInCategory = state.categoryApps(category)
        let connectedSlugs = Set(state.accounts.map { $0.slug })
        let suggestedSlugs = Set(state.suggestedApps.map { $0.slug })
        let remaining = allInCategory.filter {
            !connectedSlugs.contains($0.slug) && !suggestedSlugs.contains($0.slug)
        }
        let preview = Array(remaining.prefix(category.limit))
        return VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                Text(category.name).font(FishFont.section)
                Spacer()
                Button("查看全部 \(allInCategory.count) 个") {
                    state.activeCategory = category.id
                }
                .font(FishFont.meta)
                .help("查看全部 \(category.name)")
            }
            Text(category.subtitle).font(FishFont.meta).foregroundStyle(.secondary)
            if remaining.isEmpty {
                Text("已在上方列出")
                    .font(FishFont.ui).foregroundStyle(.secondary)
                    .padding(14)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
                    .overlay(RoundedRectangle(cornerRadius: 10).stroke(.quaternary))
            } else {
                VStack(alignment: .leading, spacing: 0) {
                    ForEach(Array(preview.enumerated()), id: \.element.id) { index, app in
                        appRow(app)
                        if index < preview.count - 1 { Divider().padding(.leading, 56) }
                    }
                }
                .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
                .overlay(RoundedRectangle(cornerRadius: 10).stroke(.quaternary))
            }
        }
    }

    private func categoryDetail(_ category: ConnectorCategory) -> some View {
        let apps = state.categoryApps(category)
        return VStack(alignment: .leading, spacing: 12) {
            Button {
                state.activeCategory = nil
            } label: {
                Label("连接", systemImage: "chevron.left").font(FishFont.ui)
            }
            .buttonStyle(.plain)
            .help("返回连接")
            Text(category.name).font(FishFont.section)
            Text(category.subtitle).font(FishFont.meta).foregroundStyle(.secondary)
            if apps.isEmpty {
                Text("没有匹配的连接").font(FishFont.ui).foregroundStyle(.secondary)
            } else {
                sectionCard(title: "\(category.name)（\(apps.count)）", count: nil, helpText: category.name) {
                    cardRows(apps)
                }
            }
        }
    }

    private func sectionHeader(_ title: String, count: Int?) -> some View {
        HStack(spacing: 8) {
            Text(title).font(FishFont.section)
            if let count = count { Badge(text: "\(count)") }
            Spacer()
        }
    }

    private func sectionCard<Content: View>(title: String, count: Int?, helpText: String,
                                            @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                Text(title).font(FishFont.section)
                if let count = count { Badge(text: "\(count)") }
                Spacer()
            }
            .help(helpText)
            content()
                .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
                .overlay(RoundedRectangle(cornerRadius: 10).stroke(.quaternary))
        }
    }

    private func cardRows(_ apps: [ConnectorApp]) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(apps.enumerated()), id: \.element.id) { index, app in
                appRow(app)
                if index < apps.count - 1 { Divider().padding(.leading, 56) }
            }
        }
    }

    private func appRow(_ app: ConnectorApp) -> some View {
        let accounts = state.accounts(for: app)
        let label = !accounts.isEmpty ? "管理" : (app.isNoSignIn ? "添加" : "连接")
        return HStack(spacing: 10) {
            Button {
                state.selectedApp = app
            } label: {
                HStack(spacing: 10) {
                    ConnectorLogoView(slug: app.slug, name: app.name, size: 38)
                    VStack(alignment: .leading, spacing: 2) {
                        HStack(spacing: 6) {
                            Text(app.name).font(FishFont.ui).fontWeight(.medium).lineLimit(1)
                            if !accounts.isEmpty {
                                Text(accounts.count > 1 ? "\(accounts.count) 个账户" : (accounts.first?.alias ?? "已连接"))
                                    .font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                            }
                        }
                        Text(app.description).font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                    }
                    Spacer(minLength: 4)
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .help("\(app.name) · \(label)")
            Button(label) {
                state.selectedApp = app
            }
            .font(FishFont.meta)
            .help("\(label) \(app.name)")
        }
        .padding(.horizontal, 12).padding(.vertical, 10)
    }

    // MARK: Messaging tab

    @ViewBuilder private var messagingView: some View {
        AdaptiveScrollView {
            VStack(alignment: .leading, spacing: 18) {
                if let error = state.error {
                    errorBanner(error)
                }
                messagingToolbar
                messagingList
            }
            .padding(22)
            .frame(maxWidth: 1180, alignment: .leading)
        }
    }

    private var messagingToolbar: some View {
        HStack(spacing: 8) {
            HStack(spacing: 6) {
                Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                TextField("搜索消息平台…", text: $state.msgQuery)
                    .textFieldStyle(.plain).font(FishFont.ui)
                if !state.msgQuery.isEmpty {
                    Button {
                        state.msgQuery = ""
                    } label: {
                        Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary)
                    }
                    .buttonStyle(.plain).help("清除搜索")
                }
            }
            .padding(8)
            .background(RoundedRectangle(cornerRadius: 8).fill(Color.secondary.opacity(0.10)))
            .frame(maxWidth: 360)
            Menu {
                Button("全部") { state.msgFilter = "all" }
                Button("已连接") { state.msgFilter = "good" }
                Button("需要设置") { state.msgFilter = "warn" }
                Button("未启用") { state.msgFilter = "muted" }
                Button("错误") { state.msgFilter = "bad" }
            } label: {
                Label(msgFilterLabel, systemImage: "line.3.horizontal.decrease.circle")
                    .font(FishFont.ui)
            }
            .menuStyle(.borderlessButton)
            .fixedSize()
            .help("筛选")
            Spacer()
        }
    }

    private var msgFilterLabel: String {
        switch state.msgFilter {
        case "good": return "已连接"
        case "warn": return "需要设置"
        case "muted": return "未启用"
        case "bad": return "错误"
        default: return "全部"
        }
    }

    @ViewBuilder private var messagingList: some View {
        let visible = state.filteredPlatforms
        let setUp = visible.filter { $0.configured }
        let notSetUp = visible.filter { !$0.configured }
        if visible.isEmpty {
            VStack(alignment: .leading, spacing: 8) {
                Text("未找到消息平台").font(FishFont.ui).fontWeight(.medium)
                Text(state.msgQuery.isEmpty
                     ? "请尝试其他搜索或筛选条件。"
                     : "没有平台与“\(state.msgQuery)”匹配。")
                    .font(FishFont.meta).foregroundStyle(.secondary)
            }
            .padding(16)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
            .overlay(RoundedRectangle(cornerRadius: 10).stroke(.quaternary))
        } else {
            if !setUp.isEmpty {
                sectionCard(title: "已设置", count: setUp.count, helpText: "已设置") {
                    VStack(alignment: .leading, spacing: 0) {
                        ForEach(Array(setUp.enumerated()), id: \.element.id) { index, platform in
                            platformRow(platform)
                            if index < setUp.count - 1 { Divider().padding(.leading, 56) }
                        }
                    }
                }
            }
            if !notSetUp.isEmpty {
                sectionCard(title: "未设置", count: notSetUp.count, helpText: "未设置") {
                    VStack(alignment: .leading, spacing: 0) {
                        ForEach(Array(notSetUp.enumerated()), id: \.element.id) { index, platform in
                            platformRow(platform)
                            if index < notSetUp.count - 1 { Divider().padding(.leading, 56) }
                        }
                    }
                }
            }
        }
    }

    private func platformRow(_ platform: MessagingPlatform) -> some View {
        let cta = platform.configured ? "管理" : "设置"
        return HStack(spacing: 10) {
            Button {
                state.selectedPlatform = platform
            } label: {
                HStack(spacing: 10) {
                    ConnectorLogoView(slug: platform.id, name: platform.name, size: 38)
                    VStack(alignment: .leading, spacing: 2) {
                        HStack(spacing: 6) {
                            Text(platform.name).font(FishFont.ui).fontWeight(.medium)
                            Badge(text: ConnectorStatus.label(platform.state),
                                  color: ConnectorStatus.color(platform.state))
                            if platform.pendingCount > 0 {
                                Badge(text: "\(platform.pendingCount) 个等待中", color: .orange)
                            }
                        }
                        Text(platform.description).font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                    }
                    Spacer(minLength: 4)
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .help("\(platform.name) · \(cta)")
            Button(cta) {
                state.selectedPlatform = platform
            }
            .font(FishFont.meta)
            .help("\(cta) \(platform.name)")
        }
        .padding(.horizontal, 12).padding(.vertical, 10)
    }
}

// MARK: - App connection sheet

@MainActor
final class AppSheetState: ObservableObject {
    @Published var accounts: [ConnectorAccount]
    @Published var alias = ""
    @Published var token = ""
    @Published var showForm = false
    @Published var busy = false
    @Published var error: String?
    @Published var editingId: String?
    @Published var editingAlias = ""
    @Published var confirmAccount: ConnectorAccount?

    init(accounts: [ConnectorAccount]) {
        self.accounts = accounts
        self.showForm = accounts.isEmpty
    }
}

struct AppConnectionSheet: View {
    @EnvironmentObject var model: AppModel
    let app: ConnectorApp
    let onClose: () -> Void
    let onChanged: () -> Void
    @StateObject private var state: AppSheetState

    init(app: ConnectorApp, initialAccounts: [ConnectorAccount], onClose: @escaping () -> Void,
         onChanged: @escaping () -> Void) {
        self.app = app
        self.onClose = onClose
        self.onChanged = onChanged
        _state = StateObject(wrappedValue: AppSheetState(accounts: initialAccounts))
    }

    private var connected: Bool { !state.accounts.isEmpty }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 10) {
                ConnectorLogoView(slug: app.slug, name: app.name, size: 46)
                VStack(alignment: .leading, spacing: 2) {
                    Text(app.name).font(FishFont.title).bold()
                    HStack(spacing: 6) {
                        Badge(text: connected ? "已连接" : "未连接", color: connected ? .green : .secondary)
                        if connected && state.accounts.count > 1 {
                            Text("\(state.accounts.count) 个账户").font(FishFont.meta).foregroundStyle(.secondary)
                        }
                    }
                }
                Spacer()
                Button("关闭") { onClose() }.help("关闭")
            }
            .padding(.horizontal, 22).padding(.top, 18).padding(.bottom, 12)
            Divider()
            AdaptiveScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    Text(app.description).font(FishFont.ui).foregroundStyle(.secondary)
                    if !connected && !app.isNoSignIn {
                        Text(app.credential_hint ?? "粘贴访问令牌完成连接。凭据仅保存在本机。")
                            .font(FishFont.meta).foregroundStyle(.secondary)
                    }
                    if !state.accounts.isEmpty { accountsSection }
                    if state.showForm || state.accounts.isEmpty { connectForm }
                    if let error = state.error, !error.isEmpty {
                        Text(error).font(FishFont.meta).foregroundStyle(.red).textSelection(.enabled)
                    }
                }
                .padding(22)
            }
        }
        .frame(minWidth: 560, idealWidth: 560, maxWidth: 560, minHeight: 380, idealHeight: 520)
        .alert("断开 \(app.name)？",
               isPresented: Binding(get: { state.confirmAccount != nil },
                                    set: { if !$0 { state.confirmAccount = nil } })) {
            Button("取消", role: .cancel) { state.confirmAccount = nil }
            Button("断开连接", role: .destructive) {
                if let account = state.confirmAccount {
                    state.confirmAccount = nil
                    Task { await disconnect(account) }
                }
            }
        } message: {
            Text("在你重新连接之前，\(app.name) 将无法在对话中使用。")
        }
    }

    private var accountsSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("账户").font(FishFont.meta).fontWeight(.medium)
            VStack(alignment: .leading, spacing: 0) {
                ForEach(state.accounts) { account in
                    VStack(alignment: .leading, spacing: 6) {
                        if state.editingId == account.id {
                            HStack(spacing: 6) {
                                TextField("账户名称", text: $state.editingAlias).textFieldStyle(.roundedBorder)
                                Button("保存") { Task { await rename(account) } }.help("保存")
                                Button("取消") { state.editingId = nil; state.editingAlias = "" }.help("取消")
                            }
                        } else {
                            HStack(spacing: 8) {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(account.alias).font(FishFont.ui).fontWeight(.medium)
                                    if let date = account.connected_at, !date.isEmpty {
                                        Text("连接于 \(date.prefix(10))").font(FishFont.meta).foregroundStyle(.secondary)
                                    }
                                }
                                Spacer()
                                Button("重命名") {
                                    state.editingId = account.id
                                    state.editingAlias = account.alias
                                }
                                .font(FishFont.meta).help("重命名")
                                Button("断开连接", role: .destructive) {
                                    state.confirmAccount = account
                                }
                                .font(FishFont.meta).help("断开连接")
                            }
                        }
                    }
                    .padding(.vertical, 8)
                    Divider()
                }
                if !state.showForm {
                    Button("+ 添加其他账户") {
                        state.alias = ""
                        state.token = ""
                        state.error = nil
                        state.showForm = true
                    }
                    .font(FishFont.meta)
                    .padding(.vertical, 8)
                    .help("+ 添加其他账户")
                }
            }
            .padding(.horizontal, 12)
            .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
            .overlay(RoundedRectangle(cornerRadius: 10).stroke(.quaternary))
        }
    }

    private var connectForm: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(state.accounts.isEmpty ? "连接 \(app.name)" : "+ 添加其他账户")
                .font(FishFont.section)
            if !app.isNoSignIn {
                VStack(alignment: .leading, spacing: 4) {
                    Text(app.credential_label ?? "访问令牌").font(FishFont.meta).fontWeight(.medium)
                    SecureField(app.credential_label ?? "访问令牌", text: $state.token)
                        .textFieldStyle(.roundedBorder)
                        .help(app.credential_label ?? "访问令牌")
                    if let hint = app.credential_hint, !hint.isEmpty {
                        Text(hint).font(FishFont.meta).foregroundStyle(.secondary)
                    }
                }
            }
            VStack(alignment: .leading, spacing: 4) {
                Text("账户名称").font(FishFont.meta).fontWeight(.medium)
                TextField(app.name, text: $state.alias).textFieldStyle(.roundedBorder)
                    .help("账户名称")
            }
            HStack(spacing: 8) {
                Button(app.isNoSignIn ? "添加" : "连接 \(app.name)") {
                    Task { await connect() }
                }
                .buttonStyle(.borderedProminent)
                .disabled(state.busy || (!app.isNoSignIn && state.token.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty))
                .help(app.isNoSignIn ? "添加" : "连接 \(app.name)")
                if !state.accounts.isEmpty {
                    Button("取消") {
                        state.showForm = false
                        state.alias = ""
                        state.token = ""
                        state.error = nil
                    }
                    .help("取消")
                }
            }
        }
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(.quaternary))
    }

    private func refreshAccounts() async {
        if let response = try? await model.client.connectionsApps() {
            state.accounts = response.accounts.filter { $0.slug == app.slug }
        }
        onChanged()
    }

    private func connect() async {
        state.busy = true
        state.error = nil
        let alias = state.alias.trimmingCharacters(in: .whitespacesAndNewlines)
        let token = state.token.trimmingCharacters(in: .whitespacesAndNewlines)
        do {
            _ = try await model.client.connectApp(app.slug, alias: alias, token: app.isNoSignIn ? "" : token)
            await refreshAccounts()
            state.alias = ""
            state.token = ""
            state.showForm = false
            state.busy = false
            model.flash("\(app.isNoSignIn ? "已添加" : "已连接") \(app.name)")
        } catch {
            state.busy = false
            state.error = "\(error)"
        }
    }

    private func disconnect(_ account: ConnectorAccount) async {
        state.busy = true
        state.error = nil
        do {
            try await model.client.disconnectApp(app.slug, accountId: account.id)
            await refreshAccounts()
            if state.accounts.isEmpty { state.showForm = true }
            state.busy = false
            model.flash("已断开 \(app.name)")
        } catch {
            state.busy = false
            state.error = "\(error)"
        }
    }

    private func rename(_ account: ConnectorAccount) async {
        let clean = state.editingAlias.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty else { state.error = "账户名称不能为空"; return }
        state.busy = true
        state.error = nil
        do {
            _ = try await model.client.renameAppAccount(app.slug, accountId: account.id, alias: clean)
            await refreshAccounts()
            state.editingId = nil
            state.editingAlias = ""
            state.busy = false
            model.flash("已重命名账户")
        } catch {
            state.busy = false
            state.error = "\(error)"
        }
    }
}

// MARK: - Messaging platform sheet

@MainActor
final class PlatformSheetState: ObservableObject {
    @Published var platform: MessagingPlatform
    @Published var edits: [String: String] = [:]
    @Published var enabled: Bool
    @Published var showAdvanced = false
    @Published var busy = false
    @Published var error: String?
    @Published var qrPayload = ""
    @Published var qrCode = ""
    @Published var qrBaseUrl = ""
    @Published var qrState = ""
    @Published var qrBusy = false
    var qrTask: Task<Void, Never>?

    init(platform: MessagingPlatform) {
        self.platform = platform
        self.enabled = platform.enabled
    }

    func value(for field: MessagingField) -> String {
        if let edited = edits[field.key] { return edited }
        return field.secret ? "" : field.value
    }

    func setValue(_ value: String, for key: String) {
        edits[key] = value
    }
}

struct MessagingPlatformSheet: View {
    @EnvironmentObject var model: AppModel
    let onClose: () -> Void
    let onChanged: (MessagingPlatform) -> Void
    @StateObject private var state: PlatformSheetState

    init(platform: MessagingPlatform, onClose: @escaping () -> Void,
         onChanged: @escaping (MessagingPlatform) -> Void) {
        self.onClose = onClose
        self.onChanged = onChanged
        _state = StateObject(wrappedValue: PlatformSheetState(platform: platform))
    }

    private var requiredFields: [MessagingField] { state.platform.fields.filter { $0.required } }
    private var optionalFields: [MessagingField] {
        state.platform.fields.filter { !$0.required && !$0.advanced }
    }
    private var advancedFields: [MessagingField] { state.platform.fields.filter { $0.advanced } }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 10) {
                ConnectorLogoView(slug: state.platform.id, name: state.platform.name, size: 44)
                VStack(alignment: .leading, spacing: 2) {
                    Text(state.platform.name).font(FishFont.title).bold()
                    HStack(spacing: 6) {
                        Badge(text: ConnectorStatus.label(state.platform.state),
                              color: ConnectorStatus.color(state.platform.state))
                        if state.platform.pendingCount > 0 {
                            Badge(text: "\(state.platform.pendingCount) 个等待中", color: .orange)
                        }
                    }
                }
                Spacer()
                Button("关闭") { onClose() }.help("关闭")
            }
            .padding(.horizontal, 22).padding(.top, 18).padding(.bottom, 12)
            Divider()
            AdaptiveScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    Text(state.platform.description).font(FishFont.ui).foregroundStyle(.secondary)
                    Text(state.platform.intro).font(FishFont.meta).foregroundStyle(.secondary)
                    if let url = state.platform.docs_url, !url.isEmpty, let link = URL(string: url) {
                        Button("获取你的凭据") {
                            NSWorkspace.shared.open(link)
                        }
                        .font(FishFont.meta)
                        .help("获取你的凭据")
                    }
                    if state.platform.id == "weixin" { weixinQRSection }
                    Toggle("启用 \(state.platform.name)", isOn: $state.enabled)
                        .help("启用 \(state.platform.name)")
                    Text("保存后由网关加载；如需重启网关以应用更改，请前往网关页面。")
                        .font(FishFont.meta).foregroundStyle(.secondary)

                    if !requiredFields.isEmpty {
                        fieldGroup("必填", fields: requiredFields)
                    }
                    if !optionalFields.isEmpty {
                        fieldGroup("可选", fields: optionalFields)
                    }
                    if !advancedFields.isEmpty {
                        Button {
                            state.showAdvanced.toggle()
                        } label: {
                            HStack(spacing: 6) {
                                Image(systemName: state.showAdvanced ? "chevron.down" : "chevron.right")
                                    .font(FishFont.meta)
                                Text("高级选项").font(FishFont.ui).fontWeight(.medium)
                                Spacer()
                            }
                        }
                        .buttonStyle(.plain)
                        .help("高级选项")
                        if state.showAdvanced {
                            fieldGroup("高级", fields: advancedFields)
                        }
                    }

                    if let error = state.error, !error.isEmpty {
                        Text(error).font(FishFont.meta).foregroundStyle(.red).textSelection(.enabled)
                    }
                    pairingSection
                }
                .padding(22)
            }
            Divider()
            HStack(spacing: 8) {
                Spacer()
                Button("关闭") { onClose() }.help("关闭")
                Button(state.busy ? "正在保存…" : "保存") {
                    Task { await save() }
                }
                .buttonStyle(.borderedProminent)
                .disabled(state.busy)
                .help("保存")
            }
            .padding(.horizontal, 22).padding(.vertical, 12)
        }
        .frame(minWidth: 640, idealWidth: 640, maxWidth: 640, minHeight: 520, idealHeight: 720)
        .onDisappear { state.qrTask?.cancel() }
    }

    private var qrStatusText: String {
        switch state.qrState {
        case "waiting": return "等待微信扫码…"
        case "scanned": return "已扫码，请在微信中确认…"
        case "expired": return "二维码已过期，请刷新"
        case "confirmed": return "已连接微信"
        case "error": return state.error ?? "微信登录失败"
        default: return "请使用微信扫描二维码"
        }
    }

    private var weixinQRSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("微信扫码登录").font(FishFont.section)
            Text("使用微信扫描二维码并确认，Fish 会自动保存凭据并启用微信。扫码登录连接的是腾讯 iLink 机器人身份，私聊最稳定。")
                .font(FishFont.meta).foregroundStyle(.secondary)
            HStack(spacing: 8) {
                Button(state.qrPayload.isEmpty ? "获取二维码" : "刷新二维码") {
                    Task { await startWeixinQR() }
                }
                .buttonStyle(.borderedProminent)
                .disabled(state.qrBusy)
                .help(state.qrPayload.isEmpty ? "获取二维码" : "刷新二维码")
                if state.qrBusy {
                    Text("正在获取二维码…").font(FishFont.meta).foregroundStyle(.secondary)
                }
            }
            if !state.qrPayload.isEmpty {
                HStack(alignment: .top, spacing: 14) {
                    QRCodeView(text: state.qrPayload)
                    VStack(alignment: .leading, spacing: 6) {
                        Text(qrStatusText).font(FishFont.ui).fontWeight(.medium)
                        Text(state.qrPayload).font(FishFont.meta).foregroundStyle(.secondary)
                            .textSelection(.enabled).lineLimit(4)
                        if let link = URL(string: state.qrPayload) {
                            Button("在浏览器中打开二维码") { NSWorkspace.shared.open(link) }
                                .font(FishFont.meta)
                                .help("在浏览器中打开二维码")
                        }
                    }
                }
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(.quaternary))
    }

    private func startWeixinQR() async {
        state.qrTask?.cancel()
        state.qrBusy = true
        state.error = nil
        do {
            let start = try await model.client.startWeixinQR()
            state.qrCode = start.qrcode
            state.qrPayload = start.url
            state.qrBaseUrl = start.base_url
            state.qrState = "waiting"
            state.qrBusy = false
            startWeixinPolling()
        } catch {
            state.qrBusy = false
            state.qrState = "error"
            state.error = "\(error)"
        }
    }

    private func startWeixinPolling() {
        state.qrTask?.cancel()
        state.qrTask = Task { @MainActor in
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 1_200_000_000)
                if Task.isCancelled { break }
                let qrcode = state.qrCode
                if qrcode.isEmpty { break }
                do {
                    let result = try await model.client.pollWeixinQR(qrcode: qrcode, baseUrl: state.qrBaseUrl)
                    state.qrState = result.state
                    if result.state == "scanned", let base = result.base_url, !base.isEmpty,
                       result.redirect == true {
                        state.qrBaseUrl = base
                    }
                    if result.state == "confirmed", let updated = result.platform {
                        state.platform = updated
                        state.enabled = updated.enabled
                        state.qrPayload = ""
                        state.qrCode = ""
                        state.error = nil
                        onChanged(updated)
                        await model.refreshAll()
                        model.flash("已连接微信")
                        break
                    }
                    if result.state == "expired" || result.state == "error" {
                        if let error = result.error, !error.isEmpty { state.error = error }
                        break
                    }
                } catch {
                    state.error = "\(error)"
                    state.qrState = "error"
                    break
                }
            }
        }
    }

    private func fieldGroup(_ title: String, fields: [MessagingField]) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(title).font(FishFont.meta).fontWeight(.semibold).foregroundStyle(.secondary)
            ForEach(fields) { field in
                VStack(alignment: .leading, spacing: 4) {
                    HStack(spacing: 6) {
                        Text(field.label + (field.required ? " *" : ""))
                            .font(FishFont.meta).fontWeight(.medium)
                        if field.saved {
                            Badge(text: "已保存", color: .green)
                        }
                        Spacer()
                        if field.saved {
                            Button("清除") { Task { await clear(field.key) } }
                                .font(FishFont.meta).help("清除 \(field.label)")
                        }
                    }
                    if field.secret {
                        SecureField(field.saved ? "已保存（留空不修改）" : field.placeholder,
                                    text: Binding(
                                        get: { state.value(for: field) },
                                        set: { state.setValue($0, for: field.key) }))
                            .textFieldStyle(.roundedBorder)
                            .help(field.label)
                    } else {
                        TextField(field.placeholder,
                                  text: Binding(
                                      get: { state.value(for: field) },
                                      set: { state.setValue($0, for: field.key) }))
                            .textFieldStyle(.roundedBorder)
                            .help(field.label)
                    }
                    if !field.help.isEmpty {
                        Text(field.help).font(FishFont.meta).foregroundStyle(.secondary)
                    }
                }
            }
        }
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color(nsColor: .controlBackgroundColor)))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(.quaternary))
    }

    private var pairingSection: some View {
        VStack(alignment: .leading, spacing: 12) {
            VStack(alignment: .leading, spacing: 8) {
                HStack { Text("配对请求").font(FishFont.section); Badge(text: "\(state.platform.pending.count)") }
                if state.platform.pending.isEmpty {
                    Text("没有待处理的配对请求").font(FishFont.meta).foregroundStyle(.secondary)
                } else {
                    ForEach(state.platform.pending) { user in
                        HStack(spacing: 8) {
                            Text(user.label).font(FishFont.ui)
                            Spacer()
                            Button("批准") { Task { await approve(user) } }
                                .font(FishFont.meta).help("批准 \(user.label)")
                        }
                    }
                }
            }
            VStack(alignment: .leading, spacing: 8) {
                HStack { Text("已批准用户").font(FishFont.section); Badge(text: "\(state.platform.approved.count)") }
                if state.platform.approved.isEmpty {
                    Text("尚无已批准用户").font(FishFont.meta).foregroundStyle(.secondary)
                } else {
                    ForEach(state.platform.approved) { user in
                        HStack(spacing: 8) {
                            Text(user.label).font(FishFont.ui)
                            Spacer()
                            Button("撤销") { Task { await revoke(user) } }
                                .font(FishFont.meta).help("撤销 \(user.label)")
                        }
                    }
                }
            }
        }
    }

    private func save() async {
        state.busy = true
        state.error = nil
        var env: [String: String] = [:]
        for (key, value) in state.edits where !value.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            env[key] = value
        }
        var body: [String: Any] = ["enabled": state.enabled]
        if !env.isEmpty { body["env"] = env }
        do {
            let updated = try await model.client.updateMessagingPlatform(state.platform.id, body: body)
            state.platform = updated
            state.edits = [:]
            state.enabled = updated.enabled
            await model.refreshAll()
            onChanged(updated)
            state.busy = false
            model.flash("已更新 \(updated.name)")
        } catch {
            state.busy = false
            state.error = "\(error)"
        }
    }

    private func clear(_ key: String) async {
        state.busy = true
        state.error = nil
        do {
            let updated = try await model.client.updateMessagingPlatform(
                state.platform.id, body: ["clear_env": [key]])
            state.platform = updated
            state.edits.removeValue(forKey: key)
            await model.refreshAll()
            onChanged(updated)
            state.busy = false
            model.flash("已清除 \(key)")
        } catch {
            state.busy = false
            state.error = "\(error)"
        }
    }

    private func approve(_ user: MessagingUser) async {
        state.busy = true
        state.error = nil
        do {
            let updated = try await model.client.approveMessagingPairing(state.platform.id, userId: user.user_id)
            state.platform = updated
            state.enabled = updated.enabled
            await model.refreshAll()
            onChanged(updated)
            state.busy = false
            model.flash("已批准 \(user.label)")
        } catch {
            state.busy = false
            state.error = "\(error)"
        }
    }

    private func revoke(_ user: MessagingUser) async {
        state.busy = true
        state.error = nil
        do {
            let updated = try await model.client.revokeMessagingPairing(state.platform.id, userId: user.user_id)
            state.platform = updated
            state.enabled = updated.enabled
            await model.refreshAll()
            onChanged(updated)
            state.busy = false
            model.flash("已撤销 \(user.label)")
        } catch {
            state.busy = false
            state.error = "\(error)"
        }
    }
}
