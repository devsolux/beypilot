import AVFoundation
import Foundation
import Testing
@testable import BeypilotClient

/// The live voice, rendered into memory (AVAudioEngine's manual rendering):
/// no sound device is opened and nothing is played.
@Suite struct VoicePlayerTests {
    let format = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 24_000, channels: 1, interleaved: false)!

    func player() throws -> VoicePlayer {
        let engine = AVAudioEngine()
        try engine.enableManualRenderingMode(.offline, format: format, maximumFrameCount: 4096)
        return VoicePlayer(engine: engine)
    }

    /// 100 ms at a constant level.
    func chunk(_ level: Int16 = 8000) -> Data {
        var samples = [Int16](repeating: level.littleEndian, count: 2400)
        return Data(bytes: &samples, count: samples.count * 2)
    }

    /// The loudest of the next 50 ms.
    func peak(_ v: VoicePlayer) throws -> Float {
        let out = try #require(AVAudioPCMBuffer(pcmFormat: v.engine.manualRenderingFormat, frameCapacity: 4096))
        try #require(try v.engine.renderOffline(1200, to: out) == .success)
        let samples = try #require(out.floatChannelData?[0])
        return (0..<Int(out.frameLength)).reduce(0) { max($0, abs(samples[$1])) }
    }

    /// macOS stops the engine by itself when headphones are plugged in or the
    /// output changes its sample rate. The voice used to stay silent from then
    /// on, until the session was opened again.
    @Test func theVoiceGoesOnAfterTheSoundOutputChanged() throws {
        let v = try player()
        v.play(chunk())
        #expect(try peak(v) > 0.2)
        v.engine.stop()  // what macOS does
        v.play(chunk())
        #expect(v.engine.isRunning)
        #expect(try peak(v) > 0.2)
        // Interrupting while it is stopped neither starts nor breaks it.
        v.engine.stop()
        v.flush()
        #expect(!v.engine.isRunning)
        v.play(chunk())
        #expect(try peak(v) > 0.2)
    }

    @Test func flushDropsWhatIsQueuedAndStopReleasesTheEngine() throws {
        let v = try player()
        v.play(chunk())
        v.play(chunk())
        v.flush()
        #expect(try peak(v) == 0)
        v.play(chunk())
        #expect(try peak(v) > 0.2)
        v.stop()
        #expect(!v.engine.isRunning && !v.started)
        v.play(chunk())  // the next Live session
        #expect(try peak(v) > 0.2)
    }

    /// Turning Live off lets go of the sound output; it used to stay open.
    @MainActor @Test func turningLiveOffStopsTheVoice() throws {
        for off in [{ (s: ClientSession) in s.stopLive() }, { $0.close() }] {
            let s = ClientSession(config: SessionConfig())
            s.voice = try player()
            s.voice.play(chunk())
            #expect(s.voice.engine.isRunning)
            off(s)
            #expect(!s.voice.engine.isRunning)
        }
    }
}
