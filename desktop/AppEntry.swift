import SwiftUI
import AppKit

struct FishHarnessApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate
    @StateObject private var model = AppModel()
    @StateObject private var appearance = AppearanceStore.shared

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(model)
                .environmentObject(appearance)
                .frame(minWidth: 400, minHeight: 620)
                .task { await model.boot() }
        }
        .windowResizability(.contentMinSize)
        .defaultSize(width: 1200, height: 800)
        .commands {
            CommandGroup(replacing: .newItem) {
                Button("新建对话") { model.newChat() }
                    .keyboardShortcut("n", modifiers: .command)
            }
            CommandMenu("前往") {
                Button("对话") { model.select(.chat) }.keyboardShortcut("1", modifiers: .command)
                Button("概览") { model.select(.overview) }.keyboardShortcut("2", modifiers: .command)
                Button("会话") { model.select(.sessions) }.keyboardShortcut("3", modifiers: .command)
                Button("智能体") { model.select(.agents) }.keyboardShortcut("4", modifiers: .command)
                Button("工作区") { model.select(.workspaces) }.keyboardShortcut("5", modifiers: .command)
                Button("定时任务") { model.select(.cron) }.keyboardShortcut("6", modifiers: .command)
                Button("技能") { model.select(.skills) }.keyboardShortcut("7", modifiers: .command)
                Button("插件") { model.select(.plugins) }.keyboardShortcut("8", modifiers: .command)
                Button("MCP") { model.select(.mcp) }.keyboardShortcut("9", modifiers: .command)
            }
            CommandGroup(replacing: .appSettings) {
                Button("设置…") { model.select(.settings) }
                    .keyboardShortcut(",", modifiers: .command)
            }
            CommandMenu("应用") {
                Button("命令面板…") { model.showCommandPalette = true }
                    .keyboardShortcut(KeyEquivalent(Character(appearance.commandPaletteKey)), modifiers: .command)
                Divider()
                Button("刷新") { Task { await model.refreshAll() } }
                    .keyboardShortcut("r", modifiers: .command)
                Button("新建会话") { Task { await model.createNewSession() } }
                    .keyboardShortcut("t", modifiers: .command)
                Divider()
                Button("打开数据目录") {
                    NSWorkspace.shared.open(URL(fileURLWithPath: model.overview?.home ?? NSHomeDirectory()))
                }
                Button("打开文档") {
                    let docs = NSHomeDirectory() + "/fish_harness/docs/HERMES_STUDY.md"
                    if FileManager.default.fileExists(atPath: docs) {
                        NSWorkspace.shared.open(URL(fileURLWithPath: docs))
                    }
                }
            }
        }
    }
}

enum SmokeRunner {
    static func run() -> Int32 {
        let env = ProcessInfo.processInfo.environment
        let home = env["FISH_HARNESS_HOME"] ?? (NSHomeDirectory() + "/.fish_harness")
        try? FileManager.default.createDirectory(atPath: home, withIntermediateDirectories: true)
        let cwd = env["FISH_DESKTOP_CWD"] ?? NSHomeDirectory()
        let resources = Bundle.main.resourcePath ?? FileManager.default.currentDirectoryPath
        var python = "/usr/bin/python3"
        for candidate in ["/opt/homebrew/bin/python3.11", "/opt/homebrew/opt/python@3.11/bin/python3.11",
                          "/usr/local/bin/python3.11", "/opt/homebrew/bin/python3"] {
            if FileManager.default.isExecutableFile(atPath: candidate) { python = candidate; break }
        }
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: python)
        proc.arguments = ["-m", "fish_harness.desktop_backend", "--home", home, "--cwd", cwd,
                          "--port", "0", "--provider", "echo"]
        var penv = env
        let smokeToken = env["FISH_CONSOLE_TOKEN"] ?? UUID().uuidString.replacingOccurrences(of: "-", with: "")
        penv["FISH_CONSOLE_TOKEN"] = smokeToken
        let src = resources + "/fish_harness/src"
        if FileManager.default.fileExists(atPath: src) { penv["PYTHONPATH"] = src }
        penv["PYTHONDONTWRITEBYTECODE"] = "1"
        proc.environment = penv
        let pipe = Pipe()
        proc.standardOutput = pipe
        proc.standardError = FileHandle.nullDevice
        do { try proc.run() } catch {
            print("SMOKE_FAIL launch: \(error)")
            return 1
        }
        defer { if proc.isRunning { proc.terminate() } }

        let handle = pipe.fileHandleForReading
        var buffer = Data()
        var port: Int?
        let deadline = Date().addingTimeInterval(30)
        while Date() < deadline && port == nil {
            let chunk = handle.availableData
            if chunk.isEmpty { break }
            buffer.append(chunk)
            if let text = String(data: buffer, encoding: .utf8) {
                for line in text.split(separator: "\n") where line.hasPrefix("FISH_CONSOLE_PORT=") {
                    port = Int(line.replacingOccurrences(of: "FISH_CONSOLE_PORT=", with: "")
                        .trimmingCharacters(in: .whitespaces))
                }
            }
        }
        guard let readyPort = port else {
            print("SMOKE_FAIL backend did not start")
            return 1
        }
        let base = "http://127.0.0.1:\(readyPort)/api/v1"
        guard let overviewData = syncRequest(url: base + "/overview", method: "GET", body: nil, token: smokeToken),
              let overview = try? JSONSerialization.jsonObject(with: overviewData) as? [String: Any]
        else {
            print("SMOKE_FAIL overview")
            return 1
        }
        let chatBody = try? JSONSerialization.data(withJSONObject: ["text": "smoke"], options: [])
        guard let chatData = syncRequest(url: base + "/chat", method: "POST", body: chatBody, token: smokeToken),
              let chat = try? JSONSerialization.jsonObject(with: chatData) as? [String: Any]
        else {
            print("SMOKE_FAIL chat")
            return 1
        }
        let result: [String: Any] = [
            "ok": true,
            "version": overview["version"] ?? "",
            "provider": overview["provider"] ?? "",
            "home": overview["home"] ?? "",
            "chat": chat["reply"] ?? "",
            "session_id": chat["session_id"] ?? "",
        ]
        if let data = try? JSONSerialization.data(withJSONObject: result, options: [.sortedKeys]),
           let text = String(data: data, encoding: .utf8) {
            print("SMOKE_OK " + text)
        } else {
            print("SMOKE_OK")
        }
        return 0
    }

    private static func syncRequest(url: String, method: String, body: Data?, token: String = "") -> Data? {
        guard let target = URL(string: url) else { return nil }
        var request = URLRequest(url: target)
        request.httpMethod = method
        if !token.isEmpty { request.setValue(token, forHTTPHeaderField: "X-Fish-Token") }
        if let body = body {
            request.httpBody = body
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let semaphore = DispatchSemaphore(value: 0)
        var output: Data?
        let task = URLSession.shared.dataTask(with: request) { data, response, error in
            if let error = error {
                FileHandle.standardError.write(Data("smoke request error: \(error)\n".utf8))
            }
            if let http = response as? HTTPURLResponse, !(200..<300).contains(http.statusCode) {
                output = nil
            } else {
                output = data
            }
            semaphore.signal()
        }
        task.resume()
        _ = semaphore.wait(timeout: .now() + 60)
        return output
    }
}

@main
enum Launcher {
    static func main() {
        if CommandLine.arguments.contains("--smoke") {
            exit(SmokeRunner.run())
        }
        FishHarnessApp.main()
    }
}
