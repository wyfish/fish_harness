import AppKit
import Foundation

// Generates an .iconset directory with PNG renditions of the Fish Harness icon.
// Usage: make_icon <output.iconset>

let specs: [(pixels: Int, name: String)] = [
    (16, "icon_16x16.png"),
    (32, "icon_16x16@2x.png"),
    (32, "icon_32x32.png"),
    (64, "icon_32x32@2x.png"),
    (128, "icon_128x128.png"),
    (256, "icon_128x128@2x.png"),
    (256, "icon_256x256.png"),
    (512, "icon_256x256@2x.png"),
    (512, "icon_512x512.png"),
    (1024, "icon_512x512@2x.png"),
]

func renderIcon(pixels: Int, to url: URL) throws {
    guard let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels,
        bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
        colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0
    ) else { throw NSError(domain: "icon", code: 1) }
    rep.size = NSSize(width: pixels, height: pixels)
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let bounds = NSRect(x: 0, y: 0, width: pixels, height: pixels)
    let inset = CGFloat(pixels) * 0.06
    let rect = bounds.insetBy(dx: inset, dy: inset)
    let radius = CGFloat(pixels) * 0.22
    let path = NSBezierPath(roundedRect: rect, xRadius: radius, yRadius: radius)
    let gradient = NSGradient(colors: [
        NSColor(calibratedRed: 0.05, green: 0.35, blue: 0.62, alpha: 1.0),
        NSColor(calibratedRed: 0.10, green: 0.66, blue: 0.70, alpha: 1.0),
    ])
    gradient?.draw(in: path, angle: 55)

    // stylised fish body
    let body = NSBezierPath()
    let w = rect.width, h = rect.height
    let cx = rect.midX, cy = rect.midY
    body.move(to: NSPoint(x: cx - w * 0.30, y: cy))
    body.curve(to: NSPoint(x: cx + w * 0.12, y: cy + h * 0.22),
               controlPoint1: NSPoint(x: cx - w * 0.18, y: cy + h * 0.24),
               controlPoint2: NSPoint(x: cx - w * 0.02, y: cy + h * 0.24))
    body.curve(to: NSPoint(x: cx + w * 0.36, y: cy),
               controlPoint1: NSPoint(x: cx + w * 0.24, y: cy + h * 0.16),
               controlPoint2: NSPoint(x: cx + w * 0.34, y: cy + h * 0.05))
    body.curve(to: NSPoint(x: cx + w * 0.12, y: cy - h * 0.22),
               controlPoint1: NSPoint(x: cx + w * 0.34, y: cy - h * 0.05),
               controlPoint2: NSPoint(x: cx + w * 0.24, y: cy - h * 0.16))
    body.curve(to: NSPoint(x: cx - w * 0.30, y: cy),
               controlPoint1: NSPoint(x: cx - w * 0.02, y: cy - h * 0.24),
               controlPoint2: NSPoint(x: cx - w * 0.18, y: cy - h * 0.24))
    body.close()
    NSColor.white.withAlphaComponent(0.95).setFill()
    body.fill()

    // tail
    let tail = NSBezierPath()
    tail.move(to: NSPoint(x: cx - w * 0.26, y: cy))
    tail.line(to: NSPoint(x: cx - w * 0.44, y: cy + h * 0.16))
    tail.line(to: NSPoint(x: cx - w * 0.40, y: cy))
    tail.line(to: NSPoint(x: cx - w * 0.44, y: cy - h * 0.16))
    tail.close()
    NSColor.white.withAlphaComponent(0.95).setFill()
    tail.fill()

    // eye
    let eyeSize = max(2.0, w * 0.055)
    let eye = NSBezierPath(ovalIn: NSRect(x: cx + w * 0.12, y: cy + h * 0.03,
                                          width: eyeSize, height: eyeSize))
    NSColor(calibratedRed: 0.04, green: 0.24, blue: 0.42, alpha: 1.0).setFill()
    eye.fill()

    NSGraphicsContext.restoreGraphicsState()

    guard let png = rep.representation(using: .png, properties: [:]) else {
        throw NSError(domain: "icon", code: 2)
    }
    try png.write(to: url)
}

let args = CommandLine.arguments
guard args.count == 2 else {
    FileHandle.standardError.write(Data("usage: make_icon <output.iconset>\n".utf8))
    exit(2)
}
let outDir = URL(fileURLWithPath: args[1], isDirectory: true)
try FileManager.default.createDirectory(at: outDir, withIntermediateDirectories: true)
for spec in specs {
    try renderIcon(pixels: spec.pixels, to: outDir.appendingPathComponent(spec.name))
}
print("wrote \(specs.count) icon renditions to \(outDir.path)")
