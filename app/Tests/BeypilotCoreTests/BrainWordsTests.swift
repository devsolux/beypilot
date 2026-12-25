import Foundation
import Testing
@testable import BeypilotCore

/// The brain writes English; the app shows the sentences it knows in its own language.
@Suite struct BrainWordsTests {
    private func german(_ text: String) -> String {
        Message(english: text).text(in: .de, locale: Locale(identifier: "de_DE"), catalog: .shared)
    }

    private func arabic(_ text: String) -> String {
        Message(english: text).text(in: .ar, locale: Locale(identifier: "ar_EG"), catalog: .shared)
    }

    /// Reading a sentence never changes its English: logs, reports and history stay the same.
    @Test func everySentenceIsKnownAndKeepsItsEnglish() {
        for entry in Catalog.brain {
            for form in entry.forms(in: .en)?.all ?? [] {
                let sent = Message.fill(form) { $0 == "n" ? (form == entry.en ? "7" : "1") : "x\($0)" }
                let read = Message(english: sent)
                #expect(!read.isVerbatim, "\(sent)")
                #expect(read.english == sent)
            }
        }
    }

    @Test func aModelsOwnWordsStayAsTheyAre() {
        for text in ["Settings", "I opened Safari and searched for Jev.", "", "stopped by the user", String(repeating: "No speech heard ", count: 100)] {
            #expect(Message(english: text).isVerbatim, "\(text)")
            #expect(german(text) == text)
        }
    }

    @Test func aReasonInsideASentenceIsTranslatedToo() {
        #expect(german("“Open Safari” did not run: no app or folder by that name").contains("Safari"))
        #expect(!german("“Open Safari” did not run: no app or folder by that name").contains("folder"))
        #expect(!german("dangerous shell text (not confirmed)").contains("dangerous"))
        #expect(!german("dangerous shell text (not confirmed)").contains("confirmed"))
        // What a model or a tool said inside the sentence stays.
        #expect(german("Task failed: HTTP 418 teapot").hasSuffix("HTTP 418 teapot"))
    }

    @Test func theCountPicksTheForm() {
        let one = Message(english: "Stopped after 1 turn without finishing"), two = Message(english: "Stopped after 2 turns without finishing")
        #expect(one.key == two.key && one.values["n"] == .int(1) && two.values["n"] == .int(2))
        #expect(arabic(one.english) != arabic(two.english))
    }

    /// The brain cuts a message at 300 characters, and then the last bracket is missing.
    @Test func aCutMessageIsStillRead() {
        let cut = String(("Clicked (the model call failed: " + String(repeating: "timeout ", count: 60) + ")").prefix(300))
        let read = Message(english: cut)
        #expect(!read.isVerbatim)
        #expect(!german(cut).contains("the model call failed"))
    }

    @Test func pathsAndCommandsStayLeftToRightInArabic() {
        let shown = arabic("The speech model whisper:small is not downloaded. Download it in Settings > Voice, or run: beypilot speech-model install whisper:small")
        #expect(shown.contains("\u{2066}whisper:small\u{2069}") && Bidi.hasRightToLeft(shown))
    }
}
