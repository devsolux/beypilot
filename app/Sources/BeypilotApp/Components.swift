import BeypilotClient
import BeypilotCore
import SwiftUI

typealias P = Theme.Palette
typealias T = Theme.Typography

/// The Drop as a brand mark.
struct DropMark: View {
    var size: CGFloat = 16
    var body: some View {
        DropShape().fill(Theme.Gradient.body(for: .idle))
            .overlay(DropShape().stroke(.white.opacity(0.9), lineWidth: 1))
            .frame(width: size, height: size)
            .leftToRight()  // the mark is never mirrored
            .accessibilityHidden(true)
    }
}

struct Keycap: View {
    let text: String
    var lit = false
    var body: some View {
        Text(text)
            .font(T.mono)
            .foregroundStyle(P.ink2)
            .padding(.horizontal, 6)
            .frame(minWidth: 20, minHeight: 20)
            .background(RoundedRectangle(cornerRadius: 5).fill(P.segment))
            .overlay(RoundedRectangle(cornerRadius: 5).stroke(lit ? P.canopy : P.hairlineStrong, lineWidth: lit ? 1.5 : 0.5))
    }
}

/// Dry-run | Background | Drive | Guide: a segmented control that can turn off
/// one segment, which the system's cannot.
struct ModeSegments: View {
    @Binding var mode: InputMode
    var driveAllowed: Bool
    @Environment(\.locale) private var locale  // drawn again in a new language
    var body: some View {
        HStack(spacing: 2) {
            ForEach(InputMode.allCases, id: \.self) { m in
                let disabled = m == .drive && !driveAllowed
                Button { mode = m } label: {
                    Text(m.title)
                        .font(.system(size: 12, weight: mode == m ? .semibold : .regular))
                        .foregroundStyle(disabled ? P.ink3 : P.ink)
                        .lineLimit(1).fixedSize()  // the longest name takes the room it needs
                        .padding(.horizontal, 6)
                        .frame(maxWidth: .infinity)
                        .frame(height: 26)
                        .background {
                            if mode == m {
                                Capsule().fill(P.segment)
                                    .shadow(color: .black.opacity(0.12), radius: 2, y: 1)
                            }
                        }
                        .contentShape(Capsule())
                }
                .buttonStyle(.plain)
                .disabled(disabled)
                .help(disabled ? L("Turn on Allow Drive mode in Settings first") : m.note.text)
                .accessibilityLabel(m.title.text)
                .accessibilityAddTraits(mode == m ? .isSelected : [])
            }
        }
        .padding(2)
        .background(Capsule().fill(P.card))
        .animation(Theme.Motion.snappy, value: mode)
    }
}

extension InputMode {
    var title: Message {
        switch self {
        case .dryRun: return Message("Dry-run")
        case .background: return Message("Background")
        case .drive: return Message("Drive")
        case .guide: return Message("Guide")
        }
    }
    var note: Message {
        switch self {
        case .dryRun: return Message("Shows what it would do. Nothing is clicked.")
        case .background: return Message("Acts in your apps while you keep working. Your pointer stays put.")
        case .drive: return Message("Uses your real mouse and keyboard. Move to take over.")
        case .guide: return Message("Explains, points and draws. You do the clicking; it never acts.")
        }
    }
}

/// 16 pt status glyph for a step or task. Its shape says the state; orange is
/// only for the one in progress.
struct StepGlyph: View {
    let status: Step.Status
    var time: Double = 0
    var body: some View {
        ZStack {
            switch status {
            case .done:
                Circle().fill(P.landed.opacity(0.16))
                Image(systemName: "checkmark").font(.system(size: 8, weight: .bold)).foregroundStyle(P.landedText)
            case .active:
                Circle().fill(P.canopySoft)
                Circle().fill(P.canopy).frame(width: 6, height: 6)
                    .opacity(Theme.Motion.reduce ? 1 : 0.5 + 0.5 * cos(time * 4))
            case .waiting:
                Circle().stroke(P.hold, lineWidth: 2).padding(2)
            case .todo:
                Circle().stroke(P.ink3, lineWidth: 1).padding(1.5)
            case .failed:
                Circle().fill(P.cutaway.opacity(0.14))
                Image(systemName: "xmark").font(.system(size: 8, weight: .bold)).foregroundStyle(P.cutawayText)
            }
        }
        .frame(width: 16, height: 16)
        .accessibilityHidden(true)
    }
}

struct SectionHeader: View {
    let text: String
    var body: some View {
        Text(text).font(T.caption).foregroundStyle(P.ink2)
            .frame(maxWidth: .infinity, alignment: .leading)
            .accessibilityAddTraits(.isHeader)
    }
}

// The system's own buttons and switches: macOS gives them its current look,
// the focus ring, and the answers to Increase Contrast and Reduce Transparency.

/// The one most likely action of a view. White on `action` passes 4.5:1.
struct PrimaryButton: PrimitiveButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        Button(configuration).buttonStyle(.borderedProminent).tint(P.action).controlSize(.large)
    }
}

struct SecondaryButton: PrimitiveButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        Button(configuration).buttonStyle(.bordered).controlSize(.regular)
    }
}

/// A quiet action in running text, in the accent tone so it reads as clickable.
struct LinkButton: ButtonStyle {
    @Environment(\.isEnabled) private var enabled
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.font(T.callout.weight(.medium)).foregroundStyle(P.accentText)
            .frame(minHeight: 20).contentShape(Rectangle())
            .opacity(enabled ? (configuration.isPressed ? 0.6 : 1) : 0.45)
    }
}

/// A row of places to go (the bottom of the command box): symbol and word,
/// with a quiet highlight under the pointer.
struct BarButton: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View { Face(configuration: configuration) }

    private struct Face: View {
        let configuration: Configuration
        @ViewState private var hovering = false
        var body: some View {
            configuration.label.font(T.callout).foregroundStyle(hovering ? P.ink : P.ink2)
                .padding(.horizontal, 8).frame(height: 28)
                .background(Capsule().fill(hovering || configuration.isPressed ? P.card : .clear))
                .contentShape(Capsule())
                .onHover { hovering = $0 }
        }
    }
}

/// The switch of one row in a grouped form: small, so rows keep one height.
struct FormSwitch: ToggleStyle {
    func makeBody(configuration: Configuration) -> some View {
        Toggle(configuration).toggleStyle(.switch).controlSize(.mini)
    }
}

struct FormHeader: View {
    let text: String
    init(_ text: String) { self.text = text }
    var body: some View { Text(text).font(T.headline).foregroundStyle(P.ink) }
}
