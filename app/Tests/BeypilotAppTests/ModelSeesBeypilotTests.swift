import BeypilotClient
import BeypilotCore
import Testing
@testable import BeypilotApp

/// Settings > "Let the model see Beypilot" applied only to the next session:
/// turned off while connected, Beypilot's own windows (the answer card, the
/// confirmation pill) stayed in the frames until something else reconnected.
@MainActor
@Test func lettingTheModelSeeBeypilotAppliesToTheOpenSession() {
    let state = onboardingState()
    state.autoStartBrain = true
    state.brainURL = "ws://127.0.0.1:8765/v1/session"
    var connects = 0
    state.ensureBrain = { _, _ in connects += 1 }  // never answers: no real brain, no capture
    // Nothing open: only the setting changes.
    state.letModelSeeBeypilot = true
    #expect(state.overlay.visibleToCapture && connects == 0)
    let open = ClientSession(config: SessionConfig())
    state.session = open
    state.letModelSeeBeypilot = false
    #expect(!state.overlay.visibleToCapture)  // at once, not after the reconnect
    #expect(connects == 1 && open.stopped)
    state.letModelSeeBeypilot = false  // unchanged: the session stays
    #expect(connects == 1)
}
