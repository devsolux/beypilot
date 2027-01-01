"""A reply cut at the output token limit never runs its half-written last
line (public #1483): `click 640 300` cut to `click 640 3` is a valid command
the model never meant. The finished lines before the cut still run."""

import asyncio
import json

import httpx
import pytest

from beypilot.providers import get_provider
from beypilot.providers.fake import FakeProvider
from test_brain import _clicks, _live
import test_providers
from test_providers import cfg_with, collect, sse

mock = test_providers.mock  # the fixture that answers HTTP requests in memory


class CutProvider(FakeProvider):
    """Streams the first script and reports, like a real adapter, that the
    reply stopped at the token limit."""

    async def stream(self, messages, **kw):
        async for piece in super().stream(messages, **kw):
            yield piece
        if len(self.calls) == 1:
            self.timing.truncated = True


def _run(script, *, cut=True):
    brain, _, backend, _ = _live(script, max_turns=2)
    brain.provider = (CutProvider if cut else FakeProvider)(script=[script, 'done "ok"\n'])
    logged = []
    log = brain._log
    brain._log = lambda kind, **kw: (logged.append((kind, kw)), log(kind, **kw))
    asyncio.run(brain.run("click the button"))
    return brain, backend, logged


def test_the_finished_line_runs_and_the_cut_line_does_not():
    brain, backend, logged = _run("click 640 300\nclick 640 3")
    assert _clicks(backend) == 1
    assert ("reply_cut", {"turn": 1, "raw": "click 640 3"}) in logged
    told = brain.provider.calls[1]["messages"][1].content
    assert "cut off at the token limit" in told and "'click 640 3' did not run" in told
    assert "no valid command lines" not in told


def test_a_reply_cut_before_any_newline_runs_nothing():
    brain, backend, _ = _run("click 640 3")
    assert _clicks(backend) == 0
    told = brain.provider.calls[1]["messages"][1].content
    assert "cut off at the token limit" in told and "no valid command lines" not in told


def test_a_finished_reply_still_runs_its_unterminated_last_line():
    _, backend, logged = _run("click 640 300\nclick 640 3", cut=False)
    assert _clicks(backend) == 2
    assert not any(kind == "reply_cut" for kind, _ in logged)


# ------------------------------------------------- each adapter reports the cut


@pytest.mark.parametrize(
    "spec, env, events",
    [
        (
            "anthropic:claude-haiku-5-5",
            {"ANTHROPIC_API_KEY": "k"},
            [
                {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "click 1 2\nclick 6"}},
                {"type": "message_delta", "delta": {"stop_reason": "{stop}"}, "usage": {"output_tokens": 9}},
                {"type": "message_stop"},
            ],
        ),
        (
            "openrouter:some/model",
            {"OPENROUTER_API_KEY": "k"},
            [
                {"choices": [{"delta": {"content": "click 1 2\nclick 6"}}]},
                {"choices": [{"delta": {}, "finish_reason": "{stop}"}]},
            ],
        ),
        (
            "gemini:gemini-3.1-flash-lite",
            {"GEMINI_API_KEY": "g"},
            [
                {"candidates": [{"content": {"parts": [{"text": "click 1 2\nclick 6"}]}}]},
                {"candidates": [{"content": {"parts": []}, "finishReason": "{stop}"}]},
            ],
        ),
    ],
)
@pytest.mark.parametrize("at_limit", [True, False])
def test_adapters_say_when_the_reply_stopped_at_the_limit(mock, monkeypatch, spec, env, events, at_limit):
    limit = {"anthropic": "max_tokens", "openrouter": "length", "gemini": "MAX_TOKENS"}[spec.split(":")[0]]
    normal = {"anthropic": "end_turn", "openrouter": "stop", "gemini": "STOP"}[spec.split(":")[0]]
    stop = limit if at_limit else normal
    filled = [_fill(e, stop) for e in events]
    mock(lambda r: sse(filled))
    p = get_provider(spec, cfg_with(monkeypatch, **env))
    assert "".join(collect(p)) == "click 1 2\nclick 6"
    assert p.timing.truncated is at_limit
    assert p.timing.cut_reason == ""


@pytest.mark.parametrize(
    ("spec", "env", "event", "reason"),
    [
        (
            "openrouter:some/model",
            {"OPENROUTER_API_KEY": "k"},
            {"choices": [{"delta": {"content": "click 6"}, "finish_reason": "content_filter"}]},
            "content_filter",
        ),
        (
            "openrouter:some/model",
            {"OPENROUTER_API_KEY": "k"},
            {"choices": [{"delta": {"content": "click 6"}, "finish_reason": "error"}]},
            "error",
        ),
        (
            "gemini:gemini-3.1-flash-lite",
            {"GEMINI_API_KEY": "g"},
            {"candidates": [{"content": {"parts": [{"text": "click 6"}]}, "finishReason": "SAFETY"}]},
            "SAFETY",
        ),
    ],
)
def test_a_reply_a_provider_ended_early_counts_as_cut(mock, monkeypatch, spec, env, event, reason):
    """Only the token limit counted, so a filter or a server error in the
    middle of a line ran the half of it that had arrived."""
    mock(lambda r: sse([event]))
    p = get_provider(spec, cfg_with(monkeypatch, **env))
    assert "".join(collect(p)) == "click 6"
    assert p.timing.truncated and p.timing.cut_reason == reason


STREAMS = [
    ("openai-compatible:m", "choices", {"delta": {"content": "{text}"}}, "finish_reason", "stop"),
    ("openrouter:some/model", "choices", {"delta": {"content": "{text}"}}, "finish_reason", "stop"),
    ("deepseek:deepseek-flash", "choices", {"delta": {"content": "{text}"}}, "finish_reason", "stop"),
    ("vercel:some/model", "choices", {"delta": {"content": "{text}"}}, "finish_reason", "stop"),
    (
        "gemini:gemini-3.1-flash-lite",
        "candidates",
        {"content": {"parts": [{"text": "{text}"}]}},
        "finishReason",
        "STOP",
    ),
]
KEYS = dict.fromkeys(
    ("OPENAI_COMPATIBLE_API_KEY", "OPENROUTER_API_KEY", "DEEPSEEK_API_KEY", "AI_GATEWAY_API_KEY", "GEMINI_API_KEY"), "k"
)


@pytest.mark.parametrize(("spec", "rows", "row", "reason", "stop"), STREAMS)
@pytest.mark.parametrize("end", ["nothing", "reason", "done"])
def test_a_stream_that_breaks_off_does_not_run_its_half_written_line(
    mock, monkeypatch, spec, rows, row, reason, stop, end
):
    """A server that goes away can close the stream like a finished one. Only
    a finish reason or [DONE] says that the last line is whole."""
    body = json.dumps({rows: [row]}).replace("{text}", r"click 640 300\nclick 640 3")
    events = [body] + [json.dumps({rows: [{reason: stop}]})] * (end == "reason") + ["[DONE]"] * (end == "done")
    mock(lambda r: httpx.Response(200, text="".join(f"data: {e}\n\n" for e in events)))
    monkeypatch.setenv("BEYPILOT_OPENAI_COMPATIBLE_BASE_URL", "https://example.invalid/v1")
    brain, _, backend, _ = _live("unused", max_turns=1)
    brain.provider = get_provider(spec, cfg_with(monkeypatch, **KEYS))
    asyncio.run(brain.run("click the button"))
    assert _clicks(backend) == (1 if end == "nothing" else 2)
    assert brain.provider.timing.cut_reason == ("the stream broke off" if end == "nothing" else "")


def test_the_model_is_told_why_its_reply_ended_early():
    class Filtered(CutProvider):
        async def stream(self, messages, **kw):
            async for piece in super().stream(messages, **kw):
                yield piece
            if len(self.calls) == 1:
                self.timing.finished("content_filter")

    script = "click 640 300\nclick 640 3"
    brain, _, backend, _ = _live(script, max_turns=2)
    brain.provider = Filtered(script=[script, 'done "ok"\n'])
    asyncio.run(brain.run("click the button"))
    assert _clicks(backend) == 1
    told = brain.provider.calls[1]["messages"][1].content
    assert "content_filter" in told and "token limit" not in told


def _fill(value, stop):
    if isinstance(value, dict):
        return {k: _fill(v, stop) for k, v in value.items()}
    if isinstance(value, list):
        return [_fill(v, stop) for v in value]
    return stop if value == "{stop}" else value
