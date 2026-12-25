import AppKit
import BeypilotCore
import SwiftUI

/// Beypilot design tokens. Every colour, font,
/// radius, spring and timing used by the overlay and the app comes from here.
public enum Theme {
    /// Light/dark colour from two hex values (alpha optional).
    static func dynamic(_ light: UInt32, _ dark: UInt32, la: CGFloat = 1, da: CGFloat = 1) -> Color {
        Color(nsColor: NSColor(name: nil) { app in
            let isDark = app.bestMatch(from: [.darkAqua, .vibrantDark, .accessibilityHighContrastDarkAqua]) != nil
            return isDark ? NSColor(hex: dark, alpha: da) : NSColor(hex: light, alpha: la)
        })
    }

    /// The colour of one kind of text: light, dark, and both again for
    /// Increase Contrast. Hex values, so a test can measure what is drawn.
    public struct TextTone: Sendable {
        public let light, dark, lightHigh, darkHigh: UInt32
        var color: Color {
            Color(nsColor: NSColor(name: nil) { app in
                switch app.bestMatch(from: [.aqua, .darkAqua, .vibrantDark, .accessibilityHighContrastAqua, .accessibilityHighContrastDarkAqua]) {
                case .darkAqua?, .vibrantDark?: return NSColor(hex: dark)
                case .accessibilityHighContrastAqua?: return NSColor(hex: lightHigh)
                case .accessibilityHighContrastDarkAqua?: return NSColor(hex: darkHigh)
                default: return NSColor(hex: light)
                }
            })
        }
    }

    /// Every tone text is drawn in: at least 4.5:1 on `surface` and
    /// `surfaceSunken`, 7:1 with Increase Contrast (PaletteTests). The bright
    /// colours of the palette are for shapes and dots, never for words.
    public enum Tone {
        public static let ink = TextTone(light: 0x15171C, dark: 0xF3F4F7, lightHigh: 0x000000, darkHigh: 0xFFFFFF)
        public static let ink2 = TextTone(light: 0x5A606C, dark: 0xA4A9B5, lightHigh: 0x3A3E47, darkHigh: 0xD0D4DC)
        public static let ink3 = TextTone(light: 0x646A76, dark: 0x969CA9, lightHigh: 0x444954, darkHigh: 0xC4C8D2)
        /// Words that can be clicked.
        public static let accent = TextTone(light: 0xB33A10, dark: 0xFF9A78, lightHigh: 0x842707, darkHigh: 0xFFB79E)
        public static let hold = TextTone(light: 0x8A5A00, dark: 0xFFBB2E, lightHigh: 0x5F3E00, darkHigh: 0xFFCF6B)
        public static let cutaway = TextTone(light: 0xC4224A, dark: 0xFF7A95, lightHigh: 0x8E1233, darkHigh: 0xFFA9BA)
        public static let landed = TextTone(light: 0x137A50, dark: 0x4FD39A, lightHigh: 0x0B5436, darkHigh: 0x7FE3B8)
        public static let all: [(name: String, tone: TextTone)] = [
            ("ink", ink), ("ink2", ink2), ("ink3", ink3), ("accent", accent), ("hold", hold), ("cutaway", cutaway), ("landed", landed),
        ]
    }

    public enum Palette {
        /// What text sits on, light and dark.
        public static let surfaceHex: (light: UInt32, dark: UInt32) = (0xFFFFFF, 0x1D1F26)
        public static let surfaceSunkenHex: (light: UInt32, dark: UInt32) = (0xF2F3F5, 0x15171C)
        /// Behind white text and symbols: buttons that act.
        public static let actionHex: UInt32 = 0xC93C12
        public static let action = Color(nsColor: NSColor(hex: actionHex))
        public static let accentText = Tone.accent.color
        public static let holdText = Tone.hold.color
        public static let cutawayText = Tone.cutaway.color
        public static let landedText = Tone.landed.color
        public static let canopy = dynamic(0xFF6233, 0xFF7246)
        public static let canopyHi = dynamic(0xFF8F61, 0xFF9C73)
        public static let canopyDeep = dynamic(0xE34A1C, 0xF0582B)
        public static let canopySoft = dynamic(0xFF6233, 0xFF7246, la: 0.12, da: 0.16)
        public static let sky = dynamic(0x5E9BFF, 0x7EAFFF)
        public static let hold = dynamic(0xF2A600, 0xFFBB2E)
        public static let holdDeep = dynamic(0xD48A00, 0xE8A010)
        public static let cutaway = dynamic(0xE3365A, 0xFF5577)
        public static let landed = dynamic(0x1FA971, 0x38C98B)
        public static let ink = Tone.ink.color
        public static let ink2 = Tone.ink2.color
        public static let ink3 = Tone.ink3.color
        public static let hairline = dynamic(0x15171C, 0xFFFFFF, la: 0.10, da: 0.09)
        public static let hairlineStrong = dynamic(0x15171C, 0xFFFFFF, la: 0.16, da: 0.16)
        public static let surface = dynamic(surfaceHex.light, surfaceHex.dark)
        public static let surfaceSunken = dynamic(surfaceSunkenHex.light, surfaceSunkenHex.dark)
        /// A card or a field on a window or on the popover's glass: a tint, so what is behind keeps showing.
        public static let card = dynamic(0x15171C, 0xFFFFFF, la: 0.045, da: 0.06)
        /// Behind a white symbol in the pane list.
        public static let tile = dynamic(0x5A606C, 0x5F6572)
        /// The raised part of a control: the chosen segment, a keycap.
        public static let segment = dynamic(0xFFFFFF, 0xFFFFFF, la: 1, da: 0.16)
        public static let materialTint = dynamic(0xFFFFFF, 0x1E2028, la: 0.72, da: 0.78)
        public static let stratos = Color(nsColor: NSColor(hex: 0x0E1222))
    }

    public enum Gradient {
        public static func colors(for s: BuddyState) -> [Color] {
            switch s {
            case .waiting, .paused: return [Palette.hold.opacity(0.85), Palette.hold, Palette.holdDeep]
            case .error: return [Palette.cutaway.opacity(0.85), Palette.cutaway, Palette.cutaway]
            default: return [Palette.canopyHi, Palette.canopy, Palette.canopyDeep]
            }
        }
        public static func body(for s: BuddyState) -> LinearGradient {
            LinearGradient(colors: colors(for: s), startPoint: .topLeading, endPoint: .bottomTrailing)
        }
        /// Altitude: high (cool) to horizon (warm), for onboarding art.
        public static let altitude = LinearGradient(
            colors: [Color(nsColor: NSColor(hex: 0x8DB3EC)), Color(nsColor: NSColor(hex: 0xC9D3EA)), Color(nsColor: NSColor(hex: 0xF6C9A8)), Color(nsColor: NSColor(hex: 0xF4A27C))],
            startPoint: .top, endPoint: .bottom)
    }

    public enum Typography {
        public static let display = Font.system(size: 26, weight: .semibold)
        public static let title = Font.system(size: 15, weight: .semibold)
        public static let headline = Font.system(size: 13, weight: .semibold)
        public static let body = Font.system(size: 13)
        public static let bubble = Font.system(size: 13.5, weight: .medium)
        public static let label = Font.system(size: 12, weight: .semibold)
        public static let callout = Font.system(size: 12)
        public static let caption = Font.system(size: 11, weight: .medium)
        public static let mono = Font.system(size: 11, design: .monospaced)
        public static let monoStrong = Font.system(size: 11, weight: .semibold, design: .monospaced)
    }

    public enum Radius {
        public static let bubble: CGFloat = 14, popover: CGFloat = 14, window: CGFloat = 12, card: CGFloat = 10, group: CGFloat = 12
        public static let field: CGFloat = 12, button: CGFloat = 7, segment: CGFloat = 7, keycap: CGFloat = 8
    }

    public enum Space {
        public static let s4: CGFloat = 4, s6: CGFloat = 6, s8: CGFloat = 8, s12: CGFloat = 12
        public static let s16: CGFloat = 16, s20: CGFloat = 20, s24: CGFloat = 24, s32: CGFloat = 32
        public static let popoverPadding: CGFloat = 14
    }

    public enum Motion {
        public static var reduce: Bool { NSWorkspace.shared.accessibilityDisplayShouldReduceMotion }
        static func spring(_ r: Double, _ d: Double) -> Animation {
            reduce ? .easeOut(duration: 0.2) : .spring(response: r, dampingFraction: d)
        }
        public static var snappy: Animation { spring(0.28, 0.82) }
        public static var buddy: Animation { spring(0.42, 0.72) }
        public static var soft: Animation { spring(0.55, 0.90) }
        public static var pop: Animation { spring(0.32, 0.60) }
    }

    public enum Duration {
        public static let micro = 0.12, fast = 0.18, base = 0.24, slow = 0.40
    }

    public enum Buddy {
        public static let size: CGFloat = 28
        public static let tip = CGPoint(x: 3, y: 3)
        public static let tipToCenter = CGSize(width: 13, height: 13)
        public static let restOffset = CGSize(width: 24, height: 20)
        public static let breathPeriod: Double = 3.6
        public static func flightDuration(_ d: CGFloat) -> Double { min(max(Double(d) / 900, 0.55), 1.2) / speed.factor }

        /// How fast the companion glides to a target (Settings > Drawings).
        public enum Speed: String, CaseIterable, Sendable {
            case slow, normal, fast
            public var factor: Double { self == .slow ? 0.65 : self == .fast ? 1.6 : 1 }
        }
        nonisolated(unsafe) public static var speed: Speed = .normal
        public static func arcLift(_ d: CGFloat) -> CGFloat { min(d * 0.22, 110) }
        public static let trailSamples = 12
        public static let trailStep: Double = 0.022
        public static let maxTilt: Double = 40
        public static let pillGap: CGFloat = 22
    }

    public enum Accessibility {
        public static var increaseContrast: Bool { NSWorkspace.shared.accessibilityDisplayShouldIncreaseContrast }
        public static var reduceTransparency: Bool { NSWorkspace.shared.accessibilityDisplayShouldReduceTransparency }
    }
}

/// What the Drop shows. One mapping from protocol labels, in one place.
public enum BuddyState: String, CaseIterable, Sendable {
    case idle, listening, thinking, working, waiting, paused, error, done

    /// From the brain's label, which is English on the wire in every language.
    public init(label: String) {
        switch label {
        case "Listening": self = .listening
        case "Thinking": self = .thinking
        case "Working": self = .working
        case "Paused": self = .paused
        case "Waiting for you": self = .waiting
        default: self = .idle
        }
    }

    public var word: Message {
        switch self {
        case .idle: return Message(verbatim: "")
        case .listening: return Message("Listening")
        case .thinking: return Message("Thinking")
        case .working: return Message("Working")
        case .waiting: return Message("Waiting for you")
        case .paused: return Message("Paused")
        case .error: return Message("Error")
        case .done: return Message("Done")
        }
    }

    public var dot: Color {
        switch self {
        case .waiting, .paused: return Theme.Palette.hold
        case .error: return Theme.Palette.cutaway
        case .done: return Theme.Palette.landed
        default: return Theme.Palette.canopy
        }
    }
}

extension NSColor {
    convenience init(hex: UInt32, alpha: CGFloat = 1) {
        self.init(srgbRed: CGFloat((hex >> 16) & 0xFF) / 255, green: CGFloat((hex >> 8) & 0xFF) / 255,
                  blue: CGFloat(hex & 0xFF) / 255, alpha: alpha)
    }
}

/// Material that honours Reduce Transparency and Increase Contrast.
public struct FloatingSurface<S: Shape>: ViewModifier {
    let shape: S
    let material: Material
    public func body(content: Content) -> some View {
        let solid = Theme.Accessibility.reduceTransparency || Theme.Accessibility.increaseContrast
            || ProcessInfo.processInfo.environment["BEYPILOT_SOLID"] == "1"
        content
            .background {
                if solid {
                    shape.fill(Theme.Palette.surface)
                } else {
                    shape.fill(material).overlay(shape.fill(Theme.Palette.materialTint))
                }
            }
            .overlay(shape.stroke(Theme.Accessibility.increaseContrast ? Theme.Palette.ink.opacity(0.35) : Theme.Palette.hairline,
                                  lineWidth: Theme.Accessibility.increaseContrast ? 1 : 0.5))
            .shadow(color: .black.opacity(0.16), radius: 9, y: 6)
            .shadow(color: .black.opacity(0.10), radius: 1, y: 1)
    }
}

extension View {
    public func floatingSurface<S: Shape>(_ shape: S, material: Material = .ultraThinMaterial) -> some View {
        modifier(FloatingSurface(shape: shape, material: material))
    }
}
