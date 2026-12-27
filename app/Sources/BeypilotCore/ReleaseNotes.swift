import Foundation

/// What the About window shows under "What's New": the notes of one release,
/// and only that one. scripts/bundle.sh takes them from CHANGELOG.md when it
/// builds the app (Sources/ReleaseNotesTool) and puts them in the app's
/// Resources, so the window needs no network and no checkout.
///
/// The blocks hold plain text and its style. Link destinations, images and
/// HTML are left out when the file is made, so nothing here can be opened or
/// loaded.
public struct ReleaseNotes: Codable, Equatable, Sendable {
    public enum Style: String, Codable, Sendable { case strong, emphasis, code, strikethrough }

    public struct Span: Codable, Equatable, Sendable {
        public var text: String
        public var styles: [Style]

        public init(_ text: String, _ styles: [Style] = []) {
            self.text = text
            self.styles = styles
        }
    }

    public struct Block: Codable, Equatable, Sendable {
        public enum Kind: String, Codable, Sendable { case heading, text, code }
        public var kind: Kind
        /// How many lists and quotes the block is inside of.
        public var depth: Int
        /// "•" or "1." on the first block of a list item.
        public var marker: String?
        public var spans: [Span]

        public init(_ kind: Kind, depth: Int = 0, marker: String? = nil, _ spans: [Span]) {
            self.kind = kind
            self.depth = depth
            self.marker = marker
            self.spans = spans
        }

        public var text: String { spans.map(\.text).joined() }
    }

    public var version: String
    /// YYYY-MM-DD as the changelog has it; nil when it names no date.
    public var date: String?
    public var blocks: [Block]

    public init(version: String, date: String?, blocks: [Block]) {
        self.version = version
        self.date = date
        self.blocks = blocks
    }

    public static let fileName = "release-notes.json"

    /// The notes in `file` when they are for exactly the running version;
    /// nil when the file is missing, unreadable, empty or for another version.
    public static func load(from file: URL?, running version: String) -> ReleaseNotes? {
        guard let file, let data = try? Data(contentsOf: file),
              let notes = try? JSONDecoder().decode(ReleaseNotes.self, from: data),
              notes.version == version, !notes.blocks.isEmpty else { return nil }
        return notes
    }

    /// The release date written out for a reader. A calendar day has no time
    /// zone, so it is read and written in the same one and never shifts.
    public func dateText(locale: Locale) -> String? {
        guard let date, let day = Self.day(date) else { return nil }
        return day.formatted(Date.FormatStyle(date: .long, time: .omitted, locale: locale, calendar: Self.calendar,
                                              timeZone: Self.calendar.timeZone))
    }

    /// The day a YYYY-MM-DD text names; nil when there is no such day.
    public static func day(_ text: String) -> Date? {
        guard let m = text.wholeMatch(of: #/(\d{4})-(\d{2})-(\d{2})/#),
              let year = Int(m.1), let month = Int(m.2), let day = Int(m.3) else { return nil }
        let parts = DateComponents(year: year, month: month, day: day)
        return parts.isValidDate(in: calendar) ? calendar.date(from: parts) : nil
    }

    private static let calendar: Calendar = {
        var c = Calendar(identifier: .gregorian)
        c.timeZone = .gmt
        return c
    }()
}
