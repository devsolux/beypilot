import Foundation

/// The brain and its tools speak English on the wire (logs, tests and other
/// clients read the same words). The app translates the sentences it knows
/// (`Catalog.brain`) when it shows them; any other text, such as a model's
/// own words, stays exactly as it came.
extension Message {
    public init(english text: String) {
        self = BrainWords.message(for: text)
    }
}

enum BrainWords {
    /// Values that are sentences of the brain themselves.
    static let nested: Set<String> = ["why", "reason", "hint", "step"]
    /// Values that read left to right in every language.
    static let codes: Set<String> = ["path", "url", "command", "spec", "env", "version", "code", "file", "folder", "address"]

    private struct Template {
        let key: String
        let names: [String]
        let pattern: NSRegularExpression
    }

    private static let exact = Set(Catalog.brain.map(\.en).filter { !$0.contains("{") })

    /// Every English form with the key it stands for: the brain writes "1
    /// turn" and "2 turns".
    private static let written: [(text: String, key: String)] = Catalog.brain
        .filter { $0.en.contains("{") }
        .flatMap { entry in (entry.forms(in: .en)?.all ?? [entry.en]).map { ($0, entry.en) } }

    /// A template that starts with a reason only adds a remark to it, so it
    /// comes before the ones that know the reason. Then the most literal one
    /// first: a general one ("Task failed: {reason}") never takes a text a
    /// closer one knows.
    private static let templates: [Template] = written
        .sorted { rank($0.text) > rank($1.text) }
        .compactMap { text, key in
            var names: [String] = []
            var pattern = Message.fill(NSRegularExpression.escapedPattern(for: text)
                .replacingOccurrences(of: "\\{", with: "{").replacingOccurrences(of: "\\}", with: "}")) { name in
                names.append(name)
                return name == "n" ? "([0-9]+)" : "(.+?)"
            }
            // The brain cuts a long message, and then the last bracket is missing.
            if text.hasSuffix("{error})") { pattern += "?" }
            guard let r = try? NSRegularExpression(pattern: "\\A" + pattern + "\\z", options: .dotMatchesLineSeparators)
            else { return nil }
            return Template(key: key, names: names, pattern: r)
        }

    private static func rank(_ text: String) -> Int {
        text.hasPrefix("{reason}") ? .max : Message.fill(text) { _ in "" }.count
    }

    /// Longer texts are answers, not one of the sentences above.
    private static let longest = 1_000

    static func message(for text: String) -> Message {
        if exact.contains(text) { return Message(text) }
        guard text.utf16.count <= longest else { return Message(verbatim: text) }
        let whole = NSRange(text.startIndex..., in: text)
        for t in templates {
            guard let m = t.pattern.firstMatch(in: text, range: whole) else { continue }
            var values: [String: Message.Value] = [:]
            for (i, name) in t.names.enumerated() {
                guard let r = Range(m.range(at: i + 1), in: text) else { continue }
                values[name] = value(String(text[r]), named: name)
            }
            return Message(t.key, values)
        }
        return Message(verbatim: text)
    }

    private static func value(_ s: String, named name: String) -> Message.Value {
        if name == "n" { return Int(s).map { .int($0) } ?? .text(s) }
        if nested.contains(name) { return .message(message(for: s)) }
        return codes.contains(name) ? .code(s) : .text(s)
    }
}
