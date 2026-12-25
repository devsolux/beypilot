import Foundation

/// A message for people, kept as its English text and its values and turned
/// into words only when it is shown. A message stored anywhere (a note, an
/// error, the label beside the pointer) therefore follows a language change.
///
/// The English text is the key into `Catalog`. Values are named: `{app}`.
/// Two messages are equal when they say the same in English.
public struct Message: Equatable, Sendable {
    public indirect enum Value: Equatable, Sendable {
        /// A name or text from the user, an app or a model: never translated,
        /// and isolated so its direction does not mix with the sentence's.
        case text(String)
        /// A path, address, shortcut or identifier: always left to right.
        case code(String)
        case message(Message)
        /// "A, B and C" in the language shown.
        case list([Value])
        /// "A, B, C": facts side by side.
        case commas([Value])
        /// Kept left to right as a whole ("⌃Space").
        case leftToRight(Value)
        case int(Int)
        case decimal(Double, places: Int)
    }

    /// The English text with its `{placeholders}`.
    public let key: String
    public let values: [String: Value]
    /// Tells two meanings of one English word apart ("Open": a button or a state).
    public let context: String
    /// Text that is not the app's own (a model's answer): shown as it is.
    public let isVerbatim: Bool

    public init(_ key: String, _ values: [String: Value] = [:], context: String = "") {
        self.key = key
        self.values = values
        self.context = context
        isVerbatim = false
    }

    public init(verbatim text: String) {
        key = text
        values = [:]
        context = ""
        isVerbatim = true
    }

    /// Whole sentences one after the other. A sentence that does not end
    /// with a mark gets its full stop.
    public static func sentences(_ parts: [Message]) -> Message {
        let parts = parts.filter { !$0.isEmpty }
        if parts.count == 1 { return parts[0] }
        var key = "", values: [String: Value] = [:]
        for (i, part) in parts.enumerated() {
            if i > 0 { key += parts[i - 1].endsSentence ? " " : ". " }
            key += "{\(i + 1)}"
            values["\(i + 1)"] = .message(part)
        }
        return Message(key, values)
    }

    private var endsSentence: Bool { english.last.map { ".!?…:".contains($0) } ?? true }
    public var isEmpty: Bool { english.isEmpty }

    /// In the language the app shows now.
    public var text: String {
        let now = UIText.box.now
        return text(in: now.language, locale: now.locale, catalog: now.catalog)
    }

    /// In English, whatever the app shows: for logs, reports and tests.
    public var english: String { text(in: .en, locale: Locale(identifier: "en_US"), catalog: .shared) }

    public func text(in language: UILanguage, locale: Locale, catalog: Catalog) -> String {
        if isVerbatim { return key }
        let words = Self.fill(catalog.template(for: self, in: language)) { name in
            values[name].map { Self.words($0, language, locale, catalog) }
        }
        return language.isRightToLeft ? Bidi.paragraph(words) : words
    }

    /// The words before and after the one value a view draws itself (a keycap
    /// inside a sentence), in the language shown now.
    public static func split(_ key: String, at name: String) -> (before: String, after: String) {
        let now = UIText.box.now
        let words = now.catalog.template(for: Message(key), in: now.language)
        guard let r = words.range(of: "{\(name)}") else { return (words, "") }
        return (words[..<r.lowerBound].trimmingCharacters(in: .whitespaces), words[r.upperBound...].trimmingCharacters(in: .whitespaces))
    }

    /// Replaces each `{name}` once; a value that holds braces is left alone.
    static func fill(_ template: String, _ value: (String) -> String?) -> String {
        var out = "", rest = Substring(template)
        while let open = rest.firstIndex(of: "{"), let close = rest[open...].firstIndex(of: "}") {
            let name = String(rest[rest.index(after: open)..<close])
            out += rest[..<open]
            out += value(name) ?? "{\(name)}"
            rest = rest[rest.index(after: close)...]
        }
        return out + rest
    }

    /// The names in `{braces}`, sorted, each as often as it occurs.
    public static func placeholders(in template: String) -> [String] {
        template.matches(of: #/\{([^{}]*)\}/#).map { String($0.output.1) }.sorted()
    }

    private static func words(_ value: Value, _ language: UILanguage, _ locale: Locale, _ catalog: Catalog) -> String {
        switch value {
        case .text(let s): return Bidi.isolated(s, in: language)
        case .code(let s): return Bidi.leftToRight(s, in: language)
        case .message(let m):
            let s = m.text(in: language, locale: locale, catalog: catalog)
            return m.isVerbatim ? Bidi.isolated(s, in: language) : s
        case .leftToRight(let v): return Bidi.leftToRight(words(v, language, locale, catalog), in: language)
        case .commas(let items):
            return items.map { words($0, language, locale, catalog) }.joined(separator: language == .ar ? "، " : ", ")
        case .int(let n): return n.formatted(.number.locale(locale))
        case .decimal(let d, let places): return d.formatted(.number.precision(.fractionLength(places)).locale(locale))
        case .list(let items):
            let words = items.map { words($0, language, locale, catalog) }
            guard language == .en else { return words.formatted(.list(type: .and).locale(locale)) }
            guard let last = words.last, words.count > 1 else { return words.first ?? "" }
            return words.dropLast().joined(separator: ", ") + " and " + last  // the app's own style: no comma before "and"
        }
    }

    public static func == (lhs: Message, rhs: Message) -> Bool { lhs.english == rhs.english }
}

/// Keeps left-to-right and right-to-left text apart inside one line, with
/// Unicode isolates (invisible, and read by VoiceOver as nothing).
public enum Bidi {
    /// Text of unknown direction inside a sentence: its own direction, isolated.
    public static func isolated(_ s: String, in language: UILanguage) -> String {
        guard !s.isEmpty, language.isRightToLeft || hasRightToLeft(s) else { return s }
        return "\u{2068}\(s)\u{2069}"
    }

    /// Paths, addresses, shortcuts and commands: left to right in every language.
    public static func leftToRight(_ s: String, in language: UILanguage) -> String {
        guard !s.isEmpty, language.isRightToLeft else { return s }
        return "\u{2066}\(s)\u{2069}"
    }

    /// A paragraph takes its direction from its first letter, so an Arabic
    /// sentence that starts with a Latin name gets an invisible mark first.
    static func paragraph(_ s: String) -> String {
        guard hasRightToLeft(s), startsRightToLeft(s) == false, !s.hasPrefix("\u{200F}") else { return s }
        return "\u{200F}" + s
    }

    public static func hasRightToLeft(_ s: String) -> Bool { s.unicodeScalars.contains(where: isRightToLeft) }

    /// The direction of the first letter, as a paragraph takes it; nil for a
    /// text without letters.
    public static func startsRightToLeft(_ s: String) -> Bool? {
        s.unicodeScalars.first { $0.properties.isAlphabetic }.map(isRightToLeft)
    }

    private static func isRightToLeft(_ c: Unicode.Scalar) -> Bool {
        (0x0590...0x08FF).contains(c.value) || (0xFB1D...0xFEFC).contains(c.value)
    }
}

/// The language on screen, its formats and the catalog. The app has one; a
/// test binds its own (`UIText.$box.withValue`), so tests that run at the
/// same time never change each other's words.
public final class LanguageBox: @unchecked Sendable {
    public struct Now: Sendable {
        public var language: UILanguage
        public var locale: Locale
        public var catalog: Catalog
    }

    private let lock = NSLock()
    private var value: Now

    public init(_ language: UILanguage = .en, locale: Locale? = nil, catalog: Catalog = .shared) {
        value = Now(language: language, locale: locale ?? language.locale(system: Locale(identifier: "en_US")), catalog: catalog)
    }

    public var now: Now { lock.withLock { value } }

    public func show(_ language: UILanguage, locale: Locale) {
        lock.withLock {
            value.language = language
            value.locale = locale
        }
    }
}

public enum UIText {
    /// English until the app's entry point applies the user's language.
    @TaskLocal public static var box = LanguageBox()
    public static var language: UILanguage { box.now.language }
    public static var locale: Locale { box.now.locale }
}

/// The words for an English message in the language shown now. Use it where a
/// view draws text; keep a `Message` where text is stored.
public func L(_ key: String, _ values: [String: Message.Value] = [:], context: String = "") -> String {
    Message(key, values, context: context).text
}
