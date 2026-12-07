import AppKit

let folder = URL(fileURLWithPath: CommandLine.arguments[1])
try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
for points in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let n = points * scale
        let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: n, pixelsHigh: n, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
        let transform = AffineTransform(scale: Double(n) / 1024)
        (transform as NSAffineTransform).concat()
        NSColor(calibratedRed: 0.10, green: 0.14, blue: 0.17, alpha: 1).setFill()
        NSBezierPath(roundedRect: NSRect(x: 60, y: 60, width: 904, height: 904), xRadius: 190, yRadius: 190).fill()
        let teal = NSColor(calibratedRed: 0.30, green: 0.79, blue: 0.66, alpha: 1)
        teal.setFill()
        NSBezierPath(roundedRect: NSRect(x: 230, y: 405, width: 564, height: 350), xRadius: 40, yRadius: 40).fill()
        NSColor(calibratedWhite: 0.12, alpha: 1).setFill()
        NSBezierPath(roundedRect: NSRect(x: 254, y: 429, width: 516, height: 302), xRadius: 24, yRadius: 24).fill()
        let style = NSMutableParagraphStyle(); style.alignment = .center
        ("ZX" as NSString).draw(in: NSRect(x: 254, y: 440, width: 516, height: 240), withAttributes: [.font: NSFont.systemFont(ofSize: 205, weight: .bold), .foregroundColor: teal, .paragraphStyle: style])
        for x in [365, 512, 659] {
            teal.setFill(); NSBezierPath(ovalIn: NSRect(x: x - 25, y: 265, width: 50, height: 50)).fill()
        }
        NSGraphicsContext.restoreGraphicsState()
        let name = "icon_\(points)x\(points)" + (scale == 2 ? "@2x" : "") + ".png"
        try bitmap.representation(using: .png, properties: [:])!.write(to: folder.appendingPathComponent(name))
    }
}
