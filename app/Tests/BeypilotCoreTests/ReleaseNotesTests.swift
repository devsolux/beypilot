import BeypilotCore
import Foundation
import Testing
@testable import ReleaseNotesTool

/// The About window gets the notes of exactly one release. Every other section
/// of these fixtures holds a word of its own that must never come along.
@Suite struct ReleaseNotesTests {
    private static let changelog = """
    # Changelog

    INTRO, based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

    ## [Unreleased]

    - PENDING

    ## [1.10.0] - 2026-03-01

    ### Added

    - NEWER

    ## [1.9.0] - 2026-02-28

    First paragraph,
    wrapped.

    ### Added

    - **Bold**, *soft*, `code` and a [link](https://private.example/pull/7).
      - Nested one
        that wraps
        1. Deep
        2. Deeper

      A second paragraph of the item.

    ### Fixed

    - Last item <!-- HIDDEN -->![picture](https://private.example/x.png)

    ```sh
    ## [1.8.0] - in a code block
    make   app

    ## end
    ```

    > ## [1.7.0]
    > Quoted

    ## [1.8.0] - 2026-01-01

    - OLDER

    """

    private func notes(_ version: String, _ text: String = changelog) throws -> ReleaseNotes {
        try Changelog.notes(for: version, in: text)
    }

    private func payload(_ notes: ReleaseNotes) throws -> String {
        String(decoding: try JSONEncoder().encode(notes), as: UTF8.self)
    }

    private func refused(_ version: String, _ text: String) -> Changelog.Problem? {
        do { _ = try Changelog.notes(for: version, in: text) } catch { return error as? Changelog.Problem }
        return nil
    }

    @Test func onlyTheRunningReleaseIsTaken() throws {
        let found = try notes("1.9.0")
        #expect(found.version == "1.9.0" && found.date == "2026-02-28")
        let text = try payload(found)
        for other in ["INTRO", "PENDING", "NEWER", "OLDER", "HIDDEN", "private.example", "https:", "1.10.0"] {
            #expect(!text.contains(other), "\(other) came along")
        }
        #expect(try notes("1.10.0").blocks.map(\.text) == ["Added", "NEWER"])
        #expect(try notes("1.8.0").blocks.map(\.text) == ["OLDER"], "the last release of the file")
    }

    @Test func theStructureStays() throws {
        let blocks = try notes("1.9.0").blocks
        #expect(blocks == [
            .init(.text, [.init("First paragraph, wrapped.")]),
            .init(.heading, [.init("Added")]),
            .init(.text, depth: 1, marker: "•", [.init("Bold", [.strong]), .init(", "), .init("soft", [.emphasis]), .init(", "),
                                                  .init("code", [.code]), .init(" and a link.")]),
            .init(.text, depth: 2, marker: "•", [.init("Nested one that wraps")]),
            .init(.text, depth: 3, marker: "1.", [.init("Deep")]),
            .init(.text, depth: 3, marker: "2.", [.init("Deeper")]),
            .init(.text, depth: 1, [.init("A second paragraph of the item.")]),
            .init(.heading, [.init("Fixed")]),
            .init(.text, depth: 1, marker: "•", [.init("Last item picture")]),
            .init(.code, [.init("## [1.8.0] - in a code block\nmake   app\n\n## end")]),
            .init(.heading, depth: 1, [.init("[1.7.0]")]),
            .init(.text, depth: 1, [.init("Quoted")]),
        ])
    }

    /// With link definitions the parser drops the brackets of a heading; the
    /// addresses, private or not, stay out of the app.
    @Test func comparisonLinksChangeNothing() throws {
        let links = Self.changelog + """

        [unreleased]: https://private.example/compare/v1.10.0...HEAD
        [1.10.0]: https://private.example/compare/v1.9.0...v1.10.0
        [1.9.0]: https://private.example/compare/v1.8.0...v1.9.0
        [1.8.0]: https://private.example/releases/v1.8.0
        """
        #expect(try notes("1.9.0", links) == notes("1.9.0"))
        #expect(try payload(notes("1.8.0", links)).contains("private.example") == false)
    }

    @Test func windowsLineEndingsChangeNothing() throws {
        let crlf = try notes("1.9.0", Self.changelog.replacingOccurrences(of: "\n", with: "\r\n"))
        #expect(crlf.blocks.filter { $0.kind != .code } == (try notes("1.9.0")).blocks.filter { $0.kind != .code })
        #expect(crlf.date == "2026-02-28" && crlf.blocks.count == 12)
    }

    @Test func aPrereleaseIsItsOwnRelease() throws {
        let text = "## [2.0.0] - 2026-05-01\n\n- STABLE\n\n## [2.0.0-rc.1] - 2026-04-01\n\n- CANDIDATE\n"
        #expect(try notes("2.0.0", text).blocks.map(\.text) == ["STABLE"])
        #expect(try notes("2.0.0-rc.1", text).blocks.map(\.text) == ["CANDIDATE"])
        #expect(refused("2.0.0-rc", text) == .missing("2.0.0-rc"))
        #expect(refused("2.0.0", "## [2.0.0-rc.1]\n\n- CANDIDATE\n") == .missing("2.0.0"))
    }

    @Test func withoutOneClearSectionThereAreNoNotes() {
        #expect(refused("1.9.1", Self.changelog) == .missing("1.9.1"))
        #expect(refused("1.9", Self.changelog) == .missing("1.9"))
        #expect(refused("1.7.0", Self.changelog) == .missing("1.7.0"), "a quoted heading is no release")
        #expect(refused("1.0.0", "") == .missing("1.0.0"))
        #expect(refused("1.0.0", "### [1.0.0]\n\n- Level three\n") == .missing("1.0.0"))
        #expect(refused("1.0.0", "## [1.0.0]\n\n- One\n\n## 1.0.0\n\n- Two\n") == .repeated("1.0.0"))
        #expect(refused("1.0.0", "## [1.0.0] - 2026-01-01\n\n## [0.9.0]\n\n- OLDER\n") == .empty("1.0.0"))
        #expect(refused("1.0.0", "## [1.0.0]\n\n### Added\n\n<!-- soon -->\n") == .empty("1.0.0"))
    }

    @Test func aMissingOrImpossibleDateKeepsTheNotes() throws {
        for heading in ["## [1.0.0]", "## 1.0.0", "## [1.0.0] - 2026-02-30", "## [1.0.0] - soon"] {
            let found = try notes("1.0.0", "\(heading)\n\n- One\n")
            #expect(found.date == nil && found.blocks.map(\.text) == ["One"], "\(heading)")
        }
    }

    // MARK: In the app

    @Test func theAppShowsOnlyNotesOfItsOwnVersion() throws {
        let file = FileManager.default.temporaryDirectory.appendingPathComponent("notes-\(UUID().uuidString).json")
        defer { try? FileManager.default.removeItem(at: file) }
        #expect(ReleaseNotes.load(from: nil, running: "1.9.0") == nil)
        #expect(ReleaseNotes.load(from: file, running: "1.9.0") == nil, "no file")
        let found = try notes("1.9.0")
        try JSONEncoder().encode(found).write(to: file)
        #expect(ReleaseNotes.load(from: file, running: "1.9.0") == found)
        #expect(ReleaseNotes.load(from: file, running: "1.10.0") == nil, "the notes of another build")
        try JSONEncoder().encode(ReleaseNotes(version: "1.9.0", date: nil, blocks: [])).write(to: file)
        #expect(ReleaseNotes.load(from: file, running: "1.9.0") == nil, "empty")
        try Data("{".utf8).write(to: file)
        #expect(ReleaseNotes.load(from: file, running: "1.9.0") == nil, "broken")
    }

    /// 1 March stays 1 March, east and west of Greenwich.
    @Test func theDateIsTheDayInTheFile() {
        let notes = ReleaseNotes(version: "1.0.0", date: "2026-03-01", blocks: [])
        #expect(notes.dateText(locale: Locale(identifier: "en_US")) == "March 1, 2026")
        #expect(notes.dateText(locale: Locale(identifier: "de_DE")) == "1. März 2026")
        #expect(ReleaseNotes(version: "1.0.0", date: nil, blocks: []).dateText(locale: .current) == nil)
    }

    // MARK: This project

    /// What bundle.sh does: the version of the Info.plist it ships, and the real changelog.
    @Test func thisVersionHasNotesInTheChangelog() throws {
        let app = CatalogUseTests.app
        let plist = try #require(NSDictionary(contentsOf: app.appendingPathComponent("Resources/Beypilot-Info.plist")) as? [String: Any])
        let version = try #require(plist["CFBundleShortVersionString"] as? String)
        #expect(version == Beypilot.version)
        #expect(plist["CFBundleDisplayName"] as? String == "Beypilot" && plist["CFBundleName"] as? String == "Beypilot")
        let text = try String(contentsOf: app.deletingLastPathComponent().appendingPathComponent("CHANGELOG.md"), encoding: .utf8)
        #expect(try !notes(version, text).blocks.isEmpty)
        let script = try String(contentsOf: app.appendingPathComponent("scripts/bundle.sh"), encoding: .utf8)
        #expect(script.contains("Contents/Resources/\(ReleaseNotes.fileName)\"") && script.contains("ReleaseNotesTool\" ../CHANGELOG.md"))
    }
}
