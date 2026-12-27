import BeypilotCore
import Foundation

// Writes the notes of one release for the About window; scripts/bundle.sh runs
// it while it packs Beypilot.app. It reads the one file it is given: no Git, no
// network. This tool is not part of the app.
//
//   ReleaseNotesTool CHANGELOG.md VERSION OUT.json
//
// Without usable notes it says why, writes nothing and still succeeds: the app
// then says that it has none.

let args = CommandLine.arguments
guard args.count == 4 else {
    FileHandle.standardError.write(Data("usage: ReleaseNotesTool CHANGELOG.md VERSION OUT.json\n".utf8))
    exit(2)
}
let out = URL(fileURLWithPath: args[3])
do {
    try? FileManager.default.removeItem(at: out)  // never the notes of an earlier build
    let notes = try Changelog.notes(for: args[2], in: String(contentsOfFile: args[1], encoding: .utf8))
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
    try encoder.encode(notes).write(to: out)
    print("    release notes: \(notes.version), \(notes.blocks.count) blocks")
} catch let problem as Changelog.Problem {
    print("    warning: no release notes in the About window: \(problem)")
} catch {
    FileHandle.standardError.write(Data("error: \(error.localizedDescription)\n".utf8))
    exit(1)
}
