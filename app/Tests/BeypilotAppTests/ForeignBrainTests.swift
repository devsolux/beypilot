import Foundation
import Testing
@testable import BeypilotApp
@testable import BeypilotClient
@testable import BeypilotCore

/// With "Start the brain automatically" on, a program the app did not start
/// that holds the brain's port gets no session: it could be another user's
/// process or a sandboxed app.
@MainActor
@Test func aListenerTheAppDidNotStartGetsNoSession() {
    let state = onboardingState()
    state.autoStartBrain = true
    state.brainURL = "ws://127.0.0.1:8765/v1/session"
    state.ensureBrain = { _, done in done(.alreadyRunning) }
    state.connect()
    let why = BrainLaunch.foreignListenerNote(url: "ws://127.0.0.1:8765/v1/session")
    #expect(state.session == nil)
    #expect(state.status == .unreachable(why))
    #expect(state.brainNote == why)
}

/// Auto-start on and a local address, but the brain the app started is not
/// running (it exited, or ensure reported it started and it died): no
/// session without the owner proof.
@MainActor
@Test func noSessionWithoutTheOwnBrainsToken() {
    let state = onboardingState()
    state.autoStartBrain = true
    state.brainURL = "ws://localhost:8765/v1/session"
    state.ensureBrain = { _, done in done(.started) }
    state.connect()
    #expect(state.session == nil)
    #expect(state.status == .unreachable(BrainLaunch.ownBrainMissingNote))
}

/// The brain was stopped on purpose while it still started (a new model or
/// sign-in, which connects again): not a failed start, which would count
/// towards "go back to the old version" and drop the typed request.
@MainActor
@Test func aBrainStoppedWhileItStartedIsNotAFailure() {
    let state = onboardingState()
    state.autoStartBrain = true
    state.brainURL = "ws://127.0.0.1:8765/v1/session"
    var health: [Bool] = []
    state.brainHealth = { health.append($0) }
    state.ensureBrain = { _, done in done(.stopped) }
    state.connect()
    #expect(state.session == nil && state.status == .off && state.brainNote == nil && health.isEmpty)
}
