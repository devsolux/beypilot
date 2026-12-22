import Foundation
import Testing
@testable import BeypilotClient
@testable import BeypilotCore

@Suite struct PlanningTakeoverTests {
    @MainActor @Test func stopPendingPlanningBeforeTheFirstCommand() {
        var cfg = SessionConfig()
        cfg.mode = .drive
        cfg.driveConsent = true
        cfg.captureEnabled = false
        let session = ClientSession(config: cfg)
        session.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: ["label": "Thinking"]))
        #expect(session.inFlight == nil && session.queue.isEmpty)
        session.userInput(.interrupt)
        #expect(session.connection.sentEvents == 1)
        session.userInput(.interrupt)
        #expect(session.connection.sentEvents == 1)
        session.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: ["label": "Paused"]))
        session.handle(Envelope(type: EventType.labelUpdated, ts: 1, data: ["label": "Thinking"]))
        session.userInput(.interrupt)
        #expect(session.connection.sentEvents == 2)
    }

    @MainActor @Test func takeoverUsesTheExistingInputThresholdAndStopsLateCommands() {
        var config = SessionConfig()
        config.mode = .dryRun
        let s = ClientSession(config: config)
        let tap = UserInputTap(clock: s.clock)
        tap.agentBusy = { s.acceptsTakeover }
        tap.onDecision = { d, _ in s.userInput(d) }
        s.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: ["label": "Thinking"]))
        #expect(s.acceptsTakeover)
        #expect(tap.handle(ObservedInput(kind: .keyDown, userData: Beypilot.eventTag, time: 0)) == .ignore)
        for i in 0..<8 {
            tap.handle(ObservedInput(kind: .mouseMove, time: 0.01 * Double(i), x: 12 * Double(i), y: 0))
        }
        #expect(!s.acceptsTakeover && s.connection.sentEvents == 1)
        s.handle(Envelope(type: EventType.labelUpdated, ts: 1, data: ["label": "Working"]))
        s.handle(Envelope(type: EventType.commands, ts: 1,
                          data: ["cmds": [["cmd_id": "late", "line": "click 10 10", "mode": "dry-run"]]]))
        #expect(!s.acceptsTakeover && !s.busy && s.queue.isEmpty && s.connection.sentEvents == 1)
        s.handle(Envelope(type: EventType.labelUpdated, ts: 2, data: ["label": "Paused"]))
        #expect(!s.acceptsTakeover)
        s.handle(Envelope(type: EventType.labelUpdated, ts: 3, data: ["label": "Working"]))
        #expect(s.acceptsTakeover)
    }

    /// `open` waits up to 5 s for macOS and posts no input. Esc twice used to
    /// hold the main thread for that whole wait before it told the brain.
    @MainActor @Test func escTwiceDoesNotWaitForAnAppThatIsOpening() async throws {
        var config = SessionConfig()
        config.mode = .drive
        config.driveConsent = true
        config.captureEnabled = false
        let poster = RecordingPoster()
        let s = ClientSession(config: config, poster: poster)
        let asked = DispatchSemaphore(value: 0), answer = DispatchSemaphore(value: 0)
        s.executor.resolveOpen = { _ in .app(path: "/nonexistent/Slow.app") }
        s.executor.performOpen = { _, _ in
            asked.signal()
            return answer.wait(timeout: .now() + 10) == .timedOut ? "open_timeout" : nil
        }
        var done: [String] = []
        s.events.commandDone = { cmd, _ in done.append(cmd.cmd_id) }
        var sent: [Envelope] = []
        s.connection.sentTap = { sent.append($0) }
        // A key still held from before: the stop must let go of it at once.
        s.queue = [WireCommand(cmdID: "hold", line: "hold shift", frameSeq: nil, mode: "drive")]
        s.pump()
        for _ in 0..<300 where done.isEmpty { try await Task.sleep(nanoseconds: 10_000_000) }
        #expect(!s.executor.held.isEmpty)

        s.queue = [WireCommand(cmdID: "open", line: "open \"Slow\"", frameSeq: nil, mode: "drive"),
                   WireCommand(cmdID: "after", line: "press a", frameSeq: nil, mode: "drive")]
        s.pump()
        #expect(await Task.detached { asked.wait(timeout: .now() + 5) == .success }.value)
        let t = Date()
        s.userInput(.killAll)
        #expect(Date().timeIntervalSince(t) < 1)
        #expect(s.stopped && s.executor.held.isEmpty)
        let nack = try #require(sent.last { $0.type == EventType.inputNack }).data
        #expect(nack["cmd_ids"]?.array?.compactMap(\.string) == ["open", "after"])
        #expect(nack["released"]?.array?.compactMap(\.string) == ["shift"])

        // The app opens late: no result, and it does not become the app keys go to.
        answer.signal()
        try await Task.sleep(nanoseconds: 100_000_000)
        s.work.sync {}
        try await Task.sleep(nanoseconds: 50_000_000)
        #expect(done == ["hold"] && !s.busy && s.executor.lastPID == nil && s.executor.launchingPath == nil)
        #expect(poster.log.map(\.0.kind) == [.keyDown, .keyUp])  // shift, and nothing after the stop
    }

    /// Without a stop, `open` still answers and the next line runs after it.
    @MainActor @Test func openAnswersAndTheNextLineWaitsForIt() async throws {
        var config = SessionConfig()
        config.captureEnabled = false
        config.mode = .drive
        config.driveConsent = true
        let poster = RecordingPoster()
        let s = ClientSession(config: config, poster: poster)
        s.executor.resolveOpen = { _ in .app(path: "/nonexistent/App.app") }
        s.executor.performOpen = { _, _ in Thread.sleep(forTimeInterval: 0.1); return poster.log.isEmpty ? nil : "open_failed" }
        var done: [(String, ExecOutcome)] = []
        s.events.commandDone = { done.append(($0.cmd_id, $1)) }
        s.queue = [WireCommand(cmdID: "open", line: "open \"App\"", frameSeq: nil, mode: "drive"),
                   WireCommand(cmdID: "after", line: "press a", frameSeq: nil, mode: "drive")]
        s.pump()
        for _ in 0..<300 where done.count < 2 { try await Task.sleep(nanoseconds: 10_000_000) }
        #expect(done.map(\.0) == ["open", "after"] && done.allSatisfy(\.1.ok))
        #expect(done.first?.1.via == "workspace" && poster.log.count == 2)
    }

    @MainActor @Test func typingDuringGuideBackgroundOrConfirmationDoesNotCancelTheTask() {
        for mode in InputMode.allCases {
            var config = SessionConfig()
            config.mode = mode
            let s = ClientSession(config: config)
            #expect(!s.acceptsTakeover)
            s.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: ["label": "Thinking"]))
            #expect(s.acceptsTakeover == (mode == .dryRun || mode == .drive))
            s.handle(Envelope(type: EventType.labelUpdated, ts: 1, data: ["label": "Waiting for you"]))
            #expect(!s.acceptsTakeover)
            s.handle(Envelope(type: EventType.labelUpdated, ts: 2, data: ["label": "Listening"]))
            #expect(!s.acceptsTakeover)
        }
    }
}
