import Foundation

/// Runs one short command of the brain (`python -m beypilot.cli notes --json`)
/// and returns its stdout. Kills it after `timeout`.
public struct BrainRunner {
    public var executable: String
    public var prefix: [String]  // interpreter flags or `uv run ... python`
    public var environment: [String: String]
    public init(executable: String, prefix: [String], environment: [String: String] = ProcessInfo.processInfo.environment) {
        self.executable = executable
        self.prefix = prefix
        self.environment = environment
    }

    /// From BrainLaunch's interpreter search: `-I` keeps the user's Python setup out.
    public init(command: BrainLaunch.Command, environment: [String: String] = ProcessInfo.processInfo.environment) {
        var flags = Array(command.arguments.prefix { $0 != "-m" })
        if !flags.contains("-I") && command.arguments.first != "run" { flags.insert("-I", at: 0) }
        self.init(executable: command.executable, prefix: flags, environment: environment)
    }

    public func run(_ arguments: [String], timeout: TimeInterval) -> Data? {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: executable)
        p.arguments = prefix + arguments
        var env = environment
        env["PYTHONUNBUFFERED"] = "1"
        p.environment = env
        let out = Pipe()
        p.standardOutput = out
        p.standardError = FileHandle.nullDevice
        p.standardInput = FileHandle.nullDevice
        var collected = Data()
        let lock = NSLock()
        // The pipe was read to its end. Only the handler reads it: taking the
        // rest here instead could overtake a handler that has read the answer
        // and not stored it yet, and lose it.
        let end = DispatchGroup()
        end.enter()
        defer { out.fileHandleForReading.readabilityHandler = nil }
        out.fileHandleForReading.readabilityHandler = { h in
            let d = h.availableData
            if !d.isEmpty { return lock.withLock { collected.append(d) } }
            guard h.readabilityHandler != nil else { return }
            h.readabilityHandler = nil
            end.leave()
        }
        do { try p.run() } catch { return nil }
        let deadline = Date().addingTimeInterval(timeout)
        while p.isRunning && Date() < deadline { Thread.sleep(forTimeInterval: 0.05) }
        if p.isRunning { p.terminate(); p.waitUntilExit(); return nil }
        p.waitUntilExit()
        // Limited: a process the helper left behind can hold the pipe open.
        _ = end.wait(timeout: .now() + 5)
        return lock.withLock { collected }
    }
}
