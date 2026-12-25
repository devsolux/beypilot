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

    private func scrollViews(in view: NSView?) -> [NSScrollView] {
        guard let view else { return [] }
        return ((view as? NSScrollView).map { [$0] } ?? []) + view.subviews.flatMap { scrollViews(in: $0) }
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

    // MARK: Settings

    @Test func settingsNamesItsPaneAndOpensWhereItWasLeft() throws {
        let first = try state()
        #expect(first.settingsPane == .general)
        UIText.$box.withValue(first.words) {
            let w = AppWindows.make("settings", state: first)
            defer { w.orderOut(nil) }
            #expect(w.title == "General" && w.titleVisibility == .visible)
            #expect(!w.styleMask.contains(.miniaturizable) && !w.styleMask.contains(.resizable))
            settle(w)
            first.settingsPane = .safety
            settle(w)
            #expect(w.title == "Safety")
            first.setLanguage(.fixed(.de))
            settle(w)
            #expect(w.title == "Sicherheit")
        }
        let again = try state(fresh: false)
        #expect(again.settingsPane == .safety)
    }

    /// "… in Settings > Models > Connection": the pane exists, under that name, in every language.
    @Test func everyTextThatPointsAtSettingsNamesAPane() {
        func paneNamed(_ text: String, after settings: String, in language: UILanguage) -> Bool {
            let panes = SettingsView.Pane.allCases.map { Catalog.shared.entry($0.title.english)?.forms(in: language)?.other ?? "" }
            return text.components(separatedBy: settings + " > ").dropFirst().allSatisfy { rest in
                panes.contains { !$0.isEmpty && rest.hasPrefix($0) }
            }
        }
        var found = 0
        // A translation may leave the place out; one that names it must name it right.
        for entry in Catalog.all where entry.en.contains("Settings > ") && !entry.en.contains("System Settings > ") {
            found += 1
            for language in UILanguage.allCases {
                let name = Catalog.shared.entry("Settings")?.forms(in: language)?.other ?? ""
                for text in entry.forms(in: language)?.all ?? [] {
                    #expect(paneNamed(text, after: name, in: language), "\(language): \(text)")
                }
            }
        }
        #expect(found > 5, "the search found the texts")
    }

    // MARK: History

    /// Rows were wider than the window and cut off at both edges.
    @Test func historyFitsItsSmallestWindowInEveryLanguage() throws {
        let state = try state()
        var task = TaskRecord(id: "1", run: "s/1", title: "Search for a name in the directory", state: "done", started: Date(), mode: "background")
        task.steps = (1...3).map { n in
            var s = Step(id: String(n), line: "click 712 116", text: "Clicked the search field of the directory", status: .done)
            (s.see, s.send, s.think, s.act, s.app, s.check, s.waitedMs) = (120, 40, 900, 3400, 200, 90, 3000)
            return s
        }
        state.tasks = [task]
        UIText.$box.withValue(state.words) {
            let w = AppWindows.make("history", state: state)
            defer { w.orderOut(nil) }
            #expect(w.styleMask.contains(.resizable))
            for language in UILanguage.allCases {
                state.setLanguage(.fixed(language))
                w.setContentSize(HistoryView.minimum)
                settle(w)
                let scrolls = scrollViews(in: w.contentView)
                #expect(scrolls.count >= 2, "\(language): the list and the task")
                for s in scrolls {
                    #expect((s.documentView?.frame.width ?? 0) <= s.contentSize.width + 0.5, "\(language): cut off")
                    let frame = s.convert(s.bounds, to: nil)
                    #expect(frame.minX >= -0.5 && frame.maxX <= HistoryView.minimum.width + 0.5, "\(language): outside the window")
                }
            }
        }
    }

    // MARK: Command box

    /// Stop scrolled away with a long task. It sits in the header now, which never scrolls.
    @Test func stopStaysInSightDuringALongTask() throws {
        let state = try state()
        // SwiftUI describes its controls only while an assistive app is on.
        let enhanced = NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface")
        NSApplication.shared.accessibilitySetValue(true as NSNumber, forAttribute: enhanced)
        defer { NSApplication.shared.accessibilitySetValue(false as NSNumber, forAttribute: enhanced) }
        state.status = .connected
        var task = TaskRecord(id: "1", run: "s/1", title: "Test", state: "active", started: Date(), mode: "background")
        task.steps = (1...60).map { Step(id: String($0), line: "test", text: "Step \($0)", status: .done) }
        state.tasks = [task]
        try UIText.$box.withValue(state.words) {
            let host = PopoverView(state: state, maximumHeight: 600).makeController()
            let w = NSWindow(contentViewController: host)
            defer { w.orderOut(nil) }
            settle(w)
            let stop = try #require(element("Stop task", in: host.view), "no Stop button")
            let scroll = try #require(scrollViews(in: host.view).first)
            let document = try #require(scroll.documentView)
            #expect(document.frame.height > scroll.contentSize.height, "the task is long enough to scroll")
            #expect(element("Stop task", in: scroll) == nil, "Stop would scroll away")
            document.scrollToVisible(CGRect(x: 0, y: document.frame.maxY - 1, width: 1, height: 1))
            settle(w)
            #expect(element("Stop task", in: host.view) == stop)
            #expect(stop.width >= 28 && stop.height >= 28, "easy to hit")
            state.tasks = []
            settle(w)
            #expect(element("Stop task", in: host.view) == nil, "nothing to stop")
        }
    }

    /// Where the element VoiceOver reads with this label is on screen, below a view.
    private func element(_ label: String, in root: AnyObject, depth: Int = 0) -> CGRect? {
        guard depth < 40 else { return nil }
        if (root.accessibilityLabel?() ?? nil) == label { return root.accessibilityFrame?() }
        for child in (root.accessibilityChildren?() ?? nil) ?? [] {
            if let found = element(label, in: child as AnyObject, depth: depth + 1) { return found }
        }
        return nil
    }
}
