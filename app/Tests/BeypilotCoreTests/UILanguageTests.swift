import Foundation
import Testing
@testable import BeypilotCore

/// Which language the app shows, and how a choice is kept.
@Suite struct UILanguageTests {
    private func shown(_ preferred: [String], stored: Any? = nil) -> UILanguage {
        LanguagePreference(stored: stored).effective(preferred: preferred)
    }

    @Test func automaticTakesTheFirstPreferredLanguageTheAppHas() {
        #expect(shown(["it-IT", "de-AT", "fr-FR"]) == .de)
        #expect(shown(["es-MX"]) == .es)
        #expect(shown(["ar-EG"]) == .ar && UILanguage.ar.isRightToLeft)
        #expect(shown(["en-GB", "de-DE"]) == .en, "English is a language of the app, not only the fallback")
    }

    @Test func automaticFallsBackToEnglish() {
        #expect(shown([]) == .en)
        #expect(shown(["it-IT", "ja-JP", "pt-BR"]) == .en)
        #expect(shown(["", "-", "de DE", "français", "1", "x"]) == .en, "malformed tags are skipped")
    }

    @Test func tagsMatchWhateverTheirCaseRegionOrScript() {
        for (tag, want) in [("DE", .de), ("de_CH", .de), ("de-Latn-AT", .de), ("TR-tr", .tr), ("es-419", .es), ("fr-CA", .fr),
                            ("ar-Arab-EG", .ar), ("ar_SA", .ar), ("en-US-posix", .en)] as [(String, UILanguage)] {
            #expect(UILanguage(tag: tag) == want, "\(tag)")
        }
        // A longer code that only starts like a language of the app is another language.
        for tag in ["den", "arn", "enm", "fro", "it", "de--DE", "de-", "de/DE", "../de"] {
            #expect(UILanguage(tag: tag) == nil, "\(tag)")
        }
    }

    @Test func aChoiceWinsAndAnInvalidOneIsAutomatic() {
        #expect(shown(["de-DE"], stored: "en") == .en, "an explicit English stays English")
        for bad in ["klingon", "", "DE", "de-DE", 7, ["fr"], Data([1])] as [Any] {
            #expect(LanguagePreference(stored: bad) == .automatic, "\(bad)")
            #expect(shown(["tr-TR"], stored: bad) == .tr)
        }
    }

    @Test func aChoiceSurvivesARestartAndAutomaticStoresNothing() throws {
        let suite = "com.devsolux.beypilot.language-tests.choice"
        let d = try #require(UserDefaults(suiteName: suite))
        d.removePersistentDomain(forName: suite)
        defer { d.removePersistentDomain(forName: suite) }
        #expect(LanguagePreference.load(from: d) == .automatic)
        for language in UILanguage.allCases {
            #expect(LanguagePreference.fixed(language).save(to: d))
            #expect(LanguagePreference.load(from: d) == .fixed(language))
        }
        #expect(LanguagePreference.automatic.save(to: d))
        #expect(d.object(forKey: LanguagePreference.defaultsKey) == nil)
        #expect(LanguagePreference.load(from: d) == .automatic)
    }

    @Test func aSaveThatDoesNotArriveIsReported() throws {
        final class Stuck: UserDefaults {
            override func set(_ value: Any?, forKey key: String) {}
            override func removeObject(forKey key: String) {}
        }
        let suite = "com.devsolux.beypilot.language-tests.stuck"
        let d = try #require(Stuck(suiteName: suite))
        #expect(!LanguagePreference.fixed(.fr).save(to: d))
    }

    @Test func nativeNamesAreTheSameInEveryLanguage() {
        #expect(UILanguage.allCases.map(\.rawValue) == ["en", "de", "tr", "es", "fr", "ar"])
        #expect(UILanguage.allCases.map(\.nativeName)
            == ["English", "Deutsch", "Türkçe", "Español (España)", "Français", "العربية"])
        let marks = CharacterSet(charactersIn: "\u{2066}\u{2067}\u{2068}\u{2069}")
        for language in UILanguage.allCases {
            for ui in UILanguage.allCases {
                #expect(language.nativeName(shownIn: ui).trimmingCharacters(in: marks) == language.nativeName)
            }
        }
        #expect(UILanguage.allCases.filter(\.isRightToLeft) == [.ar])
    }

    /// Changing the language keeps the region's formats; Spanish is Spain's.
    @Test func formatsFollowTheLanguageAndKeepTheRegion() {
        let swiss = Locale(identifier: "en_CH")
        #expect(UILanguage.de.locale(system: swiss).identifier == "de_CH")
        #expect(UILanguage.en.locale(system: swiss).identifier == "en_CH")
        #expect(UILanguage.es.locale(system: Locale(identifier: "es_MX")).identifier == "es_ES")
        #expect(UILanguage.tr.locale(system: Locale(identifier: "tr")).identifier == "tr")
    }
}

/// How a message becomes words.
@Suite struct MessageTests {
    private func words(_ m: Message, _ language: UILanguage, _ locale: String, _ catalog: Catalog = .shared) -> String {
        m.text(in: language, locale: Locale(identifier: locale), catalog: catalog)
    }

    /// CLDR's rules for whole numbers, one sample per category and its edges.
    @Test func pluralCategories() {
        func categories(_ language: UILanguage, _ numbers: [Int]) -> [PluralCategory] {
            numbers.map { PluralCategory($0, in: language) }
        }
        for language in [UILanguage.en, .de, .tr, .es] {
            #expect(categories(language, [0, 1, 2, 11]) == [.other, .one, .other, .other], "\(language)")
        }
        #expect(categories(.fr, [0, 1, 2, 1_000_000]) == [.one, .one, .other, .many])
        #expect(categories(.es, [1_000_000, 1_000_001]) == [.many, .other])
        #expect(categories(.ar, [0, 1, 2, 3, 10, 11, 99, 100, 102, 103, 111, 200])
            == [.zero, .one, .two, .few, .few, .many, .many, .other, .other, .few, .many, .other])
    }

    @Test func aCountPicksItsForm() throws {
        let entry = try #require(Catalog.all.first { $0.count != nil })
        let count = try #require(entry.count)
        for language in UILanguage.allCases {
            let forms = try #require(entry.forms(in: language))
            for n in [0, 1, 2, 5, 40, 100] {
                let template = Catalog.shared.template(for: Message(entry.en, [count: .int(n)]), in: language)
                #expect(template == forms.form(PluralCategory(n, in: language)), "\(language) \(n)")
            }
        }
    }

    @Test func aMissingTranslationFallsBackForThatMessageOnly() {
        let catalog = Catalog.shared.removing("Behaviour", in: .ar)
        #expect(words("Behaviour", .ar, "ar_EG", catalog) == "Behaviour")
        #expect(words("Settings", .ar, "ar_EG", catalog) == words("Settings", .ar, "ar_EG"))
        #expect(Bidi.hasRightToLeft(words("Settings", .ar, "ar_EG", catalog)))
        #expect(words("Behaviour", .de, "de_DE", catalog) == words("Behaviour", .de, "de_DE"))
    }

    /// The English form is picked by English rules when Arabic has none.
    @Test func aMissingPluralFallsBackByEnglishRules() throws {
        let entry = try #require(Catalog.all.first { $0.count != nil })
        let count = try #require(entry.count)
        let catalog = Catalog.shared.removing(entry.en, in: .ar)
        let one = Message(entry.en, [count: .int(1)])
        #expect(catalog.template(for: one, in: .ar) == entry.forms(in: .en)?.one)
    }

    @Test func anUnknownMessageIsShownAsItIs() {
        #expect(words(Message("Not in the catalog {a}", ["a": .int(3)]), .fr, "fr_FR") == "Not in the catalog 3")
        #expect(words(Message(verbatim: "Settings"), .fr, "fr_FR") == "Settings", "a model's words are never translated")
    }

    /// A value that looks like a placeholder is not filled in again.
    @Test func valuesAreNeverReadAsTemplates() {
        let m = Message("Not in the catalog {a} {b}", ["a": .text("{b}"), "b": .text("x")])
        #expect(words(m, .en, "en_US") == "Not in the catalog {b} x")
    }

    @Test func listsAndNumbersFollowTheLanguage() {
        let list = Message("{names}", ["names": .list([.text("A"), .text("B"), .text("C")])])
        #expect(words(list, .en, "en_US") == "A, B and C")
        #expect(words(list, .de, "de_DE") == "A, B und C")
        #expect(words(list, .es, "es_ES") == "A, B y C")
        #expect(words(list, .tr, "tr_TR") == "A, B ve C")
        let number = Message("{n}", ["n": .decimal(1234.5, places: 1)])
        #expect(words(number, .en, "en_US") == "1,234.5")
        #expect(words(number, .de, "de_DE") == "1.234,5")
    }

    @Test func mixedDirectionsAreIsolatedInArabic() {
        let m = Message("Not in the catalog {path} {name}", ["path": .code("~/.beypilot"), "name": .text("Safari")])
        #expect(words(m, .ar, "ar_EG").contains("\u{2066}~/.beypilot\u{2069} \u{2068}Safari\u{2069}"))
        #expect(words(m, .en, "en_US") == "Not in the catalog ~/.beypilot Safari")
        // An Arabic name inside an English sentence is isolated too.
        #expect(Bidi.isolated("مرحبا", in: .en) == "\u{2068}مرحبا\u{2069}")
        // An Arabic sentence that starts with a Latin name still reads from the right.
        #expect(Bidi.paragraph("Beypilot يعمل") == "\u{200F}Beypilot يعمل")
        #expect(Bidi.paragraph("يعمل Beypilot") == "يعمل Beypilot")
    }

    /// A stored message follows the language; English stays the same for logs.
    @Test func aStoredMessageFollowsTheLanguage() {
        let box = LanguageBox(.en)
        UIText.$box.withValue(box) {
            let note = Message("Settings")
            #expect(note.text == "Settings")
            box.show(.de, locale: Locale(identifier: "de_DE"))
            #expect(note.text == "Einstellungen")
            #expect(L("Settings") == "Einstellungen")
            #expect(note.english == "Settings")
            box.show(.en, locale: Locale(identifier: "en_US"))
            #expect(note.text == "Settings")
        }
        #expect(UIText.language == .en, "other tests keep their own language")
    }
}

private extension MessageTests {
    func words(_ key: String, _ language: UILanguage, _ locale: String, _ catalog: Catalog = .shared) -> String {
        words(Message(key), language, locale, catalog)
    }
}
