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

private func cronStateLabel(_ value: String?) -> String {
    switch value {
    case nil: return "未知"
    case "scheduled": return "已调度"
    case "paused": return "已暂停"
    case "running": return "运行中"
    case "failed": return "失败"
    case "ok", "success", "completed": return "成功"
    default: return value ?? "未知"
    }
}

func trustLabel(_ value: String?) -> String {
    switch value {
    case "full": return "完全信任"
    case "prompt": return "每次询问"
    case "deny": return "拒绝"
    default: return value ?? "完全信任"
    }
}

func authLabel(_ value: String?) -> String {
    switch value {
    case "oauth_device_code": return "OAuth 设备码"
    case "oauth_external": return "OAuth 外部登录"
    case "external_process": return "外部进程"
    case "aws_sdk": return "AWS SDK"
    case "vertex": return "Vertex"
    default: return value ?? "API Key"
    }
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
            PageHeader("工作区", subtitle: "项目、目录分区与当前工作区") {
                Button("刷新") { Task { await model.refreshAll() } }
            }
            Divider()
            HSplitView {
                List(selection: $state.selected) {
                    ForEach(model.workspaces) { ws in
                        VStack(alignment: .leading, spacing: 2) {
                            HStack {
                                Text(ws.name).fontWeight(.medium)
                                if ws.slug == "default" { Badge(text: "默认") }
                            }
                            Text(ws.primary_path).font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                        }
                        .tag(ws.slug)
                    }
                }
                .frame(minWidth: 220, idealWidth: 250)

                AdaptiveScrollView {
                    VStack(alignment: .leading, spacing: 14) {
                        if let slug = selected, let ws = model.workspaces.first(where: { $0.slug == slug }) {
                            HStack {
                                Text(ws.name).font(FishFont.section)
                                Badge(text: ws.slug)
                                Spacer()
                            }
                            KeyValueRow(key: "路径", value: ws.primary_path)
                            if let folders = ws.folders, !folders.isEmpty {
                                Text("文件夹").font(FishFont.ui).foregroundStyle(.secondary)
                                ForEach(folders, id: \.self) { folder in
                                    HStack {
                                        Text(folder).font(FishFont.body).textSelection(.enabled)
                                        Spacer()
                                        Button("移除") {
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
                                Button("添加文件夹…") {
                                    if let path = choosePath(title: "Add folder partition") {
                                        Task {
                                            do {
                                                try await model.client.addFolder(ws.slug, path: path)
                                                await model.refreshAll()
                                            } catch { model.fail(error) }
                                        }
                                    }
                                }
                                Button("设为当前") {
                                    Task {
                                        do {
                                            try await model.client.useWorkspace(ws.slug)
                                            model.flash("当前工作区：\(ws.slug)")
                                            await model.refreshAll()
                                        } catch { model.fail(error) }
                                    }
                                }
                                Button("解析路径…") {
                                    if let path = choosePath(title: "Resolve workspace for path") {
                                        Task {
                                            do {
                                                let resolved = try await model.client.resolveWorkspace(path: path)
                                                model.flash("\(path) → workspace \(resolved.slug)")
                                            } catch { model.fail(error) }
                                        }
                                    }
                                }
                                Button("删除", role: .destructive) {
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
                            Text("选择一个工作区，或在下方新建。").foregroundStyle(.secondary)
                        }
                        Divider()
                        Text("新建工作区").font(FishFont.section)
                        TextField("名称", text: $state.newName).textFieldStyle(.roundedBorder)
                        TextField("描述", text: $state.newDescription).textFieldStyle(.roundedBorder)
                        HStack {
                            TextField("路径", text: $state.newPath).textFieldStyle(.roundedBorder)
                            Button("Choose…") { if let path = choosePath(title: "工作区根目录") { newPath = path } }
                        }
                        Button("创建工作区") {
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
    @Published var pane = "jobs"
    @Published var selected: String?
    @Published var statusFilter = "all"
    @Published var jobSearch = ""
    @Published var logs: [CronLog] = []
    @Published var name: String = ""
    @Published var schedule: String = "every 30m"
    @Published var mode: String = "prompt"
    @Published var prompt: String = ""
    @Published var script: String = ""
    @Published var expandedLogId: String?
    @Published var templateId: String?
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
            PageHeader("例行任务", subtitle: "让智能体在你选定的时间自动完成工作，并把结果发给你。") {
                HStack(spacing: 8) {
                    TextField("搜索自动化任务", text: $state.jobSearch)
                        .textFieldStyle(.roundedBorder).frame(width: 200)
                    Menu("新建任务") {
                        Button("智能体提示词任务") { state.mode = "prompt" }
                        Button("Shell 脚本任务") { state.mode = "script" }
                    }
                    Button("刷新") { Task { await model.refreshAll() } }
                }
            }
            HStack(spacing: 6) {
                HStack(spacing: 4) {
                    Button { state.pane = "jobs" } label: {
                        Text("任务").font(FishFont.ui)
                            .fontWeight(state.pane == "jobs" ? .semibold : .regular)
                            .foregroundStyle(state.pane == "jobs" ? Color.white : Color.accentColor)
                            .padding(.horizontal, 12).padding(.vertical, 5)
                            .background(RoundedRectangle(cornerRadius: 6)
                                .fill(state.pane == "jobs" ? Color.accentColor : Color.accentColor.opacity(0.12)))
                    }
                    .buttonStyle(.plain)
                    Button { state.pane = "inbox" } label: {
                        Text(inboxTabTitle).font(FishFont.ui)
                            .fontWeight(state.pane == "inbox" ? .semibold : .regular)
                            .foregroundStyle(state.pane == "inbox" ? Color.white : Color.accentColor)
                            .padding(.horizontal, 12).padding(.vertical, 5)
                            .background(RoundedRectangle(cornerRadius: 6)
                                .fill(state.pane == "inbox" ? Color.accentColor : Color.accentColor.opacity(0.12)))
                    }
                    .buttonStyle(.plain)
                }
                if state.pane == "jobs" {
                    Picker("状态", selection: $state.statusFilter) {
                        Text("全部").tag("all")
                        Text("已开启").tag("enabled")
                        Text("已暂停").tag("paused")
                        Text("已结束").tag("finished")
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                    .frame(width: 340)
                }
                Spacer()
            }
            .padding(.horizontal, 16).padding(.vertical, 6)
            Divider()
            if state.pane == "inbox" {
                InboxView(embedded: true) { id in
                    state.selected = id
                    state.pane = "jobs"
                }
            } else {
            HSplitView {
                AdaptiveScrollView {
                    VStack(alignment: .leading, spacing: 12) {
                        ForEach(groupedJobs, id: \.0) { group in
                            VStack(alignment: .leading, spacing: 6) {
                                HStack(spacing: 6) {
                                    Text(group.0).font(FishFont.meta).fontWeight(.semibold).foregroundStyle(.secondary)
                                    Text("\(group.1.count)").font(FishFont.meta).foregroundStyle(.secondary)
                                }
                                if group.1.isEmpty {
                                    Text("暂无").font(FishFont.meta).foregroundStyle(.tertiary)
                                }
                                ForEach(group.1) { job in
                                    Button {
                                        state.selected = job.id
                                    } label: {
                                        VStack(alignment: .leading, spacing: 2) {
                                            HStack {
                                                Text(job.name ?? job.id).font(FishFont.ui).fontWeight(.medium)
                                                Spacer()
                                                Badge(text: cronStateLabel(job.state),
                                                      color: job.state == "paused" ? .orange : (job.state == "finished" || job.state == "completed" ? .secondary : .green))
                                            }
                                            Text(job.schedule_display ?? "").font(FishFont.meta).foregroundStyle(.secondary)
                                        }
                                        .padding(8)
                                        .frame(maxWidth: .infinity, alignment: .leading)
                                        .background(RoundedRectangle(cornerRadius: 7)
                                            .fill(state.selected == job.id ? Color.accentColor.opacity(0.16) : Color(nsColor: .controlBackgroundColor)))
                                    }
                                    .buttonStyle(.plain)
                                }
                            }
                        }
                    }
                    .padding(12)
                }
                .frame(minWidth: 220, idealWidth: 250)
                .task { await model.loadCronTemplates() }
                .onChange(of: selected) { id in
                    guard let id = id else { logs = []; return }
                    loadLogs(id)
                }

                AdaptiveScrollView {
                    VStack(alignment: .leading, spacing: 14) {
                        if let id = selected, let job = model.cronJobs.first(where: { $0.id == id }) {
                            HStack {
                                Text(job.name ?? id).font(FishFont.section)
                                Badge(text: cronStateLabel(job.state), color: job.state == "scheduled" ? .green : .orange)
                                Spacer()
                            }
                            KeyValueRow(key: "调度", value: job.schedule_display ?? "—")
                            KeyValueRow(key: "下次运行", value: job.next_run_at ?? "—")
                            KeyValueRow(key: "上次运行", value: job.last_run_at ?? "—")
                            KeyValueRow(key: "上次状态", value: job.last_status ?? "—")
                            KeyValueRow(key: "提示词", value: job.prompt ?? "—")
                            KeyValueRow(key: "脚本", value: job.script ?? "—")
                            if let lastError = job.last_error { KeyValueRow(key: "上次错误", value: lastError) }
                            HStack {
                                Button("立即运行") {
                                    Task {
                                        do {
                                            let result = try await model.client.cronAction(id, "run")
                                            model.flash("运行结果：\(result.status ?? "?") — \(result.output ?? result.error ?? "")")
                                            await model.refreshAll()
                                            loadLogs(id)
                                        } catch { model.fail(error) }
                                    }
                                }
                                Button("暂停") {
                                    Task {
                                        do { _ = try await model.client.cronAction(id, "pause"); await model.refreshAll() }
                                        catch { model.fail(error) }
                                    }
                                }
                                Button("恢复") {
                                    Task {
                                        do { _ = try await model.client.cronAction(id, "resume"); await model.refreshAll() }
                                        catch { model.fail(error) }
                                    }
                                }
                                Button("删除", role: .destructive) {
                                    Task {
                                        do { try await model.client.deleteCron(id); selected = nil; await model.refreshAll() }
                                        catch { model.fail(error) }
                                    }
                                }
                            }
                            Text("执行日志").font(FishFont.ui).foregroundStyle(.secondary)
                            ForEach(logs) { entry in
                                let expanded = state.expandedLogId == entry.id
                                VStack(alignment: .leading, spacing: 4) {
                                    HStack(spacing: 6) {
                                        Text(entry.started_at?.prefix(19) ?? "").font(FishFont.meta).foregroundStyle(.secondary)
                                        Badge(text: entry.status == "ok" ? "成功" : (entry.status ?? "?"), color: entry.status == "ok" ? .green : .red)
                                        if let ms = entry.duration_ms {
                                            Text("耗时 \(ms) ms").font(FishFont.meta).foregroundStyle(.secondary)
                                        }
                                        Spacer()
                                        Button(expanded ? "收起输出" : "查看完整输出") {
                                            state.expandedLogId = expanded ? nil : entry.id
                                        }
                                        .font(FishFont.meta)
                                        .buttonStyle(.link)
                                        .accessibilityLabel(expanded ? "收起输出" : "查看完整输出")
                                    }
                                    Text(expanded ? (entry.output ?? entry.error ?? "") : String((entry.output ?? entry.error ?? "").prefix(300)))
                                        .font(expanded ? FishFont.mono : FishFont.ui)
                                        .textSelection(.enabled)
                                        .frame(maxWidth: .infinity, alignment: .leading)
                                    if expanded {
                                        VStack(alignment: .leading, spacing: 3) {
                                            Text("执行详情").font(FishFont.meta).fontWeight(.semibold).foregroundStyle(.secondary)
                                            Text("退出码：\(entry.exit_code.map(String.init) ?? "—")").font(FishFont.meta).foregroundStyle(.secondary)
                                            if let started = entry.started_at { Text("开始：\(started)").font(FishFont.meta).foregroundStyle(.secondary) }
                                            if let finished = entry.finished_at { Text("结束：\(finished)").font(FishFont.meta).foregroundStyle(.secondary) }
                                            if let error = entry.error, !error.isEmpty {
                                                Text("错误：\(error)").font(FishFont.meta).foregroundStyle(.red).textSelection(.enabled)
                                            }
                                        }
                                    }
                                }
                                .padding(6)
                                .background(.quaternary.opacity(0.4), in: RoundedRectangle(cornerRadius: 6))
                            }
                        } else {
                            Text("选择一个任务，或在下方新建。").foregroundStyle(.secondary)
                        }
                        Divider()
                        if !model.cronTemplates.isEmpty {
                            VStack(alignment: .leading, spacing: 6) {
                                Text("推荐模板").font(FishFont.section)
                                Text("从模板开始").font(FishFont.meta).foregroundStyle(.secondary)
                                Text("选择一个常见场景，自动填入名称、调度与提示词；也可以直接创建。")
                                    .font(FishFont.meta).foregroundStyle(.secondary)
                                ScrollView(.horizontal, showsIndicators: false) {
                                    HStack(alignment: .top, spacing: 10) {
                                        ForEach(model.cronTemplates) { template in
                                            templateCard(template)
                                        }
                                    }
                                    .padding(.vertical, 2)
                                }
                            }
                            Divider()
                        }
                        Text("新建例行任务").font(FishFont.section)
                        TextField("名称", text: $state.name).textFieldStyle(.roundedBorder)
                        HStack {
                            TextField("调度表达式（如 every 30m、in 2h、*/5 * * * *）", text: $state.schedule)
                                .textFieldStyle(.roundedBorder)
                            Menu("预设") {
                                Button("每 5 分钟") { schedule = "every 5m" }
                                Button("每 30 分钟") { schedule = "every 30m" }
                                Button("每 1 小时") { schedule = "every 1h" }
                                Button("*/15 * * * *") { schedule = "*/15 * * * *" }
                                Button("0 9 * * 1") { schedule = "0 9 * * 1" }
                            }
                            .frame(width: 90)
                        }
                        Picker("模式", selection: $state.mode) {
                            Text("智能体提示词").tag("prompt")
                            Text("Shell 脚本").tag("script")
                        }
                        .pickerStyle(.segmented)
                        if mode == "prompt" {
                            TextField("提示词", text: $state.prompt, axis: .vertical).lineLimit(2...5).textFieldStyle(.roundedBorder)
                        } else {
                            TextField("脚本（sh -c）", text: $state.script, axis: .vertical).lineLimit(2...5).textFieldStyle(.roundedBorder)
                        }
                        Button("创建任务") {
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
    }

    private var inboxTabTitle: String {
        let unread = model.inbox?.unread ?? 0
        return unread > 0 ? "运行结果 (\(unread))" : "运行结果"
    }

    private func templateCard(_ template: CronTemplate) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 6) {
                Image(systemName: template.icon ?? "calendar").font(FishFont.meta).foregroundStyle(Color.accentColor)
                Text(template.name).font(FishFont.ui).fontWeight(.medium)
                Spacer(minLength: 4)
                if let category = template.category, !category.isEmpty {
                    Text(category).font(FishFont.meta).foregroundStyle(.secondary)
                }
            }
            Text(template.description).font(FishFont.meta).foregroundStyle(.secondary)
                .lineLimit(3).fixedSize(horizontal: false, vertical: true)
            Text(template.schedule).font(FishFont.meta).foregroundStyle(.tertiary)
            HStack(spacing: 6) {
                Button("使用模板") { applyTemplate(template) }
                    .font(FishFont.meta)
                    .buttonStyle(.bordered)
                    .help("使用模板 \(template.name)")
                    .accessibilityLabel("使用模板 \(template.name)")
                Button("立即创建") { Task { await createFromTemplate(template) } }
                    .font(FishFont.meta)
                    .buttonStyle(.borderedProminent)
                    .help("从模板创建 \(template.name)")
                    .accessibilityLabel("从模板创建 \(template.name)")
            }
        }
        .padding(10)
        .frame(width: 240, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 9).fill(Color(nsColor: .controlBackgroundColor)))
        .overlay(RoundedRectangle(cornerRadius: 9).stroke(
            state.templateId == template.id ? Color.accentColor.opacity(0.7) : Color.clear, lineWidth: 1))
    }

    private func applyTemplate(_ template: CronTemplate) {
        state.templateId = template.id
        name = template.name
        schedule = template.schedule
        mode = template.mode ?? "prompt"
        prompt = template.prompt ?? ""
        script = template.script ?? ""
        model.flash("已填入模板：\(template.name)")
    }

    private func createFromTemplate(_ template: CronTemplate) async {
        do {
            let job = try await model.client.createCronFromTemplate(template.id)
            await model.refreshAll()
            selected = job.id
            model.flash("已从模板创建：\(job.name ?? template.name)")
        } catch { model.fail(error) }
    }

    private var groupedJobs: [(String, [CronJob])] {
        let needle = state.jobSearch.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let jobs = model.cronJobs.filter { job in
            if needle.isEmpty { return true }
            return (job.name ?? "").lowercased().contains(needle)
                || (job.prompt ?? "").lowercased().contains(needle)
                || (job.script ?? "").lowercased().contains(needle)
                || job.id.lowercased().contains(needle)
        }
        let planned = jobs.filter { !["paused", "finished", "completed", "ended"].contains($0.state ?? "") }
        let paused = jobs.filter { ($0.state ?? "") == "paused" }
        let finished = jobs.filter { ["finished", "completed", "ended"].contains($0.state ?? "") }
        switch state.statusFilter {
        case "enabled": return [("已开启", planned)]
        case "paused": return [("已暂停", paused)]
        case "finished": return [("已结束", finished)]
        default: return [("已计划", planned), ("已暂停", paused), ("已结束", finished)]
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
    @Published var installSource: String = ""
    @Published var detail: SkillDetail?
    @Published var showCreate = false
    @Published var newName = ""
    @Published var newDescription = ""
    @Published var newContent = ""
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
            PageHeader("技能", subtitle: "安装、更新、审计与外部技能源（Taps）") {
                HStack {
                    TextField("搜索已安装技能与技能源（名称、描述、全文）…", text: $model.skillsQuery)
                        .textFieldStyle(.roundedBorder).frame(width: 220)
                        .onSubmit { Task { await model.refreshAll() } }
                    Button("搜索") { Task { await model.refreshAll() } }
                }
            }
            Divider()
            Picker("", selection: $state.tab) {
                Text("已安装").tag("installed")
                Text("技能源").tag("taps")
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            .frame(width: 260)
            .padding(.vertical, 8)
            Divider()
            if tab == "installed" {
                ResponsiveBar {
                HStack(spacing: 10) {
                    Button("从文件夹安装…") {
                        if let path = choosePath(title: "Skill folder") { install(path) }
                    }
                    Button("从 zip 安装…") {
                        if let path = choosePath(title: "Skill zip", directories: false, extensions: ["zip"]) { install(path) }
                    }
                    TextField("Git URL 或本地路径", text: $state.installSource)
                        .textFieldStyle(.roundedBorder).frame(width: 240)
                        .onSubmit { install(state.installSource) }
                    Button("安装") { install(state.installSource) }
                        .disabled(state.installSource.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                        .help("从 Git/URL/路径安装技能")
                        .accessibilityLabel("从 Git/URL/路径安装技能")
                    Spacer()
                    Button("全部更新") {
                        Task {
                            do { try await model.client.updateSkill(nil); await model.refreshAll(); model.flash("已更新") }
                            catch { model.fail(error) }
                        }
                    }
                    Button("新建技能") { state.showCreate = true }
                        .help("新建技能")
                        .accessibilityLabel("新建技能")
                    Button("审计") {
                        Task {
                            do {
                                let report = try await model.client.auditSkills()
                                audited = report
                                model.flash(report.ok ? "审计通过（共 \(report.checked ?? 0) 个技能）" : "审计发现问题")
                            } catch { model.fail(error) }
                        }
                    }
                }
                }
                .padding(.horizontal, 16).padding(.bottom, 8)
                List {
                    ForEach(model.skills.filter { $0.source == nil || $0.source == "installed" }) { skill in
                        HStack {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(skill.name).fontWeight(.medium)
                                Text(skill.description ?? "").font(FishFont.ui).foregroundStyle(.secondary).lineLimit(2)
                                if let path = skill.path { Text(path).font(FishFont.meta).foregroundStyle(.tertiary).lineLimit(1) }
                            }
                            Spacer()
                            if let version = skill.version, !version.isEmpty { Badge(text: "v\(version)") }
                            Button("详情") { loadDetail(skill.name) }
                                .help("查看技能详情 \(skill.name)")
                                .accessibilityLabel("查看技能详情 \(skill.name)")
                            Button("更新") {
                                Task {
                                    do { try await model.client.updateSkill(skill.name); await model.refreshAll() }
                                    catch { model.fail(error) }
                                }
                            }
                            Button("卸载", role: .destructive) {
                                Task {
                                    do { try await model.client.uninstallSkill(skill.name); await model.refreshAll() }
                                    catch { model.fail(error) }
                                }
                            }
                        }
                    }
                    if model.skills.contains(where: { $0.source != nil && $0.source != "installed" }) {
                        Section(header: Text("来自技能源")) {
                            ForEach(model.skills.filter { $0.source != nil && $0.source != "installed" }) { hit in
                                HStack {
                                    VStack(alignment: .leading) {
                                        Text(hit.name)
                                        Text(hit.description ?? "").font(FishFont.ui).foregroundStyle(.secondary)
                                    }
                                    Spacer()
                                    Badge(text: hit.source ?? "技能源")
                                    Button("从技能源安装") {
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
                    ResponsiveBar {
                    HStack {
                        TextField("技能源名称", text: $state.tapName).textFieldStyle(.roundedBorder).frame(width: 140)
                        TextField("技能源位置（文件夹或索引 URL）", text: $state.tapLocation).textFieldStyle(.roundedBorder)
                        Button("Choose…") { if let path = choosePath(title: "技能源文件夹") { tapLocation = path } }
                        Button("添加技能源") {
                            Task {
                                do {
                                    try await model.client.addTap(name: tapName, location: tapLocation)
                                    tapName = ""; tapLocation = ""
                                    await model.refreshAll()
                                } catch { model.fail(error) }
                            }
                        }
                    }
                    }
                    List {
                        ForEach(Array(model.taps.keys.sorted()), id: \.self) { tap in
                            HStack {
                                VStack(alignment: .leading) {
                                    Text(tap).fontWeight(.medium)
                                    Text(model.taps[tap]?.location ?? "").font(FishFont.ui).foregroundStyle(.secondary)
                                }
                                Spacer()
                                TextField("技能名称", text: $state.tapInstallTarget).textFieldStyle(.roundedBorder).frame(width: 150)
                                Button("安装技能") {
                                    Task {
                                        do {
                                            try await model.client.installFromTap(tap: tap, skill: tapInstallTarget)
                                            await model.refreshAll()
                                            model.flash("已从 \(tap) 安装 \(tapInstallTarget)")
                                        } catch { model.fail(error) }
                                    }
                                }
                                .disabled(tapInstallTarget.isEmpty)
                                Button("移除", role: .destructive) {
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
        .sheet(item: $state.detail) { detail in
            SkillDetailSheet(detail: detail)
                .environmentObject(model)
        }
        .sheet(isPresented: $state.showCreate) {
            VStack(alignment: .leading, spacing: 10) {
                Text("新增技能").font(FishFont.section)
                TextField("技能名称（小写字母/数字/-/_）", text: $state.newName)
                    .textFieldStyle(.roundedBorder)
                TextField("技能描述", text: $state.newDescription)
                    .textFieldStyle(.roundedBorder)
                Text("SKILL.md 正文").font(FishFont.meta).foregroundStyle(.secondary)
                TextEditor(text: $state.newContent)
                    .font(FishFont.mono)
                    .frame(minHeight: 260)
                HStack {
                    Spacer()
                    Button("取消") { state.showCreate = false }
                    Button("创建技能") {
                        let name = state.newName.trimmingCharacters(in: .whitespacesAndNewlines)
                        guard !name.isEmpty else { return }
                        Task {
                            do {
                                _ = try await model.client.createSkill(name: name,
                                    description: state.newDescription, content: state.newContent)
                                state.newName = ""; state.newDescription = ""; state.newContent = ""
                                state.showCreate = false
                                await model.refreshAll()
                                model.flash("已新建技能 \(name)")
                            } catch { model.fail(error) }
                        }
                    }
                    .disabled(state.newName.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
            .padding(16)
            .frame(minWidth: 520, minHeight: 420)
        }
        .alert("技能审计", isPresented: Binding(get: { audited != nil }, set: { if !$0 { audited = nil } })) {
            Button("确定") { audited = nil }
        } message: {
            if let report = audited {
                Text("结果=\(report.ok ? "正常" : "异常") 已检查=\(report.checked ?? 0) 不一致=\(report.mismatched?.joined(separator: ", ") ?? "") 缺失=\(report.missing_skill?.joined(separator: ", ") ?? "")")
            }
        }
    }

    private func install(_ path: String) {
        let source = path.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !source.isEmpty else { return }
        Task {
            do {
                try await model.client.installSkill(source: source)
                await model.refreshAll()
                state.installSource = ""
                model.flash("已从 \(source) 安装技能")
            } catch { model.fail(error) }
        }
    }

    private func loadDetail(_ name: String) {
        Task {
            do { state.detail = try await model.client.skillDetail(name) }
            catch { model.fail(error) }
        }
    }
}

// MARK: - Skill detail sheet

final class SkillDetailSheetState: ObservableObject {
    @Published var file: SkillFilePreview?
    @Published var loadingFile = false
    @Published var editing = false
    @Published var editDraft: String = ""
    @Published var editDescription: String = ""
}

struct SkillDetailSheet: View {
    let detail: SkillDetail
    @EnvironmentObject var model: AppModel
    @Environment(\.dismiss) private var dismiss
    @StateObject private var state = SkillDetailSheetState()

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(detail.name).font(FishFont.section)
                    if let desc = detail.description, !desc.isEmpty {
                        Text(desc).font(FishFont.meta).foregroundStyle(.secondary)
                    }
                }
                Spacer()
                if state.editing {
                    Button("取消编辑") {
                        state.editing = false
                        state.editDraft = detail.skill_md ?? ""
                        state.editDescription = detail.description ?? ""
                    }.font(FishFont.ui)
                    Button("保存修改") { saveEdit(detail) }.font(FishFont.ui)
                } else {
                    Button("编辑") {
                        state.editDescription = detail.description ?? ""
                        state.editDraft = detail.skill_md ?? ""
                        state.editing = true
                    }.font(FishFont.ui)
                }
                Button("关闭") { dismiss() }.font(FishFont.ui)
            }
            .padding(16)
            Divider()
            HSplitView {
                AdaptiveScrollView {
                    VStack(alignment: .leading, spacing: 8) {
                        KeyValueRow(key: "版本", value: (detail.version?.isEmpty == false) ? "v\(detail.version ?? "")" : "—")
                        KeyValueRow(key: "来源", value: (detail.source?.isEmpty == false) ? (detail.source ?? "—") : "本地/项目技能")
                        KeyValueRow(key: "安装状态", value: detail.installed == true ? "已安装" : "项目/本地")
                        if let installedAt = detail.installed_at { KeyValueRow(key: "安装时间", value: installedAt) }
                        KeyValueRow(key: "路径", value: detail.path ?? "—")
                        Divider()
                        Text("文件").font(FishFont.section)
                        let files = detail.files ?? []
                        if files.isEmpty {
                            Text("没有其他文件。").font(FishFont.ui).foregroundStyle(.secondary)
                        }
                        ForEach(files) { file in
                            HStack(spacing: 6) {
                                Image(systemName: "doc").font(FishFont.meta).foregroundStyle(.secondary)
                                Text(file.path).font(FishFont.mono).lineLimit(1)
                                Spacer()
                                Text(byteLabel(file.size ?? 0)).font(FishFont.meta).foregroundStyle(.secondary)
                                Button("查看") {
                                    Task { await loadFile(file.path) }
                                }
                                .font(FishFont.meta)
                                .help("查看技能文件 \(file.path)")
                                .accessibilityLabel("查看技能文件 \(file.path)")
                            }
                            .padding(.vertical, 2)
                        }
                    }
                    .padding(14)
                }
                .frame(minWidth: 280, idealWidth: 320)
                AdaptiveScrollView {
                    VStack(alignment: .leading, spacing: 8) {
                        HStack {
                            Text(state.file?.path ?? "SKILL.md").font(FishFont.ui).fontWeight(.medium)
                            Spacer()
                            if state.file != nil {
                                Button("返回 SKILL.md") { state.file = nil }
                                    .font(FishFont.meta)
                                    .help("返回 SKILL.md")
                                    .accessibilityLabel("返回 SKILL.md")
                            }
                        }
                        if state.loadingFile {
                            HStack(spacing: 6) {
                                ProgressView().controlSize(.small)
                                Text("正在读取文件…").font(FishFont.meta).foregroundStyle(.secondary)
                            }
                        }
                        if state.editing {
                            TextField("技能描述", text: $state.editDescription)
                                .textFieldStyle(.roundedBorder)
                            TextEditor(text: $state.editDraft)
                                .font(FishFont.mono)
                                .frame(minHeight: 320)
                        } else {
                            Text(state.file?.content ?? detail.skill_md ?? "")
                                .font(FishFont.mono)
                                .textSelection(.enabled)
                                .frame(maxWidth: .infinity, alignment: .leading)
                        }
                        if state.file?.truncated == true || (state.file == nil && detail.truncated == true) {
                            Text("内容已截断，仅显示前 200 KB。").font(FishFont.meta).foregroundStyle(.secondary)
                        }
                    }
                    .padding(14)
                }
            }
        }
        .frame(minWidth: 780, minHeight: 520)
    }

    private func saveEdit(_ detail: SkillDetail) {
        Task {
            do {
                _ = try await model.client.updateSkillContent(detail.name,
                    description: state.editDescription, content: state.editDraft)
                state.editing = false
                await model.refreshAll()
                model.flash("已保存技能 \(detail.name)")
                dismiss()
            } catch { model.fail(error) }
        }
    }

    private func loadFile(_ path: String) async {
        await MainActor.run { state.loadingFile = true }
        do {
            let file = try await model.client.skillFile(name: detail.name, path: path)
            await MainActor.run {
                state.file = file
                state.loadingFile = false
            }
        } catch {
            await MainActor.run { state.loadingFile = false }
            model.fail(error)
        }
    }

    private func byteLabel(_ size: Int) -> String {
        if size >= 1_048_576 { return String(format: "%.1f MB", Double(size) / 1_048_576.0) }
        if size >= 1024 { return String(format: "%.1f KB", Double(size) / 1024.0) }
        return "\(size) B"
    }
}

// MARK: - Plugins

final class PluginsViewState: ObservableObject {
    @Published var selected: String?
    @Published var detail: PluginDetail?
    @Published var tab = "installed"
    @Published var maxDepth = "3"
    @Published var maxParallel = "4"
    @Published var defaultModel = "same"
    @Published var allowModelChoice = true
    @Published var terminalMax = "16"
    @Published var terminalTimeout = "120"
    @Published var autoReview = false
    @Published var showCreator = false
    @Published var creatorKind = "skill"
    @Published var creatorName = ""
    @Published var creatorDescription = ""
    @Published var creatorInstructions = ""
    @Published var creatorDraft: CreatorDraftResponse?
    @Published var discoverQuery = ""
    @Published var discovered: [PluginDiscoverItem] = []
    @Published var indexName = ""
    @Published var indexLocation = ""
    @Published var connectorItems: [ConnectorItem] = []
    @Published var cuaStatus: CUAStatus?
    @Published var cuaEnabled = false
    @Published var cuaShowPreviews = true
    @Published var cuaShowAnimations = true
    @Published var cuaAllowSystemInput = false
    @Published var cuaApp = ""
    @Published var voiceInputEnabled = false
    @Published var voiceOutputEnabled = false
    @Published var voiceProvider = "command"
    @Published var voiceBaseURL = ""
    @Published var voiceModel = "whisper-1"
    @Published var voiceTTSModel = "tts-1"
    @Published var voiceName = "alloy"
    @Published var voiceApiKeyEnv = ""
    @Published var voiceText = ""
    @Published var voiceTranscript = ""
    @Published var remoteCode = ""
    @Published var remoteDevices: [RemoteDevice] = []

    func loadBuiltin(_ cfg: BuiltinPluginsConfig) {
        maxDepth = String(cfg.subagents?.max_depth ?? 3)
        maxParallel = String(cfg.subagents?.max_parallel ?? 4)
        defaultModel = cfg.subagents?.default_model ?? "same"
        allowModelChoice = cfg.subagents?.allow_model_choice ?? true
        terminalMax = String(cfg.terminal?.max_sessions ?? 16)
        terminalTimeout = String(cfg.terminal?.timeout_seconds ?? 120)
        autoReview = cfg.auto_approval_review ?? false
    }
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
            PageHeader("插件", subtitle: "安装、启用/禁用并查看插件清单") {
                HStack {
                    Button("从文件夹安装…") {
                        if let path = choosePath(title: "Plugin folder") { install(path) }
                    }
                    Button("从 zip 安装…") {
                        if let path = choosePath(title: "Plugin zip", directories: false, extensions: ["zip"]) { install(path) }
                    }
                    Button("创造模式") { state.showCreator = true }
                        .help("对话式生成技能草稿")
                    Button("导入 MCP 配置") {
                        Task {
                            do {
                                let result = try await model.client.importMcpConfig(source: "claude")
                                model.flash("已导入 \(result.imported?.count ?? 0) 个 MCP 服务器")
                                await model.refreshAll()
                            } catch { model.fail(error) }
                        }
                    }
                    Button("刷新") { Task { await model.refreshAll() } }
                }
            }
            Divider()
            Picker("", selection: $state.tab) {
                Text("已安装").tag("installed")
                Text("内置配置").tag("builtin")
                Text("发现").tag("discover")
                Text("连接器").tag("connectors")
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            .frame(width: 460)
            .padding(.vertical, 8)
            .onAppear {
                state.loadBuiltin(model.builtinPlugins)
                Task {
                    if let cua = try? await model.client.cuaStatus() {
                        state.cuaStatus = cua
                        state.cuaEnabled = cua.enabled ?? false
                        state.cuaShowPreviews = cua.preferences?["show_previews"] ?? true
                        state.cuaShowAnimations = cua.preferences?["show_animations"] ?? true
                        state.cuaAllowSystemInput = cua.preferences?["allow_system_input"] ?? false
                    }
                    if let voice = try? await model.client.voiceConfig() {
                        state.voiceInputEnabled = voice.input_enabled ?? false
                        state.voiceOutputEnabled = voice.output_enabled ?? false
                        state.voiceProvider = voice.provider ?? "command"
                        state.voiceBaseURL = voice.base_url ?? ""
                        state.voiceModel = voice.model ?? "whisper-1"
                        state.voiceTTSModel = voice.tts_model ?? "tts-1"
                        state.voiceName = voice.voice ?? "alloy"
                        state.voiceApiKeyEnv = voice.api_key_env ?? ""
                    }
                }
            }
            Divider()
            if state.tab == "builtin" {
                AdaptiveScrollView {
                    VStack(alignment: .leading, spacing: 12) {
                        Text("内置插件配置").font(FishFont.section)
                        Text("子智能体的递归层级、数量与模型；终端限制；自动授权审查。")
                            .font(FishFont.meta).foregroundStyle(.secondary)
                        GroupBox("子智能体") {
                            VStack(alignment: .leading, spacing: 8) {
                                TextField("子智能体最大递归深度", text: $state.maxDepth).textFieldStyle(.roundedBorder)
                                TextField("子智能体并行数量上限", text: $state.maxParallel).textFieldStyle(.roundedBorder)
                                TextField("子智能体默认模型", text: $state.defaultModel).textFieldStyle(.roundedBorder)
                                Toggle("允许 Agent 为子智能体选择模型", isOn: $state.allowModelChoice)
                            }.padding(6)
                        }
                        GroupBox("终端") {
                            VStack(alignment: .leading, spacing: 8) {
                                TextField("终端最大会话数", text: $state.terminalMax).textFieldStyle(.roundedBorder)
                                TextField("终端命令超时（秒）", text: $state.terminalTimeout).textFieldStyle(.roundedBorder)
                            }.padding(6)
                        }
                        GroupBox("审批") {
                            Toggle("自动授权审查", isOn: $state.autoReview)
                        }
                        GroupBox("自动电脑操作") {
                            VStack(alignment: .leading, spacing: 8) {
                                Toggle("启用自动电脑操作（opt-in）", isOn: $state.cuaEnabled)
                                Text("原生 helper：\(state.cuaStatus?.helper_available == true ? "可用" : "未配置")")
                                    .font(FishFont.meta).foregroundStyle(.secondary)
                                Text("辅助功能：\(state.cuaStatus?.permissions?.accessibility == true ? "已授权" : "未授权") · 屏幕录制：\(state.cuaStatus?.permissions?.screen_recording == true ? "已授权" : "未授权")")
                                    .font(FishFont.meta).foregroundStyle(.secondary)
                                Button("检查权限") {
                                    Task { state.cuaStatus = try? await model.client.cuaStatus() }
                                }
                                Toggle("实时预览", isOn: $state.cuaShowPreviews)
                                Toggle("显示虚拟指针与操作动画", isOn: $state.cuaShowAnimations)
                                Toggle("允许系统鼠标键盘", isOn: $state.cuaAllowSystemInput)
                                TextField("应用名称（例如 Calendar）", text: $state.cuaApp).textFieldStyle(.roundedBorder)
                                HStack {
                                    Button("保存 CUA 配置") {
                                        Task {
                                            state.cuaStatus = try? await model.client.updateCUAConfig(
                                                enabled: state.cuaEnabled, showPreviews: state.cuaShowPreviews,
                                                showAnimations: state.cuaShowAnimations,
                                                allowSystemInput: state.cuaAllowSystemInput)
                                        }
                                    }
                                    Button("授权应用") {
                                        Task {
                                            state.cuaStatus = try? await model.client.saveCUAPermission(
                                                app: state.cuaApp, allowed: true)
                                        }
                                    }
                                    .disabled(state.cuaApp.isEmpty)
                                }
                                Text("已保存的应用权限").font(FishFont.meta).foregroundStyle(.secondary)
                                ForEach(state.cuaStatus?.saved_apps ?? []) { item in
                                    Text(item.app).font(FishFont.mono)
                                }
                            }.padding(6)
                        }
                        GroupBox("语音输入与语音朗读") {
                            VStack(alignment: .leading, spacing: 8) {
                                Toggle("启用语音输入", isOn: $state.voiceInputEnabled)
                                Toggle("启用语音朗读", isOn: $state.voiceOutputEnabled)
                                Picker("语音提供商", selection: $state.voiceProvider) {
                                    Text("命令 / 系统").tag("command")
                                    Text("OpenAI 兼容").tag("openai")
                                }
                                .pickerStyle(.segmented)
                                .labelsHidden()
                                .frame(width: 260)
                                if state.voiceProvider == "openai" {
                                    TextField("base_url（OpenAI 兼容音频 API）", text: $state.voiceBaseURL).textFieldStyle(.roundedBorder)
                                    HStack(spacing: 6) {
                                        TextField("model（STT）", text: $state.voiceModel).textFieldStyle(.roundedBorder)
                                        TextField("tts_model", text: $state.voiceTTSModel).textFieldStyle(.roundedBorder)
                                        TextField("voice", text: $state.voiceName).textFieldStyle(.roundedBorder)
                                        TextField("api_key_env", text: $state.voiceApiKeyEnv).textFieldStyle(.roundedBorder)
                                    }
                                }
                                HStack {
                                    TextField("朗读文本", text: $state.voiceText).textFieldStyle(.roundedBorder)
                                    Button("朗读") {
                                        Task { _ = try? await model.client.voiceSpeak(text: state.voiceText) }
                                    }
                                    .disabled(state.voiceText.isEmpty)
                                }
                                if !state.voiceTranscript.isEmpty {
                                    Text("转写：\(state.voiceTranscript)").font(FishFont.meta)
                                }
                                Button("保存语音设置") {
                                    Task {
                                        _ = try? await model.client.updateVoiceConfig(
                                            inputEnabled: state.voiceInputEnabled,
                                            outputEnabled: state.voiceOutputEnabled,
                                            provider: state.voiceProvider,
                                            baseURL: state.voiceBaseURL,
                                            model: state.voiceModel,
                                            ttsModel: state.voiceTTSModel,
                                            voice: state.voiceName,
                                            apiKeyEnv: state.voiceApiKeyEnv)
                                    }
                                }
                            }.padding(6)
                        }
                        Button("保存内置配置") {
                            Task {
                                await model.saveBuiltinPlugins(
                                    maxDepth: Int(state.maxDepth) ?? 3,
                                    maxParallel: Int(state.maxParallel) ?? 4,
                                    defaultModel: state.defaultModel,
                                    allowModelChoice: state.allowModelChoice,
                                    terminalMax: Int(state.terminalMax) ?? 16,
                                    terminalTimeout: Int(state.terminalTimeout) ?? 120,
                                    autoReview: state.autoReview)
                            }
                        }
                        .buttonStyle(.borderedProminent)
                    }
                    .padding(16)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
            } else if state.tab == "discover" {
                AdaptiveScrollView {
                    VStack(alignment: .leading, spacing: 10) {
                        Text("插件索引").font(FishFont.section)
                        HStack(spacing: 6) {
                            TextField("索引名称", text: $state.indexName).textFieldStyle(.roundedBorder).frame(width: 140)
                            TextField("索引地址或本地路径", text: $state.indexLocation).textFieldStyle(.roundedBorder)
                            Button("添加索引") {
                                Task {
                                    do {
                                        try await model.client.addPluginIndex(name: state.indexName, location: state.indexLocation)
                                        state.indexName = ""; state.indexLocation = ""
                                        model.flash("已添加插件索引")
                                    } catch { model.fail(error) }
                                }
                            }
                        }
                        HStack(spacing: 6) {
                            TextField("搜索发现插件", text: $state.discoverQuery).textFieldStyle(.roundedBorder)
                            Button("搜索") { Task { state.discovered = (try? await model.client.discoverPlugins(query: state.discoverQuery)) ?? [] } }
                        }
                        ForEach(state.discovered) { item in
                            HStack {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(item.title ?? item.name).fontWeight(.medium)
                                    Text(item.description ?? "").font(FishFont.meta).foregroundStyle(.secondary)
                                }
                                Spacer()
                                Button("安装") {
                                    Task {
                                        do {
                                            try await model.client.installDiscoveredPlugin(name: item.name)
                                            await model.refreshAll()
                                            model.flash("已安装 \(item.name)")
                                        } catch { model.fail(error) }
                                    }
                                }
                            }
                            .padding(6)
                            .background(RoundedRectangle(cornerRadius: 7).fill(Color.secondary.opacity(0.06)))
                        }
                    }
                    .padding(16)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
            } else if state.tab == "connectors" {
                AdaptiveScrollView {
                    VStack(alignment: .leading, spacing: 10) {
                        Text("连接器").font(FishFont.section)
                        ForEach(state.connectorItems) { item in
                            HStack {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(item.name ?? item.id).fontWeight(.medium)
                                    Text(item.description ?? "").font(FishFont.meta).foregroundStyle(.secondary)
                                }
                                Spacer()
                                Toggle("", isOn: Binding(
                                    get: { item.enabled ?? false },
                                    set: { on in
                                        Task {
                                            _ = try? await model.client.toggleConnector(item.id, enabled: on)
                                            state.connectorItems = (try? await model.client.connectorCatalog()) ?? []
                                        }
                                    }))
                                    .labelsHidden().toggleStyle(.switch)
                            }
                            .padding(6)
                            .background(RoundedRectangle(cornerRadius: 7).fill(Color.secondary.opacity(0.06)))
                        }
                    }
                    .padding(16)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                .task { state.connectorItems = (try? await model.client.connectorCatalog()) ?? [] }
            } else {
            HSplitView {
                List(selection: $state.selected) {
                    ForEach(model.plugins) { plugin in
                        HStack {
                            Image(systemName: "puzzlepiece.extension")
                            VStack(alignment: .leading) {
                                Text(plugin.name).fontWeight(.medium)
                                Text(plugin.enabled == true ? "已启用" : "已禁用")
                                    .font(FishFont.meta).foregroundStyle(plugin.enabled == true ? .green : .secondary)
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
                AdaptiveScrollView {
                    VStack(alignment: .leading, spacing: 10) {
                        if let value = selected {
                            Text(value).font(FishFont.section)
                            if let detail = detail {
                                KeyValueRow(key: "路径", value: detail.path ?? "—")
                                KeyValueRow(key: "启用状态", value: (detail.enabled ?? false) ? "是" : "否")
                                if let manifest = detail.manifest {
                                    Text("插件清单").font(FishFont.ui).foregroundStyle(.secondary)
                                    Text(JSONValue.object(manifest).display)
                                        .font(FishFont.mono)
                                        .textSelection(.enabled)
                                }
                            }
                            Button("移除插件", role: .destructive) {
                                Task {
                                    do {
                                        try await model.client.removePlugin(value)
                                        selected = nil; detail = nil
                                        await model.refreshAll()
                                    } catch { model.fail(error) }
                                }
                            }
                        } else {
                            Text("选择一个插件以查看清单。").foregroundStyle(.secondary)
                        }
                    }
                    .padding(16)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
            }
        }
        .sheet(isPresented: $state.showCreator) {
            VStack(alignment: .leading, spacing: 10) {
                Text("创造模式").font(FishFont.section)
                Picker("类型", selection: $state.creatorKind) {
                    Text("技能").tag("skill")
                    Text("插件").tag("plugin")
                }.pickerStyle(.segmented).labelsHidden().frame(width: 200)
                TextField("名称（小写字母/数字/-/_）", text: $state.creatorName).textFieldStyle(.roundedBorder)
                TextField("描述", text: $state.creatorDescription).textFieldStyle(.roundedBorder)
                Text("指令").font(FishFont.meta).foregroundStyle(.secondary)
                TextEditor(text: $state.creatorInstructions).font(FishFont.mono).frame(minHeight: 120)
                if let draft = state.creatorDraft, let files = draft.files {
                    ForEach(Array(files.keys.sorted()), id: \.self) { key in
                        Text("--- \(key) ---").font(FishFont.meta).foregroundStyle(.secondary)
                        Text(files[key] ?? "").font(FishFont.mono).textSelection(.enabled)
                    }
                }
                HStack {
                    Spacer()
                    Button("取消") { state.showCreator = false }
                    Button("生成草稿") {
                        Task {
                            state.creatorDraft = try? await model.client.creatorDraft(
                                kind: state.creatorKind, name: state.creatorName,
                                description: state.creatorDescription, instructions: state.creatorInstructions)
                        }
                    }
                    .disabled(state.creatorName.isEmpty)
                    Button("保存草稿") {
                        Task {
                            do {
                                _ = try await model.client.creatorSave(
                                    kind: state.creatorKind, name: state.creatorName,
                                    description: state.creatorDescription, instructions: state.creatorInstructions)
                                state.showCreator = false
                                await model.refreshAll()
                                model.flash("已保存创造模式草稿")
                            } catch { model.fail(error) }
                        }
                    }
                    .buttonStyle(.borderedProminent)
                    .disabled(state.creatorDraft == nil)
                }
            }
            .padding(16)
            .frame(minWidth: 560, minHeight: 420)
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
                model.flash("已从 \(path) 安装插件")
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
    @Published var selectedServer: String?
    @Published var tools: McpServerTools?
    @Published var toolsLoading = false
    @Published var includeText = ""
    @Published var excludeText = ""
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
            PageHeader("MCP", subtitle: "stdio 与 HTTP 模型上下文协议服务器") {
                Button("刷新") { Task { await model.refreshAll() } }
            }
            Divider()
            HSplitView {
                List {
                    ForEach(model.mcpServers) { server in
                        HStack {
                            Image(systemName: server.transport == "http" ? "globe" : "terminal")
                            VStack(alignment: .leading) {
                                Text(server.name).fontWeight(.medium)
                                Text("\(server.transport ?? "stdio") · 信任级别 \(trustLabel(server.trust))")
                                    .font(FishFont.meta).foregroundStyle(.secondary)
                                if let filter = server.tool_filter,
                                   ((filter.include?.isEmpty == false) || (filter.exclude?.isEmpty == false)) {
                                    Text("工具过滤：包含 \(filter.include?.count ?? 0) · 排除 \(filter.exclude?.count ?? 0)")
                                        .font(FishFont.meta).foregroundStyle(.tertiary)
                                }
                            }
                            .contentShape(Rectangle())
                            .onTapGesture { selectServer(server.name) }
                            Spacer()
                            Toggle("", isOn: Binding(
                                get: { server.enabled ?? true },
                                set: { on in Task { await toggle(server.name, on) } }))
                                .labelsHidden().toggleStyle(.switch)
                            Button("测试") {
                                Task {
                                    do {
                                        testResult = try await model.client.mcpAction(server.name, "test")
                                        model.flash("\(server.name)：\(testResult?.ok == true ? "成功" : "失败") \(testResult?.tools?.joined(separator: ", ") ?? "")")
                                    } catch { model.fail(error) }
                                }
                            }
                            Button("移除", role: .destructive) {
                                Task {
                                    do { try await model.client.removeMcp(server.name); await model.refreshAll() }
                                    catch { model.fail(error) }
                                }
                            }
                        }
                    }
                }
                .frame(minWidth: 340, idealWidth: 380)

                AdaptiveScrollView {
                    VStack(alignment: .leading, spacing: 10) {
                        Text("添加 MCP 服务器").font(FishFont.section)
                        TextField("名称", text: $state.name).textFieldStyle(.roundedBorder)
                        Picker("传输方式", selection: $state.transport) {
                            Text("stdio（命令）").tag("stdio")
                            Text("HTTP（URL）").tag("http")
                        }
                        .pickerStyle(.segmented)
                        if transport == "stdio" {
                            TextField("命令", text: $state.command).textFieldStyle(.roundedBorder)
                            TextField("参数（空格分隔）", text: $state.argsText).textFieldStyle(.roundedBorder)
                        } else {
                            TextField("URL", text: $state.url).textFieldStyle(.roundedBorder)
                        }
                        Picker("信任级别", selection: $state.trust) {
                            Text("full").tag("full")
                            Text("prompt（每次调用需审批）").tag("prompt")
                            Text("deny").tag("deny")
                        }
                        Button("添加服务器") {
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
                                    model.flash("已添加 MCP 服务器")
                                } catch { model.fail(error) }
                            }
                        }
                        .buttonStyle(.borderedProminent)
                        if let result = testResult {
                            Divider()
                            Text("测试结果：\(result.name ?? "")").font(FishFont.section)
                            KeyValueRow(key: "结果", value: result.ok ? "成功" : "失败")
                            KeyValueRow(key: "工具", value: (result.tools ?? []).joined(separator: ", "))
                            if let error = result.error { KeyValueRow(key: "错误", value: error) }
                        }
                        if let selectedName = state.selectedServer {
                            Divider()
                            serverToolsSection(selectedName)
                        }
                        Divider()
                        mcpLogsSection
                    }
                    .padding(16)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                .frame(minWidth: 360, maxWidth: .infinity, alignment: .leading)
            }
        }
    }


    @ViewBuilder
    private func serverToolsSection(_ name: String) -> some View {
        HStack(spacing: 8) {
            Text("工具集：\(name)").font(FishFont.section)
            if let server = model.mcpServers.first(where: { $0.name == name }) {
                Badge(text: server.enabled == false ? "已禁用" : "已启用",
                      color: server.enabled == false ? .secondary : .green)
            }
            Spacer()
            Button("刷新工具") { Task { await loadTools(name) } }
                .font(FishFont.meta)
                .help("刷新工具集")
                .accessibilityLabel("刷新工具集")
        }
        if state.toolsLoading {
            HStack(spacing: 6) {
                ProgressView().controlSize(.small)
                Text("正在加载工具集…").font(FishFont.meta).foregroundStyle(.secondary)
            }
        } else if let result = state.tools {
            if result.ok {
                Text("共 \(result.count ?? result.tools.count) 个工具，允许 \(result.allowed ?? result.tools.filter { $0.allowed ?? true }.count) 个")
                    .font(FishFont.meta).foregroundStyle(.secondary)
                if result.tools.isEmpty {
                    Text("该服务器没有公开工具。").font(FishFont.ui).foregroundStyle(.secondary)
                }
                ForEach(result.tools) { tool in
                    HStack(alignment: .top, spacing: 8) {
                        Image(systemName: tool.allowed == false ? "slash.circle" : "wrench.and.screwdriver")
                            .font(FishFont.meta)
                            .foregroundStyle(tool.allowed == false ? Color.secondary : Color.accentColor)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(tool.name).font(FishFont.ui).fontWeight(.medium)
                            if let desc = tool.description, !desc.isEmpty {
                                Text(desc).font(FishFont.meta).foregroundStyle(.secondary).lineLimit(2)
                            }
                        }
                        Spacer()
                        Badge(text: tool.allowed == false ? "已过滤" : "允许",
                              color: tool.allowed == false ? .secondary : .green)
                    }
                    .padding(7)
                    .background(.quaternary.opacity(0.35), in: RoundedRectangle(cornerRadius: 6))
                }
            } else {
                Text("加载工具失败：\(result.error ?? "未知错误")")
                    .font(FishFont.ui).foregroundStyle(.red).textSelection(.enabled)
            }
        }
        Text("工具过滤").font(FishFont.ui).foregroundStyle(.secondary)
        Text("include（逗号或换行分隔，留空表示全部）").font(FishFont.meta).foregroundStyle(.secondary)
        TextField("include 模式", text: $state.includeText, axis: .vertical)
            .lineLimit(1...3).font(FishFont.mono).textFieldStyle(.roundedBorder)
        Text("exclude（逗号或换行分隔）").font(FishFont.meta).foregroundStyle(.secondary)
        TextField("exclude 模式", text: $state.excludeText, axis: .vertical)
            .lineLimit(1...3).font(FishFont.mono).textFieldStyle(.roundedBorder)
        Button("保存工具过滤") { Task { await saveTools(name) } }
            .font(FishFont.ui)
            .buttonStyle(.bordered)
            .help("保存工具过滤")
            .accessibilityLabel("保存工具过滤")
    }

    @ViewBuilder
    private var mcpLogsSection: some View {
        HStack {
            Text("最近活动").font(FishFont.section)
            Spacer()
            Button("刷新日志") { Task { await model.loadMcpLogs() } }
                .font(FishFont.meta)
                .help("刷新 MCP 日志")
                .accessibilityLabel("刷新 MCP 日志")
        }
        if model.mcpLogs.isEmpty {
            Text("暂无 MCP 活动记录。").font(FishFont.ui).foregroundStyle(.secondary)
        } else {
            ForEach(model.mcpLogs.prefix(20)) { entry in
                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 6) {
                        Badge(text: entry.ok == false ? "失败" : "成功",
                              color: entry.ok == false ? .red : .green)
                        Text(mcpLogKindLabel(entry.kind)).font(FishFont.meta).foregroundStyle(.secondary)
                        Text(logTarget(entry)).font(FishFont.ui).lineLimit(1)
                        if let ms = entry.duration_ms {
                            Text("\(ms) ms").font(FishFont.meta).foregroundStyle(.secondary)
                        }
                        Spacer()
                        Text(entry.ts?.prefix(19) ?? "").font(FishFont.meta).foregroundStyle(.tertiary)
                    }
                    if let detail = entry.detail, !detail.isEmpty {
                        Text(detail).font(FishFont.meta).foregroundStyle(.secondary).lineLimit(2)
                    }
                    if let error = entry.error, !error.isEmpty {
                        Text(error).font(FishFont.meta).foregroundStyle(.red).lineLimit(2)
                    }
                }
                .padding(7)
                .background(.quaternary.opacity(0.35), in: RoundedRectangle(cornerRadius: 6))
            }
        }
    }

    private func mcpLogKindLabel(_ kind: String?) -> String {
        switch kind ?? "" {
        case "tool_call": return "工具调用"
        case "test": return "连接测试"
        case "tools_listed": return "工具发现"
        case "tool_filter_updated": return "工具过滤"
        case "server_added": return "添加服务器"
        case "server_removed": return "移除服务器"
        case "server_enabled": return "启用服务器"
        case "server_disabled": return "禁用服务器"
        default: return kind ?? "活动"
        }
    }

    private func logTarget(_ entry: McpLogEntry) -> String {
        var text = entry.server ?? ""
        if let tool = entry.tool, !tool.isEmpty { text += " · \(tool)" }
        return text
    }

    private func selectServer(_ name: String) {
        state.selectedServer = name
        if let server = model.mcpServers.first(where: { $0.name == name }) {
            state.includeText = (server.tool_filter?.include ?? []).joined(separator: ", ")
            state.excludeText = (server.tool_filter?.exclude ?? []).joined(separator: ", ")
        }
        state.tools = nil
        Task { await loadTools(name) }
    }

    private func loadTools(_ name: String) async {
        await MainActor.run { state.toolsLoading = true }
        do {
            let result = try await model.client.mcpTools(name)
            await MainActor.run {
                state.tools = result
                state.toolsLoading = false
            }
        } catch {
            await MainActor.run { state.toolsLoading = false }
            model.fail(error)
        }
    }

    private func saveTools(_ name: String) async {
        let include = parsePatterns(state.includeText)
        let exclude = parsePatterns(state.excludeText)
        do {
            try await model.client.updateMcpTools(name, include: include.isEmpty ? nil : include, exclude: exclude)
            await model.refreshAll()
            await loadTools(name)
            model.flash("已保存工具过滤")
        } catch { model.fail(error) }
    }

    private func parsePatterns(_ text: String) -> [String] {
        text.split(whereSeparator: { ", \n\t".contains($0) })
            .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty }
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
            PageHeader("模型与提供商", subtitle: "当前模型、提供商连接、API Key 与 Hermes 目录") {
                HStack {
                    Button {
                        Task { await importFromHermes() }
                    } label: {
                        Label(state.importing ? "导入中…" : "从 Hermes 导入", systemImage: "square.and.arrow.down")
                    }
                    .disabled(state.importing)
                    Button("刷新") { Task { await model.refreshAll(); await loadCatalog() } }
                }
            }
            Divider()
            AdaptiveScrollView {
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
                    Text("Hermes 导入完成").fontWeight(.medium)
                    Spacer()
                    Button("关闭") { state.importSummary = nil }.font(FishFont.ui)
                }
                Text("提供商：\((summary.providers_imported ?? []).joined(separator: ", "))")
                    .font(FishFont.ui).textSelection(.enabled)
                if let active = summary.active_model {
                    Text("当前模型：\(active.model ?? "—") @ \(active.provider ?? "—") · 备用回退 \(summary.fallback_count ?? 0)")
                        .font(FishFont.ui).foregroundStyle(.secondary)
                }
                Text("导入的密钥：\((summary.keys_imported ?? []).joined(separator: ", "))" +
                     ((summary.keys_existing ?? []).isEmpty ? "" : " · 已存在：\((summary.keys_existing ?? []).joined(separator: ", "))"))
                    .font(FishFont.meta).foregroundStyle(.secondary).textSelection(.enabled)
            }
            .padding(4)
        }
    }

    private var activeModelCard: some View {
        GroupBox("当前模型") {
            VStack(alignment: .leading, spacing: 10) {
                HStack(spacing: 24) {
                    KeyValueRow(key: "模型", value: model.modelsInfo?.model ?? "—")
                    KeyValueRow(key: "提供商", value: model.modelsInfo?.provider ?? "—")
                    if let window = model.modelsInfo?.active_context_window {
                        KeyValueRow(key: "上下文窗口", value: "\(window) tokens")
                    }
                }
                HStack {
                    Text("提供商").foregroundStyle(.secondary).frame(width: 80, alignment: .leading)
                    Picker("提供商", selection: $state.selectedProvider) {
                        ForEach(providerNames, id: \.self) { item in
                            Text(item).tag(item)
                        }
                    }
                    .labelsHidden()
                    .frame(width: 220)
                    Text("已加载模型数：\(selectedOptions.count)").font(FishFont.ui).foregroundStyle(.secondary)
                }
                HStack {
                    Text("模型").foregroundStyle(.secondary).frame(width: 80, alignment: .leading)
                    TextField("筛选模型…", text: $state.modelQuery).textFieldStyle(.roundedBorder).frame(width: 180)
                    Menu("选择模型（\(filteredOptions.count)）") {
                        ForEach(filteredOptions.prefix(60)) { option in
                            Button("\(option.id) · 上下文 \(option.context ?? 0)") {
                                state.selectedModel = option.id
                            }
                        }
                    }
                    .frame(width: 210)
                }
                HStack {
                    Text("已选模型").foregroundStyle(.secondary).frame(width: 80, alignment: .leading)
                    TextField("模型 ID（可填写缺失的模型，会自动加入该提供商）", text: $state.selectedModel)
                        .textFieldStyle(.roundedBorder)
                    Button("设为当前") { Task { await applyModel() } }
                        .buttonStyle(.borderedProminent)
                        .disabled(state.selectedModel.trimmingCharacters(in: .whitespaces).isEmpty || state.selectedProvider.trimmingCharacters(in: .whitespaces).isEmpty)
                }
                if let option = selectedOptions.first(where: { $0.id == state.selectedModel }) {
                    Text("上下文 \(option.context ?? 0) · 输出 \(option.output ?? 0)\(option.reasoning == true ? " · 支持推理" : "") · \(option.source ?? "configured")")
                        .font(FishFont.meta).foregroundStyle(.secondary)
                }
            }
            .padding(6)
        }
    }

    private var providersCard: some View {
        GroupBox("已配置的提供商（\(model.providers.count)）") {
            VStack(alignment: .leading, spacing: 10) {
                if model.providers.isEmpty {
                    Text("还没有配置提供商。可以在下方表单添加，或从 Hermes 目录填充/一键导入。")
                        .font(FishFont.ui).foregroundStyle(.secondary)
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
                        .font(FishFont.ui).foregroundStyle(.secondary).textSelection(.enabled)
                    Text("默认模型：\(entry?.default_model ?? "—") · 共 \(entry?.models_count ?? (entry?.models?.count ?? 0)) 个模型 · 密钥变量 \(entry?.key_env ?? "—")")
                        .font(FishFont.meta).foregroundStyle(.secondary)
                }
                Spacer()
                keyBadge(entry?.key_status)
            }
            HStack(spacing: 8) {
                if let keyEnv = entry?.key_env, !keyEnv.isEmpty {
                    SecureField("\(keyEnv) 的 API Key", text: Binding(
                        get: { state.keyDrafts[key] ?? "" },
                        set: { state.keyDrafts[key] = $0 }))
                        .textFieldStyle(.roundedBorder).frame(width: 220)
                    Button("保存密钥") { Task { await saveKey(key) } }
                        .disabled((state.keyDrafts[key] ?? "").isEmpty)
                }
                Button("测试") { Task { await test(key) } }.disabled(state.testing == key)
                if state.testing == key { ProgressView().controlSize(.small) }
                Button("编辑") { loadForm(key) }
                Button("移除", role: .destructive) { Task { await remove(key) } }
            }
            if let result = state.testResults[key] {
                Text(resultSummary(result))
                    .font(FishFont.ui)
                    .foregroundStyle(result.ok == true ? .green : .red)
                    .textSelection(.enabled)
            }
            DisclosureGroup("模型（\((entry?.models ?? []).count)）", isExpanded: Binding(
                get: { state.expandedProviders.contains(key) },
                set: { expanded in
                    if expanded { state.expandedProviders.insert(key) } else { state.expandedProviders.remove(key) }
                })) {
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(entry?.models ?? [], id: \.self) { mid in
                        modelRow(provider: key, model: mid, entry: entry)
                    }
                    HStack(spacing: 8) {
                        TextField("添加模型 ID", text: Binding(
                            get: { state.newModelDrafts[key] ?? "" },
                            set: { state.newModelDrafts[key] = $0 }))
                            .textFieldStyle(.roundedBorder).frame(width: 220)
                        Button("添加模型") { Task { await addModel(key) } }
                            .disabled((state.newModelDrafts[key] ?? "").trimmingCharacters(in: .whitespaces).isEmpty)
                        Button("从 /models 同步") { Task { await syncModels(key) } }
                            .disabled(state.syncing == key)
                        if state.syncing == key { ProgressView().controlSize(.small) }
                        Spacer()
                    }
                    if let message = state.syncMessages[key] {
                        Text(message).font(FishFont.meta).foregroundStyle(.secondary).textSelection(.enabled)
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
                TextField("新模型 ID", text: $state.editingModelNew).textFieldStyle(.roundedBorder).frame(width: 200)
                TextField("上下文窗口覆盖值（可选）", text: $state.editingModelContext)
                    .textFieldStyle(.roundedBorder).frame(width: 200)
                Button("保存") { Task { await saveModelEdit(provider: provider) } }
                    .buttonStyle(.borderedProminent)
                    .disabled(state.editingModelNew.trimmingCharacters(in: .whitespaces).isEmpty)
                Button("取消") { resetModelEdit() }
            }
        } else {
            HStack(spacing: 6) {
                Image(systemName: "cpu").font(FishFont.ui).foregroundStyle(.secondary)
                VStack(alignment: .leading, spacing: 1) {
                    Text(mid).font(FishFont.mono)
                    if let option = optionMetadata(provider: provider, model: mid) {
                        Text("上下文 \(option.context ?? 0) · 输出 \(option.output ?? 0)\(option.reasoning == true ? " · 支持推理" : "")")
                            .font(FishFont.meta).foregroundStyle(.secondary)
                    }
                }
                if entry?.default_model == mid { Badge(text: "默认", color: .blue) }
                if model.modelsInfo?.model == mid && providerName(model.modelsInfo?.provider) == providerName(provider) {
                    Badge(text: "当前", color: .green)
                }
                Spacer()
                Button("使用") {
                    state.selectedModel = mid
                    state.selectedProvider = provider
                    Task { await applyModel() }
                }
                Button("编辑") { beginModelEdit(provider: provider, model: mid) }
                Button("删除", role: .destructive) { Task { await deleteModel(provider: provider, model: mid) } }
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
            Badge(text: "密钥已设置 · \(status?.source ?? "")", color: .green)
        } else if let env = status?.key_env, !env.isEmpty {
            Badge(text: "缺少密钥", color: .orange)
        } else {
            Badge(text: "未配置密钥变量", color: .gray)
        }
    }

    private var providerFormCard: some View {
        GroupBox(state.editingName == nil ? "添加提供商" : "编辑提供商：\(state.editingName ?? "")") {
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    TextField("名称（提供商 ID）", text: $state.pName)
                        .textFieldStyle(.roundedBorder).disabled(state.editingName != nil)
                    TextField("base_url（如 https://api.deepseek.com/v1）", text: $state.pBase)
                        .textFieldStyle(.roundedBorder)
                }
                HStack {
                    TextField("key_env（如 DEEPSEEK_API_KEY）", text: $state.pKeyEnv).textFieldStyle(.roundedBorder)
                    Picker("API 模式", selection: $state.pApiMode) {
                        Text("chat_completions").tag("chat_completions")
                        Text("codex_responses").tag("codex_responses")
                        Text("anthropic_messages").tag("anthropic_messages")
                    }.frame(width: 300)
                }
                HStack {
                    TextField("默认模型 default_model", text: $state.pDefaultModel).textFieldStyle(.roundedBorder)
                    TextField("模型列表（逗号分隔）", text: $state.pModels).textFieldStyle(.roundedBorder)
                }
                if state.editingName == nil {
                    SecureField("API Key（可选，保存到数据目录 .env，保存后不再显示）", text: $state.pApiKey)
                        .textFieldStyle(.roundedBorder)
                }
                HStack {
                    Button(state.editingName == nil ? "添加提供商" : "保存修改") { Task { await saveProvider() } }
                        .buttonStyle(.borderedProminent)
                        .disabled(state.pName.trimmingCharacters(in: .whitespaces).isEmpty || state.pBase.trimmingCharacters(in: .whitespaces).isEmpty)
                    if state.editingName != nil {
                        Button("取消") { resetForm() }
                    }
                    Text("fish 目前只使用 OpenAI chat_completions 调用；其它 API 模式会保存并显示，但暂未实现对应传输。")
                        .font(FishFont.meta).foregroundStyle(.secondary)
                }
            }
            .padding(6)
        }
    }

    private var catalogCard: some View {
        GroupBox("Hermes 提供商与模型目录") {
            VStack(alignment: .leading, spacing: 8) {
                if let counts = state.catalog?.counts {
                    Text("内置自 Hermes models.dev 缓存与 overlays：\(counts["providers"] ?? 0) 个提供商 · \(counts["models"] ?? 0) 个模型")
                        .font(FishFont.ui).foregroundStyle(.secondary)
                }
                HStack {
                    TextField("搜索提供商或模型（deepseek、claude、gpt-4o…）", text: $state.catalogQuery)
                        .textFieldStyle(.roundedBorder)
                        .onSubmit { Task { await loadCatalog() } }
                    Button("搜索") { Task { await loadCatalog() } }
                    if !state.catalogQuery.isEmpty {
                        Button("清除") {
                            state.catalogQuery = ""
                            Task { await loadCatalog() }
                        }
                    }
                }
                if state.loadingCatalog { ProgressView().controlSize(.small) }
                if let catalog = state.catalog {
                    if !catalog.providers.isEmpty {
                        Text("提供商（\(catalog.providers.count)）").font(FishFont.ui).foregroundStyle(.secondary)
                        ForEach(Array(catalog.providers.prefix(12))) { provider in
                            HStack(alignment: .top) {
                                VStack(alignment: .leading, spacing: 2) {
                                    HStack(spacing: 6) {
                                        Text(provider.name).fontWeight(.medium)
                                        Text(provider.id).font(FishFont.ui).foregroundStyle(.secondary)
                                        if provider.is_aggregator == true { Badge(text: "聚合器", color: .purple) }
                                        if provider.auth_type != "api_key" {
                                            Badge(text: authLabel(provider.auth_type), color: .gray)
                                        }
                                    }
                                    Text("\(provider.api ?? "—") · \(provider.models_count ?? 0) 个模型 · 环境变量 \((provider.env ?? []).joined(separator: ", "))")
                                        .font(FishFont.meta).foregroundStyle(.secondary).lineLimit(1)
                                    if let preview = provider.models_preview, !preview.isEmpty {
                                        Text(preview.joined(separator: ", "))
                                            .font(FishFont.meta).foregroundStyle(.tertiary).lineLimit(1)
                                    }
                                }
                                Spacer()
                                if model.providers[provider.id] == nil {
                                    Button("填入表单") { useCatalogProvider(provider) }
                                } else {
                                    Button("添加全部模型") { Task { await addAllCatalogModels(provider) } }
                                        .disabled((provider.models_count ?? 0) == 0)
                                    Button("编辑") { useCatalogProvider(provider) }
                                }
                            }
                            Divider()
                        }
                    }
                    if !catalog.models.isEmpty {
                        Text("模型（\(catalog.models.count)）").font(FishFont.ui).foregroundStyle(.secondary)
                        ForEach(Array(catalog.models.prefix(15))) { item in
                            HStack {
                                VStack(alignment: .leading, spacing: 1) {
                                    Text(item.id).font(FishFont.mono)
                                    Text("\(item.provider ?? "") · 上下文 \(item.context ?? 0) · 输出 \(item.output ?? 0)")
                                        .font(FishFont.meta).foregroundStyle(.secondary)
                                }
                                Spacer()
                                if let provider = item.provider, model.providers[provider] != nil {
                                    Button("添加") { Task { await addCatalogModel(provider: provider, model: item.id) } }
                                }
                                Button("使用模型") {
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
                        Text("目录中没有匹配项。").font(FishFont.ui).foregroundStyle(.secondary)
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
            model.flash("当前模型已更新")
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
            model.flash("API Key 已保存到数据目录 .env")
        } catch { model.fail(error) }
    }

    private func remove(_ name: String) async {
        do {
            try await model.client.removeProvider(name, force: true)
            await model.refreshAll()
            model.flash("已移除提供商 \(name)")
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
                model.flash("提供商 \(editing) 已更新")
            } else {
                if !state.pApiKey.trimmingCharacters(in: .whitespaces).isEmpty {
                    body["api_key"] = state.pApiKey.trimmingCharacters(in: .whitespaces)
                }
                try await model.client.addProvider(body)
                model.flash("提供商 \(body["name"] ?? "") 已添加")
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
        model.flash("已从目录填充表单，请检查后点击「添加提供商」")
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
            model.flash("已从 Hermes 导入 \(summary.providers_count ?? 0) 个提供商")
        } catch { model.fail(error) }
    }

    private func addModel(_ provider: String) async {
        let value = (state.newModelDrafts[provider] ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        guard !value.isEmpty else { return }
        do {
            try await model.client.addProviderModel(provider, model: value)
            state.newModelDrafts[provider] = ""
            await model.refreshAll()
            model.flash("已将模型 \(value) 添加到 \(provider)")
        } catch { model.fail(error) }
    }

    private func addCatalogModel(provider: String, model modelId: String) async {
        do {
            try await model.client.addProviderModel(provider, model: modelId)
            await model.refreshAll()
            model.flash("已将 \(modelId) 添加到 \(provider)")
        } catch { model.fail(error) }
    }

    private func addAllCatalogModels(_ provider: CatalogProvider) async {
        do {
            let response = try await model.client.catalog(query: "", provider: provider.id, limit: 200)
            let ids = response.models.map { $0.id }
            guard !ids.isEmpty else {
                model.flash("\(provider.id) 没有目录模型")
                return
            }
            try await model.client.addProviderModels(provider.id, models: ids)
            await model.refreshAll()
            model.flash("已合并 \(ids.count) 个目录模型到 \(provider.id)")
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
            model.fail(APIError(message: "上下文窗口覆盖值必须是整数"))
            return
        }
        do {
            try await model.client.renameProviderModel(provider, model: state.editingModelOld,
                                                       newModel: newModel, contextWindow: contextWindow)
            resetModelEdit()
            await model.refreshAll()
            model.flash("已更新 \(provider) 中的模型")
        } catch { model.fail(error) }
    }

    private func deleteModel(provider: String, model mid: String) async {
        do {
            try await model.client.deleteProviderModel(provider, model: mid)
            await model.refreshAll()
            model.flash("已从 \(provider) 删除模型 \(mid)")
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
            PageHeader("配置档案", subtitle: "隔离的 fish 数据目录（配置、会话、技能、插件、定时任务）") {
                Button("刷新") { Task { await model.refreshAll() } }
            }
            Divider()
            HSplitView {
                List {
                    ForEach(model.profilesInfo?.profiles ?? ["default"], id: \.self) { name in
                        HStack {
                            Image(systemName: "person.crop.circle")
                            Text(name).fontWeight(.medium)
                            if model.profilesInfo?.current == name { Badge(text: "当前", color: .green) }
                            Spacer()
                            if name != "default" {
                                Button("使用") {
                                    Task {
                                        do { try await model.client.useProfile(name); await model.refreshAll() }
                                        catch { model.fail(error) }
                                    }
                                }
                                Button("删除", role: .destructive) {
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
                AdaptiveScrollView {
                    VStack(alignment: .leading, spacing: 12) {
                        Text("配置档案详情").font(FishFont.section)
                        if let details = model.profilesInfo?.details {
                            ForEach(details) { info in
                                VStack(alignment: .leading, spacing: 4) {
                                    HStack { Text(info.name).fontWeight(.semibold); if info.active == true { Badge(text: "当前", color: .green) } }
                                    Text(info.home ?? "").font(FishFont.meta).foregroundStyle(.secondary).textSelection(.enabled)
                                    Text("会话 \(info.sessions ?? 0) · 智能体 \(info.agents ?? 0) · 技能 \(info.skills ?? 0) · 插件 \(info.plugins ?? 0) · 定时任务 \(info.cron_jobs ?? 0)")
                                        .font(FishFont.ui).foregroundStyle(.secondary)
                                }
                                .padding(8)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .background(.quaternary.opacity(0.4), in: RoundedRectangle(cornerRadius: 8))
                            }
                        }
                        Divider()
                        Text("新建配置档案").font(FishFont.section)
                        TextField("配置档案名称", text: $state.newName).textFieldStyle(.roundedBorder)
                        Toggle("复制当前 config.json", isOn: $state.cloneConfig)
                        HStack {
                            Button("创建") {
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
                            Button("打开配置档案目录") {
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
    @Published var remoteCode: String = ""
    @Published var remoteDevices: [RemoteDevice] = []
    @Published var remoteToken = ""
    @Published var remoteMessages: [RemoteMessage] = []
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
            PageHeader("网关", subtitle: "IM 网关状态、路由与配对") {
                Button("刷新") { Task { await model.refreshAll() } }
            }
            Divider()
            AdaptiveScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    GroupBox("状态") {
                        VStack(alignment: .leading, spacing: 6) {
                            KeyValueRow(key: "路由数", value: "\(model.gateway?.routes ?? 0)")
                            KeyValueRow(key: "待处理配对", value: "\(model.gateway?.pending ?? 0)")
                            KeyValueRow(key: "内置适配器", value: (model.gateway?.builtin_adapters ?? []).joined(separator: ", "))
                            KeyValueRow(key: "已配置适配器", value: (model.gateway?.configured_adapters ?? []).joined(separator: ", "))
                            KeyValueRow(key: "活跃适配器", value: (model.gateway?.adapters ?? [:]).map { "\($0.key)=\($0.value)" }.sorted().joined(separator: ", "))
                        }
                        .padding(6)
                        .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    GroupBox("配对") {
                        VStack(alignment: .leading, spacing: 8) {
                            Text("批准配对码后，IM 平台上的用户即可与智能体对话。")
                                .font(FishFont.ui).foregroundStyle(.secondary)
                            HStack {
                                TextField("平台（telegram、memory 等）", text: $state.platform).textFieldStyle(.roundedBorder).frame(width: 200)
                                TextField("6 位配对码", text: $state.code).textFieldStyle(.roundedBorder).frame(width: 140)
                                Button("批准") {
                                    Task {
                                        do {
                                            try await model.client.pairApprove(platform: platform, code: code)
                                            code = ""
                                            model.flash("已批准配对")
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
                    GroupBox("远程连接") {
                        VStack(alignment: .leading, spacing: 8) {
                            Text("设备配对：生成一次性配对码，在移动/远程客户端确认后登记设备。")
                                .font(FishFont.ui).foregroundStyle(.secondary)
                            HStack {
                                Button("生成配对码") {
                                    Task {
                                        if let start = try? await model.client.remotePairStart(name: "desktop") {
                                            state.remoteCode = start.code ?? ""
                                        }
                                    }
                                }
                                if !state.remoteCode.isEmpty {
                                    Text("配对码：\(state.remoteCode)").font(FishFont.mono).textSelection(.enabled)
                                }
                                Button("刷新设备") {
                                    Task { state.remoteDevices = (try? await model.client.remoteDevices())?.devices ?? [] }
                                }
                            }
                            HStack(spacing: 6) {
                                TextField("设备 token", text: $state.remoteToken).textFieldStyle(.roundedBorder)
                                Button("拉取远程消息") {
                                    Task {
                                        let res = try? await model.client.remoteClientMessages(
                                            deviceToken: state.remoteToken)
                                        state.remoteMessages = res?.messages ?? []
                                    }
                                }
                                .disabled(state.remoteToken.isEmpty)
                            }
                            Text("远程消息").font(FishFont.meta).foregroundStyle(.secondary)
                            ForEach(state.remoteMessages) { message in
                                Text("\(message.device_id ?? "") · \(message.text ?? "")")
                                    .font(FishFont.mono).textSelection(.enabled)
                            }
                            Text("设备配对与已登记设备").font(FishFont.meta).foregroundStyle(.secondary)
                            ForEach(state.remoteDevices) { device in
                                HStack {
                                    Text(device.name ?? device.id).font(FishFont.ui)
                                    Text(device.id).font(FishFont.mono).foregroundStyle(.secondary)
                                    if device.revoked == true { Badge(text: "已撤销") }
                                    Spacer()
                                    Button("清除配对") {
                                        Task {
                                            _ = try? await model.client.remoteRevoke(device.id)
                                            state.remoteDevices = (try? await model.client.remoteDevices())?.devices ?? []
                                        }
                                    }
                                    .font(FishFont.meta)
                                }
                            }
                        }.padding(6)
                    }
                    Text("网关适配器运行于 `fish gateway run`；路由与配对状态保存在 ~/.fish_harness/gateway 与 ~/.fish_harness/pairing。")
                        .font(FishFont.ui).foregroundStyle(.secondary)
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
                if field.modified == true { Badge(text: "已修改", color: .orange) }
                Spacer()
                Text(field.key).font(FishFont.mono).foregroundStyle(.secondary)
            }
            if let description = field.description, !description.isEmpty {
                Text(description).font(FishFont.ui).foregroundStyle(.secondary)
            }
            switch field.type {
            case "bool":
                Toggle(isOn: Binding(get: { draft == "true" }, set: { newValue in
                    draft = newValue ? "true" : "false"
                    onSave()
                })) {
                    Text(draft == "true" ? "已启用" : "已禁用").font(FishFont.ui)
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
                    Button("应用") { onSave() }
                        .disabled(draft == (field.value?.display ?? ""))
                }
            case "textarea":
                VStack(alignment: .leading, spacing: 4) {
                    TextEditor(text: $draft)
                        .font(FishFont.mono)
                        .frame(minHeight: 70, maxHeight: 120)
                        .overlay(RoundedRectangle(cornerRadius: 6).stroke(Color.secondary.opacity(0.25)))
                    Button("保存") { onSave() }
                        .disabled(draft == (field.value?.display ?? ""))
                }
            default:
                HStack {
                    TextField(field.type == "number" ? "数字" : "值", text: $draft)
                        .textFieldStyle(.roundedBorder)
                        .frame(maxWidth: 320)
                    Button("保存") { onSave() }
                        .disabled(draft == (field.value?.display ?? ""))
                }
            }
            if field.modified == true {
                Button("恢复默认值") { onReset() }
                    .font(FishFont.ui).foregroundStyle(.secondary).buttonStyle(.plain)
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
            model.flash("当前模型已设为 \(modelId) @ \(provider)")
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
            PageHeader("配置", subtitle: "分组配置、搜索与类型化编辑（参考 Hermes Desktop 设置页）") {
                HStack {
                    Button("运行诊断") { Task { await runDoctor() } }
                    Button("刷新") {
                        Task { await loadSchema(); await model.refreshAll() }
                    }
                }
            }
            Divider()
            VStack(alignment: .leading, spacing: 8) {
                GroupBox("当前模型") {
                    VStack(alignment: .leading, spacing: 6) {
                        ResponsiveBar {
                        HStack(spacing: 10) {
                            Text("提供商").foregroundStyle(.secondary).frame(width: 70, alignment: .leading)
                            Picker("提供商", selection: $state.activeProvider) {
                                ForEach(providerNames, id: \.self) { item in Text(item).tag(item) }
                            }
                            .labelsHidden().frame(width: 200)
                            Text("模型").foregroundStyle(.secondary).frame(width: 55, alignment: .leading)
                            TextField("筛选模型…", text: $state.modelFilter)
                                .textFieldStyle(.roundedBorder).frame(width: 150)
                            Menu("选择（\(filteredSwitchOptions.count)）") {
                                ForEach(filteredSwitchOptions.prefix(60)) { option in
                                    Button("\(option.id) · 上下文 \(option.context ?? 0)") {
                                        state.activeModel = option.id
                                    }
                                }
                            }
                            .frame(width: 170)
                        }
                        }
                        ResponsiveBar {
                        HStack(spacing: 10) {
                            Text("已选模型").foregroundStyle(.secondary).frame(width: 70, alignment: .leading)
                            TextField("模型 ID（缺失模型会自动加入提供商）", text: $state.activeModel)
                                .textFieldStyle(.roundedBorder).frame(maxWidth: 320)
                            Button("设为当前") { Task { await switchModel() } }
                                .buttonStyle(.borderedProminent)
                                .disabled(state.activeModel.trimmingCharacters(in: .whitespaces).isEmpty || state.activeProvider.trimmingCharacters(in: .whitespaces).isEmpty)
                            Text("当前：\(model.modelsInfo?.model ?? "—") @ \(model.modelsInfo?.provider ?? "—") · 上下文 \(model.modelsInfo?.active_context_window ?? 0)")
                                .font(FishFont.meta).foregroundStyle(.secondary)
                        }
                        }
                    }
                    .padding(4)
                }
                .padding(.horizontal, 16)
                HStack {
                    Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                    TextField("搜索配置项（上下文、压缩、记忆、权限…）", text: $state.search)
                        .textFieldStyle(.roundedBorder)
                    if !state.search.isEmpty {
                        Button("清除") { state.search = "" }
                    }
                }
                .padding(.horizontal, 16)
                .padding(.top, 10)
                AdaptiveScrollView {
                    VStack(alignment: .leading, spacing: 14) {
                        if state.loading { ProgressView("正在加载配置结构…").padding(.vertical, 6) }
                        if filteredGroups.isEmpty && !state.loading {
                            Text("没有匹配的配置项。").font(FishFont.ui).foregroundStyle(.secondary)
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
                                    Text(group.title).font(FishFont.section)
                                    if let description = group.description, !description.isEmpty {
                                        Text(description).font(FishFont.ui).foregroundStyle(.secondary)
                                    }
                                }
                            }
                        }
                        GroupBox("高级：原始配置与诊断") {
                            VStack(alignment: .leading, spacing: 8) {
                                Toggle("显示原始配置编辑器", isOn: $state.showRaw)
                                if state.showRaw {
                                    HStack {
                                        TextField("键（点分路径）", text: $state.key).textFieldStyle(.roundedBorder)
                                        TextField("值（JSON 或文本）", text: $state.value).textFieldStyle(.roundedBorder)
                                        Button("设置") { Task { await setRaw() } }.disabled(state.key.isEmpty)
                                    }
                                    ForEach(Array(model.configValues.keys.sorted()), id: \.self) { item in
                                        HStack(alignment: .top) {
                                            Text(item)
                                                .font(FishFont.mono)
                                                .foregroundStyle(.secondary)
                                                .frame(width: 220, alignment: .leading)
                                            Text(model.configValues[item]?.display ?? "")
                                                .font(FishFont.mono)
                                                .textSelection(.enabled)
                                            Spacer()
                                            Button("删除", role: .destructive) {
                                                Task {
                                                    do {
                                                        try await model.client.unsetConfig(key: item)
                                                        await loadSchema()
                                                        await model.refreshAll()
                                                    } catch { model.fail(error) }
                                                }
                                            }
                                            .font(FishFont.ui)
                                        }
                                        Divider()
                                    }
                                }
                                Divider()
                                if state.doctorOutput.isEmpty {
                                    Text("点击「运行诊断」刷新诊断信息。").font(FishFont.ui).foregroundStyle(.secondary)
                                } else {
                                    Text(state.doctorOutput)
                                        .font(FishFont.mono)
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
                model.fail(APIError(message: "\(field.label) 需要填写数字"))
                return
            }
        } else {
            value = state.drafts[field.key] ?? ""
        }
        do {
            try await model.client.setConfig(key: field.key, value: value)
            await loadSchema()
            await model.refreshAll()
            model.flash("已保存：\(field.label)")
        } catch { model.fail(error) }
    }

    private func resetField(_ field: ConfigField) async {
        do {
            try await model.client.unsetConfig(key: field.key)
            await loadSchema()
            await model.refreshAll()
            model.flash("已将 \(field.label) 恢复默认值")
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
