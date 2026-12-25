import AppKit
import BeypilotClient
import BeypilotCore
import SwiftUI
import Testing
@testable import BeypilotApp

/// The language of the running app: choice, restart, a change of the Mac's
/// languages, and real views that switch while someone is using them.
@MainActor
@Suite(.serialized) struct AppLanguageTests {
    private static let suite = "com.devsolux.beypilot.app-language-tests"

    /// Empty settings (never the real ones), and the Mac's languages as the
    /// app sees them. The tests of this suite run one after the other.
    private final class Mac {
        let store = UserDefaults(suiteName: AppLanguageTests.suite)!
        var languages: [String]

        @MainActor init(_ languages: [String]) {
            store.removePersistentDomain(forName: AppLanguageTests.suite)
            self.languages = languages
        }

        /// What the app does at launch.
        @MainActor func launch(catalog: Catalog = .shared) -> AppState {
            KeychainStore.service = "com.devsolux.beypilot.onboarding-tests"  // never the real keys
            let state = UIText.$box.withValue(LanguageBox(catalog: catalog)) { AppState(store: store) }
            state.keyIsSaved = { _ in false }
            state.chatgptSignIn = .missing  // no `codex` process in tests
            state.systemLanguages = { [self] in languages }
            state.refreshLanguage()
            return state
        }

        var saved: Any? { store.object(forKey: LanguagePreference.defaultsKey) }
    }

    // MARK: Choice and restart

    @Test func aFirstLaunchFollowsTheMacAndStoresNothing() {
        let mac = Mac(["it-IT", "de-AT", "fr-FR"])
        let state = mac.launch()
        #expect(state.language == .de && state.languagePreference == .automatic && mac.saved == nil)
    }

    @Test func anInvalidSettingIsAutomatic() {
        let mac = Mac(["tr-TR"])
        mac.store.set("klingon", forKey: LanguagePreference.defaultsKey)
        #expect(mac.launch().language == .tr)
        mac.store.set([1, 2], forKey: LanguagePreference.defaultsKey)
        #expect(mac.launch().language == .tr)
    }

    @Test func explicitEnglishStaysAfterARestart() {
        let mac = Mac(["de-DE"])
        let state = mac.launch()
        #expect(state.language == .de)
        state.setLanguage(.fixed(.en))
        #expect(state.language == .en && state.languageNote == nil)
        let again = mac.launch()
        #expect(again.language == .en && again.languagePreference == .fixed(.en))
    }

    @Test func frenchStaysUntilAutomaticIsPicked() {
        let mac = Mac(["en-US"])
        mac.launch().setLanguage(.fixed(.fr))
        let state = mac.launch()
        #expect(state.language == .fr)
        mac.languages = ["tr-TR"]
        state.refreshLanguage()  // the Mac's language changed while the app runs
        #expect(state.language == .fr)
        state.setLanguage(.automatic)
        #expect(state.language == .tr && mac.saved == nil)
        let again = mac.launch()
        #expect(again.language == .tr && again.languagePreference == .automatic)
        // Still automatic: the next change is followed without a restart.
        mac.languages = ["ar-EG"]
        again.refreshLanguage()
        #expect(again.language == .ar && mac.saved == nil)
    }

    @Test func aFailedSaveIsSaidAndTheAppStaysUsable() throws {
        final class Stuck: UserDefaults {
            override func set(_ value: Any?, forKey key: String) {
                if key != LanguagePreference.defaultsKey { super.set(value, forKey: key) }
            }
        }
        let store = try #require(Stuck(suiteName: Self.suite))
        store.removePersistentDomain(forName: Self.suite)
        let state = UIText.$box.withValue(LanguageBox()) { AppState(store: store) }
        state.systemLanguages = { ["en-US"] }
        state.setLanguage(.fixed(.de))
        #expect(state.language == .de)
        #expect(state.languageNote?.english == "Could not save the language. Beypilot keeps it until you quit.")
        state.setLanguage(.automatic)
        #expect(state.language == .en && state.languageNote == nil)
    }

    // MARK: Real views

    /// Shows a view off screen and lets SwiftUI settle. Synchronous on
    /// purpose: the views are drawn inside this test's own language.
    private func settle(_ window: NSWindow) {
        for _ in 0..<6 {
            window.contentView?.layoutSubtreeIfNeeded()
            RunLoop.main.run(until: Date(timeIntervalSinceNow: 0.02))
        }
    }

    private func window(_ view: some View, _ size: CGSize) -> NSWindow {
        _ = NSApplication.shared
        let w = NSWindow(contentRect: CGRect(origin: .zero, size: size), styleMask: [.titled], backing: .buffered, defer: false)
        w.isReleasedWhenClosed = false
        w.contentViewController = NSHostingController(rootView: view)
        settle(w)
        return w
    }

    private func all<V: NSView>(_ type: V.Type, in view: NSView?) -> [V] {
        guard let view else { return [] }
        if let found = view as? V { return [found] }
        var out: [V] = []
        for child in view.subviews { out += all(type, in: child) }
        return out
    }

    /// Where a view's middle is, from the left edge of the window (0 to 1).
    private func side(_ v: NSView, in w: NSWindow) -> CGFloat {
        let r = v.convert(v.bounds, to: nil)
        return r.midX / max(1, w.contentView?.bounds.width ?? 1)
    }

    /// The two columns of a split view: does the list sit on the right?
    private func listIsRight(_ w: NSWindow) throws -> Bool {
        let splits = all(NSSplitView.self, in: w.contentView)
        let split = try #require(splits.first)
        // Without a new split view for the other direction, this layout pass ends the app.
        split.needsLayout = true
        settle(w)
        let lists = all(NSTableView.self, in: w.contentView)
        return side(try #require(lists.first), in: w) > 0.5
    }

    private func keyField(_ w: NSWindow) throws -> NSSecureTextField {
        let fields = all(NSSecureTextField.self, in: w.contentView)
        return try #require(fields.first)
    }

    /// Typed text and the open pane survive a switch to Arabic and back; the
    /// pane list changes sides.
    @Test func settingsSwitchToArabicAndBackWhileEditing() throws {
        let mac = Mac(["en-US"])
        let state = mac.launch()
        state.settingsPane = .models
        try UIText.$box.withValue(state.words) {
            let w = window(SettingsView(state: state), CGSize(width: 720, height: 560))
            defer { w.orderOut(nil) }
            var before = try keyField(w), right = false
            w.makeFirstResponder(before)
            before.currentEditor()?.insertText("half-typed")
            settle(w)
            #expect(before.stringValue == "half-typed")
            #expect(all(NSTableView.self, in: w.contentView).first?.selectedRow == 2)

            for language in [UILanguage.de, .ar, .en, .fr, .ar, .tr] {
                state.setLanguage(.fixed(language))
                settle(w)
                let now = try keyField(w)
                #expect(now.stringValue == "half-typed", "\(language): the typed text is gone")
                #expect(now.baseWritingDirection != .rightToLeft, "a key reads left to right")
                #expect(all(NSTableView.self, in: w.contentView).first?.selectedRow == 2, "\(language): the pane changed")
                let listRight = try listIsRight(w)
                #expect(listRight == language.isRightToLeft, "\(language): the pane list is on the wrong side")
                if language.isRightToLeft == right {
                    #expect(now === before && now.currentEditor() != nil, "\(language): the field lost the keyboard")
                }
                w.makeFirstResponder(now)
                (before, right) = (now, language.isRightToLeft)
            }
        }
    }

    @Test func historyKeepsItsTaskAndSearchWhenTheDirectionChanges() throws {
        let mac = Mac(["en-US"])
        let state = mac.launch()
        state.tasks = ["a", "b", "c"].map { TaskRecord(id: $0, run: "s/\($0)", title: "Task \($0)", state: "done", started: Date(), mode: "background") }
        try UIText.$box.withValue(state.words) {
            let w = window(HistoryView(state: state, selection: "b", query: "task"), CGSize(width: 780, height: 520))
            defer { w.orderOut(nil) }
            let row = all(NSTableView.self, in: w.contentView).first?.selectedRow
            #expect(row != nil && row != -1)
            for language in [UILanguage.ar, .en, .ar] {
                state.setLanguage(.fixed(language))
                settle(w)
                let listRight = try listIsRight(w)
                #expect(listRight == language.isRightToLeft, "\(language)")
                #expect(all(NSTableView.self, in: w.contentView).first?.selectedRow == row, "\(language): another task is shown")
            }
        }
    }

    @Test func settingsOffersAutomaticAndTheSixNames() {
        let marks = CharacterSet(charactersIn: "\u{2066}\u{2068}\u{2069}")
        for (language, automatic) in [(UILanguage.en, "Automatic"), (.de, "Automatisch"), (.tr, "Otomatik"), (.es, "Automático"),
                                      (.fr, "Automatique"), (.ar, "تلقائي")] {
            UIText.$box.withValue(LanguageBox(language)) {
                let choices = SettingsView.languageChoices(in: language)
                #expect(choices.map(\.0) == [.automatic] + UILanguage.allCases.map(LanguagePreference.fixed))
                #expect(choices.map { $0.1.trimmingCharacters(in: marks) } == [automatic] + UILanguage.allCases.map(\.nativeName))
            }
        }
    }

    /// One missing Arabic text is shown in English on a real page; the rest,
    /// the direction and the choice stay.
    @Test func aMissingArabicTextFallsBackAlone() async {
        let mac = Mac(["ar-EG"])
        let state = mac.launch(catalog: Catalog.shared.removing("Skip", in: .ar))
        state.agentAccounts = [.codex: .missing, .claude: .missing, .antigravity: .missing]  // no CLI runs in tests
        await UIText.$box.withValue(state.words) {
            let labels = await spoken(.agent, state).filter(\.control).map(\.label)
            #expect(labels.contains("Skip"))
            #expect(labels.contains(L("Continue")) && Bidi.hasRightToLeft(L("Continue")))
        }
        #expect(state.language == .ar && state.language.isRightToLeft)
        #expect(state.languagePreference == .automatic && mac.saved == nil)
    }

    /// Every onboarding page names its controls in every language.
    @Test func onboardingSpeaksEveryLanguage() async {
        let state = Mac(["en-US"]).launch()
        state.agentAccounts = [.codex: .signedIn, .claude: .missing, .antigravity: .missing]
        await UIText.$box.withValue(state.words) {
            for language in UILanguage.allCases {
                state.setLanguage(.fixed(language))
                for step in OnboardingStep.allCases {
                    let controls = await spoken(step, state).filter(\.control)
                    #expect(!controls.isEmpty && controls.allSatisfy { !$0.label.isEmpty && !($0.hint ?? "").isEmpty }, "\(language) \(step.name)")
                }
                let labels = await spoken(.agent, state).map(\.label)
                #expect(labels.contains(L("Continue")), "\(language)")
            }
        }
    }

    /// The task someone is typing stays in the command box.
    @Test func aDraftInTheCommandBoxStays() throws {
        let mac = Mac(["en-US"])
        let state = mac.launch()
        state.status = .connected
        UIText.$box.withValue(state.words) {
            let w = window(PopoverView(state: state, maximumHeight: 800), CGSize(width: 360, height: 500))
            defer { w.orderOut(nil) }
            state.draft = "open Safari"
            settle(w)
            for language in UILanguage.allCases.reversed() {
                state.setLanguage(.fixed(language))
                settle(w)
                #expect(state.draft == "open Safari")
                #expect(all(NSTextField.self, in: w.contentView).contains { $0.stringValue == "open Safari" }, "\(language)")
            }
        }
    }

    /// Stored notes and window titles are messages, so they switch as well.
    @Test func whatIsAlreadyOnScreenFollows() {
        let mac = Mac(["en-US"])
        let state = mac.launch()
        UIText.$box.withValue(state.words) {
            state.answer = Message("Could not save the language. Beypilot keeps it until you quit.")
            var titles: [String] = []
            state.languageChanged = { titles.append(AppWindows.title("settings").text) }
            state.setLanguage(.fixed(.de))
            #expect(state.answer?.text.contains("Sprache") == true)
            state.setLanguage(.fixed(.de))  // nothing changed: no second update
            state.setLanguage(.fixed(.en))
            #expect(titles == ["Einstellungen", "Settings"])
            #expect(state.answer?.text.hasPrefix("Could not save") == true)
        }
    }

    /// History keeps English on disk and translates the steps it knows.
    @Test func historyIsStoredInEnglish() {
        let mac = Mac(["de-DE"])
        let state = mac.launch()
        UIText.$box.withValue(state.words) {
            let words = Step.words(for: "click 712 116")
            #expect(words.text != words.english)
        }
    }

    /// macOS lays a segmented control out in the direction the app was launched in.
    @Test func segmentsStartWhereALineStarts() {
        _ = NSApplication.shared
        let launchedRight = NSApplication.shared.userInterfaceLayoutDirection == .rightToLeft
        #expect(segments([1, 2, 3], in: .de) == (launchedRight ? [3, 2, 1] : [1, 2, 3]))
        #expect(segments([1, 2, 3], in: .ar) == (launchedRight ? [1, 2, 3] : [3, 2, 1]))
    }
}
