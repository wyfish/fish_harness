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
    @Published var editingName: String? = nil
    @Published var pName: String = ""
    @Published var pBase: String = ""
    @Published var pKeyEnv: String = ""
    @Published var pDefaultModel: String = ""
    @Published var pApiMode: String = "chat_completions"
    @Published var pModels: String = ""
    @Published var pApiKey: String = ""
    @Published var keyDrafts: [String: String] = [:]
    @Published var testResults: [String: ProviderTestResult] = [:]
    @Published var testing: String? = nil
    @Published var catalogQuery: String = ""
    @Published var catalog: CatalogResponse? = nil
    @Published var loadingCatalog: Bool = false
    @Published var importing: Bool = false
    @Published var importSummary: ImportSummary? = nil
    @Published var modelQuery: String = ""
    @Published var expandedProviders: Set<String> = []
    @Published var newModelDrafts: [String: String] = [:]
    @Published var syncing: String? = nil
    @Published var syncMessages: [String: String] = [:]
    @Published var editingModelProvider: String? = nil
    @Published var editingModelOld: String = ""
    @Published var editingModelNew: String = ""
    @Published var editingModelContext: String = ""
}

struct ModelsView: View {
    @StateObject private var state = ModelsViewState()
    @EnvironmentObject var model: AppModel

    private var providerNames: [String] {
        var names = ["mock", "echo", "openai"]
        for key in model.providers.keys.sorted() where !names.contains(key) {
            names.append(key)
        }
        return names
    }

    private func providerName(_ value: String?) -> String {
        let raw = value ?? ""
        if raw.hasPrefix("custom:") { return String(raw.dropFirst("custom:".count)) }
        return raw
    }

    private var selectedOptions: [ModelOption] {
        let name = providerName(state.selectedProvider)
        if let options = model.modelsInfo?.models_by_provider?[name] {
            return options
        }
        if name == "echo" { return [ModelOption(id: "echo", name: "echo", context: 0, output: 0, reasoning: nil, tool_call: nil, source: "builtin", configured: true)] }
        if name == "mock" { return [ModelOption(id: "mock-model", name: "mock-model", context: 0, output: 0, reasoning: nil, tool_call: nil, source: "builtin", configured: true)] }
        return []
    }

    private var filteredOptions: [ModelOption] {
        let needle = state.modelQuery.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if needle.isEmpty { return selectedOptions }
        return selectedOptions.filter { $0.id.lowercased().contains(needle) || ($0.name ?? "").lowercased().contains(needle) }
    }

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("Models & Providers", subtitle: "当前模型、提供商连接、API Key 与 Hermes 目录") {
                HStack {
                    Button {
                        Task { await importFromHermes() }
                    } label: {
                        Label(state.importing ? "Importing…" : "Import from Hermes", systemImage: "square.and.arrow.down")
                    }
                    .disabled(state.importing)
                    Button("Refresh") { Task { await model.refreshAll(); await loadCatalog() } }
                }
            }
            Divider()
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    if let summary = state.importSummary { importBanner(summary) }
                    activeModelCard
                    providersCard
                    providerFormCard
                    catalogCard
                }
                .padding(16)
                .frame(maxWidth: 1000, alignment: .leading)
            }
        }
        .task { await loadCatalog() }
        .onAppear {
            if state.selectedModel.isEmpty { state.selectedModel = model.modelsInfo?.model ?? "echo" }
            if state.selectedProvider.isEmpty { state.selectedProvider = model.modelsInfo?.provider ?? "echo" }
        }
        .onChange(of: model.modelsInfo?.model) { value in
            if let value = value, state.selectedModel.isEmpty { state.selectedModel = value }
        }
        .onChange(of: model.modelsInfo?.provider) { value in
            if let value = value, state.selectedProvider.isEmpty { state.selectedProvider = value }
        }
    }

    // MARK: cards

    private func importBanner(_ summary: ImportSummary) -> some View {
        GroupBox {
            VStack(alignment: .leading, spacing: 4) {
                HStack {
                    Image(systemName: "checkmark.circle.fill").foregroundStyle(.green)
                    Text("Hermes import completed").fontWeight(.medium)
                    Spacer()
                    Button("Dismiss") { state.importSummary = nil }.font(.caption)
                }
                Text("Providers: \((summary.providers_imported ?? []).joined(separator: ", "))")
                    .font(.caption).textSelection(.enabled)
                if let active = summary.active_model {
                    Text("Active model: \(active.model ?? "—") @ \(active.provider ?? "—") · fallbacks \(summary.fallback_count ?? 0)")
                        .font(.caption).foregroundStyle(.secondary)
                }
                Text("Keys imported: \((summary.keys_imported ?? []).joined(separator: ", "))" +
                     ((summary.keys_existing ?? []).isEmpty ? "" : " · already present: \((summary.keys_existing ?? []).joined(separator: ", "))"))
                    .font(.caption2).foregroundStyle(.secondary).textSelection(.enabled)
            }
            .padding(4)
        }
    }

    private var activeModelCard: some View {
        GroupBox("Active model") {
            VStack(alignment: .leading, spacing: 10) {
                HStack(spacing: 24) {
                    KeyValueRow(key: "Model", value: model.modelsInfo?.model ?? "—")
                    KeyValueRow(key: "Provider", value: model.modelsInfo?.provider ?? "—")
                    if let window = model.modelsInfo?.active_context_window {
                        KeyValueRow(key: "Context window", value: "\(window) tokens")
                    }
                }
                HStack {
                    Text("Provider").foregroundStyle(.secondary).frame(width: 80, alignment: .leading)
                    Picker("Provider", selection: $state.selectedProvider) {
                        ForEach(providerNames, id: \.self) { item in
                            Text(item).tag(item)
                        }
                    }
                    .labelsHidden()
                    .frame(width: 220)
                    Text("Models loaded: \(selectedOptions.count)").font(.caption).foregroundStyle(.secondary)
                }
                HStack {
                    Text("Model").foregroundStyle(.secondary).frame(width: 80, alignment: .leading)
                    TextField("filter models…", text: $state.modelQuery).textFieldStyle(.roundedBorder).frame(width: 180)
                    Menu("Choose model (\(filteredOptions.count))") {
                        ForEach(filteredOptions.prefix(60)) { option in
                            Button("\(option.id) · ctx \(option.context ?? 0)") {
                                state.selectedModel = option.id
                            }
                        }
                    }
                    .frame(width: 210)
                }
                HStack {
                    Text("Selected").foregroundStyle(.secondary).frame(width: 80, alignment: .leading)
                    TextField("model id (missing model allowed — it will be added to provider)", text: $state.selectedModel)
                        .textFieldStyle(.roundedBorder)
                    Button("Set active") { Task { await applyModel() } }
                        .buttonStyle(.borderedProminent)
                        .disabled(state.selectedModel.trimmingCharacters(in: .whitespaces).isEmpty || state.selectedProvider.trimmingCharacters(in: .whitespaces).isEmpty)
                }
                if let option = selectedOptions.first(where: { $0.id == state.selectedModel }) {
                    Text("ctx \(option.context ?? 0) · out \(option.output ?? 0)\(option.reasoning == true ? " · reasoning" : "") · \(option.source ?? "configured")")
                        .font(.caption2).foregroundStyle(.secondary)
                }
            }
            .padding(6)
        }
    }

    private var providersCard: some View {
        GroupBox("Configured providers (\(model.providers.count))") {
            VStack(alignment: .leading, spacing: 10) {
                if model.providers.isEmpty {
                    Text("还没有自定义 provider。可以在下方表单添加，或从 Hermes 目录一键填充/导入。")
                        .font(.caption).foregroundStyle(.secondary)
                }
                ForEach(model.providers.keys.sorted(), id: \.self) { key in
                    providerRow(key)
                    if key != model.providers.keys.sorted().last { Divider() }
                }
            }
            .padding(6)
        }
    }

    @ViewBuilder
    private func providerRow(_ key: String) -> some View {
        let entry = model.providers[key]
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .top) {
                Image(systemName: "bolt.horizontal.circle").foregroundStyle(.blue)
                VStack(alignment: .leading, spacing: 2) {
                    HStack(spacing: 6) {
                        Text(key).fontWeight(.semibold)
                        if let name = entry?.name, name != key { Text(name).foregroundStyle(.secondary) }
                        Badge(text: entry?.transport ?? entry?.api_mode ?? "chat_completions", color: .blue)
                    }
                    Text(entry?.base_url ?? entry?.api ?? "—")
                        .font(.caption).foregroundStyle(.secondary).textSelection(.enabled)
                    Text("default: \(entry?.default_model ?? "—") · \(entry?.models_count ?? (entry?.models?.count ?? 0)) models · env \(entry?.key_env ?? "—")")
                        .font(.caption2).foregroundStyle(.secondary)
                }
                Spacer()
                keyBadge(entry?.key_status)
            }
            HStack(spacing: 8) {
                if let keyEnv = entry?.key_env, !keyEnv.isEmpty {
                    SecureField("API key for \(keyEnv)", text: Binding(
                        get: { state.keyDrafts[key] ?? "" },
                        set: { state.keyDrafts[key] = $0 }))
                        .textFieldStyle(.roundedBorder).frame(width: 220)
                    Button("Save key") { Task { await saveKey(key) } }
                        .disabled((state.keyDrafts[key] ?? "").isEmpty)
                }
                Button("Test") { Task { await test(key) } }.disabled(state.testing == key)
                if state.testing == key { ProgressView().controlSize(.small) }
                Button("Edit") { loadForm(key) }
                Button("Remove", role: .destructive) { Task { await remove(key) } }
            }
            if let result = state.testResults[key] {
                Text(resultSummary(result))
                    .font(.caption)
                    .foregroundStyle(result.ok == true ? .green : .red)
                    .textSelection(.enabled)
            }
            DisclosureGroup("Models (\((entry?.models ?? []).count))", isExpanded: Binding(
                get: { state.expandedProviders.contains(key) },
                set: { expanded in
                    if expanded { state.expandedProviders.insert(key) } else { state.expandedProviders.remove(key) }
                })) {
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(entry?.models ?? [], id: \.self) { mid in
                        modelRow(provider: key, model: mid, entry: entry)
                    }
                    HStack(spacing: 8) {
                        TextField("add model id", text: Binding(
                            get: { state.newModelDrafts[key] ?? "" },
                            set: { state.newModelDrafts[key] = $0 }))
                            .textFieldStyle(.roundedBorder).frame(width: 220)
                        Button("Add model") { Task { await addModel(key) } }
                            .disabled((state.newModelDrafts[key] ?? "").trimmingCharacters(in: .whitespaces).isEmpty)
                        Button("Sync from /models") { Task { await syncModels(key) } }
                            .disabled(state.syncing == key)
                        if state.syncing == key { ProgressView().controlSize(.small) }
                        Spacer()
                    }
                    if let message = state.syncMessages[key] {
                        Text(message).font(.caption2).foregroundStyle(.secondary).textSelection(.enabled)
                    }
                }
                .padding(.top, 4)
            }
        }
    }

    @ViewBuilder
    private func modelRow(provider: String, model mid: String, entry: ProviderEntry?) -> some View {
        if state.editingModelProvider == provider && state.editingModelOld == mid {
            HStack(spacing: 6) {
                TextField("new model id", text: $state.editingModelNew).textFieldStyle(.roundedBorder).frame(width: 200)
                TextField("context window override (optional)", text: $state.editingModelContext)
                    .textFieldStyle(.roundedBorder).frame(width: 200)
                Button("Save") { Task { await saveModelEdit(provider: provider) } }
                    .buttonStyle(.borderedProminent)
                    .disabled(state.editingModelNew.trimmingCharacters(in: .whitespaces).isEmpty)
                Button("Cancel") { resetModelEdit() }
            }
        } else {
            HStack(spacing: 6) {
                Image(systemName: "cpu").font(.caption).foregroundStyle(.secondary)
                VStack(alignment: .leading, spacing: 1) {
                    Text(mid).font(.system(.caption, design: .monospaced))
                    if let option = optionMetadata(provider: provider, model: mid) {
                        Text("ctx \(option.context ?? 0) · out \(option.output ?? 0)\(option.reasoning == true ? " · reasoning" : "")")
                            .font(.caption2).foregroundStyle(.secondary)
                    }
                }
                if entry?.default_model == mid { Badge(text: "default", color: .blue) }
                if model.modelsInfo?.model == mid && providerName(model.modelsInfo?.provider) == providerName(provider) {
                    Badge(text: "active", color: .green)
                }
                Spacer()
                Button("Use") {
                    state.selectedModel = mid
                    state.selectedProvider = provider
                    Task { await applyModel() }
                }
                Button("Edit") { beginModelEdit(provider: provider, model: mid) }
                Button("Delete", role: .destructive) { Task { await deleteModel(provider: provider, model: mid) } }
            }
        }
    }

    private func optionMetadata(provider: String, model mid: String) -> ModelOption? {
        if let options = model.modelsInfo?.models_by_provider?[provider],
           let found = options.first(where: { $0.id == mid }) {
            return found
        }
        return nil
    }

    @ViewBuilder
    private func keyBadge(_ status: KeyStatus?) -> some View {
        if status?.configured == true {
            Badge(text: "key set · \(status?.source ?? "")", color: .green)
        } else if let env = status?.key_env, !env.isEmpty {
            Badge(text: "key missing", color: .orange)
        } else {
            Badge(text: "no key env", color: .gray)
        }
    }

    private var providerFormCard: some View {
        GroupBox(state.editingName == nil ? "Add provider" : "Edit provider: \(state.editingName ?? "")") {
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    TextField("name (provider id)", text: $state.pName)
                        .textFieldStyle(.roundedBorder).disabled(state.editingName != nil)
                    TextField("base_url (e.g. https://api.deepseek.com/v1)", text: $state.pBase)
                        .textFieldStyle(.roundedBorder)
                }
                HStack {
                    TextField("key_env (e.g. DEEPSEEK_API_KEY)", text: $state.pKeyEnv).textFieldStyle(.roundedBorder)
                    Picker("API mode", selection: $state.pApiMode) {
                        Text("chat_completions").tag("chat_completions")
                        Text("codex_responses").tag("codex_responses")
                        Text("anthropic_messages").tag("anthropic_messages")
                    }.frame(width: 300)
                }
                HStack {
                    TextField("default_model", text: $state.pDefaultModel).textFieldStyle(.roundedBorder)
                    TextField("models (comma separated)", text: $state.pModels).textFieldStyle(.roundedBorder)
                }
                if state.editingName == nil {
                    SecureField("API key (optional; saved to home .env, never shown again)", text: $state.pApiKey)
                        .textFieldStyle(.roundedBorder)
                }
                HStack {
                    Button(state.editingName == nil ? "Add provider" : "Save changes") { Task { await saveProvider() } }
                        .buttonStyle(.borderedProminent)
                        .disabled(state.pName.trimmingCharacters(in: .whitespaces).isEmpty || state.pBase.trimmingCharacters(in: .whitespaces).isEmpty)
                    if state.editingName != nil {
                        Button("Cancel") { resetForm() }
                    }
                    Text("fish 目前只用 OpenAI chat_completions 调用；其它 api_mode 会保存并显示，但暂不切换传输实现。")
                        .font(.caption2).foregroundStyle(.secondary)
                }
            }
            .padding(6)
        }
    }

    private var catalogCard: some View {
        GroupBox("Hermes provider & model catalog") {
            VStack(alignment: .leading, spacing: 8) {
                if let counts = state.catalog?.counts {
                    Text("Bundled from Hermes models.dev cache + overlays: \(counts["providers"] ?? 0) providers · \(counts["models"] ?? 0) models")
                        .font(.caption).foregroundStyle(.secondary)
                }
                HStack {
                    TextField("Search providers or models (deepseek, claude, gpt-4o…)", text: $state.catalogQuery)
                        .textFieldStyle(.roundedBorder)
                        .onSubmit { Task { await loadCatalog() } }
                    Button("Search") { Task { await loadCatalog() } }
                    if !state.catalogQuery.isEmpty {
                        Button("Clear") {
                            state.catalogQuery = ""
                            Task { await loadCatalog() }
                        }
                    }
                }
                if state.loadingCatalog { ProgressView().controlSize(.small) }
                if let catalog = state.catalog {
                    if !catalog.providers.isEmpty {
                        Text("Providers (\(catalog.providers.count))").font(.caption).foregroundStyle(.secondary)
                        ForEach(Array(catalog.providers.prefix(12))) { provider in
                            HStack(alignment: .top) {
                                VStack(alignment: .leading, spacing: 2) {
                                    HStack(spacing: 6) {
                                        Text(provider.name).fontWeight(.medium)
                                        Text(provider.id).font(.caption).foregroundStyle(.secondary)
                                        if provider.is_aggregator == true { Badge(text: "aggregator", color: .purple) }
                                        if provider.auth_type != "api_key" {
                                            Badge(text: provider.auth_type ?? "", color: .gray)
                                        }
                                    }
                                    Text("\(provider.api ?? "—") · \(provider.models_count ?? 0) models · env \((provider.env ?? []).joined(separator: ", "))")
                                        .font(.caption2).foregroundStyle(.secondary).lineLimit(1)
                                    if let preview = provider.models_preview, !preview.isEmpty {
                                        Text(preview.joined(separator: ", "))
                                            .font(.caption2).foregroundStyle(.tertiary).lineLimit(1)
                                    }
                                }
                                Spacer()
                                if model.providers[provider.id] == nil {
                                    Button("Use in form") { useCatalogProvider(provider) }
                                } else {
                                    Button("Add all models") { Task { await addAllCatalogModels(provider) } }
                                        .disabled((provider.models_count ?? 0) == 0)
                                    Button("Edit") { useCatalogProvider(provider) }
                                }
                            }
                            Divider()
                        }
                    }
                    if !catalog.models.isEmpty {
                        Text("Models (\(catalog.models.count))").font(.caption).foregroundStyle(.secondary)
                        ForEach(Array(catalog.models.prefix(15))) { item in
                            HStack {
                                VStack(alignment: .leading, spacing: 1) {
                                    Text(item.id).font(.system(.caption, design: .monospaced))
                                    Text("\(item.provider ?? "") · ctx \(item.context ?? 0) · out \(item.output ?? 0)")
                                        .font(.caption2).foregroundStyle(.secondary)
                                }
                                Spacer()
                                if let provider = item.provider, model.providers[provider] != nil {
                                    Button("Add") { Task { await addCatalogModel(provider: provider, model: item.id) } }
                                }
                                Button("Use model") {
                                    guard let provider = item.provider else { return }
                                    state.selectedModel = item.id
                                    state.selectedProvider = provider
                                    Task { await applyModel() }
                                }
                                .disabled(item.provider == nil || (model.providers[item.provider ?? ""] == nil && !["mock", "echo"].contains(item.provider ?? "")))
                            }
                        }
                    }
                    if catalog.providers.isEmpty && catalog.models.isEmpty {
                        Text("No catalog matches.").font(.caption).foregroundStyle(.secondary)
                    }
                }
            }
            .padding(6)
        }
    }

    // MARK: actions

    private func applyModel() async {
        do {
            try await model.client.setModel(state.selectedModel.trimmingCharacters(in: .whitespaces),
                                            provider: state.selectedProvider.trimmingCharacters(in: .whitespaces))
            await model.refreshAll()
            model.flash("Active model updated")
        } catch { model.fail(error) }
    }

    private func loadCatalog() async {
        state.loadingCatalog = true
        defer { state.loadingCatalog = false }
        do {
            state.catalog = try await model.client.catalog(query: state.catalogQuery.trimmingCharacters(in: .whitespaces), limit: 40)
        } catch { model.fail(error) }
    }

    private func test(_ name: String) async {
        state.testing = name
        defer { state.testing = nil }
        do { state.testResults[name] = try await model.client.testProvider(name) }
        catch { model.fail(error) }
    }

    private func saveKey(_ name: String) async {
        let value = (state.keyDrafts[name] ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        guard !value.isEmpty else { return }
        do {
            try await model.client.setProviderKey(name, value: value)
            state.keyDrafts[name] = ""
            await model.refreshAll()
            model.flash("API key saved to home .env")
        } catch { model.fail(error) }
    }

    private func remove(_ name: String) async {
        do {
            try await model.client.removeProvider(name, force: true)
            await model.refreshAll()
            model.flash("Removed provider \(name)")
        } catch { model.fail(error) }
    }

    private func loadForm(_ name: String) {
        let entry = model.providers[name]
        state.editingName = name
        state.pName = name
        state.pBase = entry?.base_url ?? entry?.api ?? ""
        state.pKeyEnv = entry?.key_env ?? ""
        state.pDefaultModel = entry?.default_model ?? ""
        state.pApiMode = entry?.api_mode ?? entry?.transport ?? "chat_completions"
        state.pModels = (entry?.models ?? []).joined(separator: ", ")
        state.pApiKey = ""
    }

    private func resetForm() {
        state.editingName = nil
        state.pName = ""
        state.pBase = ""
        state.pKeyEnv = ""
        state.pDefaultModel = ""
        state.pApiMode = "chat_completions"
        state.pModels = ""
        state.pApiKey = ""
    }

    private func saveProvider() async {
        let modelsList = state.pModels.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
        var body: [String: Any] = [
            "name": state.pName.trimmingCharacters(in: .whitespaces),
            "base_url": state.pBase.trimmingCharacters(in: .whitespaces),
            "key_env": state.pKeyEnv.trimmingCharacters(in: .whitespaces),
            "default_model": state.pDefaultModel.trimmingCharacters(in: .whitespaces),
            "api_mode": state.pApiMode,
            "models": modelsList,
        ]
        do {
            if let editing = state.editingName {
                try await model.client.updateProvider(editing, body: body)
                model.flash("Provider \(editing) updated")
            } else {
                if !state.pApiKey.trimmingCharacters(in: .whitespaces).isEmpty {
                    body["api_key"] = state.pApiKey.trimmingCharacters(in: .whitespaces)
                }
                try await model.client.addProvider(body)
                model.flash("Provider \(body["name"] ?? "") added")
            }
            resetForm()
            await model.refreshAll()
        } catch { model.fail(error) }
    }

    private func useCatalogProvider(_ provider: CatalogProvider) {
        if model.providers[provider.id] != nil {
            loadForm(provider.id)
            return
        }
        let preview = provider.models_preview ?? []
        state.editingName = nil
        state.pName = provider.id
        state.pBase = provider.api ?? ""
        state.pKeyEnv = (provider.env ?? []).first ?? ""
        state.pDefaultModel = preview.first ?? ""
        state.pModels = preview.joined(separator: ", ")
        state.pApiMode = "chat_completions"
        state.pApiKey = ""
        model.flash("Filled provider form from catalog — review and click Add provider")
    }

    private func importFromHermes() async {
        state.importing = true
        defer { state.importing = false }
        do {
            let summary = try await model.client.importHermes()
            state.importSummary = summary
            await model.refreshAll()
            if let active = summary.active_model {
                if let value = active.model, !value.isEmpty { state.selectedModel = value }
                if let value = active.provider, !value.isEmpty { state.selectedProvider = value }
            }
            model.flash("Imported \(summary.providers_count ?? 0) providers from Hermes")
        } catch { model.fail(error) }
    }

    private func addModel(_ provider: String) async {
        let value = (state.newModelDrafts[provider] ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        guard !value.isEmpty else { return }
        do {
            try await model.client.addProviderModel(provider, model: value)
            state.newModelDrafts[provider] = ""
            await model.refreshAll()
            model.flash("Added model \(value) to \(provider)")
        } catch { model.fail(error) }
    }

    private func addCatalogModel(provider: String, model modelId: String) async {
        do {
            try await model.client.addProviderModel(provider, model: modelId)
            await model.refreshAll()
            model.flash("Added \(modelId) to \(provider)")
        } catch { model.fail(error) }
    }

    private func addAllCatalogModels(_ provider: CatalogProvider) async {
        do {
            let response = try await model.client.catalog(query: "", provider: provider.id, limit: 200)
            let ids = response.models.map { $0.id }
            guard !ids.isEmpty else {
                model.flash("No catalog models for \(provider.id)")
                return
            }
            try await model.client.addProviderModels(provider.id, models: ids)
            await model.refreshAll()
            model.flash("Merged \(ids.count) catalog models into \(provider.id)")
        } catch { model.fail(error) }
    }

    private func beginModelEdit(provider: String, model mid: String) {
        state.editingModelProvider = provider
        state.editingModelOld = mid
        state.editingModelNew = mid
        state.editingModelContext = ""
    }

    private func resetModelEdit() {
        state.editingModelProvider = nil
        state.editingModelOld = ""
        state.editingModelNew = ""
        state.editingModelContext = ""
    }

    private func saveModelEdit(provider: String) async {
        let newModel = state.editingModelNew.trimmingCharacters(in: .whitespacesAndNewlines)
        let contextText = state.editingModelContext.trimmingCharacters(in: .whitespacesAndNewlines)
        let contextWindow = contextText.isEmpty ? nil : Int(contextText)
        if !contextText.isEmpty && contextWindow == nil {
            model.fail(APIError(message: "context window override must be an integer"))
            return
        }
        do {
            try await model.client.renameProviderModel(provider, model: state.editingModelOld,
                                                       newModel: newModel, contextWindow: contextWindow)
            resetModelEdit()
            await model.refreshAll()
            model.flash("Updated model in \(provider)")
        } catch { model.fail(error) }
    }

    private func deleteModel(provider: String, model mid: String) async {
        do {
            try await model.client.deleteProviderModel(provider, model: mid)
            await model.refreshAll()
            model.flash("Deleted model \(mid) from \(provider)")
        } catch { model.fail(error) }
    }

    private func syncModels(_ provider: String) async {
        state.syncing = provider
        defer { state.syncing = nil }
        do {
            let result = try await model.client.syncProviderModels(provider)
            if result.ok == true {
                state.syncMessages[provider] = "Synced \(result.remote_count ?? 0) remote models · added \(result.added?.count ?? 0)"
            } else {
                state.syncMessages[provider] = "Sync failed: \(result.error ?? "unknown error")"
            }
            await model.refreshAll()
        } catch { model.fail(error) }
    }

    private func resultSummary(_ result: ProviderTestResult) -> String {
        if result.builtin == true { return "Builtin provider (no network check needed)" }
        if result.ok == true {
            let tools = (result.models ?? []).prefix(6).joined(separator: ", ")
            return "Connection OK (HTTP \(result.status ?? 200)) · models: \(tools)"
        }
        return "Connection failed: \(result.error ?? "unknown error")"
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
    @Published var search: String = ""
    @Published var schema: ConfigSchemaResponse? = nil
    @Published var drafts: [String: String] = [:]
    @Published var loading: Bool = false
    @Published var showRaw: Bool = false
    @Published var key: String = ""
    @Published var value: String = ""
    @Published var doctorOutput: String = ""
    @Published var activeProvider: String = ""
    @Published var activeModel: String = ""
    @Published var modelFilter: String = ""
}

struct ConfigFieldRow: View {
    let field: ConfigField
    @Binding var draft: String
    let onSave: () -> Void
    let onReset: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack(spacing: 6) {
                Text(field.label).fontWeight(.medium)
                if field.modified == true { Badge(text: "modified", color: .orange) }
                Spacer()
                Text(field.key).font(.system(.caption2, design: .monospaced)).foregroundStyle(.secondary)
            }
            if let description = field.description, !description.isEmpty {
                Text(description).font(.caption).foregroundStyle(.secondary)
            }
            switch field.type {
            case "bool":
                Toggle(isOn: Binding(get: { draft == "true" }, set: { newValue in
                    draft = newValue ? "true" : "false"
                    onSave()
                })) {
                    Text(draft == "true" ? "Enabled" : "Disabled").font(.caption)
                }
                .toggleStyle(.switch)
            case "select":
                HStack {
                    Picker("", selection: $draft) {
                        ForEach(field.options ?? [], id: \.self) { option in
                            Text(option).tag(option)
                        }
                    }
                    .labelsHidden()
                    .frame(maxWidth: 300)
                    Button("Apply") { onSave() }
                        .disabled(draft == (field.value?.display ?? ""))
                }
            case "textarea":
                VStack(alignment: .leading, spacing: 4) {
                    TextEditor(text: $draft)
                        .font(.system(.caption, design: .monospaced))
                        .frame(minHeight: 70, maxHeight: 120)
                        .overlay(RoundedRectangle(cornerRadius: 6).stroke(Color.secondary.opacity(0.25)))
                    Button("Save") { onSave() }
                        .disabled(draft == (field.value?.display ?? ""))
                }
            default:
                HStack {
                    TextField(field.type == "number" ? "number" : "value", text: $draft)
                        .textFieldStyle(.roundedBorder)
                        .frame(maxWidth: 320)
                    Button("Save") { onSave() }
                        .disabled(draft == (field.value?.display ?? ""))
                }
            }
            if field.modified == true {
                Button("Reset to default") { onReset() }
                    .font(.caption).foregroundStyle(.secondary).buttonStyle(.plain)
            }
        }
        .padding(.vertical, 3)
    }
}

struct ConfigView: View {
    @StateObject private var state = ConfigViewState()
    @EnvironmentObject var model: AppModel

    private var providerNames: [String] {
        var names = ["mock", "echo", "openai"]
        for key in (model.modelsInfo?.providers ?? []) + model.providers.keys.sorted() where !names.contains(key) {
            names.append(key)
        }
        return names
    }

    private func providerName(_ value: String?) -> String {
        let raw = value ?? ""
        if raw.hasPrefix("custom:") { return String(raw.dropFirst("custom:".count)) }
        return raw
    }

    private var switchOptions: [ModelOption] {
        let name = providerName(state.activeProvider)
        if let options = model.modelsInfo?.models_by_provider?[name] { return options }
        if name == "echo" { return [ModelOption(id: "echo", name: "echo", context: 0, output: 0, reasoning: nil, tool_call: nil, source: "builtin", configured: true)] }
        if name == "mock" { return [ModelOption(id: "mock-model", name: "mock-model", context: 0, output: 0, reasoning: nil, tool_call: nil, source: "builtin", configured: true)] }
        return []
    }

    private var filteredSwitchOptions: [ModelOption] {
        let needle = state.modelFilter.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if needle.isEmpty { return switchOptions }
        return switchOptions.filter { $0.id.lowercased().contains(needle) }
    }

    private func switchModel() async {
        let provider = state.activeProvider.trimmingCharacters(in: .whitespaces)
        let modelId = state.activeModel.trimmingCharacters(in: .whitespaces)
        guard !provider.isEmpty, !modelId.isEmpty else { return }
        do {
            try await model.client.setModel(modelId, provider: provider)
            await model.refreshAll()
            await loadSchema()
            model.flash("Active model set to \(modelId) @ \(provider)")
        } catch { model.fail(error) }
    }

    private var filteredGroups: [ConfigGroup] {
        guard let groups = state.schema?.groups else { return [] }
        let needle = state.search.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if needle.isEmpty { return groups }
        return groups.compactMap { group in
            let fields = group.fields.filter { field in
                field.key.lowercased().contains(needle)
                    || field.label.lowercased().contains(needle)
                    || (field.description ?? "").lowercased().contains(needle)
            }
            if fields.isEmpty { return nil }
            return ConfigGroup(id: group.id, title: group.title, description: group.description, fields: fields)
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            PageHeader("Config", subtitle: "分组配置、搜索与类型化编辑（参考 Hermes Desktop Settings）") {
                HStack {
                    Button("Run doctor") { Task { await runDoctor() } }
                    Button("Refresh") {
                        Task { await loadSchema(); await model.refreshAll() }
                    }
                }
            }
            Divider()
            VStack(alignment: .leading, spacing: 8) {
                GroupBox("Active model") {
                    VStack(alignment: .leading, spacing: 6) {
                        HStack(spacing: 10) {
                            Text("Provider").foregroundStyle(.secondary).frame(width: 70, alignment: .leading)
                            Picker("Provider", selection: $state.activeProvider) {
                                ForEach(providerNames, id: \.self) { item in Text(item).tag(item) }
                            }
                            .labelsHidden().frame(width: 200)
                            Text("Model").foregroundStyle(.secondary).frame(width: 55, alignment: .leading)
                            TextField("filter models…", text: $state.modelFilter)
                                .textFieldStyle(.roundedBorder).frame(width: 150)
                            Menu("Choose (\(filteredSwitchOptions.count))") {
                                ForEach(filteredSwitchOptions.prefix(60)) { option in
                                    Button("\(option.id) · ctx \(option.context ?? 0)") {
                                        state.activeModel = option.id
                                    }
                                }
                            }
                            .frame(width: 170)
                        }
                        HStack(spacing: 10) {
                            Text("Selected").foregroundStyle(.secondary).frame(width: 70, alignment: .leading)
                            TextField("model id (missing model will be added to provider)", text: $state.activeModel)
                                .textFieldStyle(.roundedBorder).frame(maxWidth: 320)
                            Button("Set active") { Task { await switchModel() } }
                                .buttonStyle(.borderedProminent)
                                .disabled(state.activeModel.trimmingCharacters(in: .whitespaces).isEmpty || state.activeProvider.trimmingCharacters(in: .whitespaces).isEmpty)
                            Text("current: \(model.modelsInfo?.model ?? "—") @ \(model.modelsInfo?.provider ?? "—") · ctx \(model.modelsInfo?.active_context_window ?? 0)")
                                .font(.caption2).foregroundStyle(.secondary)
                        }
                    }
                    .padding(4)
                }
                .padding(.horizontal, 16)
                HStack {
                    Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                    TextField("Search settings (context, compact, memory, permission…)", text: $state.search)
                        .textFieldStyle(.roundedBorder)
                    if !state.search.isEmpty {
                        Button("Clear") { state.search = "" }
                    }
                }
                .padding(.horizontal, 16)
                .padding(.top, 10)
                ScrollView {
                    VStack(alignment: .leading, spacing: 14) {
                        if state.loading { ProgressView("Loading config schema…").padding(.vertical, 6) }
                        if filteredGroups.isEmpty && !state.loading {
                            Text("No matching settings.").font(.caption).foregroundStyle(.secondary)
                        }
                        ForEach(filteredGroups) { group in
                            GroupBox {
                                VStack(alignment: .leading, spacing: 8) {
                                    ForEach(group.fields) { field in
                                        ConfigFieldRow(
                                            field: field,
                                            draft: draftBinding(field.key),
                                            onSave: { Task { await saveField(field) } },
                                            onReset: { Task { await resetField(field) } })
                                        if field.key != group.fields.last?.key { Divider() }
                                    }
                                }
                                .padding(6)
                            } label: {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(group.title).font(.headline)
                                    if let description = group.description, !description.isEmpty {
                                        Text(description).font(.caption).foregroundStyle(.secondary)
                                    }
                                }
                            }
                        }
                        GroupBox("Advanced: raw config & diagnostics") {
                            VStack(alignment: .leading, spacing: 8) {
                                Toggle("Show raw config editor", isOn: $state.showRaw)
                                if state.showRaw {
                                    HStack {
                                        TextField("key (dotted)", text: $state.key).textFieldStyle(.roundedBorder)
                                        TextField("value (JSON or text)", text: $state.value).textFieldStyle(.roundedBorder)
                                        Button("Set") { Task { await setRaw() } }.disabled(state.key.isEmpty)
                                    }
                                    ForEach(Array(model.configValues.keys.sorted()), id: \.self) { item in
                                        HStack(alignment: .top) {
                                            Text(item)
                                                .font(.system(.caption, design: .monospaced))
                                                .foregroundStyle(.secondary)
                                                .frame(width: 220, alignment: .leading)
                                            Text(model.configValues[item]?.display ?? "")
                                                .font(.system(.caption, design: .monospaced))
                                                .textSelection(.enabled)
                                            Spacer()
                                            Button("Delete", role: .destructive) {
                                                Task {
                                                    do {
                                                        try await model.client.unsetConfig(key: item)
                                                        await loadSchema()
                                                        await model.refreshAll()
                                                    } catch { model.fail(error) }
                                                }
                                            }
                                            .font(.caption)
                                        }
                                        Divider()
                                    }
                                }
                                Divider()
                                if state.doctorOutput.isEmpty {
                                    Text("Click “Run doctor” to refresh diagnostics.").font(.caption).foregroundStyle(.secondary)
                                } else {
                                    Text(state.doctorOutput)
                                        .font(.system(.caption, design: .monospaced))
                                        .textSelection(.enabled)
                                }
                            }
                            .padding(6)
                        }
                    }
                    .padding(16)
                    .frame(maxWidth: 1000, alignment: .leading)
                }
            }
        }
        .task { await loadSchema() }
        .onAppear {
            if state.activeProvider.isEmpty {
                state.activeProvider = providerName(model.modelsInfo?.provider) == "" ? "echo" : providerName(model.modelsInfo?.provider)
            }
            if state.activeModel.isEmpty { state.activeModel = model.modelsInfo?.model ?? "" }
        }
    }

    private func draftBinding(_ key: String) -> Binding<String> {
        Binding(get: { state.drafts[key] ?? "" }, set: { state.drafts[key] = $0 })
    }

    private func loadSchema() async {
        state.loading = true
        defer { state.loading = false }
        do {
            let schema = try await model.client.configSchema()
            state.schema = schema
            var drafts: [String: String] = [:]
            for group in schema.groups {
                for field in group.fields {
                    drafts[field.key] = field.value?.display ?? ""
                }
            }
            state.drafts = drafts
        } catch { model.fail(error) }
    }

    private func saveField(_ field: ConfigField) async {
        let draft = (state.drafts[field.key] ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let value: Any
        if field.type == "bool" {
            value = (draft == "true")
        } else if field.type == "number" {
            if let intValue = Int(draft) {
                value = intValue
            } else if let doubleValue = Double(draft) {
                value = doubleValue
            } else {
                model.fail(APIError(message: "Invalid number for \(field.label)"))
                return
            }
        } else {
            value = state.drafts[field.key] ?? ""
        }
        do {
            try await model.client.setConfig(key: field.key, value: value)
            await loadSchema()
            await model.refreshAll()
            model.flash("Saved \(field.label)")
        } catch { model.fail(error) }
    }

    private func resetField(_ field: ConfigField) async {
        do {
            try await model.client.unsetConfig(key: field.key)
            await loadSchema()
            await model.refreshAll()
            model.flash("Reset \(field.label) to default")
        } catch { model.fail(error) }
    }

    private func setRaw() async {
        do {
            try await model.client.setConfig(key: state.key, value: parseConfigValue(state.value))
            state.key = ""
            state.value = ""
            await loadSchema()
            await model.refreshAll()
        } catch { model.fail(error) }
    }

    private func runDoctor() async {
        do {
            let info = try await model.client.doctor()
            state.doctorOutput = """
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

    private func parseConfigValue(_ text: String) -> Any {
        if let data = text.data(using: .utf8),
           let parsed = try? JSONSerialization.jsonObject(with: data, options: [.allowFragments]) {
            return parsed
        }
        return text
    }
}
