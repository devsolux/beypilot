import BeypilotCore
import Foundation

/// Takes one release out of CHANGELOG.md. Foundation's Markdown parser finds
/// the headings, so text that only looks like one (in a code block or a
/// quotation) never starts or ends a section.
enum Changelog {
    enum Problem: Error, Equatable, CustomStringConvertible {
        case unreadable, missing(String), repeated(String), empty(String)

        var description: String {
            switch self {
            case .unreadable: "the changelog is not readable Markdown"
            case .missing(let v): "the changelog has no section ## [\(v)]"
            case .repeated(let v): "the changelog has more than one section ## [\(v)]"
            case .empty(let v): "the section ## [\(v)] of the changelog is empty"
            }
        }
    }

    /// The notes under the level-two heading that names exactly `version`,
    /// up to the next heading of level one or two.
    static func notes(for version: String, in markdown: String) throws -> ReleaseNotes {
        let options = AttributedString.MarkdownParsingOptions(interpretedSyntax: .full, failurePolicy: .throwError)
        guard let text = try? AttributedString(markdown: markdown, options: options) else { throw Problem.unreadable }
        var found: [(date: String?, leaves: [Leaf])] = []
        var inside = false
        for leaf in leaves(text) {
            if let level = leaf.sectionLevel {
                let heading = level == 2 ? release(leaf.text) : nil
                inside = heading?.version == version
                if inside { found.append((heading?.date, [])) }
            } else if inside {
                found[found.count - 1].leaves.append(leaf)
            }
        }
        guard let match = found.first else { throw Problem.missing(version) }
        guard found.count == 1 else { throw Problem.repeated(version) }
        let blocks = blocks(match.leaves)
        guard blocks.contains(where: { $0.kind != .heading }) else { throw Problem.empty(version) }
        return ReleaseNotes(version: version, date: match.date, blocks: blocks)
    }

    /// "[1.9.0] - 2026-01-02" or "1.9.0 - 2026-01-02": the parser drops the
    /// brackets when the file defines a link for them. A date that is no real
    /// day counts as none.
    static func release(_ heading: String) -> (version: String, date: String?)? {
        guard let m = heading.wholeMatch(of: #/\s*(?:\[([^\[\]\s]+)\]|([^\[\]\s]+))(?:\s+(.*))?/#),
              let version = m.1 ?? m.2 else { return nil }
        let date = m.3?.firstMatch(of: #/\b\d{4}-\d{2}-\d{2}\b/#).map { String($0.output) }
        return (String(version), date.flatMap { ReleaseNotes.day($0) == nil ? nil : $0 })
    }

    // MARK: Blocks

    /// One block of the document (a heading, a paragraph, a code block) with
    /// what it is inside of, innermost first.
    private struct Leaf {
        let intents: [PresentationIntent.IntentType]
        var spans: [ReleaseNotes.Span] = []

        var text: String { spans.map(\.text).joined() }

        /// 1 or 2 for a heading that ends a section: one inside a quotation or a list does not.
        var sectionLevel: Int? {
            guard intents.count == 1, case .header(let level) = intents[0].kind, level <= 2 else { return nil }
            return level
        }
    }

    private static func leaves(_ text: AttributedString) -> [Leaf] {
        var out: [Leaf] = []
        for run in text.runs {
            let inline = run.inlinePresentationIntent ?? []
            // Without an intent it is a block of HTML.
            guard let intents = run.presentationIntent?.components, let leaf = intents.first,
                  inline.isDisjoint(with: [.inlineHTML, .blockHTML]) else { continue }
            if case .thematicBreak = leaf.kind { continue }
            if out.last?.intents.first?.identity != leaf.identity { out.append(Leaf(intents: intents)) }
            // Only the words and their style: a link's address and an image's source stay behind.
            let span = ReleaseNotes.Span(String(text[run.range].characters), styles(inline))
            if let last = out[out.count - 1].spans.last, last.styles == span.styles {
                out[out.count - 1].spans[out[out.count - 1].spans.count - 1].text += span.text
            } else {
                out[out.count - 1].spans.append(span)
            }
        }
        return out
    }

    private static func styles(_ intent: InlinePresentationIntent) -> [ReleaseNotes.Style] {
        let all: [(InlinePresentationIntent, ReleaseNotes.Style)] = [
            (.stronglyEmphasized, .strong), (.emphasized, .emphasis), (.code, .code), (.strikethrough, .strikethrough),
        ]
        return all.filter { intent.contains($0.0) }.map(\.1)
    }

    private static func blocks(_ leaves: [Leaf]) -> [ReleaseNotes.Block] {
        var marked: Set<Int> = []  // list items that have their marker
        return leaves.compactMap { leaf in
            var kind = ReleaseNotes.Block.Kind.text
            var depth = 0
            var marker: String?
            for (i, intent) in leaf.intents.enumerated() {
                switch intent.kind {
                case .header: kind = .heading
                case .codeBlock: kind = .code
                case .blockQuote: depth += 1
                case .listItem(let ordinal):
                    depth += 1
                    guard marked.insert(intent.identity).inserted, marker == nil else { continue }
                    if i + 1 < leaf.intents.count, case .orderedList = leaf.intents[i + 1].kind {
                        marker = "\(ordinal)."
                    } else {
                        marker = "•"
                    }
                default: break
                }
            }
            var spans = leaf.spans
            if kind == .code, let last = spans.indices.last, spans[last].text.hasSuffix("\n") { spans[last].text.removeLast() }
            let block = ReleaseNotes.Block(kind, depth: depth, marker: marker, spans)
            return block.text.contains { !$0.isWhitespace } ? block : nil
        }
    }
}
