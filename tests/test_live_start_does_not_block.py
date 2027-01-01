"""Connecting a Live model can take tens of seconds (a dead network, then the
fallback models). The brain keeps reading the session meanwhile: a stop, the
results of a running task and frames must not wait for it."""

from __future__ import annotations

import asyncio
import json

from test_server import client, send, until

from beypilot import live
from beypilot.live.fake import FakeLiveBackend
from beypilot.server.session import HEADER


def connecting(monkeypatch):
    """Live backends whose connection hangs until `go` is set."""
    made, go = [], asyncio.Event()

    class Slow(FakeLiveBackend):
        closed = False

        async def connect(self, system, tools):
            self.heard = b""
            made.append(self)
            await go.wait()
            await super().connect(system, tools)

        async def send_audio(self, pcm, rate):
            self.heard += pcm

        async def close(self):
            self.closed = True
            await super().close()

    monkeypatch.setattr(live, "make_backend", lambda spec, cfg, silence_ms=700: Slow())
    return made, go


async def eventually(check):
    async with asyncio.timeout(3):
        while not check():
            await asyncio.sleep(0.005)


def test_escape_while_live_connects_stops_at_once(monkeypatch):
    async def run():
        made, go = connecting(monkeypatch)
        async with client() as (ws, s):
            await send(ws, "live.start", provider="fake:x")
            await eventually(lambda: made)
            await send(ws, "computer.input.nack", scope="escape")
            await until(ws, "computer.label.updated", label="Paused")
            await until(ws, "live.state", on=False)
            assert made[0].closed
            go.set()
            await asyncio.sleep(0.05)
            assert s.live is None, "Live came on after the stop"

    asyncio.run(asyncio.wait_for(run(), 10))


def test_live_stop_while_live_connects(monkeypatch):
    async def run():
        made, go = connecting(monkeypatch)
        async with client() as (ws, s):
            await send(ws, "live.start", provider="fake:x")
            await eventually(lambda: made)
            await send(ws, "live.stop")
            await until(ws, "live.state", on=False)
            # And it can be turned on again right away.
            go.set()
            await send(ws, "live.start", provider="fake:x")
            await until(ws, "live.state", on=True)
            assert s.live is not None and len(made) == 2

    asyncio.run(asyncio.wait_for(run(), 10))


def test_speech_while_live_connects_reaches_the_model(monkeypatch):
    """The app opens the microphone with the request, so the first words
    arrive before the model is there."""

    async def run():
        made, go = connecting(monkeypatch)
        async with client() as (ws, s):
            await send(ws, "live.start", provider="fake:x")
            await eventually(lambda: made)
            pcm = b"\x01\x02" * 240
            for n in range(3):
                await ws.send(HEADER.pack(2, 0.0, n + 1) + pcm)
            await send(ws, "memory.set", text="x")
            await eventually(lambda: s.memory == "x")
            assert not s.audio, "Live speech went to push to talk"
            go.set()
            await until(ws, "live.state", on=True)
            await eventually(lambda: made[0].heard == pcm * 3)

    asyncio.run(asyncio.wait_for(run(), 10))


def test_a_session_that_ends_while_live_connects_leaves_nothing_open(monkeypatch):
    async def run():
        made, _ = connecting(monkeypatch)
        async with client() as (ws, s):
            await send(ws, "live.start", provider="fake:x")
            await eventually(lambda: made)
            await ws.close()
            await eventually(lambda: made[0].closed)
            assert s.live is None

    asyncio.run(asyncio.wait_for(run(), 10))


def test_a_refused_live_start_still_says_why(monkeypatch):
    async def run():
        async with client(owner_token=None) as (ws, _):
            await send(ws, "live.start", provider="bogus:model")
            async with asyncio.timeout(3):
                while (e := json.loads(await ws.recv()))["type"] != "live.state":
                    pass
            assert e["data"]["on"] is False and e["data"]["error"]

    asyncio.run(asyncio.wait_for(run(), 10))
