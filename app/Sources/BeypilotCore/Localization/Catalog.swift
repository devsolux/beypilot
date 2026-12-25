import Foundation

/// One message in the six languages, side by side: the compiler refuses an
/// entry without one of them.
public struct Entry: Sendable {
    public let en: String
    public let context: String
    /// The value whose number picks the plural form; nil for a plain message.
    public let count: String?
    let forms: [UILanguage: Forms]

    public init(_ en: String, context: String = "", de: String, tr: String, es: String, fr: String, ar: String) {
        self.init(en: en, context: context, count: nil, forms: [
            .en: Forms(other: en), .de: Forms(other: de), .tr: Forms(other: tr), .es: Forms(other: es),
            .fr: Forms(other: fr), .ar: Forms(other: ar),
        ])
    }

    /// A message that counts `count`. Its key is the English text for "other".
    public static func plural(_ en: String, count: String, one: String, de: Forms, tr: Forms, es: Forms, fr: Forms,
                              ar: Forms) -> Entry {
        Entry(en: en, context: "", count: count, forms: [
            .en: Forms(one: one, other: en), .de: de, .tr: tr, .es: es, .fr: fr, .ar: ar,
        ])
    }

    private init(en: String, context: String, count: String?, forms: [UILanguage: Forms]) {
        self.en = en
        self.context = context
        self.count = count
        self.forms = forms
    }

    var id: String { Catalog.id(en, context) }

    public func forms(in language: UILanguage) -> Forms? { forms[language] }

    func without(_ language: UILanguage) -> Entry {
        Entry(en: en, context: context, count: count, forms: forms.filter { $0.key != language })
    }
}

/// The plural forms of one message in one language (Unicode CLDR categories).
public struct Forms: Sendable {
    public var zero, one, two, few, many: String?
    public var other: String

    public init(zero: String? = nil, one: String? = nil, two: String? = nil, few: String? = nil, many: String? = nil,
                other: String) {
        (self.zero, self.one, self.two, self.few, self.many, self.other) = (zero, one, two, few, many, other)
    }

    /// Every form that is written, for checks.
    public var all: [String] { [zero, one, two, few, many, other].compactMap { $0 } }

    func form(_ category: PluralCategory) -> String {
        let found: String? = switch category {
        case .zero: zero
        case .one: one
        case .two: two
        case .few: few
        case .many: many
        case .other: other
        }
        return found ?? other
    }
}

public enum PluralCategory: String, CaseIterable, Sendable {
    case zero, one, two, few, many, other

    /// The CLDR rule for whole numbers. Foundation applies these rules only
    /// to compiled string resources, which this package has none of.
    public init(_ number: Int, in language: UILanguage) {
        let n = number.magnitude
        switch language {
        case .en, .de, .tr: self = n == 1 ? .one : .other
        case .es: self = n == 1 ? .one : n != 0 && n % 1_000_000 == 0 ? .many : .other
        case .fr: self = n <= 1 ? .one : n % 1_000_000 == 0 ? .many : .other
        case .ar:
            switch (n, n % 100) {
            case (0, _): self = .zero
            case (1, _): self = .one
            case (2, _): self = .two
            case (_, 3...10): self = .few
            case (_, 11...99): self = .many
            default: self = .other
            }
        }
    }

    /// The categories a language uses for the counts this app shows (below a million).
    public static func used(in language: UILanguage) -> [PluralCategory] {
        language == .ar ? allCases : [.one, .other]
    }
}

/// Every message of the app. Plain Swift, not a resource bundle: the app is
/// built with the Command Line Tools (no string catalog compiler), and the
/// headless client and the tests read the same words without a bundle.
public struct Catalog: Sendable {
    private let entries: [String: Entry]

    public init(_ entries: [Entry]) {
        self.entries = Dictionary(entries.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
    }

    public static let shared = Catalog(all)

    /// One list per part of the app, each in its own file.
    public static let all: [Entry] = general + settings + voice + popover + history + onboarding + agents + notices
        + privacy + brain + overlay

    static func id(_ en: String, _ context: String) -> String { context.isEmpty ? en : context + "\u{4}" + en }

    public func entry(_ en: String, context: String = "") -> Entry? { entries[Self.id(en, context)] }

    /// The words for a message, before its values go in. A message without a
    /// translation is shown in English; the language itself stays as it is.
    func template(for message: Message, in language: UILanguage) -> String {
        guard let entry = entry(message.key, context: message.context) else { return message.key }
        let translated = entry.forms(in: language)
        let forms = translated ?? entry.forms(in: .en)
        guard let count = entry.count, case .int(let n)? = message.values[count] else { return forms?.other ?? message.key }
        return forms?.form(PluralCategory(n, in: translated == nil ? .en : language)) ?? message.key
    }

    /// This catalog with one translation missing (tests of the fallback).
    public func removing(_ en: String, in language: UILanguage) -> Catalog {
        Catalog(entries.values.map { $0.en == en ? $0.without(language) : $0 })
    }
}
