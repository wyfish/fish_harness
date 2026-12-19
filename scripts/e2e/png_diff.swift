import Foundation
import AppKit

// Compare two PNGs pixel-by-pixel and print JSON stats.
// usage: swift png_diff.swift baseline.png current.png [maxChangedRatio]
func loadPixels(_ path: String) -> (Int, Int, [UInt8])? {
    guard let image = NSImage(contentsOfFile: path),
          let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else { return nil }
    let w = cg.width, h = cg.height
    var data = [UInt8](repeating: 0, count: w * h * 4)
    let cs = CGColorSpaceCreateDeviceRGB()
    guard let ctx = CGContext(data: &data, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                              space: cs, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return nil }
    ctx.draw(cg, in: CGRect(x: 0, y: 0, width: w, height: h))
    return (w, h, data)
}

let args = CommandLine.arguments
guard args.count >= 3 else { print("{\"error\":\"usage\"}"); exit(2) }
let maxRatio = args.count >= 4 ? (Double(args[3]) ?? 0.05) : 0.05
guard let a = loadPixels(args[1]), let b = loadPixels(args[2]) else {
    print("{\"error\":\"load_failed\"}"); exit(2)
}
if a.0 != b.0 || a.1 != b.1 {
    print("{\"error\":\"size_mismatch\",\"a\":[\(a.0),\(a.1)],\"b\":[\(b.0),\(b.1)]}")
    exit(1)
}
var changed = 0
var totalDiff = 0.0
let count = a.0 * a.1
for i in 0..<count {
    let off = i * 4
    let dr = abs(Int(a.2[off]) - Int(b.2[off]))
    let dg = abs(Int(a.2[off + 1]) - Int(b.2[off + 1]))
    let db = abs(Int(a.2[off + 2]) - Int(b.2[off + 2]))
    totalDiff += Double(dr + dg + db) / (3.0 * 255.0)
    if max(dr, dg, db) > 24 { changed += 1 }
}
let ratio = Double(changed) / Double(max(1, count))
let mean = totalDiff / Double(max(1, count))
let ok = ratio <= maxRatio
let out: [String: Any] = ["ok": ok, "width": a.0, "height": a.1, "changed_ratio": ratio,
                          "mean_diff": mean, "max_ratio": maxRatio]
if let data = try? JSONSerialization.data(withJSONObject: out, options: [.sortedKeys]),
   let text = String(data: data, encoding: .utf8) {
    print(text)
}
exit(ok ? 0 : 1)
