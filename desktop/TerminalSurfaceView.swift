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
    private var markedText = ""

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
        let modifiers = event.modifierFlags.intersection([.control, .option, .shift])
        let specialCodes: Set<UInt16> = [36, 76, 51, 117, 48, 53, 123, 124, 125, 126,
                                         115, 119, 116, 121, 122, 120, 99, 118,
                                         96, 97, 98, 100, 101, 109, 103, 111]
        if specialCodes.contains(event.keyCode) || modifiers.contains(.control) || modifiers.contains(.option) {
            if let sequence = TerminalKeyEncoder.sequence(for: event) {
                markedText = ""
                keyHandler?(sequence)
                return
            }
        }
        interpretKeyEvents([event])
    }

    override func insertText(_ string: Any, replacementRange: NSRange) {
        markedText = ""
        if let text = string as? String, !text.isEmpty {
            keyHandler?(text)
        }
    }

    override func setMarkedText(_ string: Any, selectedRange: NSRange, replacementRange: NSRange) {
        markedText = (string as? String) ?? ""
    }

    override func unmarkText() {
        markedText = ""
    }

    override func hasMarkedText() -> Bool {
        !markedText.isEmpty
    }

    override func markedRange() -> NSRange {
        markedText.isEmpty ? NSRange(location: NSNotFound, length: 0)
            : NSRange(location: 0, length: markedText.utf16.count)
    }

    override func selectedRange() -> NSRange {
        NSRange(location: markedText.utf16.count, length: 0)
    }

    override func firstRect(forCharacterRange range: NSRange, actualRange: NSRangePointer?) -> NSRect {
        let local = NSRect(x: 8, y: 8, width: 1, height: 18)
        if let window = self.window {
            return window.convertToScreen(convert(local, to: nil))
        }
        return local
    }

    override func characterIndex(for point: NSPoint) -> Int {
        0
    }

    override func doCommand(by selector: Selector) {
        if selector == #selector(NSResponder.cancelOperation(_:)) {
            unmarkText()
            return
        }
        super.doCommand(by: selector)
    }

    override func paste(_ sender: Any?) {
        guard let text = NSPasteboard.general.string(forType: .string), !text.isEmpty else { return }
        let normalized = text
            .replacingOccurrences(of: "\r\n", with: "\r")
            .replacingOccurrences(of: "\n", with: "\r")
        keyHandler?(normalized)
    }
}

struct AnsiTextStyle {
    var foreground: NSColor?
    var background: NSColor?
    var bold = false
    var italic = false
    var underline = false
    var dim = false
}

enum AnsiTextRenderer {
    static func ansiColor(_ index: Int) -> NSColor {
        let table: [(CGFloat, CGFloat, CGFloat)] = [
            (0.10, 0.10, 0.10), (0.80, 0.20, 0.20), (0.20, 0.70, 0.25), (0.80, 0.70, 0.15),
            (0.25, 0.40, 0.85), (0.70, 0.25, 0.75), (0.20, 0.70, 0.75), (0.80, 0.80, 0.80),
            (0.45, 0.45, 0.45), (0.95, 0.35, 0.35), (0.35, 0.85, 0.40), (0.95, 0.85, 0.35),
            (0.45, 0.60, 0.98), (0.90, 0.45, 0.95), (0.35, 0.85, 0.90), (0.95, 0.95, 0.95),
        ]
        let c = table[max(0, min(15, index))]
        return NSColor(calibratedRed: c.0, green: c.1, blue: c.2, alpha: 1)
    }

    static func color256(_ value: Int) -> NSColor {
        if value < 16 { return ansiColor(value) }
        if value < 232 {
            let n = value - 16
            let r = n / 36, g = (n / 6) % 6, b = n % 6
            let levels: [CGFloat] = [0, 0.37, 0.55, 0.72, 0.87, 1.0]
            return NSColor(calibratedRed: levels[r], green: levels[g], blue: levels[b], alpha: 1)
        }
        let gray = CGFloat(max(0, min(23, value - 232))) / 23.0
        return NSColor(calibratedWhite: gray, alpha: 1)
    }

    static func parseSGR(_ params: String, state: inout AnsiTextStyle) {
        let parts = params.split(separator: ";", omittingEmptySubsequences: false).map { Int($0) ?? 0 }
        let codes = parts.isEmpty ? [0] : parts
        var i = 0
        while i < codes.count {
            let code = codes[i]
            switch code {
            case 0: state = AnsiTextStyle()
            case 1: state.bold = true
            case 2: state.dim = true
            case 3: state.italic = true
            case 4: state.underline = true
            case 22: state.bold = false; state.dim = false
            case 23: state.italic = false
            case 24: state.underline = false
            case 30...37: state.foreground = ansiColor(code - 30)
            case 39: state.foreground = nil
            case 40...47: state.background = ansiColor(code - 40)
            case 49: state.background = nil
            case 90...97: state.foreground = ansiColor(code - 90 + 8)
            case 100...107: state.background = ansiColor(code - 100 + 8)
            case 38, 48:
                let isForeground = code == 38
                if i + 1 < codes.count {
                    if codes[i + 1] == 5, i + 2 < codes.count {
                        let c = color256(codes[i + 2])
                        if isForeground { state.foreground = c } else { state.background = c }
                        i += 2
                    } else if codes[i + 1] == 2, i + 4 < codes.count {
                        let c = NSColor(calibratedRed: CGFloat(codes[i + 2]) / 255.0,
                                        green: CGFloat(codes[i + 3]) / 255.0,
                                        blue: CGFloat(codes[i + 4]) / 255.0, alpha: 1)
                        if isForeground { state.foreground = c } else { state.background = c }
                        i += 4
                    }
                }
            default: break
            }
            i += 1
        }
    }

    static func attributed(_ text: String, font: NSFont, defaultColor: NSColor) -> NSAttributedString {
        let result = NSMutableAttributedString()
        var state = AnsiTextStyle()
        var buffer = ""
        let chars = Array(text)
        var index = 0

        func flush() {
            guard !buffer.isEmpty else { return }
            var attrs: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: defaultColor]
            if state.bold || state.italic {
                var traits: NSFontTraitMask = []
                if state.bold { traits.insert(.boldFontMask) }
                if state.italic { traits.insert(.italicFontMask) }
                attrs[.font] = NSFontManager.shared.convert(font, toHaveTrait: traits)
            }
            if let fg = state.foreground {
                attrs[.foregroundColor] = state.dim ? fg.withAlphaComponent(0.65) : fg
            }
            if let bg = state.background { attrs[.backgroundColor] = bg }
            if state.underline { attrs[.underlineStyle] = NSUnderlineStyle.single.rawValue }
            result.append(NSAttributedString(string: buffer, attributes: attrs))
            buffer = ""
        }

        while index < chars.count {
            let ch = chars[index]
            if ch == "\u{1b}", index + 1 < chars.count, chars[index + 1] == "[" {
                var j = index + 2
                var params = ""
                while j < chars.count, !(chars[j] >= "@" && chars[j] <= "~") {
                    params.append(chars[j])
                    j += 1
                }
                if j < chars.count, chars[j] == "m" {
                    flush()
                    var next = state
                    parseSGR(params, state: &next)
                    state = next
                }
                index = min(chars.count, j + 1)
                continue
            }
            if ch == "\u{1b}" {
                index += 2
                continue
            }
            buffer.append(ch)
            index += 1
        }
        flush()
        return result
    }
}

struct TerminalSurfaceRepresentable: NSViewRepresentable {
    let output: String
    let styled: String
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
        if output.isEmpty && styled.isEmpty && !alive {
            rendered = "终端已退出"
        } else {
            rendered = styled.isEmpty ? output : styled
        }
        if context.coordinator.lastOutput != rendered {
            let clip = scrollView.contentView.bounds
            let documentHeight = textView.frame.height
            let atBottom = clip.maxY >= documentHeight - 28 || documentHeight <= clip.height + 28
            context.coordinator.lastOutput = rendered
            let mono = NSFont.monospacedSystemFont(ofSize: size, weight: .regular)
            let attributed = AnsiTextRenderer.attributed(rendered, font: mono, defaultColor: .textColor)
            textView.textStorage?.setAttributedString(attributed)
            textView.font = mono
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
    let styled: String
    let alive: Bool
    let fontScale: Double
    let onSend: (String) -> Void
    @StateObject private var focus = TerminalFocusState()

    var body: some View {
        ZStack {
            TerminalSurfaceRepresentable(
                output: output,
                styled: styled,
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
