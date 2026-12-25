import Foundation

/// The six languages of the Mac app's interface, in the order Settings lists
/// them. English is the fallback. This is not the language people speak to
/// Beypilot in: that is `BrainLaunch.Voice`, a separate setting.
public enum UILanguage: String, CaseIterable, Identifiable, Sendable {
    case en, de, tr, es, fr, ar

    public var id: String { rawValue }

    /// The language's own name, the same in every interface language.
    public var nativeName: String {
        switch self {
        case .en: return "English"
        case .de: return "Deutsch"
        case .tr: return "Türkçe"
        case .es: return "Español (España)"
        case .fr: return "Français"
        case .ar: return "العربية"
        }
    }

    /// The name inside an interface in `language`, kept in its own direction.
    public func nativeName(shownIn language: UILanguage) -> String { Bidi.isolated(nativeName, in: language) }

    public var isRightToLeft: Bool { self == .ar }

    /// The supported language a locale tag asks for ("de-AT" and "DE_at" are
    /// German, "ar-Arab-EG" is Arabic); nil for a malformed tag or a language
    /// the app does not have.
    public init?(tag: String) {
        guard tag.wholeMatch(of: #/[A-Za-z]{2,8}([-_][A-Za-z0-9]{1,8})*/#) != nil,
              let code = Locale.Language(identifier: tag).languageCode?.identifier,
              let match = UILanguage(rawValue: code.lowercased()) else { return nil }
        self = match
    }

    /// Dates and numbers: this language with the region set on the Mac, so
    /// changing the language keeps the region's formats. Spanish is always
    /// Spanish from Spain.
    public func locale(system: Locale = .current) -> Locale {
        if self == .es { return Locale(identifier: "es_ES") }
        if system.language.languageCode?.identifier == rawValue { return system }
        guard let region = system.region?.identifier else { return Locale(identifier: rawValue) }
        return Locale(identifier: "\(rawValue)_\(region)")
    }
}

/// What the user chose in Settings, kept apart from the language in use: a
/// detected language is never stored as a choice.
public enum LanguagePreference: Hashable, Sendable {
    case automatic
    case fixed(UILanguage)

    public static let defaultsKey = "uiLanguage"

    /// Anything but one of the six ids (no value, another type, an unknown id) is Automatic.
    public init(stored: Any?) {
        self = (stored as? String).flatMap(UILanguage.init(rawValue:)).map(LanguagePreference.fixed) ?? .automatic
    }

    public static func load(from d: UserDefaults) -> LanguagePreference {
        LanguagePreference(stored: d.object(forKey: defaultsKey))
    }

    /// Automatic removes the choice. False when the value did not reach the
    /// settings (a managed value wins, or the file cannot be written).
    public func save(to d: UserDefaults) -> Bool {
        switch self {
        case .automatic: d.removeObject(forKey: Self.defaultsKey)
        case .fixed(let language): d.set(language.rawValue, forKey: Self.defaultsKey)
        }
        return d.synchronize() && Self.load(from: d) == self
    }

    /// The one rule for the interface language: a choice wins; else the first
    /// of the Mac's preferred languages the app has; else English.
    public func effective(preferred: [String]) -> UILanguage {
        switch self {
        case .fixed(let language): return language
        case .automatic: return preferred.lazy.compactMap(UILanguage.init(tag:)).first ?? .en
        }
    }

    /// The Mac's preferred languages, most wanted first (also what is set for
    /// this app alone in System Settings); its one locale when there is no list.
    public static func systemLanguages() -> [String] {
        let list = Locale.preferredLanguages
        return list.isEmpty ? [Locale.current.identifier(.bcp47)] : list
    }
}
