import Foundation

@main
struct DesktopCoreSelfTest {
    static func main() {
        var failures = 0
        func check(_ condition: @autoclosure () -> Bool, _ message: String) {
            if !condition() {
                failures += 1
                print("FAIL: \(message)")
            }
        }
        check(DesktopLogic.estimateTokenCount(recentText: "", input: "") == 1, "empty estimate")
        check(DesktopLogic.estimateTokenCount(recentText: String(repeating: "a", count: 320), input: "") == 100, "estimate 320")
        check(DesktopLogic.normalizeProvider("custom:deepseek") == "deepseek", "normalize custom")
        check(DesktopLogic.normalizeProvider(nil) == "", "normalize nil")
        check(DesktopLogic.reasoningLabel("") == "默认", "reasoning empty")
        check(DesktopLogic.reasoningLabel("high") == "高", "reasoning high")
        check(DesktopLogic.reasoningLabel("xhigh") == "最高", "reasoning xhigh")
        check(DesktopLogic.sessionTitle(nil) == "无标题会话", "title nil")
        check(DesktopLogic.sessionTitle("  hi ") == "hi", "title trim")
        let now = Date(timeIntervalSince1970: 1_800_000_000)
        func stamp(_ secondsAgo: TimeInterval) -> String {
            ISO8601DateFormatter().string(from: now.addingTimeInterval(-secondsAgo))
        }
        check(DesktopLogic.sessionAge(timestamp: nil, now: now) == "", "age nil")
        check(DesktopLogic.sessionAge(timestamp: stamp(10), now: now) == "刚刚", "age just now")
        check(DesktopLogic.sessionAge(timestamp: stamp(120), now: now) == "2分", "age minutes")
        check(DesktopLogic.sessionAge(timestamp: stamp(7200), now: now) == "2时", "age hours")
        check(DesktopLogic.sessionAge(timestamp: stamp(172800), now: now) == "2天", "age days")
        print("Executed 5 tests, with \(failures) failures")
        exit(failures == 0 ? 0 : 1)
    }
}
