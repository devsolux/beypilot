"""Every provider WebSocket (Live and realtime) against a real server on
127.0.0.1: no redirect is followed, and a model server on this computer works
over plain http."""

import asyncio
import json
from contextlib import asynccontextmanager

import pytest
from websockets.asyncio.server import serve
from websockets.datastructures import Headers
from websockets.exceptions import InvalidStatus
from websockets.http11 import Response

from beypilot.config import Config
from beypilot.live import make_backend
from beypilot.providers import get_provider
from beypilot.providers.base import Message

KEY = "synthetic-key-for-tests"
LIVE = ["gemini-live:gemini-4-live", "gemini-duplex:gemini-live-duplex-1", "openai-realtime:gpt-realtime-2.1", "qwen:"]
PLANNERS = ["gemini-live:gemini-4-live", "openai-realtime:gpt-realtime-2.1"]
SITES = [("live", spec) for spec in LIVE] + [("planner", spec) for spec in PLANNERS]
KEY_ENVS = {"gemini": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY", "dashscope": "DASHSCOPE_API_KEY"}


@pytest.fixture
def keys(monkeypatch):
    for env in KEY_ENVS.values():
        monkeypatch.setenv(env, KEY)
    for vendor in KEY_ENVS:
        monkeypatch.delenv(f"BEYPILOT_{vendor.upper()}_BASE_URL", raising=False)
    monkeypatch.delenv("BEYPILOT_ALLOW_CLEARTEXT_BASE_URL", raising=False)


def config(base):
    return Config(base_urls={**Config().base_urls, **dict.fromkeys(KEY_ENVS, base)})


async def open_socket(kind, spec, base):
    """Connect the way the app and the planner do, and send the first message."""
    if kind == "live":
        live = make_backend(spec, config(base))
        try:
            await live.connect("sys", [])
        finally:
            await live.close()
    else:
        async for _ in get_provider(spec, config(base)).stream([Message("user", "hello")]):
            pass


@asynccontextmanager
async def server(heard, **kw):
    """Records the key and the first message of each client, answers the setup
    of every protocol, then closes."""

    async def handler(ws):
        headers = ws.request.headers
        key = headers.get("x-goog-api-key") or headers.get("authorization", "").removeprefix("Bearer ")
        heard.append((key, json.loads(await ws.recv())))
        await ws.send('{"setupComplete": {}}')
        await ws.send('{"event_type": "interaction.created", "interaction_id": "i"}')

    async with serve(handler, "127.0.0.1", 0, **kw) as srv:
        yield srv.sockets[0].getsockname()[1]


@pytest.mark.parametrize(("kind", "spec"), SITES)
def test_a_redirect_never_takes_the_key_or_the_screen_to_another_server(keys, kind, spec):
    """websockets follows redirects to any host and keeps x-goog-api-key."""
    heard = []

    async def run():
        async with server(heard) as elsewhere:

            def redirect(connection, request):
                to = f"ws://localhost:{elsewhere}{request.path}"
                return Response(307, "Temporary Redirect", Headers({"Location": to, "Content-Length": "0"}), b"")

            async with server(heard, process_request=redirect) as port:
                with pytest.raises(InvalidStatus, match="HTTP 307"):
                    await open_socket(kind, spec, f"http://127.0.0.1:{port}/v1")

    asyncio.run(asyncio.wait_for(run(), 20))
    assert heard == []


@pytest.mark.parametrize(("kind", "spec"), SITES)
def test_a_server_on_this_computer_works_over_plain_http(keys, kind, spec):
    """config.check_base_url accepts http:// for a loopback address; the OpenAI
    and Qwen sockets failed on it with "scheme isn't ws or wss"."""
    heard = []

    async def run():
        async with server(heard) as port:
            try:
                await open_socket(kind, spec, f"http://127.0.0.1:{port}/v1")
            except Exception:
                # The server closes after the setup: the planner has no reply then.
                if kind == "live":
                    raise

    asyncio.run(asyncio.wait_for(run(), 20))
    (key, first) = heard[0]
    assert key == KEY and first


@pytest.mark.parametrize(("kind", "spec"), SITES)
def test_plain_http_to_another_computer_is_still_refused(keys, kind, spec):
    with pytest.raises(ValueError, match="cleartext"):
        asyncio.run(open_socket(kind, spec, "http://192.0.2.10:8000/v1"))
