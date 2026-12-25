import Foundation

/// What the companion says when something goes wrong, in two sizes: a plain
/// line that fits the 40-character overlay label, and the full reason for the
/// answer card. Pure, so every message is testable without a window.
public struct CompanionNotice: Equatable, Sendable {
    /// The overlay label's limit, in characters.
    public static let limit = 40

    /// Plain words for the label, at most `limit` characters in every
    /// language. Text that is not the app's own is cut to fit, never mid-word.
    public let short: Message
    /// Everything we know, for the answer card.
    public let full: Message

    public init(short: Message, full: Message) {
        self.short = short.isVerbatim ? Message(verbatim: Self.fit(short.key)) : short
        self.full = full
    }

    /// `text` on one line within `limit` characters: whole words, then "…".
    public static func fit(_ text: String, limit: Int = limit) -> String {
        let one = text.split(whereSeparator: \.isNewline).joined(separator: " ")
            .split(separator: " ", omittingEmptySubsequences: true).joined(separator: " ")
        guard one.count > limit else { return one }
        var out = ""
        for word in one.split(separator: " ") {
            let next = out.isEmpty ? String(word) : out + " " + word
            if next.count > limit - 1 { break }
            out = next
        }
        if out.isEmpty { out = String(one.prefix(limit - 1)) }  // one long word
        while let last = out.last, ",;:-".contains(last) { out.removeLast() }
        return out + "…"
    }

    // MARK: - Errors from the brain (`error` events)

    /// A plain line for an `error` event. Short messages pass as they are;
    /// long ones get a plain summary by code, and the card keeps the message.
    public static func error(code: String, message: String) -> CompanionNotice {
        let msg = message.trimmingCharacters(in: .whitespacesAndNewlines)
        let said = Message(english: msg)
        if msg.count <= limit, !msg.isEmpty { return CompanionNotice(short: said, full: withNextStep(said, code: code)) }
        let lower = msg.lowercased()
        let short: Message
        switch code {
        case "timeout":
            short = Message("Took too long, so I stopped")
        case "stuck":
            short = Message("Stuck on the same step, so I stopped")
        case "max_turns":
            short = Message("Ran out of steps before finishing")
        case "unverified":
            short = Message("Done, but I could not confirm it")
        case "instant":
            short = Message("That command did not run")
        case "insert":
            short = Message("Insert did not run")
        case "agent_acting":
            short = Message("Another agent is acting")
        case "acting_lock":
            short = Message("Cannot create the acting lock")
        case "audio", "audio_busy", "audio_empty":
            short = Message("I could not hear that")
        case "capture_start":
            short = Message("Screen capture stopped")
        default:
            short = modelProblem(lower)?.short ?? Message("That did not work")
        }
        return CompanionNotice(short: short, full: withNextStep(msg.isEmpty ? short : said, code: code))
    }

    /// The next step for each model failure, in the words the brain uses
    /// (providers/base.py `next_step`).
    static let keyStep = Message("Re-enter the key in Settings > Models.")
    static let quotaStep = Message("Wait a minute or pick another model.")
    static let slowStep = Message("Try again, or pick a faster model.")
    static let networkStep = Message("Check your connection or proxy, then try again.")

    static func modelProblem(_ lower: String) -> (short: Message, step: Message)? {
        if lower.contains("401") || lower.contains("403") || lower.contains("api key") || lower.contains("unauthorized") {
            return (Message("The model refused the key"), keyStep)
        } else if lower.contains("429") || lower.contains("quota") || lower.contains("rate limit") {
            return (Message("The model is busy or out of quota"), quotaStep)
        } else if lower.contains("timed out") || lower.contains("took longer") || lower.contains("timeout") {
            return (Message("The model took too long"), slowStep)
        } else if lower.contains("connect") || lower.contains("network") || lower.contains("offline") {
            return (Message("Could not reach the model"), networkStep)
        }
        return nil
    }

    /// The card says what to do next for a model failure, unless the brain
    /// already did (it leads its message with the step).
    static func withNextStep(_ message: Message, code: String) -> Message {
        let full = message.english
        let named = ["timeout", "stuck", "max_turns", "unverified", "instant", "insert", "agent_acting", "acting_lock",
                     "audio", "audio_busy", "audio_empty", "capture_start"]
        guard !named.contains(code), let step = modelProblem(full.lowercased())?.step else { return message }
        let known = [slowStep.english, "Re-enter the key", "Wait a minute", "Try again in a minute", "Check your connection"]
        if known.contains(where: { full.contains($0) }) { return message }
        return .sentences([message, step])
    }

    // MARK: - The connection to the brain

    /// Lost the connection; Beypilot is trying again by itself.
    public static func reconnecting(reason: Message, attempt: Int, of total: Int) -> CompanionNotice {
        let values: [String: Message.Value] = ["reason": .message(reason), "attempt": .int(attempt), "total": .int(total)]
        return CompanionNotice(
            short: Message("Lost the brain. Reconnecting"),
            full: reason.isEmpty
                ? Message("Beypilot lost its connection to the brain. It is reconnecting by itself (try {attempt} of {total}). Nothing runs until it is back.", values)
                : Message("Beypilot lost its connection to the brain ({reason}). It is reconnecting by itself (try {attempt} of {total}). Nothing runs until it is back.", values))
    }

    /// Back after a lost connection.
    public static let reconnected = CompanionNotice(
        short: Message("Back online"),
        full: Message("Beypilot is connected to the brain again. A task that was running when the connection dropped was stopped; ask again to run it."))

    /// Every try failed: the user decides what next.
    public static func gaveUp(reason: Message, tries: Int) -> CompanionNotice {
        let values: [String: Message.Value] = ["reason": .message(reason), "n": .int(tries)]
        return CompanionNotice(
            short: Message("Can't reach the brain"),
            full: reason.isEmpty
                ? Message("Beypilot could not reach the brain after {n} tries. Check Settings > Models > Connection, or ask again to try once more.", values)
                : Message("Beypilot could not reach the brain after {n} tries ({reason}). Check Settings > Models > Connection, or ask again to try once more.", values))
    }

    // MARK: - Live

    /// Live was refused because the voice stays on this Mac. Names what keeps
    /// Live off: the speech `model` picked, the "Voice stays on this Mac"
    /// switch (`whisperServer`), or, with neither set in the app, the
    /// connected brain's own choice. Both settings are named when both are
    /// on: changing only one would leave Live refused. What to do comes
    /// first, because the bubble cuts long text. For a setting it never says
    /// the voice stays here: a brain someone else started can ignore it.
    public static func liveRefused(model: LocalSpeechModel?, whisperServer: Bool) -> CompanionNotice {
        let why = Message("Live streams your voice to its model.")
        if let model {
            let name: [String: Message.Value] = ["model": .text(model.name)]
            return CompanionNotice(
                short: Message("{model} is picked: Live is off", name),
                full: .sentences([whisperServer
                    ? Message("To use Live, in Settings > Voice choose Cloud for Speech recognition and turn off Voice stays on this Mac.")
                    : Message("To use Live, choose Cloud instead of {model} in Settings > Voice > Speech recognition.", name), why]))
        }
        if whisperServer {
            return CompanionNotice(
                short: Message("Voice stays on this Mac: Live is off"),
                full: .sentences([Message("To use Live, turn off Voice stays on this Mac in Settings > Voice."), why]))
        }
        return CompanionNotice(
            short: Message("The brain keeps voice local: Live is off"),
            full: Message("To use Live, start the brain with a cloud {option}, or set {key} in {file}. If you just changed Settings > Voice, try again in a moment.",
                          ["option": .code("--stt"), "key": .code("stt"), "file": .code("~/.config/beypilot/config.toml")]))
    }
}

/// When to try the brain again after the connection drops: a few quick tries
/// that back off, then stop and say so. Pure, so the schedule is testable.
public struct ReconnectPolicy: Equatable, Sendable {
    public let delays: [Double]

    public init(delays: [Double] = [0.5, 1, 2, 4, 8]) { self.delays = delays }

    public var tries: Int { delays.count }

    /// Seconds before try `attempt` (1-based), or nil when every try is used.
    public func delay(before attempt: Int) -> Double? {
        attempt >= 1 && attempt <= delays.count ? delays[attempt - 1] : nil
    }
}
