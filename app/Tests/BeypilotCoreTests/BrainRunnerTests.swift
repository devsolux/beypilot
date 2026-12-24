import Foundation
import Testing
@testable import BeypilotCore

@Suite struct BrainRunnerTests {
    @Test func theUsersPythonSetupStaysOut() throws {
        let bundle = "/Applications/Beypilot.app"
        let bundled = try BrainLaunch.pythonCommand(AppNotes.listArguments, install: nil, bundlePath: bundle, uvCandidates: [],
                                                    exists: { $0 == BrainLaunch.bundledPython(bundlePath: bundle) })
        #expect(BrainRunner(command: bundled, environment: [:]).prefix == ["-I", "-B", "-u"])
        let venv = try BrainLaunch.pythonCommand(AppNotes.listArguments, install: .init(python: "/r/.venv/bin/python", root: "/r"),
                                                 bundlePath: bundle, uvCandidates: [],
                                                 exists: { ["/r/.venv/bin/python", "/r/pyproject.toml"].contains($0) })
        #expect(BrainRunner(command: venv, environment: [:]).prefix == ["-I"])
    }

    @Test func returnsOnlyStdout() {
        // /bin/sh stands in for the brain: a note on stderr, the answer on stdout.
        let r = BrainRunner(executable: "/bin/sh", prefix: ["-c", #"echo note >&2; printf %s "$1""#, "sh"], environment: [:])
        #expect(r.run(["{}"], timeout: 10) == Data("{}".utf8))
    }

    /// Under load the helper's whole answer could get lost between two readers.
    @Test func neverLosesTheAnswerUnderLoad() {
        let answer = String(repeating: "x", count: 3000)
        let lost = NSLock()
        var bad = 0
        DispatchQueue.concurrentPerform(iterations: 200) { _ in
            let r = BrainRunner(executable: "/bin/sh", prefix: ["-c", #"printf %s "$1""#, "sh"], environment: [:])
            if r.run([answer], timeout: 60) != Data(answer.utf8) { lost.withLock { bad += 1 } }
        }
        #expect(bad == 0)
    }

    /// A process the helper left running keeps its pipe open: the answer
    /// still comes back, without waiting for that process.
    @Test func doesNotWaitForAProcessTheHelperLeftBehind() {
        let r = BrainRunner(executable: "/bin/sh", prefix: ["-c", "/bin/sleep 30 & printf done"], environment: [:])
        let t = Date()
        #expect(r.run([], timeout: 20) == Data("done".utf8))
        #expect(Date().timeIntervalSince(t) < 15)
    }

    @Test func timesOut() {
        let r = BrainRunner(executable: "/bin/sleep", prefix: [], environment: [:])
        #expect(r.run(["5"], timeout: 0.3) == nil)
    }
}
