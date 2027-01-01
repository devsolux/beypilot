"""Beypilot MCP tools. The app is the only live input backend."""

import asyncio
import hmac
import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ImageContent, TextContent
from starlette.responses import Response
from pydantic import BaseModel, Field

from ..config import ConfigError, load_config
from ..server import Session, socket_path

Mode = Literal["dry-run", "background", "drive", "guide"]


class LocalHTTP(MCPServer):
    """The loopback HTTP server: stateless, behind a bearer token. run_streamable_http_async
    builds its app through this method, so the token check covers every request."""

    def streamable_http_app(self, **kwargs):
        token = os.environ.get("BEYPILOT_MCP_TOKEN", "")
        if len(token) < 32 or not token.isascii() or not token.isprintable() or " " in token:
            raise ConfigError("Set BEYPILOT_MCP_TOKEN to a random token (32+ printable ASCII characters, no spaces)")
        expected = ("Bearer " + token).encode()
        kwargs["stateless_http"] = True
        app = super().streamable_http_app(**kwargs)

        def authenticate(next_app):
            async def handle(scope, receive, send):
                if scope["type"] == "http":
                    values = [v for k, v in scope["headers"] if k.lower() == b"authorization"]
                    if len(values) != 1 or not hmac.compare_digest(values[0], expected):
                        return await Response(status_code=401, headers={"WWW-Authenticate": "Bearer"})(
                            scope, receive, send
                        )
                await next_app(scope, receive, send)

            return handle

        app.add_middleware(authenticate)
        return app


class Decision(BaseModel):
    name: str
    kind: Literal["predicate", "choice", "score"]
    instructions: str
    options: list[str] | None = None
    levels: int | None = Field(None, ge=2, le=10)


# When another program holds the brain's usual port, the apps start it on one of
# the next ten (BrainProcess.fallbackPorts, clients/core).
DEFAULT_PORT = 8765
FALLBACK_PORTS = 10


def control_ports() -> list[int]:
    """The ports to look for the app's brain on, the usual one first."""
    if named := os.getenv("BEYPILOT_PORT"):
        return [int(named)]
    return list(range(DEFAULT_PORT, DEFAULT_PORT + FALLBACK_PORTS + 1))


class Bridge:
    def __init__(self):
        self.local = None

    async def close(self):
        if self.local:
            await self.local.close()
            self.local = None

    @staticmethod
    async def _open_windows(path):
        """(reader, writer, token) for the brain's loopback control port, or
        None when no brain is running (missing, stale or malformed endpoint)."""
        try:
            endpoint = json.loads(Path(path).read_text(encoding="utf-8"))
            port, token = int(endpoint["port"]), endpoint["token"]
            if not isinstance(token, str):
                return None
            async with asyncio.timeout(5):
                reader, writer = await asyncio.open_connection("127.0.0.1", port, limit=16 << 20)
        except (OSError, ValueError, KeyError, TypeError, TimeoutError):
            return None
        return reader, writer, token

    async def call(self, op, **args):
        for port in control_ports():
            response = await self._ask(socket_path(port), op, args)
            if "error" in response:
                raise ValueError(response["error"])
            if "value" in response:
                await self.close()
                return response["value"]
        if not self.local:
            if op == "stop":
                # Never "stopped" when nothing was: the app's task may still run.
                return dict(stopped=False, reason="no Beypilot app is connected, and no task was started here")
            self.local = Session(load_config())
        return await self.local.call(op, **args)

    async def _ask(self, path, op, args) -> dict:
        """The answer of the brain behind `path`: a "value" or an "error". Neither
        when no brain runs there, or one that no app is connected to."""
        conn = None
        if sys.platform == "win32":
            conn = await self._open_windows(path)
        else:
            try:
                reader, writer = await asyncio.open_unix_connection(path, limit=16 << 20)
                conn = reader, writer, None
            except (FileNotFoundError, ConnectionRefusedError):
                pass
        if conn is None:
            return {}
        reader, writer, token = conn
        request = dict(op=op, **args)
        if token is not None:
            request["token"] = token
        try:
            writer.write(json.dumps(request).encode() + b"\n")
            await writer.drain()
            answer = await reader.readline()
        except ConnectionError:
            answer = b""
        finally:
            writer.close()
        if not answer.endswith(b"\n"):
            # The brain quit in the middle (Hub.cancel_control answers nothing
            # then). Whether the lines ran is unknown, so never suggest a plain retry.
            raise ValueError(
                "Beypilot closed before it answered, so the request may have run. "
                "Open Beypilot and check the screen before you send it again."
            )
        response = json.loads(answer)
        if token is not None and response.get("error") == "unauthorized":
            return {}  # endpoint file from an older run
        return response


def build(bridge=None, *, http=False):
    bridge = bridge or Bridge()

    @asynccontextmanager
    async def lifespan(server):
        try:
            yield {}
        finally:
            await bridge.close()

    async def call(op, **args):
        """The brain rejects a bad request with a ValueError whose sentence names what
        to fix, and socket_path a control folder others can use with a PermissionError.
        mcp shows the calling agent only a ToolError's text (any other exception becomes
        a generic error), so that sentence goes out as one."""
        try:
            return await bridge.call(op, **args)
        except (ValueError, PermissionError) as exc:
            raise ToolError(str(exc)) from exc

    server = LocalHTTP if http else MCPServer
    m = server("beypilot", lifespan=None if http else lifespan)

    @m.tool()
    async def beypilot_observe():
        """Return the latest JPEG, frame sequence, mode, label and task states."""
        data = await call("observe")
        jpeg = data.pop("jpeg")
        return [
            TextContent(type="text", text=json.dumps(data)),
            ImageContent(type="image", data=jpeg, mime_type="image/jpeg"),
        ]

    @m.tool()
    async def beypilot_run_task(
        text: str,
        mode: Mode | None = None,
        provider: str | None = None,
        decider: str | None = None,
    ) -> dict:
        """Start a task in `mode`, or in the app's current mode (Background by default; dry-run
        without the app). Poll beypilot_task_status with task_id. Drive needs explicit app consent."""
        return await call("run_task", text=text, mode=mode, provider=provider, decider=decider)

    @m.tool()
    async def beypilot_task_status(id: int) -> dict:
        """Look up one task by the numeric task_id beypilot_run_task returned, as `id`: its state,
        notes and outcome ("needs_input" when it ended on a question for the user,
        "completed", "stopped", or null while running). Treat the id as an opaque number. After a reconnect, a brain restart
        or an upgrade an earlier id may be unknown; then its outcome is unavailable, so check
        what actually happened before submitting the task again. An unknown id never answers
        for another task."""
        return await call("task_status", id=id)

    @m.tool()
    async def beypilot_tasks() -> list[dict]:
        """List this session's active, queued, done and stopped tasks. Each has `outcome`:
        "needs_input" (done on a question for the user: bring it back to them), "completed",
        "stopped", or null while active or queued."""
        return await call("tasks")

    @m.tool()
    async def beypilot_act(lines: list[str]) -> list[str]:
        """Run validated command lines in order through safety in the current mode. Coordinates are JPEG pixels."""
        return await call("act", lines=lines)

    @m.tool()
    async def beypilot_point(instruction: str) -> list[str]:
        """Hand one short mouse step, e.g. 'Click the "Apply" button', to the pointer lane (Dexter).
        Its clicks, moves and scrolls run through safety in the current mode. Needs BEYPILOT_POINTER
        and a client capturing one target app."""
        instruction = instruction.strip()
        if not instruction:
            # Otherwise the empty line reaches the command parser and comes back
            # as "invalid command batch", which names neither the tool nor the argument.
            raise ToolError("point needs an instruction, e.g. 'Click the \"Apply\" button'")
        quoted = instruction.replace("\\", "\\\\").replace('"', '\\"')
        return await call("act", lines=[f'point "{quoted}"'])

    @m.tool()
    async def beypilot_decide(questions: list[Decision]) -> list[dict]:
        """Ask predicate, choice (options) or score (levels) questions about the screen without acting."""
        return await call("decide", questions=[q.model_dump() for q in questions])

    @m.tool()
    async def beypilot_stop() -> dict:
        """Cancel the current task and pending commands. A fresh frame is required to resume."""
        return await call("stop")

    @m.tool()
    async def beypilot_set_mode(mode: Mode) -> dict:
        """Select a supported input mode while idle. Only the app can grant drive consent."""
        return await call("set_mode", mode=mode)

    return m


def http_port(address: str) -> int:
    """The port of `--http 127.0.0.1:PORT`. No other address: the server shows
    the screen and takes actions, so it never listens beyond this computer."""
    host, _, port = address.rpartition(":")
    if host == "127.0.0.1" and port.isascii() and port.isdigit() and 0 < int(port) < 65536:
        return int(port)
    raise ConfigError("--http takes 127.0.0.1 and a port, for example 127.0.0.1:8766")


def run(http):
    if not http:
        return build().run()
    port = http_port(http)

    async def serve_http():
        # A shared local brain must survive individual stateless HTTP requests.
        bridge = Bridge()
        try:
            await build(bridge, http=True).run_streamable_http_async(host="127.0.0.1", port=port)
        finally:
            await bridge.close()

    asyncio.run(serve_http())
