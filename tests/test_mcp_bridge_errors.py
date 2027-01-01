"""The MCP bridge names what went wrong: a brain that quits in the middle of a
request, a control folder others can use, and a bad --http address."""

from __future__ import annotations

import asyncio
import sys

import pytest
from mcp.client import Client

from beypilot import mcp
from beypilot.cli import main
from beypilot.mcp import Bridge, build

posix = pytest.mark.skipif(sys.platform == "win32", reason="the unix control socket; Windows uses a loopback port")


def error_text(result) -> str:
    return " ".join(part.text for part in result.content if getattr(part, "text", None))


@posix
@pytest.mark.parametrize("answer", [b"", b'{"value": {"stop'])
def test_a_brain_that_quits_before_it_answers_is_named(monkeypatch, tmp_path_factory, answer):
    """Shutdown cancels control requests and answers nothing (Hub.cancel_control).
    The agent got "Expecting value: line 1 column 1 (char 0)"."""
    path = tmp_path_factory.mktemp("c") / "s"
    monkeypatch.setattr(mcp, "socket_path", lambda port: path)
    monkeypatch.setenv("BEYPILOT_PORT", "8765")

    async def quits(reader, writer):
        await reader.readline()
        writer.write(answer)
        writer.close()

    async def run():
        async with await asyncio.start_unix_server(quits, path), Client(build(Bridge())) as c:
            return await c.call_tool("beypilot_act", {"lines": ["press a"]})

    result = asyncio.run(run())
    assert result.is_error
    assert "closed before it answered" in error_text(result)
    assert "may have run" in error_text(result)


@posix
def test_a_control_folder_others_can_use_is_named(monkeypatch):
    def refuse(port):
        raise PermissionError("~/.beypilot must be private (0700)")

    monkeypatch.setattr(mcp, "socket_path", refuse)

    async def run():
        async with Client(build(Bridge())) as c:
            return await c.call_tool("beypilot_tasks", {})

    result = asyncio.run(run())
    assert result.is_error and "~/.beypilot must be private (0700)" in error_text(result)


@pytest.mark.parametrize(
    "address", ["8766", "127.0.0.1", "127.0.0.1:", "127.0.0.1:abc", "127.0.0.1:0", "127.0.0.1:70000", "0.0.0.0:8766"]
)
def test_a_bad_http_address_is_one_plain_line(monkeypatch, capsys, address):
    monkeypatch.setenv("BEYPILOT_MCP_TOKEN", "t" * 32)
    monkeypatch.setattr(mcp.asyncio, "run", lambda coro: coro.close() or pytest.fail("the server started"))
    assert main(["mcp", "--http", address]) == 2
    assert capsys.readouterr().err == "error: --http takes 127.0.0.1 and a port, for example 127.0.0.1:8766\n"


def test_a_missing_http_token_is_one_plain_line(monkeypatch, capsys):
    monkeypatch.delenv("BEYPILOT_MCP_TOKEN", raising=False)
    assert main(["mcp", "--http", "127.0.0.1:8766"]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: Set BEYPILOT_MCP_TOKEN") and "Traceback" not in err
