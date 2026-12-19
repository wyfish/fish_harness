import Foundation
import AppKit
import ApplicationServices
import CoreGraphics

func emit(_ object: [String: Any], code: Int32 = 0) -> Never {
    if let data = try? JSONSerialization.data(withJSONObject: object, options: [.sortedKeys]) {
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write("\n".data(using: .utf8)!)
    }
    exit(code)
}

func checkPermissions() -> [String: Any] {
    return [
        "accessibility": AXIsProcessTrusted(),
        "screen_recording": CGPreflightScreenCaptureAccess(),
    ]
}

let args = CommandLine.arguments
let command = args.count > 1 ? args[1].lowercased() : "check"

if command == "check" {
    emit(checkPermissions())
}

if command == "act" {
    let raw = FileHandle.standardInput.readDataToEndOfFile()
    guard let payload = try? JSONSerialization.jsonObject(with: raw) as? [String: Any] else {
        emit(["ok": false, "error": "invalid JSON action payload"], code: 2)
    }
    let action = (payload["action"] as? String ?? "").lowercased()
    guard AXIsProcessTrusted() else {
        emit(["ok": false, "error": "accessibility permission is not granted",
              "permissions": checkPermissions()], code: 3)
    }
    if let appName = payload["app"] as? String, !appName.isEmpty {
        let running = NSWorkspace.shared.runningApplications.first {
            ($0.localizedName ?? "").caseInsensitiveCompare(appName) == .orderedSame
        }
        if let app = running {
            app.activate(options: [.activateIgnoringOtherApps])
        } else {
            _ = NSWorkspace.shared.launchApplication(appName)
        }
        usleep(150_000)
    }
    switch action {
    case "click":
        guard let target = payload["target"] as? [String: Any],
              let x = (target["x"] as? NSNumber)?.doubleValue,
              let y = (target["y"] as? NSNumber)?.doubleValue else {
            emit(["ok": false, "error": "click requires target.x and target.y"], code: 2)
        }
        let point = CGPoint(x: x, y: y)
        CGEvent(mouseEventSource: nil, mouseType: .mouseMoved,
                mouseCursorPosition: point, mouseButton: .left)?.post(tap: .cghidEventTap)
        CGEvent(mouseEventSource: nil, mouseType: .leftMouseDown,
                mouseCursorPosition: point, mouseButton: .left)?.post(tap: .cghidEventTap)
        usleep(40_000)
        CGEvent(mouseEventSource: nil, mouseType: .leftMouseUp,
                mouseCursorPosition: point, mouseButton: .left)?.post(tap: .cghidEventTap)
        emit(["ok": true, "action": "click", "x": x, "y": y])
    case "move":
        guard let target = payload["target"] as? [String: Any],
              let x = (target["x"] as? NSNumber)?.doubleValue,
              let y = (target["y"] as? NSNumber)?.doubleValue else {
            emit(["ok": false, "error": "move requires target.x and target.y"], code: 2)
        }
        let point = CGPoint(x: x, y: y)
        CGEvent(mouseEventSource: nil, mouseType: .mouseMoved,
                mouseCursorPosition: point, mouseButton: .left)?.post(tap: .cghidEventTap)
        emit(["ok": true, "action": "move", "x": x, "y": y])
    case "type":
        let text = payload["text"] as? String ?? ""
        guard !text.isEmpty else {
            emit(["ok": false, "error": "type requires non-empty text"], code: 2)
        }
        let units = Array(text.utf16)
        let down = CGEvent(keyboardEventSource: nil, virtualKey: 0, keyDown: true)
        down?.keyboardSetUnicodeString(stringLength: units.count, unicodeString: units)
        down?.post(tap: .cghidEventTap)
        let up = CGEvent(keyboardEventSource: nil, virtualKey: 0, keyDown: false)
        up?.keyboardSetUnicodeString(stringLength: units.count, unicodeString: units)
        up?.post(tap: .cghidEventTap)
        emit(["ok": true, "action": "type", "characters": text.count])
    case "key":
        guard let key = (payload["key"] as? NSNumber)?.uint16Value else {
            emit(["ok": false, "error": "key requires numeric key code"], code: 2)
        }
        CGEvent(keyboardEventSource: nil, virtualKey: CGKeyCode(key), keyDown: true)?
            .post(tap: .cghidEventTap)
        usleep(30_000)
        CGEvent(keyboardEventSource: nil, virtualKey: CGKeyCode(key), keyDown: false)?
            .post(tap: .cghidEventTap)
        emit(["ok": true, "action": "key", "key": Int(key)])
    case "activate":
        emit(["ok": true, "action": "activate"])
    default:
        emit(["ok": false, "error": "unsupported action: \(action)"], code: 2)
    }
}

emit(["ok": false, "error": "usage: cua_helper check|act"], code: 2)
