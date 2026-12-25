import AppKit
import BeypilotClient
import BeypilotCore
import SwiftUI

// How the app's views draw `Message` and follow a language change.
//
// A view that calls `L(...)` is drawn again when the language changes because
// it watches `AppState`, or reads `\.locale` from the environment (small
// views without the state declare it for that reason alone). Nothing is
// rebuilt, so text being typed, the selection and the scroll position stay
// (one exception: `rebuiltForDirection`).

extension Text {
    init(_ message: Message) { self.init(verbatim: message.text) }
}

extension View {
    /// The language, formats and reading direction of the app, for the root
    /// of every window, popover and panel.
    func shownInAppLanguage(_ state: AppState) -> some View { modifier(AppLanguage(state: state)) }

    /// A field or text that reads left to right in every language: an
    /// address, a key, a model id, a command.
    func leftToRight() -> some View { environment(\.layoutDirection, .leftToRight) }
}

extension NavigationSplitView {
    /// macOS does not move the columns when the reading direction changes on
    /// screen, and its next layout pass ends the app (seen on macOS 27). A
    /// language that reads the other way therefore gets a new split view. The
    /// open pane and what someone is typing belong in the view around it,
    /// where they stay.
    func rebuiltForDirection(of language: UILanguage) -> some View { id(language.isRightToLeft) }
}

/// The options of a segmented control in the order to pass them, so that the
/// first one is where a line starts. macOS lays that one control out in the
/// direction the app was launched in, whatever the window's direction is.
func segments<T>(_ options: [T], in language: UILanguage) -> [T] {
    let launched = NSApplication.shared.userInterfaceLayoutDirection == .rightToLeft
    return language.isRightToLeft == launched ? options : options.reversed()
}

struct AppLanguage: ViewModifier {
    @ObservedObject var state: AppState
    func body(content: Content) -> some View {
        content
            .environment(\.layoutDirection, state.language.isRightToLeft ? .rightToLeft : .leftToRight)
            .environment(\.locale, state.words.now.locale)
    }
}

/// "0.4 s", "12 s", "3 min", "2 h" with the units and digits of the language shown.
func formatDuration(_ s: Double) -> String {
    if s < 10 { return formatSeconds(s, places: 1) }
    if s < 60 { return formatSeconds(s, places: 0) }
    if s < 3600 { return L("{n} min", ["n": .decimal(s / 60, places: 0)]) }
    return L("{n} h", ["n": .decimal(s / 3600, places: 0)])
}

func formatSeconds(_ s: Double, places: Int) -> String { L("{n} s", ["n": .decimal(s, places: places)]) }

func formatPercent(_ share: Double) -> String {
    share.formatted(.percent.precision(.fractionLength(0)).locale(UIText.locale))
}

/// A list row's day, short: "24 Dec".
func formatDay(_ d: Date) -> String {
    d.formatted(Date.FormatStyle(locale: UIText.locale).day().month(.abbreviated))
}

func formatTime(_ d: Date) -> String {
    d.formatted(Date.FormatStyle(date: .omitted, time: .shortened, locale: UIText.locale))
}
