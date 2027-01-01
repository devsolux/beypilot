import ApplicationServices
import CoreGraphics
import Foundation
import Testing
@testable import BeypilotClient
@testable import BeypilotCore

/// The user stops while a command is already running on the executor queue:
/// nothing more is pressed or typed, and what it holds is let go. Recorded
/// events only, nothing is posted.
@Suite struct StopWhileRunningTests {
    let mapping = Mapping(shotW: 1000, shotH: 500, display: DisplayGeometry(id: 1, x: 0, y: 0, widthPt: 1000, heightPt: 500, scale: 1))
    let long = String(repeating: "abcdefghij", count: 40)  // 20 chunks

    func drive() -> (Executor, RecordingPoster) {
        let poster = RecordingPoster()
        return (Executor(mode: .drive, poster: poster), poster)
    }

    @Test func aLongTypeStopsBeforeTheNextChunk() {
        let (e, poster) = drive()
        let out = e.execute(.type(text: long), mapping: nil, live: { poster.log.count < 3 })
        #expect(!out.ok && out.error == Executor.stoppedByUser)
        #expect(poster.log.count == 3)
    }

    @Test func aChordLetsGoOfItsKeys() {
        let (e, poster) = drive()
        _ = e.execute(.press(keys: ["cmd", "shift", "t"]), mapping: nil, live: { poster.log.count < 2 })
        #expect(poster.log.map(\.0.kind) == [.keyDown, .keyDown, .keyUp, .keyUp])
        #expect(poster.log.compactMap(\.0.key) == ["cmd", "shift", "shift", "cmd"])
        #expect(e.held.isEmpty)
    }

    /// The button goes up where it went down, not on the drop target.
    @Test func aDragIsLetGoWhereItBegan() throws {
        let (e, poster) = drive()
        _ = e.execute(.drag(x1: 100, y1: 100, x2: 800, y2: 400), mapping: mapping, live: { poster.log.count < 6 })
        let down = try #require(poster.log.first { $0.0.kind == .mouseDown }?.0)
        let up = try #require(poster.log.last?.0)
        #expect(up.kind == .mouseUp && up.x == down.x && up.y == down.y)
        #expect(poster.log.filter { $0.0.kind == .mouseUp }.count == 1 && e.held.isEmpty)
    }

    /// A field that takes the text but does not show it (Electron): the stop
    /// during the wait leaves out the second write and the typed keys.
    @Test func typingThroughAccessibilityWritesNothingMore() {
        let ex = Executor(mode: .background, poster: RecordingPoster())
        ex.axTypeSettleTimeout = 0.05
        ex.axTypeSleep = { _ in }
        var sets = 0
        let field = Executor.AXTextField(readValue: { "" }, isSettable: { _ in true }, set: { _, _ in sets += 1; return true })
        ex.live = { sets == 0 }
        let out = ex.axType("hello", field: field, planned: [])
        #expect(sets == 1)
        #expect(out?.ok == false, "nil would fall back to typed keys")
    }

    @Test func anElementIsNotTypedIntoOnceFocused() {
        let (e, poster) = drive()
        var focused = false, inserted = false
        e.frontmostPID = { 42 }
        e.live = { !focused }
        let out = e.typeIntoElement("Jev", pid: 42, mapping: nil, focus: { focused = true; return true },
                                    axInsert: { inserted = true; return nil },
                                    clickCenter: { Issue.record("no click"); return ExecOutcome(ok: true, via: "x") })
        #expect(!out.ok && !inserted && poster.log.isEmpty)
    }

    /// Posts nothing; at the third event the user presses Stop, and the
    /// event returns once the stop waits for the executor.
    final class StopsAtTheThird: EventPoster {
        weak var session: ClientSession?
        var log: [OSEvent] = []
        func post(_ e: OSEvent, to target: PostTarget) throws {
            log.append(e)
            guard log.count == 3 else { return }
            DispatchQueue.main.async { self.session?.userStop() }
            let end = Date().addingTimeInterval(5)
            while session?.busy == true, Date() < end { usleep(1000) }
            usleep(100_000)
        }
    }

    @MainActor @Test func theStopButtonReachesARunningCommand() async throws {
        let poster = StopsAtTheThird()
        var cfg = SessionConfig()
        cfg.mode = .drive
        cfg.driveConsent = true
        cfg.captureEnabled = false
        cfg.inputTap = false
        let s = ClientSession(config: cfg, poster: poster)
        poster.session = s
        var done = 0
        s.events.commandDone = { _, _ in done += 1 }
        s.queue = [WireCommand(cmdID: "c1", line: "type \"\(long)\"", mode: "drive")]
        s.pump()
        for _ in 0..<1000 where !s.stopped { try await Task.sleep(nanoseconds: 5_000_000) }
        try await Task.sleep(nanoseconds: 100_000_000)
        #expect(s.stopped && done == 0)
        #expect(poster.log.count == 3)
    }
}
