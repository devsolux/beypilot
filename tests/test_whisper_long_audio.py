"""Push to talk records up to 120 s and Whisper reads 30 s at a time: onnx-asr
0.14 refuses longer audio, so the brain sends it in pieces. Checked against the
limits of the installed onnx-asr, without a model."""

import asyncio

import pytest

from beypilot.audio import local_speech
from beypilot.audio.stt import make_stt
from beypilot.config import Config

np = pytest.importorskip("numpy")
onnx_asr = pytest.importorskip("onnx_asr")

RATE = 24_000  # push to talk


@pytest.fixture
def heard(monkeypatch):
    """The pieces the model got, as samples at 16 kHz."""
    from onnx_asr.adapters import TextResultsAsrAdapter
    from onnx_asr.asr import TimestampedResult
    from onnx_asr.models.whisper import WhisperHf

    pieces = []

    class Whisper(WhisperHf):
        def __init__(self):
            self.model_info = WhisperHf.default_model_info

        def recognize_batch(self, waveforms, waveforms_len, /, **kwargs):
            self._check_audio_duration(waveforms_len)  # onnx-asr's own limits
            pieces.append(waveforms[0])
            yield TimestampedResult(f"part{len(pieces)}")

    def load_model(*_, **__):
        return TextResultsAsrAdapter(Whisper(), lambda wave, size, rate: (wave, size))

    monkeypatch.setattr(onnx_asr, "load_model", load_model)
    monkeypatch.setattr(local_speech, "_model", None)
    monkeypatch.setattr(local_speech, "problem", lambda _: None)
    return pieces


def speech(seconds, quiet=()):
    """Noise as loud as a voice, with silence in each (start, end) of `quiet`."""
    wave = np.random.default_rng(0).normal(0, 3000, round(seconds * RATE))
    for start, end in quiet:
        wave[round(start * RATE) : round(end * RATE)] = 0
    return wave.astype(np.int16).tobytes()


def transcribe(pcm, spec="whisper:small"):
    return asyncio.run(make_stt(spec, Config()).transcribe(pcm, RATE))


@pytest.mark.parametrize("spec", ["whisper:small", "whisper:turbo"])
@pytest.mark.parametrize("seconds", [30, 30.01, 31, 60, 60.05, 120])
def test_whisper_hears_all_of_a_long_request(heard, spec, seconds):
    text = transcribe(speech(seconds), spec)
    assert text == " ".join(f"part{n}" for n in range(1, len(heard) + 1))
    assert sum(len(p) for p in heard) == round(seconds * 16_000)
    assert all(len(p) <= 30 * 16_000 for p in heard)


def test_a_long_request_is_cut_in_the_pauses(heard):
    pauses = [(27, 27.6), (54, 54.6)]
    assert transcribe(speech(70, pauses)) == "part1 part2 part3"
    cuts = np.cumsum([len(p) for p in heard])[:-1] / 16_000
    assert all(start < cut < end for cut, (start, end) in zip(cuts, pauses, strict=True))


def test_a_silent_piece_is_not_transcribed(heard):
    """Whisper makes up words for silence, and they would join the request."""
    assert transcribe(speech(60, [(25, 60)])) == "part1"


def test_other_models_get_the_whole_recording(heard, monkeypatch):
    monkeypatch.setattr("onnx_asr.asr.BaseAsr._check_audio_duration", lambda *_: None)
    assert transcribe(speech(40), "parakeet:v3") == "part1"
    assert len(heard[0]) == 40 * 16_000
