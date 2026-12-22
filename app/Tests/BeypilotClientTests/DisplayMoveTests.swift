import CoreVideo
import Foundation
import Testing
@testable import BeypilotClient
@testable import BeypilotCore

/// Private mode follows the shared app to another display (public #844).
/// Synthetic windows, displays and a fake filter switch: no real capture,
/// display, window or permission is used.
@Suite struct DisplayMoveTests {
    typealias Window = (x: Double, y: Double, w: Double, h: Double)
    /// Two 80x60 pt displays at scale 2, so both give 160x120 frames: the
    /// frame size alone could not tell an old-display frame from a new one.
    static let first = SecureFieldMaskTests.area  // id 1 at (-240, 40)
    static let second = DisplayGeometry(id: 2, x: 0, y: 0, widthPt: 80, heightPt: 60, scale: 2)
    static let onFirst: Window = (-230, 50, 40, 30)
    static let onSecond: Window = (10, 10, 40, 30)

    final class Box: @unchecked Sendable {
        var frames: [CapturedFrame] = []
        var windows: [Window] = [DisplayMoveTests.onFirst]
        var requests: [UInt32] = []
        var pending: ((ScreenCapturer.DisplayMove?) -> Void)?
        var errors: [String] = []
        var snapshots = 0
        var maskResets = 0
        var ended: [NSError] = []
    }

    func capturer() throws -> (ScreenCapturer, Box) {
        let box = Box()
        var options = CaptureOptions()
        options.mode = .app
        options.targetApp = String(getpid())
        options.cropToTarget = false
        let c = ScreenCapturer(options: options, clock: SessionClock()) { box.frames.append($0) }
        c.bound = try #require(ProcessIdentity.of(getpid()))
        c.display = Self.first
        c.fullDisplay = Self.first
        c.secureFields = { _ in .mask([]) }
        c.appWindows = { _ in box.windows }
        c.displays = { [Self.first, Self.second] }
        c.onError = { box.errors.append($0) }
        c.retarget = { dest, id, done in
            #expect(id == c.bound)  // the same process instance, never another
            box.requests.append(dest)
            box.pending = done
        }
        return (c, box)
    }

    /// One complete stream frame; `displayTime` nil like a snapshot.
    func frame(_ c: ScreenCapturer, displayTime: UInt64? = nil) throws {
        c.lastRegionCheck = -10  // the once-a-second check is due
        c.lastSent = -10  // the heartbeat is due, so an unchanged picture still goes out
        c.process(try SecureFieldMaskTests.white(), status: nil, displayTime: displayTime, captured: nil)
    }

    /// Finish the requested filter switch (nil: it failed), then let the capture queue apply it.
    func answer(_ box: Box, _ move: ScreenCapturer.DisplayMove?) throws {
        let done = try #require(box.pending)
        done(move)
    }

    func drain(_ c: ScreenCapturer) { c.queue.sync {} }

    @Test func movingTheWindowRetargetsTheFilterAndNoOldDisplayFrameIsSent() throws {
        let (c, box) = try capturer()
        try frame(c)
        #expect(box.frames.count == 1 && box.frames[0].display.id == 1 && box.requests.isEmpty)

        // The whole window is now on the second display.
        box.windows = [Self.onSecond]
        try frame(c)
        #expect(box.requests == [2])  // a new filter for display 2 is requested
        #expect(box.frames.count == 1)  // the old display's frame is dropped
        try frame(c)  // still switching: dropped, and no second request
        let before = c.filterGeneration
        c.lastCallback = -10
        c.lastSent = -10
        c.snapshot = { _, _ in box.snapshots += 1 }
        c.quietTick()  // no snapshot while the filter is switching
        #expect(box.frames.count == 1 && box.requests == [2] && box.snapshots == 0)

        let pending = try #require(box.pending)
        pending(ScreenCapturer.DisplayMove(full: Self.second, area: Self.second, filter: nil))
        drain(c)
        #expect(c.fullDisplay == Self.second && c.display == Self.second && c.movingTo == nil)
        #expect(c.filterGeneration != before)

        // A stream frame captured before the switch was applied is never used.
        try frame(c, displayTime: 1)
        #expect(box.frames.count == 1)

        // Frames after the switch show the second display, masked to the window there.
        try frame(c)
        let moved = try #require(box.frames.last)
        #expect(box.frames.count == 2 && moved.display.id == 2 && moved.windows == 1)
        #expect(box.frames.dropFirst().allSatisfy { $0.display.id == 2 })
        #expect(box.requests == [2] && box.errors.isEmpty)
    }

    @Test func aFailedMoveKeepsDroppingSaysSoOnceAndTriesAgain() throws {
        let (c, box) = try capturer()
        box.windows = [Self.onSecond]
        try frame(c)
        try answer(box, nil)
        drain(c)
        try frame(c)  // retried, still nothing of the old display
        #expect(box.requests == [2, 2] && box.frames.isEmpty && c.movingTo == 2)
        try answer(box, nil)
        drain(c)
        #expect(box.errors.count == 1 && box.errors[0].contains("reconnect"))
        // The window comes back: no move, frames of the first display flow again.
        box.windows = [Self.onFirst]
        try frame(c)
        #expect(c.movingTo == nil && box.frames.count == 1 && box.frames[0].display.id == 1)
    }

    @Test func aSnapshotAskedForBeforeTheMoveIsDropped() throws {
        let (c, box) = try capturer()
        var shot: ((CVPixelBuffer?) -> Void)?
        c.snapshot = { _, done in shot = done }
        c.lastCallback = -10
        c.lastSent = -10
        c.quietTick()  // asked with the first display's filter
        box.windows = [Self.onSecond]
        try frame(c)
        try answer(box, ScreenCapturer.DisplayMove(full: Self.second, area: Self.second, filter: nil))
        drain(c)
        let late = try #require(shot)
        late(try SecureFieldMaskTests.white())
        drain(c)
        #expect(box.frames.isEmpty)
    }

    // MARK: The captured display itself changes

    /// Whole-screen capture of the first display, with one password field on it.
    func screenCapturer() -> (ScreenCapturer, Box, (DisplayGeometry?, CGRect) -> Void) {
        let box = Box()
        let c = ScreenCapturer(options: CaptureOptions(), clock: SessionClock()) { box.frames.append($0) }
        var live: DisplayGeometry? = Self.first
        var field = SecureFieldMaskTests.field
        c.display = Self.first
        c.fullDisplay = Self.first
        c.displays = { [live, Self.second].compactMap { $0 } }
        c.secureFields = { _ in .mask([field]) }
        c.displaysMoved = { box.maskResets += 1 }
        c.onError = { box.errors.append($0) }
        c.retarget = { dest, id, done in
            #expect(id == nil)  // no process: the whole display
            box.requests.append(dest)
            box.pending = done
        }
        return (c, box, { live = $0; field = $1 })
    }

    /// The first display after another one was made the main display: same
    /// size and scale, another place, so frames look the same as before.
    static let rearranged = DisplayGeometry(id: 1, x: 500, y: 300, widthPt: 80, heightPt: 60, scale: 2)
    static let movedField = SecureFieldMaskTests.field.offsetBy(dx: 740, dy: 260)

    /// Before the fix every later frame showed the password field: it was
    /// blacked out where the field used to be on the desktop.
    @Test func aRearrangedDisplayIsMaskedAndMappedWithItsNewPlace() throws {
        let (c, box, change) = screenCapturer()
        try frame(c)
        #expect(MaskTests.luma(try #require(box.frames.first).jpeg).px[20 * 160 + 60] < 10)

        change(Self.rearranged, Self.movedField)
        // Between two once-a-second checks no frame goes out either.
        c.lastRegionCheck = c.clock.now()
        c.lastSent = -10
        c.process(try SecureFieldMaskTests.white(), status: nil, displayTime: nil, captured: nil)
        #expect(box.frames.count == 1 && box.requests.isEmpty)
        try frame(c)
        try frame(c)
        #expect(box.frames.count == 1 && box.requests == [1] && box.maskResets == 0)

        try answer(box, ScreenCapturer.DisplayMove(full: Self.rearranged, area: Self.rearranged, filter: nil))
        drain(c)
        #expect(box.maskResets == 1)  // fields found before the change are forgotten first
        try frame(c, displayTime: 1)  // captured before the change was applied
        #expect(box.frames.count == 1)
        try frame(c)
        let after = try #require(box.frames.last)
        #expect(box.frames.count == 2 && after.display == Self.rearranged && after.screen == Self.rearranged && !after.cropped)
        #expect(MaskTests.luma(after.jpeg).px[20 * 160 + 60] < 10)  // the field, still hidden
        let point = after.mapping.toGlobal(60, 20)
        #expect(Self.movedField.contains(CGPoint(x: point.x, y: point.y)))  // a click on it goes to it
        #expect(box.requests == [1] && box.errors.isEmpty)
    }

    @Test func aResizedDisplayIsFollowedToo() throws {
        let (c, box, change) = screenCapturer()
        var larger = Self.first
        larger.widthPt = 160
        larger.heightPt = 120
        larger.scale = 1  // still 160x120 pixels
        change(larger, SecureFieldMaskTests.field)
        try frame(c)
        #expect(box.frames.isEmpty && box.requests == [1])
        try answer(box, ScreenCapturer.DisplayMove(full: larger, area: larger, filter: nil))
        drain(c)
        try frame(c)
        #expect(box.frames.map(\.display) == [larger])
    }

    /// The fields are read after the geometry: a display that moves in
    /// between would have them hidden in the wrong place.
    @Test func aFrameWhoseDisplayMovesWhileItIsMaskedIsDropped() throws {
        let (c, box, change) = screenCapturer()
        c.secureFields = { _ in
            change(Self.rearranged, Self.movedField)
            return .mask([Self.movedField])
        }
        try frame(c)
        #expect(box.frames.isEmpty)
    }

    /// Private mode: the shared app moves along with its display, so no window
    /// left it; the frames must still take the display's new place.
    @Test func privateModeFollowsItsOwnDisplayToo() throws {
        let (c, box) = try capturer()
        c.displaysMoved = {}
        try frame(c)
        c.displays = { [Self.rearranged, Self.second] }
        box.windows = [(510, 310, 40, 30)]
        try frame(c)
        #expect(box.frames.count == 1 && box.requests == [1])
        try answer(box, ScreenCapturer.DisplayMove(full: Self.rearranged, area: Self.rearranged, filter: nil))
        drain(c)
        try frame(c)
        #expect(box.frames.map(\.display) == [Self.first, Self.rearranged] && box.frames.last?.windows == 1)
    }

    /// The stream may stay silent after the change: the heartbeat follows it.
    @Test func aQuietStreamFollowsTheDisplayWithoutAFrame() {
        let (c, box, change) = screenCapturer()
        c.snapshot = { _, _ in box.snapshots += 1 }
        change(Self.rearranged, Self.movedField)
        c.lastRegionCheck = -10
        c.lastCallback = -10
        c.lastSent = -10
        c.quietTick()
        #expect(box.requests == [1] && box.snapshots == 0)
    }

    @Test func aDisplayThatIsGoneEndsCaptureButSleepingScreensDoNot() throws {
        let (c, box, _) = screenCapturer()
        c.onEnded = { box.ended.append($0 as NSError) }
        c.displays = { [] }  // every screen asleep
        try frame(c)
        #expect(c.blockedSince == nil && box.frames.isEmpty)
        c.displays = { [Self.second] }  // unplugged
        try frame(c)
        let since = try #require(c.blockedSince)
        try frame(c)
        #expect(c.blockedSince == since && !c.stopped && box.ended.isEmpty && box.frames.isEmpty)
        c.blockedSince = since - c.blockedLimit
        c.quietTick()
        #expect(c.stopped && box.ended.map(\.code) == [4])
        // Plugged in again in time: frames flow, nothing ends.
        let (d, dbox, _) = screenCapturer()
        d.displays = { [Self.second] }
        try frame(d)
        d.displays = { [Self.first, Self.second] }
        try frame(d)
        #expect(d.blockedSince == nil && dbox.frames.count == 1)
    }

    @Test func aChangeThatCannotBeFollowedEndsCaptureInsteadOfStayingSilent() throws {
        let (c, box, change) = screenCapturer()
        c.onEnded = { box.ended.append($0 as NSError) }
        change(Self.rearranged, Self.movedField)
        try frame(c)
        try answer(box, nil)
        drain(c)
        #expect(box.errors.count == 1 && box.errors[0].contains("displays"))
        c.blockedSince = try #require(c.blockedSince) - c.blockedLimit
        try frame(c)
        #expect(c.stopped && box.ended.count == 1 && box.frames.isEmpty)
    }

    @Test func onlyAWholeMoveToOneDisplayCounts() {
        func moved(_ windows: [Window]) -> UInt32? {
            ScreenCapturer.movedDisplay(from: 1, displays: [Self.first, Self.second], windows: windows)
        }
        #expect(moved([Self.onSecond]) == 2)
        #expect(moved([Self.onFirst]) == nil)
        #expect(moved([]) == nil)  // hidden or minimised: not a move
        #expect(moved([Self.onFirst, Self.onSecond]) == nil)  // split across displays
        #expect(moved([(-200, 20, 300, 40)]) == nil)  // straddling the original display
        #expect(moved([(1000, 1000, 40, 30)]) == nil)  // off every display
    }
}
