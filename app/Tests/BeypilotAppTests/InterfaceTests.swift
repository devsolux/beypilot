import AppKit
import Testing
@testable import BeypilotApp

/// The menu and the windows as people use them.
@MainActor
@Suite(.serialized) struct InterfaceTests {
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
}
