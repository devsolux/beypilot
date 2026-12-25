import AppKit
import BeypilotClient
import BeypilotCore
import SwiftUI
import Testing
@testable import BeypilotApp

/// The windows and the menu as people use them, drawn off screen with settings
/// of their own (never the real ones).
@MainActor
@Suite(.serialized) struct InterfaceTests {
    private static let suite = "com.devsolux.beypilot.interface-tests"

    private func state(fresh: Bool = true) throws -> AppState {
        KeychainStore.service = "com.devsolux.beypilot.onboarding-tests"  // never the real keys
        _ = NSApplication.shared
        let store = try #require(UserDefaults(suiteName: Self.suite))
        if fresh { store.removePersistentDomain(forName: Self.suite) }
        let state = UIText.$box.withValue(LanguageBox()) { AppState(store: store) }
        state.keyIsSaved = { _ in false }
        state.chatgptSignIn = .missing
        state.systemLanguages = { ["en-US"] }
        state.refreshLanguage()
        return state
    }

    private func settle(_ w: NSWindow) {
        for _ in 0..<6 {
            w.contentView?.layoutSubtreeIfNeeded()
            RunLoop.main.run(until: Date(timeIntervalSinceNow: 0.02))
        }
    }

    // MARK: Menu

    /// An accessory app shows no menu bar, so a missing key is only noticed when it does nothing.
    @Test func theMenuHasTheStandardKeys() throws {
        let menu = AppDelegate.mainMenu(target: nil)
        let items = menu.items.flatMap { $0.submenu?.items ?? [] }
        for (key, action) in [(",", "openSettingsWindow"), ("w", "performClose:"), ("m", "performMiniaturize:"),
                              ("q", "terminate:"), ("v", "paste:")] {
            let item = try #require(items.first { $0.keyEquivalent == key }, "Command-\(key) does nothing")
            #expect(item.action.map(NSStringFromSelector) == action)
            #expect(item.keyEquivalentModifierMask == .command)
        }
    }

    // MARK: Onboarding

    /// The page draws under the title bar; the window added the bar's height again as an empty strip.
    @Test func theOnboardingWindowIsAsTallAsItsPage() throws {
        let state = try state()
        state.agentAccounts = [.codex: .missing, .claude: .missing, .antigravity: .missing]  // no CLI runs in tests
        UIText.$box.withValue(state.words) {
            let w = AppWindows.make("onboarding", state: state)
            defer { w.orderOut(nil) }
            settle(w)
            // The window takes this size once the app runs.
            #expect(w.contentViewController?.view.fittingSize == OnboardingView.size)
        }
    }
}
