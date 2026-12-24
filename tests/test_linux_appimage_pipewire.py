"""The client is linked against PipeWire's library. AppRun uses the one of the
computer, and the copy inside the AppImage where there is none, so nobody has to
install anything. Fakes stand in for the client and the Python."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="AppRun is a POSIX shell script")

ROOT = Path(__file__).resolve().parents[1]
APP_RUN = ROOT / "clients/linux/packaging/AppRun"
NAMES = ("LD_LIBRARY_PATH", "SPA_PLUGIN_DIR", "PIPEWIRE_MODULE_DIR", "PIPEWIRE_CONFIG_DIR")

# The fake python: the library check passes only when TEST_PIPEWIRE is set;
# the port probe says no brain is running; starting a brain is recorded.
PYTHON = """#!/bin/sh
case "$*" in
  *ctypes*) [ -n "${TEST_PIPEWIRE:-}" ] ;;
  *beypilot.cli*) touch "$TEST_DIR/brain.started" ;;
  *) exit 1 ;;
esac
"""
# The fake client says what it was started with.
CLIENT = f"""#!/bin/sh
echo "args=$*"
{"".join(f'echo "{name}=${{{name}:-}}"' + chr(10) for name in NAMES)}"""


@pytest.fixture
def appdir(tmp_path):
    (tmp_path / "AppRun").write_text(APP_RUN.read_text())
    (tmp_path / "AppRun").chmod(0o755)
    for name, text in (("python/bin/python3", PYTHON), ("usr/bin/beypilot-linux", CLIENT)):
        path = tmp_path / name
        path.parent.mkdir(parents=True)
        path.write_text(text)
        path.chmod(0o755)
    (tmp_path / "usr/lib/pipewire").mkdir(parents=True)
    return tmp_path


def run(appdir, *args, pipewire=False, **more):
    env = {k: v for k, v in os.environ.items() if k not in (*NAMES, "TEST_PIPEWIRE")}
    env |= {"TEST_DIR": str(appdir), **more}
    if pipewire:
        env["TEST_PIPEWIRE"] = "1"
    done = subprocess.run([appdir / "AppRun", *args], env=env, capture_output=True, text=True, timeout=20)
    assert done.returncode == 0, done.stderr
    return dict(line.split("=", 1) for line in done.stdout.splitlines())


def test_the_library_of_the_computer_comes_first(appdir):
    said = run(appdir, "client", "--help", pipewire=True)
    assert said == {"args": "--help", **dict.fromkeys(NAMES, "")}


def test_without_one_the_client_uses_the_copy_in_the_file(appdir):
    inside = str((appdir / "usr/lib/pipewire").resolve())
    said = run(appdir, "client")
    assert said["LD_LIBRARY_PATH"] == inside
    assert said["SPA_PLUGIN_DIR"] == f"{inside}/spa-0.2"
    assert said["PIPEWIRE_MODULE_DIR"] == f"{inside}/pipewire-0.3"
    assert said["PIPEWIRE_CONFIG_DIR"] == f"{inside}/share"
    assert run(appdir, "client", LD_LIBRARY_PATH="/theirs")["LD_LIBRARY_PATH"] == f"{inside}:/theirs"


def test_a_client_built_without_pipewire_gets_no_copy(appdir):
    (appdir / "usr/lib/pipewire").rmdir()
    assert run(appdir, "client")["LD_LIBRARY_PATH"] == ""


@pytest.mark.parametrize("flag", ["--version", "--help", "-h"])
def test_a_question_starts_no_brain(appdir, flag):
    assert run(appdir, flag)["args"] == flag
    assert not (appdir / "brain.started").exists()


def test_the_brain_alone_does_not_need_libpipewire(appdir):
    run(appdir, "brain")
    assert (appdir / "brain.started").exists()


def test_the_build_puts_the_copy_where_apprun_looks():
    script = (ROOT / "clients/linux/packaging/build-appimage.sh").read_text()
    assert 'PW="$APPDIR/usr/lib/pipewire"' in script
    for folder in ("spa-0.2/support", "pipewire-0.3", "share"):
        assert f'"$PW/{folder}' in script, folder
