import Foundation
import ScreenCaptureKit
import Testing
@testable import BeypilotClient
import BeypilotCore

/// No screen capture or system permission prompt. Only exercise the failure callback.
@MainActor
@Suite struct CaptureStartTests {
    @Test func reportsOneActionableErrorPerFailureAndAllowsRetry() {
        var config = SessionConfig()
        config.captureMode = .app
        config.targetApp = "PrivateTestTarget"
        let session = ClientSession(config: config)
        let source = ScreenCapturer(options: session.configCapture(), clock: session.clock) { _ in }
        session.capturer = source
        session.capturing = true
        var errors: [ErrorEvent] = []
        var logs: [String] = []
        session.events.error = { errors.append($0) }
        session.events.log = { logs.append($0) }
        let refused = NSError(domain: "Beypilot", code: 2, userInfo: [NSLocalizedDescriptionKey: "PrivateTestTarget"])
        session.captureStartFailed(source, error: refused, permitted: false)
        session.captureStartFailed(source, error: refused, permitted: false)
        #expect(!session.capturing)
        #expect(errors == [ErrorEvent(code: "capture_start", message: "Check Screen Recording permission")])
        session.captureStartFailed(source, error: refused, permitted: true)
        #expect(errors.last?.message == "Show the shared app's window")
        #expect(!logs.joined().contains("PrivateTestTarget"))
        #expect(session.configCapture().mode == .app)
        #expect(session.configCapture().targetApp == config.targetApp)
    }

    @Test func distinguishesMissingSelectionFromOtherCaptureFailures() {
        var config = SessionConfig()
        config.captureMode = .app
        let session = ClientSession(config: config)
        let source = ScreenCapturer(options: session.configCapture(), clock: session.clock) { _ in }
        session.capturer = source
        var errors: [String] = []
        session.events.error = { errors.append($0.message) }
        session.captureStartFailed(source, error: NSError(domain: "Beypilot", code: 2), permitted: true)
        session.captureStartFailed(source, error: NSError(domain: "Different", code: 2), permitted: true)
        #expect(errors == ["Choose an app to share", "Screen capture failed. Try reconnecting."])
        #expect(session.configCapture().mode == .app && session.configCapture().targetApp == nil)
    }

    @Test func ignoresLateFailureAfterReplacementOrClose() {
        let session = ClientSession(config: SessionConfig())
        let old = ScreenCapturer(options: CaptureOptions(), clock: session.clock) { _ in }
        let current = ScreenCapturer(options: CaptureOptions(), clock: session.clock) { _ in }
        session.capturer = current
        session.capturing = true
        var errors: [ErrorEvent] = []
        session.events.error = { errors.append($0) }
        let failure = NSError(domain: "Test", code: 1)
        session.captureStartFailed(old, error: failure, permitted: false)
        #expect(session.capturing && errors.isEmpty)
        session.close()
        session.captureStartFailed(current, error: failure, permitted: true)
        #expect(session.capturing && errors.isEmpty)
    }

    // MARK: Capture that ends by itself

    /// A session whose capturers never capture; `starts` counts them.
    final class Starts: @unchecked Sendable {
        var made: [ScreenCapturer] = []
        var fail = false
        var running = 0  // starts that did not fail
    }

    func restartable(_ mode: CaptureMode = .screen) -> (ClientSession, Starts) {
        var config = SessionConfig()
        config.captureMode = mode
        let session = ClientSession(config: config)
        let starts = Starts()
        session.captureRetryUnit = 0.01
        session.beginCapture = { c in
            let fails = await MainActor.run {
                starts.made.append(c)
                if !starts.fail { starts.running += 1 }
                return starts.fail
            }
            if fails { throw NSError(domain: "Test", code: 9) }
        }
        return (session, starts)
    }

    func wait(_ done: () -> Bool) async throws {
        for _ in 0..<500 where !done() { try await Task.sleep(nanoseconds: 10_000_000) }
    }

    /// macOS ended the stream (the display was unplugged): capture starts
    /// again, and keeps trying while that fails. It used to log one line and
    /// never send another frame.
    @Test func captureThatEndsByItselfStartsAgain() async throws {
        let (session, starts) = restartable()
        session.startCapture()
        try await wait { starts.made.count == 1 }
        starts.fail = true
        starts.made[0].ended(NSError(domain: "com.apple.ScreenCaptureKit.SCStreamErrorDomain", code: -3815))
        #expect(starts.made[0].stopped)
        try await wait { starts.made.count >= 3 }
        #expect(starts.made.count >= 3)  // failed once, tried again
        starts.fail = false
        try await wait { starts.running == 2 }
        #expect(starts.running == 2 && session.capturing && session.capturer === starts.made.last)
        // A closed session starts nothing.
        session.close()
        let count = starts.made.count
        session.captureEnded(try #require(starts.made.last), error: NSError(domain: "Test", code: 1))
        try await Task.sleep(nanoseconds: 100_000_000)
        #expect(starts.made.count == count)
    }

    /// Stop Sharing in the menu bar is the user's stop: it stays stopped.
    @Test func stopSharingInTheMenuBarIsNotUndone() async throws {
        for mode in CaptureMode.allCases {
            let (session, starts) = restartable(mode)
            var errors: [String] = []
            session.events.error = { errors.append($0.message) }
            session.startCapture()
            try await wait { starts.made.count == 1 }
            session.captureEnded(starts.made[0], error: SCStreamError(.userStopped))
            try await Task.sleep(nanoseconds: 100_000_000)
            #expect(starts.made.count == 1 && errors == ["Screen sharing stopped. Reconnect."])
            #expect(session.capturing)  // so an app launch does not start it again either
        }
    }

    /// Points of a frame taken before the display moved are other places now.
    @Test func aClickFromBeforeTheDisplayMovedIsRefused() {
        let before = DisplayGeometry(id: 7, x: 0, y: 0, widthPt: 640, heightPt: 400, scale: 1)
        let after = DisplayGeometry(id: 7, x: -640, y: 0, widthPt: 640, heightPt: 400, scale: 1)
        let (session, _) = restartable()
        var live = [before]
        session.displays = { live }
        var done: [String] = []
        session.events.commandDone = { _, out in done.append(out.ok ? "ok" : out.error ?? "") }
        func shown(_ seq: UInt32, _ d: DisplayGeometry) {
            session.noteScreen(d, seq: seq)
            session.frames[seq] = Mapping(shotW: 640, shotH: 400, display: d)
            session.latest = session.frames[seq]
        }
        func click(_ seq: UInt32?) {
            session.queue = [WireCommand(cmdID: "c\(done.count)", line: "inspect 10 10 20 20", frameSeq: seq, mode: "dry-run")]
            session.pump()
            session.queue = [WireCommand(cmdID: "d\(done.count)", line: "click 10 10", frameSeq: seq, mode: "dry-run")]
            session.inFlight = nil
            session.pump()
        }
        shown(1, before)
        #expect(!session.screenMoved(since: 1) && !session.screenMoved(since: nil))
        live = [after]  // no frame of the new arrangement yet
        click(1)
        click(nil)
        #expect(done.filter { $0 == "stale_target" }.count == 2)
        shown(2, after)
        #expect(session.screenMoved(since: 1) && !session.screenMoved(since: 2) && !session.screenMoved(since: nil))
        live = []  // unplugged
        #expect(session.screenMoved(since: 2))
    }
}
