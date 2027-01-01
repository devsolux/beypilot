"""The one way the brain opens a provider's WebSocket (live and realtime). The
pointer client keeps its own certificates and shares NoRedirect."""

from __future__ import annotations

import ssl

import certifi
from websockets.asyncio import client

from ..config import ws_proxy


class NoRedirect(client.connect):
    """websockets follows a redirect to any host. It drops Authorization on the
    way but not x-goog-api-key, and the microphone and the screen would go to a
    server the user never chose. Like the httpx clients that carry a key,
    follow none: the handshake fails with InvalidStatus."""

    def process_redirect(self, exc: Exception) -> Exception | str:
        return exc


def ws_url(base_url: str) -> str:
    """https -> wss, and http -> ws for a model server on this computer.
    Config.base_url refuses cleartext http to any other host (check_base_url)."""
    return "ws" + base_url.removeprefix("http") if base_url.startswith("http") else base_url


def connect(url: str, **kwargs) -> client.connect:
    """websockets' connect with our certificates (wss only: ws takes no ssl),
    our proxy rule and no redirects."""
    context = ssl.create_default_context(cafile=certifi.where()) if url.startswith("wss://") else None
    return NoRedirect(url, ssl=context, proxy=ws_proxy(url), **kwargs)
