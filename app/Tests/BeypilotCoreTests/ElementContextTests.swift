import Foundation
import Testing
@testable import BeypilotCore

/// What the client tells the brain's safety gate about an element besides
/// its name (tests/test_gate_bypasses.py replays the brain side).
@Suite struct ElementContextTests {
    @Test func sheetsDialogsAndAlertsAreDialogsButTitledGroupsAreNot() {
        #expect(ElementContext.isDialog(role: "AXSheet", subrole: "", title: ""))
        #expect(ElementContext.isDialog(role: "AXWindow", subrole: "AXDialog", title: ""))
        #expect(ElementContext.isDialog(role: "AXWindow", subrole: "AXSystemDialog", title: ""))
        #expect(!ElementContext.isDialog(role: "AXGroup", subrole: "", title: "Delete account"))
        #expect(!ElementContext.isDialog(role: "AXGroup", subrole: "", title: ""))
        #expect(ElementContext.isDialog(role: "AXGroup", subrole: "AXApplicationDialog", title: ""))
        #expect(ElementContext.isDialog(role: "AXGroup", subrole: "AXApplicationAlertDialog", title: ""))
        #expect(!ElementContext.isDialog(role: "AXWindow", subrole: "AXStandardWindow", title: "Delete files"))
    }

    @Test func dialogTextIsTitleThenTextsOnOneCappedLine() {
        let t = ElementContext.dialogText(title: "", texts: ["Delete “Report 12”?", "This  cannot\nbe undone.", "Delete “Report 12”?"])
        #expect(t == "Delete “Report 12”? This cannot be undone.")
        #expect(ElementContext.dialogText(title: "Warning", texts: [String(repeating: "x", count: 500)]).count == ElementContext.dialogLimit)
    }

    @Test func nameFallsBackToHelp() {
        #expect(ElementContext.name(title: "", label: "", placeholder: "", help: "Move to Trash") == "Move to Trash")
        #expect(ElementContext.name(title: "Send", label: "x", placeholder: "", help: "y") == "Send")
        #expect(ElementContext.name(title: " ", label: "", placeholder: "", help: "") == "")
    }

    @Test func unnamedElementsInheritTheNearestNamedAncestorButNotAWindowTitle() {
        #expect(ElementContext.ancestor(role: "AXGroup", ownName: "Message actions", inherited: "Toolbar") == "Message actions")
        #expect(ElementContext.ancestor(role: "AXGroup", ownName: "", inherited: "Toolbar") == "Toolbar")
        #expect(ElementContext.ancestor(role: "AXWindow", ownName: "Blog post draft", inherited: "") == "")
        #expect(ElementContext.listsUnnamed(pressable: true, subrole: "", help: "Delete", ancestor: ""))
        #expect(ElementContext.listsUnnamed(pressable: true, subrole: "", help: "", ancestor: "Message actions"))
        #expect(!ElementContext.listsUnnamed(pressable: true, subrole: "", help: "", ancestor: ""))
        #expect(!ElementContext.listsUnnamed(pressable: false, subrole: "", help: "Delete", ancestor: "x"))
    }

    @Test func clientStateCarriesTheFocusAndItsDialog() throws {
        let s = ClientState(held: [], frontmostApp: nil, pointerX: 1, pointerY: 2, axFocus: (role: "AXButton", title: "OK"),
                            focusContext: "Delete “Report 12”? This cannot be undone.")
        let json = try JSONSerialization.jsonObject(with: JSONEncoder().encode(s)) as? [String: Any]
        let focus = json?["ax_focus"] as? [String: String]
        #expect(focus == ["role": "AXButton", "title": "OK", "context": "Delete “Report 12”? This cannot be undone."])
        let bare = ClientState(held: [], frontmostApp: nil, pointerX: 1, pointerY: 2, axFocus: (role: "AXButton", title: "OK"), focusContext: " ")
        #expect(bare.ax_focus?.context == nil)
    }

    /// A window's close button has no name, tooltip or named ancestor; the
    /// gate asks before it is pressed, so the brain has to hear of it.
    @Test func anUnnamedCloseButtonIsListed() {
        #expect(ElementContext.listsUnnamed(pressable: true, subrole: "AXCloseButton", help: "", ancestor: ""))
        #expect(!ElementContext.listsUnnamed(pressable: true, subrole: "AXMinimizeButton", help: "", ancestor: ""))
    }

    /// `subrole` is optional on the wire, both ways.
    @Test func theSubroleTravelsOnlyWhenThereIsOne() throws {
        func json(_ e: AXElementInfo) throws -> [String: Any] {
            try #require(JSONSerialization.jsonObject(with: JSONEncoder().encode(e)) as? [String: Any])
        }
        let close = AXElementInfo(role: "AXButton", x: 1, y: 2, w: 3, h: 4, subrole: "AXCloseButton")
        #expect(try json(close)["subrole"] as? String == "AXCloseButton")
        #expect(try json(AXElementInfo(role: "AXButton", x: 1, y: 2, w: 3, h: 4))["subrole"] == nil)
        let old = try JSONDecoder().decode(AXElementInfo.self, from: Data(#"{"role":"AXButton","x":1,"y":2,"w":3,"h":4}"#.utf8))
        #expect(old.subrole == nil)
    }
}
