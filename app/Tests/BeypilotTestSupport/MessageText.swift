import BeypilotCore

// Tests read the English of a `Message`, so they compare it with plain
// strings: `#expect(notice.short == "Back online")`.

extension Message: @retroactive ExpressibleByUnicodeScalarLiteral {}
extension Message: @retroactive ExpressibleByExtendedGraphemeClusterLiteral {}
extension Message: @retroactive ExpressibleByStringLiteral {
    /// The same as `Message("…")` in the sources, which Swift reads as this literal once the conformance exists.
    public init(stringLiteral value: String) { self.init(value, [:]) }
}

public func == (lhs: Message, rhs: String) -> Bool { lhs.english == rhs }
public func != (lhs: Message, rhs: String) -> Bool { lhs.english != rhs }
public func == (lhs: String, rhs: Message) -> Bool { lhs == rhs.english }
public func != (lhs: String, rhs: Message) -> Bool { lhs != rhs.english }
public func == (lhs: [Message], rhs: [String]) -> Bool { lhs.map(\.english) == rhs }
public func == (lhs: Message?, rhs: String) -> Bool { lhs?.english == rhs }
public func != (lhs: Message?, rhs: String) -> Bool { lhs?.english != rhs }

extension Message {
    public var count: Int { english.count }
    public func contains(_ part: String) -> Bool { english.contains(part) }
    public func hasPrefix(_ part: String) -> Bool { english.hasPrefix(part) }
    public func hasSuffix(_ part: String) -> Bool { english.hasSuffix(part) }
}
