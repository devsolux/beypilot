import Foundation
import Testing
@testable import BeypilotCore

/// The six translations are complete, fit their sentences and keep the form of address.
@Suite struct CatalogTests {
    private static let translations = UILanguage.allCases.filter { $0 != .en }

    /// Every written text of one language with the entry it belongs to.
    private func texts(_ language: UILanguage) -> [(entry: Entry, text: String)] {
        Catalog.all.flatMap { e in (e.forms(in: language)?.all ?? []).map { (e, $0) } }
    }

    private func matches(_ pattern: String, _ text: String) -> Bool {
        text.range(of: pattern, options: .regularExpression) != nil
    }

    @Test func everyMessageIsInEveryLanguage() {
        #expect(Catalog.all.count > 700)
        for language in UILanguage.allCases {
            for entry in Catalog.all {
                let forms = entry.forms(in: language)
                #expect(forms != nil && !forms!.all.contains { $0.trimmingCharacters(in: .whitespaces).isEmpty }, "\(language): \(entry.en)")
            }
        }
    }

    /// One English text in two lists has one translation.
    @Test func aRepeatedMessageIsTranslatedTheSame() {
        for (_, same) in Dictionary(grouping: Catalog.all, by: \.id) where same.count > 1 {
            for language in Self.translations {
                #expect(Set(same.map { $0.forms(in: language)?.other }).count == 1, "\(language): \(same[0].en)")
            }
        }
    }

    @Test func placeholdersAreTheSameInEveryLanguage() {
        for entry in Catalog.all {
            let want = Set(Message.placeholders(in: entry.en))
            for language in UILanguage.allCases {
                for text in entry.forms(in: language)?.all ?? [] {
                    var got = Set(Message.placeholders(in: text))
                    // "One step" and the Arabic dual say the number in words.
                    if let count = entry.count, text != entry.forms(in: language)?.other { got.insert(count) }
                    #expect(got == want, "\(language): \(text)")
                }
            }
        }
    }

    @Test func aCountHasEveryPluralFormOfItsLanguage() {
        let counted = Catalog.all.filter { $0.count != nil }
        #expect(!counted.isEmpty)
        for entry in counted {
            for language in UILanguage.allCases {
                guard let f = entry.forms(in: language) else { continue }
                let written: [PluralCategory: String?] = [.zero: f.zero, .one: f.one, .two: f.two, .few: f.few, .many: f.many,
                                                          .other: f.other]
                for category in PluralCategory.used(in: language) {
                    #expect(written[category]! != nil, "\(language) \(category): \(entry.en)")
                }
            }
        }
    }

    /// A sentence stays a sentence and a label stays a label. The French
    /// abbreviations of "Page up" and "Page down" end with their own full stop.
    @Test func fullStopsMatchTheEnglish() {
        for language in Self.translations {
            for (entry, text) in texts(language) where !text.hasSuffix("préc.") && !text.hasSuffix("suiv.") {
                #expect(text.hasSuffix(".") == entry.en.hasSuffix("."), "\(language): \(text)")
            }
        }
    }

    // MARK: Form of address

    @Test func germanSaysDu() {
        for (_, text) in texts(.de) {
            #expect(!matches(#"\b(Sie|Ihnen|Ihr|Ihre|Ihren|Ihrem|Ihrer|Ihres)\b"#, text), "\(text)")
        }
        #expect(texts(.de).contains { matches(#"\b(du|dich|dir|dein\w*)\b"#, $0.text) })
    }

    @Test func turkishSaysSen() {
        let plural = #"\b(siz|sizi|size|sizin|sizde|sizden)\b|\w(ınız|iniz|unuz|ünüz)\b"#
        let commands = #"\b(\w+ (edin|verin)|seçin|açın|kapatın|deneyin|yazın|girin|basın|tıklayın|ekleyin|kaydedin|bekleyin|kullanın|söyleyin|konuşun|gidin|bakın|silin|indirin|yükleyin|başlatın|durdurun|değiştirin)\b"#
        for (_, text) in texts(.tr) {
            let lower = Message.fill(text) { _ in "x" }.lowercased(with: Locale(identifier: "tr_TR"))
            #expect(!matches(plural, lower) && !matches(commands, lower), "\(text)")
        }
    }

    @Test func spanishSaysTúAsInSpain() {
        // A capital starts a command here; "hasta que vuelva" is no form of address.
        let formal = #"\b([Uu]sted(es)?|Elija|Seleccione|Abra|Introduzca|Pulse|Escriba|Haga|Compruebe|Inténtelo|Vuelva|Permita|Añada)\b"#
        let elsewhere = #"(?i)\b(computadora|celular|mouse|presiona|ingresa|vos|tenés)\b"#
        for (_, text) in texts(.es) { #expect(!matches(formal, text) && !matches(elsewhere, text), "\(text)") }
    }

    @Test func frenchSaysVous() {
        for (_, text) in texts(.fr) {
            #expect(!matches(#"(?i)\b(tu|toi|ton|ta|tes|te)\b|(?i)\bt[’'][aeéiouyh]"#, text), "\(text)")
        }
        #expect(texts(.fr).contains { matches(#"\bvous\b"#, $0.text) })
    }

    @Test func arabicIsWrittenInArabic() {
        for (entry, text) in texts(.ar)
        where matches(#"[a-z]{4}"#, Message.fill(entry.en) { _ in "" }.replacingOccurrences(of: "Beypilot", with: "")) {
            #expect(Bidi.hasRightToLeft(text) || text == entry.en, "\(text)")
        }
    }

    /// The exact wording the translation guide asks for in Settings.
    @Test func automaticIsTranslated() throws {
        let entry = try #require(Catalog.shared.entry("Automatic"))
        #expect(Set(UILanguage.allCases.compactMap { entry.forms(in: $0)?.other }).count >= 5)
    }

    // MARK: Sizes

    /// The label beside the pointer holds 40 characters in every language.
    @Test func shortCompanionTextsFitInEveryLanguage() {
        let long = String(repeating: "long ", count: 30)
        let codes = ["timeout", "stuck", "max_turns", "unverified", "instant", "insert", "agent_acting", "acting_lock", "audio",
                     "capture_start", "task"]
        var short = codes.map { CompanionNotice.error(code: $0, message: long).short }
        short += ["401", "429", "timed out", "connection"].map { CompanionNotice.error(code: "task", message: "\($0) \(long)").short }
        short += [CompanionNotice.reconnected.short, CompanionNotice.gaveUp(reason: Message("stopped"), tries: 5).short,
                  CompanionNotice.reconnecting(reason: Message("stopped"), attempt: 1, of: 5).short,
                  CompanionNotice.liveRefused(model: nil, whisperServer: false).short]
        short += LocalSpeechModel.all.map { CompanionNotice.liveRefused(model: $0, whisperServer: false).short }
        // The brain's own short errors are shown beside the pointer as they are. A next step only follows an error.
        short += Catalog.brain.map(\.en)
            .filter { $0.count <= 40 && !$0.contains("{") && $0.first?.isUppercase == true && $0 != CompanionNotice.quotaStep.key }
            .map { Message($0) }
        for language in UILanguage.allCases {
            for m in short {
                let text = m.text(in: language, locale: language.locale(system: Locale(identifier: "en_US")), catalog: .shared)
                #expect(text.filter { !"\u{2066}\u{2068}\u{2069}\u{200F}".contains($0) }.count <= 40, "\(language): \(text)")
            }
        }
    }
}

/// The sources and the catalog name the same messages.
@Suite struct CatalogUseTests {
    static let app = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()

    static let sources: [(name: String, text: String)] = {
        let root = app.appendingPathComponent("Sources")
        let files = FileManager.default.enumerator(at: root, includingPropertiesForKeys: nil)!.compactMap { $0 as? URL }
        return files.filter { $0.pathExtension == "swift" && !$0.path.contains("/Localization/") && !$0.path.contains("/FixtureApp/") }
            .map { url in
                let text = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
                let code = text.split(separator: "\n", omittingEmptySubsequences: false)
                    .filter { !$0.drop { $0 == " " }.hasPrefix("//") }.joined(separator: "\n")
                return (url.lastPathComponent, code)
            }
    }()

    static func unescaped(_ s: Substring) -> String {
        var out = String(s).replacingOccurrences(of: "\\\"", with: "\"").replacingOccurrences(of: "\\n", with: "\n")
        for m in out.matches(of: #/\\u\{([0-9A-Fa-f]+)\}/#).reversed() {
            guard let code = UInt32(m.output.1, radix: 16), let c = Unicode.Scalar(code) else { continue }
            out.replaceSubrange(m.range, with: String(Character(c)))
        }
        return out
    }

    /// Every `L("…")`, `Message("…")` and `Message.split("…")`.
    static let used: [(key: String, file: String)] = sources.flatMap { file in
        file.text.matches(of: #/\b(?:L|Message|Message\.split)\(\s*"((?:\\.|[^"\\\n])*)"/#).map { (unescaped($0.output.1), file.name) }
    }

    @Test func everyMessageInTheSourcesIsInTheCatalog() {
        #expect(Self.sources.count > 50 && Self.used.count > 500)
        let known = Set(Catalog.all.map(\.en))
        // A key of placeholders alone ("{app}, {title}") has no words to translate.
        for (key, file) in Self.used where Message.fill(key, { _ in "" }).contains(where: \.isLetter) {
            #expect(known.contains(key), "\(file): \"\(key)\" has no translations")
        }
    }

    /// `Catalog.brain` holds sentences the brain sends; no source names them.
    @Test func everyMessageInTheCatalogIsUsed() {
        let used = Set(Self.used.map(\.key)), brain = Set(Catalog.brain.map(\.en))
        for entry in Catalog.all where !brain.contains(entry.en) {
            #expect(used.contains(entry.en), "\"\(entry.en)\" is not used any more")
        }
    }

    /// Text on screen comes from the catalog: a literal in a view would stay English.
    @Test func noViewDrawsAnUntranslatedLiteral() {
        let view = #/\b(?:Text|Button|Toggle|Picker|LabeledContent|Label|TextField|SecureField|Section|Menu|Stepper|Link)\(\s*"([^"\n]*)"/#
        let modifier = #/\.(?:help|accessibilityLabel|accessibilityHint|accessibilityValue|navigationTitle|alert|setAccessibilityLabel)\(\s*"([^"\n]*)"/#
        // The app's name and its mark. The two files left out draw a made-up app for screenshots.
        let names: Set = ["Beypilot", "F"]
        for file in Self.sources where !["DemoStage.swift", "DrawShots.swift"].contains(file.name) {
            let found = file.text.matches(of: view).map(\.output.1) + file.text.matches(of: modifier).map(\.output.1)
            for literal in found where !names.contains(String(literal)) {
                let words = literal.replacing(#/\\\([^)]*\)/#, with: "")
                #expect(!words.contains { $0.isLetter }, "\(file.name): \"\(literal)\"")
            }
        }
    }

    /// The reasons behind the default models are sentences from a data file.
    @Test func theReasonsOfTheModelPicksAreTranslated() throws {
        let file = Self.app.deletingLastPathComponent().appendingPathComponent("src/beypilot/model_picks.json")
        func reasons(_ v: Any) -> [String] {
            if let o = v as? [String: Any] { return o.flatMap { $0 == "why" ? [($1 as? String) ?? ""] : reasons($1) } }
            return (v as? [Any])?.flatMap(reasons) ?? []
        }
        for why in reasons(try JSONSerialization.jsonObject(with: Data(contentsOf: file))) where !why.isEmpty {
            #expect(!Message(english: why).isVerbatim, "\(why)")
        }
    }

    // MARK: What macOS shows itself

    @Test func thePermissionReasonsAreInEveryLanguage() throws {
        let resources = Self.app.appendingPathComponent("Resources")
        let plist = try #require(NSDictionary(contentsOf: resources.appendingPathComponent("Beypilot-Info.plist")) as? [String: Any])
        #expect(plist["CFBundleLocalizations"] as? [String] == UILanguage.allCases.map(\.rawValue))
        #expect(plist["CFBundleDevelopmentRegion"] as? String == "en")
        let reasons = plist.filter { $0.key.hasSuffix("UsageDescription") }.compactMapValues { $0 as? String }
        #expect(reasons.count == 5)
        for language in UILanguage.allCases {
            let file = resources.appendingPathComponent("\(language.rawValue).lproj/InfoPlist.strings")
            let strings = try #require(NSDictionary(contentsOf: file) as? [String: String], "\(language)")
            #expect(Set(strings.keys) == Set(reasons.keys), "\(language)")
            #expect((strings == reasons) == (language == .en), "\(language)")
        }
        let script = try String(contentsOf: Self.app.appendingPathComponent("scripts/bundle.sh"), encoding: .utf8)
        #expect(script.contains("cp -R Resources/*.lproj"))
    }
}
