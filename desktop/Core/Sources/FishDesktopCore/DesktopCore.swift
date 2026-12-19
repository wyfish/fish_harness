import Foundation

/// Pure, UI-free logic shared by the Fish Harness desktop app and its XCTest suite.
public enum DesktopLogic {
    public static func estimateTokenCount(recentText: String, input: String) -> Int {
        let combined = recentText + input
        return max(1, Int(Double(combined.count) / 3.2))
    }

    public static func normalizeProvider(_ value: String?) -> String {
        let raw = value ?? ""
        if raw.hasPrefix("custom:") {
            return String(raw.dropFirst("custom:".count))
        }
        return raw
    }

    public static func reasoningLabel(_ effort: String) -> String {
        switch effort {
        case "": return "默认"
        case "none": return "关闭"
        case "minimal": return "最低"
        case "low": return "低"
        case "medium": return "中"
        case "high": return "高"
        case "xhigh": return "最高"
        default: return effort
        }
    }

    public static func sessionTitle(_ title: String?) -> String {
        let trimmed = (title ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.isEmpty ? "无标题会话" : trimmed
    }

    public static func sessionAge(timestamp: String?, now: Date = Date()) -> String {
        guard let timestamp = timestamp, !timestamp.isEmpty else { return "" }
        let withFraction = ISO8601DateFormatter()
        withFraction.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        let plain = ISO8601DateFormatter()
        plain.formatOptions = [.withInternetDateTime]
        guard let date = withFraction.date(from: timestamp) ?? plain.date(from: timestamp) else {
            return ""
        }
        let seconds = max(0, Int(now.timeIntervalSince(date)))
        if seconds < 60 { return "刚刚" }
        if seconds < 3600 { return "\(seconds / 60)分" }
        if seconds < 86400 { return "\(seconds / 3600)时" }
        return "\(seconds / 86400)天"
    }
}
