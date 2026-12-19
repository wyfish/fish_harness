import SwiftUI
import AppKit

/// Translate AppKit key events into the raw byte sequences a PTY shell expects.
enum TerminalKeyEncoder {
    private static func cursorSequence(_ final: String, modifierCode: Int) -> String {
        modifierCode > 1 ? "\u{1b}[1;\(modifierCode)\(final)" : "\u{1b}[\(final)"
    }

    private static func tildeSequence(_ number: Int, modifierCode: Int) -> String {
        modifierCode > 1 ? "\u{1b}[\(number);\(modifierCode)~" : "\u{1b}[\(number)~"
    }

    static func sequence(for event: NSEvent) -> String? {
        let mods = event.modifierFlags.intersection([.command, .control, .option, .shift])
        if mods.contains(.command) { return nil }
        let shift = mods.contains(.shift)
        let option = mods.contains(.option)
        let control = mods.contains(.control)
        let modifierCode = 1 + (shift ? 1 : 0) + (option ? 2 : 0) + (control ? 4 : 0)

        switch event.keyCode {
        case 36, 76: return "\r"
        case 51: return option ? "\u{1b}\u{7f}" : "\u{7f}"
        case 117: return tildeSequence(3, modifierCode: modifierCode)
        case 48: return shift ? "\u{1b}[Z" : "\t"
        case 53: return "\u{1b}"
        case 123: return cursorSequence("D", modifierCode: modifierCode)
        case 124: return cursorSequence("C", modifierCode: modifierCode)
        case 125: return cursorSequence("B", modifierCode: modifierCode)
        case 126: return cursorSequence("A", modifierCode: modifierCode)
        case 115: return cursorSequence("H", modifierCode: modifierCode)
        case 119: return cursorSequence("F", modifierCode: modifierCode)
        case 116: return tildeSequence(5, modifierCode: modifierCode)
        case 121: return tildeSequence(6, modifierCode: modifierCode)
        case 122: return "\u{1b}OP"
        case 120: return "\u{1b}OQ"
        case 99: return "\u{1b}OR"
        case 118: return "\u{1b}OS"
        case 96: return "\u{1b}[15~"
        case 97: return "\u{1b}[17~"
        case 98: return "\u{1b}[18~"
        case 100: return "\u{1b}[19~"
        case 101: return "\u{1b}[20~"
        case 109: return "\u{1b}[21~"
        case 103: return "\u{1b}[23~"
        case 111: return "\u{1b}[24~"
        default: break
        }

        if control {
            if let key = event.charactersIgnoringModifiers?.lowercased().unicodeScalars.first {
                let value = key.value
                if value >= 97 && value <= 122 {
                    return String(UnicodeScalar(value - 96)!)
                }
                switch key {
                case "[": return "\u{1b}"
                case "\\": return "\u{1c}"
                case "]": return "\u{1d}"
                case "^": return "\u{1e}"
                case "_": return "\u{1f}"
                case " ": return "\u{0}"
                case "?": return "\u{7f}"
                default: break
                }
            }
            if let chars = event.characters, let first = chars.unicodeScalars.first, first.value < 32 {
                return chars
            }
        }

        if let chars = event.characters, !chars.isEmpty {
            if option, let plain = event.charactersIgnoringModifiers, !plain.isEmpty,
               plain.unicodeScalars.allSatisfy({ $0.value < 128 }) {
                return "\u{1b}" + plain
            }
            return chars
        }
        return nil
    }
}

final class TerminalKeyTextView: NSTextView {
    var keyHandler: ((String) -> Void)?
    var focusHandler: (() -> Void)?
    var blurHandler: (() -> Void)?

    override var acceptsFirstResponder: Bool { true }

    override func becomeFirstResponder() -> Bool {
        let result = super.becomeFirstResponder()
        if result { focusHandler?() }
        return result
    }

    override func resignFirstResponder() -> Bool {
        let result = super.resignFirstResponder()
        if result { blurHandler?() }
        return result
    }

    override func mouseDown(with event: NSEvent) {
        window?.makeFirstResponder(self)
        super.mouseDown(with: event)
    }

    override func keyDown(with event: NSEvent) {
        if event.modifierFlags.contains(.command) {
            if event.charactersIgnoringModifiers?.lowercased() == "v" {
                paste(nil)
                return
            }
            super.keyDown(with: event)
            return
        }
        if let sequence = TerminalKeyEncoder.sequence(for: event) {
            keyHandler?(sequence)
            return
        }
        super.keyDown(with: event)
    }

    override func paste(_ sender: Any?) {
        guard let text = NSPasteboard.general.string(forType: .string), !text.isEmpty else { return }
        let normalized = text
            .replacingOccurrences(of: "\r\n", with: "\r")
            .replacingOccurrences(of: "\n", with: "\r")
        keyHandler?(normalized)
    }
}

struct TerminalSurfaceRepresentable: NSViewRepresentable {
    let output: String
    let alive: Bool
    let fontScale: Double
    let onSend: (String) -> Void
    let onFocus: () -> Void
    let onBlur: () -> Void

    final class Coordinator {
        var lastOutput: String?
        var lastFontSize: CGFloat = 0
    }

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeNSView(context: Context) -> NSScrollView {
        let scroll = NSScrollView()
        scroll.drawsBackground = true
        scroll.backgroundColor = .textBackgroundColor
        scroll.hasVerticalScroller = true
        scroll.hasHorizontalScroller = false
        scroll.autohidesScrollers = true
        scroll.borderType = .noBorder

        let textView = TerminalKeyTextView(frame: NSRect(x: 0, y: 0, width: 360, height: 200))
        textView.isEditable = false
        textView.isSelectable = true
        textView.isRichText = false
        textView.allowsUndo = false
        textView.drawsBackground = true
        textView.backgroundColor = .textBackgroundColor
        textView.textColor = .textColor
        textView.isAutomaticQuoteSubstitutionEnabled = false
        textView.isAutomaticDashSubstitutionEnabled = false
        textView.isAutomaticTextReplacementEnabled = false
        textView.isAutomaticSpellingCorrectionEnabled = false
        textView.isAutomaticLinkDetectionEnabled = false
        textView.textContainerInset = NSSize(width: 8, height: 8)
        textView.isVerticallyResizable = true
        textView.isHorizontallyResizable = false
        textView.autoresizingMask = [.width]
        textView.minSize = NSSize(width: 0, height: 0)
        textView.maxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: CGFloat.greatestFiniteMagnitude)
        textView.textContainer?.containerSize = NSSize(width: 0, height: CGFloat.greatestFiniteMagnitude)
        textView.textContainer?.widthTracksTextView = true
        scroll.documentView = textView
        return scroll
    }

    func updateNSView(_ scrollView: NSScrollView, context: Context) {
        guard let textView = scrollView.documentView as? TerminalKeyTextView else { return }
        let size = max(10, CGFloat(12.5 * fontScale))
        if abs(context.coordinator.lastFontSize - size) > 0.01 {
            context.coordinator.lastFontSize = size
            textView.font = NSFont.monospacedSystemFont(ofSize: size, weight: .regular)
        }
        textView.keyHandler = onSend
        textView.focusHandler = onFocus
        textView.blurHandler = onBlur

        let rendered: String
        if output.isEmpty && !alive {
            rendered = "终端已退出"
        } else {
            rendered = output
        }
        if context.coordinator.lastOutput != rendered {
            let clip = scrollView.contentView.bounds
            let documentHeight = textView.frame.height
            let atBottom = clip.maxY >= documentHeight - 28 || documentHeight <= clip.height + 28
            context.coordinator.lastOutput = rendered
            textView.string = rendered
            textView.font = NSFont.monospacedSystemFont(ofSize: size, weight: .regular)
            textView.textColor = .textColor
            textView.textContainerInset = NSSize(width: 8, height: 8)
            if atBottom {
                DispatchQueue.main.async { [weak scrollView, weak textView] in
                    guard let scrollView, let textView else { return }
                    textView.layoutManager?.ensureLayout(for: textView.textContainer!)
                    let maxY = max(0, textView.frame.height - scrollView.contentView.bounds.height)
                    scrollView.contentView.scroll(to: NSPoint(x: 0, y: maxY))
                    scrollView.reflectScrolledClipView(scrollView.contentView)
                }
            }
        }
    }
}

final class TerminalFocusState: ObservableObject {
    @Published var focused = false
}

/// Directly interactive terminal surface: click inside and type; keys go straight
/// to the PTY shell, no bottom input field or send button.
struct TerminalSurface: View {
    let output: String
    let alive: Bool
    let fontScale: Double
    let onSend: (String) -> Void
    @StateObject private var focus = TerminalFocusState()

    var body: some View {
        ZStack {
            TerminalSurfaceRepresentable(
                output: output,
                alive: alive,
                fontScale: fontScale,
                onSend: onSend,
                onFocus: { focus.focused = true },
                onBlur: { focus.focused = false }
            )
            if output.isEmpty && alive {
                Text("终端已就绪 · 点击此处后直接输入命令")
                    .font(FishFont.meta)
                    .foregroundStyle(.tertiary)
                    .allowsHitTesting(false)
            }
        }
        .background(Color(nsColor: .textBackgroundColor))
        .overlay(
            RoundedRectangle(cornerRadius: 4)
                .stroke(focus.focused ? Color.accentColor.opacity(0.5) : Color.secondary.opacity(0.18), lineWidth: 1)
        )
    }
}
