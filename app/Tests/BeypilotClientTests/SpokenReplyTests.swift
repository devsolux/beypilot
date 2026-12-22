import AVFoundation
import Foundation
import Testing
@testable import BeypilotClient

/// Spoken replies: the on-device voice renders real audio for a `say` line.
/// Rendered to buffers with AVSpeechSynthesizer.write, never played.
/// BEYPILOT_REPLY_WAV=<path> also writes the audio to a WAV there, so a
/// speech-to-text check can compare it with the reply text (README: Voice that stays on your Mac).
@Suite struct SpokenReplyTests {
    static let reply = "I typed hello"

    /// How long macOS's speech service gets. It normally takes about a second;
    /// without a limit, one that does not answer stops the whole test run.
    static let patience = 60.0

    /// The end of a rendering. macOS 27.3 no longer sends the empty buffer
    /// that used to mark it, only `didFinish`; either one counts.
    final class End: NSObject, AVSpeechSynthesizerDelegate {
        let finished: () -> Void
        init(_ finished: @escaping () -> Void) { self.finished = finished }
        func speechSynthesizer(_ s: AVSpeechSynthesizer, didFinish u: AVSpeechUtterance) { finished() }
    }

    /// Renders `u` and returns (frames, sample rate, peak 0...1), or nil when
    /// the speech service did not finish within `patience`.
    static func render(_ u: AVSpeechUtterance, to path: String?) async -> (frames: Int, rate: Double, peak: Float)? {
        let synth = AVSpeechSynthesizer()
        let once = Once()
        var answered = false
        var end: End?
        var frames = 0, rate = 0.0
        var peak: Float = 0
        var file: AVAudioFile?
        await withCheckedContinuation { (done: CheckedContinuation<Void, Never>) in
            DispatchQueue.global().asyncAfter(deadline: .now() + patience) {
                if once.take() { done.resume() }
            }
            let finish = {
                guard once.take() else { return }
                answered = true
                done.resume()
            }
            end = End(finish)
            synth.delegate = end
            synth.write(u) { buffer in
                guard let pcm = buffer as? AVAudioPCMBuffer, pcm.frameLength > 0 else { return finish() }
                frames += Int(pcm.frameLength)
                rate = pcm.format.sampleRate
                if let ch = pcm.floatChannelData?[0] {
                    for i in 0..<Int(pcm.frameLength) { peak = max(peak, abs(ch[i])) }
                } else if let ch = pcm.int16ChannelData?[0] {
                    for i in 0..<Int(pcm.frameLength) { peak = max(peak, abs(Float(ch[i]) / 32768)) }
                }
                if let path {
                    if file == nil {
                        file = try? AVAudioFile(forWriting: URL(fileURLWithPath: path), settings: pcm.format.settings,
                                                commonFormat: pcm.format.commonFormat, interleaved: pcm.format.isInterleaved)
                    }
                    try? file?.write(from: pcm)
                }
            }
        }
        return withExtendedLifetime((synth, end)) { answered ? (frames, rate, peak) : nil }
    }

    @Test func onDeviceVoiceRendersTheReply() async throws {
        let speech = SystemSpeech()
        #expect(speech.utterance("   ") == nil)  // a blank line is never spoken
        let u = try #require(speech.utterance("  \(Self.reply)\n"))
        #expect(u.speechString == Self.reply)
        let out = ProcessInfo.processInfo.environment["BEYPILOT_REPLY_WAV"]
        guard let r = await Self.render(u, to: out) else {
            Issue.record("macOS's speech service did not render the line within \(Int(Self.patience)) s, so the on-device voice was not checked. Run this test again; if it repeats, log out and in.")
            return
        }
        #expect(r.rate > 0)
        let seconds = Double(r.frames) / r.rate
        // Three words at normal speed: well under a second is silence or a
        // stub, several seconds a stuck voice.
        #expect(seconds > 0.4 && seconds < 5, "rendered \(seconds) s")
        #expect(r.peak > 0.05, "peak \(r.peak): the audio is not silent")
    }
}
