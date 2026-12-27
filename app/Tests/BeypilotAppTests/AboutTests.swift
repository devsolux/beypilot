import AppKit
import BeypilotClient
import BeypilotCore
import SwiftUI
import Testing
@testable import BeypilotApp

/// The About window as people use it, drawn off screen with made-up notes.
@MainActor
@Suite(.serialized) struct AboutTests {
    private static let roomy = CGRect(x: 0, y: 0, width: 1600, height: 1200)

    private func state() throws -> AppState {
        KeychainStore.service = "com.devsolux.beypilot.onboarding-tests"  // never the real keys
        _ = NSApplication.shared
        let suite = "com.devsolux.beypilot.about-tests"
        let store = try #require(UserDefaults(suiteName: suite))
        store.removePersistentDomain(forName: suite)
        let state = UIText.$box.withValue(LanguageBox()) { AppState(store: store) }
        state.keyIsSaved = { _ in false }
        state.chatgptSignIn = .missing
        state.systemLanguages = { ["en-US"] }
        state.refreshLanguage()
        return state
    }

    private func settle(_ w: NSWindow) {
        for _ in 0..<4 {
            w.contentView?.layoutSubtreeIfNeeded()
            RunLoop.main.run(until: Date(timeIntervalSinceNow: 0.02))
        }
    }

    private func notes(_ count: Int) -> ReleaseNotes {
        ReleaseNotes(version: Beypilot.version, date: "2026-03-01", blocks: [.init(.heading, [.init("Added")])]
            + (1...count).map { .init(.text, depth: 1, marker: "•", [.init("Entry \($0)")]) })
    }

    private func window(_ state: AppState, _ notes: ReleaseNotes?) -> AboutWindow {
        let w = AboutWindow(state: state, notes: notes)
        w.isReleasedWhenClosed = false
        w.fit(in: Self.roomy)
        settle(w)
        return w
    }

    private func scroll(_ w: NSWindow) throws -> NSScrollView {
        func find(_ v: NSView?) -> NSScrollView? { (v as? NSScrollView) ?? v?.subviews.lazy.compactMap(find).first }
        return try #require(find(w.contentView))
    }

    private func press(_ code: UInt16, _ characters: String, in w: NSWindow) throws {
        w.sendEvent(try #require(NSEvent.keyEvent(
            with: .keyDown, location: .zero, modifierFlags: [], timestamp: 0, windowNumber: w.windowNumber, context: nil,
            characters: characters, charactersIgnoringModifiers: characters, isARepeat: false, keyCode: code)))
        settle(w)
    }

    private func function(_ key: Int) -> String { String(UnicodeScalar(UInt32(key))!) }

    // MARK: Menu

    @Test func bothMenusOpenItAndSettingsDoesNotRepeatIt() throws {
        let delegate = AppDelegate()
        for menu in [try #require(AppDelegate.mainMenu(target: delegate).items.first?.submenu), delegate.statusMenu()] {
            let item = try #require(menu.items.first)
            #expect(item.title == "About Beypilot" && item.target === delegate)
            #expect(item.action.map(NSStringFromSelector) == "openAboutWindow")
        }
        #expect(AppWindows.title("about").text == "About Beypilot")
        #expect(!SettingsView.Pane.allCases.map(\.rawValue).contains("about"))
        let settings = try #require(CatalogSources.text(of: "SettingsView.swift"))
        #expect(!settings.contains("Beypilot.version") && !settings.contains("ReleaseNotes"))
    }

    // MARK: Size

    @Test func thePanelIsAlways450PointsHigh() throws {
        let state = try state()
        try UIText.$box.withValue(state.words) {
            var sizes: Set<String> = []
            for count in [1, 40, 1000] {
                let w = window(state, notes(count))
                let scroll = try scroll(w)
                #expect(scroll.frame.height == 450, "\(count) entries")
                for style in [NSScroller.Style.overlay, .legacy] {  // macOS picks one after the window is made
                    scroll.scrollerStyle = style
                    settle(w)
                    #expect(scroll.contentView.bounds.minY == 0, "\(count) entries: opens at the top")
                }
                let range = try #require(scroll.documentView).frame.height - scroll.contentSize.height
                #expect(count == 1 ? range <= 0 : range > 100, "\(count) entries: \(range) to scroll")
                #expect(try #require(scroll.documentView).frame.width <= scroll.contentSize.width, "nothing sideways")
                sizes.insert("\(w.frame.size)")
            }
            sizes.insert("\(window(state, nil).frame.size)")
            #expect(sizes.count == 1, "short, long and no notes: \(sizes)")
        }
    }

    @Test func aSmallScreenTakesFromThePanelAndGivesItBack() throws {
        let state = try state()
        try UIText.$box.withValue(state.words) {
            let w = window(state, notes(1000))
            let full = w.frame.size, scroll = try scroll(w)
            let small = CGRect(x: 0, y: 40, width: 900, height: 420)
            w.fit(in: small)
            settle(w)
            #expect(small.contains(w.frame) && w.frame.height == small.height)
            #expect(scroll.frame.height == 450 - (full.height - small.height), "only the panel is smaller")
            w.fit(in: Self.roomy)
            settle(w)
            #expect(w.frame.size == full && scroll.frame.height == 450)
        }
    }

    @Test func itFitsInEveryLanguage() throws {
        let state = try state()
        try UIText.$box.withValue(state.words) {
            let w = window(state, notes(3))
            for language in UILanguage.allCases {
                state.setLanguage(.fixed(language))
                settle(w)
                w.fit(in: Self.roomy)
                settle(w)
                let panel = try scroll(w).frame.height
                #expect(panel == 450, "\(language)")
                #expect(w.frame.width == AboutView.width, "\(language)")
            }
        }
    }

    // MARK: Reading

    @Test func theKeysReachTheLastLineAndGoBack() throws {
        let state = try state()
        try UIText.$box.withValue(state.words) {
            let w = window(state, notes(1000))
            defer { w.orderOut(nil) }
            let scroll = try scroll(w), text = try #require(scroll.documentView as? NSTextView)
            #expect(w.initialFirstResponder === text, "ready for the keys when it opens")
            w.makeFirstResponder(text)
            let size = w.frame.size
            var y: CGFloat { scroll.contentView.bounds.minY }
            #expect(y == 0)
            try press(125, function(NSDownArrowFunctionKey), in: w)
            let line = y
            #expect(line > 0, "arrow down")
            try press(121, function(NSPageDownFunctionKey), in: w)
            #expect(y > line + 300, "page down")
            try press(119, function(NSEndFunctionKey), in: w)
            #expect(abs(scroll.contentView.bounds.maxY - text.frame.maxY) < 1, "end")
            let manager = try #require(text.layoutManager), container = try #require(text.textContainer)
            let last = manager.boundingRect(forGlyphRange: NSRange(location: manager.numberOfGlyphs - 1, length: 1), in: container)
                .offsetBy(dx: text.textContainerOrigin.x, dy: text.textContainerOrigin.y)
            #expect(text.string.hasSuffix("Entry 1000") && text.visibleRect.contains(last), "the last line is in full view")
            try press(116, function(NSPageUpFunctionKey), in: w)
            #expect(scroll.contentView.bounds.maxY < text.frame.maxY - 300, "page up")
            try press(126, function(NSUpArrowFunctionKey), in: w)
            try press(115, function(NSHomeFunctionKey), in: w)
            #expect(y == 0, "home")
            #expect(w.frame.size == size && !text.isEditable)
            let words = text.string
            try press(48, "\t", in: w)
            #expect(text.string == words, "Tab writes nothing")
        }
    }

    @Test func longLinesWrapAndCodeKeepsItsLines() throws {
        let state = try state()
        let address = "https://example.com/" + String(repeating: "a", count: 400)
        let long = ReleaseNotes(version: Beypilot.version, date: nil, blocks: [
            .init(.text, depth: 1, marker: "•", [.init(address)]), .init(.code, [.init("one\n\n  two " + address)]),
        ])
        try UIText.$box.withValue(state.words) {
            let w = window(state, long)
            let scroll = try scroll(w), text = try #require(scroll.documentView as? NSTextView)
            let manager = try #require(text.layoutManager), container = try #require(text.textContainer)
            manager.ensureLayout(for: container)
            #expect(manager.usedRect(for: container).maxX <= scroll.contentSize.width, "wrapped, not cut off")
            #expect(text.string == "•\t\(address)\none\n\n  two \(address)")
            #expect(scroll.hasHorizontalScroller == false)
        }
    }

    // MARK: Opening and closing

    @Test func closingRewindsAndBringingItToTheFrontDoesNot() throws {
        let state = try state()
        try UIText.$box.withValue(state.words) {
            let w = window(state, notes(1000))
            defer { w.orderOut(nil) }
            let scroll = try scroll(w), text = try #require(scroll.documentView as? NSTextView)
            text.scroll(CGPoint(x: 0, y: 3000))
            settle(w)
            let y = scroll.contentView.bounds.minY
            #expect(y > 2000)
            w.fit(in: Self.roomy)
            state.setLanguage(.fixed(.de))
            settle(w)
            #expect(scroll.contentView.bounds.minY == y, "the reader stays where they were")
            w.close()
            settle(w)
            #expect(scroll.contentView.bounds.minY == 0)
        }
    }

    @Test func escapeCloses() throws {
        let state = try state()
        try UIText.$box.withValue(state.words) {
            for notes in [notes(3), nil] {
                let w = window(state, notes)
                var closed = false
                let watch = NotificationCenter.default.addObserver(forName: NSWindow.willCloseNotification, object: w, queue: nil) { _ in closed = true }
                defer { NotificationCenter.default.removeObserver(watch) }
                if let first = w.initialFirstResponder { w.makeFirstResponder(first) }
                try press(53, "\u{1B}", in: w)
                #expect(closed, "with\(notes == nil ? "out" : "") notes")
            }
        }
    }
}

private enum CatalogSources {
    static func text(of file: String) -> String? {
        let app = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        return try? String(contentsOf: app.appendingPathComponent("Sources/BeypilotApp/\(file)"), encoding: .utf8)
    }
}
