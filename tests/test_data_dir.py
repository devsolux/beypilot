"""~/.beypilot holds the brain's control socket, so it must stay private (0700)."""

import asyncio
import ntpath
import os
import sys

import httpx
import pytest

from beypilot import catalog
from beypilot.audio import local_speech
from beypilot.config import Config
from beypilot.providers.chatgpt import ChatGPTProvider
from beypilot.server import socket_path
from beypilot.tasks import TaskStore


def mode(path):
    return path.stat().st_mode & 0o777


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    return tmp_path


def test_task_store_creates_a_private_data_dir(home):
    TaskStore(home / ".beypilot" / "tasks.sqlite").close()
    assert mode(home / ".beypilot") == 0o700


def test_cli_then_brain_works_on_a_fresh_home(home):
    # Check Windows home resolution even on POSIX runners.
    assert ntpath.expanduser("~") == str(home)
    TaskStore(home / ".beypilot" / "tasks.sqlite").close()
    endpoint = "control-8765.json" if sys.platform == "win32" else "control-8765.sock"
    assert socket_path(8765) == home / ".beypilot" / endpoint


def _list_models(home):
    reply = httpx.Response(200, json={"data": [{"id": "some/model"}]})
    cfg = Config(data_dir=str(home / ".beypilot"))
    assert catalog.load("openrouter", cfg, transport=httpx.MockTransport(lambda _: reply)).models


def _install_speech_model(home):
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(404))) as http:
        with pytest.raises(local_speech.LocalSpeechError):  # the folder is made before the download
            local_speech.install("whisper:small", http=http, copies=[])


def _start_codex(home):
    def no_codex(*_, **__):
        raise OSError("no codex here")

    provider = ChatGPTProvider(
        workdir=str(home / ".beypilot" / "chatgpt-workdir"), argv=["codex"], transport_factory=no_codex
    )
    with pytest.raises(Exception, match="codex"):
        asyncio.run(provider._client())


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")
@pytest.mark.parametrize("first", [_list_models, _install_speech_model, _start_codex])
def test_whatever_makes_the_data_dir_first_makes_it_private(home, monkeypatch, first):
    """mkdir gives its mode to the last folder only. With umask 002 the brain
    then refused to start, with 022 everyone could read the task list."""
    monkeypatch.setattr(sys, "platform", "linux")  # speech models live in ~/.beypilot there
    monkeypatch.delenv("BEYPILOT_MODELS_DIR", raising=False)
    before = os.umask(0o002)
    try:
        first(home)
        assert mode(home / ".beypilot") == 0o700
        socket_path(8765)
    finally:
        os.umask(before)


def test_brain_tightens_a_dir_others_could_only_read(home):
    (home / ".beypilot").mkdir(mode=0o755)
    (home / ".beypilot").chmod(0o755)
    socket_path(8765)
    assert mode(home / ".beypilot") == 0o700


@pytest.mark.parametrize("unsafe", [0o775, 0o777, 0o757])
def test_brain_still_refuses_a_dir_others_could_write(home, unsafe):
    (home / ".beypilot").mkdir()
    (home / ".beypilot").chmod(unsafe)
    with pytest.raises(PermissionError):
        socket_path(8765)
    assert mode(home / ".beypilot") == unsafe
