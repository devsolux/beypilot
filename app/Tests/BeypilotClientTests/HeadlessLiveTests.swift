import Foundation
import Testing
@testable import BeypilotClient
@testable import BeypilotCore

/// Public #1182: the command-line client starts Live but never opens the
/// microphone, yet its overlay showed Listening. Offline: brain events are
/// handed to the session directly, no socket, no microphone.
@MainActor @Suite struct HeadlessLiveTests {
    func session(sendsMicrophone: Bool) -> ClientSession {
        var cfg = SessionConfig()
        cfg.sendsMicrophone = sendsMicrophone
        return ClientSession(config: cfg, overlay: OverlayController())
    }

    func liveOn(_ s: ClientSession) {
        s.handle(Envelope(type: EventType.liveState, ts: 0, data: ["on": true, "provider": "fake:x"]))
    }

    func label(_ s: ClientSession, _ l: String) {
        s.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: ["label": .string(l)]))
    }

    @Test func aClientWithoutAMicrophoneNeverShowsListening() {
        let s = session(sendsMicrophone: false)
        liveOn(s)
        #expect(s.live != nil)  // Live is on
        #expect(s.overlay?.model.state == .idle)
        label(s, "Listening")
        #expect(s.overlay?.model.state == .idle)
        label(s, "Working")  // every other label is shown as before
        #expect(s.overlay?.model.state == .working)
    }

    @Test func theAppWithItsMicrophoneStillShowsListening() {
        let s = session(sendsMicrophone: true)
        liveOn(s)
        #expect(s.overlay?.model.state == .listening)
        label(s, "Thinking")
        label(s, "Listening")
        #expect(s.overlay?.model.state == .listening)
    }

    @Test func onlyListeningIsReplaced() {
        #expect(ClientSession.shownLabel("Listening", microphoneOpen: false) == "Idle")
        #expect(ClientSession.shownLabel("Listening", microphoneOpen: true) == "Listening")
        for other in ["Thinking", "Working", "Paused", "Waiting for you", "Idle"] {
            #expect(ClientSession.shownLabel(other, microphoneOpen: false) == other)
            #expect(ClientSession.shownLabel(other, microphoneOpen: true) == other)
        }
        #expect(SessionConfig().sendsMicrophone)  // the app's default
    }

    /// Even if the app says its mic is open, a client that streams none
    /// never shows Listening.
    @Test func noMicrophoneWinsOverTheAppsAnswer() {
        let s = session(sendsMicrophone: false)
        s.microphoneOpen = { true }
        liveOn(s)
        label(s, "Listening")
        #expect(s.overlay?.model.state == .idle)
    }
}

/// Live with a confirmation on the pill. No socket, no microphone.
@MainActor @Suite struct LiveConfirmationTests {
    func asked() throws -> (ClientSession, BuddyModel) {
        var cfg = SessionConfig()
        cfg.mode = .dryRun
        cfg.captureEnabled = false
        cfg.inputTap = false
        let s = ClientSession(config: cfg, overlay: OverlayController())
        s.handle(Envelope(type: EventType.confirmRequest, ts: 0,
                          data: ["confirm_id": "k1", "cmd_id": "c1", "summary": "click 900 500", "countdown_s": 10]))
        let m = try #require(s.overlay?.model)
        #expect(m.confirm != nil)
        return (s, m)
    }

    /// The user's own voice ("yes", a cough) is no answer.
    @Test func talkingDoesNotAnswerAConfirmation() throws {
        let (s, m) = try asked()
        var answers: [Bool] = []
        m.onConfirm = { answers.append($1) }
        s.handle(Envelope(type: EventType.liveActivity, ts: 0, data: ["who": "user", "active": true]))
        #expect(m.confirm != nil && m.state == .waiting && answers.isEmpty)
        s.handle(Envelope(type: EventType.liveState, ts: 0, data: ["on": true, "provider": "openai-realtime:x"]))
        #expect(m.confirm != nil && m.state == .waiting && answers.isEmpty)
        // Live ended: whoever asked is gone, so the question goes too.
        s.handle(Envelope(type: EventType.liveState, ts: 0, data: ["on": false]))
        #expect(m.confirm == nil && answers == [false])
        s.handle(Envelope(type: EventType.liveActivity, ts: 0, data: ["who": "user", "active": true]))
        #expect(m.state == .listening)
    }

    @Test func anApprovedConfirmationSaysHowLongItWaited() async throws {
        let (s, _) = try asked()
        var waited: [(String, Double)] = []
        s.events.confirmWaited = { waited.append(($0, $1)) }
        try await Task.sleep(nanoseconds: 30_000_000)
        s.confirmAnswered("k1", approved: true)
        #expect(waited.count == 1 && waited.first?.0 == "c1" && (waited.first?.1 ?? 0) >= 30)
        // Declined: the line never runs, so no step has waited.
        let (no, _) = try asked()
        no.events.confirmWaited = { _, _ in Issue.record("declined") }
        no.confirmAnswered("k1", approved: false)
    }
}
