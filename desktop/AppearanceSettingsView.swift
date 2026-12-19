import SwiftUI

// MARK: - Appearance & keybinding preferences

final class AppearanceStore: ObservableObject {
    static let shared = AppearanceStore()

    @Published var theme: String {
        didSet { persist() }
    }
    @Published var fontScale: Double {
        didSet { persist() }
    }
    @Published var interfaceMode: String {
        didSet { persist() }
    }
    @Published var commandPaletteKey: String {
        didSet { persist() }
    }
    @Published var rightPanelWidth: Double {
        didSet { persist() }
    }

    static let defaultRightPanelWidth: Double = 320
    static let minRightPanelWidth: Double = 200
    static let maxRightPanelWidth: Double = 760

    private init() {
        let defaults = UserDefaults.standard
        let savedTheme = defaults.string(forKey: "fish.appearance.theme") ?? "system"
        theme = ["system", "light", "dark"].contains(savedTheme) ? savedTheme : "system"
        let savedScale = defaults.object(forKey: "fish.appearance.fontScale") as? Double ?? 1.0
        fontScale = min(1.25, max(0.85, savedScale))
        let savedMode = defaults.string(forKey: "fish.appearance.interfaceMode") ?? "standard"
        interfaceMode = ["standard", "simple"].contains(savedMode) ? savedMode : "standard"
        let savedKey = defaults.string(forKey: "fish.appearance.commandPaletteKey") ?? "k"
        commandPaletteKey = ["k", "p"].contains(savedKey.lowercased()) ? savedKey.lowercased() : "k"
        let savedRight = defaults.object(forKey: "fish.layout.rightPanelWidth") as? Double ?? Self.defaultRightPanelWidth
        rightPanelWidth = min(Self.maxRightPanelWidth, max(Self.minRightPanelWidth, savedRight))
    }

    private func persist() {
        let defaults = UserDefaults.standard
        defaults.set(theme, forKey: "fish.appearance.theme")
        defaults.set(fontScale, forKey: "fish.appearance.fontScale")
        defaults.set(interfaceMode, forKey: "fish.appearance.interfaceMode")
        defaults.set(commandPaletteKey, forKey: "fish.appearance.commandPaletteKey")
        defaults.set(rightPanelWidth, forKey: "fish.layout.rightPanelWidth")
    }

    var colorScheme: ColorScheme? {
        switch theme {
        case "light": return .light
        case "dark": return .dark
        default: return nil
        }
    }

    var themeLabel: String {
        switch theme {
        case "light": return "浅色"
        case "dark": return "深色"
        default: return "跟随系统"
        }
    }

    var interfaceModeLabel: String {
        interfaceMode == "simple" ? "简化" : "标准"
    }

    var paletteShortcutLabel: String {
        commandPaletteKey == "p" ? "⌘P" : "⌘K"
    }

    func resetDefaults() {
        theme = "system"
        fontScale = 1.0
        interfaceMode = "standard"
        commandPaletteKey = "k"
        rightPanelWidth = Self.defaultRightPanelWidth
    }
}

// MARK: - Appearance settings page

struct AppearanceSettingsView: View {
    @EnvironmentObject var model: AppModel
    @EnvironmentObject var appearance: AppearanceStore

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            PageHeader("外观与键位", subtitle: "主题、界面字号、界面模式与键盘快捷键；更改会立即应用并保存。") {
                Button("恢复默认") { appearance.resetDefaults() }
                    .font(FishFont.ui)
            }
            AdaptiveScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    GroupBox("主题") {
                        VStack(alignment: .leading, spacing: 8) {
                            Picker("主题", selection: $appearance.theme) {
                                Text("跟随系统").tag("system")
                                Text("浅色").tag("light")
                                Text("深色").tag("dark")
                            }
                            .pickerStyle(.segmented)
                            .labelsHidden()
                            Text("当前主题：\(appearance.themeLabel)")
                                .font(FishFont.meta)
                                .foregroundStyle(.secondary)
                        }
                        .padding(6)
                    }
                    GroupBox("界面字号") {
                        VStack(alignment: .leading, spacing: 8) {
                            HStack(spacing: 10) {
                                Text("字号缩放").font(FishFont.ui)
                                Slider(value: $appearance.fontScale, in: 0.85...1.25, step: 0.05)
                                Text(String(format: "%.2fx", appearance.fontScale))
                                    .font(FishFont.mono)
                                    .frame(width: 48, alignment: .trailing)
                            }
                            Text("预览：给 Fish 发消息，让它阅读代码、运行命令或整理工作区。")
                                .font(FishFont.ui)
                                .foregroundStyle(.secondary)
                            Text("覆盖标题、正文、元信息、输入框与等宽文本的全局尺度。")
                                .font(FishFont.meta)
                                .foregroundStyle(.tertiary)
                        }
                        .padding(6)
                    }
                    GroupBox("界面模式") {
                        VStack(alignment: .leading, spacing: 8) {
                            Picker("界面模式", selection: $appearance.interfaceMode) {
                                Text("标准").tag("standard")
                                Text("简化").tag("simple")
                            }
                            .pickerStyle(.segmented)
                            .labelsHidden()
                            Text("当前模式：\(appearance.interfaceModeLabel)。简化模式会隐藏设置页的说明文字，保留核心操作。")
                                .font(FishFont.meta)
                                .foregroundStyle(.secondary)
                        }
                        .padding(6)
                    }
                    GroupBox("键盘快捷键") {
                        VStack(alignment: .leading, spacing: 9) {
                            Picker("命令面板快捷键", selection: $appearance.commandPaletteKey) {
                                Text("⌘K").tag("k")
                                Text("⌘P").tag("p")
                            }
                            .pickerStyle(.segmented)
                            .labelsHidden()
                            HStack {
                                Text("命令面板").font(FishFont.ui)
                                Spacer()
                                Text(appearance.paletteShortcutLabel).font(FishFont.mono)
                            }
                            Divider()
                            KeyBindingRow(title: "新建对话", keys: "⌘N")
                            KeyBindingRow(title: "新会话", keys: "⌘T")
                            KeyBindingRow(title: "刷新数据", keys: "⌘R")
                            KeyBindingRow(title: "前往页面", keys: "⌘1 – ⌘9")
                            KeyBindingRow(title: "设置", keys: "⌘,")
                        }
                        .padding(6)
                    }
                }
                .padding(.horizontal, 24)
                .padding(.vertical, 16)
                .frame(maxWidth: 860, alignment: .leading)
            }
        }
    }
}

struct KeyBindingRow: View {
    let title: String
    let keys: String

    var body: some View {
        HStack {
            Text(title).font(FishFont.ui)
            Spacer()
            Text(keys)
                .font(FishFont.mono)
                .padding(.horizontal, 6)
                .padding(.vertical, 2)
                .background(RoundedRectangle(cornerRadius: 5).fill(Color.secondary.opacity(0.12)))
        }
        .accessibilityElement(children: .combine)
    }
}
