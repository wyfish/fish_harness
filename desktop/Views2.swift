import SwiftUI
import AppKit
import UniformTypeIdentifiers

func choosePath(title: String, directories: Bool = true, extensions: [String] = []) -> String? {
    let panel = NSOpenPanel()
    panel.title = title
    panel.canChooseFiles = !directories
    panel.canChooseDirectories = directories
    panel.allowsMultipleSelection = false
    panel.canCreateDirectories = directories
    if !directories && !extensions.isEmpty {
        panel.allowedContentTypes = extensions.compactMap { UTType(filenameExtension: $0) }
    }
    return panel.runModal() == .OK ? panel.url?.path : nil
}

// MARK: - Workspaces

final class WorkspacesViewState: ObservableObject {
    @Published var selected: String?
    @Published var newName: String = ""
    @Published var newPath: String = ""
    @Published var newDescription: String = ""
}
struct WorkspacesView: View {
@StateObject private var state = WorkspacesViewState()
    private var selected: String? {
        get { state.selected }
        nonmutating set { state.selected = newValue }
    }
    private var newName: String {
        get { state.newName }
        nonmutating set { state.newName = newValue }
    }
    private var newPath: String {
        get { state.newPath }
        nonmutating set { state.newPath = newValue }
    }
    private var newDescription: String {
        get { state.newDescription }
        nonmutating set { state.newDescription = newValue }
    }
    @EnvironmentObject var model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("Workspaces", subtitle: "projects, partitions and active workspace") {
                Button("Refresh") { Task { await model.refreshAll() } }
            }
            Divider()
            HSplitView {
                List(selection: $state.selected) {
                    ForEach(model.workspaces) { ws in
                        VStack(alignment: .leading, spacing: 2) {
                            HStack {
                                Text(ws.name).fontWeight(.medium)
                                if ws.slug == "default" { Badge(text: "default") }
                            }
                            Text(ws.primary_path).font(.caption2).foregroundStyle(.secondary).lineLimit(1)
                        }
                        .tag(ws.slug)
                    }
                }
                .frame(minWidth: 220, idealWidth: 250)

                ScrollView {
                    VStack(alignment: .leading, spacing: 14) {
                        if let slug = selected, let ws = model.workspaces.first(where: { $0.slug == slug }) {
                            HStack {
                                Text(ws.name).font(.headline)
                                Badge(text: ws.slug)
                                Spacer()
                            }
                            KeyValueRow(key: "Path", value: ws.primary_path)
                            if let folders = ws.folders, !folders.isEmpty {
                                Text("Folders").font(.caption).foregroundStyle(.secondary)
                                ForEach(folders, id: \.self) { folder in
                                    HStack {
                                        Text(folder).font(.callout).textSelection(.enabled)
                                        Spacer()
                                        Button("Remove") {
                                            Task {
                                                do {
                                                    try await model.client.removeFolder(ws.slug, path: folder)
                                                    await model.refreshAll()
                                                } catch { model.fail(error) }
                                            }
                                        }
                                    }
                                }
                            }
                            HStack {
                                Button("Add folder…") {
                                    if let path = choosePath(title: "Add folder partition") {
                                        Task {
                                            do {
                                                try await model.client.addFolder(ws.slug, path: path)
                                                await model.refreshAll()
                                            } catch { model.fail(error) }
                                        }
                                    }
                                }
                                Button("Set active") {
                                    Task {
                                        do {
                                            try await model.client.useWorkspace(ws.slug)
                                            model.flash("Active workspace: \(ws.slug)")
                                            await model.refreshAll()
                                        } catch { model.fail(error) }
                                    }
                                }
                                Button("Resolve path…") {
                                    if let path = choosePath(title: "Resolve workspace for path") {
                                        Task {
                                            do {
                                                let resolved = try await model.client.resolveWorkspace(path: path)
                                                model.flash("\(path) → workspace \(resolved.slug)")
                                            } catch { model.fail(error) }
                                        }
                                    }
                                }
                                Button("Delete", role: .destructive) {
                                    Task {
                                        do {
                                            try await model.client.deleteWorkspace(ws.slug)
                                            selected = nil
                                            await model.refreshAll()
                                        } catch { model.fail(error) }
                                    }
                                }
                            }
                        } else {
                            Text("Select a workspace or add a new one below.").foregroundStyle(.secondary)
                        }
                        Divider()
                        Text("New workspace").font(.headline)
                        TextField("Name", text: $state.newName).textFieldStyle(.roundedBorder)
                        TextField("Description", text: $state.newDescription).textFieldStyle(.roundedBorder)
                        HStack {
                            TextField("Path", text: $state.newPath).textFieldStyle(.roundedBorder)
                            Button("Choose…") { if let path = choosePath(title: "Workspace root") { newPath = path } }
                        }
                        Button("Create workspace") {
                            Task {
                                do {
                                    let ws = try await model.client.createWorkspace(
                                        name: newName, path: newPath,
                                        description: newDescription)
                                    newName = ""; newPath = ""; newDescription = ""
                                    await model.refreshAll()
                                    selected = ws.slug
                                } catch { model.fail(error) }
                            }
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(newName.trimmingCharacters(in: .whitespaces).isEmpty)
                    }
                    .padding(16)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
        }
    }
}

// MARK: - Cron

final class CronViewState: ObservableObject {
    @Published var selected: String?
    @Published var logs: [CronLog] = []
    @Published var name: String = ""
    @Published var schedule: String = "every 30m"
    @Published var mode: String = "prompt"
    @Published var prompt: String = ""
    @Published var script: String = ""
}
struct CronView: View {
@StateObject private var state = CronViewState()
    private var selected: String? {
        get { state.selected }
        nonmutating set { state.selected = newValue }
    }
    private var logs: [CronLog] {
        get { state.logs }
        nonmutating set { state.logs = newValue }
    }
    private var name: String {
        get { state.name }
        nonmutating set { state.name = newValue }
    }
    private var schedule: String {
        get { state.schedule }
        nonmutating set { state.schedule = newValue }
    }
    private var mode: String {
        get { state.mode }
        nonmutating set { state.mode = newValue }
    }
    private var prompt: String {
        get { state.prompt }
        nonmutating set { state.prompt = newValue }
    }
    private var script: String {
        get { state.script }
        nonmutating set { state.script = newValue }
    }
    @EnvironmentObject var model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("Cron", subtitle: "scheduled agent prompts and scripts") {
                Button("Refresh") { Task { await model.refreshAll() } }
            }
            Divider()
            HSplitView {
                List(selection: $state.selected) {
                    ForEach(model.cronJobs) { job in
                        VStack(alignment: .leading, spacing: 2) {
                            HStack {
                                Text(job.name ?? job.id).fontWeight(.medium)
                                Spacer()
                                Text(job.state ?? "").font(.caption2)
                                    .foregroundStyle(job.state == "scheduled" ? .green : .secondary)
                            }
                            Text(job.schedule_display ?? "").font(.caption2).foregroundStyle(.secondary)
                        }
                        .tag(job.id)
                    }
                }
                .frame(minWidth: 220, idealWidth: 250)
                .onChange(of: selected) { id in
                    guard let id = id else { logs = []; return }
                    loadLogs(id)
                }

                ScrollView {
                    VStack(alignment: .leading, spacing: 14) {
                        if let id = selected, let job = model.cronJobs.first(where: { $0.id == id }) {
                            HStack {
                                Text(job.name ?? id).font(.headline)
                                Badge(text: job.state ?? "unknown", color: job.state == "scheduled" ? .green : .orange)
                                Spacer()
                            }
                            KeyValueRow(key: "Schedule", value: job.schedule_display ?? "—")
                            KeyValueRow(key: "Next run", value: job.next_run_at ?? "—")
                            KeyValueRow(key: "Last run", value: job.last_run_at ?? "—")
                            KeyValueRow(key: "Last status", value: job.last_status ?? "—")
                            KeyValueRow(key: "Prompt", value: job.prompt ?? "—")
                            KeyValueRow(key: "Script", value: job.script ?? "—")
                            if let lastError = job.last_error { KeyValueRow(key: "Last error", value: lastError) }
                            HStack {
                                Button("Run now") {
                                    Task {
                                        do {
                                            let result = try await model.client.cronAction(id, "run")
                                            model.flash("Run: \(result.status ?? "?") — \(result.output ?? result.error ?? "")")
                                            await model.refreshAll()
                                            loadLogs(id)
                                        } catch { model.fail(error) }
                                    }
                                }
                                Button("Pause") {
                                    Task {
                                        do { _ = try await model.client.cronAction(id, "pause"); await model.refreshAll() }
                                        catch { model.fail(error) }
                                    }
                                }
                                Button("Resume") {
                                    Task {
                                        do { _ = try await model.client.cronAction(id, "resume"); await model.refreshAll() }
                                        catch { model.fail(error) }
                                    }
                                }
                                Button("Delete", role: .destructive) {
                                    Task {
                                        do { try await model.client.deleteCron(id); selected = nil; await model.refreshAll() }
                                        catch { model.fail(error) }
                                    }
                                }
                            }
                            Text("Execution log").font(.caption).foregroundStyle(.secondary)
                            ForEach(logs) { entry in
                                VStack(alignment: .leading, spacing: 2) {
                                    HStack {
                                        Text(entry.started_at?.prefix(19) ?? "").font(.caption2).foregroundStyle(.secondary)
                                        Badge(text: entry.status ?? "?", color: entry.status == "ok" ? .green : .red)
                                        Spacer()
                                    }
                                    Text((entry.output ?? entry.error ?? "").prefix(300)).font(.caption)
                                        .textSelection(.enabled)
                                }
                                .padding(6)
                                .background(.quaternary.opacity(0.4), in: RoundedRectangle(cornerRadius: 6))
                            }
                        } else {
                            Text("Select a job or create one below.").foregroundStyle(.secondary)
                        }
                        Divider()
                        Text("New scheduled job").font(.headline)
                        TextField("Name", text: $state.name).textFieldStyle(.roundedBorder)
                        HStack {
                            TextField("Schedule (e.g. every 30m, in 2h, */5 * * * *)", text: $state.schedule)
                                .textFieldStyle(.roundedBorder)
                            Menu("Presets") {
                                Button("every 5m") { schedule = "every 5m" }
                                Button("every 30m") { schedule = "every 30m" }
                                Button("every 1h") { schedule = "every 1h" }
                                Button("*/15 * * * *") { schedule = "*/15 * * * *" }
                                Button("0 9 * * 1") { schedule = "0 9 * * 1" }
                            }
                            .frame(width: 90)
                        }
                        Picker("Mode", selection: $state.mode) {
                            Text("Agent prompt").tag("prompt")
                            Text("Shell script").tag("script")
                        }
                        .pickerStyle(.segmented)
                        if mode == "prompt" {
                            TextField("Prompt", text: $state.prompt, axis: .vertical).lineLimit(2...5).textFieldStyle(.roundedBorder)
                        } else {
                            TextField("Script (sh -c)", text: $state.script, axis: .vertical).lineLimit(2...5).textFieldStyle(.roundedBorder)
                        }
                        Button("Create job") {
                            Task {
                                var body: [String: Any] = ["name": name, "schedule": schedule]
                                if mode == "prompt" { body["prompt"] = prompt } else { body["script"] = script }
                                do {
                                    let job = try await model.client.createCron(body)
                                    name = ""; prompt = ""; script = ""
                                    await model.refreshAll()
                                    selected = job.id
                                } catch { model.fail(error) }
                            }
                        }
                        .buttonStyle(.borderedProminent)
                    }
                    .padding(16)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
        }
    }

    private func loadLogs(_ id: String) {
        Task {
            do { logs = try await model.client.cronLogs(id) } catch { model.fail(error) }
        }
    }
}

// MARK: - Skills

final class SkillsViewState: ObservableObject {
    @Published var tab: String = "installed"
    @Published var tapName: String = ""
    @Published var tapLocation: String = ""
    @Published var tapInstallTarget: String = ""
    @Published var audited: AuditReport?
}
struct SkillsView: View {
@StateObject private var state = SkillsViewState()
    private var tab: String {
        get { state.tab }
        nonmutating set { state.tab = newValue }
    }
    private var tapName: String {
        get { state.tapName }
        nonmutating set { state.tapName = newValue }
    }
    private var tapLocation: String {
        get { state.tapLocation }
        nonmutating set { state.tapLocation = newValue }
    }
    private var tapInstallTarget: String {
        get { state.tapInstallTarget }
        nonmutating set { state.tapInstallTarget = newValue }
    }
    private var audited: AuditReport? {
        get { state.audited }
        nonmutating set { state.audited = newValue }
    }
    @EnvironmentObject var model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("Skills", subtitle: "install, update, audit and external taps") {
                HStack {
                    TextField("Search installed + taps…", text: $model.skillsQuery)
                        .textFieldStyle(.roundedBorder).frame(width: 220)
                        .onSubmit { Task { await model.refreshAll() } }
                    Button("Search") { Task { await model.refreshAll() } }
                }
            }
            Divider()
            Picker("", selection: $state.tab) {
                Text("Installed").tag("installed")
                Text("Taps").tag("taps")
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            .frame(width: 260)
            .padding(.vertical, 8)
            Divider()
            if tab == "installed" {
                HStack(spacing: 10) {
                    Button("Install folder…") {
                        if let path = choosePath(title: "Skill folder") { install(path) }
                    }
                    Button("Install zip…") {
                        if let path = choosePath(title: "Skill zip", directories: false, extensions: ["zip"]) { install(path) }
                    }
                    Spacer()
                    Button("Update all") {
                        Task {
                            do { try await model.client.updateSkill(nil); await model.refreshAll(); model.flash("Updated") }
                            catch { model.fail(error) }
                        }
                    }
                    Button("Audit") {
                        Task {
                            do {
                                let report = try await model.client.auditSkills()
                                audited = report
                                model.flash(report.ok ? "Audit OK (\(report.checked ?? 0) skills)" : "Audit found problems")
                            } catch { model.fail(error) }
                        }
                    }
                }
                .padding(.horizontal, 16).padding(.bottom, 8)
                List {
                    ForEach(model.skills.filter { $0.source == nil || $0.source == "installed" }) { skill in
                        HStack {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(skill.name).fontWeight(.medium)
                                Text(skill.description ?? "").font(.caption).foregroundStyle(.secondary).lineLimit(2)
                                if let path = skill.path { Text(path).font(.caption2).foregroundStyle(.tertiary).lineLimit(1) }
                            }
                            Spacer()
                            if let version = skill.version, !version.isEmpty { Badge(text: "v\(version)") }
                            Button("Update") {
                                Task {
                                    do { try await model.client.updateSkill(skill.name); await model.refreshAll() }
                                    catch { model.fail(error) }
                                }
                            }
                            Button("Uninstall", role: .destructive) {
                                Task {
                                    do { try await model.client.uninstallSkill(skill.name); await model.refreshAll() }
                                    catch { model.fail(error) }
                                }
                            }
                        }
                    }
                    if model.skills.contains(where: { $0.source != nil && $0.source != "installed" }) {
                        Section(header: Text("From taps")) {
                            ForEach(model.skills.filter { $0.source != nil && $0.source != "installed" }) { hit in
                                HStack {
                                    VStack(alignment: .leading) {
                                        Text(hit.name)
                                        Text(hit.description ?? "").font(.caption).foregroundStyle(.secondary)
                                    }
                                    Spacer()
                                    Badge(text: hit.source ?? "tap")
                                    Button("Install from tap") {
                                        Task {
                                            do {
                                                try await model.client.installFromTap(tap: hit.source ?? "", skill: hit.name)
                                                await model.refreshAll()
                                            } catch { model.fail(error) }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            } else {
                VStack(alignment: .leading, spacing: 10) {
                    HStack {
                        TextField("Tap name", text: $state.tapName).textFieldStyle(.roundedBorder).frame(width: 140)
                        TextField("Tap location (folder or index URL)", text: $state.tapLocation).textFieldStyle(.roundedBorder)
                        Button("Choose…") { if let path = choosePath(title: "Tap folder") { tapLocation = path } }
                        Button("Add tap") {
                            Task {
                                do {
                                    try await model.client.addTap(name: tapName, location: tapLocation)
                                    tapName = ""; tapLocation = ""
                                    await model.refreshAll()
                                } catch { model.fail(error) }
                            }
                        }
                    }
                    List {
                        ForEach(Array(model.taps.keys.sorted()), id: \.self) { tap in
                            HStack {
                                VStack(alignment: .leading) {
                                    Text(tap).fontWeight(.medium)
                                    Text(model.taps[tap]?.location ?? "").font(.caption).foregroundStyle(.secondary)
                                }
                                Spacer()
                                TextField("skill name", text: $state.tapInstallTarget).textFieldStyle(.roundedBorder).frame(width: 150)
                                Button("Install skill") {
                                    Task {
                                        do {
                                            try await model.client.installFromTap(tap: tap, skill: tapInstallTarget)
                                            await model.refreshAll()
                                            model.flash("Installed \(tapInstallTarget) from \(tap)")
                                        } catch { model.fail(error) }
                                    }
                                }
                                .disabled(tapInstallTarget.isEmpty)
                                Button("Remove", role: .destructive) {
                                    Task {
                                        do { try await model.client.removeTap(tap); await model.refreshAll() }
                                        catch { model.fail(error) }
                                    }
                                }
                            }
                        }
                    }
                }
                .padding(16)
            }
        }
        .alert("Skill audit", isPresented: Binding(get: { audited != nil }, set: { if !$0 { audited = nil } })) {
            Button("OK") { audited = nil }
        } message: {
            if let report = audited {
                Text("ok=\(report.ok ? "true" : "false") checked=\(report.checked ?? 0) mismatched=\(report.mismatched?.joined(separator: ", ") ?? "") missing=\(report.missing_skill?.joined(separator: ", ") ?? "")")
            }
        }
    }

    private func install(_ path: String) {
        Task {
            do {
                try await model.client.installSkill(source: path)
                await model.refreshAll()
                model.flash("Installed skill from \(path)")
            } catch { model.fail(error) }
        }
    }
}

// MARK: - Plugins

final class PluginsViewState: ObservableObject {
    @Published var selected: String?
    @Published var detail: PluginDetail?
}
struct PluginsView: View {
@StateObject private var state = PluginsViewState()
    private var selected: String? {
        get { state.selected }
        nonmutating set { state.selected = newValue }
    }
    private var detail: PluginDetail? {
        get { state.detail }
        nonmutating set { state.detail = newValue }
    }
    @EnvironmentObject var model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("Plugins", subtitle: "install, enable/disable and inspect plugin manifests") {
                HStack {
                    Button("Install folder…") {
                        if let path = choosePath(title: "Plugin folder") { install(path) }
                    }
                    Button("Install zip…") {
                        if let path = choosePath(title: "Plugin zip", directories: false, extensions: ["zip"]) { install(path) }
                    }
                    Button("Refresh") { Task { await model.refreshAll() } }
                }
            }
            Divider()
            HSplitView {
                List(selection: $state.selected) {
                    ForEach(model.plugins) { plugin in
                        HStack {
                            Image(systemName: "puzzlepiece.extension")
                            VStack(alignment: .leading) {
                                Text(plugin.name).fontWeight(.medium)
                                Text(plugin.enabled == true ? "enabled" : "disabled")
                                    .font(.caption2).foregroundStyle(plugin.enabled == true ? .green : .secondary)
                            }
                            Spacer()
                            Toggle("", isOn: Binding(
                                get: { plugin.enabled ?? false },
                                set: { on in Task { await toggle(plugin.name, on) } }))
                                .labelsHidden().toggleStyle(.switch)
                        }
                        .tag(plugin.name)
                    }
                }
                .frame(minWidth: 240, idealWidth: 270)
                .onChange(of: selected) { value in
                    guard let value = value else { detail = nil; return }
                    Task {
                        do { detail = try await model.client.pluginDetail(value) } catch { model.fail(error) }
                    }
                }
                ScrollView {
                    VStack(alignment: .leading, spacing: 10) {
                        if let value = selected {
                            Text(value).font(.headline)
                            if let detail = detail {
                                KeyValueRow(key: "Path", value: detail.path ?? "—")
                                KeyValueRow(key: "Enabled", value: (detail.enabled ?? false) ? "yes" : "no")
                                if let manifest = detail.manifest {
                                    Text("Manifest").font(.caption).foregroundStyle(.secondary)
                                    Text(JSONValue.object(manifest).display)
                                        .font(.system(.caption, design: .monospaced))
                                        .textSelection(.enabled)
                                }
                            }
                            Button("Remove plugin", role: .destructive) {
                                Task {
                                    do {
                                        try await model.client.removePlugin(value)
                                        selected = nil; detail = nil
                                        await model.refreshAll()
                                    } catch { model.fail(error) }
                                }
                            }
                        } else {
                            Text("Select a plugin to see its manifest.").foregroundStyle(.secondary)
                        }
                    }
                    .padding(16)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
        }
    }

    private func toggle(_ name: String, _ on: Bool) async {
        do {
            try await model.client.pluginAction(name, on ? "enable" : "disable")
            await model.refreshAll()
            detail = try? await model.client.pluginDetail(name)
        } catch { model.fail(error) }
    }

    private func install(_ path: String) {
        Task {
            do {
                try await model.client.installPlugin(source: path)
                await model.refreshAll()
                model.flash("Installed plugin from \(path)")
            } catch { model.fail(error) }
        }
    }
}

// MARK: - MCP

final class MCPViewState: ObservableObject {
    @Published var name: String = ""
    @Published var transport: String = "stdio"
    @Published var command: String = ""
    @Published var argsText: String = ""
    @Published var url: String = ""
    @Published var trust: String = "full"
    @Published var testResult: McpTestResult?
}
struct MCPView: View {
@StateObject private var state = MCPViewState()
    private var name: String {
        get { state.name }
        nonmutating set { state.name = newValue }
    }
    private var transport: String {
        get { state.transport }
        nonmutating set { state.transport = newValue }
    }
    private var command: String {
        get { state.command }
        nonmutating set { state.command = newValue }
    }
    private var argsText: String {
        get { state.argsText }
        nonmutating set { state.argsText = newValue }
    }
    private var url: String {
        get { state.url }
        nonmutating set { state.url = newValue }
    }
    private var trust: String {
        get { state.trust }
        nonmutating set { state.trust = newValue }
    }
    private var testResult: McpTestResult? {
        get { state.testResult }
        nonmutating set { state.testResult = newValue }
    }
    @EnvironmentObject var model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("MCP", subtitle: "stdio and HTTP model context protocol servers") {
                Button("Refresh") { Task { await model.refreshAll() } }
            }
            Divider()
            HSplitView {
                List {
                    ForEach(model.mcpServers) { server in
                        HStack {
                            Image(systemName: server.transport == "http" ? "globe" : "terminal")
                            VStack(alignment: .leading) {
                                Text(server.name).fontWeight(.medium)
                                Text("\(server.transport ?? "stdio") · trust \(server.trust ?? "full")")
                                    .font(.caption2).foregroundStyle(.secondary)
                            }
                            Spacer()
                            Toggle("", isOn: Binding(
                                get: { server.enabled ?? true },
                                set: { on in Task { await toggle(server.name, on) } }))
                                .labelsHidden().toggleStyle(.switch)
                            Button("Test") {
                                Task {
                                    do {
                                        testResult = try await model.client.mcpAction(server.name, "test")
                                        model.flash("\(server.name): \(testResult?.ok == true ? "ok" : "failed") \(testResult?.tools?.joined(separator: ", ") ?? "")")
                                    } catch { model.fail(error) }
                                }
                            }
                            Button("Remove", role: .destructive) {
                                Task {
                                    do { try await model.client.removeMcp(server.name); await model.refreshAll() }
                                    catch { model.fail(error) }
                                }
                            }
                        }
                    }
                }
                .frame(minWidth: 340, idealWidth: 380)

                ScrollView {
                    VStack(alignment: .leading, spacing: 10) {
                        Text("Add MCP server").font(.headline)
                        TextField("Name", text: $state.name).textFieldStyle(.roundedBorder)
                        Picker("Transport", selection: $state.transport) {
                            Text("stdio (command)").tag("stdio")
                            Text("HTTP (url)").tag("http")
                        }
                        .pickerStyle(.segmented)
                        if transport == "stdio" {
                            TextField("Command", text: $state.command).textFieldStyle(.roundedBorder)
                            TextField("Arguments (space separated)", text: $state.argsText).textFieldStyle(.roundedBorder)
                        } else {
                            TextField("URL", text: $state.url).textFieldStyle(.roundedBorder)
                        }
                        Picker("Trust", selection: $state.trust) {
                            Text("full").tag("full")
                            Text("prompt (approval each call)").tag("prompt")
                            Text("deny").tag("deny")
                        }
                        Button("Add server") {
                            Task {
                                var body: [String: Any] = ["name": name, "trust": trust]
                                if transport == "stdio" {
                                    body["command"] = command
                                    body["args"] = argsText.split(separator: " ").map(String.init).filter { !$0.isEmpty }
                                } else {
                                    body["url"] = url
                                }
                                do {
                                    try await model.client.addMcp(body)
                                    name = ""; command = ""; argsText = ""; url = ""
                                    await model.refreshAll()
                                    model.flash("Added MCP server")
                                } catch { model.fail(error) }
                            }
                        }
                        .buttonStyle(.borderedProminent)
                        if let result = testResult {
                            Divider()
                            Text("Test result: \(result.name ?? "")").font(.headline)
                            KeyValueRow(key: "ok", value: result.ok ? "true" : "false")
                            KeyValueRow(key: "tools", value: (result.tools ?? []).joined(separator: ", "))
                            if let error = result.error { KeyValueRow(key: "error", value: error) }
                        }
                    }
                    .padding(16)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                .frame(minWidth: 360, maxWidth: .infinity, alignment: .leading)
            }
        }
    }

    private func toggle(_ name: String, _ on: Bool) async {
        do {
            _ = try await model.client.mcpAction(name, on ? "enable" : "disable")
            await model.refreshAll()
        } catch { model.fail(error) }
    }
}

// MARK: - Models & Providers

final class ModelsViewState: ObservableObject {
    @Published var selectedModel: String = ""
    @Published var selectedProvider: String = ""
    @Published var pName: String = ""
    @Published var pBase: String = ""
    @Published var pKeyEnv: String = ""
    @Published var pDefaultModel: String = ""
}
struct ModelsView: View {
@StateObject private var state = ModelsViewState()
    private var selectedModel: String {
        get { state.selectedModel }
        nonmutating set { state.selectedModel = newValue }
    }
    private var selectedProvider: String {
        get { state.selectedProvider }
        nonmutating set { state.selectedProvider = newValue }
    }
    private var pName: String {
        get { state.pName }
        nonmutating set { state.pName = newValue }
    }
    private var pBase: String {
        get { state.pBase }
        nonmutating set { state.pBase = newValue }
    }
    private var pKeyEnv: String {
        get { state.pKeyEnv }
        nonmutating set { state.pKeyEnv = newValue }
    }
    private var pDefaultModel: String {
        get { state.pDefaultModel }
        nonmutating set { state.pDefaultModel = newValue }
    }
    @EnvironmentObject var model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("Models & Providers", subtitle: "default model, fallback-ready providers and API keys via env") {
                Button("Refresh") { Task { await model.refreshAll() } }
            }
            Divider()
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    GroupBox("Current model") {
                        VStack(alignment: .leading, spacing: 10) {
                            KeyValueRow(key: "Model", value: model.modelsInfo?.model ?? "—")
                            KeyValueRow(key: "Provider", value: model.modelsInfo?.provider ?? "—")
                            HStack {
                                Picker("Model", selection: $state.selectedModel) {
                                    ForEach(model.modelsInfo?.list ?? [], id: \.self) { Text($0).tag($0) }
                                    Text("echo").tag("echo")
                                }
                                .frame(maxWidth: 300)
                                Button("Use") { selectedModel = model.modelsInfo?.model ?? "echo" }
                            }
                            HStack {
                                Text("Provider:").foregroundStyle(.secondary)
                                TextField("mock / echo / custom:<name>", text: $state.selectedProvider)
                                    .textFieldStyle(.roundedBorder).frame(width: 220)
                                Button("Apply") {
                                    Task {
                                        do {
                                            try await model.client.setModel(selectedModel.isEmpty ? (model.modelsInfo?.model ?? "echo") : selectedModel,
                                                                            provider: selectedProvider.isEmpty ? (model.modelsInfo?.provider ?? "echo") : selectedProvider)
                                            await model.refreshAll()
                                            model.flash("Model updated")
                                        } catch { model.fail(error) }
                                    }
                                }
                                .buttonStyle(.borderedProminent)
                            }
                        }
                        .padding(6)
                    }
                    GroupBox("Providers") {
                        VStack(alignment: .leading, spacing: 8) {
                            if model.providers.isEmpty {
                                Text("No custom providers configured.").foregroundStyle(.secondary)
                            }
                            ForEach(Array(model.providers.keys.sorted()), id: \.self) { key in
                                let entry = model.providers[key]
                                HStack(alignment: .top) {
                                    VStack(alignment: .leading, spacing: 2) {
                                        Text(key).fontWeight(.medium)
                                        Text("base_url: \(entry?.base_url ?? "—")")
                                            .font(.caption).foregroundStyle(.secondary)
                                        Text("key_env: \(entry?.key_env ?? "—") · default_model: \(entry?.default_model ?? "—")")
                                            .font(.caption2).foregroundStyle(.secondary)
                                    }
                                    Spacer()
                                    Button("Remove", role: .destructive) {
                                        Task {
                                            do { try await model.client.removeProvider(key, force: true); await model.refreshAll() }
                                            catch { model.fail(error) }
                                        }
                                    }
                                }
                                Divider()
                            }
                            Text("Add provider").font(.caption).foregroundStyle(.secondary)
                            HStack {
                                TextField("name", text: $state.pName).textFieldStyle(.roundedBorder)
                                TextField("base_url", text: $state.pBase).textFieldStyle(.roundedBorder)
                            }
                            HStack {
                                TextField("key_env (env var name)", text: $state.pKeyEnv).textFieldStyle(.roundedBorder)
                                TextField("default_model", text: $state.pDefaultModel).textFieldStyle(.roundedBorder)
                                Button("Add") {
                                    Task {
                                        do {
                                            try await model.client.addProvider([
                                                "name": pName, "base_url": pBase,
                                                "key_env": pKeyEnv, "default_model": pDefaultModel,
                                            ])
                                            pName = ""; pBase = ""; pKeyEnv = ""; pDefaultModel = ""
                                            await model.refreshAll()
                                        } catch { model.fail(error) }
                                    }
                                }
                                .disabled(pName.isEmpty || pBase.isEmpty)
                            }
                        }
                        .padding(6)
                    }
                }
                .padding(16)
            }
        }
        .onAppear {
            selectedModel = model.modelsInfo?.model ?? "echo"
            selectedProvider = model.modelsInfo?.provider ?? "echo"
        }
        .onChange(of: model.modelsInfo?.model) { value in
            if let value = value, selectedModel.isEmpty { selectedModel = value }
        }
    }
}

// MARK: - Profiles

final class ProfilesViewState: ObservableObject {
    @Published var newName: String = ""
    @Published var cloneConfig: Bool = false
}
struct ProfilesView: View {
@StateObject private var state = ProfilesViewState()
    private var newName: String {
        get { state.newName }
        nonmutating set { state.newName = newValue }
    }
    private var cloneConfig: Bool {
        get { state.cloneConfig }
        nonmutating set { state.cloneConfig = newValue }
    }
    @EnvironmentObject var model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("Profiles", subtitle: "isolated fish homes (config, sessions, skills, plugins, cron)") {
                Button("Refresh") { Task { await model.refreshAll() } }
            }
            Divider()
            HSplitView {
                List {
                    ForEach(model.profilesInfo?.profiles ?? ["default"], id: \.self) { name in
                        HStack {
                            Image(systemName: "person.crop.circle")
                            Text(name).fontWeight(.medium)
                            if model.profilesInfo?.current == name { Badge(text: "active", color: .green) }
                            Spacer()
                            if name != "default" {
                                Button("Use") {
                                    Task {
                                        do { try await model.client.useProfile(name); await model.refreshAll() }
                                        catch { model.fail(error) }
                                    }
                                }
                                Button("Delete", role: .destructive) {
                                    Task {
                                        do { try await model.client.deleteProfile(name, force: true); await model.refreshAll() }
                                        catch { model.fail(error) }
                                    }
                                }
                            }
                        }
                    }
                }
                .frame(minWidth: 260, idealWidth: 300)
                ScrollView {
                    VStack(alignment: .leading, spacing: 12) {
                        Text("Profile details").font(.headline)
                        if let details = model.profilesInfo?.details {
                            ForEach(details) { info in
                                VStack(alignment: .leading, spacing: 4) {
                                    HStack { Text(info.name).fontWeight(.semibold); if info.active == true { Badge(text: "active", color: .green) } }
                                    Text(info.home ?? "").font(.caption2).foregroundStyle(.secondary).textSelection(.enabled)
                                    Text("sessions \(info.sessions ?? 0) · agents \(info.agents ?? 0) · skills \(info.skills ?? 0) · plugins \(info.plugins ?? 0) · cron \(info.cron_jobs ?? 0)")
                                        .font(.caption).foregroundStyle(.secondary)
                                }
                                .padding(8)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .background(.quaternary.opacity(0.4), in: RoundedRectangle(cornerRadius: 8))
                            }
                        }
                        Divider()
                        Text("New profile").font(.headline)
                        TextField("Profile name", text: $state.newName).textFieldStyle(.roundedBorder)
                        Toggle("Clone current config.json", isOn: $state.cloneConfig)
                        HStack {
                            Button("Create") {
                                Task {
                                    do {
                                        try await model.client.createProfile(newName, clone: cloneConfig)
                                        newName = ""
                                        await model.refreshAll()
                                    } catch { model.fail(error) }
                                }
                            }
                            .buttonStyle(.borderedProminent)
                            .disabled(newName.trimmingCharacters(in: .whitespaces).isEmpty)
                            Button("Open profiles folder") {
                                let base = model.overview?.home ?? NSHomeDirectory()
                                NSWorkspace.shared.open(URL(fileURLWithPath: base + "/profiles"))
                            }
                        }
                    }
                    .padding(16)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
        }
    }
}

// MARK: - Gateway

final class GatewayViewState: ObservableObject {
    @Published var platform: String = "telegram"
    @Published var code: String = ""
}
struct GatewayView: View {
@StateObject private var state = GatewayViewState()
    private var platform: String {
        get { state.platform }
        nonmutating set { state.platform = newValue }
    }
    private var code: String {
        get { state.code }
        nonmutating set { state.code = newValue }
    }
    @EnvironmentObject var model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("Gateway", subtitle: "IM gateway status, routes and pairing") {
                Button("Refresh") { Task { await model.refreshAll() } }
            }
            Divider()
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    GroupBox("Status") {
                        VStack(alignment: .leading, spacing: 6) {
                            KeyValueRow(key: "Routes", value: "\(model.gateway?.routes ?? 0)")
                            KeyValueRow(key: "Pending", value: "\(model.gateway?.pending ?? 0)")
                            KeyValueRow(key: "Builtin adapters", value: (model.gateway?.builtin_adapters ?? []).joined(separator: ", "))
                            KeyValueRow(key: "Configured adapters", value: (model.gateway?.configured_adapters ?? []).joined(separator: ", "))
                            KeyValueRow(key: "Active adapters", value: (model.gateway?.adapters ?? [:]).map { "\($0.key)=\($0.value)" }.sorted().joined(separator: ", "))
                        }
                        .padding(6)
                        .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    GroupBox("Pairing") {
                        VStack(alignment: .leading, spacing: 8) {
                            Text("Approve a pairing code so a user on an IM platform can talk to the agent.")
                                .font(.caption).foregroundStyle(.secondary)
                            HStack {
                                TextField("Platform (telegram, memory, …)", text: $state.platform).textFieldStyle(.roundedBorder).frame(width: 200)
                                TextField("6-digit code", text: $state.code).textFieldStyle(.roundedBorder).frame(width: 140)
                                Button("Approve") {
                                    Task {
                                        do {
                                            try await model.client.pairApprove(platform: platform, code: code)
                                            code = ""
                                            model.flash("Pairing approved")
                                            await model.refreshAll()
                                        } catch { model.fail(error) }
                                    }
                                }
                                .buttonStyle(.borderedProminent)
                            }
                        }
                        .padding(6)
                        .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    Text("Gateway adapters run inside `fish gateway run`; routing and pairing state persists in ~/.fish_harness/gateway and ~/.fish_harness/pairing.")
                        .font(.caption).foregroundStyle(.secondary)
                }
                .padding(16)
            }
        }
    }
}

// MARK: - Config

final class ConfigViewState: ObservableObject {
    @Published var key: String = ""
    @Published var value: String = ""
    @Published var doctorOutput: String = ""
}
struct ConfigView: View {
@StateObject private var state = ConfigViewState()
    private var key: String {
        get { state.key }
        nonmutating set { state.key = newValue }
    }
    private var value: String {
        get { state.value }
        nonmutating set { state.value = newValue }
    }
    private var doctorOutput: String {
        get { state.doctorOutput }
        nonmutating set { state.doctorOutput = newValue }
    }
    @EnvironmentObject var model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("Config", subtitle: "home config.json, dotted keys and diagnostics") {
                Button("Refresh") { Task { await model.refreshAll() } }
            }
            Divider()
            HSplitView {
                ScrollView {
                    VStack(alignment: .leading, spacing: 10) {
                        HStack {
                            TextField("key (dotted)", text: $state.key).textFieldStyle(.roundedBorder)
                            TextField("value (JSON or text)", text: $state.value).textFieldStyle(.roundedBorder)
                            Button("Set") {
                                Task {
                                    do {
                                        try await model.client.setConfig(key: key, value: parseConfigValue(value))
                                        key = ""; value = ""
                                        await model.refreshAll()
                                    } catch { model.fail(error) }
                                }
                            }
                            .disabled(key.isEmpty)
                        }
                        ForEach(Array(model.configValues.keys.sorted()), id: \.self) { item in
                            HStack(alignment: .top) {
                                Text(item).font(.system(.caption, design: .monospaced)).foregroundStyle(.secondary).frame(width: 180, alignment: .leading)
                                Text(model.configValues[item]?.display ?? "")
                                    .font(.system(.caption, design: .monospaced)).textSelection(.enabled)
                                Spacer()
                                Button("Delete", role: .destructive) {
                                    Task {
                                        do { try await model.client.unsetConfig(key: item); await model.refreshAll() }
                                        catch { model.fail(error) }
                                    }
                                }
                                .font(.caption)
                            }
                            Divider()
                        }
                    }
                    .padding(16)
                }
                .frame(minWidth: 420, maxWidth: .infinity)

                VStack(alignment: .leading, spacing: 10) {
                    Text("Diagnostics").font(.headline)
                    Text(doctorOutput.isEmpty ? "Click “Run doctor” to refresh diagnostics." : doctorOutput)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                    Button("Run doctor") {
                        Task {
                            do {
                                let info = try await model.client.doctor()
                                doctorOutput = """
                                fish_harness: \(info.fish_harness ?? "—")
                                python: \(info.python ?? "—")
                                platform: \(info.platform ?? "—")
                                sandbox: \((info.sandbox ?? false) ? "available" : "unavailable")
                                home: \(info.home ?? "—")
                                cwd: \(info.cwd ?? "—")
                                model: \(info.model ?? "—") @ \(info.provider ?? "—")
                                permission_mode: \(info.permission_mode ?? "—")
                                approval_policy: \(info.approval_policy ?? "—")
                                """
                            } catch { model.fail(error) }
                        }
                    }
                    Spacer()
                }
                .padding(16)
                .frame(minWidth: 300, idealWidth: 340)
            }
        }
    }

    private func parseConfigValue(_ text: String) -> Any {
        if let data = text.data(using: .utf8),
           let parsed = try? JSONSerialization.jsonObject(with: data, options: [.allowFragments]) {
            return parsed
        }
        return text
    }
}
