"""Signals sent to AppRun stop the processes it owns, without a real desktop or brain."""

import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="the AppImage launcher runs on Linux")

APP_RUN = Path(__file__).resolve().parents[1] / "clients/linux/packaging/AppRun"
CHILD = """\
import os
import signal
import sys
from pathlib import Path

state = Path(os.environ["TEST_APPDIR"])
role = sys.argv[1]
if role == "probe":
    # busy-PORT: another program listens there; the brain listens once ready.
    port = sys.argv[-1]
    ours = (state / "brain.ready").exists() and (state / "brain.port").read_text() == port
    taken = (state / f"busy-{port}").exists()
    sys.exit(0 if taken or (ours and not os.environ.get("TEST_STARTUP")) else 1)
if role == "brain":
    (state / "brain.port").write_text("8765")  # serve's default port

def stop(*_):
    (state / f"{role}.stopped").touch()
    sys.exit(0)

signal.signal(signal.SIGTERM, stop)
(state / f"{role}.pid").write_text(str(os.getpid()))
(state / f"{role}.token").write_text(os.environ.get("BEYPILOT_OWNER_TOKEN", ""))
(state / f"{role}.args").write_text(" ".join(sys.argv[2:]))
(state / f"{role}.ready").touch()
if role == "client" and os.environ.get("TEST_EXIT"):
    (state / "client.input").write_text(sys.stdin.read())
    sys.exit(int(os.environ["TEST_EXIT"]))
signal.pause()
"""


@pytest.fixture
def appdir(tmp_path):
    shutil.copy2(APP_RUN, tmp_path / "AppRun")
    (tmp_path / "child.py").write_text(CHILD)
    command = f"exec {shlex.quote(sys.executable)} {shlex.quote(str(tmp_path / 'child.py'))}"
    # The Python stand-in: the brain, a fixed owner token, or the port probe.
    brain_case = f'*beypilot.cli*) {command} brain "$@" ;;'
    token_case = f"*secrets*) echo {'0' * 64} ;;"
    python = f'case "$*" in {brain_case} {token_case} *) {command} probe "$@" ;; esac'
    for name, script in (
        ("python/bin/python3", python),
        ("usr/bin/beypilot-linux", f'{command} client "$@"'),
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True)
        path.write_text(f"#!/bin/sh\n{script}\n")
        path.chmod(0o755)
    return tmp_path


@pytest.mark.parametrize("signum", [signal.SIGINT, signal.SIGTERM])
@pytest.mark.parametrize("startup", [False, True])
def test_apprun_stops_its_children_on_signal(appdir, signum, startup):
    env = {**os.environ, "TEST_APPDIR": str(appdir)}
    if startup:
        env["TEST_STARTUP"] = "1"
    process = subprocess.Popen([appdir / "AppRun"], env=env, start_new_session=True)
    try:
        ready = appdir / ("brain.ready" if startup else "client.ready")
        deadline = time.monotonic() + 5
        while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ready.exists()
        process.send_signal(signum)
        assert process.wait(timeout=5) == 128 + signum
        assert (appdir / "brain.stopped").exists()
        assert (appdir / "client.stopped").exists() == (not startup)
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=5)


def test_apprun_preserves_client_input_and_exit_status(appdir):
    result = subprocess.run(
        [appdir / "AppRun"],
        env={**os.environ, "TEST_APPDIR": str(appdir), "TEST_EXIT": "23"},
        input="synthetic prompt\n",
        text=True,
        timeout=5,
    )
    assert result.returncode == 23
    assert (appdir / "client.input").read_text() == "synthetic prompt\n"
    assert (appdir / "brain.stopped").exists()


def test_apprun_gives_the_brain_it_starts_and_the_client_one_owner_token(appdir):
    result = subprocess.run(
        [appdir / "AppRun"],
        env={**os.environ, "TEST_APPDIR": str(appdir), "TEST_EXIT": "0", "BEYPILOT_OWNER_TOKEN": "stale" * 8},
        stdin=subprocess.DEVNULL,
        timeout=5,
    )
    assert result.returncode == 0
    token = (appdir / "brain.token").read_text()
    assert token == "0" * 64, "a fresh token, never one from the environment"
    assert (appdir / "client.token").read_text() == token


def test_apprun_never_uses_a_brain_it_did_not_start(appdir):
    """Something already listens on 8765: another Beypilot, a brain started
    by hand, or one another account runs to receive the screen. None can
    prove it is this launch's, so nothing starts and nothing is shared; exit
    3 as for another Beypilot, with the way to name a brain of your own."""
    (appdir / "busy-8765").touch()
    result = subprocess.run(
        [appdir / "AppRun", "--text", "hi"],
        env={**os.environ, "TEST_APPDIR": str(appdir), "TEST_EXIT": "0"},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert result.returncode == 3
    assert not (appdir / "brain.pid").exists() and not (appdir / "client.pid").exists()
    assert "Port 8765 is already in use" in result.stderr
    assert "--brain ws://127.0.0.1:8765/v1/session" in result.stderr


def test_apprun_attaches_by_exec_only_to_a_brain_the_user_names(appdir):
    """--brain URL is the user's own brain (one started by hand): the client
    runs in AppRun's place, with no token, and says it is not verified."""
    url = "ws://127.0.0.1:9000/v1/session"
    result = subprocess.Popen(
        [appdir / "AppRun", "--brain", url],
        env={**os.environ, "TEST_APPDIR": str(appdir), "TEST_EXIT": "0", "BEYPILOT_OWNER_TOKEN": "stale" * 8},
        stdin=subprocess.DEVNULL,
    )
    assert result.wait(timeout=5) == 0
    assert (appdir / "client.pid").read_text() == str(result.pid)
    assert not (appdir / "brain.pid").exists()
    assert (appdir / "client.args").read_text() == f"--brain {url}"
    assert (appdir / "client.token").read_text() == ""


def test_apprun_stops_nothing_by_name_or_port():
    code = "\n".join(line.split("#", 1)[0] for line in APP_RUN.read_text().splitlines())
    assert not re.search(r"\b(pkill|killall|pgrep|pidof|fuser|lsof|ss|netstat)\b", code)
    kills = re.findall(r"\bkill\b[^;|&\n]*", code)
    assert kills  # every kill names a process ID this script saved
    for call in kills:
        assert re.fullmatch(r'kill (-0 )?"\$(pid|BRAIN)" 2>/dev/null ?', call), call
