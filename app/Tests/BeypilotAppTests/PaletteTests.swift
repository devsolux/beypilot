import BeypilotClient
import Testing
@testable import BeypilotApp

/// Words are readable on every surface: 4.5:1 as the interface guidelines ask
/// for text up to 17 points, and 7:1 with Increase Contrast.
@Test func everyTextToneIsReadable() {
    let surfaces = [Theme.Palette.surfaceHex, Theme.Palette.surfaceSunkenHex]
    for (name, tone) in Theme.Tone.all {
        for on in surfaces {
            #expect(OB.contrast(tone.light, on.light) >= 4.5, "\(name), light")
            #expect(OB.contrast(tone.dark, on.dark) >= 4.5, "\(name), dark")
            #expect(OB.contrast(tone.lightHigh, on.light) >= 7, "\(name), light, Increase Contrast")
            #expect(OB.contrast(tone.darkHigh, on.dark) >= 7, "\(name), dark, Increase Contrast")
        }
    }
}

@Test func whiteIsReadableOnAButtonThatActs() {
    #expect(OB.contrast(0xFFFFFF, Theme.Palette.actionHex) >= 4.5)
}
