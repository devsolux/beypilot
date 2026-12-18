import AppKit
import Testing
@testable import BeypilotApp

/// The menu-bar icon is the app icon: StatusIconArt (scripts/make_icons.py)
/// has its light and dark art, and StatusIcon draws the one that matches the
/// menu bar it is drawn in.

/// The icon drawn in one appearance, at 2x, as RGBA bytes.
private func pixels(_ image: NSImage, dark: Bool) -> [UInt8] {
    let px = Int(StatusIcon.size.width) * 2
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8,
                               samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                               bytesPerRow: px * 4, bitsPerPixel: 32)!
    rep.size = StatusIcon.size
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    NSAppearance(named: dark ? .darkAqua : .aqua)!.performAsCurrentDrawingAppearance {
        image.draw(in: NSRect(origin: .zero, size: StatusIcon.size))
    }
    NSGraphicsContext.restoreGraphicsState()
    return Array(UnsafeBufferPointer(start: rep.bitmapData!, count: px * px * 4))
}

@Test(arguments: [false, true])
func artHasOneAndTwoTimesBitmaps(dark: Bool) {
    let art = StatusIcon.art(dark: dark)
    let widths = art.representations.map(\.pixelsWide).sorted()
    #expect(widths == [18, 36])
    #expect(art.representations.allSatisfy { $0.size == StatusIcon.size })
}

@Test func theIconFollowsTheMenuBarAppearance() {
    let icon = StatusIcon.image(running: false)
    let light = pixels(icon, dark: false)
    let dark = pixels(icon, dark: true)
    #expect(light != dark)
    #expect(light == pixels(StatusIcon.art(dark: false), dark: false))
    #expect(dark == pixels(StatusIcon.art(dark: true), dark: true))
}

@Test(arguments: [false, true])
func aTaskAddsTheDot(dark: Bool) {
    #expect(pixels(StatusIcon.image(running: true), dark: dark) != pixels(StatusIcon.image(running: false), dark: dark))
}

@Test func appearancesAreReadAsLightOrDark() {
    #expect(!StatusIcon.isDark(NSAppearance(named: .aqua)!))
    #expect(StatusIcon.isDark(NSAppearance(named: .darkAqua)!))
    #expect(StatusIcon.isDark(NSAppearance(named: .vibrantDark)!))
}
