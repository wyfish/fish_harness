import XCTest
@testable import FishDesktopCore

final class DesktopCoreTests: XCTestCase {
    func testTokenEstimateIsBoundedAndDeterministic() {
        XCTAssertEqual(DesktopLogic.estimateTokenCount(recentText: "", input: ""), 1)
        XCTAssertEqual(DesktopLogic.estimateTokenCount(recentText: String(repeating: "a", count: 320), input: ""), 100)
        XCTAssertEqual(DesktopLogic.estimateTokenCount(recentText: "abc", input: "abc"), 1)
    }

    func testNormalizeProviderStripsCustomPrefix() {
        XCTAssertEqual(DesktopLogic.normalizeProvider("custom:deepseek"), "deepseek")
        XCTAssertEqual(DesktopLogic.normalizeProvider("deepseek"), "deepseek")
        XCTAssertEqual(DesktopLogic.normalizeProvider(nil), "")
    }

    func testReasoningLabels() {
        XCTAssertEqual(DesktopLogic.reasoningLabel(""), "默认")
        XCTAssertEqual(DesktopLogic.reasoningLabel("high"), "高")
        XCTAssertEqual(DesktopLogic.reasoningLabel("xhigh"), "最高")
        XCTAssertEqual(DesktopLogic.reasoningLabel("custom"), "custom")
    }

    func testSessionTitleFallbackAndTrim() {
        XCTAssertEqual(DesktopLogic.sessionTitle(nil), "无标题会话")
        XCTAssertEqual(DesktopLogic.sessionTitle("   "), "无标题会话")
        XCTAssertEqual(DesktopLogic.sessionTitle("  hello  "), "hello")
    }

    func testSessionAgeBuckets() {
        let now = Date(timeIntervalSince1970: 1_800_000_000)
        func stamp(_ secondsAgo: TimeInterval) -> String {
            ISO8601DateFormatter().string(from: now.addingTimeInterval(-secondsAgo))
        }
        XCTAssertEqual(DesktopLogic.sessionAge(timestamp: nil, now: now), "")
        XCTAssertEqual(DesktopLogic.sessionAge(timestamp: stamp(10), now: now), "刚刚")
        XCTAssertEqual(DesktopLogic.sessionAge(timestamp: stamp(120), now: now), "2分")
        XCTAssertEqual(DesktopLogic.sessionAge(timestamp: stamp(7200), now: now), "2时")
        XCTAssertEqual(DesktopLogic.sessionAge(timestamp: stamp(172800), now: now), "2天")
        XCTAssertEqual(DesktopLogic.sessionAge(timestamp: "not-a-date", now: now), "")
    }
}
